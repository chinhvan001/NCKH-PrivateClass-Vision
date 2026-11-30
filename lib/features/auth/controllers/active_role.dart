import 'package:firebase_auth/firebase_auth.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../teacher/classes/screens/classroom_service.dart';

/// Đăng xuất dùng chung cho giáo viên và phụ huynh.
/// AuthWrapper tự chuyển về LoginScreen khi trạng thái đăng nhập thay đổi.
Future<void> signOutAndResetRole({
  FirebaseAuth? auth,
  Future<void> Function()? googleSignOut,
}) async {
  // 1. Xoá vai trò đã chọn (cùng key với LoginScreen và AuthWrapper) và cache lớp
  final prefs = await SharedPreferences.getInstance();
  await prefs.remove('selected_login_role');
  ClassroomService().clearCache();

  // 2. Đăng xuất Google trong try/catch riêng để lỗi Play Services không chặn Firebase signOut
  try {
    if (googleSignOut != null) {
      await googleSignOut();
    } else {
      await GoogleSignIn().signOut();
    }
  } catch (_) {
    // tiếp tục đăng xuất Firebase Auth
  }

  // 3. Đăng xuất Firebase Auth
  await (auth ?? FirebaseAuth.instance).signOut();
}
