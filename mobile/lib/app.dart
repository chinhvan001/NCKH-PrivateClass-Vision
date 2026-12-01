import 'package:flutter/material.dart';
import 'package:edutrack_vision/features/auth/controllers/auth_wrapper_login.dart';

class EduTrackApp extends StatelessWidget {
  final Widget? home;
  const EduTrackApp({super.key, this.home});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'EduTrack Vision',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF2563EB)),
        useMaterial3: true,
      ),
      home: home ?? const AuthWrapper(),
    );
  }
}
