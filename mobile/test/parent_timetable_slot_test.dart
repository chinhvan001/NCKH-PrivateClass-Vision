import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/core/models/parent_model.dart';
import 'package:edutrack_vision/core/services/parent_service.dart';

StudentSession _session(int period, String type, {int hour = 7}) =>
    StudentSession(
      id: 's',
      classId: 'c',
      className: '10A2',
      date: DateTime(2026, 12, 14),
      period: period,
      sessionType: type,
      startTime: DateTime(2026, 12, 14, hour),
      subject: 'Toán',
      isPresent: true,
    );

void main() {
  test('tiết chiều của web (tiết 1-5 + afternoon) nằm ở hàng 6-10 của lịch tuần', () {
    expect(_session(1, 'morning').slot, 1);
    expect(_session(5, 'morning').slot, 5);
    expect(_session(1, 'afternoon', hour: 13).slot, 6);
    expect(_session(5, 'afternoon', hour: 16).slot, 10);
    expect(_session(5, 'afternoon').periodInShift, 5);
  });

  test('lịch của con: tiết 1 sáng và tiết 1 chiều cùng ngày (Timestamp như web ghi) ở hai hàng khác nhau', () async {
    final db = FakeFirebaseFirestore();
    for (final (id, type, hour) in [('sang', 'morning', 7), ('chieu', 'afternoon', 13)]) {
      await db.collection('sessions').doc(id).set({
        'class_id': 'c1',
        'subject': 'Toán',
        'session_date': Timestamp.fromDate(DateTime(2026, 12, 14)),
        'start_time': Timestamp.fromDate(DateTime(2026, 12, 14, hour)),
        'end_time': Timestamp.fromDate(DateTime(2026, 12, 14, hour, 45)),
        'session_type': type,
        'period': 1,
        'status': 'scheduled',
      });
    }
    final sessions = await ParentService(db: db).getSessionsForStudent(
      studentId: 'an',
      classes: [ChildClass(id: 'c1', name: '10A2', schoolYear: '2026-2027')],
    );
    expect({for (final s in sessions) s.id: s.slot}, {'sang': 1, 'chieu': 6});
  });

  test('dữ liệu cũ: tiết 6-10, hoặc không có session_type thì xét giờ bắt đầu', () {
    expect(_session(7, '').slot, 7);
    expect(_session(7, '').periodInShift, 2);
    expect(_session(2, '', hour: 14).slot, 7);
    expect(_session(2, '', hour: 8).slot, 2);
  });
}
