import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';
import '../../../../core/models/session_model.dart';
import '../../shared/seat_status.dart';

/// Thông số của lớp chủ nhiệm; null: chưa có dữ liệu.
typedef HomeroomStats = ({
  int lessons,
  int? focus, // 0–100
  double? attendance, // 0–1
  List<({String subject, int focus})> subjects, // môn thấp điểm nhất trước
});

/// Tính trên các tiết đã học. Tiết chưa có điểm hoặc chưa điểm danh (0) không kéo
/// trung bình xuống.
HomeroomStats homeroomStats(List<SessionModel> sessions, int classSize) {
  double? average(Iterable<double> values) =>
      values.isEmpty ? null : values.reduce((a, b) => a + b) / values.length;

  final held = sessions.where((s) => s.held && s.isEnded).toList();
  final scored = held.where((s) => s.avgAttentionScore > 0).toList();
  final bySubject = <String, List<double>>{};
  for (final s in scored) {
    bySubject
        .putIfAbsent(s.subject.isEmpty ? 'Chưa rõ môn' : s.subject, () => [])
        .add(s.avgAttentionScore);
  }
  return (
    lessons: held.length,
    focus: average(scored.map((s) => s.avgAttentionScore))?.round(),
    attendance: classSize == 0
        ? null
        : average(held
            .where((s) => s.presentStudent > 0)
            .map((s) => (s.presentStudent / classSize).clamp(0.0, 1.0))),
    subjects: [
      for (final e in bySubject.entries)
        (subject: e.key, focus: average(e.value)!.round()),
    ]..sort((a, b) => a.focus.compareTo(b.focus)),
  );
}

/// Ba thẻ thông số và độ tập trung theo môn của lớp chủ nhiệm.
class HomeroomStatsView extends StatelessWidget {
  const HomeroomStatsView({super.key, required this.stats});

  final HomeroomStats stats;

  @override
  Widget build(BuildContext context) {
    final focus = stats.focus;
    final attendance = stats.attendance == null ? null : (stats.attendance! * 100).round();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            _tile(
              Icons.insights_rounded,
              'Tập trung TB',
              focus == null ? '--' : '$focus%',
              focus == null ? AppColors.muted : focusColor(focus),
            ),
            const SizedBox(width: 10),
            _tile(
              Icons.how_to_reg_rounded,
              'Có mặt TB',
              attendance == null ? '--' : '$attendance%',
              attendance == null ? AppColors.muted : attendanceColor(attendance / 100),
            ),
            const SizedBox(width: 10),
            _tile(
              Icons.event_available_rounded,
              'Tiết đã học',
              '${stats.lessons}',
              AppColors.brand,
            ),
          ],
        ),
        const SizedBox(height: 16),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: AppColors.hair),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Tập trung theo môn',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppColors.navy),
              ),
              if (stats.subjects.isEmpty)
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text(
                    'Chưa có tiết nào có điểm tập trung.',
                    style: TextStyle(fontSize: 13, color: AppColors.muted),
                  ),
                ),
              for (final s in stats.subjects)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Column(
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text(s.subject,
                                style: const TextStyle(fontSize: 13, color: AppColors.navy)),
                          ),
                          Text('${s.focus}%',
                              style: TextStyle(
                                  fontSize: 13, fontWeight: FontWeight.w800, color: focusColor(s.focus))),
                        ],
                      ),
                      const SizedBox(height: 5),
                      LinearProgressIndicator(
                        value: s.focus / 100,
                        minHeight: 7,
                        borderRadius: BorderRadius.circular(4),
                        color: focusColor(s.focus),
                        backgroundColor: AppColors.hair,
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _tile(IconData icon, String label, String value, Color color) => Expanded(
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 12),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.08),
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: color.withValues(alpha: 0.25)),
          ),
          child: Column(
            children: [
              Icon(icon, size: 20, color: color),
              const SizedBox(height: 4),
              Text(value, style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: color)),
              Text(label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 11.5, color: AppColors.muted)),
            ],
          ),
        ),
      );
}
