import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/foundation.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/session_model.dart';
import '../../../../core/models/session_student_model.dart';
import '../../../../core/models/student_model.dart';

class SessionDetailController extends ChangeNotifier {
  final String sessionId;
  final FirebaseFirestore _firestore = FirebaseFirestore.instance;

  SessionDetailController({required this.sessionId}) {
    init();
  }

  int _classroomRows = 5;
  int _classroomColumns = 8;

  int get classroomRows => _classroomRows;
  int get classroomColumns => _classroomColumns;

  bool _isLoading = true;
  String? _errorMessage;
  SessionModel? _session;
  List<SessionStudentModel> _sessionStudents = [];
  List<SessionStudentModel> _originalSessionStudents = [];
  bool _hasChanges = false;
  bool _isSaving = false;
  final Map<String, StudentModel> _studentDetails = {};
  StreamSubscription? _subscription;
  StreamSubscription? _seatsSubscription;

  /// Document tiết và map ghế (session_seats) mới nhất; dựng lại danh sách
  /// khi có đủ cả hai.
  DocumentSnapshot<Map<String, dynamic>>? _sessionSnapshot;
  Map<String, dynamic>? _seatsData;
  bool _seatsLoaded = false;
  String _classId = '';

  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  SessionModel? get session => _session;
  List<SessionStudentModel> get sessionStudents => _sessionStudents;
  bool get hasChanges => _hasChanges;
  bool get isSaving => _isSaving;

  int get totalStudents => _sessionStudents.length;
  int get presentCount => _sessionStudents.where((s) => s.isPresent).length;
  int get absentCount => _sessionStudents.where((s) => !s.isPresent).length;
  int get distractedCount =>
      _sessionStudents.where((s) => s.isPresent && !s.isAttention).length;

  void init() {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();
    _listenToSession();
  }

  @override
  void dispose() {
    _subscription?.cancel();
    _seatsSubscription?.cancel();
    super.dispose();
  }

  void _listenToSession() {
    _subscription?.cancel();
    _seatsSubscription?.cancel();
    _subscription = _firestore
        .collection(FirestoreConstants.sessions)
        .doc(sessionId)
        .snapshots()
        .listen((snapshot) {
      _sessionSnapshot = snapshot;
      _rebuild();
    }, onError: _onError);
    // Map ghế của tiết ở session_seats, không trong document tiết: phụ huynh
    // đọc được document tiết nhưng không được thấy bạn cùng lớp.
    _seatsSubscription = _firestore
        .collection(FirestoreConstants.sessionSeats)
        .doc(sessionId)
        .snapshots()
        .listen((snapshot) {
      _seatsData = snapshot.data();
      _seatsLoaded = true;
      _rebuild();
    }, onError: _onError);
  }

  void _onError(Object error) {
    _isLoading = false;
    _errorMessage = "Lỗi kết nối: $error";
    notifyListeners();
  }

  Future<void> _rebuild() async {
    final snapshot = _sessionSnapshot;
    if (snapshot == null || !_seatsLoaded) return;
    if (!snapshot.exists) {
      _isLoading = false;
      _errorMessage = "Không tìm thấy buổi học";
      notifyListeners();
      return;
    }

    try {
      final data = snapshot.data() ?? {};
      _session = SessionModel.fromFirestore(snapshot);
      _classId = data['class_id']?.toString() ?? '';

      // Build a lookup from seat key (e.g. "S01") -> {row, column} from the
      // class seatmap so we can resolve coordinates for entries without them.
      Map<String, dynamic> classSeatmap = {};
      if (_classId.isNotEmpty) {
        final classDoc = await _firestore
            .collection(FirestoreConstants.classes)
            .doc(_classId)
            .get();
        final classData = classDoc.data();
        if (classData != null) {
          _classroomRows = (classData['row_count'] as num?)?.toInt() ??
              (classData['rows'] as num?)?.toInt() ?? 5;
          _classroomColumns = (classData['column_count'] as num?)?.toInt() ??
              (classData['columns'] as num?)?.toInt() ?? 8;
          final rawSeatmap = classData['seat_map'] ?? classData['seatmap'];
          if (rawSeatmap is Map) classSeatmap = Map<String, dynamic>.from(rawSeatmap);
        }
      }

      // Tiết tạo trước khi map rời document tiết: map còn trong document tiết
      final dynamic rawMonitoredStudents =
          _seatsData?['monitored_students'] ?? data['monitored_students'];
      final loaded = <SessionStudentModel>[];
      if (rawMonitoredStudents is Map) {
        rawMonitoredStudents.forEach((seatKey, seatValue) {
          if (seatValue is Map) {
            loaded.add(_parseMonitoredEntry(
              seatKey.toString(),
              Map<String, dynamic>.from(seatValue),
              classSeatmap,
            ));
          }
        });
      }
      // Bỏ ghế trống/dữ liệu rác; giữ thay đổi chưa lưu của giáo viên
      loaded.removeWhere((s) => s.studentId.trim().isEmpty);
      if (!_hasChanges) {
        _sessionStudents = loaded;
        _originalSessionStudents = List<SessionStudentModel>.from(loaded);
      }

      await _fetchStudentDetails();

      _isLoading = false;
      notifyListeners();
    } catch (e) {
      _isLoading = false;
      _errorMessage = "Lỗi xử lý dữ liệu: $e";
      notifyListeners();
    }
  }

  /// Parse a single monitored_students entry (keyed by seatId like "S01"),
  /// resolving row/column from the class seatmap when missing from the entry.
  SessionStudentModel _parseMonitoredEntry(
    String seatKey,
    Map<String, dynamic> entryData,
    Map<String, dynamic> classSeatmap,
  ) {
    final model = SessionStudentModel.fromMapEntry(seatKey, entryData);

    // If row/column are 0 (i.e. not stored in the monitored_students entry),
    // try to resolve them from the class seatmap using the same seat key.
    if (model.row == 0 && model.column == 0 && classSeatmap.containsKey(seatKey)) {
      final seatData = classSeatmap[seatKey];
      if (seatData is Map) {
        final seatMap = Map<String, dynamic>.from(seatData);
        final resolvedRow = (seatMap['row'] as num?)?.toInt() ?? 0;
        final resolvedCol =
            (seatMap['column'] as num?)?.toInt() ??
            (seatMap['col'] as num?)?.toInt() ?? 0;
        if (resolvedRow > 0 && resolvedCol > 0) {
          return model.copyWith(row: resolvedRow, column: resolvedCol);
        }
      }
    }

    return model;
  }

  Future<void> _fetchStudentDetails() async {
    final List<String> studentIdsToFetch = _sessionStudents
        .map((s) => s.studentId)
        .where((id) => id.trim().isNotEmpty && !_studentDetails.containsKey(id))
        .toList();

    if (studentIdsToFetch.isEmpty) return;

    for (var i = 0; i < studentIdsToFetch.length; i += 30) {
      final chunk = studentIdsToFetch.sublist(
        i,
        i + 30 > studentIdsToFetch.length ? studentIdsToFetch.length : i + 30,
      );

      final studentsSnap = await _firestore
          .collection(FirestoreConstants.students)
          .where(FieldPath.documentId, whereIn: chunk)
          .get();

      for (var doc in studentsSnap.docs) {
        _studentDetails[doc.id] = StudentModel.fromFirestore(doc);
      }
    }
  }

  StudentModel? getStudentInfo(String studentId) {
    return _studentDetails[studentId];
  }

  /// Đánh dấu tất cả học sinh là có mặt (chỉ cập nhật local, chờ saveChanges)
  void markAllPresent() {
    final updatedStudents = _sessionStudents
        .map((s) => s.copyWith(isPresent: true, isAttention: true))
        .toList();
    _sessionStudents = updatedStudents;
    _hasChanges = true;
    notifyListeners();
  }

  /// Đánh dấu tất cả học sinh là vắng mặt (chỉ cập nhật local, chờ saveChanges)
  void markAllAbsent() {
    final updatedStudents = _sessionStudents
        .map((s) => s.copyWith(isPresent: false, isAttention: false))
        .toList();
    _sessionStudents = updatedStudents;
    _hasChanges = true;
    notifyListeners();
  }

  void toggleAttendance(String studentId) {
    final index = _sessionStudents.indexWhere((s) => s.studentId == studentId);
    if (index == -1) return;

    final student = _sessionStudents[index];
    final bool currentPresent = student.isPresent;
    final bool currentAttention = student.isAttention;

    bool nextPresent = currentPresent;
    bool nextAttention = currentAttention;

    // Cycle: Present & Attention -> Present & Not Attention -> Not Present -> Present & Attention
    if (currentPresent && currentAttention) {
      nextPresent = true;
      nextAttention = false;
    } else if (currentPresent && !currentAttention) {
      nextPresent = false;
      nextAttention = false;
    } else {
      nextPresent = true;
      nextAttention = true;
    }

    updateStudentSessionData(
      studentId,
      isPresent: nextPresent,
      isAttention: nextAttention,
    );
  }

  void updateStudentSessionData(
    String studentId, {
    required bool isPresent,
    bool? isAttention,
    String? note,
  }) {
    final index = _sessionStudents.indexWhere((s) => s.studentId == studentId);
    if (index == -1) return;

    final updatedStudents = List<SessionStudentModel>.from(_sessionStudents);
    final current = updatedStudents[index];

    updatedStudents[index] = current.copyWith(
      isPresent: isPresent,
      isAttention: isAttention ?? current.isAttention,
      note: note ?? current.note,
    );

    _sessionStudents = updatedStudents;
    _hasChanges = true;
    notifyListeners();
  }

  void cancelChanges() {
    _sessionStudents = List<SessionStudentModel>.from(_originalSessionStudents);
    _hasChanges = false;
    notifyListeners();
  }

  Future<bool> saveChanges() async {
    if (_isSaving) return false;
    _isSaving = true;
    notifyListeners();

    try {
      Map<String, dynamic> attendance(SessionStudentModel s) => {
            'is_present': s.isPresent,
            'is_attention': s.isAttention,
            'note': s.note,
          };

      // 1. Map ghế (session_seats) và số có mặt của tiết trong một batch. Set
      //    merge giữ field khác của từng ghế (điểm job báo cáo đã ghi).
      final seats = <String, dynamic>{
        for (final s in _sessionStudents)
          (s.seatId.isNotEmpty ? s.seatId : 'R${s.row}C${s.column}'): {
            'student_id': s.studentId,
            'row': s.row,
            'column': s.column,
            ...attendance(s),
            if (s.attentionScore != null) 'attention_score': s.attentionScore,
          },
      };
      final batch = _firestore.batch();
      batch.set(
        _firestore.collection(FirestoreConstants.sessionSeats).doc(sessionId),
        {'monitored_students': seats, 'updated_at': FieldValue.serverTimestamp()},
        SetOptions(merge: true),
      );
      batch.update(
        _firestore.collection(FirestoreConstants.sessions).doc(sessionId),
        {'present_student': _sessionStudents.where((s) => s.isPresent).length},
      );
      await batch.commit();

      // 2. Bản của phụ huynh (students2/{hs}/reports/{tiết}): mỗi phụ huynh chỉ
      //    đọc được bản của con mình; điểm camera do job báo cáo ghi. Ghi theo
      //    nhóm 5 học sinh: rules đọc hồ sơ giáo viên, tiết và map ghế cho từng
      //    document (tối đa 4 lần), một batch chỉ được 20 lần đọc.
      for (var i = 0; i < _sessionStudents.length; i += 5) {
        final records = _firestore.batch();
        for (final s in _sessionStudents.skip(i).take(5)) {
          records.set(
            _firestore
                .collection(FirestoreConstants.students)
                .doc(s.studentId)
                .collection(FirestoreConstants.reports)
                .doc(sessionId),
            {
              'session_id': sessionId,
              'class_id': _classId,
              ...attendance(s),
              'updated_at': FieldValue.serverTimestamp(),
            },
            SetOptions(merge: true),
          );
        }
        await records.commit();
      }

      _originalSessionStudents = List<SessionStudentModel>.from(
        _sessionStudents,
      );
      _hasChanges = false;
      return true;
    } on FirebaseException catch (e) {
      debugPrint("FirebaseException saving session changes: ${e.message}");
      return false;
    } catch (e) {
      debugPrint("Error saving session changes: $e");
      return false;
    } finally {
      _isSaving = false;
      notifyListeners();
    }
  }
}
