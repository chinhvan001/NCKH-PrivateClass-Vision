import 'package:flutter_test/flutter_test.dart';

import 'package:edutrack_vision/core/utils/subject_group.dart';

void main() {
  test('xếp môn vào khối theo tên, kể cả tên tự do', () {
    const expected = {
      'Tự nhiên': ['Toán', 'Toán 12', 'Đại Số', 'Hình Học', 'Vật lý', 'Vật lí', 'Hóa học', 'Hoá 12', 'Sinh học',
        'Tin học', 'Công nghệ'],
      'Xã hội': ['Ngữ văn', 'Văn', 'Lịch sử', 'Địa lý', 'Giáo dục kinh tế và pháp luật'],
      'Ngoại ngữ': ['Tiếng Anh', 'Anh văn'],
      'Năng khiếu': ['Âm nhạc', 'Mỹ thuật', 'Thể dục'],
      'Khác': ['Sinh hoạt lớp', 'Buổi học', ''],
    };
    expected.forEach((group, subjects) {
      expect(subjectGroups, contains(group));
      for (final s in subjects) {
        expect(subjectGroup(s), group, reason: s);
      }
    });
  });
}
