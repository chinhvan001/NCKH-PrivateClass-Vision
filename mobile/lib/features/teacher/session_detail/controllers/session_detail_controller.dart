import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/foundation.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/session_model.dart';
import '../../../../core/models/session_student_model.dart';
import '../../../../core/models/student_model.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../shared/seat_status.dart';
import '../../shared/widgets/focus_timeline_chart.dart';

class SessionDetailController extends ChangeNotifier {
  final String sessionId;
  final FirebaseFirestore _firestore;

  SessionDetailController({required this.sessionId, FirebaseFirestore? firestore})
      : _firestore = firestore ?? FirebaseFirestore.instance {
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
  StreamSubscription? _liveSubscription;

  /// Document tiết và map ghế (session_seats) mới nhất; dựng lại danh sách
  /// khi có đủ cả hai.
  DocumentSnapshot<Map<String, dynamic>>? _sessionSnapshot;
  Map<String, dynamic>? _seatsData;
  bool _seatsLoaded = false;
  String _classId = '';

  /// Bản trực tiếp của tiết (session_live), null khi tiết chưa từng giám sát.
  Map<String, dynamic>? _live;

  /// Điểm danh đã được lưu (giáo viên bấm Lưu hoặc job báo cáo): trước đó map
  /// ghế chỉ có giá trị mặc định "có mặt".
  bool _attendanceSaved = false;

  /// Học sinh giáo viên vừa điểm danh tay trên màn này, chưa lưu.
  final Set<String> _touched = {};

  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  SessionModel? get session => _session;
  List<SessionStudentModel> get sessionStudents => _sessionStudents;
  bool get hasChanges => _hasChanges;
  bool get isSaving => _isSaving;

  int get totalStudents => _sessionStudents.length;

  /// Số học sinh theo trạng thái đang hiện trên sơ đồ.
  int countOf(SeatStatus status) =>
      _sessionStudents.where((s) => statusOf(s) == status).length;

  Map? get _liveSeats => _live?['seats'] as Map?;

  /// Camera AI đang giám sát tiết và đã thấy học sinh.
  bool get liveActive =>
      FirestoreParsers.liveStatuses.contains(_live?['session_status']) &&
      (_liveSeats?.isNotEmpty ?? false);

  /// Trạng thái một em trên sơ đồ. Đang giám sát: theo camera AI, trừ em giáo
  /// viên đã điểm danh (vắng thì luôn vắng; có mặt mà camera không thấy thì vẫn
  /// có mặt). Tiết vừa xong, chưa điểm danh và job báo cáo chưa chạy: theo điểm
  /// cả tiết của camera. Còn lại: theo điểm danh và mức tập trung đã ghi.
  SeatStatus statusOf(SessionStudentModel s) {
    if (!s.isPresent) return SeatStatus.away;
    final confirmed = _attendanceSaved || _touched.contains(s.studentId);
    final seat = _liveSeats?[s.seatId] as Map?;
    var attentive = s.isAttention;
    if (liveActive) {
      final seen = SeatStatus.parse(seat?['status']) ?? SeatStatus.away;
      if (seen != SeatStatus.away || !confirmed) return seen;
    } else if (!confirmed && (_liveSeats?.isNotEmpty ?? false)) {
      if (seat == null) return SeatStatus.away;
      // 70: ngưỡng is_attention của job báo cáo
      attentive = (seat['avg_concentration'] as num? ?? 100) >= 70;
    }
    if (attentive) return SeatStatus.focused;
    return _mostlyDrowsy(s.seatId) ? SeatStatus.drowsy : SeatStatus.distracted;
  }

  /// Điểm tập trung từ đầu tiết (%), null khi vắng hoặc chưa có điểm.
  int? percentOf(SessionStudentModel s) {
    if (statusOf(s) == SeatStatus.away) return null;
    final live = (_liveSeats?[s.seatId]?['avg_concentration'] as num?)?.round();
    return liveActive ? live : s.attentionScore?.round() ?? live;
  }

  /// Diễn biến của một ghế qua các mốc 30 s của tiết (session_live.history),
  /// cũ trước: trạng thái lúc đó và điểm tập trung 60 s gần nhất. Ghế không có
  /// trong mốc là camera không thấy em lúc đó; mốc của backend cũ không có điểm.
  List<FocusPoint> timelineOf(String seatId) => [
        for (final entry in (_live?['history'] as List? ?? const []))
          if (entry is Map && entry['at'] is Timestamp)
            (
              at: (entry['at'] as Timestamp).toDate().toLocal(),
              status: SeatStatus.values.firstWhere(
                (s) => (entry[s.name] as List?)?.contains(seatId) ?? false,
                orElse: () => SeatStatus.away,
              ),
              score: ((entry['scores'] as Map?)?[seatId] as num?)?.round(),
            ),
      ];

  /// Lúc mất tập trung, em này buồn ngủ nhiều hơn (theo các mốc 30 s của tiết).
  bool _mostlyDrowsy(String seatId) {
    int times(SeatStatus status) => (_live?['history'] as List? ?? const [])
        .where((e) => ((e as Map)[status.name] as List?)?.contains(seatId) ?? false)
        .length;
    return times(SeatStatus.drowsy) > times(SeatStatus.distracted);
  }

  /// Em camera không thấy mà giáo viên chưa điểm danh: hỏi lại khi lưu, vì map
  /// ghế vẫn đang để mặc định "có mặt".
  List<SessionStudentModel> get unconfirmedAway => _sessionStudents
      .where((s) => s.isPresent && statusOf(s) == SeatStatus.away)
      .toList();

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
    _liveSubscription?.cancel();
    super.dispose();
  }

  void _listenToSession() {
    _subscription?.cancel();
    _seatsSubscription?.cancel();
    _liveSubscription?.cancel();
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
    _liveSubscription = _firestore
        .collection(FirestoreConstants.sessionLive)
        .doc(sessionId)
        .snapshots()
        .listen((snapshot) {
      _live = snapshot.data();
      notifyListeners();
    }, onError: (Object e) {
      // Không đọc được bản trực tiếp: sơ đồ vẫn dùng được theo điểm danh
      debugPrint('Lỗi đọc session_live: $e');
    });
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
      _attendanceSaved = data['present_student'] != null;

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
    _touched.addAll(updatedStudents.map((s) => s.studentId));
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

    final status = statusOf(_sessionStudents[index]);
    if (liveActive) {
      // Đang giám sát thì mức tập trung do camera AI: chạm chỉ đổi có mặt / vắng
      final present = status == SeatStatus.away;
      updateStudentSessionData(
        studentId,
        isPresent: present,
        isAttention: present,
      );
      return;
    }

    // Tập trung -> Mất tập trung -> Vắng -> Tập trung
    updateStudentSessionData(
      studentId,
      isPresent: status == SeatStatus.focused || status == SeatStatus.away,
      isAttention: status == SeatStatus.away,
    );
  }

  void updateStudentSessionData(
    String studentId, {
    bool? isPresent, // null: giữ nguyên điểm danh (chỉ sửa ghi chú)
    bool? isAttention,
    String? note,
  }) {
    final index = _sessionStudents.indexWhere((s) => s.studentId == studentId);
    if (index == -1) return;

    final updatedStudents = List<SessionStudentModel>.from(_sessionStudents);
    final current = updatedStudents[index];
    if (isPresent != null) _touched.add(studentId);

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
    _touched.clear();
    notifyListeners();
  }

  /// Ghi chú chung của tiết, phụ huynh cả lớp thấy. Lưu riêng, không qua
  /// [saveChanges]: lưu điểm danh thì tiết chưa học bị tính là đã học.
  Future<bool> saveLessonNote(String note) async {
    try {
      await _firestore
          .collection(FirestoreConstants.sessions)
          .doc(sessionId)
          .update({'note': note.trim()});
      return true;
    } catch (e) {
      debugPrint('Lỗi lưu ghi chú của tiết: $e');
      return false;
    }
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

      // 2. Bản của phụ huynh (students/{hs}/reports/{tiết}): mỗi phụ huynh chỉ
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
      _attendanceSaved = true;
      _touched.clear();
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
