"""Trang kiem tra do chinh xac nhan dien: bam Test -> chon ngau nhien N clip da gan nhan, nhan dien lai bang luat
hien tai tren VIDEO GOC (khung day du, imgsz 1280 nhu edge node; clip cat san da thu nho va ve khung xuong nen khong
dung de nhan dien), hien tung clip voi nhan va ket qua, tinh % dung.

Chi nghe 127.0.0.1. Khong ghi frame hay keypoint ra dia; clip (tu cut_action_clips.py, ngoai repo) chi doc de hien.

    python tools/clip_accuracy_test.py --video D:\\Videos\\lop_clips\\lop.mov --clips D:\\Videos\\lop_clips_all
        --labels D:\\Videos\\lop_clips_all\\danh_gia_clip_sau_xem_lai.csv
    -> mo http://127.0.0.1:8765
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cut_action_clips import cut_and_recognise, reviewed_windows, seat_layout  # noqa: E402

CLIP_NAME = re.compile(r"[\w-]+\.mp4")  # chi ten file trong thu muc clips/, khong co / hay ..


def load_clips(path: Path) -> list[dict]:
    """Clip da gan nhan trong CSV xuat tu trang danh gia: id, file, ghe, giay bat dau, nhan."""
    with path.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    windows = reviewed_windows(path)
    return [
        {"id": row["id"], "file": row["file"], "time": row["time"], **window}
        for row, window in zip(rows, windows)
        if window["truth"]
    ]


def summarise(rows: list[dict]) -> dict:
    """% dung va precision/recall theo nhan cho mot lan test."""
    labels = sorted({r["truth"] for r in rows} | {r["predicted"] for r in rows})
    per_label = {}
    for label in labels:
        actual = [r for r in rows if r["truth"] == label]
        predicted = [r for r in rows if r["predicted"] == label]
        per_label[label] = {
            "actual": len(actual),
            "predicted": len(predicted),
            "correct": sum(r["predicted"] == label for r in actual),
        }
    correct = sum(r["truth"] == r["predicted"] for r in rows)
    return {
        "total": len(rows),
        "correct": correct,
        "accuracy": correct / len(rows) if rows else None,
        "per_label": per_label,
    }


def byte_range(header: str, size: int) -> tuple[int, int] | None:
    """'bytes=a-b' hoac 'bytes=a-' -> (a, b) da gioi han trong file; None: tra ca file. ValueError: ngoai file."""
    match = re.fullmatch(r"bytes=(\d+)-(\d*)", header or "")
    if not match:
        return None
    start, end = int(match[1]), min(int(match[2]) if match[2] else size - 1, size - 1)
    if start > end:
        raise ValueError("Range ngoai file.")
    return start, end


class Tester:
    def __init__(self, args) -> None:
        self.args = args
        self.clips = load_clips(args.labels)
        print(f"{len(self.clips)} clip co nhan. Buoc 1: tim ghe va tu the nhin thang tren ca video (5 Hz)...")
        self.grid, self.shoulder_width, _, self.bases = seat_layout(args)
        self._lock = threading.Lock()  # detector/GPU: moi lan 1 test

    def run(self, count: int, seed: int) -> dict:
        chosen = sorted(random.Random(seed).sample(self.clips, count), key=lambda c: (c["start"], c["seat"]))
        windows = [{"seat": c["seat"], "start": c["start"]} for c in chosen]
        with self._lock:
            results = cut_and_recognise(self.args, windows, self.grid, self.shoulder_width, self.bases)
        rows = [
            {
                "id": clip["id"],
                "file": clip["file"],
                "seat": clip["seat"],
                "time": clip["time"],
                "truth": clip["truth"],
                "predicted": result["predicted"],
                "label_share": result["label_share"],
                "frames_with_person": result["frames_with_person"],
            }
            for clip, result in zip(chosen, results)
        ]
        return {"seed": seed, **summarise(rows), "clips": rows}


def handler_for(tester: Tester, page: bytes, clip_dir: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path == "/":
                self._send(200, "text/html; charset=utf-8", page)
            elif url.path.startswith("/clips/") and CLIP_NAME.fullmatch(name := url.path[len("/clips/") :]):
                self._video(clip_dir / name)
            elif url.path == "/api/test":
                query = parse_qs(url.query)
                try:
                    count = int(query.get("n", ["100"])[0])
                    seed = int(query["seed"][0]) if "seed" in query else random.randrange(1_000_000)
                except ValueError:
                    return self._send(400, "text/plain; charset=utf-8", "n/seed phai la so.".encode())
                count = max(1, min(count, len(tester.clips)))
                body = json.dumps(tester.run(count, seed), ensure_ascii=False).encode()
                self._send(200, "application/json; charset=utf-8", body, {"Cache-Control": "no-store"})
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found")

        def _video(self, path: Path) -> None:
            if not path.is_file():
                return self._send(404, "text/plain; charset=utf-8", b"not found")
            data = path.read_bytes()
            try:
                span = byte_range(self.headers.get("Range"), len(data))
            except ValueError:
                return self._send(416, "text/plain", b"", {"Content-Range": f"bytes */{len(data)}"})
            if span is None:
                return self._send(200, "video/mp4", data, {"Accept-Ranges": "bytes"})
            start, end = span
            headers = {"Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{len(data)}"}
            self._send(206, "video/mp4", data[start : end + 1], headers)

        def _send(self, status: int, kind: str, body: bytes, headers: dict | None = None) -> None:
            try:
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)
            except ConnectionError:  # trinh duyet huy tai video giua chung
                pass

        def log_message(self, *args) -> None:
            pass

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Trang test do chinh xac nhan dien tren N clip ngau nhien da gan nhan."
    )
    parser.add_argument("--video", type=Path, required=True, help="Video goc cua bo clip.")
    parser.add_argument("--clips", type=Path, required=True, help="Thu muc bo clip (co thu muc con clips/).")
    parser.add_argument("--labels", type=Path, required=True, help="CSV nhan (danh_gia_clip*.csv tu trang danh gia).")
    parser.add_argument("--model", default="models/yolov8n-pose.pt")
    parser.add_argument("--image-size", type=int, default=1280)
    parser.add_argument("--seconds", type=float, default=2.0, help="Do dai moi clip, phai khop luc cat.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    tester = Tester(args)
    info = {"video": args.video.name, "labels": args.labels.name, "clips": len(tester.clips)}
    template = Path(__file__).with_name("clip_test_template.html").read_text(encoding="utf-8")
    page = template.replace("/*INFO*/null", json.dumps(info, ensure_ascii=False).replace("</", "<\\/")).encode()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(tester, page, args.clips / "clips"))
    print(f"San sang: mo http://127.0.0.1:{args.port} (Ctrl+C de dung)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
