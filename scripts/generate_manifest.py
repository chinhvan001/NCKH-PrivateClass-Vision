#!/usr/bin/env python
from pathlib import Path
import csv

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "output_clips"
MANIFEST_FILE = OUTPUT_DIR / "clips_manifest.csv"

def main():
    mp4_files = sorted(OUTPUT_DIR.glob("*.mp4"))
    manifest_rows = []

    for path in mp4_files:
        name = path.name  # e.g. 001_S01_00m00s.mp4
        parts = name.split("_")
        if len(parts) < 3:
            continue
        clip_id = parts[0]
        seat_id = parts[1]
        time_part = parts[2].replace(".mp4", "")  # e.g. 00m00s
        
        # parse mm and ss
        try:
            m_idx = time_part.index("m")
            s_idx = time_part.index("s")
            mm = time_part[:m_idx]
            ss = time_part[m_idx+1:s_idx]
            time_label = f"{int(mm):02d}:{int(ss):04.1f}"
        except Exception:
            time_label = "00:00.0"

        manifest_rows.append({
            "id": clip_id,
            "file": f"clips/{name}",
            "seat": seat_id,
            "time": time_label
        })

    # Sort by id and seat
    manifest_rows.sort(key=lambda x: (int(x["id"]), x["seat"]))

    with open(MANIFEST_FILE, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "file", "seat", "time"])
        writer.writeheader()
        writer.writerows(manifest_rows)

    print(f"Đã tạo {MANIFEST_FILE.name} với {len(manifest_rows)} bản ghi thành công!")

if __name__ == "__main__":
    main()
