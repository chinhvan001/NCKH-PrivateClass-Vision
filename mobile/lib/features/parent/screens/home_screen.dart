import 'package:flutter/material.dart';
import 'package:edutrack_vision/features/parent/controllers/parent_session.dart';
import 'package:edutrack_vision/features/parent/screens/widgets/bottom_nav_bar.dart';
import 'package:edutrack_vision/features/parent/screens/widgets/student_overview.dart';
import 'package:edutrack_vision/features/parent/utils/app_colors.dart';

import 'ai_chat_screen.dart';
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
          // Bong bóng nổi mở trợ lý AI về con đang chọn
          floatingActionButton: FloatingActionButton(
            tooltip: 'Trợ lý AI EduTrack',
            backgroundColor: AppColors.primary,
            foregroundColor: Colors.white,
            shape: const CircleBorder(),
            onPressed: () {
              final child = _session.selectedChild;
              if (child == null) return;
              Navigator.of(context).push(
                MaterialPageRoute(
                  builder: (_) => AiChatScreen(child: child, service: _session.service),
                ),
              );
            },
            child: const Icon(Icons.auto_awesome_rounded),
          ),
          bottomNavigationBar: AppBottomNavBar(
            currentIndex: _currentIndex,
            onTap: (i) => setState(() => _currentIndex = i),
          ),
        );
      },
    );
  }
}

// ─── TRANG CHỦ: TỔNG QUAN ────────────────────────────────────────────────────
class _HomeContent extends StatelessWidget {
  const _HomeContent();

  @override
  Widget build(BuildContext context) {
    final session = ParentSession.instance;
    return ListenableBuilder(
      listenable: session,
      builder: (context, _) => StudentOverview(
        child: session.selectedChild,
        service: session.service,
        trailing: session.children.length > 1 ? _switchButton(context) : null,
      ),
    );
  }

  Widget _switchButton(BuildContext context) {
    return _TapScaleWidget(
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
