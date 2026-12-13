import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';
import '../seat_status.dart';

/// Một mốc 30 s của một em: trạng thái lúc đó và điểm tập trung 60 s gần nhất
/// (null khi camera không thấy em, hoặc mốc của backend cũ chưa ghi điểm).
typedef FocusPoint = ({DateTime at, SeatStatus status, int? score});

/// Biểu đồ tập trung của một em trong tiết: đường điểm theo giờ, chấm tô theo
/// mức (cùng ngưỡng app phụ huynh), dải màu bên dưới là trạng thái ở từng mốc.
/// Không có điểm ở mốc nào (vắng, mốc cũ) thì đường đứt ở đó.
class FocusTimelineChart extends StatelessWidget {
  const FocusTimelineChart({super.key, required this.points});

  final List<FocusPoint> points;

  @override
  Widget build(BuildContext context) {
    if (points.isEmpty) {
      return const Text(
        'Chưa có diễn biến theo thời gian của tiết này.',
        style: TextStyle(fontSize: 13, color: AppColors.muted),
      );
    }
    final scored = points.where((p) => p.score != null).toList();
    final String summary;
    if (scored.isEmpty) {
      summary = 'Mốc của tiết này chỉ có trạng thái, chưa có điểm.';
    } else {
      final average = scored.map((p) => p.score!).reduce((a, b) => a + b) / scored.length;
      final lowest = scored.reduce((a, b) => b.score! < a.score! ? b : a);
      summary = 'Trung bình ${average.round()}% · thấp nhất ${lowest.score}% lúc ${hm(lowest.at)}';
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(summary, style: const TextStyle(fontSize: 12.5, color: AppColors.navy)),
        const SizedBox(height: 8),
        SizedBox(
          height: 170,
          width: double.infinity,
          child: CustomPaint(painter: _FocusPainter(points)),
        ),
        const SizedBox(height: 6),
        const Text(
          'Điểm 60 giây gần nhất, 30 giây/lần · dải màu: trạng thái ở từng mốc',
          style: TextStyle(fontSize: 11, color: AppColors.muted),
        ),
      ],
    );
  }

  static String hm(DateTime t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
}

class _FocusPainter extends CustomPainter {
  _FocusPainter(this.points);

  final List<FocusPoint> points;

  static const double _left = 34, _right = 8, _top = 8, _band = 8, _labels = 16;
  static const _gapSec = 90; // hai mốc cách hơn thế (tạm dừng, mất camera) thì không nối

  @override
  void paint(Canvas canvas, Size size) {
    final plotW = size.width - _left - _right;
    final plotH = size.height - _top - _band - _labels - 4;
    final t0 = points.first.at, t1 = points.last.at;
    final span = t1.difference(t0).inMilliseconds;
    double xOf(DateTime t) =>
        span <= 0 ? _left + plotW / 2 : _left + plotW * t.difference(t0).inMilliseconds / span;
    double yOf(int score) => _top + plotH * (1 - score.clamp(0, 100) / 100);

    final grid = Paint()
      ..color = AppColors.hair
      ..strokeWidth = 1;
    for (final v in const [0, 50, 100]) {
      canvas.drawLine(Offset(_left, yOf(v)), Offset(size.width - _right, yOf(v)), grid);
      _text(canvas, '$v%', Offset(_left - 6, yOf(v)), alignRight: true);
    }

    // Dải trạng thái: mỗi mốc tô tới mốc sau
    final bandTop = _top + plotH + 4;
    for (var i = 0; i < points.length; i++) {
      final x = xOf(points[i].at);
      final next = i + 1 < points.length ? xOf(points[i + 1].at) : x + 4;
      canvas.drawRect(
        Rect.fromLTRB(x, bandTop, next.clamp(x + 2, size.width - _right + 4), bandTop + _band),
        Paint()..color = points[i].status.color.withValues(alpha: 0.8),
      );
    }

    // Đường điểm, đứt ở mốc không có điểm hoặc khi cách quá xa
    final line = Paint()
      ..color = AppColors.brand
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2
      ..strokeJoin = StrokeJoin.round;
    FocusPoint? previous;
    for (final p in points) {
      final prev = previous;
      if (p.score != null &&
          prev != null &&
          prev.score != null &&
          p.at.difference(prev.at).inSeconds <= _gapSec) {
        canvas.drawLine(Offset(xOf(prev.at), yOf(prev.score!)), Offset(xOf(p.at), yOf(p.score!)), line);
      }
      previous = p;
    }
    final radius = points.length > 40 ? 2.5 : 3.5;
    for (final p in points) {
      if (p.score == null) continue;
      final c = Offset(xOf(p.at), yOf(p.score!));
      canvas.drawCircle(c, radius + 1, Paint()..color = Colors.white);
      canvas.drawCircle(c, radius, Paint()..color = focusColor(p.score!));
    }

    // Giờ: đầu, giữa, cuối tiết
    final labelY = bandTop + _band + _labels / 2 + 2;
    _text(canvas, FocusTimelineChart.hm(t0), Offset(_left, labelY));
    if (span > 0) {
      _text(canvas, FocusTimelineChart.hm(t1), Offset(size.width - _right, labelY), alignRight: true);
      if (plotW > 200) {
        _text(canvas, FocusTimelineChart.hm(t0.add(Duration(milliseconds: span ~/ 2))),
            Offset(_left + plotW / 2, labelY), center: true);
      }
    }
  }

  void _text(Canvas canvas, String text, Offset at, {bool alignRight = false, bool center = false}) {
    final painter = TextPainter(
      text: TextSpan(text: text, style: const TextStyle(fontSize: 10, color: AppColors.muted)),
      textDirection: TextDirection.ltr,
    )..layout();
    final dx = alignRight ? at.dx - painter.width : (center ? at.dx - painter.width / 2 : at.dx);
    painter.paint(canvas, Offset(dx, at.dy - painter.height / 2));
  }

  @override
  bool shouldRepaint(covariant _FocusPainter oldDelegate) => oldDelegate.points != points;
}
