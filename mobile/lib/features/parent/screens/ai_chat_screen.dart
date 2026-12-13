import 'package:flutter/material.dart';

import 'package:edutrack_vision/core/models/parent_model.dart';
import 'package:edutrack_vision/core/services/parent_ai_service.dart';
import 'package:edutrack_vision/core/services/parent_service.dart';
import 'package:edutrack_vision/features/parent/utils/app_colors.dart';

/// Lời chào cố định, hiện ngay khi mở (không gọi AI).
const String kAiGreeting = 'EduTrack kính chào quý vị phụ huynh!\n'
    'Tôi là trợ lý AI, sẽ nêu tình hình học tập của con và gợi ý cách hỗ trợ con. '
    'Thông tin gửi cho AI chỉ là số liệu tổng hợp, đã bỏ tên, lớp, giáo viên và ngày học.';

const List<String> kAiQuickQuestions = [
  'Con tập trung tốt nhất vào giờ nào?',
  'Con hay mất tập trung vào khung giờ nào?',
  'Con có xu hướng thích môn gì?',
  'Làm sao để giúp con tập trung hơn?',
  'Tóm tắt lại tình hình học tập của con',
];

class _Bubble {
  final bool fromUser;
  final String text;
  final bool isError;

  const _Bubble(this.fromUser, this.text, {this.isError = false});
}

/// Trò chuyện với trợ lý AI về con đang chọn, mở từ bong bóng nổi ở giao diện phụ huynh.
class AiChatScreen extends StatefulWidget {
  final LinkedChild child;
  final ParentService service;

  /// Test thay bằng bản không gọi mạng
  final ParentAiService? ai;

  const AiChatScreen({
    super.key,
    required this.child,
    required this.service,
    this.ai,
  });

  @override
  State<AiChatScreen> createState() => _AiChatScreenState();
}

class _AiChatScreenState extends State<AiChatScreen> {
  late final ParentAiService _ai = widget.ai ?? ParentAiService();
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final _bubbles = <_Bubble>[const _Bubble(false, kAiGreeting)];

  /// Các lượt gửi cho AI (không có lời chào và lỗi)
  final _turns = <AiTurn>[];
  String? _profile;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _send(kAiOverviewQuestion, show: false);
  }

  @override
  void dispose() {
    if (widget.ai == null) _ai.close();
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _send(String question, {bool show = true}) async {
    final q = question.trim();
    if (q.isEmpty || _busy) return;
    setState(() {
      _busy = true;
      if (show) _bubbles.add(_Bubble(true, q));
      _turns.add(AiTurn.user(q));
    });
    _input.clear();
    _scrollDown();

    try {
      final child = widget.child;
      _profile ??= learningProfile(
        await widget.service.getSessionsForStudent(
          studentId: child.id,
          classes: child.classes,
        ),
        now: DateTime.now(),
        className: child.classes.isEmpty ? '' : child.classes.first.name,
      );
      // Gemini cần các lượt xen kẽ bắt đầu bằng câu hỏi: giữ tối đa 11 lượt gần nhất
      final recent = _turns.length > 11 ? _turns.sublist(_turns.length - 11) : _turns;
      final answer = await _ai.ask(profile: _profile!, turns: List.of(recent));
      if (!mounted) return;
      setState(() {
        _turns.add(AiTurn.model(answer));
        _bubbles.add(_Bubble(false, answer));
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _turns.removeLast(); // câu hỏi chưa có trả lời: bỏ để các lượt sau vẫn xen kẽ
        _bubbles.add(_Bubble(
          false,
          e is AiException
              ? e.message
              : 'Không tải được dữ liệu học tập của con. Quý phụ huynh vui lòng thử lại.',
          isError: true,
        ));
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    _scrollDown();
  }

  void _scrollDown() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scroll.hasClients) return;
      _scroll.animateTo(
        _scroll.position.maxScrollExtent,
        duration: const Duration(milliseconds: 250),
        curve: Curves.easeOut,
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.backgroundGrey,
      appBar: AppBar(
        backgroundColor: AppColors.primary,
        foregroundColor: Colors.white,
        titleSpacing: 0,
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Trợ lý AI EduTrack',
              style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
            ),
            Text(
              'Về con: ${widget.child.name}',
              style: const TextStyle(fontSize: 12.5, color: Colors.white70),
            ),
          ],
        ),
      ),
      body: SafeArea(
        top: false,
        child: Column(
          children: [
            Expanded(
              child: ListView.builder(
                controller: _scroll,
                padding: const EdgeInsets.fromLTRB(12, 16, 12, 8),
                itemCount: _bubbles.length + (_busy ? 1 : 0),
                itemBuilder: (context, i) =>
                    i < _bubbles.length ? _bubble(_bubbles[i]) : _typing(),
              ),
            ),
            SizedBox(
              height: 46,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 12),
                itemCount: kAiQuickQuestions.length,
                separatorBuilder: (_, _) => const SizedBox(width: 8),
                itemBuilder: (context, i) => ActionChip(
                  label: Text(kAiQuickQuestions[i]),
                  labelStyle: const TextStyle(fontSize: 13, color: AppColors.primary),
                  backgroundColor: Colors.white,
                  side: const BorderSide(color: AppColors.accentLight),
                  onPressed: _busy ? null : () => _send(kAiQuickQuestions[i]),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 6, 8, 10),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _input,
                      minLines: 1,
                      maxLines: 4,
                      textInputAction: TextInputAction.send,
                      onSubmitted: _send,
                      decoration: InputDecoration(
                        hintText: 'Hỏi về việc học của con...',
                        filled: true,
                        fillColor: Colors.white,
                        isDense: true,
                        contentPadding:
                            const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(24),
                          borderSide: BorderSide.none,
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 4),
                  IconButton.filled(
                    tooltip: 'Gửi',
                    style: IconButton.styleFrom(backgroundColor: AppColors.primary),
                    onPressed: _busy ? null : () => _send(_input.text),
                    icon: const Icon(Icons.send_rounded, color: Colors.white),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _bubble(_Bubble b) {
    final color = b.fromUser
        ? AppColors.primary
        : (b.isError ? AppColors.redLight : Colors.white);
    final textColor = b.fromUser
        ? Colors.white
        : (b.isError ? AppColors.red : AppColors.textPrimary);
    return Align(
      alignment: b.fromUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.82),
        margin: const EdgeInsets.only(bottom: 10),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(b.fromUser ? 16 : 4),
            bottomRight: Radius.circular(b.fromUser ? 4 : 16),
          ),
          boxShadow: b.fromUser
              ? null
              : [
                  BoxShadow(
                    color: Colors.black.withValues(alpha: 0.05),
                    blurRadius: 6,
                    offset: const Offset(0, 2),
                  ),
                ],
        ),
        child: SelectableText(
          b.text,
          style: TextStyle(fontSize: 14.5, height: 1.4, color: textColor),
        ),
      ),
    );
  }

  Widget _typing() {
    return const Align(
      alignment: Alignment.centerLeft,
      child: Padding(
        padding: EdgeInsets.only(left: 4, bottom: 10),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            SizedBox(
              width: 16,
              height: 16,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            SizedBox(width: 10),
            Text(
              'EduTrack đang phân tích...',
              style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
            ),
          ],
        ),
      ),
    );
  }
}
