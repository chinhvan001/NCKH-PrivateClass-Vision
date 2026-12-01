"""Gắn tài khoản app cho dữ liệu đã có: giáo viên chưa có uid, học sinh có parent_email chưa có parent_id, và phụ
huynh ở ID tự sinh.

App giáo viên/phụ huynh tìm tài khoản theo teachers/{uid} và parents/{uid} (uid Firebase Auth). Giáo viên tạo
trên web trước bản vá này nằm ở teachers/{id tự sinh}: job chuyển document sang teachers/{uid}, sửa teacher_id
trong classes và sessions, rồi xóa document cũ. Phụ huynh ở parents/{id tự sinh} được chuyển sang parents/{uid}
như vậy, kèm parent_id của học sinh. Mặc định chỉ in ra, --apply mới ghi.

    cd backend; python -m jobs.link_accounts [--apply]
"""

import argparse

from firebase_admin import auth

from repositories.parent_repository import ParentRepository, clean_email
from repositories.student_repository import StudentRepository
from routes.test_helpers import account_uid, commit_writes, db


def plan():
    """[(mô tả, hàm ghi)] cho mọi tài khoản cần gắn. Chỉ đọc: tài khoản Firebase Auth chỉ tìm/tạo lúc ghi."""
    changes = []
    teachers = list(db.collection("teachers").stream())
    names_by_email = {}  # một email là một tài khoản đăng nhập: hai người khác tên cùng email thì không gộp
    for doc in teachers:
        teacher = doc.to_dict() or {}
        email = clean_email(teacher.get("email"))
        names_by_email.setdefault(email, set()).add(" ".join(str(teacher.get("name") or "").lower().split()))
    for doc in teachers:
        teacher = doc.to_dict() or {}
        if teacher.get("uid"):
            continue
        if not teacher.get("email"):
            print(f"teachers/{doc.id}: không có email, bỏ qua")
            continue
        if doc.id == _existing_uid(clean_email(teacher["email"])):
            continue  # đã ở teachers/{uid} (web không lưu field uid)
        if len(names_by_email[clean_email(teacher["email"])]) > 1:
            print(f"teachers/{doc.id}: email trùng với giáo viên khác tên, bỏ qua (sửa email trên trang giáo viên)")
            continue
        changes.append((f"teachers/{doc.id} -> teachers/{{uid Firebase Auth}} ({teacher['email']})", lambda d=doc: _move_teacher(d)))
    for doc in db.collection("students").stream():
        student = doc.to_dict() or {}
        if student.get("parent_id") or not student.get("parent_email"):
            continue
        changes.append((
            f"students/{doc.id}: liên kết phụ huynh {student['parent_email']}",
            lambda d=doc: StudentRepository.update_student(d.id, {"parent_email": (d.to_dict() or {})["parent_email"]}),
        ))
    # Phụ huynh ở ID tự sinh (web tạo trước khi dùng uid, học sinh chỉ có parent_id đó, không có parent_email)
    for doc in db.collection("parents").stream():
        email = clean_email((doc.to_dict() or {}).get("email"))
        if email and doc.id != _existing_uid(email):
            changes.append((
                f"parents/{doc.id} -> parents/{{uid Firebase Auth}} ({email}), kèm parent_id của học sinh",
                lambda e=email: ParentRepository.find_or_create_by_email(e),
            ))
    return changes


def _existing_uid(email):
    """uid Firebase Auth của email, None nếu chưa có tài khoản (chỉ tra cứu, không tạo)."""
    try:
        return auth.get_user_by_email(email).uid
    except auth.UserNotFoundError:
        return None


def _move_teacher(doc):
    teacher = doc.to_dict() or {}
    uid = account_uid(teacher.get("email"), teacher.get("name", ""))
    if not uid:
        print(f"teachers/{doc.id}: lỗi Firebase Auth, bỏ qua")
        return
    teacher.pop("uid", None)  # ID document là uid, như web tạo
    writes = [(db.collection("teachers").document(uid), teacher)]
    for collection in ("classes", "sessions"):
        for item in db.collection(collection).where("teacher_id", "==", doc.id).stream():
            writes.append((db.collection(collection).document(item.id), {**(item.to_dict() or {}), "teacher_id": uid}))
    commit_writes(writes)
    if doc.id != uid:
        db.collection("teachers").document(doc.id).delete()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Gắn uid Firebase Auth cho giáo viên và phụ huynh đã có.")
    parser.add_argument("--apply", action="store_true", help="ghi thay đổi (mặc định chỉ in ra)")
    args = parser.parse_args(argv)
    changes = plan()
    for description, _ in changes:
        print(description)
    if not args.apply:
        print(f"{len(changes)} thay đổi, chưa ghi (thêm --apply).")
        return
    for _, write in changes:
        write()
    print(f"Đã ghi {len(changes)} thay đổi.")


if __name__ == "__main__":
    from jobs import utf8_output

    utf8_output()
    main()
