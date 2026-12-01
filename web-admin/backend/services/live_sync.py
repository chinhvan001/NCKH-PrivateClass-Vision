"""Bản trực tiếp cho app giáo viên: session_live/{session_id}.

Camera AI ghi kết quả theo ghế 30 s/lần và cảnh báo vào edge-data/ trên máy này; app chỉ đọc Firestore. Mỗi khi camera
AI ghi kết quả mới của một tiết đang giám sát, backend chép lên session_live/{session_id}: trạng thái và điểm theo ghế
(seat_id, không tên hay mã học sinh: app ghép ghế với học sinh qua map ghế của tiết) và các cảnh báo mới nhất. Rules
chỉ cho giáo viên của tiết (teacher_id) đọc, không client nào ghi. Khoảng 2 lượt ghi + 2 lượt đọc mỗi phút mỗi tiết
đang giám sát; tiết kết thúc thì ghi thêm bản cuối rồi thôi. Xóa tiết thì xóa luôn (monitoring_service.delete_session).
"""

import threading
import time

from routes.test_helpers import db, server_timestamp
from services import edge_store
from services.monitoring_service import LIVE_STATUSES

COLLECTION = "session_live"
ALERT_LIMIT = 20
POLL_SEC = 5
FINAL_STATUSES = ("completed", "incomplete")  # monitoring_status camera AI ghi khi đã chốt kết quả
ALERT_FIELDS = ("id", "seat_id", "type", "start_sec", "duration_sec", "status")


def live_document(session_id, session, order_status, result):
    """Bản trực tiếp của tiết từ kết quả và cảnh báo camera AI ghi trên máy."""
    alerts = sorted(edge_store.alerts(session_id), key=lambda alert: alert.get("start_sec") or 0, reverse=True)
    seats = {
        seat: {"status": value.get("status"), "concentration": value.get("concentration")}
        for seat, value in (result.get("result_map") or {}).items()
        if isinstance(value, dict)
    }
    return {
        "session_id": session_id,
        "class_id": session.get("class_id"),
        "teacher_id": session.get("teacher_id"),  # Rules: chỉ giáo viên này đọc
        "session_status": order_status,  # running, paused, completed
        "monitoring_status": result.get("monitoring_status"),
        "captured_at": result.get("captured_at"),
        "seats": seats,
        "alerts": [{key: alert.get(key) for key in ALERT_FIELDS if key in alert} for alert in alerts[:ALERT_LIMIT]],
        "alert_count": len(alerts),
        "updated_at": server_timestamp(),
    }


class LiveSync:
    """Mỗi step(): chép lên Firestore kết quả mới của các tiết web đã giao cho camera AI. Chỉ theo tiết thấy đang
    running/paused (backend khởi động lại không chép lại các tiết cũ), tới khi đã chép bản kết quả đã chốt."""

    def __init__(self):
        self._tracking = set()
        self._published = {}  # session_id -> (captured_at, monitoring_status, trạng thái web) đã chép

    def step(self):
        written = 0
        for order in edge_store.camera_orders().values():
            session_id, status = order.get("session_id"), order.get("status")
            if not isinstance(session_id, str):
                continue
            if status in LIVE_STATUSES:
                self._tracking.add(session_id)
            if session_id not in self._tracking:
                continue
            result = edge_store.result(session_id) or {}
            signature = (result.get("captured_at"), result.get("monitoring_status"), status)
            if signature == self._published.get(session_id):
                continue
            session_doc = db.collection("sessions").document(session_id).get()
            if not session_doc.exists:  # tiết đã bị xóa
                self._tracking.discard(session_id)
                continue
            data = live_document(session_id, session_doc.to_dict() or {}, status, result)
            db.collection(COLLECTION).document(session_id).set(data)
            self._published[session_id] = signature
            written += 1
            if status not in LIVE_STATUSES and result.get("monitoring_status") in FINAL_STATUSES:
                self._tracking.discard(session_id)  # đã chép bản cuối
        return written


def start(poll_sec=POLL_SEC):
    """Chạy LiveSync trên thread nền của backend. Lỗi một lượt (mạng, hạn mức) thì thử lại lượt sau."""
    sync = LiveSync()

    def run():
        while True:
            try:
                sync.step()
            except Exception as error:
                print("Live sync error:", type(error).__name__, error)
            time.sleep(poll_sec)

    threading.Thread(target=run, name="live-sync", daemon=True).start()
