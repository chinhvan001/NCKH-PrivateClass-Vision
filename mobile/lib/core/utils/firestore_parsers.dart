import 'package:cloud_firestore/cloud_firestore.dart';

/// Safe parsing helpers with typo / naming-convention fallbacks.
///
/// Every `fromFirestore` factory in the project should use these
/// helpers so that we never crash on a null / wrong-type field.
class FirestoreParsers {
  FirestoreParsers._();

  // ── Primitive safe casts ────────────────────────────────────────────

  /// Return a non-null [String] from the first truthy key found in [data].
  static String string(
    Map<String, dynamic> data,
    List<String> keys, [
    String fallback = '',
  ]) {
    for (final k in keys) {
      final v = data[k];
      if (v != null && v.toString().isNotEmpty && v.toString() != 'null') {
        return v.toString();
      }
    }
    return fallback;
  }

  /// Return a non-null [int] from the first truthy key found.
  static int integer(
    Map<String, dynamic> data,
    List<String> keys, [
    int fallback = 0,
  ]) {
    for (final k in keys) {
      final v = data[k];
      if (v is num) return v.toInt();
    }
    return fallback;
  }

  /// Return a non-null [double] from the first truthy key found.
  static double decimal(
    Map<String, dynamic> data,
    List<String> keys, [
    double fallback = 0.0,
  ]) {
    for (final k in keys) {
      final v = data[k];
      if (v is num) return v.toDouble();
    }
    return fallback;
  }

  /// Return a [bool] from the first truthy key found (defaults to [fallback]).
  static bool boolean(
    Map<String, dynamic> data,
    List<String> keys, [
    bool fallback = false,
  ]) {
    for (final k in keys) {
      final v = data[k];
      if (v is bool) return v;
    }
    return fallback;
  }

  /// Return a [Map<String, dynamic>] from the first truthy key found.
  static Map<String, dynamic> map(
    Map<String, dynamic> data,
    List<String> keys,
  ) {
    for (final k in keys) {
      final v = data[k];
      if (v is Map) return Map<String, dynamic>.from(v);
    }
    return {};
  }

  /// Return a [DateTime] from the first truthy key found.
  static DateTime dateTime(
    Map<String, dynamic> data,
    List<String> keys, [
    DateTime? fallback,
  ]) {
    for (final k in keys) {
      final v = data[k];
      if (v is Timestamp) return v.toDate();
      if (v is String) {
        final dt = DateTime.tryParse(v);
        if (dt != null) return dt;
      }
      if (v is int) return DateTime.fromMillisecondsSinceEpoch(v);
    }
    return fallback ?? DateTime.now();
  }

  /// Giờ của tiết: Timestamp, chuỗi ISO, hoặc "HH:mm" ghép với `session_date`
  /// (web admin ghi start_time/end_time "HH:mm" và session_date "yyyy-MM-dd").
  static DateTime? sessionTime(Map<String, dynamic> data, String key) {
    final v = data[key];
    if (v is Timestamp) return v.toDate();
    if (v is int) return DateTime.fromMillisecondsSinceEpoch(v);
    if (v is! String) return null;
    final s = v.trim();
    final hm = RegExp(r'^(\d{1,2}):(\d{2})(?::\d{2})?$').firstMatch(s);
    if (hm == null) return DateTime.tryParse(s)?.toLocal();
    final raw = data['session_date'];
    final day = raw is Timestamp
        ? raw.toDate()
        : raw is String
            ? DateTime.tryParse(raw.trim())
            : null;
    if (day == null) return null;
    return DateTime(day.year, day.month, day.day, int.parse(hm.group(1)!), int.parse(hm.group(2)!));
  }

  /// Trạng thái tiết đã kết thúc (web ghi `completed`; dữ liệu cũ dùng tên khác).
  static const endedStatuses = ['completed', 'ended', 'finished', 'done', 'closed'];

  /// Trạng thái tiết web đang giám sát (camera AI đang chạy hoặc tạm dừng).
  static const liveStatuses = ['running', 'paused'];

  /// Trạng thái thật của tiết trên web: true đã kết thúc (kể cả kết thúc sớm),
  /// false đang giám sát (kể cả bắt đầu sớm hay quá giờ), null chưa bắt đầu:
  /// khi đó mới theo giờ trên thời khóa biểu.
  static bool? webEnded(Map<String, dynamic> data) {
    final status = (data['status'] ?? '').toString().toLowerCase();
    if (endedStatuses.contains(status)) return true;
    if (liveStatuses.contains(status)) return false;
    return null;
  }

  /// Tiết web admin đã hủy (web ẩn cả `cancel`, `da_huy`): không hiện trên
  /// lịch, không tính là đã học.
  static bool sessionCancelled(Map<String, dynamic> data) => const ['cancelled', 'cancel', 'da_huy']
      .contains((data['status'] ?? '').toString().toLowerCase());

  /// Tiết đã thực sự diễn ra: đã kết thúc trên web, đã bắt đầu giám sát
  /// (`started_at`), giáo viên đã điểm danh trên app (`present_student`) hoặc
  /// job báo cáo đã chạy (`reports_at`). Tiết qua giờ mà vẫn `scheduled` là
  /// tiết không học: không tính có mặt, vắng hay điểm tập trung. Tiết đã hủy
  /// cũng vậy, kể cả khi giáo viên lỡ điểm danh trước giờ rồi tiết mới bị hủy.
  static bool sessionHeld(Map<String, dynamic> data) {
    if (sessionCancelled(data)) return false;
    final status = (data['status'] ?? '').toString().toLowerCase();
    return endedStatuses.contains(status) ||
        data['started_at'] != null ||
        data['present_student'] != null ||
        data['reports_at'] != null;
  }

  /// Ngày hiển thị dd/MM/yyyy từ Timestamp (dữ liệu cũ) hoặc chuỗi "yyyy-MM-dd"
  /// (web và file nhập ghi ngày sinh như vậy); chuỗi khác giữ nguyên.
  static String displayDate(dynamic value) {
    DateTime? day;
    if (value is Timestamp) day = value.toDate();
    if (value is String) {
      final m = RegExp(r'^(\d{4})-(\d{2})-(\d{2})$').firstMatch(value.trim());
      if (m == null) return value;
      day = DateTime(int.parse(m[1]!), int.parse(m[2]!), int.parse(m[3]!));
    }
    if (day == null) return value?.toString() ?? '';
    String two(int v) => v.toString().padLeft(2, '0');
    return '${two(day.day)}/${two(day.month)}/${day.year}';
  }

  // ── ID cleaner ──────────────────────────────────────────────────────

  /// Strip literal `"null"` strings and whitespace – returns `null` when
  /// the value is essentially empty.
  static String? cleanId(dynamic raw) {
    if (raw == null) return null;
    final s = raw.toString().trim();
    if (s.isEmpty || s == 'null') return null;
    return s;
  }
}
