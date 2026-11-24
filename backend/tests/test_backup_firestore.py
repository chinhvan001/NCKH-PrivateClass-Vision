"""Sao lưu Firestore ra file và khôi phục (jobs/backup_firestore.py): chạy trước các job ghi hàng loạt trên dữ liệu thật."""

from datetime import datetime, timezone

from jobs import backup_firestore

NOW = datetime(2026, 11, 24, 8, 0, tzinfo=timezone.utc)


def test_backup_keeps_every_document_and_restore_brings_them_back(db, tmp_path):
    db.document("sessions/s1").set({"class_id": "c1", "session_date": NOW, "monitored_students": {"S01": {"note": "Tốt"}}})
    db.document("sessions/s1/monitored_students/S01").set({"student_id": "an", "row": 1})
    db.document("students2/an").set({"full_name": "An", "birthday": NOW, "tags": [NOW, "x"]})
    db.document("students2/an/reports/s1").set({"avg_concentration": 90})

    path, count = backup_firestore.backup(tmp_path)
    assert count == 4 and path.parent == tmp_path

    before = {key: dict(value) for key, value in db.docs.items()}
    db.document("sessions/s1").set({"class_id": "hỏng"})  # một job ghi sai
    db.document("students2/an/reports/s1").delete()
    assert backup_firestore.restore(path, only=["students2"]) == 2
    assert db.docs["sessions/s1"] == {"class_id": "hỏng"}  # --only: collection khác không đụng tới
    assert backup_firestore.restore(path) == 4
    assert db.docs == before  # Timestamp khôi phục lại đúng kiểu datetime
