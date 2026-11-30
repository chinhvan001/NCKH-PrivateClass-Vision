import 'dart:async';
import 'dart:math' as math;

import 'package:firebase_auth/firebase_auth.dart';
import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/foundation.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/class_model.dart';
import '../../../../core/models/session_model.dart';
import '../../../../core/models/student_model.dart';
import '../../../../core/utils/firestore_parsers.dart';

class ClassDetailController extends ChangeNotifier {
  final FirebaseFirestore _firestore = FirebaseFirestore.instance;
  final String classId;

  ClassDetailController({required this.classId}) {
    init();
  }

  bool _isLoading = true;
  String? _errorMessage;
  ClassModel? _classDetail;
  Map<String, dynamic>? _classroomData;
  Map<String, dynamic>? _teacherData;
  List<StudentModel> _students = [];
  List<SessionModel> _sessions = [];
  int _selectedTabIndex = 0;
  String _searchStudentQuery = '';

  StreamSubscription<DocumentSnapshot>? _classSubscription;
  StreamSubscription<QuerySnapshot>? _sessionsSubscription;

  bool get isLoading => _isLoading;
  bool get hasError => _errorMessage != null;
  String? get errorMessage => _errorMessage;
  bool get hasData => _classDetail != null;

  ClassModel? get classDetail => _classDetail;
  Map<String, dynamic>? get classroomData => _classroomData;
  Map<String, dynamic>? get teacherData => _teacherData;
  List<StudentModel> get students => _students;
  List<SessionModel> get sessions => _sessions;
  int get selectedTabIndex => _selectedTabIndex;
  String get searchStudentQuery => _searchStudentQuery;

  int get totalEnrolled => _students.length;

  /// Sĩ số: số ghế có học sinh (hoặc class_size) hay số học sinh có class_id của lớp, lấy số lớn hơn.
  int get _classSize => math.max(_classDetail?.students ?? 0, _students.length);
  int get activeStudentsCount => _students.where((s) => s.isStudying).length;
  int get seatedStudentsCount => _students
      .where(
        (s) =>
            (s.row != null && s.row! > 0 && s.column != null && s.column! > 0),
      )
      .length;

  int get classroomRows => _classDetail?.rowCount ?? 5;
  int get classroomColumns => _classDetail?.columnCount ?? 8;

  String get classroomName {
    return classroomData?['room_name']?.toString() ??
        classDetail?.room ??
        'Chưa cập nhật';
  }

  String get cameraName {
    return classroomData?['camera_name']?.toString() ??
        _classDetail?.cameraId ??
        'Chưa cấu hình';
  }

  String get cameraStatus {
    return classroomData?['camera_status']?.toString() ??
        classroomData?['status']?.toString() ??
        'online';
  }

  /// Các buổi đã kết thúc của lớp (từ trước đến giờ).
  List<SessionModel> get _endedSessions =>
      _sessions.where((s) => s.isEnded && s.held).toList();

  bool get hasAttentionData => _endedSessions.isNotEmpty;

  /// Độ tập trung TB của lớp: trung bình `class_attention_score`
  /// của TẤT CẢ các buổi đã kết thúc từ trước đến giờ.
  double get avgAttentionScore {
    final ended = _endedSessions;
    if (ended.isEmpty) return 0.0;
    final total = ended.fold<double>(
      0.0,
      (acc, item) => acc + item.avgAttentionScore,
    );
    return double.parse((total / ended.length).toStringAsFixed(1));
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
              s.short.toLowerCase().contains(query),
        )
        .toList();
  }

  void init() {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    _listenToClass();
    _listenToSessions();
  }

  void setTabIndex(int index) {
    if (_selectedTabIndex != index) {
      _selectedTabIndex = index;
      notifyListeners();
    }
  }

  void setSearchQuery(String query) {
    _searchStudentQuery = query;
    notifyListeners();
  }
  void setSearchStudentQuery(String query) {
    _searchStudentQuery = query;
    notifyListeners();
  }

  void _listenToClass() {
    _classSubscription?.cancel();
    _classSubscription = _firestore
        .collection(FirestoreConstants.classes)
        .doc(classId)
        .snapshots()
        .listen(
          (snapshot) async {
            if (!snapshot.exists) {
              _errorMessage = "Không tìm thấy dữ liệu lớp học";
              _isLoading = false;
              notifyListeners();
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
                final camDoc = await _firestore
                    .collection(FirestoreConstants.cameras)
                    .doc(camId)
                    .get();
                if (camDoc.exists && camDoc.data() != null) {
                  _classroomData = camDoc.data()!;
                  roomName = _classroomData?['room_name']?.toString() ??
                      _classroomData?['camera_name']?.toString();
                }
              }

              final String tId = data['teacher_id']?.toString() ?? '';
              if (tId.isNotEmpty) {
                final teacherDoc = await _firestore
                    .collection(FirestoreConstants.teachers)
                    .doc(tId)
                    .get();
                if (teacherDoc.exists && teacherDoc.data() != null) {
                  _teacherData = teacherDoc.data()!;
                }
              }

              _classDetail =
                  ClassModel.fromFirestore(snapshot, roomName: roomName);

              await _processClassSeatmap(_classDetail!);

              _isLoading = false;
              _errorMessage = null;
              notifyListeners();
            } catch (e) {
              _errorMessage = "Lỗi xử lý dữ liệu lớp: $e";
              _isLoading = false;
              notifyListeners();
            }
          },
          onError: (e) {
            _errorMessage = "Lỗi kết nối lớp học: $e";
            _isLoading = false;
            notifyListeners();
          },
        );
  }

  Future<void> _processClassSeatmap(ClassModel classModel) async {
    try {
      final seatmap = classModel.seatmap;
      final Map<String, SeatSlotModel> studentSlots = {};

      for (final slot in seatmap.values) {
        if (slot.studentId != null && slot.studentId!.isNotEmpty) {
          studentSlots[slot.studentId!] = slot;
        }
      }

      // Học sinh của lớp: students.class_id (web gán lớp, kể cả chưa xếp chỗ)
      // cộng học sinh cũ chưa có class_id đang ngồi trong seat_map.
      final List<StudentModel> fetchedStudents = [];
      StudentModel build(DocumentSnapshot doc) {
        final slot = studentSlots[doc.id];
        final active = (doc.data() as Map<String, dynamic>?)?['is_active'];
        return StudentModel.fromFirestore(
          doc,
          row: slot?.row,
          column: slot?.column,
          isStudying: active != false && active != 'paused', // web: 'paused' là Tạm nghỉ
        );
      }

      final classStudents = await _firestore
          .collection(FirestoreConstants.students)
          .where('class_id', isEqualTo: classModel.id)
          .get();
      fetchedStudents.addAll(classStudents.docs.map(build));
      final listed = {for (final doc in classStudents.docs) doc.id};
      final List<String> studentIds =
          studentSlots.keys.where((id) => !listed.contains(id)).toList();

      for (var i = 0; i < studentIds.length; i += 30) {
        final chunk = studentIds.sublist(
          i,
          i + 30 > studentIds.length ? studentIds.length : i + 30,
        );

        final studentsSnap = await _firestore
            .collection(FirestoreConstants.students)
            .where(FieldPath.documentId, whereIn: chunk)
            .get();

        // Ghế cũ của học sinh lớp khác (students.class_id quyết định lớp): bỏ qua
        fetchedStudents.addAll(studentsSnap.docs
            .where((doc) =>
                FirestoreParsers.cleanId(doc.data()['class_id']) == null)
            .map(build));
      }

      fetchedStudents.sort((a, b) => a.name.compareTo(b.name));
      _students = fetchedStudents;
      if (_sessions.isNotEmpty) {
        _sessions = _sessions
            .map((s) => s.copyWith(
                size: _classSize))
            .toList();
      }
      notifyListeners();
    } catch (e) {
      debugPrint('Lỗi _processClassSeatmap: $e');
    }
  }

  void _listenToSessions() {
    _sessionsSubscription?.cancel();
    
    final currentTeacherId = FirebaseAuth.instance.currentUser?.uid ?? '';
    
    _sessionsSubscription = _firestore
        .collection(FirestoreConstants.sessions)
        .where('class_id', isEqualTo: classId)
        .where('teacher_id', isEqualTo: currentTeacherId)
        .snapshots()
        .listen(
          (snapshot) {
            final List<SessionModel> list = [];
            for (var doc in snapshot.docs) {
              list.add(
                SessionModel.fromFirestore(
                  doc,
                  className: _classDetail?.name ?? 'Lớp học',
                  classSize: _classSize,
                ),
              );
            }

            // Mới nhất lên đầu, buổi không có ngày xuống cuối
            list.sort((a, b) {
              final x = a.startAt ?? a.dateAt;
              final y = b.startAt ?? b.dateAt;
              if (x == null && y == null) return 0;
              if (x == null) return 1;
              if (y == null) return -1;
              return y.compareTo(x);
            });
            _sessions = list;
            notifyListeners();
          },
          onError: (e) {
            debugPrint('Lỗi listen sessions: $e');
          },
        );
  }

  Future<void> refresh() async {
    init();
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
    _classSubscription?.cancel();
    _sessionsSubscription?.cancel();
    super.dispose();
  }
}
