import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/foundation.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/class_model.dart';
import '../../../../core/models/session_model.dart';
import '../../../../core/models/student_model.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../../../core/utils/seat_map_parser.dart';

class ClassDetailController extends ChangeNotifier {
  final FirebaseFirestore? _injectedFirestore;
  final String? _injectedTeacherId;
  final String classId;
  bool _isDisposed = false;

  FirebaseFirestore get firestore =>
      _injectedFirestore ?? FirebaseFirestore.instance;
  FirebaseFirestore get _firestore => firestore;

  String get teacherId =>
      _injectedTeacherId ?? FirebaseAuth.instance.currentUser?.uid ?? '';

  ClassDetailController({
    required this.classId,
    FirebaseFirestore? firestore,
    String? teacherId,
  })  : _injectedFirestore = firestore,
        _injectedTeacherId = teacherId {
    init();
  }

  void _safeNotifyListeners() {
    if (!_isDisposed) {
      notifyListeners();
    }
  }

  bool _isLoading = true;
  bool _isRefreshing = false;
  int _hydrateEpoch = 0;
  String? _errorMessage;
  ClassModel? _classDetail;
  Map<String, dynamic>? _classroomData;
  Map<String, dynamic>? _teacherData;
  ParsedSeatMap _parsedSeatMap = ParsedSeatMap.empty;
  List<StudentModel> _students = [];
  List<SessionModel> _sessions = [];
  int _selectedTabIndex = 0;
  String _searchStudentQuery = '';

  StreamSubscription<DocumentSnapshot<Map<String, dynamic>>>?
      _classSubscription;
  StreamSubscription<QuerySnapshot<Map<String, dynamic>>>?
      _sessionsSubscription;

  bool get isLoading => _isLoading;
  bool get hasError => _errorMessage != null;
  String? get errorMessage => _errorMessage;
  bool get hasData => _classDetail != null;

  ClassModel? get classDetail => _classDetail;
  Map<String, dynamic>? get classroomData => _classroomData;
  Map<String, dynamic>? get teacherData => _teacherData;
  ParsedSeatMap get parsedSeatMap => _parsedSeatMap;
  List<StudentModel> get students => _students;
  List<SessionModel> get sessions => _sessions;
  int get selectedTabIndex => _selectedTabIndex;
  String get searchStudentQuery => _searchStudentQuery;

  int get totalEnrolled => _students.length;
  int get activeStudentsCount => _students.where((s) => s.isStudying).length;
  int get seatedStudentsCount => _students
      .where(
        (s) =>
            (s.row != null && s.row! > 0 && s.column != null && s.column! > 0),
      )
      .length;

  int get classroomRows {
    int rows = _parsedSeatMap.rows;
    for (final s in _students) {
      final r = s.row ?? 0;
      if (r > rows) rows = r;
    }
    return rows;
  }

  int get classroomColumns {
    int cols = _parsedSeatMap.cols;
    for (final s in _students) {
      final c = s.column ?? 0;
      if (c > cols) cols = c;
    }
    return cols;
  }

  /// Tổng số chỗ ngồi thật bằng đúng số key trong `classes.seat_map`
  /// (bao gồm cả ghế trống `student_id == null`).
  int get totalConfiguredSeats => _parsedSeatMap.totalSeats;

  String get classroomName {
    final fromCamera = FirestoreParsers.string(
      classroomData ?? const {},
      ['room_name', 'classroom_name'],
    );
    if (fromCamera.isNotEmpty) return fromCamera;
    final fromClass = classDetail?.room ?? '';
    return fromClass.isNotEmpty ? fromClass : 'Chưa cập nhật';
  }

  String get cameraName {
    final fromCamera = FirestoreParsers.string(
      classroomData ?? const {},
      ['camera_name'],
    );
    if (fromCamera.isNotEmpty) return fromCamera;
    final fromClass = _classDetail?.cameraId ?? '';
    return fromClass.isNotEmpty ? fromClass : 'Chưa cấu hình';
  }

  String get cameraStatus {
    return FirestoreParsers.string(
      classroomData ?? const {},
      ['camera_status', 'status'],
      'online',
    );
  }

  double get avgAttentionScore {
    final scored = _sessions
        .where((s) => s.held && s.avgAttentionScore > 0)
        .toList();
    if (scored.isEmpty) return 0.0;
    final total = scored.fold<double>(
      0.0,
      (acc, item) => acc + item.avgAttentionScore,
    );
    return double.parse((total / scored.length).toStringAsFixed(1));
  }

  List<StudentModel> get filteredStudents {
    if (_searchStudentQuery.trim().isEmpty) {
      return _students;
    }
    final query = _searchStudentQuery.trim().toLowerCase();
    return _students
        .where(
          (s) =>
              s.name.toLowerCase().contains(query) ||
              s.short.toLowerCase().contains(query) ||
              s.email.toLowerCase().contains(query) ||
              s.id.toLowerCase().contains(query),
        )
        .toList();
  }

  void init() {
    _isLoading = true;
    _errorMessage = null;
    _safeNotifyListeners();

    // Tải dữ liệu mới nhất trực tiếp từ server (`Source.server`), sau đó gắn stream realtime.
    refresh();
  }

  void setTabIndex(int index) {
    if (_selectedTabIndex != index) {
      _selectedTabIndex = index;
      _safeNotifyListeners();
    }
  }

  void setSearchQuery(String query) {
    _searchStudentQuery = query;
    _safeNotifyListeners();
  }

  void setSearchStudentQuery(String query) {
    _searchStudentQuery = query;
    _safeNotifyListeners();
  }

  Future<DocumentSnapshot<Map<String, dynamic>>> _getDoc(
    DocumentReference<Map<String, dynamic>> ref, {
    bool forceServer = false,
  }) async {
    try {
      return await ref.get(FirestoreFresh.options(forceServer: forceServer));
    } catch (_) {
      if (!forceServer) rethrow;
      return ref.get();
    }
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

  void _listenToClass() {
    if (_isDisposed || _classSubscription != null) return;
    _classSubscription = _firestore
        .collection(FirestoreConstants.classes)
        .doc(classId)
        .snapshots()
        .listen(
          (snapshot) => _hydrateClassSnapshot(snapshot),
          onError: (e) {
            if (_isDisposed) return;
            _errorMessage = "Lỗi kết nối lớp học: $e";
            _isLoading = false;
            _safeNotifyListeners();
          },
        );
  }

  Future<void> _hydrateClassSnapshot(
    DocumentSnapshot<Map<String, dynamic>> snapshot, {
    bool forceServer = false,
  }) async {
    if (_isDisposed) return;
    final epoch = ++_hydrateEpoch;
    if (!snapshot.exists) {
      _errorMessage = "Không tìm thấy dữ liệu lớp học";
      _isLoading = false;
      _safeNotifyListeners();
      return;
    }

    try {
      final data = snapshot.data() ?? {};

      String? roomName;
      final String camId = FirestoreParsers.string(
        data,
        ['camera_id', 'classroom_id'],
      );
      if (camId.isNotEmpty) {
        final camDoc = await _getDoc(
          _firestore.collection(FirestoreConstants.cameras).doc(camId),
          forceServer: forceServer,
        );
        if (_isDisposed || epoch != _hydrateEpoch) return;
        if (camDoc.exists && camDoc.data() != null) {
          _classroomData = camDoc.data()!;
          roomName = FirestoreParsers.string(
            _classroomData!,
            ['room_name', 'classroom_name'],
          );
        } else {
          _classroomData = null;
        }
      } else {
        _classroomData = null;
      }
      if (roomName == null || roomName.isEmpty) {
        roomName = FirestoreParsers.string(data, ['room']);
      }

      final String tId = FirestoreParsers.string(data, ['teacher_id']);
      if (tId.isNotEmpty) {
        final teacherDoc = await _getDoc(
          _firestore.collection(FirestoreConstants.teachers).doc(tId),
          forceServer: forceServer,
        );
        if (_isDisposed || epoch != _hydrateEpoch) return;
        if (teacherDoc.exists && teacherDoc.data() != null) {
          _teacherData = teacherDoc.data()!;
        } else {
          _teacherData = null;
        }
      } else {
        _teacherData = null;
      }

      // Parse toàn bộ `classes.seat_map` (kể cả ghế trống student_id == null)
      // kết hợp với kích thước từ `classes` / `cameras`.
      _parsedSeatMap = SeatMapParser.parse(
        data['seat_map'] ?? data['seatmap'],
        explicitRows: FirestoreParsers.integer(data, ['row_count', 'rows']),
        explicitCols: FirestoreParsers.integer(data, ['column_count', 'columns']),
        cameraRows: FirestoreParsers.integer(
          _classroomData ?? const {},
          ['row_number'],
        ),
        cameraCols: FirestoreParsers.integer(
          _classroomData ?? const {},
          ['column_number'],
        ),
      );

      _classDetail = ClassModel.fromFirestore(
        snapshot,
        roomName: roomName.isNotEmpty ? roomName : null,
      ).copyWith(
        rowCount: _parsedSeatMap.rows,
        columnCount: _parsedSeatMap.cols,
        totalSeats: _parsedSeatMap.totalSeats,
      );

      await _processClassSeatmap(_parsedSeatMap, forceServer: forceServer);
      if (_isDisposed || epoch != _hydrateEpoch) return;

      _isLoading = false;
      _errorMessage = null;
      _safeNotifyListeners();
    } catch (e) {
      if (_isDisposed) return;
      _errorMessage = "Lỗi xử lý dữ liệu lớp: $e";
      _isLoading = false;
      _safeNotifyListeners();
    }
  }

  Future<void> _processClassSeatmap(
    ParsedSeatMap parsedSeatMap, {
    bool forceServer = false,
  }) async {
    try {
      final Map<String, ParsedSeatSlot> studentSlots = {};

      for (final slot in parsedSeatMap.slots) {
        if (slot.hasStudent) {
          studentSlots[slot.studentId!] = slot;
        }
      }

      // Đọc học sinh theo schema chuẩn `students` (`where class_id == classId`)
      // kết hợp với các `student_id` đã xếp trong `classes.seat_map`.
      final Map<String, StudentModel> studentsById = {};
      // Web: is_active false hoặc 'paused' (Tạm nghỉ), hoặc status inactive: không còn học.
      bool isStudying(Map<String, dynamic> sData) =>
          sData['is_active'] != false &&
          sData['is_active'] != 'paused' &&
          (sData['status']?.toString().toLowerCase() ?? 'active') !=
              'inactive';
      final classStudentsSnap = await _getQuery(
        _firestore
            .collection(FirestoreConstants.students)
            .where('class_id', isEqualTo: classId),
        forceServer: forceServer,
      );

      for (final doc in classStudentsSnap.docs) {
        final slot = studentSlots[doc.id];
        studentsById[doc.id] = StudentModel.fromFirestore(
          doc,
          row: slot?.row,
          column: slot?.column,
          isStudying: isStudying(doc.data()),
        );
      }

      final missingIds = studentSlots.keys
          .where((id) => !studentsById.containsKey(id))
          .toList();

      for (var i = 0; i < missingIds.length; i += 30) {
        final chunk = missingIds.sublist(
          i,
          i + 30 > missingIds.length ? missingIds.length : i + 30,
        );

        final studentsSnap = await _getQuery(
          _firestore
              .collection(FirestoreConstants.students)
              .where(FieldPath.documentId, whereIn: chunk),
          forceServer: forceServer,
        );

        for (final doc in studentsSnap.docs) {
          // Ghế cũ của học sinh đã sang lớp khác (students.class_id quyết định lớp): bỏ qua.
          if (FirestoreParsers.cleanId(doc.data()['class_id']) != null) continue;
          final slot = studentSlots[doc.id];
          studentsById[doc.id] = StudentModel.fromFirestore(
            doc,
            row: slot?.row,
            column: slot?.column,
            isStudying: isStudying(doc.data()),
          );
        }
      }

      if (_isDisposed) return;
      final List<StudentModel> fetchedStudents = studentsById.values.toList()
        ..sort((a, b) => a.name.compareTo(b.name));
      _students = fetchedStudents;

      if (_classDetail != null) {
        _classDetail = _classDetail!.copyWith(students: _students.length);
      }

      if (_sessions.isNotEmpty) {
        _sessions = _sessions
            .map((s) => s.copyWith(size: _students.length))
            .toList();
      }
      _safeNotifyListeners();
    } catch (e) {
      debugPrint('Lỗi _processClassSeatmap: $e');
    }
  }

  void _applySessionsSnapshot(QuerySnapshot<Map<String, dynamic>> snapshot) {
    if (_isDisposed) return;
    final List<SessionModel> list = [];
    for (final doc in snapshot.docs) {
      if (FirestoreParsers.sessionCancelled(doc.data())) continue; // web đã hủy tiết
      var model = SessionModel.fromFirestore(
        doc,
        className: _classDetail?.name ?? 'Lớp học',
        classSize: _students.isNotEmpty
            ? _students.length
            : (_classDetail?.students ?? 0),
      );
      if (model.room == 'N/A' && classroomName != 'Chưa cập nhật') {
        model = model.copyWith(room: classroomName);
      }
      list.add(model);
    }

    // Sắp xếp theo thời gian thực (`startAt` / `dateAt` từ Timestamp), tránh sort chuỗi dd/MM/yyyy
    list.sort((a, b) {
      final x = a.startAt ?? a.dateAt;
      final y = b.startAt ?? b.dateAt;
      if (x == null && y == null) return b.date.compareTo(a.date);
      if (x == null) return 1;
      if (y == null) return -1;
      return y.compareTo(x);
    });
    _sessions = list;
    _safeNotifyListeners();
  }

  void _listenToSessions() {
    if (_isDisposed || _sessionsSubscription != null) return;

    final currentTeacherId = teacherId;

    _sessionsSubscription = _firestore
        .collection(FirestoreConstants.sessions)
        .where('class_id', isEqualTo: classId)
        .where('teacher_id', isEqualTo: currentTeacherId)
        .snapshots()
        .listen(
          _applySessionsSnapshot,
          onError: (e) {
            debugPrint('Lỗi listen sessions: $e');
          },
        );
  }

  Future<void> refresh() async {
    if (_isDisposed || _isRefreshing) return;
    _isRefreshing = true;
    if (_classDetail == null) {
      _isLoading = true;
      _errorMessage = null;
      _safeNotifyListeners();
    }
    try {
      final currentTeacherId = teacherId;
      final classSnap = await _getDoc(
        _firestore.collection(FirestoreConstants.classes).doc(classId),
        forceServer: true,
      );
      if (_isDisposed) return;
      await _hydrateClassSnapshot(classSnap, forceServer: true);
      if (_isDisposed) return;

      final sessionsSnap = await _getQuery(
        _firestore
            .collection(FirestoreConstants.sessions)
            .where('class_id', isEqualTo: classId)
            .where('teacher_id', isEqualTo: currentTeacherId),
        forceServer: true,
      );
      if (_isDisposed) return;
      _applySessionsSnapshot(sessionsSnap);
    } catch (e) {
      debugPrint('Lỗi refresh ClassDetailController: $e');
      if (!_isDisposed && _classDetail == null) {
        _errorMessage = 'Lỗi tải dữ liệu lớp: $e';
        _isLoading = false;
        _safeNotifyListeners();
      }
    } finally {
      _isRefreshing = false;
    }
    if (_isDisposed) return;
    _listenToClass();
    _listenToSessions();
  }

  Future<bool> updateSessionNote(String sessionId, String newNote) async {
    try {
      await _firestore
          .collection(FirestoreConstants.sessions)
          .doc(sessionId)
          .update({'note': newNote});
      return true;
    } catch (e) {
      debugPrint('Lỗi cập nhật ghi chú buổi học: $e');
      return false;
    }
  }

  @override
  void dispose() {
    _isDisposed = true;
    _classSubscription?.cancel();
    _sessionsSubscription?.cancel();
    super.dispose();
  }
}
