import 'package:cloud_firestore/cloud_firestore.dart';

import '../utils/firestore_parsers.dart';

class StudentModel {
  final String id;
  final String name;
  final String short;
  final int? row;
  final int? column;
  final String classId;
  final String email;
  final String gender;
  final String birthday;
  final String parentId;
  final String parentEmail;
  final String parentName;
  final String parentPhone;
  final bool isStudying;
  final bool isActive;
  final String status;

  const StudentModel({
    required this.id,
    required this.name,
    required this.short,
    this.row,
    this.column,
    this.classId = '',
    this.email = '',
    this.gender = '',
    this.birthday = '',
    this.parentId = '',
    this.parentEmail = '',
    this.parentName = '',
    this.parentPhone = '',
    this.isStudying = true,
    this.isActive = true,
    this.status = 'active',
  });

  /// Factory constructor parsing document from `students` collection
  /// (synced with `doc/firestore_schema.json`, including hyphenated `e-mail`).
  factory StudentModel.fromFirestore(
    DocumentSnapshot doc, {
    int? row,
    int? column,
    bool isStudying = true,
  }) {
    final data = doc.data() as Map<String, dynamic>? ?? {};

    // Typo-safe full-name with fallback chain (schema: `full_name`)
    final String fullName = FirestoreParsers.string(
      data,
      ['full_name', 'fullname', 'student_name', 'name'],
      'Học sinh',
    );

    // Auto calculate short name if not provided or empty
    final String rawShort = FirestoreParsers.string(data, ['short_name']).trim();
    final String shortName = rawShort.isNotEmpty
        ? rawShort
        : (fullName.trim().isNotEmpty
            ? fullName.trim().split(RegExp(r'\s+')).last
            : 'HS');

    final birthdayStr = FirestoreParsers.displayDate(data['birthday'] ?? data['dob']);

    return StudentModel(
      id: doc.id,
      name: fullName,
      short: shortName,
      row: row ?? (data['row'] as num?)?.toInt(),
      column: column ?? (data['column'] as num?)?.toInt(),
      classId: FirestoreParsers.string(data, ['class_id']),
      email: FirestoreParsers.string(data, ['e-mail', 'email']),
      gender: FirestoreParsers.string(data, ['gender'], 'Chưa rõ'),
      birthday: birthdayStr,
      parentId: FirestoreParsers.cleanId(data['parent_id']) ?? '',
      parentEmail: FirestoreParsers.string(data, ['parent_email']),
      parentName: FirestoreParsers.string(data, ['parent_name']),
      parentPhone: FirestoreParsers.string(
        data,
        ['parent_phonenumber', 'parent_phone_number', 'phone_number'],
      ),
      isStudying: isStudying,
      isActive: data['is_active'] != false,
      status: FirestoreParsers.string(data, ['status'], 'active'),
    );
  }

  /// Create copy with updated properties
  StudentModel copyWith({
    String? id,
    String? name,
    String? short,
    int? row,
    int? column,
    String? classId,
    String? email,
    String? gender,
    String? birthday,
    String? parentId,
    String? parentEmail,
    String? parentName,
    String? parentPhone,
    bool? isStudying,
    bool? isActive,
    String? status,
  }) {
    return StudentModel(
      id: id ?? this.id,
      name: name ?? this.name,
      short: short ?? this.short,
      row: row ?? this.row,
      column: column ?? this.column,
      classId: classId ?? this.classId,
      email: email ?? this.email,
      gender: gender ?? this.gender,
      birthday: birthday ?? this.birthday,
      parentId: parentId ?? this.parentId,
      parentEmail: parentEmail ?? this.parentEmail,
      parentName: parentName ?? this.parentName,
      parentPhone: parentPhone ?? this.parentPhone,
      isStudying: isStudying ?? this.isStudying,
      isActive: isActive ?? this.isActive,
      status: status ?? this.status,
    );
  }
}
