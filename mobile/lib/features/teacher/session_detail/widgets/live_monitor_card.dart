import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';
import '../../../../core/constants/firestore_constants.dart';
import '../../shared/seat_status.dart';

/// Giám sát trực tiếp của tiết đang diễn ra: backend chép kết quả camera AI
/// (30 giây/lần) lên `session_live/{sessionId}`, chỉ giáo viên của tiết đọc.
/// Mỗi kết quả là một thông báo theo giờ; chạm để xem từng em. Bản đó theo
/// ghế (S01...), không có tên hay mã học sinh: [seatNames] ghép ghế với tên từ
/// map ghế của tiết. Có cảnh báo mới thì báo bằng SnackBar.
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

const _alertTypes = {
  'head_drop': 'Cúi đầu kéo dài',
  'back_turn': 'Quay lưng lại',
  'side_conversation': 'Nói chuyện riêng',
};

/// Một thông báo: giờ camera AI gửi, các ghế theo trạng thái và điểm 60 s gần
/// nhất của từng ghế (mốc của backend cũ không có điểm).
typedef _Notice = ({DateTime at, Map<SeatStatus, List<String>> seats, Map<String, int> scores});

class _LiveMonitorCardState extends State<LiveMonitorCard> {
  static const int _collapsedCount = 4;

  // Em cần chú ý hiện trước
  static const _order = [
    SeatStatus.drowsy,
    SeatStatus.distracted,
    SeatStatus.focused,
    SeatStatus.away,
  ];

  StreamSubscription<DocumentSnapshot<Map<String, dynamic>>>? _subscription;
  Map<String, dynamic>? _live;
  bool _loaded = false;
  bool _showAll = false;
  String? _error;
  final Set<String> _seenAlerts = {};

  @override
  void initState() {
    super.initState();
    _subscription = (widget.firestore ?? FirebaseFirestore.instance)
        .collection(FirestoreConstants.sessionLive)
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

  /// Ở đây `away` là camera không thấy em đó lúc gửi, chưa chắc vắng cả tiết.
  String _label(SeatStatus s) => s == SeatStatus.away ? 'Không thấy' : s.label;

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

  /// Các thông báo, mới nhất trước. Backend cũ chưa ghi `history` thì chỉ có
  /// bản mới nhất.
  List<_Notice> _notices(Map<String, dynamic>? live) {
    final notices = <_Notice>[];
    for (final entry in (live?['history'] as List? ?? const [])) {
      if (entry is! Map || entry['at'] is! Timestamp) continue;
      notices.add(_notice(entry['at'] as Timestamp, {
        for (final status in SeatStatus.values)
          for (final seat in (entry[status.name] as List? ?? const []))
            seat.toString(): status,
      }, {
        for (final e in ((entry['scores'] as Map?) ?? const {}).entries)
          if (e.value is num) e.key.toString(): (e.value as num).round(),
      }));
    }
    final seats = live?['seats'];
    final at = live?['captured_at'];
    if (notices.isEmpty && seats is Map && seats.isNotEmpty && at is Timestamp) {
      notices.add(_notice(at, {
        for (final e in seats.entries)
          if (e.value is Map)
            e.key.toString(): SeatStatus.parse((e.value as Map)['status']) ?? SeatStatus.away,
      }, {
        for (final e in seats.entries)
          if (e.value is Map && (e.value as Map)['concentration'] is num)
            e.key.toString(): ((e.value as Map)['concentration'] as num).round(),
      }));
    }
    return notices.reversed.toList();
  }

  /// Tính theo học sinh của tiết: em camera chưa thấy lần nào không có trong kết
  /// quả vẫn được đếm, người ở ghế không có học sinh thì bỏ qua.
  _Notice _notice(Timestamp at, Map<String, SeatStatus> statuses, Map<String, int> scores) {
    final ids = widget.seatNames.isEmpty ? statuses.keys : widget.seatNames.keys;
    final seats = <SeatStatus, List<String>>{};
    for (final id in ids) {
      seats.putIfAbsent(statuses[id] ?? SeatStatus.away, () => []).add(id);
    }
    return (at: at.toDate().toLocal(), seats: seats, scores: scores);
  }

  @override
  Widget build(BuildContext context) {
    final live = _live;
    final notices = _notices(live);
    final shown = _showAll ? notices : notices.take(_collapsedCount).toList();
    final alerts = _alerts(live);

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE5E7EB)),
      ),
      child: Material(
        type: MaterialType.transparency,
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
                  live?['session_status'] == 'paused' ? 'Tạm dừng' : '30 giây/lần',
                  style: const TextStyle(fontSize: 12, color: Color(0xFF6B7280)),
                ),
              ],
            ),
            const SizedBox(height: 12),
            if (_error != null)
              Text('Không đọc được dữ liệu trực tiếp: $_error',
                  style: const TextStyle(color: Colors.redAccent, fontSize: 13))
            else if (notices.isEmpty)
              const Text(
                'Đang chờ camera AI gửi kết quả (30 giây/lần)...',
                style: TextStyle(fontSize: 13, color: Color(0xFF6B7280)),
              )
            else ...[
              for (final (i, n) in shown.indexed) _buildNotice(n, newest: i == 0),
              if (notices.length > _collapsedCount)
                Center(
                  child: TextButton(
                    onPressed: () => setState(() => _showAll = !_showAll),
                    child: Text(_showAll ? 'Thu gọn' : 'Xem tất cả ${notices.length} thông báo'),
                  ),
                ),
            ],
            if (alerts.isNotEmpty)
              ExpansionTile(
                tilePadding: EdgeInsets.zero,
                shape: const Border(),
                title: Text('Cảnh báo gần đây (${live?['alert_count'] ?? alerts.length})',
                    style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.navy)),
                children: [
                  for (final a in alerts.take(5))
                    _alertLine(
                      '${_alertTypes[a['type']] ?? a['type']} · ${_who(a['seat_id'])}',
                      'phút ${(((a['start_sec'] as num?) ?? 0) / 60).floor()} · ${((a['duration_sec'] as num?) ?? 0).round()} giây',
                    ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildNotice(_Notice notice, {required bool newest}) {
    final seats = notice.seats;
    return Container(
      // Khóa theo giờ: thông báo đang mở vẫn mở khi có thông báo mới chen lên đầu
      key: ValueKey(notice.at),
      margin: const EdgeInsets.only(bottom: 8),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: newest ? const Color(0xFFEFF6FF) : AppColors.appBg,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: newest ? const Color(0xFFBFDBFE) : AppColors.hair),
      ),
      child: Material(
        type: MaterialType.transparency,
        child: ExpansionTile(
          tilePadding: const EdgeInsets.symmetric(horizontal: 12),
          childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          shape: const Border(),
          title: Row(
            children: [
              const Icon(Icons.notifications_none_rounded, size: 16, color: AppColors.brand),
              const SizedBox(width: 6),
              Text(_hms(notice.at),
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: AppColors.navy)),
              if (newest) ...[
                const SizedBox(width: 8),
                const Text('Mới nhất',
                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.brand)),
              ],
            ],
          ),
          subtitle: Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final s in SeatStatus.values)
                  if (s != SeatStatus.away || seats.containsKey(s))
                    _chip('${_label(s)}: ${seats[s]?.length ?? 0}', s),
              ],
            ),
          ),
          children: [
            for (final s in _order)
              if (seats[s] case final ids?) ...[
                Padding(
                  padding: const EdgeInsets.only(top: 8, bottom: 4),
                  child: Text('${_label(s)} (${ids.length})',
                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: s.color)),
                ),
                for (final id in ids)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 2),
                    child: Row(
                      children: [
                        _dot(s.color),
                        const SizedBox(width: 8),
                        Expanded(child: Text(_who(id), style: const TextStyle(fontSize: 13))),
                        if (notice.scores[id] case final score?)
                          Text('$score%',
                              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: focusColor(score))),
                      ],
                    ),
                  ),
              ],
          ],
        ),
      ),
    );
  }

  static String _hms(DateTime t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}:${t.second.toString().padLeft(2, '0')}';

  Widget _dot(Color color) =>
      Container(width: 6, height: 6, decoration: BoxDecoration(color: color, shape: BoxShape.circle));

  Widget _chip(String text, SeatStatus status) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: status.background,
          borderRadius: BorderRadius.circular(20),
        ),
        child: Text(text, style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: status.color)),
      );

  Widget _alertLine(String left, String right) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 3),
        child: Row(
          children: [
            _dot(const Color(0xFFB45309)),
            const SizedBox(width: 8),
            Expanded(child: Text(left, style: const TextStyle(fontSize: 13))),
            Text(right,
                style: const TextStyle(fontSize: 12, color: Color(0xFFB45309), fontWeight: FontWeight.w600)),
          ],
        ),
      );
}
