import 'package:cloud_firestore/cloud_firestore.dart';

/// Shared Firestore [GetOptions] helpers to guarantee fresh server reads
/// (bypassing local persistence cache) on explicit reloads.
class FirestoreFresh {
  FirestoreFresh._();

  static const GetOptions serverOnly = GetOptions(source: Source.server);
  static const GetOptions serverAndCache =
      GetOptions(source: Source.serverAndCache);

  static GetOptions options({required bool forceServer}) =>
      forceServer ? serverOnly : serverAndCache;

  /// Fetches a document directly from the Cloud Firestore server.
  static Future<DocumentSnapshot<Map<String, dynamic>>> getDoc(
    DocumentReference<Map<String, dynamic>> ref, {
    bool forceServer = true,
  }) {
    return ref.get(options(forceServer: forceServer));
  }

  /// Fetches a query directly from the Cloud Firestore server.
  static Future<QuerySnapshot<Map<String, dynamic>>> getQuery(
    Query<Map<String, dynamic>> query, {
    bool forceServer = true,
  }) {
    return query.get(options(forceServer: forceServer));
  }

  /// User-friendly Vietnamese error message for Firestore/network failures.
  static String friendlyError(Object error) {
    if (error is FirebaseException) {
      switch (error.code) {
        case 'unavailable':
        case 'deadline-exceeded':
          return 'Không thể kết nối máy chủ. Vui lòng kiểm tra mạng và thử lại.';
        case 'permission-denied':
          return 'Bạn không có quyền truy cập dữ liệu này.';
        default:
          return error.message ?? 'Lỗi tải dữ liệu (${error.code}).';
      }
    }
    return 'Không thể làm mới dữ liệu. Vui lòng kiểm tra kết nối mạng.';
  }
}
