import 'package:cloud_firestore/cloud_firestore.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../../../core/utils/seat_map_parser.dart';
import 'seat_models.dart';
import 'seating_save_validator.dart';

/// Ném ra khi giáo viên hiện tại không phải chủ sở hữu (`teacher_id`) của
/// lớp đang mở. Chỉ là lớp bảo vệ ở tầng ứng dụng, Firestore Security Rules
/// trên `classes`/`students` vẫn PHẢI tự kiểm tra teacher_id.
class ClassAccessDeniedException implements Exception {
  const ClassAccessDeniedException(this.classId);

  final String classId;

  @override
  String toString() => 'Không có quyền truy cập lớp học "$classId".';
}

/// Ném ra khi giáo viên không là `teacher_id` của lớp nào trong `classes`.
class NoClassFoundException implements Exception {
  const NoClassFoundException();

  @override
  String toString() => 'Không tìm thấy lớp học nào của giáo viên này.';
}

/// Thông tin lớp: kích thước ma trận lấy từ `classes.row_count/column_count`.
class ClassInfo {
  const ClassInfo({
    required this.className,
    required this.roomName,
    required this.rows,
    required this.cols,
  });

  final String className;
  final String roomName;
  final int rows;
  final int cols;

  static const fallback = ClassInfo(
    className: 'Lớp học',
    roomName: 'Chưa cập nhật',
    rows: 0,
    cols: 0,
  );
}

/// Toàn bộ dữ liệu màn hình cần, phát ra mỗi khi document lớp thay đổi.
class ClassSeatData {
  const ClassSeatData({
    required this.info,
    required this.entries,
    required this.roster,
    required this.lockedCells,
    this.totalSeats = 0,
    this.gridItemCount = 0,
    this.validCellIndices = const {},
    this.seatKeysByIndex = const {},
    this.hasSeatMapEntries = false,
  });

  final ClassInfo info;

  /// Các ghế có student_id trong seat_map.
  final List<SeatEntry> entries;

  /// Roster = các student_id xuất hiện trong seat_map + students.class_id (sắp theo id),
  /// kèm tên lấy từ `students`.
  final List<SeatStudent> roster;

  /// Chỉ số ô (theo hàng, từ 0) của các ghế có `status == "locked"`.
  /// Ghế khóa không xếp được học sinh và được giữ nguyên khi lưu.
  final Set<int> lockedCells;

  /// Tổng số chỗ ngồi thực tế có trong `classes.seat_map` (bao gồm cả ghế trống `student_id == null`).
  final int totalSeats;

  /// Số ô cần dựng cho `GridView` (vd: 64 phần tử -> 64, 65 phần tử -> 65, không sinh ô dư).
  final int gridItemCount;

  /// Tập chỉ số ô hợp lệ (0-based) tương ứng với các phần tử thật trong `seat_map`.
  final Set<int> validCellIndices;

  /// Ánh xạ chỉ số ô (0-based) -> key gốc trong `classes.seat_map` (vd: `"S01"`).
  final Map<int, String> seatKeysByIndex;

  /// true khi `classes.seat_map` có ít nhất 1 phần tử (kể cả ghế trống `student_id == null`).
  final bool hasSeatMapEntries;
}

/// Gom toàn bộ thao tác Firestore của màn hình Sơ đồ chỗ ngồi.
class SeatingManagerRepository {
  SeatingManagerRepository({FirebaseFirestore? firestore})
      : _injectedFirestore = firestore;

  final FirebaseFirestore? _injectedFirestore;

  FirebaseFirestore get _firestore =>
      _injectedFirestore ?? FirebaseFirestore.instance;

  // Cache họ tên theo student_id - xóa trắng khi reload từ server.
  final Map<String, String?> _nameCache = {};

  void clearCache() => _nameCache.clear();

  DocumentReference<Map<String, dynamic>> _classRef(String classId) =>
      _firestore.collection(FirestoreConstants.classes).doc(classId);

  Future<String> findClassIdByTeacher(
    String teacherId, {
    bool forceServer = false,
  }) async {
    final opts = FirestoreFresh.options(forceServer: forceServer);
    QuerySnapshot<Map<String, dynamic>> snap;
    try {
      snap = await _firestore
          .collection(FirestoreConstants.classes)
          .where('teacher_id', isEqualTo: teacherId)
          .get(opts);
    } catch (_) {
      if (!forceServer) rethrow;
      snap = await _firestore
          .collection(FirestoreConstants.classes)
          .where('teacher_id', isEqualTo: teacherId)
          .get();
    }

    if (snap.docs.isEmpty) throw const NoClassFoundException();

    final ids = snap.docs.map((d) => d.id).toList()..sort();
    return ids.first;
  }

  /// Ép lấy lại dữ liệu lớp + `seat_map` + tên học sinh từ server (`Source.server`),
  /// có fallback về cache nếu thiết bị đang offline.
  Future<ClassSeatData> fetchClassSeatFromServer(
    String classId, {
    required String teacherId,
  }) async {
    _nameCache.clear();
    DocumentSnapshot<Map<String, dynamic>> doc;
    try {
      doc = await _classRef(classId).get(FirestoreFresh.serverOnly);
    } catch (_) {
      doc = await _classRef(classId).get();
    }
    return _resolve(doc, teacherId, forceServer: true);
  }

  /// Stream dữ liệu lớp + sơ đồ. [teacherId] PHẢI khớp `teacher_id`, nếu không
  /// stream báo [ClassAccessDeniedException].
  Stream<ClassSeatData> classSeatStream(
    String classId, {
    required String teacherId,
  }) {
    return _classRef(classId)
        .snapshots()
        .asyncMap((doc) => _resolve(doc, teacherId));
  }

  Future<ClassSeatData> _resolve(
    DocumentSnapshot<Map<String, dynamic>> doc,
    String teacherId, {
    bool forceServer = false,
  }) async {
    final data = doc.data();
    if (!doc.exists || data == null) {
      return const ClassSeatData(
        info: ClassInfo.fallback,
        entries: [],
        roster: [],
        lockedCells: {},
      );
    }

    // Thiếu teacher_id -> mặc định TỪ CHỐI.
    final classTeacherId = FirestoreParsers.cleanId(data['teacher_id']);
    if (classTeacherId == null || classTeacherId != teacherId) {
      throw ClassAccessDeniedException(doc.id);
    }

    final explicitRows = FirestoreParsers.integer(data, ['row_count', 'rows']);
    final explicitCols = FirestoreParsers.integer(data, ['column_count', 'columns']);
    int cameraRows = 0;
    int cameraCols = 0;
    String roomName = FirestoreParsers.string(data, ['room']);

    final camId = FirestoreParsers.string(data, ['camera_id', 'classroom_id']);
    if (camId.isNotEmpty) {
      try {
        final opts = FirestoreFresh.options(forceServer: forceServer);
        DocumentSnapshot<Map<String, dynamic>> camDoc;
        try {
          camDoc = await _firestore
              .collection(FirestoreConstants.cameras)
              .doc(camId)
              .get(opts);
        } catch (_) {
          if (!forceServer) rethrow;
          camDoc = await _firestore
              .collection(FirestoreConstants.cameras)
              .doc(camId)
              .get();
        }
        if (camDoc.exists && camDoc.data() != null) {
          final camData = camDoc.data()!;
          cameraRows = FirestoreParsers.integer(camData, ['row_number']);
          cameraCols = FirestoreParsers.integer(camData, ['column_number']);
          final camRoom = FirestoreParsers.string(
            camData,
            ['room_name', 'camera_name'],
          );
          if (camRoom.isNotEmpty) {
            roomName = camRoom;
          }
        }
      } catch (_) {
        // giữ nguyên giá trị đọc được từ `classes`
      }
    }

    // Parse TOÀN BỘ phần tử trong `classes.seat_map` (bao gồm cả ghế trống `student_id == null`).
    final rawSeatMap = data['seat_map'] ?? data['seatmap'];
    final parsed = SeatMapParser.parse(
      rawSeatMap,
      explicitRows: explicitRows,
      explicitCols: explicitCols,
      cameraRows: cameraRows,
      cameraCols: cameraCols,
    );

    final info = ClassInfo(
      className: FirestoreParsers.string(data, ['class_name', 'name'], 'Lớp học'),
      roomName: roomName.isNotEmpty ? roomName : 'Chưa cập nhật',
      rows: parsed.rows,
      cols: parsed.cols,
    );

    final entries = <SeatEntry>[];
    final lockedCells = <int>{};
    for (final slot in parsed.slots) {
      if (slot.isLocked) {
        if (parsed.cols > 0) {
          final idx = (slot.row - 1) * parsed.cols + (slot.column - 1);
          if (idx >= 0) lockedCells.add(idx);
        }
        continue;
      }
      if (slot.hasStudent) {
        entries.add(
          SeatEntry(
            studentId: slot.studentId!,
            row: slot.row,
            column: slot.column,
          ),
        );
      }
    }
    final idSet = <String>{for (final e in entries) e.studentId};

    // Hợp nhất danh sách học sinh thuộc lớp từ collection `students` (`class_id == doc.id`)
    // để đảm bảo sĩ số và roster luôn đủ kể cả khi `seat_map` còn trống.
    try {
      final opts = FirestoreFresh.options(forceServer: forceServer);
      QuerySnapshot<Map<String, dynamic>> classStudentsSnap;
      try {
        classStudentsSnap = await _firestore
            .collection(FirestoreConstants.students)
            .where('class_id', isEqualTo: doc.id)
            .get(opts);
      } catch (_) {
        if (!forceServer) rethrow;
        classStudentsSnap = await _firestore
            .collection(FirestoreConstants.students)
            .where('class_id', isEqualTo: doc.id)
            .get();
      }
      for (final d in classStudentsSnap.docs) {
        idSet.add(d.id);
        final fullName = FirestoreParsers.string(
          d.data(),
          ['full_name', 'fullname', 'student_name', 'name'],
        );
        _nameCache[d.id] = fullName.isNotEmpty ? fullName : null;
      }
    } catch (_) {
      // fallback về danh sách id có sẵn trong seat_map nếu offline
    }

    final ids = idSet.toList()..sort();
    await _loadNames(ids, forceServer: forceServer);

    final roster = [
      for (final id in ids) SeatStudent.fromName(id, _nameCache[id]),
    ];
    return ClassSeatData(
      info: info,
      entries: entries,
      roster: roster,
      lockedCells: lockedCells,
      totalSeats: parsed.totalSeats,
      gridItemCount: parsed.gridItemCount,
      validCellIndices: parsed.validCellIndices,
      seatKeysByIndex: parsed.seatKeysByIndex,
      hasSeatMapEntries: parsed.slots.isNotEmpty,
    );
  }

  Future<void> _loadNames(
    List<String> ids, {
    bool forceServer = false,
  }) async {
    final missing = forceServer
        ? ids
        : ids.where((id) => !_nameCache.containsKey(id)).toList();
    final opts = FirestoreFresh.options(forceServer: forceServer);
    // whereIn tối đa 30 giá trị mỗi truy vấn.
    for (var i = 0; i < missing.length; i += 30) {
      final chunk = missing.sublist(
        i,
        i + 30 > missing.length ? missing.length : i + 30,
      );
      QuerySnapshot<Map<String, dynamic>> snap;
      try {
        snap = await _firestore
            .collection(FirestoreConstants.students)
            .where(FieldPath.documentId, whereIn: chunk)
            .get(opts);
      } catch (_) {
        if (!forceServer) rethrow;
        snap = await _firestore
            .collection(FirestoreConstants.students)
            .where(FieldPath.documentId, whereIn: chunk)
            .get();
      }
      for (final d in snap.docs) {
        final fullName = FirestoreParsers.string(
          d.data(),
          ['full_name', 'fullname', 'student_name', 'name'],
        );
        _nameCache[d.id] = fullName.isNotEmpty ? fullName : null;
      }
      for (final id in chunk) {
        _nameCache.putIfAbsent(id, () => null); // không có doc -> hiện id
      }
    }
  }

  /// Lưu sơ đồ: ghi đè toàn bộ map `seat_map` của `classes/{classId}` trong
  /// MỘT lần ghi (đúng rule `hasOnly(['seat_map', 'updated_at'])`).
  /// Giữ đúng tập chỉ số ô thật (`validCellIndices`) và key ghế gốc (`seatKeysByIndex`)
  /// để không mất ghế trống (`student_id: null`) và không tự sinh ghế ảo.
  Future<void> saveSeats({
    required String classId,
    required List<String?> draftSeats,
    required int cols,
    required Iterable<String> requiredStudentIds,
    Set<int> lockedCells = const {},
    Set<int> validCellIndices = const {},
    Map<int, String> seatKeysByIndex = const {},
  }) async {
    SeatingSaveValidator.ensureAllAssigned(
      draftSeats: draftSeats,
      requiredStudentIds: requiredStudentIds,
      lockedCells: lockedCells,
    );

    final indices = validCellIndices.isNotEmpty
        ? (validCellIndices
            .where((i) => i >= 0 && i < draftSeats.length)
            .toList()
          ..sort())
        : List<int>.generate(draftSeats.length, (i) => i);

    final seatMap = <String, dynamic>{};
    for (final i in indices) {
      final seatId = seatKeysByIndex[i] ?? seatIdForIndex(i);
      final isLocked = lockedCells.contains(i);
      final studentId = isLocked ? null : draftSeats[i];
      seatMap[seatId] = {
        'seat_id': seatId,
        'row': (i ~/ cols) + 1,
        'column': (i % cols) + 1,
        'student_id': studentId,
        'status': isLocked
            ? 'locked'
            : (studentId == null ? 'empty' : 'occupied'),
        'updated_at': FieldValue.serverTimestamp(),
      };
    }

    await _classRef(classId).update({
      'seat_map': seatMap,
      'updated_at': FieldValue.serverTimestamp(),
    });
  }
}
