import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';
import '../../../../core/models/session_model.dart';
import '../../shared/seat_status.dart';
import '../../shared/widgets/shared_session_card.dart';
import '../../session_detail/screens/session_detail_screen.dart';
import '../controllers/session_list_controller.dart';

enum ViewPeriodMode { day, week }

class SessionListScreen extends StatefulWidget {
  final FirebaseFirestore? firestore;
  final String? teacherId;

  const SessionListScreen({
    super.key,
    this.firestore,
    this.teacherId,
  });

  @override
  State<SessionListScreen> createState() => SessionListScreenState();
}

class SessionListScreenState extends State<SessionListScreen> {
  ViewPeriodMode _viewMode = ViewPeriodMode.week;
  int _offset = 0;
  final Set<String> _collapsedDates = {};
  bool _isNavigating = false;

  // --- Các biến quản lý dữ liệu thực ---
  late final SessionListController _controller;

  final Map<int, String> _weekdayLabels = {
    1: 'Thứ Hai',
    2: 'Thứ Ba',
    3: 'Thứ Tư',
    4: 'Thứ Năm',
    5: 'Thứ Sáu',
    6: 'Thứ Bảy',
    7: 'Chủ Nhật',
  };

  @override
  void initState() {
    super.initState();
    _controller = SessionListController(
      firestore: widget.firestore,
      teacherId: widget.teacherId,
    );
    _controller.addListener(_onControllerUpdate);
    _fetchData(forceServer: true);
  }

  @override
  void dispose() {
    _controller.removeListener(_onControllerUpdate);
    _controller.dispose();
    super.dispose();
  }

  void _onControllerUpdate() {
    if (mounted) setState(() {});
  }

  Future<void> reload({bool silent = false}) async {
    await _fetchData(forceServer: true, silent: silent);
  }

  Future<void> _fetchData({
    bool forceServer = false,
    bool silent = false,
  }) async {
    // Query toàn bộ sessions của teacher hiện tại
    await _controller.loadSessionsForRange(
      null,
      null,
      forceServer: forceServer,
      silent: silent,
    );
  }

  String _formatDate(DateTime date) {
    final d = date.day.toString().padLeft(2, '0');
    final m = date.month.toString().padLeft(2, '0');
    final y = date.year.toString();
    return '$d/$m/$y';
  }

  DateTime _getTargetDate() {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    if (_viewMode == ViewPeriodMode.day) {
      return today.add(Duration(days: _offset));
    } else {
      final monday = today.subtract(Duration(days: today.weekday - 1));
      return monday.add(Duration(days: _offset * 7));
    }
  }

  List<DateTime> _getVisibleDates() {
    final target = _getTargetDate();
    if (_viewMode == ViewPeriodMode.day) {
      return [target];
    } else {
      return List.generate(7, (i) => target.add(Duration(days: i)));
    }
  }

  List<SessionModel> _visibleSessions(List<DateTime> dates) {
    final days = dates.map(_formatDate).toSet();
    return _controller.sessions.where((s) => days.contains(s.date)).toList();
  }

  /// Số tiết theo trạng thái trong ngày/tuần đang xem, cùng màu với thẻ tiết.
  Widget _buildSummary(List<SessionModel> sessions) {
    final live = sessions.where((s) => s.status == 'Đang diễn ra').length;
    final ended = sessions.where((s) => s.isEnded).length;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
      child: Row(
        children: [
          _summaryTile('Đang diễn ra', live, SeatStatus.focused.color),
          const SizedBox(width: 8),
          _summaryTile('Sắp diễn ra', sessions.length - live - ended, AppColors.brand),
          const SizedBox(width: 8),
          _summaryTile('Đã diễn ra', ended, AppColors.muted),
        ],
      ),
    );
  }

  Widget _summaryTile(String label, int count, Color color) => Expanded(
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: color.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            children: [
              Text(
                '$count',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: color),
              ),
              Text(
                label,
                style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: color),
              ),
            ],
          ),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final visibleDates = _getVisibleDates();
    final visibleSessions = _visibleSessions(visibleDates);
    final totalSessions = visibleSessions.length;
    final todayStr = _formatDate(DateTime.now());

    return Scaffold(
      backgroundColor: AppColors.appBg,
      body: Column(
        children: [
          Container(
            color: Colors.white,
            child: Column(
              children: [
                _buildHeader(),
                Container(height: 1, color: AppColors.hair),
                _buildFilterNavigator(),
                if (totalSessions > 0) _buildSummary(visibleSessions),
              ],
            ),
          ),
          Expanded(
            child: _controller.isLoading
                ? const Center(
                    child: CircularProgressIndicator(color: AppColors.navy),
                  )
                : (_controller.errorMessage != null && _controller.sessions.isEmpty
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                _controller.errorMessage!,
                                textAlign: TextAlign.center,
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: Colors.redAccent,
                                ),
                              ),
                              const SizedBox(height: 12),
                              ElevatedButton.icon(
                                onPressed: () => _fetchData(forceServer: true),
                                icon: const Icon(Icons.refresh, size: 18),
                                label: const Text('Thử lại'),
                              ),
                            ],
                          ),
                        ),
                      )
                    : (totalSessions == 0
                      ? RefreshIndicator(
                          onRefresh: () => _fetchData(forceServer: true),
                          child: ListView(
                            physics: const AlwaysScrollableScrollPhysics(),
                            children: [
                              const SizedBox(height: 180),
                              Center(
                                child: Text(
                                  _viewMode == ViewPeriodMode.week
                                      ? 'Không có phiên nào trong tuần này.'
                                      : 'Không có phiên nào trong ngày này.',
                                  style: const TextStyle(
                                    fontSize: 14,
                                    color: AppColors.muted,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        )
                      : RefreshIndicator(
                          onRefresh: () => _fetchData(forceServer: true),
                          child: ListView.builder(
                            physics: const AlwaysScrollableScrollPhysics(),
                            padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
                            itemCount: visibleDates.length,
                            itemBuilder: (context, index) {
                              final date = visibleDates[index];
                              final dateStr = _formatDate(date);
                              final dayLabel = _weekdayLabels[date.weekday] ?? '';
                              final dayItems = _controller.sessions
                                  .where((h) => h.date == dateStr)
                                .toList();

                            if (_viewMode == ViewPeriodMode.week &&
                                dayItems.isEmpty) {
                              return const SizedBox.shrink();
                            }

                            final isCollapsed =
                                _collapsedDates.contains(dateStr);

                            return Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const SizedBox(height: 12),
                                InkWell(
                                  borderRadius: BorderRadius.circular(20),
                                  onTap: () {
                                    setState(() {
                                      if (isCollapsed) {
                                        _collapsedDates.remove(dateStr);
                                      } else {
                                        _collapsedDates.add(dateStr);
                                      }
                                    });
                                  },
                                  child: Container(
                                    width: double.infinity,
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 16,
                                      vertical: 8,
                                    ),
                                    decoration: BoxDecoration(
                                      color: dateStr == todayStr
                                          ? AppColors.brand
                                          : AppColors.navy,
                                      borderRadius: BorderRadius.circular(20),
                                    ),
                                    child: Row(
                                      children: [
                                        Expanded(
                                          child: Text(
                                            '$dayLabel, $dateStr',
                                            style: const TextStyle(
                                              fontSize: 13,
                                              fontWeight: FontWeight.w700,
                                              color: Colors.white,
                                            ),
                                            textAlign: TextAlign.center,
                                          ),
                                        ),
                                        Text(
                                          '${dayItems.length}',
                                          style: const TextStyle(
                                            fontSize: 13,
                                            fontWeight: FontWeight.w700,
                                            color: Colors.white,
                                          ),
                                        ),
                                        const SizedBox(width: 4),
                                        Icon(
                                          isCollapsed
                                              ? Icons.keyboard_arrow_down
                                              : Icons.keyboard_arrow_up,
                                          size: 18,
                                          color: Colors.white,
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                                const SizedBox(height: 8),
                                if (!isCollapsed)
                                  ...dayItems.map(
                                    (item) => Padding(
                                      padding: const EdgeInsets.only(bottom: 10),
                                      child: SharedSessionCard(
                                        session: item,
                                        showClassInfo: true,
                                        onTap: () async {
                                          if (_isNavigating) return;
                                          _isNavigating = true;
                                          try {
                                            await Navigator.push(
                                              context,
                                              MaterialPageRoute(
                                                builder: (context) =>
                                                    SessionDetailScreen(
                                                      sessionId: item.id,
                                                      classId: item.classId,
                                                      className: item.className,
                                                      room: item.room,
                                                      start: item.start,
                                                      end: item.end,
                                                      date: item.date,
                                                      status: item.status,
                                                    ),
                                              ),
                                            );
                                            if (mounted) {
                                              await _fetchData(
                                                forceServer: true,
                                                silent: true,
                                              );
                                            }
                                          } finally {
                                            _isNavigating = false;
                                          }
                                        },
                                      ),
                                    ),
                                  ),
                              ],
                            );
                          },
                        ),
                      ))),
          ),
        ],
      ),
    );
  }

  Widget _buildHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 56, 16, 16),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          const Expanded(
            child: Text(
              'Danh sách phiên',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 20, // Giảm nhẹ font size tiêu đề để tranh chấp không gian ở màn hình nhỏ
                fontWeight: FontWeight.w800,
                color: AppColors.navy,
              ),
            ),
          ),
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.all(3),
            decoration: BoxDecoration(
              color: AppColors.appBg,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: AppColors.hair),
            ),
            child: Row(
              children: [
                _buildModeTab('Theo Ngày', ViewPeriodMode.day),
                _buildModeTab('Theo Tuần', ViewPeriodMode.week),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildModeTab(String label, ViewPeriodMode mode) {
    final isSelected = _viewMode == mode;
    return GestureDetector(
      onTap: () {
        if (_viewMode != mode) {
          setState(() {
            _viewMode = mode;
            _offset = 0;
          });
          _fetchData(forceServer: true);
        }
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: isSelected ? AppColors.navy : Colors.transparent,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 12,
            fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
            color: isSelected ? Colors.white : AppColors.muted,
          ),
        ),
      ),
    );
  }

  Widget _buildFilterNavigator() {
    final target = _getTargetDate();
    String label = '';

    if (_viewMode == ViewPeriodMode.day) {
      if (_offset == 0) {
        label = 'Hôm nay, ${_formatDate(target)}';
      } else if (_offset == 1) {
        label = 'Ngày mai, ${_formatDate(target)}';
      } else if (_offset == -1) {
        label = 'Hôm qua, ${_formatDate(target)}';
      } else {
        label = '${_weekdayLabels[target.weekday]}, ${_formatDate(target)}';
      }
    } else {
      final sunday = target.add(const Duration(days: 6));
      if (_offset == 0) {
        label = 'Tuần này (${_formatDate(target)} - ${_formatDate(sunday)})';
      } else if (_offset == -1) {
        label = 'Tuần trước (${_formatDate(target)} - ${_formatDate(sunday)})';
      } else if (_offset == 1) {
        label = 'Tuần sau (${_formatDate(target)} - ${_formatDate(sunday)})';
      } else {
        label = '${_formatDate(target)} - ${_formatDate(sunday)}';
      }
    }

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          InkWell(
            onTap: () {
              setState(() => _offset--);
              _fetchData(forceServer: true);
            },
            borderRadius: BorderRadius.circular(8),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
              child: Row(
                children: const [
                  Icon(Icons.chevron_left, size: 20, color: AppColors.navy),
                  Text(
                    'Lùi',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: AppColors.navy,
                    ),
                  ),
                ],
              ),
            ),
          ),
          // Bọc Expanded vào đây để Text tự căn giữa và co dãn linh hoạt, tránh tràn màn hình
          Expanded(
            child: Text(
              label,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize:
                    12, // Giảm nhẹ font từ 13 xuống 12 để vừa màn hình nhỏ
                fontWeight: FontWeight.bold,
                color: AppColors.navy,
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis, // Nếu màn hình quá bé sẽ hiển thị dấu ... thay vì bị nổ giao diện
            ),
          ),
          InkWell(
            onTap: () {
              setState(() => _offset++);
              _fetchData(forceServer: true);
            },
            borderRadius: BorderRadius.circular(8),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
              child: Row(
                children: const [
                  Text(
                    'Tiếp',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: AppColors.navy,
                    ),
                  ),
                  Icon(Icons.chevron_right, size: 20, color: AppColors.navy),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
