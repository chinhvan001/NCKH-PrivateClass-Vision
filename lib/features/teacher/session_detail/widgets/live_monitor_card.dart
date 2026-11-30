import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';

/// Giám sát trực tiếp của tiết đang diễn ra: backend chép kết quả camera AI
/// (30 giây/lần) lên `session_live/{sessionId}`, chỉ giáo viên của tiết đọc.
/// Bản đó theo ghế (S01...), không có tên hay mã học sinh: [seatNames] ghép
/// ghế với tên từ map ghế của tiết. Có cảnh báo mới thì báo bằng SnackBar.
class LiveMonitorCard extends StatefulWidget {
  const LiveMonitorCard({
    super.key,
    required this.sessionId,
    required this.seatNames,
    this.firestore,
  });

  final String sessionId;
  final Map<String, String> seatNames;
  final FirebaseFirestore? firestore;

  @override
  State<LiveMonitorCard> createState() => _LiveMonitorCardState();
}

const _seatStatus = {
  'focused': ('Tập trung', Color(0xFF137A41)),
  'distracted': ('Mất tập trung', Color(0xFFD97706)),
  'drowsy': ('Buồn ngủ', Color(0xFFDC2626)),
  'away': ('Không có mặt', Color(0xFF6B7280)),
};

const _alertTypes = {
  'head_drop': 'Cúi đầu kéo dài',
  'back_turn': 'Quay lưng lại',
  'side_conversation': 'Nói chuyện riêng',
};

class _LiveMonitorCardState extends State<LiveMonitorCard> {
  StreamSubscription<DocumentSnapshot<Map<String, dynamic>>>? _subscription;
  Map<String, dynamic>? _live;
  bool _loaded = false;
  String? _error;
  final Set<String> _seenAlerts = {};

  @override
  void initState() {
    super.initState();
    _subscription = (widget.firestore ?? FirebaseFirestore.instance)
        .collection('session_live')
        .doc(widget.sessionId)
        .snapshots()
        .listen(_onSnapshot, onError: (Object e) {
      if (mounted) setState(() => _error = '$e');
    });
  }

  @override
  void dispose() {
    _subscription?.cancel();
    super.dispose();
  }

  String _who(dynamic seat) {
    final id = (seat ?? '').toString();
    return widget.seatNames[id] ?? 'Ghế $id';
  }

  List<Map<String, dynamic>> _alerts(Map<String, dynamic>? live) => [
        for (final a in (live?['alerts'] as List? ?? const []))
          if (a is Map) Map<String, dynamic>.from(a),
      ];

  void _onSnapshot(DocumentSnapshot<Map<String, dynamic>> snapshot) {
    final live = snapshot.data();
    final fresh = _alerts(live)
        .where((a) => !_seenAlerts.contains(a['id']?.toString()))
        .toList();
    _seenAlerts.addAll(fresh.map((a) => a['id']?.toString() ?? ''));
    // Lần đọc đầu chỉ ghi nhận cảnh báo cũ, không báo lại
    final notify = _loaded && fresh.isNotEmpty;
    if (!mounted) return;
    setState(() {
      _live = live;
      _loaded = true;
      _error = null;
    });
    if (notify) {
      final lines = fresh
          .take(3)
          .map((a) => '${_alertTypes[a['type']] ?? a['type']}: ${_who(a['seat_id'])}')
          .join('\n');
      final more = fresh.length > 3 ? '\n+${fresh.length - 3} cảnh báo khác' : '';
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        SnackBar(
          content: Text('Cảnh báo mới (${fresh.length})\n$lines$more'),
          backgroundColor: const Color(0xFFB45309),
          duration: const Duration(seconds: 6),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final live = _live;
    final seats = <String, Map<String, dynamic>>{
      for (final e in ((live?['seats'] as Map?) ?? const {}).entries)
        if (e.value is Map) e.key.toString(): Map<String, dynamic>.from(e.value as Map),
    };
    final counts = <String, int>{};
    for (final s in seats.values) {
      final status = (s['status'] ?? '').toString();
      counts[status] = (counts[status] ?? 0) + 1;
    }
    final attention = seats.entries
        .where((e) => e.value['status'] == 'drowsy' || e.value['status'] == 'distracted')
        .toList()
      ..sort((a, b) => ((a.value['concentration'] as num?) ?? 0)
          .compareTo((b.value['concentration'] as num?) ?? 0));
    final captured = live?['captured_at'];
    final updated = captured is Timestamp ? captured.toDate() : null;
    final paused = live?['session_status'] == 'paused';

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE5E7EB)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.videocam_outlined, color: AppColors.brand, size: 20),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Giám sát trực tiếp',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: AppColors.navy),
                ),
              ),
              Text(
                paused
                    ? 'Tạm dừng'
                    : updated == null
                        ? ''
                        : 'Cập nhật ${_hms(updated.toLocal())}',
                style: const TextStyle(fontSize: 12, color: Color(0xFF6B7280)),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (_error != null)
            Text('Không đọc được dữ liệu trực tiếp: $_error',
                style: const TextStyle(color: Colors.redAccent, fontSize: 13))
          else if (!_loaded || seats.isEmpty)
            const Text(
              'Đang chờ camera AI gửi kết quả (30 giây/lần)...',
              style: TextStyle(fontSize: 13, color: Color(0xFF6B7280)),
            )
          else ...[
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final entry in _seatStatus.entries)
                  _chip('${entry.value.$1}: ${counts[entry.key] ?? 0}', entry.value.$2),
              ],
            ),
            if (attention.isNotEmpty) ...[
              const SizedBox(height: 14),
              const Text('Cần chú ý',
                  style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.navy)),
              const SizedBox(height: 6),
              for (final e in attention.take(6))
                _line(
                  _who(e.key),
                  '${_seatStatus[e.value['status']]?.$1 ?? e.value['status']} · ${e.value['concentration'] ?? '--'}%',
                  _seatStatus[e.value['status']]?.$2 ?? Colors.grey,
                ),
            ],
          ],
          if (_alerts(live).isNotEmpty) ...[
            const SizedBox(height: 14),
            Text('Cảnh báo gần đây (${live?['alert_count'] ?? _alerts(live).length})',
                style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.navy)),
            const SizedBox(height: 6),
            for (final a in _alerts(live).take(5))
              _line(
                '${_alertTypes[a['type']] ?? a['type']} · ${_who(a['seat_id'])}',
                'phút ${(((a['start_sec'] as num?) ?? 0) / 60).floor()} · ${((a['duration_sec'] as num?) ?? 0).round()} giây',
                const Color(0xFFB45309),
              ),
          ],
        ],
      ),
    );
  }

  static String _hms(DateTime t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}:${t.second.toString().padLeft(2, '0')}';

  Widget _chip(String text, Color color) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.1),
          borderRadius: BorderRadius.circular(20),
        ),
        child: Text(text, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color)),
      );

  Widget _line(String left, String right, Color color) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            Container(width: 6, height: 6, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
            const SizedBox(width: 8),
            Expanded(child: Text(left, style: const TextStyle(fontSize: 13))),
            Text(right, style: TextStyle(fontSize: 12, color: color, fontWeight: FontWeight.w600)),
          ],
        ),
      );
}
