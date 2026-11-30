import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/foundation.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/session_model.dart';
import '../../../../core/models/session_student_model.dart';
import '../../../../core/models/student_model.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../../../core/utils/seat_map_parser.dart';

/// Kết quả hợp nhất sơ đồ ghế giữa `classes.seat_map` và `session_seats.monitored_students`.
class SessionSeatHydrationResult {
  const SessionSeatHydrationResult({
    required this.parsedLayout,
    required this.students,
  });

  final ParsedSeatMap parsedLayout;
  final List<SessionStudentModel> students;
}

class SessionDetailController extends ChangeNotifier {
  final String sessionId;
  final String initialClassId;
  final String initialClassName;
  final FirebaseFirestore? _injectedFirestore;
  final String? _injectedTeacherId;
  bool _isDisposed = false;

  FirebaseFirestore get _firestore =>
      _injectedFirestore ?? FirebaseFirestore.instance;

  String _resolveCurrentTeacherId() {
    final injected = _injectedTeacherId?.trim() ?? '';
    if (injected.isNotEmpty) return injected;
    return FirebaseAuth.instance.currentUser?.uid ?? '';
  }

  SessionDetailController({
    required this.sessionId,
    this.initialClassId = '',
    this.initialClassName = '',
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

  int _classroomRows = 0;
  int _classroomColumns = 0;
  int _totalSeats = 0;
  int _gridItemCount = 0;
  Set<int> _validCellIndices = {};
  String _resolvedClassId = '';
  String _resolvedClassName = '';

  int get classroomRows => _classroomRows;
  int get classroomColumns => _classroomColumns;
  int get totalSeats => _totalSeats;
  int get gridItemCount => _gridItemCount;
  Set<int> get validCellIndices => _validCellIndices;
  String get resolvedClassId => _resolvedClassId;
  String get resolvedClassName => _resolvedClassName;

  bool _isLoading = true;
  String? _errorMessage;
  SessionModel? _session;
  List<SessionStudentModel> _sessionStudents = [];
  List<SessionStudentModel> _originalSessionStudents = [];
  bool _hasChanges = false;
  bool _isSaving = false;
  final Map<String, StudentModel> _studentDetails = {};
  Set<String> _seatedStudentIds = {};
  StreamSubscription<DocumentSnapshot<Map<String, dynamic>>>? _subscription;
  int _hydrateEpoch = 0;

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
    _safeNotifyListeners();
    refresh();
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

  Future<void> refresh() async {
    if (_isDisposed) return;
    try {
      final snapshot = await _getDoc(
        _firestore.collection(FirestoreConstants.sessions).doc(sessionId),
        forceServer: true,
      );
      if (_isDisposed) return;
      await _hydrateSessionSnapshot(snapshot, forceServer: true);
    } catch (e) {
      debugPrint('Lỗi refresh SessionDetailController: $e');
    }
    if (_isDisposed) return;
    _listenToSession();
  }

  @override
  void dispose() {
    _isDisposed = true;
    _subscription?.cancel();
    super.dispose();
  }

  void _listenToSession() {
    if (_isDisposed || _subscription != null) return;
    _subscription = _firestore
        .collection(FirestoreConstants.sessions)
        .doc(sessionId)
        .snapshots()
        .listen(
          (snapshot) => _hydrateSessionSnapshot(snapshot),
          onError: (error) {
            if (_isDisposed) return;
            _isLoading = false;
            _errorMessage = "Lỗi kết nối: $error";
            _safeNotifyListeners();
          },
        );
  }

  /// Hợp nhất toàn bộ `classes.seat_map` (khung ghế & học sinh gốc) với
  /// `session_seats.monitored_students` (trạng thái điểm danh / giám sát của phiên).
  ///
  /// - Luôn giữ toàn bộ ghế từ `classes.seat_map` (kể cả ghế trống `student_id == null`).
  /// - Khi `monitoredStudents` null/rỗng (buổi chưa diễn ra hoặc chưa có `session_seats`):
  ///   dùng trực tiếp `classes.seat_map` qua `SeatMapParser.parse(...)` làm sơ đồ mặc định.
  /// - Không làm mất `student_id`, `row`, `column` từ `classes.seat_map` nếu bản ghi
  ///   `monitored_students` để trống, đồng thời không sinh trùng học sinh nếu học sinh đã
  ///   được ghi ở ghế khác trong `monitored_students`.
  static SessionSeatHydrationResult buildSessionSeatLayout({
    required Map<String, dynamic> classSeatmap,
    Map<String, dynamic>? monitoredStudents,
    int explicitRows = 0,
    int explicitCols = 0,
    int cameraRows = 0,
    int cameraCols = 0,
  }) {
    final incomingMap = monitoredStudents ?? const <String, dynamic>{};

    final monitoredStudentIds = <String>{};
    for (final v in incomingMap.values) {
      if (v is Map) {
        final sid = FirestoreParsers.cleanId(v['student_id']);
        if (sid != null) monitoredStudentIds.add(sid);
      }
    }

    final Map<String, dynamic> mergedSeatSources = {};

    // 1. Nền: toàn bộ các ghế từ `classes.seat_map` (bao gồm cả ghế trống student_id == null)
    for (final e in classSeatmap.entries) {
      final k = e.key.toString();
      final base = e.value is Map
          ? Map<String, dynamic>.from(e.value as Map)
          : <String, dynamic>{};
      final baseSid = FirestoreParsers.cleanId(base['student_id']);
      if (baseSid != null &&
          monitoredStudentIds.contains(baseSid) &&
          !incomingMap.containsKey(k)) {
        // Học sinh này đã nằm ở một ghế khác trong `monitored_students` của phiên ->
        // giữ nguyên ô ghế trên lưới nhưng bỏ student_id để tránh trùng lặp.
        base['student_id'] = null;
      }
      mergedSeatSources[k] = base;
    }

    // 2. Phủ dữ liệu điểm danh / giám sát của phiên (`session_seats.monitored_students`)
    for (final e in incomingMap.entries) {
      final k = e.key.toString();
      final existing = mergedSeatSources[k] is Map
          ? Map<String, dynamic>.from(mergedSeatSources[k] as Map)
          : <String, dynamic>{};
      final incoming = e.value is Map
          ? Map<String, dynamic>.from(e.value as Map)
          : <String, dynamic>{};

      final incomingSid = FirestoreParsers.cleanId(incoming['student_id']);
      final existingSid = FirestoreParsers.cleanId(existing['student_id']);
      final resolvedSid = incomingSid ??
          ((existingSid != null && !monitoredStudentIds.contains(existingSid))
              ? existingSid
              : null);

      mergedSeatSources[k] = {
        ...existing,
        ...incoming,
        'student_id': resolvedSid,
        if (FirestoreParsers.integer(incoming, ['row']) <= 0 &&
            FirestoreParsers.integer(existing, ['row']) > 0)
          'row': existing['row'],
        if (FirestoreParsers.integer(incoming, ['column', 'col']) <= 0 &&
            FirestoreParsers.integer(existing, ['column', 'col']) > 0)
          'column': existing['column'] ?? existing['col'],
      };
    }

    final parsedLayout = SeatMapParser.parse(
      mergedSeatSources,
      explicitRows: explicitRows,
      explicitCols: explicitCols,
      cameraRows: cameraRows,
      cameraCols: cameraCols,
    );

    final List<SessionStudentModel> students = [];
    for (final entry in parsedLayout.slotsByKey.entries) {
      final keyStr = entry.key;
      final resolvedSlot = entry.value;
      if (!resolvedSlot.hasStudent) continue;

      final mergedEntry = mergedSeatSources[keyStr] is Map
          ? Map<String, dynamic>.from(mergedSeatSources[keyStr] as Map)
          : <String, dynamic>{};

      students.add(
        _parseMonitoredEntryStatic(
          keyStr,
          mergedEntry,
          classSeatmap,
          resolvedSlot: resolvedSlot,
        ),
      );
    }

    return SessionSeatHydrationResult(
      parsedLayout: parsedLayout,
      students: students,
    );
  }

  Future<DocumentSnapshot<Map<String, dynamic>>?> _resolveClassDocument(
    Map<String, dynamic> sessionData, {
    required bool forceServer,
  }) async {
    String classId = FirestoreParsers.string(sessionData, ['class_id']);
    if (classId.isEmpty) {
      classId = initialClassId.trim();
    }

    if (classId.isNotEmpty) {
      try {
        final classDoc = await _getDoc(
          _firestore.collection(FirestoreConstants.classes).doc(classId),
          forceServer: forceServer,
        );
        if (classDoc.exists && classDoc.data() != null) {
          return classDoc;
        }
      } catch (e) {
        debugPrint('Không đọc được classes/$classId: $e');
      }
    }

    // Fallback: tra ngược theo `teacher_id` + `class_name` khi session thiếu `class_id`
    final targetClassName = FirestoreParsers.string(
      sessionData,
      ['class_name'],
      initialClassName,
    ).trim();
    String teacherId = FirestoreParsers.string(sessionData, ['teacher_id']).trim();
    if (teacherId.isEmpty) {
      teacherId = _resolveCurrentTeacherId();
    }

    if (teacherId.isNotEmpty && targetClassName.isNotEmpty) {
      try {
        final snap = await _getQuery(
          _firestore
              .collection(FirestoreConstants.classes)
              .where('teacher_id', isEqualTo: teacherId),
          forceServer: forceServer,
        );
        for (final doc in snap.docs) {
          final name = FirestoreParsers.string(
            doc.data(),
            ['class_name', 'name'],
          ).trim();
          if (name.toLowerCase() == targetClassName.toLowerCase()) {
            return doc;
          }
        }
      } catch (e) {
        debugPrint('Không tra được lớp theo tên "$targetClassName": $e');
      }
    }

    return null;
  }

  Future<void> _hydrateSessionSnapshot(
    DocumentSnapshot<Map<String, dynamic>> snapshot, {
    bool forceServer = false,
  }) async {
    if (_isDisposed) return;
    final epoch = ++_hydrateEpoch;
    if (!snapshot.exists) {
      _isLoading = false;
      _errorMessage = "Không tìm thấy buổi học";
      _safeNotifyListeners();
      return;
    }

    try {
      final data = snapshot.data() ?? {};
      _session = SessionModel.fromFirestore(snapshot);

      Map<String, dynamic> classSeatmap = {};
      int explicitRows = 0;
      int explicitCols = 0;
      int cameraRows = 0;
      int cameraCols = 0;

      // Luôn tải `classes/{classId}` làm nguồn khung sơ đồ chỗ ngồi mặc định (khớp 100% ClassDetail).
      final classDoc = await _resolveClassDocument(
        data,
        forceServer: forceServer,
      );
      if (_isDisposed || epoch != _hydrateEpoch) return;
      if (classDoc != null && classDoc.exists && classDoc.data() != null) {
        _resolvedClassId = classDoc.id;
        final classData = classDoc.data()!;
        _resolvedClassName = FirestoreParsers.string(
          classData,
          ['class_name', 'name'],
          initialClassName,
        );
        explicitRows =
            FirestoreParsers.integer(classData, ['row_count', 'rows']);
        explicitCols =
            FirestoreParsers.integer(classData, ['column_count', 'columns']);
        classSeatmap = FirestoreParsers.map(
          classData,
          ['seat_map', 'seatmap'],
        );

        final camId = FirestoreParsers.string(
          classData,
          ['camera_id', 'classroom_id'],
        );
        if (camId.isNotEmpty) {
          try {
            final camDoc = await _getDoc(
              _firestore.collection(FirestoreConstants.cameras).doc(camId),
              forceServer: forceServer,
            );
            if (camDoc.exists && camDoc.data() != null) {
              final camData = camDoc.data()!;
              cameraRows = FirestoreParsers.integer(camData, ['row_number']);
              cameraCols = FirestoreParsers.integer(camData, ['column_number']);
            }
          } catch (e) {
            debugPrint('Không đọc được cameras/$camId: $e');
          }
        }
      } else {
        _resolvedClassId = FirestoreParsers.string(
          data,
          ['class_id'],
          initialClassId,
        );
        _resolvedClassName = FirestoreParsers.string(
          data,
          ['class_name'],
          initialClassName,
        );
      }

      // Ưu tiên 1 (Schema chuẩn): `session_seats/{sessionId}.monitored_students`
      // (Bọc try/catch riêng để nếu chưa có document hoặc offline vẫn fallback mượt về `classes.seat_map`).
      Map<String, dynamic>? rawMonitoredStudents;
      _seatedStudentIds = {};
      try {
        final seatDoc = await _getDoc(
          _firestore.collection(FirestoreConstants.sessionSeats).doc(sessionId),
          forceServer: forceServer,
        );
        if (_isDisposed || epoch != _hydrateEpoch) return;
        if (seatDoc.exists && seatDoc.data() != null) {
          final seatData = seatDoc.data()!;
          if (seatData['student_ids'] is List) {
            _seatedStudentIds = (seatData['student_ids'] as List)
                .map((e) => FirestoreParsers.cleanId(e))
                .whereType<String>()
                .toSet();
          }
          final seatMonitored = FirestoreParsers.map(
            seatData,
            ['monitored_students'],
          );
          if (seatMonitored.isNotEmpty) {
            rawMonitoredStudents = seatMonitored;
          }
        }
      } catch (e) {
        debugPrint('Không đọc được session_seats/$sessionId: $e');
      }

      // Ưu tiên 2: `session_results/{sessionId}.result_map`
      if (rawMonitoredStudents == null) {
        try {
          final resultDoc = await _getDoc(
            _firestore
                .collection(FirestoreConstants.sessionResults)
                .doc(sessionId),
            forceServer: forceServer,
          );
          if (resultDoc.exists && resultDoc.data() != null) {
            final resMap = FirestoreParsers.map(
              resultDoc.data()!,
              ['result_map'],
            );
            if (resMap.isNotEmpty) {
              rawMonitoredStudents = resMap;
            }
          }
        } catch (e) {
          debugPrint('Không đọc được session_results/$sessionId: $e');
        }
      }

      // Ưu tiên 3: trường `monitored_students` trực tiếp trên session doc (dữ liệu legacy nếu có)
      if (rawMonitoredStudents == null) {
        final docMap = FirestoreParsers.map(
          data,
          ['monitored_students', 'mnoitored_student', 'monitored_student'],
        );
        if (docMap.isNotEmpty) {
          rawMonitoredStudents = docMap;
        }
      }

      // Hợp nhất 100% khung `classes.seat_map` với dữ liệu phiên (nếu có).
      // Khi `rawMonitoredStudents` null/rỗng -> hiển thị nguyên vẹn sơ đồ từ `classes.seat_map`.
      final hydrated = buildSessionSeatLayout(
        classSeatmap: classSeatmap,
        monitoredStudents: rawMonitoredStudents,
        explicitRows: explicitRows,
        explicitCols: explicitCols,
        cameraRows: cameraRows,
        cameraCols: cameraCols,
      );

      _classroomRows = hydrated.parsedLayout.rows;
      _classroomColumns = hydrated.parsedLayout.cols;
      _totalSeats = hydrated.parsedLayout.totalSeats;
      _gridItemCount = hydrated.parsedLayout.gridItemCount;
      _validCellIndices = hydrated.parsedLayout.validCellIndices;

      if (!_hasChanges) {
        _sessionStudents = hydrated.students;
        _originalSessionStudents =
            List<SessionStudentModel>.from(hydrated.students);
      }

      await _fetchStudentDetails(forceServer: forceServer);
      if (_isDisposed) return;

      _isLoading = false;
      _errorMessage = null;
      _safeNotifyListeners();
    } catch (e) {
      if (_isDisposed) return;
      _isLoading = false;
      _errorMessage = "Lỗi xử lý dữ liệu: $e";
      _safeNotifyListeners();
    }
  }

  /// Parse 1 ghế đã hợp nhất giữa `classes.seat_map` và `monitored_students`.
  static SessionStudentModel _parseMonitoredEntryStatic(
    String seatKey,
    Map<String, dynamic> entryData,
    Map<String, dynamic> classSeatmap, {
    ParsedSeatSlot? resolvedSlot,
  }) {
    String? sid = FirestoreParsers.cleanId(entryData['student_id']);
    int row = FirestoreParsers.integer(entryData, ['row']);
    int col = FirestoreParsers.integer(entryData, ['column', 'col']);

    if (classSeatmap.containsKey(seatKey)) {
      final seatData = classSeatmap[seatKey];
      if (seatData is Map) {
        final seatMap = Map<String, dynamic>.from(seatData);
        if (sid == null || sid.isEmpty) {
          sid = FirestoreParsers.cleanId(seatMap['student_id']);
        }
        if (row == 0) row = FirestoreParsers.integer(seatMap, ['row']);
        if (col == 0) {
          col = FirestoreParsers.integer(seatMap, ['column', 'col']);
        }
      }
    }
    if (row <= 0 && resolvedSlot != null) row = resolvedSlot.row;
    if (col <= 0 && resolvedSlot != null) col = resolvedSlot.column;

    final String statusStr =
        FirestoreParsers.string(entryData, ['status']).toLowerCase();
    final bool hasExplicitPresent = entryData['is_present'] is bool;
    bool isPresent = entryData['is_present'] == true;
    bool isAttention = isPresent ? (entryData['is_attention'] != false) : false;
    final rawScore =
        entryData['attention_score'] ?? entryData['concentration'];
    final double? attentionScore = rawScore is num
        ? rawScore.toDouble()
        : (rawScore is String ? double.tryParse(rawScore.trim()) : null);

    // Chỉ suy luận từ `status` (như `session_results.result_map` không có boolean)
    // khi không có trường `is_present` tường minh, tránh `status` cũ ghi đè ngược điểm danh GV vừa lưu.
    if (!hasExplicitPresent) {
      if (statusStr == 'focused') {
        isPresent = true;
        isAttention = true;
      } else if (statusStr == 'distracted' || statusStr == 'drowsy') {
        isPresent = true;
        isAttention = false;
      } else if (statusStr == 'away' || statusStr == 'absent') {
        isPresent = false;
        isAttention = false;
      }
    }

    return SessionStudentModel(
      seatId: seatKey,
      studentId: sid ?? '',
      row: row,
      column: col,
      isPresent: isPresent,
      isAttention: isAttention,
      attentionScore: attentionScore,
      note: entryData['note']?.toString() ?? '',
    );
  }

  Future<void> _fetchStudentDetails({bool forceServer = false}) async {
    final List<String> studentIdsToFetch = _sessionStudents
        .map((s) => s.studentId)
        .where((id) => id.trim().isNotEmpty && !_studentDetails.containsKey(id))
        .toSet()
        .toList();

    if (studentIdsToFetch.isEmpty) return;

    for (var i = 0; i < studentIdsToFetch.length; i += 30) {
      final chunk = studentIdsToFetch.sublist(
        i,
        i + 30 > studentIdsToFetch.length ? studentIdsToFetch.length : i + 30,
      );

      try {
        final studentsSnap = await _getQuery(
          _firestore
              .collection(FirestoreConstants.students)
              .where(FieldPath.documentId, whereIn: chunk),
          forceServer: forceServer,
        );

        for (final doc in studentsSnap.docs) {
          _studentDetails[doc.id] = StudentModel.fromFirestore(doc);
        }
      } catch (e) {
        debugPrint('Không tải được chi tiết học sinh chunk: $e');
      }
    }
  }

  StudentModel? getStudentInfo(String studentId) {
    return _studentDetails[studentId];
  }

  /// Đánh dấu tất cả học sinh là có mặt (chỉ cập nhật local, chờ saveChanges)
  void markAllPresent() {
    if (_isLoading || _sessionStudents.isEmpty) return;
    final updatedStudents = _sessionStudents
        .map((s) => s.copyWith(isPresent: true, isAttention: true))
        .toList();
    _sessionStudents = updatedStudents;
    _hasChanges = true;
    _safeNotifyListeners();
  }

  /// Đánh dấu tất cả học sinh là vắng mặt (chỉ cập nhật local, chờ saveChanges)
  void markAllAbsent() {
    if (_isLoading || _sessionStudents.isEmpty) return;
    final updatedStudents = _sessionStudents
        .map((s) => s.copyWith(isPresent: false, isAttention: false))
        .toList();
    _sessionStudents = updatedStudents;
    _hasChanges = true;
    _safeNotifyListeners();
  }

  void toggleAttendance(String studentId) {
    if (_isSaving) return;
    final index = _sessionStudents.indexWhere((s) => s.studentId == studentId);
    if (index == -1) return;

    final student = _sessionStudents[index];
    final bool currentPresent = student.isPresent;
    final bool currentAttention = student.isAttention;

    bool nextPresent = currentPresent;
    bool nextAttention = currentAttention;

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
    if (_isSaving) return;
    final index = _sessionStudents.indexWhere((s) => s.studentId == studentId);
    if (index == -1) return;

    final updatedStudents = List<SessionStudentModel>.from(_sessionStudents);
    final current = updatedStudents[index];

    updatedStudents[index] = current.copyWith(
      isPresent: isPresent,
      isAttention: isAttention ?? (isPresent ? current.isAttention : false),
      note: note ?? current.note,
    );

    _sessionStudents = updatedStudents;
    _hasChanges = true;
    _safeNotifyListeners();
  }

  void cancelChanges() {
    if (_isSaving) return;
    _sessionStudents = List<SessionStudentModel>.from(_originalSessionStudents);
    _hasChanges = false;
    _safeNotifyListeners();
  }

  Future<bool> saveChanges() async {
    if (_isSaving || _isLoading || _sessionStudents.isEmpty) return false;
    _isSaving = true;
    _safeNotifyListeners();

    try {
      final int updatedPresentCount = _sessionStudents
          .where((s) => s.isPresent)
          .length;

      final Map<String, dynamic> monitoredMap = {};
      for (final s in _sessionStudents) {
        final key = s.seatId.isNotEmpty ? s.seatId : 'R${s.row}C${s.column}';
        final effectiveAttention = s.isPresent ? s.isAttention : false;
        monitoredMap[key] = {
          'student_id': s.studentId,
          'row': s.row,
          'column': s.column,
          'is_present': s.isPresent,
          'is_attention': effectiveAttention,
          'status': !s.isPresent
              ? 'absent'
              : (effectiveAttention ? 'focused' : 'distracted'),
          'attention_score': s.attentionScore?.round(),
          'note': s.note,
        };
      }

      // Lưu batch tuân thủ 100% `firestore.rules`:
      // 1. `sessions/{sessionId}` chỉ cập nhật `present_student`
      // 2. `session_seats/{sessionId}` chỉ cập nhật `monitored_students` + `updated_at`
      // 3. `students/{studentId}/reports/{sessionId}` đồng bộ điểm danh cho HS thuộc `student_ids`
      final batch = _firestore.batch();
      batch.update(
        _firestore.collection(FirestoreConstants.sessions).doc(sessionId),
        {'present_student': updatedPresentCount},
      );
      batch.set(
        _firestore.collection(FirestoreConstants.sessionSeats).doc(sessionId),
        {
          'monitored_students': monitoredMap,
          'updated_at': FieldValue.serverTimestamp(),
        },
        SetOptions(merge: true),
      );

      final classId = _resolvedClassId.isNotEmpty
          ? _resolvedClassId
          : (_session?.classId ?? '');
      for (final s in _sessionStudents) {
        if (s.studentId.isEmpty || !_seatedStudentIds.contains(s.studentId)) {
          continue;
        }
        final reportRef = _firestore
            .collection(FirestoreConstants.students)
            .doc(s.studentId)
            .collection(FirestoreConstants.reports)
            .doc(sessionId);
        batch.set(
          reportRef,
          {
            'session_id': sessionId,
            'class_id': classId,
            'is_present': s.isPresent,
            'is_attention': s.isPresent ? s.isAttention : false,
            'note': s.note,
            'updated_at': FieldValue.serverTimestamp(),
          },
          SetOptions(merge: true),
        );
      }

      await batch.commit();
      if (_isDisposed) return true;

      _originalSessionStudents = List<SessionStudentModel>.from(
        _sessionStudents,
      );
      _hasChanges = false;
      // Nạp lại ngay dữ liệu mới nhất từ server sau khi ghi để UI đồng bộ 100%
      await refresh();
      return true;
    } on FirebaseException catch (e) {
      debugPrint("FirebaseException saving session changes: ${e.message}");
      return false;
    } catch (e) {
      debugPrint("Error saving session changes: $e");
      return false;
    } finally {
      _isSaving = false;
      _safeNotifyListeners();
    }
  }
}
