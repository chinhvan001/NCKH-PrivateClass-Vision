import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/core/models/session_model.dart';
import 'package:edutrack_vision/features/teacher/seating_manager/screens/seating_manager_screen.dart';
import 'package:edutrack_vision/features/teacher/seating_manager/widgets/homeroom_overview.dart';

Map<String, dynamic> lesson(String subject, {num? score, int? present, String status = 'completed'}) => {
      'class_id': 'c1', 'subject': subject, 'session_date': '2026-12-01', 'start_time': '07:00',
      'end_time': '07:45', 'status': status, 'class_attention_score': score, 'present_student': present,
    };

void main() {
  final lessons = [
    lesson('Toán', score: 90, present: 2),
    lesson('Toán', score: 80, present: 1),
    lesson('Lý', score: 50),
    lesson('Hóa'), // đã học, chưa có điểm: không kéo trung bình xuống
    lesson('Văn', status: 'scheduled'), // qua giờ mà không học
  ];

  test('thông số lớp chủ nhiệm chỉ tính tiết đã học và có dữ liệu', () {
    final stats = homeroomStats([for (final l in lessons) SessionModel.fromMap('s', l)], 2);
    expect(stats.lessons, 4);
    expect(stats.focus, 73);
    expect(stats.attendance, 0.75);
    expect(stats.subjects, [(subject: 'Lý', focus: 50), (subject: 'Toán', focus: 85)]);
  });

  testWidgets('Lớp chủ nhiệm có 3 tab, chạm học sinh mở thông số như trang phụ huynh', (tester) async {
    tester.view.physicalSize = const Size(900, 1600);
    tester.view.devicePixelRatio = 2;
    addTearDown(tester.view.reset);
    Future<void> settle() async {
      for (var i = 0; i < 8; i++) {
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 30)));
        await tester.pump(const Duration(milliseconds: 100));
      }
    }

    final db = FakeFirebaseFirestore();
    await tester.runAsync(() async {
      await db.doc('classes/c1').set({
        'class_name': '10A1', 'room': 'P101', 'teacher_id': 'gv1', 'row_count': 1, 'column_count': 2,
        'seat_map': {
          'S01': {'seat_id': 'S01', 'row': 1, 'column': 1, 'student_id': 'hs1'},
        },
      });
      await db.doc('students/hs1').set({'full_name': 'Nguyễn An', 'class_id': 'c1'});
      await db.doc('students/hs2').set({'full_name': 'Trần Bình', 'class_id': 'c1'});
      for (final l in lessons) {
        await db.collection('sessions').add(l);
      }
    });
    await tester.pumpWidget(MaterialApp(home: SeatingManagerScreen(firestore: db, teacherId: 'gv1')));
    await settle();
    expect(find.text('73%'), findsOneWidget);
    expect(find.text('Tập trung theo môn'), findsOneWidget);

    await tester.tap(find.text('Sơ đồ lớp'));
    await settle();
    await tester.tap(find.text('Chỉnh sửa'));
    await settle();
    expect(find.text('Lưu sơ đồ'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.arrow_back));
    await settle();
    expect(find.text('Chỉnh sửa'), findsOneWidget); // vẫn ở tab Sơ đồ lớp

    await tester.tap(find.text('Học sinh'));
    await settle();
    expect(find.text('Ghế S01'), findsOneWidget);
    expect(find.text('Chưa xếp chỗ'), findsOneWidget);
    await tester.tap(find.text('Nguyễn An'));
    await settle();
    expect(find.text('Tuần này'), findsOneWidget); // bộ lọc kỳ của trang phụ huynh
    expect(tester.takeException(), isNull);
  });
}
