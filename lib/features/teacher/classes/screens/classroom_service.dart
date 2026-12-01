import 'package:cloud_firestore/cloud_firestore.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../../../core/utils/seat_map_parser.dart';

class ClassroomService {
  static final ClassroomService _instance = ClassroomService._internal();
  final FirebaseFirestore? _injectedFirestore;

  factory ClassroomService({FirebaseFirestore? firestore}) =>
      firestore != null ? ClassroomService._internal(firestore) : _instance;

  ClassroomService._internal([this._injectedFirestore]);

  FirebaseFirestore get _firestore =>
      _injectedFirestore ?? FirebaseFirestore.instance;

  final Map<String, String> _roomCache = {};
  final Map<String, int> _studentCountCache = {};
  final Map<String, String> _studentCountSeatSig = {};

  void clearCache() {
    _roomCache.clear();
    _studentCountCache.clear();
    _studentCountSeatSig.clear();
  }

  /// Tổng số chỗ ngồi thật bằng đúng số key trong `classes.seat_map` (bao gồm cả ghế trống).
  int getClassTotalSeats(Map<String, dynamic> classData) {
    final parsed = SeatMapParser.parse(
      classData['seat_map'] ?? classData['seatmap'],
      explicitRows: FirestoreParsers.integer(classData, ['row_count', 'rows']),
      explicitCols: FirestoreParsers.integer(
        classData,
        ['column_count', 'columns'],
      ),
    );
    return parsed.totalSeats;
  }

  /// Lấy tổng sĩ số học sinh thực tế của lớp từ `classes.seat_map` hợp nhất với
  /// collection `students` (`where class_id == classId`) theo `doc/firestore_schema.json`.
  Future<int> getClassStudentCount(
    String classId,
    Map<String, dynamic> classData, {
    bool forceServer = false,
  }) async {
    final Set<String> studentIds = {};

    final parsedSeatMap = SeatMapParser.parse(
      classData['seat_map'] ?? classData['seatmap'],
    );
    for (final slot in parsedSeatMap.slots) {
      if (slot.hasStudent) {
        studentIds.add(slot.studentId!);
      }
    }

    final sortedSeatIds = studentIds.toList()..sort();
    final seatSig = sortedSeatIds.join(',');

    if (!forceServer &&
        _studentCountCache.containsKey(classId) &&
        _studentCountSeatSig[classId] == seatSig) {
      return _studentCountCache[classId]!;
    }

    bool fetchedStudentsOk = false;
    try {
      final getOpts = FirestoreFresh.options(forceServer: forceServer);
      QuerySnapshot<Map<String, dynamic>> studentsSnap;
      try {
        studentsSnap = await _firestore
            .collection(FirestoreConstants.students)
            .where('class_id', isEqualTo: classId)
            .get(getOpts);
      } catch (_) {
        if (!forceServer) rethrow;
        studentsSnap = await _firestore
            .collection(FirestoreConstants.students)
            .where('class_id', isEqualTo: classId)
            .get();
      }

      for (final doc in studentsSnap.docs) {
        studentIds.add(doc.id);
      }
      fetchedStudentsOk = true;
    } catch (_) {
      // fallback về số đếm trong seat_map nếu offline (không cache kết quả lỗi)
    }

    final count = studentIds.isNotEmpty
        ? studentIds.length
        : FirestoreParsers.integer(classData, ['class_size', 'students']);
    if (fetchedStudentsOk) {
      _studentCountCache[classId] = count;
      _studentCountSeatSig[classId] = seatSig;
    }
    return count;
  }

  /// Lấy tên phòng từ `cameras/{camera_id}.room_name` (schema chuẩn).
  Future<String> getClassroomName(
    String? roomId, {
    String? fallback,
    bool forceServer = false,
  }) async {
    final safeFallback =
        (fallback != null && fallback.trim().isNotEmpty) ? fallback.trim() : null;
    if (roomId == null || roomId.trim().isEmpty) {
      return safeFallback ?? 'Chưa cập nhật';
    }

    final cleanId = roomId.trim();

    if (!forceServer && _roomCache.containsKey(cleanId)) {
      return _roomCache[cleanId]!;
    }

    try {
      final getOpts = FirestoreFresh.options(forceServer: forceServer);
      DocumentSnapshot<Map<String, dynamic>> camDoc;
      try {
        camDoc = await _firestore
            .collection(FirestoreConstants.cameras)
            .doc(cleanId)
            .get(getOpts);
      } catch (_) {
        if (!forceServer) rethrow;
        camDoc = await _firestore
            .collection(FirestoreConstants.cameras)
            .doc(cleanId)
            .get();
      }

      if (camDoc.exists && camDoc.data() != null) {
        final data = camDoc.data()!;
        final String roomName = FirestoreParsers.string(
          data,
          ['room_name', 'camera_name', 'classroom_name'],
          safeFallback ?? cleanId,
        );
        _roomCache[cleanId] = roomName;
        return roomName;
      }
    } catch (_) {
      // fallback không cache để lần sau thử lại được
    }

    return safeFallback ?? cleanId;
  }
}
