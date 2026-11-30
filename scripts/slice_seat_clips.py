#!/usr/bin/env python
"""Script Python (`scripts/slice_seat_clips.py`) sử dụng OpenCV để xử lý video đầu vào `data/test_video.mov`:
1. Mở cửa sổ tương tác `cv2.selectROI` trên frame đầu tiên để người dùng kéo chọn thủ công các vùng ghế có người (S01 -> S05).
2. Lưu tọa độ vào `seats_roi.json`.
3. Cắt thành các clip ngắn 2.0 giây liên tiếp cho mỗi ghế, resize chiều rộng tối đa 480px, xuất vào `output_clips/`.
4. Tạo file `output_clips/clips_manifest.csv` và cập nhật `.gitignore`.
"""
from __future__ import annotations
import argparse, csv, json, sys
from pathlib import Path
import cv2, numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VIDEO = ROOT / "data" / "test_video.mov"
OUTPUT_DIR = ROOT / "output_clips"
ROI_FILE = ROOT / "seats_roi.json"
SEAT_IDS = ["S01", "S02", "S03", "S04", "S05"]
CLIP_SEC = 2.0
PAD = 0.15
MAX_WIDTH = 480

def ensure_gitignore():
    gp = ROOT / ".gitignore"
    patterns = ["output_clips/", "data/*.mov", "data/*.mp4", "seats_roi.json"]
    content = gp.read_text(encoding="utf-8") if gp.exists() else ""
    added = [p for p in patterns if p not in content]
    if added:
        with open(gp, "a", encoding="utf-8") as f:
            if content and not content.endswith("\n"): f.write("\n")
            for p in added: f.write(f"{p}\n")

def load_or_create_rois(vpath):
    if ROI_FILE.exists():
        try:
            d = json.loads(ROI_FILE.read_text(encoding="utf-8"))
            if isinstance(d, dict) and all(s in d for s in SEAT_IDS):
                print(f"Đã tải tọa độ ROI từ {ROI_FILE}")
                return {s: d[s] for s in SEAT_IDS}
        except Exception:
            pass

    cap = cv2.VideoCapture(str(vpath))
    ret, frame = cap.read()
    cap.release()
    if not ret or frame is None:
        print("LỖI: Không đọc được frame đầu tiên của video để chọn ROI!")
        sys.exit(1)

    print("=" * 60)
    print("HƯỚNG DẪN CHỌN VÙNG GHẾ NGỒI (ROI):")
    print("Cửa sổ video đầu tiên sẽ xuất hiện. Lần lượt kéo chuột khoanh vùng 5 ghế (S01 đến S05).")
    print("- Nhấn SPACE hoặc ENTER để chốt từng vùng chọn.")
    print("- Nhấn ESC hoặc q để hoàn tất việc chọn các ghế.")
    print("=" * 60)

    rois = {}
    h, w = frame.shape[:2]
    disp_frame = frame.copy()
    scale = 1.0
    if w > 1280:
        scale = 1280 / w
        disp_frame = cv2.resize(disp_frame, (1280, int(h * scale)))

    for sid in SEAT_IDS:
        print(f"Đang chọn ROI cho ghế [{sid}]... Kéo chuột trên cửa sổ hiển thị và nhấn ENTER/SPACE.")
        box = cv2.selectROI(f"Chon ROI cho {sid} (Nhan ENTER de chot)", disp_frame, fromCenter=False, showCrosshair=True)
        cv2.destroyAllWindows()
        if box == (0, 0, 0, 0):
            print(f"Cảnh báo: Không chọn vùng cho {sid}, dùng mặc định.")
            rois[sid] = [0, 0, 100, 100]
        else:
            x, y, bw, bh = box
            if scale != 1.0:
                x = int(x / scale)
                y = int(y / scale)
                bw = int(bw / scale)
                bh = int(bh / scale)
            rois[sid] = [x, y, x + bw, y + bh]

    ROI_FILE.write_text(json.dumps(rois, indent=2), encoding="utf-8")
    print(f"Đã lưu tọa độ ROI 5 ghế vào {ROI_FILE}")
    return rois


def crop_and_resize(frame, box):
    fh, fw = frame.shape[:2]
    x1, y1, x2, y2 = box
    pw = int((x2 - x1) * PAD)
    ph = int((y2 - y1) * PAD)
    cropped = frame[max(0, y1 - ph):min(fh, y2 + ph), max(0, x1 - pw):min(fw, x2 + pw)]
    
    if cropped.size == 0:
        return cropped

    ch, cw = cropped.shape[:2]
    if cw > MAX_WIDTH:
        nh = int(ch * (MAX_WIDTH / cw))
        cropped = cv2.resize(cropped, (MAX_WIDTH, nh), interpolation=cv2.INTER_AREA)
    return cropped

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", default=str(DEFAULT_VIDEO))
    parser.add_argument("--output", default=str(OUTPUT_DIR))
    args = parser.parse_args()

    vpath = Path(args.video)
    outdir = Path(args.output)
    if not vpath.exists():
        print(f"LỖI: Không tìm thấy video tại {vpath}")
        sys.exit(1)

    ensure_gitignore()
    outdir.mkdir(parents=True, exist_ok=True)
    rois = load_or_create_rois(vpath)

    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        print(f"LỖI: Không mở được video {vpath}")
        sys.exit(1)

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    print(f"Video: FPS={fps:.2f}, Frames={total_frames}", flush=True)

    frames_per_seg = int(round(CLIP_SEC * fps))
    manifest = []
    global_id = 1
    seg_idx = 0

    while True:
        seg_frames = []
        for _ in range(frames_per_seg):
            ret, f = cap.read()
            if not ret:
                break
            seg_frames.append(f)

        if not seg_frames:
            break

        actual_sec = seg_idx * CLIP_SEC
        t_file = f"{int(actual_sec // 60):02d}m{int(actual_sec % 60):02d}s"
        t_label = f"{int(actual_sec // 60):02d}:{actual_sec % 60:04.1f}"

        for sid in SEAT_IDS:
            box = rois[sid]
            fname = f"{global_id:03d}_{sid}_{t_file}.mp4"
            fpath = outdir / fname

            if fpath.exists():
                manifest.append({"id": f"{global_id:03d}", "file": f"clips/{fname}", "seat": sid, "time": t_label})
                global_id += 1
                continue

            sample = crop_and_resize(seg_frames[0], box)
            if sample.size == 0:
                global_id += 1
                continue
            ch, cw = sample.shape[:2]

            writer = cv2.VideoWriter(str(fpath), cv2.VideoWriter_fourcc(*"mp4v"), fps, (cw, ch))
            for f in seg_frames:
                c = crop_and_resize(f, box)
                if c.shape[0] != ch or c.shape[1] != cw:
                    c = cv2.resize(c, (cw, ch), interpolation=cv2.INTER_AREA)
                writer.write(c)
            writer.release()

            manifest.append({"id": f"{global_id:03d}", "file": f"clips/{fname}", "seat": sid, "time": t_label})
            global_id += 1

        print(f"Đã xử lý đoạn {seg_idx + 1} ({actual_sec:.1f}s) - tạo {len(SEAT_IDS)} clip", flush=True)
        seg_idx += 1
        if len(seg_frames) < frames_per_seg:
            break

    cap.release()

    mpath = outdir / "clips_manifest.csv"
    with open(mpath, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "file", "seat", "time"])
        writer.writeheader()
        writer.writerows(manifest)
    print(f"Hoàn tất! Tạo {len(manifest)} clip tại {outdir}", flush=True)

if __name__ == "__main__":
    try:
        main()
        print("SLICE SUCCESS", flush=True)
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
