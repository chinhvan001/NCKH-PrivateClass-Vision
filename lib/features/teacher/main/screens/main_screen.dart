import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';

import '../../session_list/screens/session_list_screen.dart'; // Đường dẫn tới file session list
import '../../classes/screens/classes_screen.dart';
import '../../seating_manager/screens/seating_manager_screen.dart';
import '../../account/screens/account_screen.dart';

class MainScreen extends StatefulWidget {
  final FirebaseFirestore? firestore;
  final String? teacherId;
  final Future<void> Function()? onLogout;

  const MainScreen({
    super.key,
    this.firestore,
    this.teacherId,
    this.onLogout,
  });

  @override
  State<MainScreen> createState() => _MainScreenState();
}

class _MainScreenState extends State<MainScreen> {
  int _currentIndex = 0;

  final GlobalKey<SessionListScreenState> _sessionsKey =
      GlobalKey<SessionListScreenState>();
  final GlobalKey<ClassScreenState> _classesKey = GlobalKey<ClassScreenState>();
  final GlobalKey<SeatingManagerScreenState> _seatingKey =
      GlobalKey<SeatingManagerScreenState>();
  final GlobalKey<AccountScreenState> _accountKey =
      GlobalKey<AccountScreenState>();

  late final List<Widget> _screens = [
    SessionListScreen(
      key: _sessionsKey,
      firestore: widget.firestore,
      teacherId: widget.teacherId,
    ),
    ClassScreen(
      key: _classesKey,
      firestore: widget.firestore,
      teacherId: widget.teacherId,
    ),
    SeatingManagerScreen(
      key: _seatingKey,
      firestore: widget.firestore,
      teacherId: widget.teacherId,
    ),
    AccountScreen(
      key: _accountKey,
      firestore: widget.firestore,
      teacherId: widget.teacherId,
      onLogout: widget.onLogout,
    ),
  ];

  void _onTabTapped(int index) {
    setState(() => _currentIndex = index);
    switch (index) {
      case 0:
        _sessionsKey.currentState?.reload(silent: true);
        break;
      case 1:
        _classesKey.currentState?.reload(silent: true);
        break;
      case 2:
        _seatingKey.currentState?.reload(silent: true);
        break;
      case 3:
        _accountKey.currentState?.reload(silent: true);
        break;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(index: _currentIndex, children: _screens),
      bottomNavigationBar: Container(
        decoration: const BoxDecoration(
          color: Colors.white,
          border: Border(top: BorderSide(color: Color(0xFFE2E8F0), width: 1.0)),
        ),
        child: BottomNavigationBar(
          currentIndex: _currentIndex,
          onTap: _onTabTapped,
          backgroundColor: Colors.white,
          selectedItemColor: const Color(0xFF38BDF8),
          unselectedItemColor: const Color(0xFF64748B),
          selectedFontSize: 12,
          unselectedFontSize: 12,
          selectedLabelStyle: const TextStyle(
            fontWeight: FontWeight.w600,
            height: 1.4,
          ),
          unselectedLabelStyle: const TextStyle(
            fontWeight: FontWeight.w500,
            height: 1.4,
          ),
          type: BottomNavigationBarType.fixed,
          elevation: 0,
          items: const [
            BottomNavigationBarItem(
              icon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.calendar_today_outlined, size: 22),
              ),
              activeIcon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.calendar_today, size: 22),
              ),
              label: 'Trang chủ',
            ),
            BottomNavigationBarItem(
              icon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.class_outlined, size: 22),
              ),
              activeIcon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.class_, size: 22),
              ),
              label: 'Lớp học',
            ),
            BottomNavigationBarItem(
              icon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.grid_view_rounded, size: 22),
              ),
              activeIcon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.grid_view_rounded, size: 22),
              ),
              label: 'Sơ đồ lớp',
            ),
            BottomNavigationBarItem(
              icon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.person_outline_rounded, size: 22),
              ),
              activeIcon: Padding(
                padding: EdgeInsets.symmetric(vertical: 4.0),
                child: Icon(Icons.person_rounded, size: 22),
              ),
              label: 'Tài khoản',
            ),
          ],
        ),
      ),
    );
  }
}
