import 'dart:convert';

import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:edutrack_vision/core/models/parent_model.dart';
import 'package:edutrack_vision/core/services/parent_ai_service.dart';
import 'package:edutrack_vision/core/services/parent_service.dart';
import 'package:edutrack_vision/features/parent/screens/ai_chat_screen.dart';

StudentSession _lesson(
  DateTime day,
  int period,
  String type,
  String subject, {
  double? score,
  bool present = true,
  bool ended = true,
}) {
  final hour = type == 'afternoon' ? 12 + period : 6 + period;
  return StudentSession(
    id: '${day.day}-$type-$period',
    classId: 'c1',
    className: '10A2',
    date: day,
    startTime: DateTime(day.year, day.month, day.day, hour),
    endTime: DateTime(day.year, day.month, day.day, hour, 45),
    period: period,
    sessionType: type,
    subject: subject,
    room: 'P.305',
    teacherName: 'Nguyễn Văn Bình',
    isPresent: present,
    attentionScore: score,
    statusEnded: ended,
  );
}

http.Response _reply(String text) => http.Response(
      jsonEncode({
        'candidates': [
          {
            'content': {
              'role': 'model',
              'parts': [
                {'text': text},
              ],
            },
          },
        ],
      }),
      200,
      headers: {'content-type': 'application/json; charset=utf-8'},
    );

void main() {
  test('hồ sơ gửi AI chỉ có số liệu gộp, không có tên lớp, giáo viên, phòng hay ngày', () {
    final now = DateTime(2026, 12, 13, 20); // chủ nhật
    final monday = DateTime(2026, 12, 7);
    final wednesday = DateTime(2026, 12, 9);
    final profile = learningProfile(
      [
        _lesson(monday, 1, 'morning', 'Toán', score: 90),
        _lesson(monday, 4, 'afternoon', 'Ngữ văn', score: 50),
        _lesson(wednesday, 1, 'morning', 'Toán', score: 80),
        _lesson(wednesday, 2, 'morning', 'Tiếng Anh', present: false),
        // Chưa học thì không tính vắng
        _lesson(DateTime(2026, 12, 15), 3, 'morning', 'Vật lý', present: false, ended: false),
      ],
      now: now,
      className: '10A2',
    );

    for (final line in [
      'Học sinh THPT khối 10.',
      '(có mặt có điểm tập trung: 3, vắng: 1)',
      'Vắng theo môn: Tiếng Anh 1.',
      'Độ tập trung trung bình: 73/100.',
      'Theo buổi:\n- Sáng: 85/100 (2 tiết)\n- Chiều: 50/100 (1 tiết)',
      '- Tiết 1 buổi sáng (07:00): 85/100 (2 tiết)\n- Tiết 4 buổi chiều (16:00): 50/100 (1 tiết)',
      '- Thứ 2: 70/100 (2 tiết)\n- Thứ 4: 80/100 (1 tiết)',
      '- Toán: 85/100 (2 tiết)\n- Ngữ văn: 50/100 (1 tiết)',
      '- Tuần này: 73/100 (3 tiết)',
    ]) {
      expect(profile, contains(line));
    }
    for (final secret in ['10A2', 'Nguyễn Văn Bình', 'P.305', '07/12', '2026', 'Vật lý']) {
      expect(profile, isNot(contains(secret)));
    }
  });

  test('gọi Gemini: khóa trong header, hồ sơ trong systemInstruction, bỏ markdown', () async {
    late http.Request sent;
    final ai = ParentAiService(
      apiKey: 'k',
      model: 'm',
      client: MockClient((req) async {
        sent = req;
        return _reply('**Tóm tắt**\n* Ý một\n- Ý hai');
      }),
    );

    final answer = await ai.ask(profile: 'HỒ SƠ', turns: const [AiTurn.user('Hỏi')]);

    expect(answer, 'Tóm tắt\n• Ý một\n• Ý hai');
    expect(
      sent.url.toString(),
      'https://generativelanguage.googleapis.com/v1beta/models/m:generateContent',
    );
    expect(sent.headers['x-goog-api-key'], 'k');
    final body = jsonDecode(sent.body) as Map<String, dynamic>;
    expect(body['systemInstruction']['parts'][0]['text'], contains('HỒ SƠ'));
    expect(body['contents'], [
      {
        'role': 'user',
        'parts': [
          {'text': 'Hỏi'},
        ],
      },
    ]);
  });

  test('lỗi của Gemini thành câu cho phụ huynh; thiếu khóa thì không gọi mạng', () async {
    final busy = ParentAiService(
      apiKey: 'k',
      client: MockClient((_) async => http.Response('{}', 429)),
    );
    await expectLater(
      busy.ask(profile: '', turns: const [AiTurn.user('?')]),
      throwsA(isA<AiException>().having((e) => e.message, 'message', contains('hết lượt'))),
    );

    final noKey = ParentAiService(
      apiKey: '',
      client: MockClient((_) async => fail('không được gọi mạng khi thiếu khóa')),
    );
    await expectLater(
      noKey.ask(profile: '', turns: const [AiTurn.user('?')]),
      throwsA(isA<AiException>().having(
        (e) => e.message,
        'message',
        'Tính năng đang trong trạng thái phát triển, '
            'vui lòng kiểm tra lại khi có thông báo cập nhật chính thức.',
      )),
    );
  });

  testWidgets('trợ lý AI: chào phụ huynh, tự tóm tắt, rồi trả lời câu hỏi gợi ý', (tester) async {
    final bodies = <Map<String, dynamic>>[];
    final ai = ParentAiService(
      apiKey: 'k',
      client: MockClient((req) async {
        bodies.add(jsonDecode(req.body) as Map<String, dynamic>);
        return _reply(bodies.length == 1 ? 'Con tập trung tốt buổi sáng.' : 'Tiết 1 buổi sáng.');
      }),
    );
    final child = LinkedChild(
      id: 'an',
      name: 'Trần Gia An',
      birthday: '',
      gender: '',
      classes: [ChildClass(id: 'c1', name: '10A2', schoolYear: '2026-2027')],
    );

    await tester.pumpWidget(MaterialApp(
      home: AiChatScreen(
        child: child,
        service: ParentService(db: FakeFirebaseFirestore()),
        ai: ai,
      ),
    ));
    expect(find.textContaining('EduTrack kính chào quý vị phụ huynh'), findsOneWidget);

    await tester.pumpAndSettle();
    expect(find.text('Con tập trung tốt buổi sáng.'), findsOneWidget);
    expect(find.text(kAiOverviewQuestion), findsNothing); // câu hỏi mở đầu là câu ẩn

    await tester.tap(find.text(kAiQuickQuestions.first));
    await tester.pumpAndSettle();
    expect(find.text('Tiết 1 buổi sáng.'), findsOneWidget);

    // Lượt 2 gửi kèm lượt trước; tên con và lớp không bao giờ rời máy
    expect((bodies.last['contents'] as List).map((c) => c['role']), ['user', 'model', 'user']);
    for (final body in bodies) {
      expect(jsonEncode(body), isNot(contains('Trần Gia An')));
      expect(jsonEncode(body), isNot(contains('10A2')));
    }
  });
}
