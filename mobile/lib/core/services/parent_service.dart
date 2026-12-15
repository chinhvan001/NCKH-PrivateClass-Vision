import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/foundation.dart';

import '../constants/firestore_constants.dart';
import '../models/parent_model.dart';
import '../utils/firestore_parsers.dart';

class ParentService {
  ParentService({FirebaseFirestore? db}) : _injectedDb = db;

  final FirebaseFirestore? _injectedDb;
  FirebaseFirestore get _db => _injectedDb ?? FirebaseFirestore.instance;

  Future<ParentModel?> getParent(String uid) async {
    try {
      var doc = await _db.collection('parents').doc(uid).get();
      if (!doc.exists) {
        doc = await _db.collection('parent').doc(uid).get();
      }
      return doc.exists ? ParentModel.fromFirestore(doc) : null;
    } catch (e) {
      debugPrint('Lỗi tải thông tin parent: $e');
      return null;
    }
  }

  Stream<List<LinkedChild>> watchChildren({required String uid, String? email}) {
    return _db
        .collection('students')
        .where('parent_id', isEqualTo: uid)
        .snapshots()
        .asyncMap((snap) async {
      final docs = {for (final doc in snap.docs) doc.id: doc};
      // Con chỉ có parent_email (web chưa gắn được parent_id, vd. Firebase Auth lỗi lúc tạo học sinh)
      if (email != null && email.isNotEmpty) {
        try {
          final byEmail = await _db
              .collection('students')
              .where('parent_email', isEqualTo: email.toLowerCase())
              .get();
          for (final doc in byEmail.docs) {
            docs.putIfAbsent(doc.id, () => doc);
          }
        } catch (e) {
          debugPrint('Không tìm được con theo email: $e'); // Rules chỉ cho đọc theo parent_id
        }
      }
      final List<LinkedChild> children = [];
      for (final doc in docs.values) {
        final child = await _buildChild(doc);
        children.add(child);
      }
      children.sort((a, b) => a.name.compareTo(b.name));
      return children;
    });
  }

  Future<LinkedChild> _buildChild(DocumentSnapshot doc) async {
    final sData = (doc.data() as Map<String, dynamic>?) ?? {};
    final fullName = (sData['full_name'] ??
            sData['fullname'] ??
            sData['name'] ??
            'Học sinh')
        .toString();
    final classList = await _fetchClassesForStudent(
      doc.id,
      hasClassField: sData.containsKey('class_id'),
      classId: FirestoreParsers.cleanId(sData['class_id']),
    );

    return LinkedChild(
      id: doc.id,
      name: fullName,
      birthday: _formatDate(sData['birthday']),
      gender: (sData['gender'] ?? '').toString(),
      classes: classList,
      parentName: (sData['parent_name'] ?? '').toString(),
      parentPhone: (sData['parent_phonenumber'] ?? '').toString(),
      isActive: sData['is_active'] != false, // web lưu 'paused' cho Tạm nghỉ
    );
  }

  /// Lớp của con là students.class_id (rỗng: chưa xếp lớp), chỉ đọc lớp đó;
  /// seat_map chỉ là chỗ ngồi. Học sinh cũ chưa có field class_id thì tìm lớp
  /// có con trong seat_map.
  Future<List<ChildClass>> _fetchClassesForStudent(
    String studentId, {
    bool hasClassField = false,
    String? classId,
  }) async {
    final List<ChildClass> result = [];

    try {
      final List<DocumentSnapshot<Map<String, dynamic>>> classDocs;
      if (classId != null) {
        final doc = await _db.collection('classes').doc(classId).get();
        classDocs = doc.exists ? [doc] : [];
      } else if (hasClassField) {
        classDocs = [];
      } else {
        classDocs = (await _db.collection('classes').get()).docs;
      }

      for (final classDoc in classDocs) {
        final cData = classDoc.data() ?? {};
        final rawSeatmap = cData['seat_map'] ?? cData['seatmap'];
        final Map<String, dynamic>? seatmap =
            rawSeatmap != null ? Map<String, dynamic>.from(rawSeatmap as Map) : null;

        bool isEnrolled = classId != null;
        if (!isEnrolled && seatmap != null) {
          for (final seat in seatmap.values) {
            if (seat is Map && seat['student_id']?.toString() == studentId) {
              isEnrolled = true;
              break;
            }
          }
        }

        if (isEnrolled) {
          String teacherName = '';
          final teacherId =
              (cData['teacher_id'] ?? cData['teacherId'] ?? '').toString();

          if (teacherId.isNotEmpty) {
            var teacherDoc =
                await _db.collection('teachers').doc(teacherId).get();
            if (!teacherDoc.exists) {
              teacherDoc = await _db.collection('teacher').doc(teacherId).get();
            }
            final tData = teacherDoc.data();
            teacherName = (tData?['name'] ?? '').toString();
          }

          final className = (cData['class_name'] ??
                  cData['name'] ??
                  cData['className'] ??
                  classDoc.id)
              .toString();

          final schoolYear = (cData['school_year'] ??
                  cData['schoolYear'] ??
                  cData['year'] ??
                  '')
              .toString();

          result.add(
            ChildClass(
              id: classDoc.id,
              name: className,
              schoolYear: schoolYear,
              teacherName: teacherName,
            ),
          );
        }
      }
    } catch (e) {
      debugPrint('Lỗi quét lớp: $e');
    }

    return result;
  }

  Future<String?> getSeatIdForStudent({
    required String classId,
    required String studentId,
  }) async {
    try {
      final doc = await _db.collection('classes').doc(classId).get();
      if (!doc.exists) return null;

      final data = doc.data() ?? {};
      final rawSeatmap = data['seat_map'] ?? data['seatmap'];
      final Map<String, dynamic>? seatmap =
          rawSeatmap != null ? Map<String, dynamic>.from(rawSeatmap as Map) : null;

      if (seatmap != null) {
        for (final entry in seatmap.entries) {
          final seatData = entry.value;
          if (seatData is Map &&
              seatData['student_id']?.toString() == studentId) {
            return (seatData['seat_id'] ?? entry.key).toString();
          }
        }
      }
    } catch (e) {
      debugPrint('Lỗi tìm seatId: $e');
    }
    return null;
  }

  Future<AttendanceSummary> getAttendanceSummary({
    required String studentId,
    String? classId,
    String period = 'Học kỳ 1',
  }) async {
    try {
      final classIds = (classId != null && classId.isNotEmpty) ? [classId] : <String>[];
      final docs = await _fetchSessionDocs(classIds);
      final records = await _childRecords(studentId);
      final now = DateTime.now();

      DateTime? startDate;
      DateTime? endDate;
      final baseYear = now.month >= 8 ? now.year : now.year - 1;

      if (period == 'Tháng này') {
        startDate = DateTime(now.year, now.month, 1);
        endDate = DateTime(now.year, now.month + 1, 0, 23, 59, 59);
      } else if (period == 'Học kỳ 1') {
        startDate = DateTime(baseYear, 8, 1);
        endDate = DateTime(baseYear, 12, 31, 23, 59, 59);
      } else if (period == 'Học kỳ 2') {
        startDate = DateTime(baseYear + 1, 1, 1);
        endDate = DateTime(baseYear + 1, 5, 31, 23, 59, 59);
      }

      int total = 0;
      int attended = 0;
      int unexcused = 0;
      final List<AbsenceRecord> absences = [];

      for (final doc in docs) {
        final data = doc.data() as Map<String, dynamic>? ?? {};
        final seat = records[doc.id];
        if (seat == null) continue;

        final (start, end) = _times(data);

        if (!_hasEnded(data, start, end, now)) continue;

        final sessionTime = start ?? end ?? now;
        if (startDate != null && sessionTime.isBefore(startDate)) continue;
        if (endDate != null && sessionTime.isAfter(endDate)) continue;

        total++;
        final isPresent = seat['is_present'] == true;

        if (isPresent) {
          attended++;
        } else {
          unexcused++;
          final dateStr =
              '${_two(sessionTime.day)}/${_two(sessionTime.month)}/${sessionTime.year}';
          final subject = _subjectOf(doc.id, data);

          absences.add(AbsenceRecord(
            date: dateStr,
            type: 'Vắng không phép',
            reason: 'Buổi học môn $subject',
          ));
        }
      }

      absences.sort((a, b) => b.date.compareTo(a.date));

      return AttendanceSummary(
        totalSessions: total,
        attendedSessions: attended,
        excusedAbsences: 0,
        unexcusedAbsences: unexcused,
        lateSessions: 0,
        absenceList: absences,
      );
    } catch (e) {
      debugPrint('Lỗi tính attendance: $e');
      return const AttendanceSummary();
    }
  }

  Future<List<ParentNotification>> getNotificationsForStudent({
    required String studentId,
    required List<String> classIds,
  }) async {
    final ids = classIds.where((e) => e.isNotEmpty).toSet().toList();
    if (ids.isEmpty) return [];

    try {
      final docs = await _fetchSessionDocs(ids);
      final records = await _childRecords(studentId);
      final now = DateTime.now();
      final teacherCache = <String, String>{};
      final result = <ParentNotification>[];

      for (final doc in docs) {
        final data = doc.data() as Map<String, dynamic>? ?? {};
        final seat = records[doc.id];
        final (startTime, endTime) = _times(data);

        // Ghi chú riêng cho con (bản của con) và ghi chú chung của tiết (con có thể chưa có bản)
        final note = _noteOf(seat);
        final lessonNote = _noteOf(data);
        final isAbsent = seat != null &&
            seat['is_present'] != true &&
            _hasEnded(data, startTime, endTime, now);

        if (!isAbsent && note.isEmpty && lessonNote.isEmpty) continue;

        final timestamp = endTime ?? startTime ?? now;
        // Web có thể bắt đầu tiết sớm hơn giờ trên thời khóa biểu
        final upcoming =
            FirestoreParsers.webEnded(data) == null && (startTime?.isAfter(now) ?? false);
        final subject = _subjectOf(doc.id, data);
        final period = (data['period'] is num) ? (data['period'] as num).toInt() : null;
        final room = (data['room'] ?? '').toString();
        final teacherName = await _teacherName(
          (data['teacher_id'] ?? '').toString(),
          teacherCache,
        );

        ParentNotification build(NotificationType type, String suffix, {String note = ''}) {
          return ParentNotification(
            id: '${doc.id}_$suffix',
            sessionId: doc.id,
            type: type,
            timestamp: timestamp,
            startTime: startTime,
            endTime: endTime,
            period: period,
            subject: subject,
            teacherName: teacherName,
            room: room,
            note: note,
            upcoming: upcoming,
          );
        }

        if (isAbsent) {
          result.add(build(NotificationType.absence, 'absent'));
        }
        if (note.isNotEmpty) {
          result.add(build(NotificationType.reminder, 'note', note: note));
        }
        if (lessonNote.isNotEmpty) {
          result.add(build(NotificationType.lessonNote, 'lesson_note', note: lessonNote));
        }
      }

      result.sort((a, b) => b.timestamp.compareTo(a.timestamp));
      return result;
    } catch (e) {
      debugPrint('--> [Notification] Lỗi: $e');
      rethrow;
    }
  }

  Future<HomeStats> getHomeStats({
    required String studentId,
    required List<String> classIds,
  }) async {
    final ids = classIds.where((e) => e.isNotEmpty).toSet().toList();
    if (ids.isEmpty) return const HomeStats();

    try {
      final docs = await _fetchSessionDocs(ids);
      final records = await _childRecords(studentId);
      final now = DateTime.now();

      int totalEnded = 0;
      int attended = 0;
      int unexcused = 0;
      double totalScore = 0.0;
      int scoreCount = 0;

      for (final doc in docs) {
        final data = doc.data() as Map<String, dynamic>? ?? {};
        final seat = records[doc.id];
        if (seat == null) continue;

        final (start, end) = _times(data);

        if (_hasEnded(data, start, end, now)) {
          totalEnded++;
          final isPresent = seat['is_present'] == true;
          if (isPresent) {
            attended++;
            final score = _readAttention(seat);
            if (score >= 0) {
              totalScore += score;
              scoreCount++;
            }
          } else {
            unexcused++;
          }
        }
      }

      int notiCount = 0;
      try {
        final notifications = await getNotificationsForStudent(
          studentId: studentId,
          classIds: ids,
        );
        notiCount = notifications.length;
      } catch (_) {}

      final double avgScore = scoreCount > 0 ? (totalScore / scoreCount) : 0.0;

      return HomeStats(
        avgAttention: avgScore,
        totalEnded: totalEnded,
        attended: attended,
        unexcusedAbsence: unexcused,
        notificationCount: notiCount,
      );
    } catch (e) {
      debugPrint('--> [HomeStats] Lỗi: $e');
      return const HomeStats();
    }
  }

  // false: chỉ đọc các document session có student_id của học sinh này.
  // true: thêm cả buổi thuộc lớp của em nhưng không liệt kê em (tính là vắng).
  static const bool _countMissingAsAbsent = false;

  /// Các buổi thuộc lớp của học sinh (như các màn khác, không quét toàn bộ
  /// sessions của trường) mà học sinh có bản cho buổi đó, hoặc mọi buổi thuộc
  /// lớp của học sinh.
  Future<List<_SessionHit>> _fetchStudentSessions({
    required String studentId,
    required List<String> classIds,
  }) async {
    final classSet = classIds.where((e) => e.isNotEmpty).toSet();
    final docs = await _fetchSessionDocs(classSet.toList());
    final records = await _childRecords(studentId);
    final hits = <_SessionHit>[];

    for (final doc in docs) {
      final data = (doc.data() as Map<String, dynamic>?) ?? {};
      final seat = records[doc.id];
      if (seat != null) {
        hits.add(_SessionHit(doc.id, data, seat));
      } else if (_countMissingAsAbsent &&
          classSet.contains((data['class_id'] ?? '').toString())) {
        hits.add(_SessionHit(doc.id, data, const {'is_present': false}));
      }
    }
    return hits;
  }

  /// Thống kê từng môn: giáo viên, tổng tiết, có mặt, vắng, điểm tập trung TB
  /// và lịch sử từng ngày.
  Future<OverviewStats> getOverviewStats({
    required String studentId,
    required List<String> classIds,
    required String period, // 'Tuần này', 'Tháng này'
  }) async {
    final ids = classIds.where((e) => e.isNotEmpty).toSet().toList();
    if (ids.isEmpty) return const OverviewStats();

    try {
      final hits = await _fetchStudentSessions(
        studentId: studentId,
        classIds: ids,
      );
      final now = DateTime.now();
      final teacherCache = <String, String>{};

      // 'Tất cả': mọi buổi đã giám sát từ trước đến hiện tại
      final DateTime? startDate = switch (period) {
        'Tuần này' => DateTime(now.year, now.month, now.day - (now.weekday - 1)),
        'Tháng này' => DateTime(now.year, now.month, 1),
        _ => null,
      };

      int total = 0, attended = 0, absent = 0;
      final records =
          <String, List<({DateTime time, SubjectDailyFocus rec})>>{};
      final teachers = <String, String>{};
      final attendedBy = <String, int>{};
      final absentBy = <String, int>{};

      for (final h in hits) {
        final data = h.data;
        final (start, end) = _times(data);

        if (!_hasEnded(data, start, end, now)) continue;
        final sessionTime = start ?? end ?? now;
        if (startDate != null && sessionTime.isBefore(startDate)) continue;

        final subject = _subjectOf(h.id, data);
        final isPresent = h.seat['is_present'] == true;
        total++;

        final teacherId = (data['teacher_id'] ?? '').toString();
        if (teacherId.isNotEmpty && !teachers.containsKey(subject)) {
          final name = await _teacherName(teacherId, teacherCache);
          if (name.isNotEmpty) teachers[subject] = name;
        }

        records.putIfAbsent(subject, () => []);

        if (isPresent) {
          attended++;
          attendedBy[subject] = (attendedBy[subject] ?? 0) + 1;

          // -1 = buổi có mặt nhưng chưa đọc được điểm tập trung
          final int percent = _readAttention(h.seat);
          debugPrint(
              '--> [Overview] ${h.id} present, seat=${h.seat} => percent=$percent');

          records[subject]!.add((
            time: sessionTime,
            rec: SubjectDailyFocus(
              date:
                  '${_two(sessionTime.day)}/${_two(sessionTime.month)}/${sessionTime.year}',
              period: _toInt(data['period']) ?? 1,
              percent: percent,
              isPresent: true,
            ),
          ));
        } else {
          absent++;
          absentBy[subject] = (absentBy[subject] ?? 0) + 1;
        }
      }

      // Môn chỉ có buổi vắng vẫn phải hiện
      for (final s in absentBy.keys) {
        records.putIfAbsent(s, () => []);
      }

      final subjects = <SubjectFocus>[];
      records.forEach((subj, items) {
        items.sort((a, b) => b.time.compareTo(a.time)); // mới nhất trước
        final list = items.map((e) => e.rec).toList();

        final valid = list.where((r) => r.percent >= 0).toList();
        final avg = valid.isEmpty
            ? 0
            : (valid.map((r) => r.percent).reduce((a, b) => a + b) /
                    valid.length)
                .round();

        final a = attendedBy[subj] ?? 0;
        final b = absentBy[subj] ?? 0;
        subjects.add(SubjectFocus(
          subject: subj,
          percent: avg,
          teacherName: teachers[subj] ?? 'Giảng viên bộ môn',
          totalSessions: a + b,
          attendedSessions: a,
          absentSessions: b,
          dailyRecords: list,
        ));
      });
      subjects.sort((a, b) => a.subject.compareTo(b.subject));

      return OverviewStats(
        subjects: subjects,
        totalSessions: total,
        attendedSessions: attended,
        unexcusedAbsences: absent,
      );
    } catch (e) {
      debugPrint('--> [OverviewStats] Lỗi tính toán: $e');
      return const OverviewStats();
    }
  }

  Future<List<StudentSession>> getSessionsForStudent({
    required String studentId,
    required List<ChildClass> classes,
  }) async {
    final classNames = {for (final c in classes) c.id: c.name};
    final classTeachers = {for (final c in classes) c.id: c.teacherName};
    final ids = classNames.keys.where((e) => e.isNotEmpty).toList();
    if (ids.isEmpty) return [];

    try {
      final docs = await _fetchSessionDocs(ids);
      final records = await _childRecords(studentId);
      final teacherCache = <String, String>{};
      final result = <StudentSession>[];

      for (final doc in docs) {
        final data = doc.data() as Map<String, dynamic>? ?? {};
        // Mọi tiết của lớp đều lên lịch; bản của con chỉ có khi tiết đã học
        // (camera AI, giáo viên điểm danh) hoặc có ghi chú
        final seat = records[doc.id];

        final period = _toInt(data['period']);
        if (period == null || period < 1) continue;

        final sessionDate = _parseDateTime(data['session_date']);
        final start = _parseDateTime(data['start_time'], base: sessionDate);
        final end = _parseDateTime(data['end_time'], base: sessionDate ?? start);
        final day = start ?? sessionDate ?? end;
        if (day == null) continue;

        final classId = (data['class_id'] ?? '').toString();
        var teacherName = await _teacherName(
          (data['teacher_id'] ?? '').toString(),
          teacherCache,
        );
        if (teacherName.isEmpty) teacherName = classTeachers[classId] ?? '';

        result.add(
          StudentSession(
            id: doc.id,
            classId: classId,
            className: classNames[classId] ?? '',
            date: DateTime(day.year, day.month, day.day),
            startTime: start,
            endTime: end,
            period: period,
            sessionType:
                (data['session_type'] ?? data['sesion_type'] ?? '').toString(),
            subject: _subjectOf(doc.id, data),
            room: (data['room'] ?? '').toString(),
            teacherName: teacherName,
            // Vắng chỉ khi tiết đã học và bản của con ghi vắng
            isPresent: seat == null ||
                seat['is_present'] == true ||
                !FirestoreParsers.sessionHeld(data),
            attentionScore: seat?['attention_score'] is num
                ? (seat!['attention_score'] as num).toDouble()
                : null,
            statusEnded: FirestoreParsers.webEnded(data) == true,
            statusLive: FirestoreParsers.webEnded(data) == false,
          ),
        );
      }
      return result;
    } catch (e) {
      debugPrint('--> [Schedule] Lỗi: $e');
      rethrow;
    }
  }

  Future<List<DocumentSnapshot>> _fetchSessionDocs(List<String> classIds) async {
    final docs = <DocumentSnapshot>[];
    final col = _db.collection('sessions');
    for (var i = 0; i < classIds.length; i += 30) {
      final end = i + 30 > classIds.length ? classIds.length : i + 30;
      final chunk = classIds.sublist(i, end);
      final snap = chunk.length == 1
          ? await col.where('class_id', isEqualTo: chunk.first).get()
          : await col.where('class_id', whereIn: chunk).get();
      // Tiết web đã hủy: không có trên lịch, không tính vắng, không thông báo
      docs.addAll(snap.docs.where((d) => !FirestoreParsers.sessionCancelled(d.data())));
    }
    return docs;
  }

  /// Bản của học sinh cho từng tiết, theo ID tiết: có mặt, điểm, ghi chú
  /// (students/{id}/reports, job báo cáo và app giáo viên ghi). Phụ huynh chỉ
  /// đọc được bản của con mình; map ghế cả lớp (session_seats) chỉ giáo viên.
  Future<Map<String, Map<String, dynamic>>> _childRecords(String studentId) async {
    final snap = await _db
        .collection(FirestoreConstants.students)
        .doc(studentId)
        .collection(FirestoreConstants.reports)
        .get();
    return {for (final doc in snap.docs) doc.id: doc.data()};
  }

  /// Đọc điểm tập trung (0–100) của 1 học sinh trong session.
  /// Chấp nhận số hoặc chuỗi số, vài tên trường khác nhau, và thang 0–1.
  /// Trả về -1 nếu chưa có hoặc không đọc được.
  int _readAttention(Map seat) {
    double? parse(dynamic v) {
      if (v is num) return v.toDouble();
      if (v is String) {
        return double.tryParse(
            v.trim().replaceAll(',', '.').replaceAll('%', ''));
      }
      return null;
    }

    int finish(double n) {
      // Điểm dạng phân số (0 < x <= 1, không nguyên) => đổi sang %
      if (n > 0 && n <= 1 && n != n.roundToDouble()) n = n * 100;
      return n.round().clamp(0, 100);
    }

    // 1) Tên trường quen thuộc
    const keys = [
      'attention_score',
      'attentionScore',
      'attention',
      'focus_score',
      'concentration',
    ];
    for (final k in keys) {
      final n = parse(seat[k]);
      if (n != null) return finish(n);
    }

    // 2) Quét mọi trường số có tên chứa attention/focus/concentr/score
    //    (bỏ qua các cờ is_*, row, column...)
    for (final e in seat.entries) {
      final k = e.key.toString().toLowerCase();
      if (k.startsWith('is_') || k == 'row' || k == 'column') continue;
      if (k.contains('attention') ||
          k.contains('focus') ||
          k.contains('concentr') ||
          k.contains('score')) {
        final n = parse(e.value);
        if (n != null) return finish(n);
      }
    }
    return -1;
  }

  /// Tiết đã qua và đã thực sự diễn ra (tiết không học không tính vắng).
  bool _hasEnded(
    Map<String, dynamic> data,
    DateTime? start,
    DateTime? end,
    DateTime now,
  ) {
    if (!FirestoreParsers.sessionHeld(data)) return false;
    // Trạng thái trên web trước giờ trên thời khóa biểu: kết thúc sớm thì tính ngay
    final webEnded = FirestoreParsers.webEnded(data);
    if (webEnded != null) return webEnded;
    if (end != null) return !end.isAfter(now);
    if (start != null) {
      final today = DateTime(now.year, now.month, now.day);
      return start.isBefore(today);
    }
    return false;
  }

  /// Ghi chú của giáo viên, '' khi không có (dữ liệu cũ có chỗ lưu chuỗi '""').
  String _noteOf(Map<String, dynamic>? data) {
    final note = (data?['note'] ?? '').toString().trim();
    return note == '""' ? '' : note;
  }

  String _subjectOf(String docId, Map<String, dynamic> data) {
    final subject = (data['subject'] ?? '').toString().trim();
    if (subject.isNotEmpty) return subject;
    final id = docId.toLowerCase();
    if (id.contains('toan')) return 'Toán';
    if (id.contains('van')) return 'Ngữ văn';
    if (id.contains('anh')) return 'Tiếng Anh';
    return 'Buổi học';
  }

  Future<String> _teacherName(String teacherId, Map<String, String> cache) async {
    if (teacherId.isEmpty) return '';
    final cached = cache[teacherId];
    if (cached != null) return cached;

    String name = '';
    try {
      var doc = await _db.collection('teachers').doc(teacherId).get();
      if (!doc.exists) {
        doc = await _db.collection('teacher').doc(teacherId).get();
      }
      name = (doc.data()?['name'] ?? '').toString();
    } catch (e) {
      debugPrint('Lỗi tải giáo viên $teacherId: $e');
    }
    cache[teacherId] = name;
    return name;
  }

  /// Giờ bắt đầu, kết thúc của tiết: web lưu "HH:MM" kèm session_date, app lưu Timestamp.
  (DateTime?, DateTime?) _times(Map<String, dynamic> data) {
    final day = _parseDateTime(data['session_date']);
    final start = _parseDateTime(data['start_time'], base: day) ?? day;
    final end = _parseDateTime(data['end_time'], base: day ?? start);
    return (start, end);
  }

  int? _toInt(dynamic v) {
    if (v is num) return v.toInt();
    if (v is String) return int.tryParse(v.trim());
    return null;
  }

  String _two(int v) => v.toString().padLeft(2, '0');

  DateTime? _parseDateTime(dynamic v, {DateTime? base}) {
    if (v is Timestamp) return v.toDate();
    if (v is DateTime) return v;
    if (v is String) {
      final s = v.trim();
      final hm = RegExp(r'^(\d{1,2}):(\d{2})(?::\d{2})?$').firstMatch(s);
      if (hm != null) {
        if (base == null) return null;
        return DateTime(
          base.year,
          base.month,
          base.day,
          int.parse(hm.group(1)!),
          int.parse(hm.group(2)!),
        );
      }
      final dmy = RegExp(r'^(\d{1,2})/(\d{1,2})/(\d{4})$').firstMatch(s);
      if (dmy != null) {
        return DateTime(
          int.parse(dmy.group(3)!),
          int.parse(dmy.group(2)!),
          int.parse(dmy.group(1)!),
        );
      }
      return DateTime.tryParse(s);
    }
    return null;
  }

  String _formatDate(dynamic value) => FirestoreParsers.displayDate(value);
}

class _SessionHit {
  final String id;
  final Map<String, dynamic> data;
  final Map seat;
  const _SessionHit(this.id, this.data, this.seat);
}
