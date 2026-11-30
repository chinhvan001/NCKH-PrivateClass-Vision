import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';

import '../../../../core/constants/app_colors.dart';
import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/teacher_model.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../global_widgets/action_row.dart';
import '../../../../global_widgets/info_row.dart';
import '../../../auth/controllers/active_role.dart';
import '../widgets/profile_card.dart';

class AccountScreen extends StatefulWidget {
  final Future<void> Function()? onLogout;
  final FirebaseFirestore? firestore;
  final String? teacherId;

  const AccountScreen({
    super.key,
    this.onLogout,
    this.firestore,
    this.teacherId,
  });

  @override
  State<AccountScreen> createState() => AccountScreenState();
}

class AccountScreenState extends State<AccountScreen> {
  Stream<DocumentSnapshot<Map<String, dynamic>>>? _teacherStream;
  DocumentSnapshot<Map<String, dynamic>>? _serverSnap;
  bool _isRefreshing = false;
  bool _isLoggingOut = false;

  FirebaseFirestore get _firestore =>
      widget.firestore ?? FirebaseFirestore.instance;

  String? get _uid =>
      widget.teacherId ?? FirebaseAuth.instance.currentUser?.uid;

  @override
  void initState() {
    super.initState();
    _initStream();
  }

  void _initStream() {
    final uid = _uid;
    if (uid != null && uid.isNotEmpty) {
      _teacherStream = _firestore
          .collection(FirestoreConstants.teachers)
          .doc(uid)
          .snapshots();
    }
  }

  Future<void> reload({bool silent = false}) async {
    final uid = _uid;
    if (uid == null || uid.isEmpty || _isRefreshing) return;
    _isRefreshing = true;
    try {
      DocumentSnapshot<Map<String, dynamic>> freshDoc;
      try {
        freshDoc = await _firestore
            .collection(FirestoreConstants.teachers)
            .doc(uid)
            .get(FirestoreFresh.serverOnly);
      } catch (_) {
        freshDoc = await _firestore
            .collection(FirestoreConstants.teachers)
            .doc(uid)
            .get();
      }
      if (!mounted) return;
      setState(() {
        _serverSnap = freshDoc;
        _teacherStream = _firestore
            .collection(FirestoreConstants.teachers)
            .doc(uid)
            .snapshots();
      });
    } catch (e) {
      if (mounted && !silent) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(FirestoreFresh.friendlyError(e)),
            backgroundColor: Colors.redAccent,
          ),
        );
      }
    } finally {
      _isRefreshing = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final uid = _uid;

    if (uid == null || uid.isEmpty || _teacherStream == null) {
      return const Scaffold(
        body: Center(child: Text('Người dùng chưa đăng nhập')),
      );
    }

    return StreamBuilder<DocumentSnapshot<Map<String, dynamic>>>(
      stream: _teacherStream,
      initialData: _serverSnap,
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting &&
            snapshot.data == null) {
          return const Scaffold(
            backgroundColor: AppColors.appBg,
            body: Center(child: CircularProgressIndicator()),
          );
        }

        if (snapshot.hasError && snapshot.data == null) {
          return Scaffold(
            backgroundColor: AppColors.appBg,
            body: Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      'Lỗi tải dữ liệu: ${FirestoreFresh.friendlyError(snapshot.error!)}',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 16),
                    ElevatedButton.icon(
                      onPressed: reload,
                      icon: const Icon(Icons.refresh, size: 18),
                      label: const Text('Thử lại'),
                    ),
                    const SizedBox(height: 12),
                    _buildLogoutButton(context),
                  ],
                ),
              ),
            ),
          );
        }

        if (!snapshot.hasData || !snapshot.data!.exists) {
          return Scaffold(
            backgroundColor: AppColors.appBg,
            body: Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Text('Không tìm thấy thông tin tài khoản'),
                    const SizedBox(height: 16),
                    ElevatedButton.icon(
                      onPressed: reload,
                      icon: const Icon(Icons.refresh, size: 18),
                      label: const Text('Thử lại'),
                    ),
                    const SizedBox(height: 12),
                    _buildLogoutButton(context),
                  ],
                ),
              ),
            ),
          );
        }

        // Chuyển đổi dữ liệu Firestore sang TeacherModel
        final userModel = TeacherModel.fromFirestore(snapshot.data!);

        return Scaffold(
          backgroundColor: AppColors.appBg,
          body: RefreshIndicator(
            onRefresh: reload,
            color: AppColors.brand,
            child: SingleChildScrollView(
              physics: const AlwaysScrollableScrollPhysics(),
              child: Column(
                children: [
                  _buildHeaderAndProfile(userModel),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 16.0),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const SizedBox(height: 24),
                        _buildSectionTitle('Thông tin liên hệ'),
                        _buildContactInfo(userModel),

                        const SizedBox(height: 24),
                        _buildSectionTitle('Bảo mật & cài đặt'),
                        _buildSettingsInfo(),

                        const SizedBox(height: 32),
                        _buildLogoutButton(context),

                        const SizedBox(height: 16),
                        const Center(
                          child: Text(
                            'PrivateClass Vision · Phiên bản 2.4.0',
                            style: TextStyle(
                              fontSize: 12,
                              color: AppColors.muted,
                            ),
                          ),
                        ),
                        const SizedBox(height: 24),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _buildHeaderAndProfile(TeacherModel user) {
    return Stack(
      clipBehavior: Clip.none,
      alignment: Alignment.topCenter,
      children: [
        Container(
          width: double.infinity,
          height: 180,
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              colors: [AppColors.navy, AppColors.darkBlue],
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
            ),
          ),
          child: const SafeArea(
            child: Padding(
              padding: EdgeInsets.only(top: 16.0),
              child: Text(
                'Tài khoản',
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 20,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
          ),
        ),
        Padding(
          padding: const EdgeInsets.only(top: 130, left: 16, right: 16),
          child: ProfileCard(
            user: user,
            onEditProfile: () => _showInfoDialog(
              'Chỉnh sửa hồ sơ',
              'Hồ sơ giáo viên (${user.email}) được quản lý tập trung trên hệ thống web nhà trường. Vui lòng liên hệ Quản trị viên nếu cần cập nhật thông tin.',
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildSectionTitle(String title) {
    return Padding(
      padding: const EdgeInsets.only(left: 8, bottom: 8),
      child: Text(
        title,
        style: const TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.bold,
          color: AppColors.navy,
        ),
      ),
    );
  }

  Widget _buildContactInfo(TeacherModel user) {
    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: AppColors.hair),
      ),
      color: Colors.white,
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          InfoRow(icon: Icons.mail_outline, label: 'Email', value: user.email),
          const Divider(height: 1, color: AppColors.hair),
          InfoRow(
            icon: Icons.phone_outlined,
            label: 'Số điện thoại',
            value: user.phoneNumber,
          ),
          const Divider(height: 1, color: AppColors.hair),
          InfoRow(
            icon: Icons.school_outlined,
            label: 'Trường',
            value: 'THPT Phan Châu Trinh',
          ),
        ],
      ),
    );
  }

  void _showInfoDialog(String title, String message) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(
          title,
          style: const TextStyle(
            fontSize: 17,
            fontWeight: FontWeight.bold,
            color: AppColors.navy,
          ),
        ),
        content: Text(
          message,
          style: const TextStyle(
            fontSize: 14,
            color: AppColors.muted,
            height: 1.5,
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Đã hiểu'),
          ),
        ],
      ),
    );
  }

  Widget _buildSettingsInfo() {
    return Card(
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: AppColors.hair),
      ),
      color: Colors.white,
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          ActionRow(
            icon: Icons.vpn_key_outlined,
            label: 'Đổi mật khẩu',
            onTap: () => _showInfoDialog(
              'Đổi mật khẩu',
              'Ứng dụng sử dụng đăng nhập bằng tài khoản Google. Vui lòng đổi mật khẩu trong cài đặt Tài khoản Google của bạn.',
            ),
          ),
          const Divider(height: 1, color: AppColors.hair),
          ActionRow(
            icon: Icons.security_outlined,
            label: 'Cài đặt bảo mật',
            hint: 'Xác thực 2 lớp',
            onTap: () => _showInfoDialog(
              'Cài đặt bảo mật',
              'Xác thực 2 lớp (2FA) và quyền truy cập thiết bị được quản lý trực tiếp bởi Tài khoản Google đang đăng nhập.',
            ),
          ),
          const Divider(height: 1, color: AppColors.hair),
          ActionRow(
            icon: Icons.notifications_none_outlined,
            label: 'Thông báo',
            onTap: () => _showInfoDialog(
              'Thông báo',
              'Thông báo lịch dạy và kết quả điểm danh được đồng bộ tự động theo các lớp bạn phụ trách trên hệ thống.',
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLogoutButton(BuildContext context) {
    return OutlinedButton.icon(
      onPressed: _isLoggingOut ? null : () => _showLogoutDialog(context),
      icon: _isLoggingOut
          ? const SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: AppColors.logoutText,
              ),
            )
          : const Icon(Icons.logout, size: 19, color: AppColors.logoutText),
      label: Text(
        _isLoggingOut ? 'Đang đăng xuất...' : 'Đăng xuất',
        style: const TextStyle(
          fontSize: 15,
          fontWeight: FontWeight.w600,
          color: AppColors.logoutText,
        ),
      ),
      style: OutlinedButton.styleFrom(
        backgroundColor: Colors.white,
        side: const BorderSide(color: AppColors.logoutBorder),
        padding: const EdgeInsets.symmetric(vertical: 14),
        minimumSize: const Size(double.infinity, 50),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    );
  }

  void _showLogoutDialog(BuildContext context) {
    showDialog(
      context: context,
      builder: (BuildContext context) {
        return Dialog(
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(24.0),
          ),
          backgroundColor: Colors.white,
          elevation: 0,
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: 24.0,
              vertical: 32.0,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 56,
                  height: 56,
                  decoration: BoxDecoration(
                    color: const Color(0xFFFEF2F2),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: const Center(
                    child: Icon(
                      Icons.logout,
                      color: Color(0xFFEF4444),
                      size: 28,
                    ),
                  ),
                ),
                const SizedBox(height: 20),
                const Text(
                  'Đăng xuất',
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.bold,
                    color: Color(0xFF0F172A),
                  ),
                ),
                const SizedBox(height: 12),
                const Text(
                  'Bạn có chắc chắn muốn đăng xuất khỏi tài khoản không?',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 14,
                    color: Color(0xFF64748B),
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 32),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: ElevatedButton(
                    onPressed: () async {
                      if (_isLoggingOut) return;
                      final messenger = ScaffoldMessenger.maybeOf(context);
                      Navigator.of(context).pop();
                      if (mounted) {
                        setState(() => _isLoggingOut = true);
                      } else {
                        _isLoggingOut = true;
                      }
                      try {
                        if (widget.onLogout != null) {
                          await widget.onLogout!();
                        } else {
                          await signOutAndResetRole();
                        }
                      } catch (e) {
                        debugPrint('Lỗi đăng xuất: $e');
                        messenger?.showSnackBar(
                          SnackBar(
                            content: Text('Lỗi đăng xuất: $e'),
                            backgroundColor: Colors.redAccent,
                          ),
                        );
                      } finally {
                        if (mounted) {
                          setState(() => _isLoggingOut = false);
                        } else {
                          _isLoggingOut = false;
                        }
                      }
                    },
                    style: ElevatedButton.styleFrom(
                      backgroundColor: const Color(0xFFEF4444),
                      foregroundColor: Colors.white,
                      elevation: 0,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    child: const Text(
                      'Đăng xuất',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: OutlinedButton(
                    onPressed: () {
                      Navigator.of(context).pop();
                    },
                    style: OutlinedButton.styleFrom(
                      backgroundColor: Colors.white,
                      foregroundColor: const Color(0xFF0F172A),
                      side: const BorderSide(color: Color(0xFFE2E8F0)),
                      elevation: 0,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    child: const Text(
                      'Huỷ',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
