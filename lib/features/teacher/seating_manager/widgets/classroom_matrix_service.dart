import 'package:cloud_firestore/cloud_firestore.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../../../core/utils/seat_map_parser.dart';

class ClassroomMatrixService {
  final FirebaseFirestore _firestore = FirebaseFirestore.instance;

  Map<String, dynamic> _extractMatrix(String classId, Map<String, dynamic> data) {
    final parsed = SeatMapParser.parse(
      data['seat_map'] ?? data['seatmap'],
      explicitRows: FirestoreParsers.integer(data, ['row_count', 'rows']),
      explicitCols: FirestoreParsers.integer(data, ['column_count', 'columns']),
    );
    return {
      'classroom_id': classId,
      'classroom_name': FirestoreParsers.string(data, ['class_name'], 'Chưa cập nhật'),
      'camera_name': FirestoreParsers.string(data, ['camera_id']),
      'rows': parsed.rows,
      'cols': parsed.cols,
      'total_seats': parsed.totalSeats,
      'grid_item_count': parsed.gridItemCount,
      'status': FirestoreParsers.string(data, ['status'], 'offline'),
    };
  }

  /// Lấy kích thước ma trận động hoàn toàn từ `classes/{classId}` (không hardcode 5x8).
  Future<Map<String, dynamic>?> getClassroomMatrixInfo(
    String classId, {
    bool forceServer = false,
  }) async {
    final opts = FirestoreFresh.options(forceServer: forceServer);
    DocumentSnapshot<Map<String, dynamic>> doc;
    try {
      doc = await _firestore
          .collection(FirestoreConstants.classes)
          .doc(classId)
          .get(opts);
    } catch (_) {
      if (!forceServer) rethrow;
      doc = await _firestore
          .collection(FirestoreConstants.classes)
          .doc(classId)
          .get();
    }

    if (doc.exists && doc.data() != null) {
      return _extractMatrix(doc.id, doc.data()!);
    }

    return null;
  }

  /// Stream lắng nghe thay đổi kích thước ma trận từ `classes/{classId}`.
  Stream<Map<String, dynamic>?> getClassroomMatrixStream(String classId) {
    return _firestore
        .collection(FirestoreConstants.classes)
        .doc(classId)
        .snapshots()
        .map((doc) {
      if (!doc.exists || doc.data() == null) return null;
      return _extractMatrix(doc.id, doc.data()!);
    });
  }
}
