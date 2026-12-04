import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/core/models/parent_model.dart';
import 'package:edutrack_vision/core/services/parent_service.dart';

/// Tiết như web admin ghi (session_date "YYYY-MM-DD", giờ "HH:MM"), và bản của học sinh "an" cho tiết đó như job báo
/// cáo/app giáo viên ghi (students/an/reports/{tiết}). Map ghế cả lớp không nằm trong document tiết.
Future<void> lesson(
  FakeFirebaseFirestore db,
  String id,
  String date,
  Map<String, dynamic> seat, {
  String start = '00:00',
  String end = '00:00',
  String status = 'completed',
}) async {
  await db.collection('sessions').doc(id).set({
    'class_id': 'c1',
    'subject': 'Toán',
    'session_date': date,
    'start_time': start,
    'end_time': end,
    'period': 1,
    'status': status,
  });
  await db.collection('students').doc('an').collection('reports').doc(id).set({
    'session_id': id,
    'class_id': 'c1',
    ...seat,
  });
}

void main() {
  test('tiết web đã kết thúc sớm tính ngay, dù chưa tới giờ kết thúc trên thời khóa biểu', () async {
    final db = FakeFirebaseFirestore();
    final now = DateTime.now();
    final today = '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}';
    // 00:00–23:59 hôm nay: theo giờ thì luôn đang diễn ra
    await lesson(db, 'early', today, {'is_present': true, 'attention_score': 85}, end: '23:59');
    await lesson(db, 'live', today, {'is_present': true}, end: '23:59', status: 'running');

    final service = ParentService(db: db);
    final stats = await service.getOverviewStats(studentId: 'an', classIds: ['c1'], period: 'Tháng này');
    expect(stats.subjects.single.percent, 85); // chỉ tiết đã kết thúc trên web
    final sessions = await service.getSessionsForStudent(
      studentId: 'an',
      classes: [ChildClass(id: 'c1', name: '11B2', schoolYear: '2026-2027')],
    );
    final byId = {for (final s in sessions) s.id: s};
    expect(byId['early']!.stateAt(now), SessionState.ended);
    expect(byId['early']!.attentionScore, 85);
    expect(byId['live']!.stateAt(now), SessionState.ongoing);
  });

  test('tiết chưa chấm điểm không bị tính thành 0%', () async {
    final db = FakeFirebaseFirestore();
    final now = DateTime.now();
    // 00:00 hôm nay: luôn đã kết thúc và nằm trong tháng này
    final today = '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}';
    await lesson(db, 'scored', today, {'is_present': true, 'attention_score': 100});
    await lesson(db, 'unscored', today, {'is_present': true, 'attention_score': null});

    final stats = await ParentService(db: db).getOverviewStats(
      studentId: 'an',
      classIds: ['c1'],
      period: 'Tháng này',
    );
    expect(stats.subjects.single.percent, 100);
  });

  test('thông báo vắng mang giờ của tiết web ("HH:MM" + session_date)', () async {
    final db = FakeFirebaseFirestore();
    await lesson(db, 'absent', '2026-11-16', {'is_present': false}, start: '07:00', end: '07:45');

    final notes = await ParentService(db: db).getNotificationsForStudent(studentId: 'an', classIds: ['c1']);
    expect(notes.single.startTime, DateTime(2026, 11, 16, 7));
    expect(notes.single.endTime, DateTime(2026, 11, 16, 7, 45));
    expect(notes.single.timestamp, DateTime(2026, 11, 16, 7, 45)); // "x phút trước" tính từ lúc tiết kết thúc
  });
  test('tiết đã qua giờ nhưng chưa từng học (vẫn scheduled) không tính vắng', () async {
    final db = FakeFirebaseFirestore();
    // Map tạo sẵn lúc xếp lịch có is_present false; tiết không ai bấm Bắt đầu, giáo viên không điểm danh
    await lesson(db, 'never', '2026-11-16', {'is_present': false}, start: '07:00', end: '07:45', status: 'scheduled');
    await lesson(db, 'held', '2026-11-17', {'is_present': false}, start: '07:00', end: '07:45');
    final service = ParentService(db: db);

    final notes = await service.getNotificationsForStudent(studentId: 'an', classIds: ['c1']);
    expect(notes.map((n) => n.startTime), [DateTime(2026, 11, 17, 7)]);
    final attendance = await service.getAttendanceSummary(studentId: 'an', classId: 'c1');
    expect((attendance.totalSessions, attendance.unexcusedAbsences), (1, 1));
  });

  test('lịch có mọi tiết của lớp; có mặt, điểm chỉ lấy từ bản của con, không từ bạn cùng lớp', () async {
    final db = FakeFirebaseFirestore();
    await lesson(db, 'held', '2026-11-17', {'is_present': true, 'attention_score': 80}, start: '07:00', end: '07:45');
    await lesson(db, 'absent', '2026-11-18', {'is_present': false}, start: '07:00', end: '07:45');
    await db.collection('sessions').doc('next').set({
      'class_id': 'c1', 'subject': 'Văn', 'session_date': '2099-01-05', 'start_time': '07:00', 'end_time': '07:45',
      'period': 2, 'status': 'scheduled',
    });
    // Bản của bạn cùng lớp cho tiết mà con vắng: không ảnh hưởng con
    await db.collection('students').doc('binh').collection('reports').doc('absent').set({'is_present': true});

    final sessions = await ParentService(db: db).getSessionsForStudent(
      studentId: 'an',
      classes: [ChildClass(id: 'c1', name: '11B2', schoolYear: '2026-2027')],
    );
    final byId = {for (final s in sessions) s.id: s};
    expect(byId.keys.toSet(), {'held', 'absent', 'next'});
    expect((byId['held']!.isPresent, byId['held']!.attentionScore), (true, 80.0));
    expect(byId['absent']!.isAbsentAt(DateTime(2026, 11, 19)), isTrue);
    expect(byId['next']!.isAbsentAt(DateTime(2099, 1, 6)), isFalse); // chưa học: không có bản, không vắng
  });

  test('tiết web đã hủy không có trên lịch và không thành thông báo', () async {
    final db = FakeFirebaseFirestore();
    await lesson(db, 'held', '2026-11-17', {'is_present': true}, start: '07:00', end: '07:45');
    // Giáo viên lỡ điểm danh (vắng, có ghi chú) trước giờ rồi web mới hủy tiết
    await lesson(db, 'cancelled', '2026-11-18', {'is_present': false, 'note': 'Quên vở'},
        start: '07:00', end: '07:45', status: 'cancelled');
    final service = ParentService(db: db);

    final sessions = await service.getSessionsForStudent(
      studentId: 'an',
      classes: [ChildClass(id: 'c1', name: '11B2', schoolYear: '2026-2027')],
    );
    expect(sessions.map((s) => s.id), ['held']);
    expect(await service.getNotificationsForStudent(studentId: 'an', classIds: ['c1']), isEmpty);
  });
}
