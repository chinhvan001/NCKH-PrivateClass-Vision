"""Trang test do chinh xac (tools/clip_accuracy_test.py): tinh %, chan duong dan, Range video."""

import pytest

from tools.clip_accuracy_test import CLIP_NAME, byte_range, summarise


def test_summary_counts_accuracy_and_per_label_hits():
    rows = [
        {"truth": "quay_dau", "predicted": "quay_dau"},
        {"truth": "quay_dau", "predicted": "binh_thuong"},
        {"truth": "binh_thuong", "predicted": "binh_thuong"},
        {"truth": "cui_dau_viet", "predicted": "binh_thuong"},
    ]
    result = summarise(rows)
    assert (result["correct"], result["total"], result["accuracy"]) == (2, 4, 0.5)
    assert result["per_label"]["binh_thuong"] == {"actual": 1, "predicted": 3, "correct": 1}
    assert result["per_label"]["cui_dau_viet"] == {"actual": 1, "predicted": 0, "correct": 0}


@pytest.mark.parametrize("name", ["001_S02_00m00s.mp4", "a-b.mp4"])
def test_clip_names_inside_the_clip_folder_are_served(name):
    assert CLIP_NAME.fullmatch(name)


@pytest.mark.parametrize("name", ["../lop.mov", "..%2F.mp4", "x/../../y.mp4", "a..mp4", "index.html", "a.mp4/"])
def test_paths_outside_the_clip_folder_are_refused(name):
    assert not CLIP_NAME.fullmatch(name)


def test_range_is_clamped_to_the_file():
    assert byte_range(None, 100) is None
    assert byte_range("bytes=0-", 100) == (0, 99)
    assert byte_range("bytes=10-19", 100) == (10, 19)
    assert byte_range("bytes=90-500", 100) == (90, 99)
    with pytest.raises(ValueError):
        byte_range("bytes=100-", 100)
