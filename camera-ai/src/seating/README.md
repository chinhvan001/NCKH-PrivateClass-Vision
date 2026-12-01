# Module `seating/`

Assigns each pose skeleton to a seat by its position in the frame, never by identity. A `seat_id` names a place in the room (`S01`, `S02`, ...), not a student.

| File | Content |
| --- | --- |
| `seat_grid.py` | `Seat` (centre and optional rectangle) and `SeatGrid`, the seats of one camera mount |
| `seat_tracker.py` | `SeatTracker`: assigns people to seats frame after frame and keeps each `seat_id` stable |

## Where the seats come from

- Edge node: the rectangles an admin draws on the web admin's camera page, handed over with each session (`config/class_layout.py`, see `config/README.md`). A person counts for a seat only when their shoulder midpoint is inside that seat's rectangle. `SeatGrid.fit_to` scales the rectangles when the stream's resolution differs from the snapshot's.
- Demo (`tools/demo_camera_ai.py --seats`): a JSON file of seat centres, loaded with `SeatGrid.from_json_file`:

```json
{"seats": [{"seat_id": "A1", "center_x": 120, "center_y": 340}, {"seat_id": "A2", "center_x": 260, "center_y": 340}]}
```

A grid belongs to one camera mount: redraw the seats whenever the camera moves.

## Tracking

A person's position is the midpoint of their shoulders, or the one shoulder still visible. Shoulders move less than the head when a student leans or drops their head. `SeatTracker.update(people)` runs once per frame:

- Continuity: a person within `continuity_threshold` pixels of where a tracked seat's occupant was last seen keeps that seat, so keypoint jitter cannot make a seated student jump between two neighbouring seats. Anyone else goes to the nearest seat whose rectangle contains them. `max_distance` drops people far from every seat, such as a teacher walking past.
- Two people on one seat: the one closer to the seat's centre keeps it.
- Occlusion: a seat where nobody is seen stays tracked for `max_missing_frames` consecutive frames. `current_assignments` includes such seats. `fresh_assignments`, which `EngagementEngine` uses, has only the seats seen in the last frame, so an old pose is never scored again as if the student sat perfectly still.

`continuity_threshold` (40 px by default) must be larger than the keypoint jitter and smaller than half the distance between two neighbouring seats.

Tests: `tests/test_seat_grid.py` and `tests/test_seat_tracker.py`, which includes 30 students over 10 jittery frames.
