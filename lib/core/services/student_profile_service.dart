import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/foundation.dart';

import '../constants/firestore_constants.dart';
import '../models/parent_model.dart';
import '../models/student_model.dart';
import '../utils/firestore_fresh.dart';
import '../utils/firestore_parsers.dart';

class StudentAttendanceStats {
  final int totalSessions;
  final int attendedSessions;
  final int absentSessions;
  final double attendanceRate;
  final double avgAttentionScore;
  final bool hasAttentionData;
  final bool isFrequentlyAbsent;
  final String warningMessage;

  const StudentAttendanceStats({
    required this.totalSessions,
    required this.attendedSessions,
    required this.absentSessions,
    required this.attendanceRate,
    required this.avgAttentionScore,
    this.hasAttentionData = false,
    required this.isFrequentlyAbsent,
    required this.warningMessage,
  });

  factory StudentAttendanceStats.empty() {
    return const StudentAttendanceStats(
      totalSessions: 0,
      attendedSessions: 0,
      absentSessions: 0,
      attendanceRate: 100.0,
      avgAttentionScore: 0.0,
      hasAttentionData: false,
      isFrequentlyAbsent: false,
      warningMessage: '',
    );
  }
}

class StudentFullProfile {
  final StudentModel student;
  final ParentModel? parent;
  final bool isParentLinked;
  final String parentDisplayName;
  final String parentPhone;
  final String parentEmail;
  final StudentAttendanceStats stats;

  const StudentFullProfile({
    required this.student,
    this.parent,
    required this.isParentLinked,
    required this.parentDisplayName,
    required this.parentPhone,
    required this.parentEmail,
    required this.stats,
  });
}

class StudentProfileService {
  final FirebaseFirestore? _injectedFirestore;

  StudentProfileService({FirebaseFirestore? firestore})
      : _injectedFirestore = firestore;

  FirebaseFirestore get _firestore =>
      _injectedFirestore ?? FirebaseFirestore.instance;

  Future<StudentFullProfile> getStudentFullProfile({
    required String studentId,
    required String classId,
    StudentModel? initialStudentModel,
    bool forceServer = true,
  }) async {
    final options = FirestoreFresh.options(forceServer: forceServer);
    StudentModel student;
    if (!forceServer && initialStudentModel != null) {
      student = initialStudentModel;
    } else {
      student = await _fetchStudentById(
        studentId,
        classId,
        options: options,
        fallback: initialStudentModel,
      );
    }

    final results = await Future.wait([
      _fetchParentInfo(
        student.parentId,
        student.parentEmail,
        fallbackParentName: student.parentName,
        fallbackParentPhone: student.parentPhone,
        options: options,
      ),
      _calculateAttendanceStats(studentId, classId, options: options),
    ]);

    final parentResult = results[0] as _ParentFetchResult;
    final stats = results[1] as StudentAttendanceStats;

    return StudentFullProfile(
      student: student,
      parent: parentResult.parent,
      isParentLinked: parentResult.isLinked,
      parentDisplayName: parentResult.displayName,
      parentPhone: parentResult.phone,
      parentEmail: parentResult.email,
      stats: stats,
    );
  }

  Future<StudentModel> _fetchStudentById(
    String studentId,
    String classId, {
    required GetOptions options,
    StudentModel? fallback,
  }) async {
    try {
      final doc = await _firestore
          .collection(FirestoreConstants.students)
          .doc(studentId)
          .get(options);
      if (!doc.exists) {
        return fallback ??
            StudentModel(
              id: studentId,
              name: 'Học sinh $studentId',
              short: 'HS',
            );
      }

      final studentData = doc.data() ?? {};
      int? row = fallback?.row;
      int? col = fallback?.column;
      final bool isStudying = studentData['is_active'] != false &&
          (studentData['status']?.toString().toLowerCase() ?? 'active') !=
              'inactive';

      // Read seat position from `seat_map` in `classes` document
      if (classId.isNotEmpty) {
        final classDoc = await _firestore
            .collection(FirestoreConstants.classes)
            .doc(classId)
            .get(options);
        if (classDoc.exists) {
          final classData = classDoc.data() ?? {};
          final rawSeatmap = classData['seat_map'] ?? classData['seatmap'];
          if (rawSeatmap is Map) {
            for (final entry in rawSeatmap.entries) {
              if (entry.value is Map) {
                final sid =
                    FirestoreParsers.cleanId(entry.value['student_id']);
                if (sid == studentId) {
                  row = (entry.value['row'] as num?)?.toInt();
                  col = (entry.value['column'] as num?)?.toInt();
                  break;
                }
              }
            }
          }
        }
      }

      return StudentModel.fromFirestore(
        doc,
        row: row,
        column: col,
        isStudying: isStudying,
      );
    } catch (e) {
      debugPrint('Lỗi _fetchStudentById: $e');
      if (options.source == Source.server) rethrow;
      return fallback ??
          StudentModel(
            id: studentId,
            name: 'Học sinh',
            short: 'HS',
          );
    }
  }

  Future<_ParentFetchResult> _fetchParentInfo(
    String parentId,
    String parentEmail, {
    String fallbackParentName = '',
    String fallbackParentPhone = '',
    required GetOptions options,
  }) async {
    try {
      DocumentSnapshot<Map<String, dynamic>>? parentDoc;

      if (parentId.isNotEmpty) {
        final doc = await _firestore
            .collection(FirestoreConstants.parents)
            .doc(parentId)
            .get(options);
        if (doc.exists) {
          parentDoc = doc;
        }
      }

      if (parentDoc == null && parentEmail.isNotEmpty) {
        final querySnap = await _firestore
            .collection(FirestoreConstants.parents)
            .where('email', isEqualTo: parentEmail.trim())
            .limit(1)
            .get(options);
        if (querySnap.docs.isNotEmpty) {
          parentDoc = querySnap.docs.first;
        }
      }

      if (parentDoc != null && parentDoc.exists) {
        final model = ParentModel.fromFirestore(parentDoc);
        final phone = model.phoneNumber.trim().isNotEmpty
            ? model.phoneNumber
            : (fallbackParentPhone.trim().isNotEmpty
                ? fallbackParentPhone
                : 'Chưa cập nhật SĐT');
        return _ParentFetchResult(
          parent: model,
          isLinked: true,
          displayName: model.name.isNotEmpty
              ? model.name
              : (fallbackParentName.isNotEmpty
                  ? fallbackParentName
                  : 'Phụ huynh học sinh'),
          phone: phone,
          email: model.email.isNotEmpty ? model.email : parentEmail,
        );
      }

      final emailDisplay =
          parentEmail.isNotEmpty ? parentEmail : 'Chưa có email';
      return _ParentFetchResult(
        parent: null,
        isLinked: false,
        displayName: fallbackParentName.isNotEmpty
            ? fallbackParentName
            : 'Chưa liên kết tài khoản',
        phone: fallbackParentPhone.isNotEmpty
            ? fallbackParentPhone
            : 'Chưa có số điện thoại',
        email: emailDisplay,
      );
    } catch (e) {
      debugPrint('Lỗi _fetchParentInfo: $e');
      if (options.source == Source.server) rethrow;
      return _ParentFetchResult(
        parent: null,
        isLinked: false,
        displayName: fallbackParentName.isNotEmpty
            ? fallbackParentName
            : 'Chưa liên kết',
        phone: fallbackParentPhone.isNotEmpty
            ? fallbackParentPhone
            : 'Chưa cập nhật',
        email: parentEmail,
      );
    }
  }

  /// Trích xuất điểm tập trung từ bản ghi `students/{id}/reports/{sessionId}`,
  /// ưu tiên `attention_score`, fallback `avg_concentration` và chấp nhận giá trị `0`.
  static double? extractReportAttentionScore(Map<String, dynamic> record) {
    final rawScore =
        record['attention_score'] ?? record['avg_concentration'];
    if (rawScore is num) {
      final value = rawScore.toDouble();
      return value >= 0 ? value : null;
    }
    if (rawScore is String) {
      final parsed = double.tryParse(rawScore.trim());
      return (parsed != null && parsed >= 0) ? parsed : null;
    }
    return null;
  }

  /// Tính thống kê chuyên cần & điểm tập trung TB từ danh sách buổi học đã diễn ra
  /// kết hợp bản ghi `students/{id}/reports/{sessionId}`.
  static StudentAttendanceStats computeAttendanceStats({
    required Iterable<MapEntry<String, Map<String, dynamic>>> sessions,
    required Map<String, Map<String, dynamic>> reportsBySessionId,
  }) {
    int total = 0;
    int attended = 0;
    int absent = 0;
    double totalAttentionScore = 0.0;
    int attentionCount = 0;

    for (final entry in sessions) {
      final data = entry.value;
      if (!FirestoreParsers.sessionHeld(data)) continue; // tiết chưa học/không học
      final record = reportsBySessionId[entry.key];
      if (record == null) continue; // học sinh không có trong tiết

      total++;
      if (record['is_present'] == true) {
        attended++;
        final score = extractReportAttentionScore(record);
        if (score != null && score >= 0) {
          totalAttentionScore += score;
          attentionCount++;
        }
      } else {
        absent++;
      }
    }

    if (total == 0) {
      return StudentAttendanceStats.empty();
    }

    final double attendanceRate = (attended / total) * 100.0;
    final double avgAttention = attentionCount > 0
        ? double.parse((totalAttentionScore / attentionCount).toStringAsFixed(1))
        : 0.0;

    final bool isFrequentlyAbsent =
        absent >= 3 || (total >= 3 && (absent / total) >= 0.20);

    String warningMessage = '';
    if (isFrequentlyAbsent) {
      final double absentRate = (absent / total) * 100.0;
      warningMessage =
          'Học sinh đã vắng $absent buổi trên tổng số $total buổi học (${absentRate.toStringAsFixed(0)}%). Giáo viên cần liên hệ phụ huynh để tìm hiểu lý do và theo dõi sát sao.';
    }

    return StudentAttendanceStats(
      totalSessions: total,
      attendedSessions: attended,
      absentSessions: absent,
      attendanceRate: double.parse(attendanceRate.toStringAsFixed(1)),
      avgAttentionScore: avgAttention,
      hasAttentionData: attentionCount > 0,
      isFrequentlyAbsent: isFrequentlyAbsent,
      warningMessage: warningMessage,
    );
  }

  Future<StudentAttendanceStats> _calculateAttendanceStats(
    String studentId,
    String classId, {
    required GetOptions options,
  }) async {
    if (classId.isEmpty) {
      return StudentAttendanceStats.empty();
    }
    try {
      final Query<Map<String, dynamic>> query = _firestore
          .collection(FirestoreConstants.sessions)
          .where('class_id', isEqualTo: classId);

      final sessionsSnap = await query.get(options);
      // Có mặt, điểm của học sinh: bản của học sinh cho từng tiết (map ghế của
      // tiết ở session_seats, không trong document tiết)
      final recordsSnap = await _firestore
          .collection(FirestoreConstants.students)
          .doc(studentId)
          .collection(FirestoreConstants.reports)
          .get(options);
      final records = {for (final doc in recordsSnap.docs) doc.id: doc.data()};

      return computeAttendanceStats(
        sessions: sessionsSnap.docs.map((d) => MapEntry(d.id, d.data())),
        reportsBySessionId: records,
      );
    } catch (e) {
      debugPrint('Lỗi _calculateAttendanceStats: $e');
      if (options.source == Source.server) rethrow;
      return StudentAttendanceStats.empty();
    }
  }
}

class _ParentFetchResult {
  final ParentModel? parent;
  final bool isLinked;
  final String displayName;
  final String phone;
  final String email;

  _ParentFetchResult({
    required this.parent,
    required this.isLinked,
    required this.displayName,
    required this.phone,
    required this.email,
  });
}


