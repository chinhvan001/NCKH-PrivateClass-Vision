/// Centralized Firestore collection names & field-name constants.
///
/// Single Source of Truth – every service/model must reference these
/// constants instead of hard-coding collection names.
class FirestoreConstants {
  FirestoreConstants._(); // prevent instantiation

  // ── Collection names (synced with doc/firestore_schema.json) ────────
  static const String classes = 'classes';
  static const String sessions = 'sessions';
  static const String students = 'students';
  static const String parents = 'parents';
  static const String teachers = 'teachers';
  static const String admins = 'admins';
  static const String cameras = 'cameras';
  static const String seatRegions = 'seat_regions';
  static const String sessionLive = 'session_live';
  static const String sessionResults = 'session_results';

  /// Map ghế của tiết (học sinh, có mặt, điểm, ghi chú của cả lớp): chỉ giáo
  /// viên đọc. Không nằm trong document tiết vì phụ huynh đọc được tiết.
  static const String sessionSeats = 'session_seats';

  /// Subcollection của sessions: danh sách ghế cố định lúc bắt đầu tiết.
  static const String monitoredStudents = 'monitored_students';

  /// Subcollection của students: bản của học sinh cho từng tiết (có mặt,
  /// điểm, ghi chú), phụ huynh chỉ đọc được bản của con mình.
  static const String reports = 'reports';
}
