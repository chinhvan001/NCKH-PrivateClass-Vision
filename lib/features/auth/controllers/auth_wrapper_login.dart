import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:flutter_privateclass_vision/features/auth/controllers/active_role.dart';
import 'package:flutter_privateclass_vision/features/auth/screens/login_screen.dart';
import 'package:flutter_privateclass_vision/features/parent/screens/home_screen.dart';
import 'package:flutter_privateclass_vision/features/teacher/main/screens/main_screen.dart';

/// Thông tin tài khoản tối giản phục vụ AuthWrapper (hỗ trợ DI cho widget test).
typedef AuthIdentity = ({String uid, String? email});

class AuthWrapper extends StatefulWidget {
  final FirebaseFirestore? firestore;
  final Stream<AuthIdentity?>? authStream;
  final Future<void> Function()? onSignOut;
  final WidgetBuilder? teacherBuilder;
  final Widget Function(BuildContext context, String uid, String? email)?
      parentBuilder;
  final WidgetBuilder? loginBuilder;

  const AuthWrapper({
    super.key,
    this.firestore,
    this.authStream,
    this.onSignOut,
    this.teacherBuilder,
    this.parentBuilder,
    this.loginBuilder,
  });

  @override
  State<AuthWrapper> createState() => _AuthWrapperState();
}

class _AuthWrapperState extends State<AuthWrapper> {
  late final Stream<AuthIdentity?> _authStream;
  String? _checkedUid;
  Future<({String role, bool valid})>? _roleCheckFuture;
  String? _handlingInvalidUid;

  FirebaseFirestore get _firestore =>
      widget.firestore ?? FirebaseFirestore.instance;

  @override
  void initState() {
    super.initState();
    _authStream = widget.authStream ??
        FirebaseAuth.instance.authStateChanges().map(
              (u) => u == null ? null : (uid: u.uid, email: u.email),
            );
  }

  Future<({String role, bool valid})> _resolveAndCheckRole(String uid) async {
    final prefs = await SharedPreferences.getInstance();
    final selectedRole = prefs.getString('selected_login_role') ?? 'teacher';
    final collectionName = selectedRole == 'teacher' ? 'teachers' : 'parents';
    final doc = await _firestore.collection(collectionName).doc(uid).get();
    final valid = doc.exists && doc.data()?['is_active'] != false;
    return (role: selectedRole, valid: valid);
  }

  void _ensureRoleCheck(String uid) {
    if (_checkedUid == uid && _roleCheckFuture != null) return;
    _checkedUid = uid;
    _handlingInvalidUid = null;
    _roleCheckFuture = _resolveAndCheckRole(uid);
  }

  // Đăng xuất và hiển thị SnackBar lỗi — capture ScaffoldMessenger trước khi signOut
  // để SnackBar không bị rơi khi inner FutureBuilder unmount.
  void _handleInvalidAccount(String uid, String errorMessage) {
    if (_handlingInvalidUid == uid) return;
    _handlingInvalidUid = uid;
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final messenger = mounted ? ScaffoldMessenger.maybeOf(context) : null;
      try {
        if (widget.onSignOut != null) {
          await widget.onSignOut!();
        } else {
          await signOutAndResetRole();
        }
      } catch (_) {
        // vẫn hiển thị thông báo cho người dùng
      }

      messenger?.showSnackBar(
        SnackBar(
          content: Text(errorMessage),
          backgroundColor: Colors.red,
          behavior: SnackBarBehavior.floating,
          duration: const Duration(seconds: 4),
        ),
      );
    });
  }

  Widget _buildLogin(BuildContext context) =>
      widget.loginBuilder?.call(context) ?? const LoginScreen();

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<AuthIdentity?>(
      stream: _authStream,
      builder: (context, authSnapshot) {
        if (authSnapshot.connectionState == ConnectionState.waiting) {
          return const Scaffold(
            body: Center(child: CircularProgressIndicator()),
          );
        }

        final user = authSnapshot.data;

        if (user == null) {
          _checkedUid = null;
          _roleCheckFuture = null;
          _handlingInvalidUid = null;
          return _buildLogin(context);
        }

        _ensureRoleCheck(user.uid);

        return FutureBuilder<({String role, bool valid})>(
          future: _roleCheckFuture,
          builder: (context, checkSnapshot) {
            if (checkSnapshot.connectionState == ConnectionState.waiting) {
              return const Scaffold(
                body: Center(child: CircularProgressIndicator()),
              );
            }

            if (checkSnapshot.hasError) {
              _handleInvalidAccount(
                user.uid,
                'Lỗi kết nối dữ liệu: ${checkSnapshot.error}',
              );
              return _buildLogin(context);
            }

            final result = checkSnapshot.data;
            if (result == null || !result.valid) {
              final roleName =
                  (result?.role ?? 'teacher') == 'teacher'
                      ? 'Giáo viên'
                      : 'Phụ huynh';
              _handleInvalidAccount(
                user.uid,
                'Tài khoản không tồn tại hoặc đã bị khoá trong danh sách $roleName. Vui lòng thử lại!',
              );
              return _buildLogin(context);
            }

            if (result.role == 'teacher') {
              return widget.teacherBuilder?.call(context) ?? const MainScreen();
            }
            return widget.parentBuilder?.call(context, user.uid, user.email) ??
                HomeScreen(uid: user.uid, email: user.email);
          },
        );
      },
    );
  }
}
