import 'package:flutter/material.dart';

/// Trạng thái của học sinh trong tiết và màu dùng chung cho sơ đồ, thông báo
/// trực tiếp: xanh tập trung, cam mất tập trung, đỏ buồn ngủ, xám vắng.
enum SeatStatus {
  focused('Tập trung', Color(0xFF15803D), Color(0xFFDCFCE7), Color(0xFF86EFAC)),
  distracted('Mất tập trung', Color(0xFFC2410C), Color(0xFFFFEDD5), Color(0xFFFDBA74)),
  drowsy('Buồn ngủ', Color(0xFFB91C1C), Color(0xFFFEE2E2), Color(0xFFFCA5A5)),
  away('Vắng', Color(0xFF64748B), Color(0xFFE2E8F0), Color(0xFFCBD5E1));

  const SeatStatus(this.label, this.color, this.background, this.border);

  final String label;
  final Color color;
  final Color background;
  final Color border;

  /// `status` camera AI ghi: focused, distracted, drowsy, away.
  static SeatStatus? parse(dynamic raw) => values.asNameMap()[raw];
}

/// Màu của điểm tập trung (0–100): cùng ngưỡng với app phụ huynh.
Color focusColor(num score) => score >= 80
    ? SeatStatus.focused.color
    : score >= 60
        ? SeatStatus.distracted.color
        : SeatStatus.drowsy.color;

/// Màu của tỉ lệ có mặt (0–1).
Color attendanceColor(double rate) => rate >= 0.9
    ? SeatStatus.focused.color
    : rate >= 0.7
        ? SeatStatus.distracted.color
        : SeatStatus.drowsy.color;
