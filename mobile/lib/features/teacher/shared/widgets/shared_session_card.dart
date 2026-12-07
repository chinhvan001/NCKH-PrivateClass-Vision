import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';
import '../../../../core/models/session_model.dart';
import '../seat_status.dart';

/// Màu theo trạng thái tiết: xanh lá đang diễn ra, xanh dương sắp diễn ra,
/// xám đã diễn ra.
Color sessionColor(SessionModel session) => session.status == 'Đang diễn ra'
    ? SeatStatus.focused.color
    : session.isEnded
    ? AppColors.muted
    : AppColors.brand;

class SharedSessionCard extends StatelessWidget {
  final SessionModel session;
  final VoidCallback onTap;
  final bool showClassInfo;

  const SharedSessionCard({
    super.key,
    required this.session,
    required this.onTap,
    this.showClassInfo = false,
  });

  @override
  Widget build(BuildContext context) {
    final bool isLive = session.status == 'Đang diễn ra';
    final color = sessionColor(session);
    final present = session.presentStudent;
    final score = session.avgAttentionScore;

    return GestureDetector(
      onTap: onTap,
      child: Container(
        // Vạch màu trạng thái ở mép trái
        padding: const EdgeInsets.only(left: 5),
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: isLive ? const Color(0xFFF0FDF4) : Colors.white,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(
              color: isLive ? SeatStatus.focused.border : AppColors.hair,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 4,
                    ),
                    decoration: BoxDecoration(
                      color: AppColors.lightBlue,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      session.date,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: AppColors.brand,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    '${session.start} - ${session.end}',
                    style: const TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: AppColors.navy,
                    ),
                  ),
                  const Spacer(),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 8,
                      vertical: 3,
                    ),
                    decoration: BoxDecoration(
                      color: color.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: Text(
                      session.status,
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        color: color,
                      ),
                    ),
                  ),
                ],
              ),

              if (showClassInfo) ...[
                const SizedBox(height: 12),
                Row(
                  children: [
                    const Icon(
                      Icons.class_outlined,
                      size: 14,
                      color: AppColors.muted,
                    ),
                    const SizedBox(width: 4),
                    Text(
                      session.className,
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.bold,
                        color: AppColors.navy,
                      ),
                    ),
                    const SizedBox(width: 12),
                    const Icon(
                      Icons.meeting_room_outlined,
                      size: 14,
                      color: AppColors.muted,
                    ),
                    const SizedBox(width: 4),
                    Text(
                      session.room,
                      style: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w500,
                        color: AppColors.navy,
                      ),
                    ),
                  ],
                ),
              ],

              const SizedBox(height: 12),
              Row(
                children: [
                  _metric(
                    Icons.people_outline,
                    'Có mặt: ${present > 0 ? present : "--"}/${session.size}',
                    present > 0 && session.size > 0
                        ? attendanceColor(present / session.size)
                        : AppColors.muted,
                  ),
                  const SizedBox(width: 8),
                  _metric(
                    Icons.insights_outlined,
                    'Tập trung: ${score > 0 ? "${score.round()}%" : "--"}',
                    score > 0 ? focusColor(score) : AppColors.muted,
                  ),
                ],
              ),
              if (session.note.isNotEmpty) ...[
                const SizedBox(height: 8),
                Text(
                  'Ghi chú: ${session.note}',
                  style: const TextStyle(
                    fontSize: 12,
                    fontStyle: FontStyle.italic,
                    color: AppColors.muted,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Widget _metric(IconData icon, String text, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: color),
          const SizedBox(width: 4),
          Text(
            text,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w700,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}
