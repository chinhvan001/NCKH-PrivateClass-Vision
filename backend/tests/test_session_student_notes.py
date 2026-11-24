import pytest
from repositories.report_repository import ReportRepository
from repositories.student_repository import StudentRepository

def test_session_monitored_students_notes_and_detail(client, db, admin):
    """
    Kiểm tra logic hiển thị ghi chú học sinh từ session (monitored_students):
    1. Lấy note từ sessions -> monitored_students
    2. Hiển thị đúng thông tin giáo viên, môn học, lớp học
    3. Trả về đúng trong hồ sơ chi tiết get_student_by_id
    4. Xóa ghi chú cập nhật lại session
    """
    ReportRepository.invalidate_cache()

    # 1. Tạo giáo viên
    db.collection('teachers').document('teacher_01').set({
        'full_name': 'Thầy Nguyễn Văn A',
        'email': 'teacher_a@example.com'
    })

    # 2. Tạo lớp học
    db.collection('classes2').document('class_12a').set({
        'name': '12A1',
        'grade': '12',
        # Sơ đồ lớp: backend chỉ ghi bản của phụ huynh cho học sinh có ghế trong lớp/bản chốt của tiết
        'seat_map': {
            'S01': {'row': 1, 'column': 1, 'student_id': 'student_01'},
            'S02': {'row': 1, 'column': 2, 'student_id': 'student_02'},
        },
    })

    # 3. Tạo 2 học sinh
    db.collection('students2').document('student_01').set({
        'full_name': 'Trần Văn Nam',
        'gender': 'Nam',
        'is_active': True,
        'parent_name': 'Trần Văn Ba',
        'parent_phonenumber': '0901234567'
    })
    db.collection('students2').document('student_02').set({
        'full_name': 'Lê Thị Hoa',
        'gender': 'Nữ',
        'is_active': True,
        'parent_name': 'Lê Văn Bốn',
        'parent_phonenumber': '0907654321'
    })

    # Gán học sinh vào lớp thông qua class_members
    db.collection('class_members').document('cm_01').set({
        'student_id': 'student_01',
        'class_id': 'class_12a',
        'status': 'active'
    })
    db.collection('class_members').document('cm_02').set({
        'student_id': 'student_02',
        'class_id': 'class_12a',
        'status': 'active'
    })

    # 4. Tạo session với monitored_students chứa note (kiểu cũ: map trong document tiết; lần sửa đầu chuyển sang
    # session_seats)
    session_id = 'session_toan_tiet1'
    db.collection('sessions').document(session_id).set({
        'teacher_id': 'teacher_01',
        'subject': 'Toán học',
        'class_id': 'class_12a',
        'session_date': '2026-11-18T08:00:00',
        'monitored_students': {
            'S01': {
                'student_id': 'student_01',
                'note': 'Em Nam rất tập trung và hăng hái phát biểu'
            },
            'S02': {
                'student_id': 'student_02',
                'note': ''  # Không có ghi chú
            }
        }
    })

    # 5. Gọi API GET /api/v1/reports
    res = client.get('/api/v1/reports', headers=admin)
    assert res.status_code == 200
    res_data = res.get_json()
    assert res_data['success'] is True
    reports = res_data['data']

    # Kiểm tra báo cáo của học sinh 01 (có note từ session)
    student_01_reports = [r for r in reports if r.get('student_id') == 'student_01' and r.get('type') == 'student_note']
    assert len(student_01_reports) == 1
    r1 = student_01_reports[0]
    assert r1['has_note'] is True
    assert r1['content'] == 'Em Nam rất tập trung và hăng hái phát biểu'
    assert r1['teacher_name'] == 'Thầy Nguyễn Văn A'
    assert r1['subject'] == 'Toán học'
    assert r1['current_class'] == '12A1'
    assert r1['id'] == f"{session_id}_S01"

    # Kiểm tra học sinh 02 (không có note trong session)
    student_02_reports = [r for r in reports if r.get('student_id') == 'student_02' and r.get('type') == 'student_note']
    assert len(student_02_reports) == 1
    r2 = student_02_reports[0]
    assert r2['has_note'] is False
    assert r2['content'] == 'Chưa có nhận xét'
    assert r2['id'] is None

    # 6. Kiểm tra API GET /api/v1/students/student_01 (Hồ sơ chi tiết)
    detail_res = client.get('/api/v1/students/student_01', headers=admin)
    assert detail_res.status_code == 200
    detail_data = detail_res.get_json()['data']
    assert detail_data['id'] == 'student_01'
    assert 'notes' in detail_data
    assert len(detail_data['notes']) >= 1
    note_item = detail_data['notes'][0]
    assert note_item['content'] == 'Em Nam rất tập trung và hăng hái phát biểu'
    assert note_item['teacher_name'] == 'Thầy Nguyễn Văn A'
    assert note_item['subject'] == 'Toán học'

    # 7. Kiểm tra xóa ghi chú qua API DELETE /api/v1/students/<student_id>/reports/<report_id>
    del_res = client.delete(f'/api/v1/students/student_01/reports/{session_id}_S01', headers=admin)
    assert del_res.status_code == 200
    assert del_res.get_json()['success'] is True

    # 8. Sau khi xóa, session note trong database phải được làm sạch; map rời document tiết, bản của phụ huynh theo
    session_dict = db.collection('sessions').document(session_id).get().to_dict()
    assert 'monitored_students' not in session_dict
    seats = db.collection('session_seats').document(session_id).get().to_dict()['monitored_students']
    assert seats['S01']['note'] == '' and seats['S02']['student_id'] == 'student_02'
    assert db.collection('students2').document('student_01').collection('reports').document(session_id).get().to_dict()['note'] == ''

    # 9. Tải lại reports, student_01 không còn note
    res_after = client.get('/api/v1/reports', headers=admin)
    reports_after = res_after.get_json()['data']
    st1_after = [r for r in reports_after if r.get('student_id') == 'student_01' and r.get('type') == 'student_note'][0]
    assert st1_after['has_note'] is False
    assert st1_after['content'] == 'Chưa có nhận xét'
