import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:fake_cloud_firestore/fake_cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:flutter_privateclass_vision/features/auth/controllers/auth_wrapper_login.dart';
import 'package:flutter_privateclass_vision/features/teacher/class_detail/screens/class_detail_screen.dart';
import 'package:flutter_privateclass_vision/features/teacher/classes/screens/classroom_service.dart';
import 'package:flutter_privateclass_vision/features/teacher/main/screens/main_screen.dart';
import 'package:flutter_privateclass_vision/features/teacher/seating_manager/screens/seating_grid.dart';
import 'package:flutter_privateclass_vision/features/teacher/session_detail/screens/session_detail_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

Map<String, dynamic> _empty64SeatMap() {
  final map = <String, dynamic>{};
  for (var i = 0; i < 64; i++) {
    final key = 'S${(i + 1).toString().padLeft(2, '0')}';
    map[key] = {
      'seat_id': key,
      'row': (i ~/ 8) + 1,
      'column': (i % 8) + 1,
      'student_id': null,
      'status': 'empty',
    };
  }
  return map;
}

Future<FakeFirebaseFirestore> _seedBaseClassroom({
  bool assignInitialSeats = false,
}) async {
  final db = FakeFirebaseFirestore();

  await db.collection('teachers').doc('teacher-1').set({
    'full_name': 'Cô Lan',
    'email': 'lan@school.edu.vn',
    'phone_number': '0912345678',
    'subject': 'Toán',
    'is_active': true,
  });

  await db.collection('cameras').doc('CAM-10A1').set({
    'camera_name': 'Camera P.101',
    'room_name': 'P.101',
    'camera_status': 'online',
    'row_number': 8,
    'column_number': 8,
  });

  final seatMap = _empty64SeatMap();
  if (assignInitialSeats) {
    (seatMap['S01'] as Map<String, dynamic>)
      ..['student_id'] = 'st-3'
      ..['status'] = 'occupied';
    (seatMap['S02'] as Map<String, dynamic>)
      ..['student_id'] = 'st-2'
      ..['status'] = 'occupied';
    (seatMap['S04'] as Map<String, dynamic>)
      ..['student_id'] = 'st-1'
      ..['status'] = 'occupied';
  }

  await db.collection('classes').doc('class-10a1').set({
    'class_name': '10A1',
    'teacher_id': 'teacher-1',
    'camera_id': 'CAM-10A1',
    'room': 'P.101',
    'row_count': 8,
    'column_count': 8,
    'school_year': '2026-2027',
    'seat_map': seatMap,
  });

  await db.collection('parents').doc('par-3').set({
    'name': 'Phụ huynh Thảo',
    'phone_number': '0909123456',
    'email': 'ph.thao@example.com',
    'is_active': true,
  });

  await db.collection('students').doc('st-1').set({
    'full_name': 'Nguyễn Văn Minh',
    'class_id': 'class-10a1',
    'e-mail': 'nvminh@school.edu.vn',
    'is_active': true,
    'status': 'Đang học',
  });
  await db.collection('students').doc('st-2').set({
    'full_name': 'Hoàng Tiến Minh',
    'class_id': 'class-10a1',
    'e-mail': 'htminh@school.edu.vn',
    'is_active': true,
    'status': 'Đang học',
  });
  await db.collection('students').doc('st-3').set({
    'full_name': 'Hoàng Minh Thảo',
    'class_id': 'class-10a1',
    'e-mail': 'hmthao@school.edu.vn',
    'parent_id': 'par-3',
    'parent_name': 'Phụ huynh Thảo',
    'parent_phonenumber': '0909123456',
    'is_active': true,
    'status': 'Đang học',
  });

  return db;
}

void main() {
  setUp(() {
    ClassroomService().clearCache();
    SharedPreferences.setMockInitialValues({'selected_login_role': 'teacher'});
  });

  group('Teacher Auth & Role Guard E2E', () {
    testWidgets(
      'Chặn tài khoản sai vai trò/bị khóa, gọi signOut và vẫn hiển thị SnackBar lỗi',
      (tester) async {
        final db = await _seedBaseClassroom();
        // Tài khoản chỉ nằm trong parents, không nằm trong teachers
        await db.collection('parents').doc('parent-only-uid').set({
          'name': 'Phụ huynh A',
          'is_active': true,
        });

        final authController = StreamController<AuthIdentity?>();
        addTearDown(authController.close);
        var signOutCalls = 0;

        await tester.pumpWidget(
          MaterialApp(
            home: AuthWrapper(
              firestore: db,
              authStream: authController.stream,
              onSignOut: () async {
                signOutCalls++;
                authController.add(null);
              },
              loginBuilder: (_) => const Scaffold(
                body: Center(child: Text('LOGIN_SCREEN_MARKER')),
              ),
              teacherBuilder: (_) => const Scaffold(
                body: Center(child: Text('TEACHER_MAIN_MARKER')),
              ),
            ),
          ),
        );

        authController.add((uid: 'parent-only-uid', email: 'parent@example.com'));
        await tester.pumpAndSettle();

        expect(signOutCalls, 1);
        expect(find.text('LOGIN_SCREEN_MARKER'), findsOneWidget);
        expect(find.text('TEACHER_MAIN_MARKER'), findsNothing);
        expect(
          find.textContaining('Tài khoản không tồn tại hoặc đã bị khoá'),
          findsOneWidget,
        );
      },
    );

    testWidgets(
      'Giáo viên hợp lệ vào MainScreen 4 tab, xem AccountScreen và đăng xuất qua onLogout',
      (tester) async {
        final db = await _seedBaseClassroom(assignInitialSeats: true);
        var loggedOut = false;

        await tester.pumpWidget(
          MaterialApp(
            home: MainScreen(
              firestore: db,
              teacherId: 'teacher-1',
              onLogout: () async {
                loggedOut = true;
              },
            ),
          ),
        );
        await tester.pumpAndSettle();

        // Chuyển sang Tab Tài khoản
        await tester.tap(find.text('Tài khoản'));
        await tester.pumpAndSettle();

        expect(find.text('Cô Lan'), findsOneWidget);

        // Xác nhận nút Chỉnh sửa hồ sơ và Đổi mật khẩu hoạt động (không phải nút chết)
        await tester.tap(find.text('Chỉnh sửa hồ sơ'));
        await tester.pumpAndSettle();
        expect(find.textContaining('Quản trị viên'), findsOneWidget);
        await tester.tap(find.text('Đã hiểu'));
        await tester.pumpAndSettle();

        final changePassBtn = find.text('Đổi mật khẩu');
        await tester.ensureVisible(changePassBtn);
        await tester.tap(changePassBtn);
        await tester.pumpAndSettle();
        expect(find.textContaining('tài khoản Google'), findsOneWidget);
        await tester.tap(find.text('Đã hiểu'));
        await tester.pumpAndSettle();

        // Cuộn tới nút Đăng xuất và xác nhận
        final logoutBtn = find.text('Đăng xuất');
        await tester.ensureVisible(logoutBtn);
        await tester.tap(logoutBtn);
        await tester.pumpAndSettle();

        // Nút xác nhận trong dialog (ElevatedButton)
        await tester.tap(find.widgetWithText(ElevatedButton, 'Đăng xuất'));
        await tester.pumpAndSettle();

        expect(loggedOut, isTrue);
      },
    );
  });

  group('E2E Flow 1 — Quản lý lớp & Xếp sơ đồ 64 ghế', () {
    testWidgets(
      'Mở danh sách lớp -> xếp 3 HS vào 64 ghế -> gỡ 1 em & xếp lại -> hoán đổi -> lưu -> đối chiếu ClassDetail',
      (tester) async {
        tester.view.physicalSize = const Size(1080, 2200);
        tester.view.devicePixelRatio = 2.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final db = await _seedBaseClassroom(assignInitialSeats: false);

        await tester.pumpWidget(
          MaterialApp(
            home: MainScreen(
              firestore: db,
              teacherId: 'teacher-1',
            ),
          ),
        );
        await tester.pumpAndSettle();

        // 1. Tab Lớp học: kiểm tra lớp 10A1 + phòng P.101 + sĩ số 3 học sinh
        await tester.tap(find.text('Lớp học'));
        await tester.pumpAndSettle();

        expect(find.text('10A1'), findsWidgets);
        expect(find.textContaining('P.101'), findsOneWidget);
        expect(find.textContaining('3'), findsWidgets);

        // 2. Tab Sơ đồ lớp: hiển thị đủ 64 ghế trống ngay ở chế độ View
        await tester.tap(find.text('Sơ đồ lớp'));
        await tester.pumpAndSettle();

        expect(find.text('0/3'), findsOneWidget);
        final editButton = find.text('Chỉnh sửa sơ đồ');
        await tester.ensureVisible(editButton);
        await tester.tap(editButton);
        await tester.pumpAndSettle();

        // Kiểm tra SeatingGrid dựng đúng 64 ghế từ classes.seat_map
        final gridWidget = tester.widget<SeatingGrid>(find.byType(SeatingGrid));
        expect(gridWidget.rows, 8);
        expect(gridWidget.cols, 8);
        expect(gridWidget.itemCount, 64);

        // 3. Xếp lần lượt 3 học sinh vào các ô ghế trống S01, S02, S03
        Future<void> assignStudentToFirstEmptySeat(String fullName) async {
          final addIcons = find.descendant(
            of: find.byType(SeatingGrid),
            matching: find.byIcon(Icons.add),
          );
          await tester.ensureVisible(addIcons.first);
          await tester.tap(addIcons.first);
          await tester.pumpAndSettle();
          await tester.tap(find.text(fullName));
          await tester.pumpAndSettle();
        }

        await assignStudentToFirstEmptySeat('Nguyễn Văn Minh');
        await assignStudentToFirstEmptySeat('Hoàng Tiến Minh');
        await assignStudentToFirstEmptySeat('Hoàng Minh Thảo');

        expect(find.text('3/3'), findsOneWidget);

        // 4. Thử gỡ 1 học sinh khỏi ghế (chạm ô Thảo -> Gỡ khỏi ghế này) rồi xếp lại vào S04
        await tester.tap(
          find.descendant(
            of: find.byType(SeatingGrid),
            matching: find.text('Thảo'),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Gỡ khỏi ghế này'));
        await tester.pumpAndSettle();
        expect(find.text('2/3'), findsOneWidget);

        // Xếp lại Thảo vào ô trống thứ 2 (S04, index 3)
        final emptyAddIcons = find.descendant(
          of: find.byType(SeatingGrid),
          matching: find.byIcon(Icons.add),
        );
        await tester.tap(emptyAddIcons.at(1)); // index 0 là S03, index 1 là S04
        await tester.pumpAndSettle();
        await tester.tap(find.text('Hoàng Minh Thảo'));
        await tester.pumpAndSettle();
        expect(find.text('3/3'), findsOneWidget);

        // 5. Hoán đổi vị trí giữa S01 (Nguyễn Văn Minh, index 0) và S04 (Thảo, index 3)
        final updatedGrid = tester.widget<SeatingGrid>(find.byType(SeatingGrid));
        updatedGrid.onSwapSeats(0, 3);
        await tester.pumpAndSettle();

        // 6. Bấm Lưu sơ đồ -> kiểm tra dữ liệu Firestore chuẩn schema & firestore.rules
        await tester.tap(find.text('Lưu sơ đồ'));
        await tester.pumpAndSettle();

        expect(find.text('Đã lưu sơ đồ lớp thành công!'), findsOneWidget);

        final savedClassDoc =
            await db.collection('classes').doc('class-10a1').get();
        final savedSeatMap =
            Map<String, dynamic>.from(savedClassDoc.data()!['seat_map'] as Map);
        expect(savedSeatMap.length, 64);
        expect(savedSeatMap['S01']['student_id'], 'st-3');
        expect(savedSeatMap['S01']['status'], 'occupied');
        expect(savedSeatMap['S02']['student_id'], 'st-2');
        expect(savedSeatMap['S03']['student_id'], isNull);
        expect(savedSeatMap['S03']['status'], 'empty');
        expect(savedSeatMap['S04']['student_id'], 'st-1');

        // 7. Chuyển về tab Lớp học -> mở ClassDetailScreen kiểm tra đồng bộ 100%
        await tester.tap(find.text('Lớp học'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('10A1').first);
        await tester.pumpAndSettle();

        expect(find.byType(ClassDetailScreen), findsOneWidget);

        // Tab Học sinh: kiểm tra 3 HS, tìm kiếm & Xóa tìm kiếm
        await tester.tap(find.text('Học sinh'));
        await tester.pumpAndSettle();
        expect(find.text('Danh sách (3 học sinh)'), findsOneWidget);

        await tester.enterText(find.byType(TextField), 'Thảo');
        await tester.pumpAndSettle();
        expect(find.text('Danh sách (1 học sinh)'), findsOneWidget);
        expect(find.text('Hoàng Minh Thảo'), findsOneWidget);

        await tester.tap(find.text('Xóa tìm kiếm'));
        await tester.pumpAndSettle();
        expect(find.text('Danh sách (3 học sinh)'), findsOneWidget);

        // Tab Sơ đồ lớp: kiểm tra 3/64 chỗ và tên Thảo/Minh trên lưới
        await tester.tap(find.text('Sơ đồ lớp').last);
        await tester.pumpAndSettle();
        expect(find.text('3/64 chỗ'), findsOneWidget);
        expect(find.text('Thảo'), findsOneWidget);
        expect(find.text('Minh'), findsNWidgets(2));
      },
    );
  });

  group('E2E Flow 2 — Điểm danh buổi học sắp diễn ra (scheduled)', () {
    testWidgets(
      'Mở buổi scheduled chưa có session_seats -> dựng 64 ghế & 3 HS -> Điểm danh tất cả -> đổi 1 em Vắng -> Hủy -> Làm lại & Lưu',
      (tester) async {
        tester.view.physicalSize = const Size(1080, 2200);
        tester.view.devicePixelRatio = 2.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final db = await _seedBaseClassroom(assignInitialSeats: true);
        final tomorrow = DateTime.now().add(const Duration(days: 1));
        final startTime = DateTime(tomorrow.year, tomorrow.month, tomorrow.day, 8, 0);
        final endTime = DateTime(tomorrow.year, tomorrow.month, tomorrow.day, 8, 45);

        await db.collection('sessions').doc('ses-sched').set({
          'class_id': 'class-10a1',
          'teacher_id': 'teacher-1',
          'camera_id': 'CAM-10A1',
          'room': 'P.101',
          'status': 'scheduled',
          'subject': 'Toán',
          'period': 1,
          'session_date': Timestamp.fromDate(startTime),
          'start_time': Timestamp.fromDate(startTime),
          'end_time': Timestamp.fromDate(endTime),
        });

        // Mở từ ClassDetailScreen -> Lịch dạy -> tap buổi scheduled
        await tester.pumpWidget(
          MaterialApp(
            home: ClassDetailScreen(
              classId: 'class-10a1',
              firestore: db,
              teacherId: 'teacher-1',
            ),
          ),
        );
        await tester.pumpAndSettle();

        expect(find.text('Sắp diễn ra'), findsOneWidget);
        await tester.tap(find.text('Sắp diễn ra'));
        await tester.pumpAndSettle();

        expect(find.byType(SessionDetailScreen), findsOneWidget);

        // Xác nhận avatar hiện '10A1' (không tràn raw ID) & đủ 64 ghế + 3 HS từ classes.seat_map
        expect(find.text('10A1'), findsWidgets);
        expect(find.text('class-10a1'), findsNothing);
        expect(find.text('Thảo'), findsOneWidget);
        expect(find.text('Minh'), findsNWidgets(2));
        expect(
          find.text('Buổi học này chưa có dữ liệu sơ đồ chỗ ngồi trên hệ thống.'),
          findsNothing,
        );

        // Bấm 'Điểm danh tất cả' -> 3 có mặt, 0 vắng
        await tester.tap(find.text('Điểm danh tất cả'));
        await tester.pumpAndSettle();

        // Chạm Thảo 2 lần: Có mặt & Tập trung -> Mất tập trung -> Vắng mặt
        await tester.tap(find.text('Thảo'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Thảo'));
        await tester.pumpAndSettle();

        // Thử Hủy thay đổi -> khôi phục về ban đầu
        final cancelBtn = find.text('Hủy thay đổi');
        await tester.ensureVisible(cancelBtn);
        await tester.tap(cancelBtn);
        await tester.pumpAndSettle();
        expect(find.text('Đã khôi phục lại dữ liệu gốc ban đầu!'), findsOneWidget);

        // Thực hiện lại: Điểm danh tất cả -> chuyển Thảo sang Vắng mặt -> Lưu thay đổi
        await tester.ensureVisible(find.text('Điểm danh tất cả'));
        await tester.tap(find.text('Điểm danh tất cả'));
        await tester.pumpAndSettle();

        await tester.ensureVisible(find.text('Thảo'));
        await tester.tap(find.text('Thảo'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Thảo'));
        await tester.pumpAndSettle();

        final saveBtn = find.text('Lưu thay đổi');
        await tester.ensureVisible(saveBtn);
        await tester.tap(saveBtn);
        await tester.pumpAndSettle();

        expect(find.text('Đã lưu thay đổi thành công!'), findsOneWidget);

        // Xác minh Firestore: sessions.present_student == 2 & session_seats đúng key rule
        final sessionSnap = await db.collection('sessions').doc('ses-sched').get();
        expect(sessionSnap.data()!['present_student'], 2);

        final seatsSnap =
            await db.collection('session_seats').doc('ses-sched').get();
        expect(seatsSnap.exists, isTrue);
        expect(
          seatsSnap.data()!.keys.toSet(),
          {'monitored_students', 'updated_at'},
        );
        final monitored =
            Map<String, dynamic>.from(seatsSnap.data()!['monitored_students'] as Map);
        expect(monitored['S01']['student_id'], 'st-3');
        expect(monitored['S01']['is_present'], isFalse);
        expect(monitored['S01']['is_attention'], isFalse);
        expect(monitored['S02']['student_id'], 'st-2');
        expect(monitored['S02']['is_present'], isTrue);
        expect(monitored['S02']['is_attention'], isTrue);
        expect(monitored['S04']['student_id'], 'st-1');
        expect(monitored['S04']['is_present'], isTrue);
        expect(monitored['S04']['is_attention'], isTrue);
      },
    );
  });

  group('E2E Flow 3 — Xem kết quả buổi học đã hoàn thành (completed)', () {
    testWidgets(
      'Buổi completed lịch tương lai hiển thị đủ thống kê, % tập trung từng em và StudentDetailBottomSheet',
      (tester) async {
        tester.view.physicalSize = const Size(1080, 2200);
        tester.view.devicePixelRatio = 2.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final db = await _seedBaseClassroom(assignInitialSeats: true);
        final nextWeek = DateTime.now().add(const Duration(days: 7));
        final startTime = DateTime(nextWeek.year, nextWeek.month, nextWeek.day, 9, 0);
        final endTime = DateTime(nextWeek.year, nextWeek.month, nextWeek.day, 9, 45);

        await db.collection('sessions').doc('ses-done').set({
          'class_id': 'class-10a1',
          'teacher_id': 'teacher-1',
          'camera_id': 'CAM-10A1',
          'room': 'P.101',
          'status': 'completed',
          'subject': 'Toán',
          'period': 2,
          'session_date': Timestamp.fromDate(startTime),
          'start_time': Timestamp.fromDate(startTime),
          'end_time': Timestamp.fromDate(endTime),
          'present_student': 2,
          'class_attention_score': 72.5,
          'reports_at': Timestamp.now(),
        });

        await db.collection('session_seats').doc('ses-done').set({
          'student_ids': ['st-1', 'st-2', 'st-3'],
          'monitored_students': {
            'S01': {
              'student_id': 'st-3',
              'row': 1,
              'column': 1,
              'is_present': true,
              'is_attention': true,
              'attention_score': 90,
              'note': 'Tập trung tốt',
            },
            'S02': {
              'student_id': 'st-2',
              'row': 1,
              'column': 2,
              'is_present': true,
              'is_attention': false,
              'attention_score': 55,
              'note': '',
            },
            'S04': {
              'student_id': 'st-1',
              'row': 1,
              'column': 4,
              'is_present': false,
              'is_attention': false,
              'attention_score': null,
              'note': 'Nghỉ có phép',
            },
          },
        });

        await db
            .collection('students')
            .doc('st-3')
            .collection('reports')
            .doc('ses-done')
            .set({
          'session_id': 'ses-done',
          'class_id': 'class-10a1',
          'is_present': true,
          'is_attention': true,
          'avg_concentration': 90,
          'note': 'Tập trung tốt',
        });

        await tester.pumpWidget(
          MaterialApp(
            home: SessionDetailScreen(
              sessionId: 'ses-done',
              classId: 'class-10a1',
              className: '10A1',
              room: 'P.101',
              status: 'Sắp diễn ra', // kể cả truyền status cũ, controller.session cập nhật sang 'Đã diễn ra'
              firestore: db,
              teacherId: 'teacher-1',
            ),
          ),
        );
        await tester.pumpAndSettle();

        // Không bị ẩn sang '-' nhờ ưu tiên status == 'completed' trên Firestore
        expect(find.text('-'), findsNothing);

        // Nhấn giữ ghế Thảo để xem % tập trung phiên này (90%)
        await tester.longPress(find.text('Thảo'));
        await tester.pumpAndSettle();
        expect(find.text('90%'), findsOneWidget);
        expect(find.text('Hoàng Minh Thảo'), findsOneWidget);

        // Đóng bottom sheet nhấn giữ
        await tester.tap(find.text('Xác nhận & Đóng'));
        await tester.pumpAndSettle();

        // Mở 'Xem danh sách lớp' (StudentListScreen) kiểm tra đồng bộ trạng thái Mất tập trung & StudentDetailBottomSheet
        final listShortcut = find.text('Xem danh sách lớp');
        await tester.ensureVisible(listShortcut);
        await tester.tap(listShortcut);
        await tester.pumpAndSettle();

        expect(find.text('Mất tập trung'), findsOneWidget);
        expect(find.text('Có mặt'), findsOneWidget);
        expect(find.text('Vắng mặt'), findsOneWidget);

        // Chạm Hoàng Minh Thảo -> mở StudentDetailBottomSheet kiểm tra liên hệ PH + chuyên cần + điểm TB 90.0%
        await tester.tap(find.text('Hoàng Minh Thảo'));
        await tester.pumpAndSettle();

        expect(find.text('Phụ huynh Thảo'), findsOneWidget);
        expect(find.text('0909123456'), findsOneWidget);
        expect(find.text('100.0%'), findsOneWidget);
        expect(find.text('90.0%'), findsOneWidget);

        // Đóng StudentDetailBottomSheet mà không chỉnh sửa gì
        await tester.tap(find.text('Xác nhận & Đóng'));
        await tester.pumpAndSettle();

        // Quay lại SessionDetailScreen và xác nhận nút 'Lưu thay đổi' không bị bật sai (hasChanges == false)
        await tester.tap(find.byIcon(Icons.arrow_back));
        await tester.pumpAndSettle();

        final saveBtnWidget = tester.widget<ElevatedButton>(
          find.widgetWithText(ElevatedButton, 'Lưu thay đổi'),
        );
        expect(saveBtnWidget.onPressed, isNull);
      },
    );

    testWidgets(
      'Fallback session_results với trạng thái drowsy hiển thị đúng Có mặt + Mất tập trung',
      (tester) async {
        tester.view.physicalSize = const Size(1080, 2200);
        tester.view.devicePixelRatio = 2.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final db = await _seedBaseClassroom(assignInitialSeats: true);
        final nextWeek = DateTime.now().add(const Duration(days: 3));
        await db.collection('sessions').doc('ses-drowsy').set({
          'class_id': 'class-10a1',
          'teacher_id': 'teacher-1',
          'status': 'completed',
          'session_date': Timestamp.fromDate(nextWeek),
          'start_time': Timestamp.fromDate(nextWeek),
          'end_time': Timestamp.fromDate(nextWeek.add(const Duration(minutes: 45))),
        });

        // Không có session_seats -> fallback sang session_results.result_map có drowsy + absent
        await db.collection('session_results').doc('ses-drowsy').set({
          'session_id': 'ses-drowsy',
          'class_id': 'class-10a1',
          'monitoring_status': 'completed',
          'result_map': {
            'S01': {'student_id': 'st-3', 'status': 'drowsy'},
            'S02': {'student_id': 'st-2', 'status': 'focused'},
            'S04': {'student_id': 'st-1', 'status': 'absent'},
          },
        });

        await tester.pumpWidget(
          MaterialApp(
            home: SessionDetailScreen(
              sessionId: 'ses-drowsy',
              classId: 'class-10a1',
              className: '10A1',
              room: 'P.101',
              status: 'Đã diễn ra',
              firestore: db,
              teacherId: 'teacher-1',
            ),
          ),
        );
        await tester.pumpAndSettle();

        // Mở StudentListScreen xác nhận: 1 Có mặt (st-2), 1 Mất tập trung (st-3 drowsy), 1 Vắng mặt (st-1 absent)
        final listShortcut = find.text('Xem danh sách lớp');
        await tester.ensureVisible(listShortcut);
        await tester.tap(listShortcut);
        await tester.pumpAndSettle();

        expect(find.text('Có mặt'), findsOneWidget);
        expect(find.text('Mất tập trung'), findsOneWidget);
        expect(find.text('Vắng mặt'), findsOneWidget);
      },
    );

    testWidgets(
      'Lưu ghi chú & điểm danh không bị status cũ ghi đè ngược, đồng bộ reports và nạp lại đúng khi vào lại',
      (tester) async {
        tester.view.physicalSize = const Size(1080, 2200);
        tester.view.devicePixelRatio = 2.0;
        addTearDown(() {
          tester.view.resetPhysicalSize();
          tester.view.resetDevicePixelRatio();
        });

        final db = await _seedBaseClassroom(assignInitialSeats: true);
        final now = DateTime.now();
        await db.collection('sessions').doc('ses-note').set({
          'class_id': 'class-10a1',
          'teacher_id': 'teacher-1',
          'status': 'completed',
          'session_date': Timestamp.fromDate(now),
          'start_time': Timestamp.fromDate(now.subtract(const Duration(hours: 1))),
          'end_time': Timestamp.fromDate(now.subtract(const Duration(minutes: 15))),
          'present_student': 3,
        });

        // Mô phỏng dữ liệu AI ghi trước có kèm trường `status: 'focused'`
        await db.collection('session_seats').doc('ses-note').set({
          'student_ids': ['st-1', 'st-2', 'st-3'],
          'monitored_students': {
            'S01': {
              'student_id': 'st-3',
              'row': 1,
              'column': 1,
              'is_present': true,
              'is_attention': true,
              'status': 'focused',
              'attention_score': 88,
              'note': '',
            },
            'S02': {
              'student_id': 'st-2',
              'row': 1,
              'column': 2,
              'is_present': true,
              'is_attention': true,
              'status': 'focused',
              'attention_score': 92,
              'note': '',
            },
            'S04': {
              'student_id': 'st-1',
              'row': 1,
              'column': 4,
              'is_present': true,
              'is_attention': true,
              'status': 'focused',
              'attention_score': 85,
              'note': '',
            },
          },
        });

        await tester.pumpWidget(
          MaterialApp(
            home: SessionDetailScreen(
              sessionId: 'ses-note',
              classId: 'class-10a1',
              className: '10A1',
              room: 'P.101',
              status: 'Đã diễn ra',
              firestore: db,
              teacherId: 'teacher-1',
            ),
          ),
        );
        await tester.pumpAndSettle();

        // 1. Nhấn giữ ghế Thảo để nhập ghi chú
        await tester.longPress(find.text('Thảo'));
        await tester.pumpAndSettle();
        await tester.enterText(
          find.byType(TextFormField),
          'Em bị mệt nhẹ, đã nhắc nhở',
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Xác nhận & Đóng'));
        await tester.pumpAndSettle();

        // 2. Chạm ghế Thảo 2 lần để đổi từ Có mặt -> Mất tập trung -> Vắng mặt
        await tester.tap(find.text('Thảo'));
        await tester.pumpAndSettle();
        await tester.tap(find.text('Thảo'));
        await tester.pumpAndSettle();

        // 3. Thử bấm Back khi chưa lưu -> phải hiện cảnh báo thay đổi chưa lưu
        await tester.tap(find.byIcon(Icons.arrow_back));
        await tester.pumpAndSettle();
        expect(find.text('Thay đổi chưa được lưu'), findsOneWidget);
        await tester.tap(find.text('Ở lại'));
        await tester.pumpAndSettle();

        // 4. Bấm Lưu thay đổi -> xác nhận KHÔNG bị revert về focused và ghi đủ session_seats + reports
        final saveBtn = find.text('Lưu thay đổi');
        await tester.ensureVisible(saveBtn);
        await tester.tap(saveBtn);
        await tester.pumpAndSettle();
        expect(find.text('Đã lưu thay đổi thành công!'), findsOneWidget);

        final sessionDoc = await db.collection('sessions').doc('ses-note').get();
        expect(sessionDoc.data()!['present_student'], 2);

        final seatsDoc =
            await db.collection('session_seats').doc('ses-note').get();
        final s01 = Map<String, dynamic>.from(
          (seatsDoc.data()!['monitored_students'] as Map)['S01'] as Map,
        );
        expect(s01['is_present'], isFalse);
        expect(s01['is_attention'], isFalse);
        expect(s01['status'], 'absent');
        expect(s01['note'], 'Em bị mệt nhẹ, đã nhắc nhở');

        final reportDoc = await db
            .collection('students')
            .doc('st-3')
            .collection('reports')
            .doc('ses-note')
            .get();
        expect(reportDoc.exists, isTrue);
        expect(reportDoc.data()!['is_present'], isFalse);
        expect(reportDoc.data()!['note'], 'Em bị mệt nhẹ, đã nhắc nhở');

        // 5. Mô phỏng thoát ra và mở lại SessionDetailScreen mới -> xác nhận nạp lại đúng note & Vắng mặt
        await tester.pumpWidget(const MaterialApp(home: SizedBox()));
        await tester.pumpAndSettle();
        await tester.pumpWidget(
          MaterialApp(
            home: SessionDetailScreen(
              sessionId: 'ses-note',
              classId: 'class-10a1',
              className: '10A1',
              room: 'P.101',
              status: 'Đã diễn ra',
              firestore: db,
              teacherId: 'teacher-1',
            ),
          ),
        );
        await tester.pumpAndSettle();

        await tester.longPress(find.text('Thảo'));
        await tester.pumpAndSettle();
        expect(find.text('Em bị mệt nhẹ, đã nhắc nhở'), findsOneWidget);
        expect(find.text('Vắng mặt'), findsWidgets);
      },
    );
  });
}
