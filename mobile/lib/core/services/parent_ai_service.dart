import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'package:edutrack_vision/core/models/parent_model.dart';

/// Một lượt trò chuyện với trợ lý AI: của phụ huynh hoặc của Gemini.
class AiTurn {
  final bool fromUser;
  final String text;

  const AiTurn.user(this.text) : fromUser = true;
  const AiTurn.model(this.text) : fromUser = false;
}

/// Lỗi của trợ lý AI, đã viết thành câu cho phụ huynh đọc.
class AiException implements Exception {
  final String message;

  const AiException(this.message);

  @override
  String toString() => message;
}

/// Câu hỏi ẩn mở đầu cuộc trò chuyện: AI tự nêu tình trạng của con và hướng giải quyết.
const String kAiOverviewQuestion =
    'Hãy nêu tình trạng học tập hiện tại của con: con tập trung tốt nhất và hay mất '
    'tập trung vào khung giờ nào, có xu hướng thích môn nào, rồi đưa ra hướng giải quyết. '
    'Không cần chào hỏi.';

const List<String> _kWeekdays = [
  'Thứ 2',
  'Thứ 3',
  'Thứ 4',
  'Thứ 5',
  'Thứ 6',
  'Thứ 7',
  'Chủ nhật',
];

/// Hồ sơ học tập của con để gửi cho AI: chỉ số liệu gộp theo buổi, tiết, thứ, môn và
/// tuần. Không có tên, lớp, giáo viên, phòng, ghi chú hay ngày cụ thể; lớp chỉ còn khối.
String learningProfile(
  List<StudentSession> sessions, {
  required DateTime now,
  String className = '',
}) {
  final ended = sessions.where((s) => s.stateAt(now) == SessionState.ended);
  final scored = [
    for (final s in ended)
      if (s.isPresent && s.attentionScore != null) s,
  ];
  final absent = [
    for (final s in ended)
      if (!s.isPresent) s,
  ];
  final grade = RegExp(r'^\d+').stringMatch(className.trim());

  final lines = [
    if (grade != null) 'Học sinh THPT khối $grade.',
    'Số tiết đã học có dữ liệu: ${scored.length + absent.length} '
        '(có mặt có điểm tập trung: ${scored.length}, vắng: ${absent.length}).',
    if (absent.isNotEmpty) 'Vắng theo môn: ${_counts(absent)}.',
  ];
  if (scored.isEmpty) return [...lines, 'Chưa có điểm tập trung nào.'].join('\n');

  final recent = scored.where((s) => _weeksAgo(s.date, now) < 6);
  return [
    ...lines,
    'Độ tập trung trung bình: ${_avg(scored)}/100.',
    _group('Theo buổi:', scored, (s) => s.isAfternoon ? 'Chiều' : 'Sáng',
        (s) => s.isAfternoon ? 1 : 0),
    _group('Theo tiết:', scored, _slotLabel, (s) => s.slot),
    _group('Theo thứ:', scored, (s) => _kWeekdays[s.date.weekday - 1],
        (s) => s.date.weekday),
    _group('Theo môn (từ cao xuống thấp):', scored, (s) => s.subject, null),
    _group('Theo tuần (cũ đến mới):', recent,
        (s) => _weekLabel(_weeksAgo(s.date, now)), (s) => -_weeksAgo(s.date, now)),
  ].join('\n');
}

/// Gộp theo [key], mỗi nhóm một dòng "- nhóm: điểm/100 (số tiết)". Sắp theo [order],
/// không có thì theo điểm từ cao xuống thấp.
String _group(
  String title,
  Iterable<StudentSession> items,
  String Function(StudentSession) key,
  int Function(StudentSession)? order,
) {
  final groups = <String, List<StudentSession>>{};
  for (final s in items) {
    (groups[key(s)] ??= []).add(s);
  }
  final keys = groups.keys.toList()
    ..sort((a, b) => order != null
        ? order(groups[a]!.first).compareTo(order(groups[b]!.first))
        : _avg(groups[b]!).compareTo(_avg(groups[a]!)));
  return [
    title,
    for (final k in keys) '- $k: ${_avg(groups[k]!)}/100 (${groups[k]!.length} tiết)',
  ].join('\n');
}

int _avg(List<StudentSession> list) =>
    (list.map((s) => s.attentionScore!).reduce((a, b) => a + b) / list.length).round();

String _counts(List<StudentSession> list) {
  final counts = <String, int>{};
  for (final s in list) {
    counts[s.subject] = (counts[s.subject] ?? 0) + 1;
  }
  return counts.entries.map((e) => '${e.key} ${e.value}').join(', ');
}

String _slotLabel(StudentSession s) {
  final start = s.startTime;
  final time = start == null
      ? ''
      : ' (${start.hour.toString().padLeft(2, '0')}:${start.minute.toString().padLeft(2, '0')})';
  return 'Tiết ${s.periodInShift} buổi ${s.isAfternoon ? 'chiều' : 'sáng'}$time';
}

/// Số tuần trước tuần của [now] (tuần tính từ thứ 2)
int _weeksAgo(DateTime day, DateTime now) {
  DateTime monday(DateTime d) => DateTime.utc(d.year, d.month, d.day - (d.weekday - 1));
  return monday(now).difference(monday(day)).inDays ~/ 7;
}

String _weekLabel(int weeksAgo) => weeksAgo == 0 ? 'Tuần này' : '$weeksAgo tuần trước';

/// Chỉ dẫn cho Gemini, kèm hồ sơ đã ẩn danh của con.
String aiSystemPrompt(String profile) => '''
Bạn là trợ lý AI của EduTrack Vision, trò chuyện bằng tiếng Việt với phụ huynh của một học sinh THPT. Gọi người dùng là "quý phụ huynh", gọi học sinh là "con".

Dữ liệu duy nhất bạn có là hồ sơ học tập đã ẩn danh dưới đây. Điểm tập trung (0-100) do camera lớp học ước lượng từ tư thế ngồi, không nhận diện khuôn mặt: từ 80 là tốt, từ 60 đến 79 là khá, dưới 60 là cần chú ý. Đây chỉ là ước lượng, có thể sai lệch.

Quy tắc:
- Chỉ dựa vào số liệu trong hồ sơ, không bịa thêm số liệu hay sự việc. Nhóm nào có dưới 3 tiết thì nói rõ là chưa đủ dữ liệu để kết luận.
- Điểm tập trung cao ở một môn chỉ cho thấy con có thể hứng thú với môn đó, không khẳng định chắc chắn.
- Không chẩn đoán bệnh hay vấn đề tâm lý. Nếu điểm thấp kéo dài hoặc con vắng nhiều, khuyên quý phụ huynh trao đổi với giáo viên chủ nhiệm.
- Hướng giải quyết phải cụ thể, làm được ở nhà: giấc ngủ, bữa sáng, nghỉ ngơi giữa buổi, sắp xếp lịch ôn bài, trò chuyện để hiểu con.
- Trả lời ngắn gọn, không quá 200 từ, bằng văn bản thuần: không dùng markdown hay dấu *, gạch đầu dòng bằng "• ".
- Câu hỏi không liên quan đến việc học của con thì lịch sự từ chối.

Hồ sơ học tập của con (đã ẩn danh):
$profile''';

/// Gemini vẫn hay trả markdown dù đã dặn: bỏ dấu đậm và tiêu đề, gạch đầu dòng thành "• ".
String plainText(String text) => text
    .replaceAll('**', '')
    .replaceAll(RegExp(r'^#+\s*', multiLine: true), '')
    .replaceAll(RegExp(r'^\s*[*-]\s+', multiLine: true), '• ')
    .trim();

/// Trợ lý AI cho phụ huynh: gọi Gemini API (gói miễn phí) bằng khóa đưa vào lúc build
/// (--dart-define=GEMINI_API_KEY=...). Chỉ gửi hồ sơ từ [learningProfile] và câu hỏi.
class ParentAiService {
  ParentAiService({http.Client? client, String? apiKey, String? model})
      : _client = client ?? http.Client(),
        _apiKey = apiKey ?? const String.fromEnvironment('GEMINI_API_KEY'),
        _model = model ??
            // Bản Lite trả lời trong vài giây; gemini-flash-latest mất 50-70 s ở gói miễn phí
            const String.fromEnvironment('GEMINI_MODEL', defaultValue: 'gemini-flash-lite-latest');

  final http.Client _client;
  final String _apiKey;
  final String _model;

  void close() => _client.close();

  /// [turns] xen kẽ phụ huynh/AI, bắt đầu và kết thúc bằng câu của phụ huynh.
  Future<String> ask({required String profile, required List<AiTurn> turns}) async {
    if (_apiKey.isEmpty) {
      throw const AiException(
        'Tính năng đang trong trạng thái phát triển, '
        'vui lòng kiểm tra lại khi có thông báo cập nhật chính thức.',
      );
    }
    final http.Response res;
    try {
      res = await _client
          .post(
            Uri.parse(
              'https://generativelanguage.googleapis.com/v1beta/models/$_model:generateContent',
            ),
            headers: {'Content-Type': 'application/json', 'x-goog-api-key': _apiKey},
            body: jsonEncode({
              'systemInstruction': {
                'parts': [
                  {'text': aiSystemPrompt(profile)},
                ],
              },
              'contents': [
                for (final t in turns)
                  {
                    'role': t.fromUser ? 'user' : 'model',
                    'parts': [
                      {'text': t.text},
                    ],
                  },
              ],
            }),
          )
          .timeout(const Duration(seconds: 60));
    } catch (e) {
      debugPrint('ParentAiService: $e');
      throw const AiException(
        'Không kết nối được trợ lý AI. Quý phụ huynh kiểm tra mạng rồi thử lại.',
      );
    }

    if (res.statusCode != 200) {
      debugPrint('ParentAiService: HTTP ${res.statusCode} ${res.body}');
      throw AiException(switch (res.statusCode) {
        429 => 'Trợ lý AI đã hết lượt miễn phí trong lúc này. '
            'Quý phụ huynh vui lòng thử lại sau ít phút.',
        400 || 401 || 403 => 'Trợ lý AI chưa được cấu hình đúng (khóa Gemini API không hợp lệ).',
        404 => 'Không tìm thấy mô hình AI "$_model".',
        _ => 'Trợ lý AI đang gặp sự cố (mã ${res.statusCode}). '
            'Quý phụ huynh vui lòng thử lại sau.',
      });
    }

    try {
      final data = jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
      final parts = (data['candidates'] as List).first['content']['parts'] as List;
      final text = parts
          .where((p) => p['thought'] != true)
          .map((p) => (p['text'] ?? '').toString())
          .join();
      if (text.trim().isNotEmpty) return plainText(text);
    } catch (e) {
      debugPrint('ParentAiService: không đọc được câu trả lời: $e');
    }
    throw const AiException(
      'Trợ lý AI chưa trả lời được câu này. Quý phụ huynh thử hỏi cách khác.',
    );
  }
}
