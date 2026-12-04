import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/features/teacher/session_list/controllers/session_list_controller.dart';

void main() {
  test('lịch dạy của giáo viên không có tiết web đã hủy', () async {
    final db = FakeFirebaseFirestore();
    for (final (id, status) in [('kept', 'scheduled'), ('cancelled', 'cancelled')]) {
      await db.collection('sessions').doc(id).set({
        'class_id': 'c1', 'teacher_id': 'gv1', 'session_date': '2026-12-07', 'start_time': '07:00',
        'end_time': '07:45', 'period': 1, 'status': status,
      });
    }

    final controller = SessionListController(firestore: db, teacherId: 'gv1');
    await controller.loadSessionsForRange(null, null);
    expect(controller.sessions.map((s) => s.id), ['kept']);
  });
}
