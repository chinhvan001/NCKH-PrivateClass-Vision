import 'package:flutter/material.dart';
import 'package:firebase_core/firebase_core.dart';
import 'app.dart';
import 'firebase_options.dart';


void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Firebase.initializeApp(options: DefaultFirebaseOptions.currentPlatform);

  // Chạy thẳng vào app (màn hình chính Giáo viên) không qua Auth:
  // runApp(const EduTrackApp(home: MainScreen()));

  // Hoặc đổi sang màn hình Phụ huynh:
  // runApp(const EduTrackApp(home: HomeScreen()));

  // Bật lại luồng Login Auth:
  runApp(const EduTrackApp());
}
