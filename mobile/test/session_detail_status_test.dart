import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/core/models/parent_model.dart';
import 'package:edutrack_vision/core/services/parent_service.dart';
import 'package:edutrack_vision/features/teacher/session_detail/controllers/session_detail_controller.dart';
import 'package:edutrack_vision/features/teacher/session_detail/screens/session_detail_screen.dart';
import 'package:edutrack_vision/features/teacher/shared/seat_status.dart';

void main() {
  test('trạng thái và % trên sơ đồ: lúc giám sát, vừa xong tiết, sau điểm danh', () async {
    final db = FakeFirebaseFirestore();
    Map<String, dynamic> student(String id, int column) =>
        {'student_id': id, 'row': 1, 'column': column, 'is_present': true, 'is_attention': true};
    Map<String, dynamic> live(String status) => {
          'session_status': status,
          'seats': {
            'S01': {'status': 'focused', 'avg_concentration': 91.6},
            'S02': {'status': 'drowsy', 'avg_concentration': 40},
          },
          'history': [
            {'drowsy': ['S02']},
          ],
        };
    await db.doc('sessions/s1').set({'class_id': '', 'status': 'running'});
    await db.doc('session_seats/s1').set({
      'monitored_students': {'S01': student('a', 1), 'S02': student('b', 2), 'S03': student('c', 3)},
    });
    await db.doc('session_live/s1').set(live('running'));

    final controller = SessionDetailController(sessionId: 's1', firestore: db);
    addTearDown(controller.dispose);
    Future<void> settle() => Future<void>.delayed(const Duration(milliseconds: 100));
    List<SeatStatus> statuses() => [
          for (final id in ['a', 'b', 'c'])
            controller.statusOf(controller.sessionStudents.firstWhere((s) => s.studentId == id)),
        ];
    await settle();

    const seen = [SeatStatus.focused, SeatStatus.drowsy, SeatStatus.away];
    expect(statuses(), seen);
    expect(controller.sessionStudents.map(controller.percentOf), [92, 40, null]);
    expect(controller.unconfirmedAway.map((s) => s.studentId), ['c']);

    // Tiết vừa xong, job báo cáo chưa chạy: theo điểm cả tiết của camera
    await db.doc('session_live/s1').set(live('completed'));
    await settle();
    expect(statuses(), seen);

    // Đang giám sát: chạm chỉ đổi có mặt / vắng, giáo viên điểm danh thì thắng camera
    await db.doc('session_live/s1').set(live('running'));
    await settle();
    controller.toggleAttendance('a');
    controller.toggleAttendance('c');
    expect(statuses(), [SeatStatus.away, SeatStatus.drowsy, SeatStatus.focused]);
    expect(controller.unconfirmedAway, isEmpty);
    expect(await controller.saveChanges(), isTrue);
    await settle();
    expect(statuses(), [SeatStatus.away, SeatStatus.drowsy, SeatStatus.focused]);
    expect((await db.doc('sessions/s1').get()).data()!['present_student'], 2);
  });

  testWidgets('ghi chú chung của tiết: phụ huynh thấy, không kèm điểm danh', (tester) async {
    tester.view.physicalSize = const Size(900, 2000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final db = FakeFirebaseFirestore();
    // Tiết chưa học: lưu kèm điểm danh thì tiết bị tính là đã học (present_student)
    await db.doc('sessions/s1').set({
      'class_id': 'c1', 'subject': 'Toán', 'session_date': '2099-01-05', 'start_time': '07:00', 'end_time': '07:45',
      'period': 1, 'status': 'scheduled', 'note': 'Ôn chương 2',
    });
    await db.doc('session_seats/s1').set({
      'monitored_students': {
        'S01': {'student_id': 'an', 'row': 1, 'column': 1, 'is_present': true, 'is_attention': true},
      },
    });
    await tester.pumpWidget(MaterialApp(home: SessionDetailScreen(sessionId: 's1', firestore: db)));
    await tester.pumpAndSettle();
    expect(find.text('Ôn chương 2'), findsOneWidget);
    final before = db.dump(); // sau khi tải xong: Firestore giả ghi lại cả document chỉ được đọc

    Future<void> type(String text, String button) async {
      await tester.tap(find.text('Ghi chú chung cho phụ huynh cả lớp'));
      await tester.pumpAndSettle();
      await tester.enterText(find.byType(TextFormField), text);
      await tester.tap(find.text(button));
      await tester.pumpAndSettle();
    }

    await type('Gõ nhầm', 'Hủy');
    expect(db.dump(), before);

    await type(' Mang máy tính ', 'Lưu');
    expect(find.text('Mang máy tính'), findsOneWidget);
    expect(db.dump(), before.replaceFirst('Ôn chương 2', 'Mang máy tính')); // chỉ ghi chú đổi
    final seen = await ParentService(db: db).getNotificationsForStudent(studentId: 'an', classIds: ['c1']);
    expect(seen.map((n) => (n.type, n.note)), [(NotificationType.lessonNote, 'Mang máy tính')]);
  });
}
