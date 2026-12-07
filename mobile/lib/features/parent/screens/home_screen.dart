import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:edutrack_vision/core/models/parent_model.dart';
import 'package:edutrack_vision/core/utils/subject_group.dart';
import 'package:edutrack_vision/features/parent/controllers/parent_session.dart';
import 'package:edutrack_vision/features/parent/screens/widgets/bottom_nav_bar.dart';
import 'package:edutrack_vision/features/parent/screens/widgets/common_widgets.dart';
import 'package:edutrack_vision/features/parent/utils/app_colors.dart';
import 'package:edutrack_vision/features/parent/utils/app_text_styles.dart';

import 'session_history_screen.dart';
import 'notification_screen.dart';
import 'profile_screen.dart';
import 'switch_account_screen.dart';
import 'no_child_screen.dart';

class HomeScreen extends StatefulWidget {
  final String uid;
  final String? email;

  const HomeScreen({super.key, required this.uid, this.email});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _currentIndex = 0;
  final ParentSession _session = ParentSession.instance;

  @override
  void initState() {
    super.initState();
    _session.attach(widget.uid, email: widget.email);
  }

  @override
  void dispose() {
    _session.detach();
    super.dispose();
  }

  void _goHome() => setState(() => _currentIndex = 0);

  Widget _buildBody() {
    switch (_currentIndex) {
      case 0:
        return const _HomeContent();
      case 1:
        return const SessionHistoryScreen();
      case 2:
        return NotificationScreen(onBack: _goHome);
      case 3:
        return ProfileScreen(onBack: _goHome);
      default:
        return const _HomeContent();
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _session,
      builder: (context, _) {
        if (_session.isLoading) {
          return const Scaffold(
            body: Center(child: CircularProgressIndicator()),
          );
        }

        if (!_session.hasChildren) {
          return NoChildScreen(
            errorMessage: _session.error,
            onRetry: _session.reload,
          );
        }

        return Scaffold(
          backgroundColor: AppColors.backgroundGrey,
          body: _buildBody(),
          bottomNavigationBar: AppBottomNavBar(
            currentIndex: _currentIndex,
            onTap: (i) => setState(() => _currentIndex = i),
          ),
        );
      },
    );
  }
}

// ─── Hàm dùng chung ──────────────────────────────────────────────────────────
String _two(int v) => v.toString().padLeft(2, '0');
String _dm(DateTime d) => '${_two(d.day)}/${_two(d.month)}';

Color _levelColor(int p) {
  if (p >= 80) return AppColors.green;
  if (p >= 60) return AppColors.orange;
  return AppColors.red;
}

String _levelLabel(int p) {
  if (p >= 80) return 'Tốt';
  if (p >= 60) return 'Khá';
  return 'Cần chú ý';
}

/// Trung bình các buổi có mặt và đã có điểm (percent >= 0).
/// Trả về null nếu chưa có dữ liệu.
int? _avgPercent(Iterable<SubjectDailyFocus> records) {
  final values = records
      .where((r) => r.isPresent && r.percent >= 0)
      .map((r) => r.percent)
      .toList();
  if (values.isEmpty) return null;
  return (values.reduce((a, b) => a + b) / values.length).round();
}

DateTime? _parseDmy(String s) {
  final p = s.split('/');
  if (p.length != 3) return null;
  final d = int.tryParse(p[0]);
  final m = int.tryParse(p[1]);
  final y = int.tryParse(p[2]);
  if (d == null || m == null || y == null) return null;
  return DateTime(y, m, d);
}

class _TrendPoint {
  final DateTime? date;
  final String label;
  final int? value; // null = ngày chưa có điểm
  final bool presentNoScore; // có mặt nhưng chưa đọc được điểm

  const _TrendPoint({
    required this.date,
    required this.label,
    required this.value,
    this.presentNoScore = false,
  });
}

// ─── TRANG CHỦ: TỔNG QUAN ────────────────────────────────────────────────────
class _HomeContent extends StatefulWidget {
  const _HomeContent();

  @override
  State<_HomeContent> createState() => _HomeContentState();
}

class _HomeContentState extends State<_HomeContent> {
  final ParentSession _session = ParentSession.instance;

  Future<OverviewStats>? _overviewFuture;
  String? _loadedKey;

  String _selectedPeriod = 'Tất cả';
  final List<String> _periods = const ['Tất cả', 'Tuần này', 'Tháng này'];

  // Bộ lọc danh sách môn học (không ảnh hưởng thẻ KPI và biểu đồ)
  static const String _all = 'Tất cả';
  static const List<String> _levels = [
    _all,
    'Tốt',
    'Khá',
    'Cần chú ý',
    'Chưa có điểm',
  ];
  static const List<String> _sorts = [
    'Tên A–Z',
    'Tập trung cao nhất',
    'Tập trung thấp nhất',
    'Vắng nhiều nhất',
  ];
  String _level = _all;
  String _group = _all;
  String _sort = _sorts.first;

  static const List<Color> _palette = [
    AppColors.primary,
    AppColors.green,
    AppColors.orange,
    AppColors.red,
    AppColors.accent,
  ];

  @override
  void initState() {
    super.initState();
    _session.addListener(_onSessionChanged);
    _loadOverview();
  }

  @override
  void dispose() {
    _session.removeListener(_onSessionChanged);
    super.dispose();
  }

  String? _keyOf(LinkedChild? child) => child == null
      ? null
      : '${child.id}|${child.classes.map((c) => c.id).join(',')}';

  void _onSessionChanged() {
    if (!mounted) return;
    if (_keyOf(_session.selectedChild) != _loadedKey) {
      setState(() {
        _clearFilters();
        _loadOverview();
      });
    }
  }

  void _loadOverview() {
    final child = _session.selectedChild;
    _loadedKey = _keyOf(child);
    _overviewFuture = child == null
        ? Future.value(const OverviewStats())
        : _session.service.getOverviewStats(
            studentId: child.id,
            classIds: child.classes.map((c) => c.id).toList(),
            period: _selectedPeriod,
          );
  }

  Future<void> _refresh() async {
    setState(_loadOverview);
    final f = _overviewFuture;
    if (f == null) return;
    try {
      await f;
    } catch (_) {
      // Lỗi đã hiển thị bởi FutureBuilder
    }
  }

  void _onPeriodChanged(String period) {
    if (_selectedPeriod == period) return;
    setState(() {
      _selectedPeriod = period;
      _loadOverview();
    });
  }

  void _clearFilters() {
    _level = _all;
    _group = _all;
  }

  /// Danh sách môn sau khi lọc và sắp xếp; môn chưa có điểm luôn xếp cuối khi
  /// sắp theo độ tập trung.
  List<SubjectFocus> _filterSubjects(List<SubjectFocus> subjects, String group) {
    final avg = {for (final s in subjects) s: _avgPercent(s.dailyRecords)};
    final order = {for (final (i, s) in subjects.indexed) s: i};
    String levelOf(SubjectFocus s) {
      final a = avg[s];
      return a == null ? 'Chưa có điểm' : _levelLabel(a);
    }

    int compare(SubjectFocus a, SubjectFocus b) => switch (_sort) {
          'Tập trung cao nhất' => (avg[b] ?? -1).compareTo(avg[a] ?? -1),
          'Tập trung thấp nhất' => (avg[a] ?? 101).compareTo(avg[b] ?? 101),
          'Vắng nhiều nhất' => b.absentSessions.compareTo(a.absentSessions),
          _ => 0,
        };

    return subjects
        .where((s) => _level == _all || levelOf(s) == _level)
        .where((s) => group == _all || subjectGroup(s.subject) == group)
        .toList()
      ..sort((a, b) {
        final c = compare(a, b);
        return c != 0 ? c : order[a]!.compareTo(order[b]!);
      });
  }

  String _periodRange() {
    final now = DateTime.now();
    final start = _selectedPeriod == 'Tuần này'
        ? DateTime(now.year, now.month, now.day - (now.weekday - 1))
        : DateTime(now.year, now.month, 1);
    return '${_dm(start)} – ${_dm(now)}';
  }

  // ── Giao diện ────────────────────────────────────────────────────────────
  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: RefreshIndicator(
        onRefresh: _refresh,
        child: SingleChildScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildHeader(context),
              _buildBody(),
            ],
          ),
        ),
      ),
    );
  }

  // ── Header: thông tin học sinh + bộ lọc kỳ ───────────────────────────────
  Widget _buildHeader(BuildContext context) {
    final top = MediaQuery.of(context).padding.top;
    final dark = Color.lerp(AppColors.primary, Colors.black, 0.28)!;

    return Container(
      width: double.infinity,
      padding: EdgeInsets.fromLTRB(16, top + 14, 16, 18),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [AppColors.primary, dark],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: const BorderRadius.vertical(bottom: Radius.circular(28)),
      ),
      child: ListenableBuilder(
        listenable: _session,
        builder: (context, _) {
          final child = _session.selectedChild;
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  AvatarWidget(
                    name: child?.name ?? '',
                    size: 50,
                    bgColor: Colors.white,
                    textColor: AppColors.primary,
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          child?.name ?? '',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.w800,
                            color: Colors.white,
                          ),
                        ),
                        const SizedBox(height: 3),
                        Row(
                          children: [
                            Icon(
                              Icons.school_rounded,
                              size: 14,
                              color: Colors.white.withValues(alpha: 0.85),
                            ),
                            const SizedBox(width: 4),
                            Expanded(
                              child: Text(
                                child?.classDisplay ?? '',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontSize: 12.5,
                                  color: Colors.white.withValues(alpha: 0.85),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  if (_session.children.length > 1)
                    _TapScaleWidget(
                      onTap: () {
                        showModalBottomSheet(
                          context: context,
                          isScrollControlled: true,
                          backgroundColor: Colors.transparent,
                          builder: (_) => const SwitchAccountScreen(),
                        );
                      },
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 7,
                        ),
                        decoration: BoxDecoration(
                          color: Colors.white.withValues(alpha: 0.18),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: Colors.white.withValues(alpha: 0.3),
                          ),
                        ),
                        child: const Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              'Đổi',
                              style: TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w700,
                                color: Colors.white,
                              ),
                            ),
                            SizedBox(width: 3),
                            Icon(
                              Icons.swap_horiz_rounded,
                              size: 16,
                              color: Colors.white,
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
              const SizedBox(height: 18),
              _buildPeriodSelector(),
              const SizedBox(height: 8),
              Center(
                child: Text(
                  _selectedPeriod == 'Tất cả'
                      ? 'Thống kê mọi buổi đã giám sát đến ${_dm(DateTime.now())}'
                      : 'Thống kê từ ${_periodRange()}',
                  style: TextStyle(
                    fontSize: 11.5,
                    color: Colors.white.withValues(alpha: 0.75),
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _buildPeriodSelector() {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: _periods.map((p) {
          final selected = p == _selectedPeriod;
          return Expanded(
            child: GestureDetector(
              onTap: () => _onPeriodChanged(p),
              behavior: HitTestBehavior.opaque,
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 200),
                padding: const EdgeInsets.symmetric(vertical: 9),
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: selected ? Colors.white : Colors.transparent,
                  borderRadius: BorderRadius.circular(11),
                ),
                child: Text(
                  p,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: selected ? AppColors.primary : Colors.white,
                  ),
                ),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }

  // ── Nội dung theo dữ liệu ────────────────────────────────────────────────
  Widget _buildBody() {
    return FutureBuilder<OverviewStats>(
      future: _overviewFuture,
      builder: (context, snap) {
        if (snap.connectionState == ConnectionState.waiting) {
          return const Padding(
            padding: EdgeInsets.symmetric(vertical: 60),
            child: Center(child: CircularProgressIndicator()),
          );
        }

        if (snap.hasError) {
          return Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              children: [
                const Icon(
                  Icons.cloud_off_rounded,
                  size: 44,
                  color: AppColors.textSecondary,
                ),
                const SizedBox(height: 10),
                const Text(
                  'Không tải được dữ liệu',
                  style: AppTextStyles.heading3,
                ),
                const SizedBox(height: 4),
                Text(
                  '${snap.error}',
                  style: AppTextStyles.caption,
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 12),
                OutlinedButton(onPressed: _refresh, child: const Text('Thử lại')),
              ],
            ),
          );
        }

        final subjects = (snap.data ?? const OverviewStats()).subjects;
        // Chỉ đưa ra các khối mà học sinh có môn; đổi kỳ làm mất khối đang chọn thì về Tất cả
        final present = subjects.map((s) => subjectGroup(s.subject)).toSet();
        final groups = [_all, ...subjectGroups.where(present.contains)];
        final group = groups.contains(_group) ? _group : _all;
        final shown = _filterSubjects(subjects, group);

        return Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _buildKpiRow(subjects),
              const SizedBox(height: 12),
              _buildTrendCard(subjects),
              const SizedBox(height: 18),
              Row(
                children: [
                  const Expanded(
                    child: Text('Môn học', style: AppTextStyles.heading3),
                  ),
                  Text('${shown.length} môn', style: AppTextStyles.caption),
                ],
              ),
              const SizedBox(height: 10),
              if (subjects.isNotEmpty) ...[
                _buildSubjectFilters(groups, group),
                const SizedBox(height: 12),
              ],
              if (shown.isEmpty)
                AppCard(
                  child: Center(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 16),
                      child: subjects.isEmpty
                          ? const Text(
                              'Chưa có dữ liệu buổi học trong kỳ này',
                              style: AppTextStyles.caption,
                            )
                          : Column(
                              children: [
                                const Text(
                                  'Không có môn nào khớp bộ lọc',
                                  style: AppTextStyles.caption,
                                ),
                                TextButton(
                                  onPressed: () => setState(_clearFilters),
                                  child: const Text('Bỏ lọc'),
                                ),
                              ],
                            ),
                    ),
                  ),
                )
              else
                ...shown.map(
                  (item) {
                    final color =
                        _palette[subjects.indexOf(item) % _palette.length];
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: _buildSubjectCard(item, color),
                    );
                  },
                ),
            ],
          ),
        );
      },
    );
  }

  // ── 3 thẻ KPI trên một dòng ──────────────────────────────────────────────
  Widget _buildKpiRow(List<SubjectFocus> subjects) {
    final avg = _avgPercent(subjects.expand((s) => s.dailyRecords));
    final attended = subjects.fold<int>(0, (a, s) => a + s.attendedSessions);
    final absent = subjects.fold<int>(0, (a, s) => a + s.absentSessions);
    final total = attended + absent;
    final rate = total > 0 ? (attended * 100 / total).round() : null;

    return Row(
      children: [
        Expanded(
          child: _KpiCard(
            icon: Icons.track_changes_rounded,
            color: avg != null ? _levelColor(avg) : AppColors.textSecondary,
            label: 'Tập trung TB',
            value: avg != null ? '$avg%' : '--',
            sub: avg != null ? _levelLabel(avg) : 'Chưa có dữ liệu',
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _KpiCard(
            icon: Icons.check_circle_rounded,
            color: AppColors.green,
            label: 'Số buổi có mặt',
            value: '$attended',
            sub: 'trên $total buổi',
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _KpiCard(
            icon: Icons.cancel_rounded,
            color: AppColors.red,
            label: 'Số buổi vắng',
            value: '$absent',
            sub: rate != null ? 'Chuyên cần $rate%' : 'Chưa có dữ liệu',
          ),
        ),
      ],
    );
  }

  // ── Bộ lọc danh sách môn ─────────────────────────────────────────────────
  Widget _buildSubjectFilters(List<String> groups, String group) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        _FilterMenu(
          label: 'Tập trung',
          options: _levels,
          value: _level,
          onSelected: (v) => setState(() => _level = v),
        ),
        _FilterMenu(
          label: 'Khối môn',
          options: groups,
          value: group,
          onSelected: (v) => setState(() => _group = v),
        ),
        _FilterMenu(
          label: 'Sắp xếp',
          options: _sorts,
          value: _sort,
          onSelected: (v) => setState(() => _sort = v),
        ),
      ],
    );
  }

  // ── Biểu đồ xu hướng ─────────────────────────────────────────────────────
  Widget _buildTrendCard(List<SubjectFocus> subjects) {
    final Map<String, List<int>> byDate = {};
    final Set<String> noScoreDates = {}; // ngày có mặt nhưng chưa có điểm
    for (final s in subjects) {
      for (final r in s.dailyRecords) {
        if (r.isPresent && r.percent >= 0) {
          byDate.putIfAbsent(r.date, () => []).add(r.percent);
        } else if (r.isPresent) {
          noScoreDates.add(r.date);
        }
      }
    }

    // Khoảng ngày của kỳ đang chọn
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    DateTime from;
    DateTime to;
    if (_selectedPeriod == 'Tuần này') {
      from = DateTime(today.year, today.month, today.day - (today.weekday - 1));
      to = DateTime(from.year, from.month, from.day + 6);
    } else if (_selectedPeriod == 'Tháng này') {
      from = DateTime(today.year, today.month, 1);
      to = DateTime(today.year, today.month + 1, 0);
    } else {
      // Tất cả: từ ngày có dữ liệu đầu tiên đến hôm nay
      from = today;
      for (final k in [...byDate.keys, ...noScoreDates]) {
        final d = _parseDmy(k);
        if (d != null && d.isBefore(from)) from = d;
      }
      to = today;
    }

    const weekdayNames = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
    final isWeek = _selectedPeriod == 'Tuần này';
    final slots = <_TrendPoint>[];
    for (var d = from; !d.isAfter(to); d = DateTime(d.year, d.month, d.day + 1)) {
      final key = '${_two(d.day)}/${_two(d.month)}/${d.year}';
      final list = byDate[key];
      final v = (list == null || list.isEmpty)
          ? null
          : (list.reduce((a, b) => a + b) / list.length).round();
      slots.add(_TrendPoint(
        date: d,
        label: isWeek ? '${weekdayNames[d.weekday - 1]}\n${_dm(d)}' : _dm(d),
        value: v,
        presentNoScore: v == null && noScoreDates.contains(key),
      ));
    }
    final hasData =
        slots.any((s) => s.value != null || s.presentNoScore);
    final anyNoScore = slots.any((s) => s.presentNoScore);
    final visible = hasData ? slots : <_TrendPoint>[];

    return AppCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(7),
                decoration: BoxDecoration(
                  color: AppColors.accentLight,
                  borderRadius: BorderRadius.circular(9),
                ),
                child: const Icon(
                  Icons.show_chart_rounded,
                  size: 18,
                  color: AppColors.primary,
                ),
              ),
              const SizedBox(width: 10),
              const Expanded(
                child: Text(
                  'Xu hướng tập trung',
                  style: AppTextStyles.heading3,
                ),
              ),
              const Text('Tất cả môn', style: AppTextStyles.caption),
            ],
          ),
          const SizedBox(height: 16),
          if (visible.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 28),
              child: Center(
                child: Text(
                  'Chưa có dữ liệu tập trung trong kỳ này',
                  style: AppTextStyles.caption,
                ),
              ),
            )
          else ...[
            _TrendChart(points: visible),
            if (anyNoScore)
              const Padding(
                padding: EdgeInsets.only(top: 10),
                child: Text(
                  '○  Có mặt nhưng chưa đọc được điểm tập trung',
                  style: AppTextStyles.caption,
                ),
              ),
          ],
        ],
      ),
    );
  }

  // ── Thẻ từng môn ─────────────────────────────────────────────────────────
  Widget _buildSubjectCard(SubjectFocus item, Color color) {
    final avg = _avgPercent(item.dailyRecords);
    final rate = item.totalSessions > 0
        ? (item.attendedSessions * 100 / item.totalSessions).round()
        : 0;
    final levelColor = avg != null ? _levelColor(avg) : AppColors.textSecondary;

    return AppCard(
      padding: const EdgeInsets.all(16),
      onTap: () => _showSubjectDailyDetail(item, color),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 42,
                height: 42,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  item.subject.isNotEmpty ? item.subject[0].toUpperCase() : '?',
                  style: TextStyle(
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                    color: color,
                  ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      item.subject,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: AppTextStyles.heading3,
                    ),
                    const SizedBox(height: 2),
                    Row(
                      children: [
                        const Icon(
                          Icons.person_outline_rounded,
                          size: 14,
                          color: AppColors.textSecondary,
                        ),
                        const SizedBox(width: 4),
                        Expanded(
                          child: Text(
                            item.teacherName,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: AppTextStyles.caption,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: levelColor.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  avg != null ? '$avg% · ${_levelLabel(avg)}' : 'Chưa có điểm',
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: levelColor,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: LinearProgressIndicator(
              value: (avg ?? 0) / 100.0,
              minHeight: 8,
              backgroundColor: AppColors.backgroundGrey,
              valueColor: AlwaysStoppedAnimation<Color>(levelColor),
            ),
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 8),
            decoration: BoxDecoration(
              color: AppColors.backgroundGrey,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Row(
              children: [
                Expanded(
                  child: _MiniStat(
                    label: 'Có mặt',
                    value: '${item.attendedSessions}',
                    color: AppColors.green,
                  ),
                ),
                Expanded(
                  child: _MiniStat(
                    label: 'Vắng',
                    value: '${item.absentSessions}',
                    color: AppColors.red,
                  ),
                ),
                Expanded(
                  child: _MiniStat(
                    label: 'Chuyên cần',
                    value: '$rate%',
                    color: AppColors.primary,
                  ),
                ),
                const Icon(
                  Icons.chevron_right_rounded,
                  color: AppColors.textSecondary,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ── Chi tiết tập trung từng ngày của một môn ─────────────────────────────
  void _showSubjectDailyDetail(SubjectFocus item, Color color) {
    final avg = _avgPercent(item.dailyRecords);
    final records = [...item.dailyRecords];
    records.sort((a, b) {
      final x = _parseDmy(a.date);
      final y = _parseDmy(b.date);
      if (x == null || y == null) return 0;
      final c = y.compareTo(x);
      return c != 0 ? c : b.period.compareTo(a.period);
    });

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (context) {
        return DraggableScrollableSheet(
          initialChildSize: 0.6,
          minChildSize: 0.35,
          maxChildSize: 0.9,
          expand: false,
          builder: (_, scrollController) {
            return Padding(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Center(
                    child: Container(
                      width: 40,
                      height: 4,
                      decoration: BoxDecoration(
                        color: AppColors.divider,
                        borderRadius: BorderRadius.circular(2),
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Môn ${item.subject}',
                              style: AppTextStyles.heading2,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              'GV: ${item.teacherName} · $_selectedPeriod',
                              style: AppTextStyles.caption,
                            ),
                          ],
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 6,
                        ),
                        decoration: BoxDecoration(
                          color: color.withValues(alpha: 0.12),
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Text(
                          avg != null ? 'TB: $avg%' : 'Chưa có điểm',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.bold,
                            color: color,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  const Divider(height: 1),
                  const SizedBox(height: 12),
                  Expanded(
                    child: records.isEmpty
                        ? const Center(
                            child: Text(
                              'Chưa có dữ liệu từng ngày cho môn này',
                              style: AppTextStyles.caption,
                            ),
                          )
                        : ListView.separated(
                            controller: scrollController,
                            itemCount: records.length,
                            separatorBuilder: (context, index) =>
                                const SizedBox(height: 10),
                            itemBuilder: (context, idx) {
                              final r = records[idx];
                              final has = r.percent >= 0;
                              final c = has
                                  ? _levelColor(r.percent)
                                  : AppColors.textSecondary;
                              return Container(
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: AppColors.backgroundGrey,
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        Icon(
                                          Icons.calendar_today_rounded,
                                          size: 14,
                                          color: color,
                                        ),
                                        const SizedBox(width: 6),
                                        Expanded(
                                          child: Text(
                                            '${r.date} · Tiết ${r.period}',
                                            style: AppTextStyles.body2.copyWith(
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ),
                                        Text(
                                          has ? '${r.percent}%' : '--',
                                          style: TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.bold,
                                            color: c,
                                          ),
                                        ),
                                      ],
                                    ),
                                    const SizedBox(height: 8),
                                    ClipRRect(
                                      borderRadius: BorderRadius.circular(6),
                                      child: LinearProgressIndicator(
                                        value: (r.percent < 0 ? 0 : r.percent) / 100.0,
                                        minHeight: 7,
                                        backgroundColor: Colors.white,
                                        valueColor:
                                            AlwaysStoppedAnimation<Color>(c),
                                      ),
                                    ),
                                  ],
                                ),
                              );
                            },
                          ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }
}

// ─── Thẻ KPI ─────────────────────────────────────────────────────────────────
class _KpiCard extends StatelessWidget {
  final IconData icon;
  final Color color;
  final String label;
  final String value;
  final String sub;

  const _KpiCard({
    required this.icon,
    required this.color,
    required this.label,
    required this.value,
    required this.sub,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        boxShadow: const [
          BoxShadow(
            color: Color(0x0F000000),
            blurRadius: 8,
            offset: Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 20, color: color),
              const SizedBox(width: 6),
              Expanded(
                child: _fit(
                  value,
                  const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          _fit(label, AppTextStyles.caption),
          const SizedBox(height: 2),
          _fit(
            sub,
            TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: color),
          ),
        ],
      ),
    );
  }

  // Một dòng, thu nhỏ chữ trên màn hình hẹp thay vì cắt bớt
  Widget _fit(String text, TextStyle style) => FittedBox(
        fit: BoxFit.scaleDown,
        alignment: Alignment.centerLeft,
        child: Text(text, maxLines: 1, style: style),
      );
}

// ─── Nút lọc có menu thả xuống ───────────────────────────────────────────────
/// Lựa chọn đầu tiên là mặc định: nút hiện tên bộ lọc; chọn mục khác thì nút
/// đổi màu và hiện mục đó.
class _FilterMenu extends StatelessWidget {
  final String label;
  final List<String> options;
  final String value;
  final ValueChanged<String> onSelected;

  const _FilterMenu({
    required this.label,
    required this.options,
    required this.value,
    required this.onSelected,
  });

  @override
  Widget build(BuildContext context) {
    final active = value != options.first;
    final color = active ? Colors.white : AppColors.textSecondary;
    return PopupMenuButton<String>(
      tooltip: label,
      initialValue: value,
      onSelected: onSelected,
      position: PopupMenuPosition.under,
      color: Colors.white,
      borderRadius: BorderRadius.circular(20),
      itemBuilder: (_) => [
        for (final o in options)
          CheckedPopupMenuItem(value: o, checked: o == value, child: Text(o)),
      ],
      child: Container(
        padding: const EdgeInsets.fromLTRB(14, 8, 8, 8),
        decoration: BoxDecoration(
          color: active ? AppColors.primary : Colors.white,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(
            color: active ? AppColors.primary : AppColors.divider,
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              active ? value : label,
              style: TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w600,
                color: color,
              ),
            ),
            Icon(Icons.arrow_drop_down_rounded, size: 20, color: color),
          ],
        ),
      ),
    );
  }
}

// ─── Biểu đồ đường xu hướng tập trung ────────────────────────────────────────
// Trục dọc: % tập trung (0–100). Trục ngang: từng ngày của kỳ đang chọn.
// Mỗi điểm là trung bình điểm tập trung của tất cả buổi có mặt trong ngày đó;
// ngày chưa có dữ liệu để trống.
const double _chartTop = 22; // chỗ cho nhãn giá trị phía trên điểm
const double _chartBottom = 34; // chỗ cho nhãn ngày phía dưới

void _paintText(
  Canvas canvas,
  String text,
  TextStyle style, {
  required double x,
  required double y,
  bool rightAlign = false,
}) {
  final tp = TextPainter(
    text: TextSpan(text: text, style: style),
    textAlign: TextAlign.center,
    textDirection: TextDirection.ltr,
  )..layout();
  final dx = rightAlign ? x - tp.width : x - tp.width / 2;
  tp.paint(canvas, Offset(dx, y - tp.height / 2));
}

class _TrendChart extends StatefulWidget {
  final List<_TrendPoint> points;

  const _TrendChart({required this.points});

  @override
  State<_TrendChart> createState() => _TrendChartState();
}

class _TrendChartState extends State<_TrendChart> {
  static const double _height = 210;
  static const double _axisWidth = 40;
  static const double _stepWidth = 44; // chiều rộng mỗi ngày khi nhiều ngày

  final ScrollController _scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    _focusLatestData();
  }

  @override
  void didUpdateWidget(covariant _TrendChart oldWidget) {
    super.didUpdateWidget(oldWidget);
    _focusLatestData();
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  // Nhiều ngày thì cuộn tới ngày gần nhất có dữ liệu
  void _focusLatestData() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scroll.hasClients) return;
      final n = widget.points.length;
      var last = -1;
      for (var i = 0; i < n; i++) {
        if (widget.points[i].value != null) last = i;
      }
      if (n == 0 || last < 0) return;
      final pos = _scroll.position;
      final slot = (pos.maxScrollExtent + pos.viewportDimension) / n;
      final target = (last + 0.5) * slot - pos.viewportDimension / 2;
      _scroll.jumpTo(target.clamp(0.0, pos.maxScrollExtent).toDouble());
    });
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: _height,
      child: LayoutBuilder(
        builder: (context, constraints) {
          final available = constraints.maxWidth - _axisWidth;
          final n = widget.points.length;
          final contentWidth =
              n <= 7 ? available : math.max(available, n * _stepWidth);
          return Row(
            children: [
              CustomPaint(
                size: const Size(_axisWidth, _height),
                painter: const _YAxisPainter(),
              ),
              Expanded(
                child: SingleChildScrollView(
                  controller: _scroll,
                  scrollDirection: Axis.horizontal,
                  child: CustomPaint(
                    size: Size(contentWidth, _height),
                    painter: _LineChartPainter(points: widget.points),
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _YAxisPainter extends CustomPainter {
  const _YAxisPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final plotH = size.height - _chartTop - _chartBottom;
    for (final v in const [0, 25, 50, 75, 100]) {
      final y = _chartTop + plotH * (1 - v / 100);
      _paintText(
        canvas,
        '$v%',
        const TextStyle(fontSize: 10.5, color: AppColors.textSecondary),
        x: size.width - 6,
        y: y,
        rightAlign: true,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _YAxisPainter oldDelegate) => false;
}

class _LineChartPainter extends CustomPainter {
  final List<_TrendPoint> points;

  const _LineChartPainter({required this.points});

  @override
  void paint(Canvas canvas, Size size) {
    final plotH = size.height - _chartTop - _chartBottom;
    double yOf(int v) => _chartTop + plotH * (1 - v.clamp(0, 100) / 100);

    // Đường lưới ngang
    final grid = Paint()
      ..color = AppColors.divider
      ..strokeWidth = 1;
    for (final v in const [0, 25, 50, 75, 100]) {
      final y = yOf(v);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), grid);
    }

    if (points.isEmpty) return;

    final slot = size.width / points.length;
    final xs = List<double>.generate(points.length, (i) => slot * (i + 0.5));
    final idx = <int>[
      for (var i = 0; i < points.length; i++)
        if (points[i].value != null) i,
    ];

    // Đường nối các ngày có dữ liệu + vùng tô phía dưới
    if (idx.length > 1) {
      final area = Path()..moveTo(xs[idx.first], yOf(0));
      for (final i in idx) {
        area.lineTo(xs[i], yOf(points[i].value!));
      }
      area
        ..lineTo(xs[idx.last], yOf(0))
        ..close();
      canvas.drawPath(
        area,
        Paint()
          ..shader = LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [
              AppColors.primary.withValues(alpha: 0.22),
              AppColors.primary.withValues(alpha: 0.02),
            ],
          ).createShader(Rect.fromLTWH(0, _chartTop, size.width, plotH)),
      );

      final line = Path()..moveTo(xs[idx.first], yOf(points[idx.first].value!));
      for (final i in idx.skip(1)) {
        line.lineTo(xs[i], yOf(points[i].value!));
      }
      canvas.drawPath(
        line,
        Paint()
          ..color = AppColors.primary
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.5
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round,
      );
    }

    for (var i = 0; i < points.length; i++) {
      final p = points[i];
      final v = p.value;

      // Nhãn ngày (luôn hiện, ngày chưa có dữ liệu nhạt hơn)
      _paintText(
        canvas,
        p.label,
        TextStyle(
          fontSize: 10,
          height: 1.25,
          color: v == null
              ? AppColors.textSecondary.withValues(alpha: 0.6)
              : AppColors.textSecondary,
        ),
        x: xs[i],
        y: size.height - _chartBottom / 2 + 4,
      );

      if (v == null) {
        if (p.presentNoScore) {
          // Vòng rỗng trên mốc 0%: ngày có mặt nhưng chưa có điểm
          final c = Offset(xs[i], yOf(0));
          canvas.drawCircle(c, 5, Paint()..color = Colors.white);
          canvas.drawCircle(
            c,
            5,
            Paint()
              ..color = AppColors.textSecondary
              ..style = PaintingStyle.stroke
              ..strokeWidth = 1.8,
          );
        }
        continue;
      }
      final color = _levelColor(v);
      final y = yOf(v);
      canvas.drawCircle(Offset(xs[i], y), 6, Paint()..color = Colors.white);
      canvas.drawCircle(Offset(xs[i], y), 4.5, Paint()..color = color);
      _paintText(
        canvas,
        '$v%',
        TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: color),
        x: xs[i],
        y: y - 14,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _LineChartPainter oldDelegate) => true;
}

// ─── Chỉ số nhỏ trong thẻ môn ────────────────────────────────────────────────
class _MiniStat extends StatelessWidget {
  final String label;
  final String value;
  final Color color;

  const _MiniStat({
    required this.label,
    required this.value,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Text(
          value,
          style: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w800,
            color: color,
          ),
        ),
        const SizedBox(height: 2),
        Text(label, style: AppTextStyles.caption),
      ],
    );
  }
}

// ─── Hiệu ứng nhấn nút ───────────────────────────────────────────────────────
class _TapScaleWidget extends StatefulWidget {
  final Widget child;
  final VoidCallback onTap;

  const _TapScaleWidget({required this.child, required this.onTap});

  @override
  State<_TapScaleWidget> createState() => _TapScaleWidgetState();
}

class _TapScaleWidgetState extends State<_TapScaleWidget>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final Animation<double> _scale;

  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 140),
    );
    _scale = Tween(
      begin: 1.0,
      end: 0.95,
    ).animate(CurvedAnimation(parent: _ctrl, curve: Curves.easeInOut));
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTapDown: (_) => _ctrl.forward(),
      onTapUp: (_) {
        _ctrl.reverse();
        widget.onTap();
      },
      onTapCancel: () => _ctrl.reverse(),
      child: ScaleTransition(scale: _scale, child: widget.child),
    );
  }
}
