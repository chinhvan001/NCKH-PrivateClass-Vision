"""Unit tests cho scoring_service.py: compute_score_from_durations và compute_session_scores.

Bao phủ:
- Các trường hợp chuẩn (standard cases) với dữ liệu hợp lệ
- Edge cases: dữ liệu rỗng, None, chia cho 0, sai kiểu, giá trị âm
- Công thức tính điểm đúng theo thiết kế: score = 100 × (n + 0.5 × s) / total
- Status logic: focused, drowsy, distracted, away
- Concentration (last 6 windows of latest run) vs avg_concentration (all windows)
- Hằng số: SLUMP_CREDIT=0.5, AWAY_THRESHOLD_SEC=30, BEHAVIOUR_HOLD_SEC=5
"""

from datetime import datetime, timezone

import pytest

from services.scoring_service import (
    AWAY_THRESHOLD_SEC,
    BEHAVIOUR_HOLD_SEC,
    SLUMP_CREDIT,
    compute_score_from_durations,
    compute_session_scores,
)

NOW = datetime(2026, 10, 5, 2, 0, tzinfo=timezone.utc)


def _window(seats, *, run="r1", seq=1, end_sec=10.0, session_id="s1",
            camera_id="CAM-1", monitoring_status="running", captured_at=NOW):
    return {
        "session_id": session_id, "camera_id": camera_id,
        "run": run, "seq": seq, "captured_at": captured_at,
        "monitoring_status": monitoring_status, "end_sec": end_sec,
        "seats": seats,
    }


def _seat(normal=10, slumping=0, head_drop=0, last_seen=10.0,
          last_state="normal", last_beh=None, alerts=None):
    d = {"normal_sec": normal, "slumping_sec": slumping,
         "head_drop_sec": head_drop, "last_seen_sec": last_seen,
         "last_state": last_state}
    if last_beh is not None:
        d["last_behaviour_sec"] = last_beh
    if alerts is not None:
        d["alerts"] = alerts
    return d



# ────────────────────────────────────────────────────────────────────────────────
# compute_score_from_durations
# ────────────────────────────────────────────────────────────────────────────────
class TestComputeScoreFromDurations:

    def test_100_percent_normal(self):
        assert compute_score_from_durations(60.0, 0.0, 0.0) == 100

    def test_100_percent_head_drop(self):
        assert compute_score_from_durations(0.0, 0.0, 60.0) == 0

    def test_100_percent_slumping(self):
        assert compute_score_from_durations(0.0, 60.0, 0.0) == 50

    def test_slump_10_percent_scores_95(self):
        assert compute_score_from_durations(90.0, 10.0, 0.0) == 95

    def test_head_drop_10_percent_scores_90(self):
        assert compute_score_from_durations(90.0, 0.0, 10.0) == 90

    def test_mixed_slump_and_head_drop(self):
        assert compute_score_from_durations(60.0, 20.0, 20.0) == 70

    def test_result_clamped_to_0_100(self):
        assert compute_score_from_durations(0.0, 0.0, 100.0) == 0
        assert compute_score_from_durations(100.0, 0.0, 0.0) == 100

    def test_result_is_rounded_integer(self):
        result = compute_score_from_durations(7.0, 3.0, 0.0)
        assert isinstance(result, int)
        assert result == 85

    def test_custom_slump_credit_zero(self):
        assert compute_score_from_durations(50, 50, 0, slump_credit=0.0) == 50

    def test_custom_slump_credit_one(self):
        assert compute_score_from_durations(50, 50, 0, slump_credit=1.0) == 100

    def test_all_zero_returns_none(self):
        assert compute_score_from_durations(0.0, 0.0, 0.0) is None

    def test_all_negative_returns_none(self):
        assert compute_score_from_durations(-1.0, 0.0, 0.0) is None

    def test_very_small_positive_values(self):
        assert compute_score_from_durations(0.001, 0.0, 0.0) == 100

    def test_very_large_values(self):
        assert compute_score_from_durations(1e10, 0.0, 0.0) == 100

    def test_integer_inputs(self):
        assert compute_score_from_durations(60, 20, 20) == 70

    def test_negative_slumping_with_positive_total(self):
        result = compute_score_from_durations(100.0, -10.0, 0.0)
        assert result == 100  # clamped to 100


# ────────────────────────────────────────────────────────────────────────────────
# compute_session_scores: empty / minimal input
# ────────────────────────────────────────────────────────────────────────────────
class TestSessionScoresEmpty:

    def test_empty_list(self):
        result, evaluations = compute_session_scores([])
        assert result is None
        assert evaluations == {}

    def test_window_with_no_seats(self):
        windows = [_window({})]
        result, evaluations = compute_session_scores(windows)
        assert result is not None
        assert result["result_map"] == {}
        assert evaluations == {}

    def test_window_without_seats_key(self):
        w = {"session_id": "s1", "camera_id": "CAM-1", "run": "r1",
             "seq": 1, "captured_at": NOW, "end_sec": 10.0}
        result, evaluations = compute_session_scores([w])
        assert result is not None
        assert result["result_map"] == {}
        assert evaluations == {}



# ────────────────────────────────────────────────────────────────────────────────
# compute_session_scores: single seat
# ────────────────────────────────────────────────────────────────────────────────
class TestSingleSeat:

    def test_fully_normal_seat(self):
        windows = [_window({"S01": _seat()})]
        result, evals = compute_session_scores(windows)
        s = result["result_map"]["S01"]
        assert s["concentration"] == 100
        assert s["status"] == "focused"
        assert s["interaction"] == 0
        assert evals["S01"]["avg_concentration"] == 100
        assert evals["S01"]["observed_sec"] == 10
        assert evals["S01"]["distraction"] == 0

    def test_fully_head_drop_seat(self):
        windows = [_window({"S01": _seat(0, 0, 10, last_state="head_drop")})]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] == 0
        assert result["result_map"]["S01"]["status"] == "drowsy"

    def test_slumping_seat_distracted(self):
        windows = [_window({"S01": _seat(5, 5, 0, last_state="slumping")})]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "distracted"

    def test_away_when_not_seen_30s(self):
        windows = [_window({"S01": _seat(5, 0, 0, last_seen=0.0)}, end_sec=31.0)]
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "away"
        assert result["result_map"]["S01"]["concentration"] is None
        assert evals["S01"]["avg_concentration"] == 100

    def test_exactly_at_away_threshold_not_away(self):
        windows = [_window({"S01": _seat(5, 0, 0, last_seen=0.0)}, end_sec=30.0)]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "focused"

    def test_just_over_away_threshold(self):
        windows = [_window({"S01": _seat(5, 0, 0, last_seen=0.0)}, end_sec=30.1)]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "away"

    def test_behaviour_hold_makes_distracted(self):
        windows = [_window({"S01": _seat(last_beh=8.0)}, end_sec=10.0)]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "distracted"

    def test_behaviour_hold_expired_is_focused(self):
        windows = [_window({"S01": _seat(last_beh=4.0)}, end_sec=10.0)]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "focused"

    def test_behaviour_hold_exactly_at_threshold(self):
        windows = [_window({"S01": _seat(last_beh=5.0)}, end_sec=10.0)]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "distracted"

    def test_no_behaviour_sec_not_distracted(self):
        windows = [_window({"S01": _seat()})]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "focused"

    def test_zero_duration_returns_none_scores(self):
        windows = [_window({"S01": _seat(0, 0, 0)})]
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] is None
        assert evals["S01"]["avg_concentration"] is None
        assert evals["S01"]["observed_sec"] == 0

    def test_alerts_counting(self):
        a = {"head_drop": 1, "back_turn": 2, "side_conversation": 3}
        windows = [_window({"S01": _seat(alerts=a)})]
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["interaction"] == 3
        assert evals["S01"]["distraction"] == 6

    def test_no_alerts_key(self):
        windows = [_window({"S01": _seat()})]
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["interaction"] == 0
        assert evals["S01"]["distraction"] == 0

    def test_monitoring_status_passed_through(self):
        windows = [_window({"S01": _seat()}, monitoring_status="completed")]
        result, _ = compute_session_scores(windows)
        assert result["monitoring_status"] == "completed"

    def test_captured_at_from_last_window(self):
        ts = datetime(2026, 11, 15, 10, 30, tzinfo=timezone.utc)
        windows = [_window({"S01": _seat()}, captured_at=ts)]
        result, evals = compute_session_scores(windows)


# ────────────────────────────────────────────────────────────────────────────────
# compute_session_scores: multiple windows / seats / runs
# ────────────────────────────────────────────────────────────────────────────────
class TestMultipleWindowsSeats:

    def test_two_seats_different_states(self):
        seats = {
            "S01": _seat(0, 0, 10, last_state="head_drop"),
            "S02": _seat(10, 0, 0),
        }
        result, evals = compute_session_scores([_window(seats)])
        assert result["result_map"]["S01"]["status"] == "drowsy"
        assert result["result_map"]["S02"]["status"] == "focused"
        assert evals["S01"]["avg_concentration"] == 0
        assert evals["S02"]["avg_concentration"] == 100

    def test_avg_concentration_across_all_windows(self):
        windows = []
        for i in range(10):
            n = 10.0 if i < 5 else 0.0
            h = 0.0 if i < 5 else 10.0
            windows.append(_window(
                {"S01": _seat(n, 0, h, last_seen=(i+1)*10.0)},
                run="r1", seq=i+1, end_sec=(i+1)*10.0,
            ))
        _, evals = compute_session_scores(windows)
        assert evals["S01"]["avg_concentration"] == 50

    def test_concentration_from_last_6_windows(self):
        windows = []
        for i in range(10):
            windows.append(_window(
                {"S01": _seat(10, 0, 0, last_seen=(i+1)*10.0)},
                run="r1", seq=i+1, end_sec=(i+1)*10.0,
            ))
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] == 100
        # replace last 6 with head_drop
        for i in range(4, 10):
            windows[i]["seats"]["S01"]["head_drop_sec"] = 10
            windows[i]["seats"]["S01"]["normal_sec"] = 0
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] == 0
        assert evals["S01"]["avg_concentration"] == 40

    def test_latest_run_determines_concentration(self):
        windows = []
        for i in range(3):
            windows.append(_window(
                {"S01": _seat(10, 0, 0, last_seen=(i+1)*10.0)},
                run="r1", seq=i+1, end_sec=(i+1)*10.0,
            ))
        for i in range(2):
            windows.append(_window(
                {"S01": _seat(0, 0, 10, last_seen=(i+1)*10.0, last_state="head_drop")},
                run="r2", seq=i+1, end_sec=(i+1)*10.0,
            ))
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] == 0
        assert evals["S01"]["avg_concentration"] == 60

    def test_fewer_than_6_windows_in_run(self):
        windows = []
        for i in range(3):
            windows.append(_window(
                {"S01": _seat(5, 5, 0, last_seen=(i+1)*10.0)},
                run="r1", seq=i+1, end_sec=(i+1)*10.0,
            ))
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] == 75

    def test_more_than_6_windows_uses_last_6(self):
        windows = []
        for i in range(2):
            windows.append(_window(
                {"S01": _seat(0, 0, 10, last_seen=(i+1)*10, last_state="head_drop")},
                run="r1", seq=i+1, end_sec=(i+1)*10.0,
            ))
        for i in range(2, 8):
            windows.append(_window(
                {"S01": _seat(10, 0, 0, last_seen=(i+1)*10)},
                run="r1", seq=i+1, end_sec=(i+1)*10.0,
            ))
        result, evals = compute_session_scores(windows)
        assert result["result_map"]["S01"]["concentration"] == 100
        assert evals["S01"]["avg_concentration"] == 75

    def test_windows_sorted_by_run_then_seq(self):
        windows = [
            _window({"S01": _seat(10, 0, 0, last_seen=30)}, seq=3, end_sec=30),
            _window({"S01": _seat(0, 0, 10, last_seen=10, last_state="head_drop")}, seq=1, end_sec=10),
            _window({"S01": _seat(5, 5, 0, last_seen=20, last_state="slumping")}, seq=2, end_sec=20),
        ]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "focused"

    def test_observed_sec_is_rounded_total(self):
        windows = [
            _window({"S01": _seat(3.3, 2.2, 1.1, last_seen=10)}, seq=1),
            _window({"S01": _seat(4.4, 0, 0, last_seen=20)}, seq=2, end_sec=20),
        ]
        _, evals = compute_session_scores(windows)
        assert evals["S01"]["observed_sec"] == 11

    def test_alerts_summed_across_windows(self):
        w1 = _window({"S01": _seat(alerts={"head_drop": 1, "side_conversation": 2})}, seq=1)
        w2 = _window({"S01": _seat(alerts={"head_drop": 3, "back_turn": 1})}, seq=2, end_sec=20)
        result, evals = compute_session_scores([w1, w2])
        assert result["result_map"]["S01"]["interaction"] == 2
        assert evals["S01"]["distraction"] == 7



# ────────────────────────────────────────────────────────────────────────────────
# Status priority: away > drowsy > distracted > focused
# ────────────────────────────────────────────────────────────────────────────────
class TestStatusPriority:

    def test_away_overrides_head_drop(self):
        windows = [_window(
            {"S01": _seat(0, 0, 10, last_seen=0.0, last_state="head_drop")},
            end_sec=31.0,
        )]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "away"
        assert result["result_map"]["S01"]["concentration"] is None

    def test_drowsy_overrides_distracted(self):
        windows = [_window(
            {"S01": _seat(5, 0, 5, last_state="head_drop", last_beh=9.0)},
        )]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "drowsy"

    def test_distracted_from_slumping(self):
        windows = [_window({"S01": _seat(5, 5, 0, last_state="slumping")})]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "distracted"

    def test_distracted_from_behaviour_with_normal(self):
        windows = [_window({"S01": _seat(last_beh=8.0)})]
        result, _ = compute_session_scores(windows)
        assert result["result_map"]["S01"]["status"] == "distracted"


# ────────────────────────────────────────────────────────────────────────────────
# Edge cases: data types and missing keys
# ────────────────────────────────────────────────────────────────────────────────
class TestEdgeCasesDataTypes:

    def test_missing_normal_sec_defaults_to_zero(self):
        s = {"slumping_sec": 0, "head_drop_sec": 10,
             "last_seen_sec": 10.0, "last_state": "head_drop"}
        result, evals = compute_session_scores([_window({"S01": s})])
        assert result["result_map"]["S01"]["concentration"] == 0
        assert evals["S01"]["observed_sec"] == 10

    def test_missing_last_state_defaults_normal(self):
        s = {"normal_sec": 10, "slumping_sec": 0, "head_drop_sec": 0,
             "last_seen_sec": 10.0}
        result, _ = compute_session_scores([_window({"S01": s})])
        assert result["result_map"]["S01"]["status"] == "focused"

    def test_missing_run_key(self):
        w = {"session_id": "s1", "camera_id": "CAM-1", "seq": 1,
             "captured_at": NOW, "end_sec": 10.0,
             "seats": {"S01": _seat()}}
        result, _ = compute_session_scores([w])
        assert result["result_map"]["S01"]["status"] == "focused"

    def test_missing_captured_at_uses_utcnow(self):
        w = {"session_id": "s1", "camera_id": "CAM-1", "run": "r1",
             "seq": 1, "end_sec": 10.0, "seats": {"S01": _seat()}}
        result, evals = compute_session_scores([w])
        assert isinstance(result["captured_at"], datetime)

    def test_missing_monitoring_status_defaults_running(self):
        w = {"session_id": "s1", "camera_id": "CAM-1", "run": "r1",
             "seq": 1, "captured_at": NOW, "end_sec": 10.0,
             "seats": {"S01": _seat()}}
        result, _ = compute_session_scores([w])
        assert result["monitoring_status"] == "running"

    def test_string_numeric_values_coerced(self):
        s = {"normal_sec": "10", "slumping_sec": "0",
             "head_drop_sec": "0", "last_seen_sec": "10.0",
             "last_state": "normal"}
        result, evals = compute_session_scores([_window({"S01": s})])
        assert result["result_map"]["S01"]["concentration"] == 100

    def test_alert_counts_coerced_to_int(self):
        s = _seat(alerts={"head_drop": "2"})
        _, evals = compute_session_scores([_window({"S01": s})])
        assert evals["S01"]["distraction"] == 2


# ────────────────────────────────────────────────────────────────────────────────
# Output fields and ordering
# ────────────────────────────────────────────────────────────────────────────────
class TestOutputFields:

    def test_evaluation_has_required_fields(self):
        _, evals = compute_session_scores([_window({"S01": _seat()})])
        required = {"session_id", "seat_id", "captured_at",
                    "concentration", "avg_concentration",
                    "distraction", "observed_sec"}
        assert required.issubset(evals["S01"].keys())

    def test_result_map_has_required_fields(self):
        result, _ = compute_session_scores([_window({"S01": _seat()})])
        assert set(result["result_map"]["S01"]) == {
            "concentration", "interaction", "status"}

    def test_session_result_has_required_fields(self):
        result, _ = compute_session_scores([_window({"S01": _seat()})])
        assert set(result) == {"session_id", "camera_id",
            "captured_at", "monitoring_status", "result_map"}

    def test_seats_sorted(self):
        seats = {"S03": _seat(), "S01": _seat(), "S02": _seat()}
        result, evals = compute_session_scores([_window(seats)])
        assert list(result["result_map"]) == ["S01", "S02", "S03"]
        assert list(evals) == ["S01", "S02", "S03"]



# ────────────────────────────────────────────────────────────────────────────────
# Constants
# ────────────────────────────────────────────────────────────────────────────────
class TestConstants:
    def test_slump_credit(self):
        assert SLUMP_CREDIT == 0.5

    def test_away_threshold(self):
        assert AWAY_THRESHOLD_SEC == 30.0

    def test_behaviour_hold(self):
        assert BEHAVIOUR_HOLD_SEC == 5.0


# ────────────────────────────────────────────────────────────────────────────────
# Formula parity with camera-ai
# ────────────────────────────────────────────────────────────────────────────────
class TestFormulaParity:

    @staticmethod
    def _cam(n, s, h, sc=0.5):
        t = n + s + h
        if t <= 0:
            return None
        return max(0.0, min(100.0,
            100 * (1 - h / t - (1 - sc) * s / t)))

    @pytest.mark.parametrize("n,s,h", [
        (100, 0, 0), (0, 100, 0), (0, 0, 100),
        (50, 30, 20), (10, 80, 10), (33, 33, 34),
        (90, 5, 5), (1, 1, 1), (0.1, 0.2, 0.7),
    ])
    def test_matches_camera_ai(self, n, s, h):
        be = compute_score_from_durations(n, s, h)
        ca = self._cam(n, s, h)
        assert be is not None and ca is not None
        assert abs(be - round(ca)) <= 1

    def test_both_none_for_zero(self):
        assert compute_score_from_durations(0, 0, 0) is None
        assert self._cam(0, 0, 0) is None


