import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';
import 'package:flutter_privateclass_vision/features/teacher/classes/screens/classroom_service.dart'
    show ClassroomService;

import '../../../../core/constants/app_colors.dart';
import '../../../../core/constants/firestore_constants.dart';
import '../../../../core/models/class_model.dart';
import '../../../../core/utils/firestore_fresh.dart';
import '../../../../core/utils/firestore_parsers.dart';
import '../../class_detail/screens/class_detail_screen.dart';

class ClassScreen extends StatefulWidget {
  final FirebaseFirestore? firestore;
  final String? teacherId;
  final ClassroomService? classroomService;

  const ClassScreen({
    super.key,
    this.firestore,
    this.teacherId,
    this.classroomService,
  });

  @override
  State<ClassScreen> createState() => ClassScreenState();
}

class ClassScreenState extends State<ClassScreen> {
  late final ClassroomService _classroomService;
  Stream<QuerySnapshot<Map<String, dynamic>>>? _classesStream;
  List<QueryDocumentSnapshot<Map<String, dynamic>>>? _serverDocs;
  bool _preferServerDocs = false;
  bool _forceServerChildren = false;
  bool _isRefreshing = false;
  bool _isNavigating = false;

  FirebaseFirestore get _firestore =>
      widget.firestore ?? FirebaseFirestore.instance;

  String get _teacherId =>
      widget.teacherId ?? FirebaseAuth.instance.currentUser?.uid ?? '';

  @override
  void initState() {
    super.initState();
    _classroomService = widget.classroomService ??
        (widget.firestore != null
            ? ClassroomService(firestore: widget.firestore)
            : ClassroomService());
    _initStream();
    reload(silent: true);
  }

  Query<Map<String, dynamic>>? _buildQuery() {
    final teacherId = _teacherId;
    if (teacherId.isEmpty) return null;
    return _firestore
        .collection(FirestoreConstants.classes)
        .where('teacher_id', isEqualTo: teacherId);
  }

  void _initStream() {
    _classesStream = _buildQuery()?.snapshots();
  }

  Future<void> reload({bool silent = false}) async {
    if (_isRefreshing) return;
    final query = _buildQuery();
    if (query == null) {
      if (mounted) {
        setState(() {
          _serverDocs = const [];
          _classesStream = null;
        });
      }
      return;
    }
    _isRefreshing = true;
    try {
      _classroomService.clearCache();
      QuerySnapshot<Map<String, dynamic>> snap;
      try {
        snap = await query.get(FirestoreFresh.serverOnly);
      } catch (_) {
        snap = await query.get();
      }
      if (!mounted) return;
      setState(() {
        _serverDocs = snap.docs;
        _preferServerDocs = true;
        _forceServerChildren = true;
        _classesStream = query.snapshots();
      });
    } catch (e) {
      if (mounted && !silent) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(FirestoreFresh.friendlyError(e)),
            backgroundColor: Colors.redAccent,
          ),
        );
      }
    } finally {
      _isRefreshing = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final ClassroomService classroomService = _classroomService;

    return Scaffold(
      backgroundColor: AppColors.appBg,
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.fromLTRB(20, 56, 20, 36),
            decoration: const BoxDecoration(
              gradient: LinearGradient(
                colors: [AppColors.navy, AppColors.darkBlue],
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
              ),
            ),
            child: const Text(
              'Danh sách lớp đang dạy',
              style: TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w800,
                color: Colors.white,
              ),
            ),
          ),
          Expanded(
            child: Transform.translate(
              offset: const Offset(0, -16),
              child: Container(
                width: double.infinity,
                decoration: const BoxDecoration(
                  color: AppColors.appBg,
                  borderRadius: BorderRadius.only(
                    topLeft: Radius.circular(24),
                    topRight: Radius.circular(24),
                  ),
                ),
                child: StreamBuilder<QuerySnapshot<Map<String, dynamic>>>(
                  stream: _classesStream,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState == ConnectionState.active &&
                        snapshot.hasData) {
                      _preferServerDocs = false;
                    }
                    final docs = _preferServerDocs
                        ? (_serverDocs ?? snapshot.data?.docs)
                        : (snapshot.data?.docs ?? _serverDocs);

                    if (snapshot.connectionState == ConnectionState.waiting &&
                        docs == null) {
                      return const Center(child: CircularProgressIndicator());
                    }

                    if (snapshot.hasError && docs == null) {
                      return Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                'Lỗi tải dữ liệu: ${FirestoreFresh.friendlyError(snapshot.error!)}',
                                textAlign: TextAlign.center,
                                style: const TextStyle(color: Colors.red),
                              ),
                              const SizedBox(height: 12),
                              ElevatedButton.icon(
                                onPressed: reload,
                                icon: const Icon(Icons.refresh, size: 18),
                                label: const Text('Thử lại'),
                              ),
                            ],
                          ),
                        ),
                      );
                    }

                    final safeDocs = docs ?? [];

                    if (safeDocs.isEmpty) {
                      return RefreshIndicator(
                        onRefresh: reload,
                        color: AppColors.brand,
                        child: ListView(
                          physics: const AlwaysScrollableScrollPhysics(),
                          children: const [
                            SizedBox(height: 180),
                            Center(
                              child: Text(
                                'Chưa có lớp học nào trên hệ thống.',
                                style: TextStyle(color: AppColors.muted),
                              ),
                            ),
                          ],
                        ),
                      );
                    }

                    final forceServer = _forceServerChildren;
                    _forceServerChildren = false;

                    return RefreshIndicator(
                      onRefresh: reload,
                      color: AppColors.brand,
                      child: ListView.builder(
                        physics: const AlwaysScrollableScrollPhysics(),
                        padding: const EdgeInsets.fromLTRB(16, 20, 16, 24),
                        itemCount: safeDocs.length,
                        itemBuilder: (context, index) {
                          final doc = safeDocs[index];
                          final data = doc.data();
                          final String camId =
                              FirestoreParsers.string(data, ['camera_id']);
                          final String roomFallback = FirestoreParsers.string(
                            data,
                            ['room'],
                            'Chưa xếp phòng',
                          );

                          return FutureBuilder<(String, int)>(
                            future: Future.wait([
                              camId.isNotEmpty
                                  ? classroomService.getClassroomName(
                                      camId,
                                      fallback: roomFallback,
                                      forceServer: forceServer,
                                    )
                                  : Future.value(roomFallback),
                              classroomService.getClassStudentCount(
                                doc.id,
                                data,
                                forceServer: forceServer,
                              ),
                            ]).then(
                              (results) =>
                                  (results[0] as String, results[1] as int),
                            ),
                            builder: (context, snapshot) {
                              final String displayRoom =
                                  snapshot.data?.$1 ?? roomFallback;
                              final int studentCount = snapshot.data?.$2 ??
                                  ClassModel.fromFirestore(doc).students;

                              final ClassModel cls = ClassModel.fromFirestore(
                                doc,
                                roomName: displayRoom,
                              ).copyWith(students: studentCount);

                              return _buildClassCard(context, cls, doc.id);
                            },
                          );
                        },
                      ),
                    );
                  },
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildClassCard(BuildContext context, ClassModel cls, String docId) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Card(
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.hair),
        ),
        color: Colors.white,
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: () async {
            if (_isNavigating) return;
            _isNavigating = true;
            try {
              await Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (context) => ClassDetailScreen(
                    classId: docId,
                    firestore: widget.firestore,
                    teacherId: widget.teacherId,
                  ),
                ),
              );
              if (mounted) {
                reload(silent: true);
              }
            } finally {
              _isNavigating = false;
            }
          },
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              children: [
                Container(
                  width: 56,
                  height: 56,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [AppColors.brand, Color(0xFF1D4ED8)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Text(
                    cls.name.isNotEmpty
                        ? cls.name.replaceAll('Lớp ', '')
                        : '12',
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w800,
                      color: Colors.white,
                    ),
                    textAlign: TextAlign.center,
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        cls.name,
                        style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w800,
                          color: AppColors.navy,
                          height: 1.2,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 16,
                        runSpacing: 4,
                        children: [
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(
                                Icons.home_outlined,
                                size: 15,
                                color: AppColors.brand,
                              ),
                              const SizedBox(width: 6),
                              Text(
                                'Phòng ${cls.room}',
                                style: const TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.brand,
                                ),
                              ),
                            ],
                          ),
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(
                                Icons.people_outline,
                                size: 15,
                                color: AppColors.muted,
                              ),
                              const SizedBox(width: 6),
                              Text(
                                '${cls.students} học sinh',
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: AppColors.muted,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.chevron_right, color: Colors.black26),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
