import 'package:flutter_privateclass_vision/core/models/class_model.dart';
import 'package:flutter_privateclass_vision/core/models/session_model.dart';
import 'package:flutter_privateclass_vision/core/services/student_profile_service.dart';
import 'package:flutter_privateclass_vision/core/utils/seat_map_parser.dart';
import 'package:flutter_privateclass_vision/features/teacher/seating_manager/screens/seat_models.dart';
import 'package:flutter_privateclass_vision/features/teacher/seating_manager/screens/seating_layout_builder.dart';
import 'package:flutter_privateclass_vision/features/teacher/seating_manager/screens/seating_save_validator.dart';
import 'package:flutter_privateclass_vision/features/teacher/session_detail/controllers/session_detail_controller.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> _buildSequentialSeatMap(
  int count, {
  bool withRowCol = false,
  int cols = 8,
  Map<int, String?> studentIdsByIndex = const {},
}) {
  final map = <String, dynamic>{};
  for (var i = 0; i < count; i++) {
    final key = 'S${(i + 1).toString().padLeft(2, '0')}';
    final sid = studentIdsByIndex[i];
    map[key] = <String, dynamic>{
      'seat_id': key,
      if (withRowCol) 'row': (i ~/ cols) + 1,
      if (withRowCol) 'column': (i % cols) + 1,
      'student_id': sid,
      'status': sid == null ? 'empty' : 'occupied',
    };
  }
  return map;
}

void main() {
  group('SeatMapParser', () {
    test('giữ toàn bộ 64 ghế kể cả student_id == null và chuỗi rỗng', () {
      final raw = _buildSequentialSeatMap(
        64,
        withRowCol: true,
        cols: 8,
        studentIdsByIndex: {
          0: 'ST01',
          1: '',
          63: 'ST64',
        },
      );

      final parsed = SeatMapParser.parse(raw);

      expect(parsed.totalSeats, 64);
      expect(parsed.slots.length, 64);
      expect(parsed.rows, 8);
      expect(parsed.cols, 8);
      expect(parsed.gridItemCount, 64);
      expect(parsed.validCellIndices.length, 64);
      expect(parsed.slotsByKey['S01']?.studentId, 'ST01');
      expect(parsed.slotsByKey['S02']?.studentId, isNull);
      expect(parsed.slotsByKey['S02']?.status, 'empty');
      expect(parsed.slotsByKey['S64']?.row, 8);
      expect(parsed.slotsByKey['S64']?.column, 8);
    });

    test('64 ghế S01..S64 không có row/column tự dựng lưới 8x8 trái->phải, trên->dưới', () {
      final raw = _buildSequentialSeatMap(64, withRowCol: false);

      final parsed = SeatMapParser.parse(raw);

      expect(parsed.totalSeats, 64);
      expect(parsed.rows, 8);
      expect(parsed.cols, 8);
      expect(parsed.gridItemCount, 64);
      expect(parsed.slotsByKey['S01']?.row, 1);
      expect(parsed.slotsByKey['S01']?.column, 1);
      expect(parsed.slotsByKey['S08']?.row, 1);
      expect(parsed.slotsByKey['S08']?.column, 8);
      expect(parsed.slotsByKey['S09']?.row, 2);
      expect(parsed.slotsByKey['S09']?.column, 1);
      expect(parsed.slotsByKey['S64']?.row, 8);
      expect(parsed.slotsByKey['S64']?.column, 8);
    });

    test('thêm phần tử thứ 65 (student_id == null) mở rộng đúng 1 ô sang (row 9, col 1), không sinh ô dư', () {
      final raw = _buildSequentialSeatMap(64, withRowCol: true, cols: 8);
      raw['S65'] = {'seat_id': 'S65', 'student_id': null};

      final parsed = SeatMapParser.parse(raw);

      expect(parsed.totalSeats, 65);
      expect(parsed.rows, 9);
      expect(parsed.cols, 8);
      expect(parsed.gridItemCount, 65);
      expect(parsed.validCellIndices.length, 65);
      expect(parsed.slotsByKey['S65']?.row, 9);
      expect(parsed.slotsByKey['S65']?.column, 1);
      expect(parsed.seatKeysByIndex[64], 'S65');
      expect(parsed.validCellIndices.contains(64), isTrue);
      expect(parsed.validCellIndices.contains(65), isFalse);
    });

    test('65 ghế không có row/column khi có cameraCols = 8 đặt S65 ở (9, 1)', () {
      final raw = _buildSequentialSeatMap(65, withRowCol: false);

      final parsed = SeatMapParser.parse(raw, cameraCols: 8);

      expect(parsed.totalSeats, 65);
      expect(parsed.rows, 9);
      expect(parsed.cols, 8);
      expect(parsed.gridItemCount, 65);
      expect(parsed.slotsByKey['S65']?.row, 9);
      expect(parsed.slotsByKey['S65']?.column, 1);
    });

    test('65 ghế không có row/column và không có column_count tự tính cols = ceil(sqrt(65)) = 9', () {
      final raw = _buildSequentialSeatMap(65, withRowCol: false);

      final parsed = SeatMapParser.parse(raw);

      expect(parsed.totalSeats, 65);
      expect(parsed.cols, 9);
      expect(parsed.rows, 8);
      expect(parsed.gridItemCount, 65);
      expect(parsed.slotsByKey['S65']?.row, 8);
      expect(parsed.slotsByKey['S65']?.column, 2);
    });

    test('hỗ trợ key tọa độ r1_c2, R2C3 và A1..B2', () {
      final rcParsed = SeatMapParser.parse({
        'r1_c1': {'student_id': null},
        'r1_c2': {'student_id': 'ST01'},
        'R2C3': {'student_id': null},
      });
      expect(rcParsed.totalSeats, 3);
      expect(rcParsed.rows, 2);
      expect(rcParsed.cols, 3);
      expect(rcParsed.slotsByKey['R2C3']?.row, 2);
      expect(rcParsed.slotsByKey['R2C3']?.column, 3);

      final letterParsed = SeatMapParser.parse({
        'A1': {'student_id': null},
        'A2': {'student_id': null},
        'B1': {'student_id': 'ST02'},
        'B2': {'student_id': null},
      });
      expect(letterParsed.totalSeats, 4);
      expect(letterParsed.rows, 2);
      expect(letterParsed.cols, 2);
      expect(letterParsed.slotsByKey['B1']?.row, 2);
      expect(letterParsed.slotsByKey['B1']?.column, 1);
    });

    test('seat_map có tọa độ đầy đủ không bị méo bởi row_count/column_count cũ', () {
      final raw = _buildSequentialSeatMap(64, withRowCol: true, cols: 8);
      final parsed = SeatMapParser.parse(raw, explicitRows: 10, explicitCols: 10);

      expect(parsed.totalSeats, 64);
      expect(parsed.rows, 8);
      expect(parsed.cols, 8);
      expect(parsed.gridItemCount, 64);
    });

    test('seat_map rỗng và không có kích thước trả về empty (không hardcode 5x8)', () {
      final parsed = SeatMapParser.parse(<String, dynamic>{});

      expect(parsed.hasMatrix, isFalse);
      expect(parsed.totalSeats, 0);
      expect(parsed.rows, 0);
      expect(parsed.cols, 0);
      expect(parsed.gridItemCount, 0);
    });
  });

  group('ClassModel & SeatingManager integration', () {
    test('ClassModel.fromMap giữ đủ 64 và 65 ghế từ seat_map', () {
      final class64 = ClassModel.fromMap('C01', {
        'class_name': '10A1',
        'seat_map': _buildSequentialSeatMap(64, withRowCol: true, cols: 8),
      });
      expect(class64.totalSeats, 64);
      expect(class64.seatmap.length, 64);
      expect(class64.rowCount, 8);
      expect(class64.columnCount, 8);

      final raw65 = _buildSequentialSeatMap(64, withRowCol: true, cols: 8);
      raw65['S65'] = {'seat_id': 'S65', 'student_id': null};
      final class65 = ClassModel.fromMap('C01', {
        'class_name': '10A1',
        'seat_map': raw65,
      });
      expect(class65.totalSeats, 65);
      expect(class65.seatmap.length, 65);
      expect(class65.rowCount, 9);
      expect(class65.columnCount, 8);
    });

    test('SeatingLayoutBuilder & SeatingSaveValidator xử lý đúng 65 ô không sinh ô ảo', () {
      final layout = SeatingLayoutBuilder.fromEntries(
        const [
          SeatEntry(studentId: 'ST01', row: 1, column: 1),
          SeatEntry(studentId: 'ST65', row: 9, column: 1),
        ],
        rows: 9,
        cols: 8,
        itemCount: 65,
      );

      expect(layout.seats.length, 65);
      expect(layout.seats[0], 'ST01');
      expect(layout.seats[64], 'ST65');
      expect(layout.outOfRangeIds, isEmpty);

      final validation = SeatingSaveValidator.validate(
        draftSeats: layout.seats,
        roster: [
          SeatStudent.fromName('ST01', 'Nguyen A'),
          SeatStudent.fromName('ST65', 'Tran B'),
        ],
        validCellIndices: {for (var i = 0; i < 65; i++) i},
      );
      expect(validation.canSave, isTrue);
      expect(validation.assignedCount, 2);
    });
  });

  group('SessionDetailController.buildSessionSeatLayout', () {
    test('buổi chưa có session_seats dùng classes.seat_map (8x8 = 64 chỗ, 3 học sinh)', () {
      final classSeatmap = _buildSequentialSeatMap(
        64,
        withRowCol: true,
        cols: 8,
        studentIdsByIndex: {
          0: 'ST_MINH_1',
          1: 'ST_MINH_2',
          2: 'ST_THAO',
        },
      );

      final result = SessionDetailController.buildSessionSeatLayout(
        classSeatmap: classSeatmap,
        monitoredStudents: null,
      );

      expect(result.parsedLayout.rows, 8);
      expect(result.parsedLayout.cols, 8);
      expect(result.parsedLayout.totalSeats, 64);
      expect(result.parsedLayout.gridItemCount, 64);
      expect(result.students.length, 3);
      expect(
        result.students.map((s) => s.studentId).toSet(),
        {'ST_MINH_1', 'ST_MINH_2', 'ST_THAO'},
      );
      expect(result.students.firstWhere((s) => s.studentId == 'ST_THAO').column, 3);
    });

    test('hợp nhất classes.seat_map với monitored_students giữ đủ 64 ô và trạng thái điểm danh', () {
      final classSeatmap = _buildSequentialSeatMap(
        64,
        withRowCol: true,
        cols: 8,
        studentIdsByIndex: {
          0: 'ST_MINH_1',
          1: 'ST_MINH_2',
          2: 'ST_THAO',
        },
      );

      final monitored = <String, dynamic>{
        'S01': {
          'student_id': 'ST_MINH_1',
          'is_present': true,
          'is_attention': true,
          'attention_score': 92,
          'note': 'Tích cực',
        },
        'S03': {
          'student_id': 'ST_THAO',
          'is_present': true,
          'is_attention': false,
        },
      };

      final result = SessionDetailController.buildSessionSeatLayout(
        classSeatmap: classSeatmap,
        monitoredStudents: monitored,
      );

      expect(result.parsedLayout.rows, 8);
      expect(result.parsedLayout.cols, 8);
      expect(result.parsedLayout.totalSeats, 64);
      expect(result.students.length, 3);

      final s1 = result.students.firstWhere((s) => s.studentId == 'ST_MINH_1');
      expect(s1.row, 1);
      expect(s1.column, 1);
      expect(s1.isPresent, isTrue);
      expect(s1.isAttention, isTrue);
      expect(s1.attentionScore, 92.0);
      expect(s1.note, 'Tích cực');

      final s3 = result.students.firstWhere((s) => s.studentId == 'ST_THAO');
      expect(s3.row, 1);
      expect(s3.column, 3);
      expect(s3.isPresent, isTrue);
      expect(s3.isAttention, isFalse);
    });

    test('monitored_students chứa 64 placeholder student_id == null vẫn giữ 3 học sinh từ classes.seat_map', () {
      final classSeatmap = _buildSequentialSeatMap(
        64,
        withRowCol: true,
        cols: 8,
        studentIdsByIndex: {0: 'ST1', 1: 'ST2', 2: 'ST3'},
      );
      final emptyPlaceholders = _buildSequentialSeatMap(64, withRowCol: true, cols: 8);

      final result = SessionDetailController.buildSessionSeatLayout(
        classSeatmap: classSeatmap,
        monitoredStudents: emptyPlaceholders,
      );

      expect(result.parsedLayout.totalSeats, 64);
      expect(result.students.length, 3);
    });

    test('phiên lịch sử ghi học sinh ngồi ở ghế khác không gây trùng lặp trên sơ đồ', () {
      final classSeatmap = _buildSequentialSeatMap(
        64,
        withRowCol: true,
        cols: 8,
        studentIdsByIndex: {0: 'ST1', 1: 'ST2'},
      );
      final historicalMonitored = <String, dynamic>{
        'S05': {
          'student_id': 'ST1',
          'row': 1,
          'column': 5,
          'is_present': true,
          'is_attention': true,
        },
        'S02': {
          'student_id': 'ST2',
          'row': 1,
          'column': 2,
          'is_present': false,
          'is_attention': false,
        },
      };

      final result = SessionDetailController.buildSessionSeatLayout(
        classSeatmap: classSeatmap,
        monitoredStudents: historicalMonitored,
      );

      expect(result.parsedLayout.totalSeats, 64);
      expect(result.students.length, 2);
      final st1 = result.students.firstWhere((s) => s.studentId == 'ST1');
      expect(st1.seatId, 'S05');
      expect(st1.column, 5);
    });

    test('fallback session_results xử lý đúng drowsy (có mặt + mất tập trung) và absent (vắng)', () {
      final classSeatmap = _buildSequentialSeatMap(
        4,
        withRowCol: true,
        cols: 2,
        studentIdsByIndex: {0: 'ST1', 1: 'ST2', 2: 'ST3'},
      );
      final resultMap = <String, dynamic>{
        'S01': {'student_id': 'ST1', 'status': 'drowsy'},
        'S02': {'student_id': 'ST2', 'status': 'absent'},
        'S03': {'student_id': 'ST3', 'status': 'focused'},
      };

      final result = SessionDetailController.buildSessionSeatLayout(
        classSeatmap: classSeatmap,
        monitoredStudents: resultMap,
      );

      final st1 = result.students.firstWhere((s) => s.studentId == 'ST1');
      expect(st1.isPresent, isTrue);
      expect(st1.isAttention, isFalse);

      final st2 = result.students.firstWhere((s) => s.studentId == 'ST2');
      expect(st2.isPresent, isFalse);
      expect(st2.isAttention, isFalse);

      final st3 = result.students.firstWhere((s) => s.studentId == 'ST3');
      expect(st3.isPresent, isTrue);
      expect(st3.isAttention, isTrue);
    });
  });

  group('SessionModel.fromMap & StudentProfileService', () {
    test('SessionModel ưu tiên status completed/running từ Firestore bất kể giờ tương lai', () {
      final futureStart = DateTime.now().add(const Duration(days: 5));
      final futureEnd = futureStart.add(const Duration(minutes: 45));

      final completedSession = SessionModel.fromMap('S_DONE', {
        'class_id': 'C1',
        'status': 'completed',
        'session_date': futureStart,
        'start_time': futureStart,
        'end_time': futureEnd,
        'class_attention_score': 88.8,
        'present_student': 3,
      }, classSize: 3);

      expect(completedSession.status, 'Đã diễn ra');
      expect(completedSession.isEnded, isTrue);
      expect(completedSession.held, isTrue);
      expect(completedSession.avgAttentionScore, 88.8);

      final runningSession = SessionModel.fromMap('S_RUN', {
        'class_id': 'C1',
        'status': 'running',
        'session_date': futureStart,
        'start_time': futureStart,
        'end_time': futureEnd,
      });

      expect(runningSession.status, 'Đang diễn ra');
      expect(runningSession.isEnded, isFalse);

      final scheduledSession = SessionModel.fromMap('S_SCHED', {
        'class_id': 'C1',
        'status': 'scheduled',
        'session_date': futureStart,
        'start_time': futureStart,
        'end_time': futureEnd,
      });

      expect(scheduledSession.status, 'Sắp diễn ra');
    });

    test('StudentProfileService đọc fallback avg_concentration và chấp nhận điểm 0', () {
      final stats = StudentProfileService.computeAttendanceStats(
        sessions: [
          const MapEntry('SES_1', {'status': 'completed'}),
          const MapEntry('SES_2', {'status': 'completed'}),
        ],
        reportsBySessionId: {
          'SES_1': {'is_present': true, 'attention_score': 0},
          'SES_2': {'is_present': true, 'avg_concentration': 80},
        },
      );

      expect(stats.totalSessions, 2);
      expect(stats.attendedSessions, 2);
      expect(stats.avgAttentionScore, 40.0);
    });
  });
}
