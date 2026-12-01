import 'package:cloud_firestore/cloud_firestore.dart';

import '../utils/firestore_parsers.dart';
import '../utils/seat_map_parser.dart';

/// A single seat-slot inside the class seatmap.
class SeatSlotModel {
  final String seatId;
  final int row;
  final int column;
  final String? studentId;
  final String status; // 'occupied' | 'empty'

  const SeatSlotModel({
    required this.seatId,
    required this.row,
    required this.column,
    this.studentId,
    this.status = 'empty',
  });

  factory SeatSlotModel.fromMap(String key, Map<String, dynamic> data) {
    final cleanSid = FirestoreParsers.cleanId(data['student_id']);
    return SeatSlotModel(
      seatId: data['seat_id']?.toString() ?? key,
      row: (data['row'] as num?)?.toInt() ?? 0,
      column: (data['column'] as num?)?.toInt() ?? 0,
      studentId: cleanSid,
      status: data['status']?.toString() ??
          (cleanSid != null ? 'occupied' : 'empty'),
    );
  }

  Map<String, dynamic> toMap() => {
        'seat_id': seatId,
        'row': row,
        'column': column,
        'student_id': studentId,
        'status': studentId != null ? 'occupied' : 'empty',
      };
}
class ClassModel {
  final String id;
  final String name;
  final String grade;
  final String room; // display name resolved from camera / classroom
  final String schedule;
  final int students; // đếm từ seatmap nếu không có class_size
  final String classroomId; // kept for backward compat
  final String cameraId;
  final String teacherId;
  final int schoolYear;
  final int rowCount;
  final int columnCount;
  final int totalSeats; // đúng bằng số key trong `seat_map` (kể cả ghế trống)
  final Map<String, SeatSlotModel> seatmap; // giữ toàn bộ key ghế (kể cả student_id == null)

  const ClassModel({
    required this.id,
    required this.name,
    this.grade = '',
    required this.room,
    this.schedule = '',
    required this.students,
    this.classroomId = '',
    this.cameraId = '',
    this.teacherId = '',
    this.schoolYear = 0,
    this.rowCount = 0,
    this.columnCount = 0,
    this.totalSeats = 0,
    this.seatmap = const {},
  });

  /// Factory parse document from collection `classes`.
  factory ClassModel.fromFirestore(DocumentSnapshot doc, {String? roomName}) {
    final data = doc.data() as Map<String, dynamic>? ?? {};
    return ClassModel.fromMap(doc.id, data, roomName: roomName);
  }

  /// Factory parse raw Firestore map for a `classes/{id}` document.
  factory ClassModel.fromMap(
    String id,
    Map<String, dynamic> data, {
    String? roomName,
  }) {

    final String name = FirestoreParsers.string(
      data,
      ['class_name', 'name'],
      'Lớp học',
    );
    final String cId = FirestoreParsers.string(data, ['classroom_id']);
    final String camId = FirestoreParsers.string(data, ['camera_id']);
    final String tId = FirestoreParsers.string(data, ['teacher_id']);
    final String roomField = FirestoreParsers.string(data, ['room']);
    final int size = FirestoreParsers.integer(data, ['class_size', 'students']);
    int year = FirestoreParsers.integer(data, ['school_year']);
    if (year == 0 && data['school_year'] is String) {
      final m = RegExp(r'\d{4}').firstMatch(data['school_year'] as String);
      if (m != null) year = int.tryParse(m.group(0)!) ?? 0;
    }
    final int explicitRows = FirestoreParsers.integer(data, ['row_count', 'rows']);
    final int explicitCols =
        FirestoreParsers.integer(data, ['column_count', 'columns']);

    final String gradeStr = data['grade']?.toString() ??
        (name.contains('12')
            ? 'Khối 12'
            : name.contains('11')
                ? 'Khối 11'
                : name.contains('10')
                    ? 'Khối 10'
                    : '');

    // Duyệt TOÀN BỘ phần tử trong `seat_map` (bao gồm cả ghế trống student_id == null)
    // để tính động số hàng/cột và tổng số chỗ ngồi.
    final rawSeatmap = data['seat_map'] ?? data['seatmap'];
    final parsed = SeatMapParser.parse(
      rawSeatmap,
      explicitRows: explicitRows,
      explicitCols: explicitCols,
    );

    final Map<String, SeatSlotModel> parsedSeatmap = {
      for (final entry in parsed.slotsByKey.entries)
        entry.key: SeatSlotModel(
          seatId: entry.value.seatId,
          row: entry.value.row,
          column: entry.value.column,
          studentId: entry.value.studentId,
          status: entry.value.status,
        ),
    };

    final int counted = parsedSeatmap.values
        .where((s) => s.studentId != null && s.studentId!.isNotEmpty)
        .length;

    return ClassModel(
      id: id,
      name: name,
      grade: gradeStr,
      room: roomName ??
          (roomField.isNotEmpty
              ? roomField
              : (cId.isNotEmpty ? cId : 'Chưa xếp phòng')),
      schedule: data['schedule']?.toString() ?? '',
      students: size > 0 ? size : counted,
      classroomId: cId,
      cameraId: camId,
      teacherId: tId,
      schoolYear: year,
      rowCount: parsed.rows,
      columnCount: parsed.cols,
      totalSeats: parsed.totalSeats,
      seatmap: parsedSeatmap,
    );
  }

  ClassModel copyWith({
    String? id,
    String? name,
    String? grade,
    String? room,
    String? schedule,
    int? students,
    String? classroomId,
    String? cameraId,
    String? teacherId,
    int? schoolYear,
    int? rowCount,
    int? columnCount,
    int? totalSeats,
    Map<String, SeatSlotModel>? seatmap,
  }) {
    return ClassModel(
      id: id ?? this.id,
      name: name ?? this.name,
      grade: grade ?? this.grade,
      room: room ?? this.room,
      schedule: schedule ?? this.schedule,
      students: students ?? this.students,
      classroomId: classroomId ?? this.classroomId,
      cameraId: cameraId ?? this.cameraId,
      teacherId: teacherId ?? this.teacherId,
      schoolYear: schoolYear ?? this.schoolYear,
      rowCount: rowCount ?? this.rowCount,
      columnCount: columnCount ?? this.columnCount,
      totalSeats: totalSeats ?? this.totalSeats,
      seatmap: seatmap ?? this.seatmap,
    );
  }
}