import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/core/utils/firestore_parsers.dart';

void main() {
  test('ngày sinh hiển thị dd/MM/yyyy cho cả chuỗi web ghi lẫn Timestamp cũ', () {
    expect(FirestoreParsers.displayDate('2010-05-15'), '15/05/2010');
    expect(FirestoreParsers.displayDate(Timestamp.fromDate(DateTime(2010, 5, 15))), '15/05/2010');
    expect(FirestoreParsers.displayDate('15/05/2010'), '15/05/2010');
    expect(FirestoreParsers.displayDate(null), '');
  });

  test('tiết chỉ tính là đã diễn ra khi đã kết thúc, đã giám sát, đã điểm danh hoặc đã có báo cáo', () {
    expect(FirestoreParsers.sessionHeld({'status': 'scheduled'}), isFalse);
    expect(FirestoreParsers.sessionHeld({'status': 'completed'}), isTrue);
    expect(FirestoreParsers.sessionHeld({'status': 'scheduled', 'present_student': 0}), isTrue);
    expect(FirestoreParsers.sessionHeld({'status': 'running', 'started_at': Timestamp.now()}), isTrue);
    // Điểm danh trước giờ rồi web mới hủy tiết: vẫn là tiết không học
    expect(FirestoreParsers.sessionHeld({'status': 'cancelled', 'present_student': 0}), isFalse);
  });

  test('trạng thái tiết theo web: completed đã kết thúc, running/paused đang diễn ra, còn lại theo giờ', () {
    expect(FirestoreParsers.webEnded({'status': 'completed'}), isTrue);
    expect(FirestoreParsers.webEnded({'status': 'running'}), isFalse);
    expect(FirestoreParsers.webEnded({'status': 'paused'}), isFalse);
    expect(FirestoreParsers.webEnded({'status': 'scheduled'}), isNull);
    expect(FirestoreParsers.webEnded({}), isNull);
  });
}
