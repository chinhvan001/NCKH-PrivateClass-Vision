import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/features/teacher/session_detail/controllers/session_detail_controller.dart';
import 'package:edutrack_vision/features/teacher/shared/seat_status.dart';
import 'package:edutrack_vision/features/teacher/shared/widgets/focus_timeline_chart.dart';

void main() {
  Timestamp at(int minute, int second) => Timestamp.fromDate(DateTime(2026, 12, 10, 8, minute, second));

  test('diễn biến một ghế: trạng thái và điểm từng mốc, không thấy thì vắng và không điểm', () async {
    final db = FakeFirebaseFirestore();
    await db.doc('sessions/s1').set({'class_id': '', 'status': 'running'});
    await db.doc('session_seats/s1').set({'monitored_students': {}});
    await db.doc('session_live/s1').set({
      'session_status': 'running',
      'history': [
        {'at': at(0, 30), 'focused': ['S01'], 'scores': {'S01': 90}},
        {'at': at(1, 0), 'drowsy': ['S01'], 'scores': {'S01': 41.6}},
        {'at': at(1, 30), 'focused': ['S02'], 'scores': {'S02': 88}},
        {'at': at(2, 0), 'distracted': ['S01']}, // mốc của backend cũ: không có điểm
        {'focused': ['S01']}, // mốc không có giờ: bỏ qua
      ],
    });
    final controller = SessionDetailController(sessionId: 's1', firestore: db);
    addTearDown(controller.dispose);
    await Future<void>.delayed(const Duration(milliseconds: 100));

    final points = controller.timelineOf('S01');
    expect(points.map((p) => p.status),
        [SeatStatus.focused, SeatStatus.drowsy, SeatStatus.away, SeatStatus.distracted]);
    expect(points.map((p) => p.score), [90, 42, null, null]);
    expect(points.first.at, DateTime(2026, 12, 10, 8, 0, 30));
    expect(controller.timelineOf('S09').every((p) => p.status == SeatStatus.away && p.score == null), isTrue);
  });

  testWidgets('biểu đồ ghi trung bình và điểm thấp nhất, chưa có mốc thì báo', (tester) async {
    final points = <FocusPoint>[
      (at: DateTime(2026, 12, 10, 8, 0, 30), status: SeatStatus.focused, score: 90),
      (at: DateTime(2026, 12, 10, 8, 1, 0), status: SeatStatus.drowsy, score: 40),
      (at: DateTime(2026, 12, 10, 8, 1, 30), status: SeatStatus.away, score: null),
    ];
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: FocusTimelineChart(points: points))));
    expect(find.text('Trung bình 65% · thấp nhất 40% lúc 08:01'), findsOneWidget);
    expect(find.byType(CustomPaint), findsWidgets);

    await tester.pumpWidget(const MaterialApp(home: Scaffold(body: FocusTimelineChart(points: []))));
    expect(find.text('Chưa có diễn biến theo thời gian của tiết này.'), findsOneWidget);
  });
}
