#!/usr/bin/env python
"""Đánh giá điểm tập trung thực tế từ danh_gia_clip.csv qua scoring_service.

Đọc 120 bản ghi, ánh xạ nhãn hành vi sang normal/slumping/head_drop durations,
tính Engagement Score cho cả predicted và hanh_dong_thuc_te, in bảng tổng hợp gồm:
  1. Điểm tập trung trung bình theo ghế (seat) và toàn lớp
  2. Độ lệch điểm (MAE) giữa AI dự đoán và thực tế
  3. Ma trận nhầm lẫn (Confusion Matrix) và Accuracy
"""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

# ── Thiết lập sys.path giống conftest.py ─────────────────────────────────────
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "camera-ai")]

from services.scoring_service import compute_score_from_durations  # noqa: E402

# ── Hằng số ──────────────────────────────────────────────────────────────────
CLIP_DURATION_SEC = 2.0  # mỗi clip ~ 2 giây (theo seconds_per_clip trong metadata)

# Ánh xạ nhãn hành vi → (normal_sec, slumping_sec, head_drop_sec) cho 1 clip.
LABEL_TO_DURATIONS: dict[str, tuple[float, float, float]] = {
    "binh_thuong":    (CLIP_DURATION_SEC, 0.0, 0.0),
    "cui_dau_viet":   (0.0, CLIP_DURATION_SEC, 0.0),
    "cui_dau":        (0.0, 0.0, CLIP_DURATION_SEC),
    "quay_dau":       (0.0, 0.0, CLIP_DURATION_SEC),
    "quay_lung":      (0.0, 0.0, CLIP_DURATION_SEC),
    "nghieng_nguoi":  (0.0, 0.0, CLIP_DURATION_SEC),
    "khac":           (0.0, 0.0, CLIP_DURATION_SEC),
}


def _durations(label: str) -> tuple[float, float, float]:
    return LABEL_TO_DURATIONS.get(label, (0.0, 0.0, CLIP_DURATION_SEC))


def main() -> None:
    csv_path = ROOT / "backend" / "tests" / "fixtures" / "danh_gia_clip.csv"
    if not csv_path.exists():
        print(f"ERROR: Không tìm thấy file CSV: {csv_path}")
        sys.exit(1)

    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    print(f"Đã đọc {len(rows)} bản ghi từ {csv_path.name}\n")

    seat_data: dict[str, dict] = defaultdict(lambda: {
        "pred_n": 0.0, "pred_s": 0.0, "pred_h": 0.0,
        "actual_n": 0.0, "actual_s": 0.0, "actual_h": 0.0,
        "scores_pred": [], "scores_actual": [], "count": 0,
    })
    confusion: Counter = Counter()
    all_labels_seen: set[str] = set()

    for row in rows:
        seat = row["seat"]
        predicted = row["predicted"].strip()
        actual = row["hanh_dong_thuc_te"].strip()
        pn, ps, ph = _durations(predicted)
        an, as_, ah = _durations(actual)
        d = seat_data[seat]
        d["pred_n"] += pn;  d["pred_s"] += ps;  d["pred_h"] += ph
        d["actual_n"] += an; d["actual_s"] += as_; d["actual_h"] += ah
        d["count"] += 1
        d["scores_pred"].append(compute_score_from_durations(pn, ps, ph))
        d["scores_actual"].append(compute_score_from_durations(an, as_, ah))
        confusion[(predicted, actual)] += 1
        all_labels_seen.update([predicted, actual])

    _print_seat_table(seat_data)
    _print_confusion(confusion, all_labels_seen)
    _print_top_misclassified(confusion)
    print("\nHoàn thành đánh giá.\n")


# ── Bảng điểm theo ghế ──────────────────────────────────────────────────────
def _print_seat_table(seat_data: dict[str, dict]) -> None:
    SEP = "═" * 96
    print(SEP)
    print(f"{'':>4}  {'Ghế':<6}  {'N':>4}  {'Predicted':>10}  "
          f"{'Actual':>10}  {'Δ(MAE)':>10}  {'Chi tiết'}")
    print("─" * 96)

    tp_n = tp_s = tp_h = ta_n = ta_s = ta_h = 0.0
    all_deltas: list[float] = []
    total_count = 0

    for seat in sorted(seat_data):
        d = seat_data[seat]
        sp = compute_score_from_durations(d["pred_n"], d["pred_s"], d["pred_h"])
        sa = compute_score_from_durations(d["actual_n"], d["actual_s"], d["actual_h"])
        deltas = [abs(p - a) for p, a in zip(d["scores_pred"], d["scores_actual"])
                  if p is not None and a is not None]
        mae = sum(deltas) / len(deltas) if deltas else 0.0
        all_deltas.extend(deltas)
        tp_n += d["pred_n"]; tp_s += d["pred_s"]; tp_h += d["pred_h"]
        ta_n += d["actual_n"]; ta_s += d["actual_s"]; ta_h += d["actual_h"]
        total_count += d["count"]
        detail = (f"pred(n={d['pred_n']:.0f}s s={d['pred_s']:.0f}s h={d['pred_h']:.0f}s) "
                  f"actual(n={d['actual_n']:.0f}s s={d['actual_s']:.0f}s h={d['actual_h']:.0f}s)")
        print(f"{'':>4}  {seat:<6}  {d['count']:>4}  "
              f"{_fmt(sp):>10}  {_fmt(sa):>10}  {mae:>10.2f}  {detail}")

    print("─" * 96)
    cp = compute_score_from_durations(tp_n, tp_s, tp_h)
    ca = compute_score_from_durations(ta_n, ta_s, ta_h)
    cm = sum(all_deltas) / len(all_deltas) if all_deltas else 0.0
    print(f"{'':>4}  {'TOTAL':<6}  {total_count:>4}  "
          f"{_fmt(cp):>10}  {_fmt(ca):>10}  {cm:>10.2f}  "
          f"(toàn lớp, {len(seat_data)} ghế)")
    print("═" * 96)


def _fmt(v: int | None) -> str:
    return str(v) if v is not None else "N/A"


# ── Ma trận nhầm lẫn ────────────────────────────────────────────────────────
def _print_confusion(confusion: Counter, all_labels: set[str]) -> None:
    labels = sorted(all_labels)
    total = sum(confusion.values())
    correct = sum(confusion[(l, l)] for l in labels)
    accuracy = correct / total if total else 0.0

    print(f"\n{'MA TRẬN NHẦM LẪN (Predicted \\ Actual)':^96}")
    print("─" * 96)
    header = f"{'Pred↓ Act→':>18}" + "".join(f"{l[:13]:>14}" for l in labels) + f"{'TỔNG':>10}"
    print(header)
    print("─" * 96)

    for pred in labels:
        counts = [confusion[(pred, act)] for act in labels]
        line = f"{pred[:18]:>18}" + "".join(f"{c:>14}" for c in counts) + f"{sum(counts):>10}"
        print(line)

    print("─" * 96)
    col_tots = [sum(confusion[(p, a)] for p in labels) for a in labels]
    print(f"{'TỔNG':>18}" + "".join(f"{t:>14}" for t in col_tots) + f"{total:>10}")
    print("═" * 96)
    print(f"\n  Accuracy: {correct}/{total} = {accuracy:.2%}")


# ── Top cặp hành vi gây lệch ────────────────────────────────────────────────
def _print_top_misclassified(confusion: Counter) -> None:
    print(f"\n{'TOP CẶP HÀNH VI GÂY LỆCH ĐIỂM NHIỀU NHẤT':^96}")
    print("─" * 96)
    mis: list[tuple[str, str, int, float]] = []
    for (pred, act), count in confusion.items():
        if pred != act:
            sp = compute_score_from_durations(*_durations(pred))
            sa = compute_score_from_durations(*_durations(act))
            if sp is not None and sa is not None:
                mis.append((pred, act, count, abs(sp - sa) * count))
    mis.sort(key=lambda x: x[3], reverse=True)

    print(f"  {'Predicted':<16} {'Actual':<16} {'Lần':>6} {'Δ/clip':>8} {'Tổng Δ':>10}")
    print("  " + "─" * 60)
    for pred, act, count, impact in mis[:10]:
        sp = compute_score_from_durations(*_durations(pred))
        sa = compute_score_from_durations(*_durations(act))
        delta = abs(sp - sa) if sp is not None and sa is not None else 0
        print(f"  {pred:<16} {act:<16} {count:>6} {delta:>8} {impact:>10.0f}")
    print("═" * 96)


if __name__ == "__main__":
    main()
