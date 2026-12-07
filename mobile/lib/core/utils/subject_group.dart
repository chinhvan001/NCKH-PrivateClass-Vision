/// Các khối môn, theo thứ tự hiện trong bộ lọc.
const subjectGroups = ['Tự nhiên', 'Xã hội', 'Ngoại ngữ', 'Năng khiếu', 'Khác'];

// Xét lần lượt từ trên xuống: "Anh văn" là ngoại ngữ, "Địa lý" là xã hội.
final _rules = <(RegExp, String)>[
  (RegExp(r'^anh|tiếng (anh|pháp|nhật|trung|hàn|đức|nga)|ngoại ngữ'), 'Ngoại ngữ'),
  (RegExp(r'sinh hoạt|chào cờ'), 'Khác'),
  (RegExp(r'âm nhạc|m[ỹĩ] thuật|thể dục|thể chất'), 'Năng khiếu'),
  (RegExp(r'văn|tiếng việt|sử|địa|kinh tế|pháp luật|công dân|xã hội'), 'Xã hội'),
  (RegExp(r'toán|đại số|hình học|giải tích|l[ýí]|h[óo][aá]|sinh|^tin|công nghệ|tự nhiên'), 'Tự nhiên'),
];

/// Khối của một môn. Web lưu tên môn dạng chữ tự do ("Hóa 12", "Toán Nâng Cao") nên đoán theo tên.
String subjectGroup(String subject) {
  final name = subject.trim().toLowerCase();
  for (final (pattern, group) in _rules) {
    if (pattern.hasMatch(name)) return group;
  }
  return 'Khác';
}
