"""Bản trực tiếp cho app giáo viên: session_live/{session_id}.

Camera AI ghi kết quả theo ghế 30 s/lần và cảnh báo vào edge-data/ trên máy này; app chỉ đọc Firestore. Mỗi khi camera
AI ghi kết quả mới của một tiết đang giám sát, backend chép lên session_live/{session_id}: trạng thái và điểm theo ghế
(seat_id, không tên hay mã học sinh: app ghép ghế với học sinh qua map ghế của tiết), các cảnh báo mới nhất và lịch
sử 30 s/lần (history: trạng thái và điểm từng ghế) để app hiện từng thông báo của tiết và biểu đồ tập trung của từng
em, kể cả khi giáo viên mở màn hình giữa tiết hay xem lại sau tiết; trang giám sát của admin đọc cùng lịch sử này. Rules
chỉ cho giáo viên của tiết (teacher_id) đọc, không client nào ghi. Khoảng 2 lượt ghi + 2 lượt đọc mỗi phút mỗi tiết
đang giám sát; tiết kết thúc thì ghi thêm bản cuối rồi thôi. Xóa tiết thì xóa luôn (monitoring_service.delete_session).
"""

import threading
import time

from routes.test_helpers import db, server_timestamp
from services import edge_store, scoring_service
from services.monitoring_service import LIVE_STATUSES

COLLECTION = "session_live"
ALERT_LIMIT = 20
HISTORY_LIMIT = 240  # 2 giờ; mỗi mốc khoảng 800 byte với lớp 40 em (kèm điểm), document Firestore tối đa 1 MiB
POLL_SEC = 5
FINAL_STATUSES = ("completed", "incomplete")  # monitoring_status camera AI ghi khi đã chốt kết quả
ALERT_FIELDS = ("id", "seat_id", "type", "start_sec", "duration_sec", "status")


def history_entry(result):
    """Một mốc của lịch sử: ghế theo trạng thái và điểm 60 s gần nhất của ghế đang thấy,
    {"at", "focused": ["S01", ...], "drowsy": [...], "scores": {"S01": 92, ...}}. None khi camera AI chưa thấy ai
    (kết quả đầu tiết)."""
    entry, scores = {}, {}
    for seat, value in sorted((result.get("result_map") or {}).items()):
        if isinstance(value, dict) and value.get("status"):
            entry.setdefault(value["status"], []).append(seat)
            if isinstance(value.get("concentration"), (int, float)):
                scores[seat] = value["concentration"]
    return {"at": result.get("captured_at"), **entry, "scores": scores} if entry else None


def live_document(session_id, session, order_status, result, history):
    """Bản trực tiếp của tiết từ kết quả và cảnh báo camera AI ghi trên máy."""
    alerts = sorted(edge_store.alerts(session_id), key=lambda alert: alert.get("start_sec") or 0, reverse=True)
    # concentration: 60 s gần nhất; avg_concentration: từ đầu tiết, tính từ window 30 s/lần
    _, scores = scoring_service.compute_session_scores(edge_store.windows(session_id))
    seats = {
        seat: {
            "status": value.get("status"),
            "concentration": value.get("concentration"),
            "avg_concentration": scores.get(seat, {}).get("avg_concentration"),
        }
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
        "history": history,
        "updated_at": server_timestamp(),
    }


class LiveSync:
    """Mỗi step(): chép lên Firestore kết quả mới của các tiết web đã giao cho camera AI. Chỉ theo tiết thấy đang
    running/paused (backend khởi động lại không chép lại các tiết cũ), tới khi đã chép bản kết quả đã chốt."""

    def __init__(self):
        self._tracking = set()
        self._published = {}  # session_id -> (captured_at, monitoring_status, trạng thái web) đã chép
        self._history = {}  # session_id -> các mốc đã có; backend khởi động lại giữa tiết thì đọc lại từ bản đã chép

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
                self._history.pop(session_id, None)
                continue
            live_ref = db.collection(COLLECTION).document(session_id)
            if session_id not in self._history:
                self._history[session_id] = (live_ref.get().to_dict() or {}).get("history") or []
            history, entry = self._history[session_id], history_entry(result)
            if entry and (not history or history[-1]["at"] != entry["at"]):
                history.append(entry)
                del history[:-HISTORY_LIMIT]
            live_ref.set(live_document(session_id, session_doc.to_dict() or {}, status, result, list(history)))
            self._published[session_id] = signature
            written += 1
            if status not in LIVE_STATUSES and result.get("monitoring_status") in FINAL_STATUSES:
                self._tracking.discard(session_id)  # đã chép bản cuối
                self._history.pop(session_id, None)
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
