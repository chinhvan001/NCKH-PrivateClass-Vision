# Tests

Run `python -m pytest tests -q` from `camera-ai/`. Every test is headless: no webcam, GPU, network, model weights or Firebase credentials. Videos are generated on the fly (`conftest.py::synthetic_video`), and a deterministic provider replays poses instead of running a model, so results repeat exactly. Model accuracy is measured separately on local data, with `tools/calibrate_pose.py` and `tools/cut_action_clips.py`.

| Area | Files |
| --- | --- |
| Capture | `test_camera_capture.py`, `test_capture_worker.py`, `test_frame_buffer.py` |
| Detection output | `test_pose_detector.py`, `test_person_detector.py` |
| Seats | `test_seat_grid.py`, `test_seat_tracker.py`, `test_class_layout.py` |
| Posture and scores | `test_posture.py`, `test_posture_monitor.py`, `test_hand_activity.py`, `test_classify_posture_state_hand_activity.py`, `test_engagement_score.py`, `test_rolling_engagement.py` |
| Alerts | `test_side_conversation.py`, `test_back_turn.py`, `test_alert_event.py`, `test_alert_manager.py` |
| Pipeline | `test_end_to_end_pipeline.py`: video, capture, replayed poses, seats, posture, scores, anonymized records and alerts |
| Edge node | `test_edge_runtime.py` (session lifecycle, camera loss, heartbeat, results, windows), `test_main.py`, `test_local_config.py`, `test_local_store.py` |
| Privacy | `test_privacy_guards.py` (no frame writes or face detection in `src/`, frames wiped after inference, credentials redacted), `test_privacy_anonymize.py`, `test_session_output.py`, `test_session_window.py`, `test_engagement_export.py` |
| Tools | `test_demo_camera_ai.py`, `test_clip_accuracy_test.py`, `test_generate_synthetic_classroom.py`, `test_person_detection_evaluation.py` |

`web-admin/backend/tests` reuses `test_local_config.py::valid_settings` and `camera_config`, and `test_end_to_end_pipeline.py::_person`. It runs the web backend against a real `EdgeRuntime` in `web-admin/backend/tests/test_edge_contract.py`.
