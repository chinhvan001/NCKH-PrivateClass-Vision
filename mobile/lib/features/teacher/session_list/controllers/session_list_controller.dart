// File: lib/features/teacher/session_list/controllers/session_list_controller.dart
import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/foundation.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/session_model.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';

class SessionListController extends ChangeNotifier {
  final FirebaseFirestore? _injectedFirestore;
  final String? _injectedTeacherId;
  bool _isDisposed = false;
  int _requestEpoch = 0;

  FirebaseFirestore get _db => _injectedFirestore ?? FirebaseFirestore.instance;

  String get _teacherId =>
      _injectedTeacherId ?? FirebaseAuth.instance.currentUser?.uid ?? '';

  List<SessionModel> _sessions = [];
  bool _isLoading = false;
  String? _errorMessage;
  DateTime _selectedDate = DateTime.now();

  List<SessionModel> get sessions => _sessions;
  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  DateTime get selectedDate => _selectedDate;

  SessionListController({
    FirebaseFirestore? firestore,
    String? teacherId,
  })  : _injectedFirestore = firestore,
        _injectedTeacherId = teacherId;

  void _safeNotifyListeners() {
    if (!_isDisposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _isDisposed = true;
    super.dispose();
  }

  void setSelectedDate(DateTime date) {
    _selectedDate = date;
    loadSessionsForDate(date);
  }

  Future<void> loadSessionsForDate(
    DateTime date, {
    bool forceServer = false,
  }) async {
    final DateTime startDate = DateTime(date.year, date.month, date.day, 0, 0, 0);
    final DateTime endDate = DateTime(date.year, date.month, date.day, 23, 59, 59);
    await loadSessionsForRange(startDate, endDate, forceServer: forceServer);
  }

  /// Truy vấn `sessions` theo `teacher_id` và lọc khoảng thời gian ở phía app
  /// để tránh yêu cầu composite index `(teacher_id, session_date)` trên Firestore.
  Query<Map<String, dynamic>> _buildTeacherQuery(String teacherId) {
    return _db
        .collection(FirestoreConstants.sessions)
        .where('teacher_id', isEqualTo: teacherId);
  }

  Future<QuerySnapshot<Map<String, dynamic>>> _getQuery(
    Query<Map<String, dynamic>> query, {
    bool forceServer = false,
  }) async {
    try {
      return await query.get(FirestoreFresh.options(forceServer: forceServer));
    } catch (_) {
      if (!forceServer) rethrow;
      return query.get();
    }
  }

  int _resolveClassSize(Map<String, dynamic>? classData) {
    if (classData == null) return 0;
    final rawSeatMap = FirestoreParsers.map(
      classData,
      ['seat_map', 'seatmap'],
    );
    if (rawSeatMap.isNotEmpty) {
      int seated = 0;
      for (final value in rawSeatMap.values) {
        if (value is Map) {
          final sid = FirestoreParsers.cleanId(value['student_id']);
          if (sid != null && sid.isNotEmpty) seated++;
        }
      }
      if (seated > 0) return seated;
    }
    return FirestoreParsers.integer(classData, ['class_size', 'students']);
  }

  Future<List<SessionModel>> _hydrateSessions(
    QuerySnapshot<Map<String, dynamic>> querySnapshot, {
    DateTime? start,
    DateTime? end,
    bool forceServer = false,
  }) async {
    if (querySnapshot.docs.isEmpty) return [];

    final Set<String> classIds = {};
    for (final doc in querySnapshot.docs) {
      final cId = FirestoreParsers.string(doc.data(), ['class_id']).trim();
      if (cId.isNotEmpty) classIds.add(cId);
    }

    final Map<String, Map<String, dynamic>> classInfoMap = {};
    final classIdList = classIds.toList();
    for (var i = 0; i < classIdList.length; i += 30) {
      final chunk = classIdList.sublist(
        i,
        i + 30 > classIdList.length ? classIdList.length : i + 30,
      );
      final classesSnap = await _getQuery(
        _db
            .collection(FirestoreConstants.classes)
            .where(FieldPath.documentId, whereIn: chunk),
        forceServer: forceServer,
      );
      for (final doc in classesSnap.docs) {
        classInfoMap[doc.id] = doc.data();
      }
    }

    final List<SessionModel> result = [];
    for (final doc in querySnapshot.docs) {
      final data = doc.data();
      if (FirestoreParsers.sessionCancelled(data)) continue; // web đã hủy tiết: không có trên lịch dạy
      final String classId = FirestoreParsers.string(data, ['class_id']).trim();
      final classData = classInfoMap[classId];
      final String className = FirestoreParsers.string(
        classData ?? const {},
        ['class_name', 'name'],
        'Lớp học',
      );
      final int classSize = _resolveClassSize(classData);

      var model = SessionModel.fromFirestore(
        doc,
        className: className,
        classSize: classSize,
      );

      if (model.room == 'N/A' && classData != null) {
        final classRoom = FirestoreParsers.string(classData, ['room']);
        if (classRoom.isNotEmpty) {
          model = model.copyWith(room: classRoom);
        }
      }

      if (start != null && end != null) {
        final t = model.startAt ?? model.dateAt;
        if (t == null || t.isBefore(start) || t.isAfter(end)) {
          continue;
        }
      }

      result.add(model);
    }

    result.sort((a, b) {
      final x = a.startAt ?? a.dateAt;
      final y = b.startAt ?? b.dateAt;
      if (x == null && y == null) return a.start.compareTo(b.start);
      if (x == null) return 1;
      if (y == null) return -1;
      return x.compareTo(y);
    });
    return result;
  }

  Future<void> loadSessionsForRange(
    DateTime? start,
    DateTime? end, {
    bool forceServer = false,
    bool silent = false,
  }) async {
    if (_isDisposed) return;
    final epoch = ++_requestEpoch;
    final showSpinner = !silent || _sessions.isEmpty;
    if (showSpinner) {
      _isLoading = true;
    }
    _errorMessage = null;
    _safeNotifyListeners();

    try {
      final teacherId = _teacherId;
      if (teacherId.isEmpty) {
        if (epoch == _requestEpoch) _sessions = [];
        return;
      }

      final querySnapshot = await _getQuery(
        _buildTeacherQuery(teacherId),
        forceServer: forceServer,
      );
      if (_isDisposed || epoch != _requestEpoch) return;
      final hydrated = await _hydrateSessions(
        querySnapshot,
        start: start,
        end: end,
        forceServer: forceServer,
      );
      if (_isDisposed || epoch != _requestEpoch) return;
      _sessions = hydrated;
      debugPrint('Đã tải ${_sessions.length} sessions');
    } catch (e) {
      if (_isDisposed || epoch != _requestEpoch) return;
      _errorMessage = 'Không thể tải danh sách buổi dạy: $e';
      debugPrint('Lỗi loadSessionsForRange: $e');
    } finally {
      if (!_isDisposed && epoch == _requestEpoch) {
        _isLoading = false;
        _safeNotifyListeners();
      }
    }
  }

  Stream<List<SessionModel>> getSessionsStreamForDate(DateTime date) {
    final String teacherId = _teacherId;
    if (teacherId.isEmpty) return Stream.value(const []);

    final DateTime startDate = DateTime(date.year, date.month, date.day, 0, 0, 0);
    final DateTime endDate = DateTime(date.year, date.month, date.day, 23, 59, 59);

    return _buildTeacherQuery(teacherId)
        .snapshots()
        .asyncMap(
          (snap) => _hydrateSessions(snap, start: startDate, end: endDate),
        );
  }
}
