import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:flutter_privateclass_vision/features/teacher/session_detail/widgets/live_monitor_card.dart';

Map<String, dynamic> live(List<Map<String, dynamic>> alerts) => {
      'teacher_id': 't1',
      'session_status': 'running',
      'captured_at': Timestamp.fromDate(DateTime(2026, 11, 28, 22, 40, 5)),
      'seats': {
        'S01': {'status': 'focused', 'concentration': 95},
        'S02': {'status': 'drowsy', 'concentration': 40},
      },
      'alerts': alerts,
      'alert_count': alerts.length,
    };

Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 5; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pump();
  }
}

void main() {
  testWidgets('bản trực tiếp hiện trạng thái theo tên học sinh và báo cảnh báo mới', (tester) async {
    final db = FakeFirebaseFirestore();
    final ref = db.collection('session_live').doc('s1');
    await tester.runAsync(() => ref.set(live([
          {'id': 'a1', 'seat_id': 'S02', 'type': 'head_drop', 'start_sec': 600, 'duration_sec': 6},
        ])));
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: LiveMonitorCard(
            sessionId: 's1',
            seatNames: const {'S01': 'Nguyễn An', 'S02': 'Trần Bình'},
            firestore: db,
          ),
        ),
      ),
    ));
    await settle(tester);

    expect(find.text('Tập trung: 1'), findsOneWidget);
    expect(find.text('Buồn ngủ: 1'), findsOneWidget);
    expect(find.text('Trần Bình'), findsOneWidget); // cần chú ý
    expect(find.text('Cúi đầu kéo dài · Trần Bình'), findsOneWidget);
    expect(find.textContaining('Cảnh báo mới'), findsNothing); // cảnh báo có từ trước khi mở màn hình

    await tester.runAsync(() => ref.set(live([
          {'id': 'a2', 'seat_id': 'S01', 'type': 'side_conversation', 'start_sec': 630, 'duration_sec': 3},
          {'id': 'a1', 'seat_id': 'S02', 'type': 'head_drop', 'start_sec': 600, 'duration_sec': 6},
        ])));
    await settle(tester);
    expect(find.textContaining('Cảnh báo mới (1)'), findsOneWidget);
    expect(find.textContaining('Nói chuyện riêng: Nguyễn An'), findsOneWidget);
  });
}
