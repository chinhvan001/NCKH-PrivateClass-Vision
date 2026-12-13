import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/features/teacher/session_detail/widgets/live_monitor_card.dart';

Map<String, dynamic> live(List<Map<String, dynamic>> alerts) => {
      'teacher_id': 't1',
      'session_status': 'running',
      'captured_at': Timestamp.fromDate(DateTime(2026, 11, 28, 22, 40, 35)),
      'seats': {
        'S01': {'status': 'focused', 'concentration': 95},
        'S02': {'status': 'drowsy', 'concentration': 40},
      },
      'history': [
        {
          'at': Timestamp.fromDate(DateTime(2026, 11, 28, 22, 40, 5)),
          'focused': ['S01', 'S02'],
        },
        {
          'at': Timestamp.fromDate(DateTime(2026, 11, 28, 22, 40, 35)),
          'focused': ['S01', 'S09'], // S09 không có học sinh: không đếm
          'drowsy': ['S02'],
          'scores': {'S01': 95, 'S02': 40, 'S09': 80},
        },
      ],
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
  testWidgets('mỗi 30 s một thông báo, chạm để xem từng em, có SnackBar khi có cảnh báo mới', (tester) async {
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
            seatNames: const {'S01': 'Nguyễn An', 'S02': 'Trần Bình', 'S03': 'Lê Chi'},
            firestore: db,
          ),
        ),
      ),
    ));
    await settle(tester);

    // Mới nhất ở trên; Lê Chi chưa được camera thấy lần nào vẫn được đếm
    final newest = tester.getTopLeft(find.text('22:40:35')).dy;
    expect(newest, lessThan(tester.getTopLeft(find.text('22:40:05')).dy));
    expect(find.text('Tập trung: 1'), findsOneWidget);
    expect(find.text('Buồn ngủ: 1'), findsOneWidget);
    expect(find.text('Tập trung: 2'), findsOneWidget);
    expect(find.text('Không thấy: 1'), findsNWidgets(2));
    expect(find.text('Trần Bình'), findsNothing);

    await tester.tap(find.text('22:40:35'));
    await tester.pumpAndSettle();
    expect(find.text('Buồn ngủ (1)'), findsOneWidget);
    expect(find.text('Trần Bình'), findsOneWidget);
    expect(find.text('40%'), findsOneWidget); // điểm 60 s gần nhất của từng em ở mốc đó
    expect(find.text('Lê Chi'), findsOneWidget);

    expect(find.text('Cảnh báo gần đây (1)'), findsOneWidget);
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
