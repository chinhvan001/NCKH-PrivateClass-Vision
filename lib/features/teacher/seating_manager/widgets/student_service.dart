import 'package:cloud_firestore/cloud_firestore.dart';

import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/utils/firestore_parsers.dart';

class ClassService {
  final FirebaseFirestore _firestore = FirebaseFirestore.instance;

  // Lấy danh sách các lớp học do giáo viên hiện tại phụ trách (từ `classes`)
  Stream<List<Map<String, dynamic>>> getClassesByTeacherStream(
    String teacherId,
  ) {
    return _firestore
        .collection(FirestoreConstants.classes)
        .where('teacher_id', isEqualTo: teacherId)
        .snapshots()
        .map((snapshot) {
          return snapshot.docs.map((doc) {
            final data = doc.data();
            return {
              'class_id': doc.id,
              'class_name': FirestoreParsers.string(data, ['class_name']),
              'class_size': FirestoreParsers.integer(data, ['class_size']),
              'room': FirestoreParsers.string(data, ['room']),
              'camera_id': FirestoreParsers.string(data, ['camera_id']),
              'school_year': FirestoreParsers.string(data, ['school_year']),
              'teacher_id': FirestoreParsers.string(data, ['teacher_id']),
              'row_count': FirestoreParsers.integer(data, ['row_count', 'rows']),
              'column_count': FirestoreParsers.integer(
                data,
                ['column_count', 'columns'],
              ),
            };
          }).toList();
        });
  }

  // Lấy một lớp cụ thể theo classId (từ `classes`)
  Future<Map<String, dynamic>?> getClassDetail(String classId) async {
    final doc = await _firestore
        .collection(FirestoreConstants.classes)
        .doc(classId)
        .get();
    if (doc.exists) {
      return {'class_id': doc.id, ...doc.data()!};
    }
    return null;
  }
}
