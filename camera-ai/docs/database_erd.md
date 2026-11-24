# Database ERD

The data model of PrivateClass Vision (EduTrack) as the code reads and writes it on 2026-11-24: the Firestore
database of project `private-class-vision`, and the JSON files the camera AI and the web admin exchange in
`edge-data/` on the school machine. Counts and findings come from a read-only check of the live database on
2026-11-24 (no values were read out, only counts, field names and types).

Firestore has no joins or foreign keys: `FK` below marks a field that holds another document's ID, and nothing
enforces it. Document IDs: `admins`, `teachers` and `parents` use the person's Firebase Auth uid (the apps look
accounts up by uid); `cameras` and `seat_regions` use the camera name; `session_results` and each student's
`reports` use the session ID; the rest use auto IDs.

## Firestore

```mermaid
erDiagram
    admins {
        string id PK "Firebase Auth uid"
        string email
        string name
        string phone_number
        string school
        bool is_active
        timestamp create_date
    }
    teachers {
        string id PK "Firebase Auth uid, app sign-in"
        string uid "same as id"
        string name
        string email
        string phone_number
        string subject
        bool is_active
        string auth_status "pending until first sign-in"
        timestamp create_date
    }
    parents {
        string id PK "Firebase Auth uid, app sign-in"
        string name
        string email "one record per email"
        string phone_number
        string birthday
        string status "Hoat dong or Da khoa"
        bool is_active
        timestamp created_at
    }
    students2 {
        string id PK "auto id"
        string full_name
        string birthday "YYYY-MM-DD or timestamp"
        string gender "Nam or Nu"
        string status "Dang hoc, Tam nghi, Da thoi hoc"
        bool is_active "or paused for Tam nghi"
        string parent_id FK "parents, app finds children by it"
        string parent_email
        string parent_name
        string parent_phonenumber
        string e-mail "student email"
        timestamp created_at
    }
    student_reports {
        string id PK "session id, students2/{id}/reports"
        string session_id FK
        string class_id FK
        int avg_concentration "0-100"
        string level "good, stable, attention"
        int observed_min
        map alerts "count per alert type"
        bool partial "interrupted session"
        timestamp created_at
    }
    student_notes {
        string id PK "older notes, students2/{id}/student_note"
        string content
        string session_id FK
        string created_by FK "teachers"
        timestamp created_at
    }
    classes2 {
        string id PK "auto id"
        string class_name
        string school_year
        string teacher_id FK "homeroom teacher"
        string camera_id FK "cameras"
        string room
        int row_count "1-50"
        int column_count "1-50"
        map seat_map "S01...: seat_id, row, column, student_id, status"
        string status
        timestamp created_at
    }
    class_members {
        string id PK "auto id"
        string student_id FK
        string class_id FK
        string status "active"
        timestamp assigned_at
    }
    cameras {
        string id PK "camera name"
        string camera_name
        string room_name
        string ip_address
        string rtsp_port
        string angle_type "frontal or top_down"
        string updated_by FK "admins"
        timestamp updated_at
    }
    seat_regions {
        string id PK "camera name"
        string class_id FK
        int image_width
        int image_height
        map seats "S01...: x1, y1, x2, y2 in pixels"
        timestamp updated_at
    }
    sessions {
        string id PK "auto id"
        string class_id FK
        string teacher_id FK
        string camera_id FK "set when monitoring starts"
        string subject
        string session_date "YYYY-MM-DD, older ones timestamp"
        string session_type "morning or afternoon"
        int period "1-5"
        string start_time "HH:MM"
        string end_time "HH:MM"
        string room
        string status "scheduled, running, paused, completed, cancelled"
        map monitored_students "S01...: student_id, row, column, is_present, is_attention, attention_score, note"
        float class_attention_score "mean of present students"
        int present_student "set when the teacher app saves attendance"
        timestamp started_at
        timestamp ended_at
        timestamp reports_at "report job done"
        int report_count
        string note
    }
    session_seats {
        string id PK "seat id, sessions/{id}/monitored_students"
        string student_id FK
        int row
        int column
    }
    session_results {
        string id PK "session id"
        string class_id FK
        string monitoring_status "completed or incomplete"
        map result_map "seat: student_id, status"
        timestamp captured_at
    }

    teachers ||--o{ classes2 : "homeroom"
    teachers ||--o{ sessions : "teaches"
    classes2 ||--o{ sessions : "lessons"
    classes2 ||--o{ class_members : "roster"
    students2 ||--o{ class_members : "member of"
    classes2 }o--o{ students2 : "seat_map"
    cameras |o--o{ classes2 : "films"
    cameras ||--o| seat_regions : "seat boxes"
    classes2 ||--o| seat_regions : "drawn for"
    cameras |o--o{ sessions : "monitors"
    sessions ||--o{ session_seats : "roster frozen at start"
    students2 ||--o{ session_seats : "seated"
    sessions }o--o{ students2 : "monitored_students map"
    sessions ||--o| session_results : "attendance for the app"
    parents |o--o{ students2 : "parent_id"
    students2 ||--o{ student_reports : "one per lesson"
    sessions ||--o{ student_reports : "reported in"
    students2 ||--o{ student_notes : "older notes"
```

Who writes what:

| Collection | Live documents | Written by | Read by |
| --- | --- | --- | --- |
| `admins` | 2 | Firebase console | web admin (sign-in) |
| `teachers` | 32 | web admin | web admin, teacher app |
| `parents` | 4 | web admin (parent page, student form, import) | parent app |
| `students2` | 100 | web admin | web admin, both apps |
| `students2/*/reports` | 0 | report job (`jobs/parent_reports.py`) | nobody yet |
| `students2/*/student_note` | 1 | web admin (older notes) | web admin |
| `classes2` | 5 | web admin, teacher app (seat map) | web admin, both apps |
| `class_members` | 4 | web admin | web admin |
| `cameras` | 2 | web admin | web admin, camera AI (through the web) |
| `seat_regions` | 1 | web admin | web admin (copied to the camera AI at start) |
| `sessions` | 48 | web admin; teacher app (attendance, notes); report job | web admin, both apps |
| `sessions/*/monitored_students` | some | web admin at start, report job | web admin, report job |
| `session_results` | 1 (old format) | report job | teacher app (attendance screen) |
| `edge_nodes`, `session_evaluations` | 4, 15 | camera AI before 2026-11-04 | nobody (leftovers) |

## Camera AI files (`edge-data/`, not in Firestore)

The camera AI and the web admin run on the same machine and exchange JSON files instead of Firestore documents
(quota, and the camera password stays off the cloud). The report job turns these files into the Firestore
fields above.

```mermaid
erDiagram
    edge_camera {
        string id PK "cameras/{camera}.json"
        string angle_type
        string source "RTSP URL with password"
    }
    camera_session {
        string id PK "camera_sessions/{camera}.json"
        string session_id FK "sessions"
        string status
        string class_id FK "classes2"
        int row_count
        int column_count
        map seat_regions "copied at start"
    }
    heartbeat {
        string id PK "edge_nodes/{camera}.json"
        bool online
        string status
        string session_id FK
        float fps
        bool camera_ok
        timestamp updated_at
    }
    session_files {
        string id PK "sessions/{session}/"
        file result_json "every 10 s: status and concentration per seat"
        file evaluations_json "per seat: avg_concentration, observed_sec"
        file windows_jsonl "10 s windows: seconds per posture"
        file alerts_jsonl "head_drop, back_turn, side_conversation"
        file handled_alerts_json "written by the web admin"
    }
    edge_camera ||--o| camera_session : "current lesson"
    edge_camera ||--o| heartbeat : "edge node status"
    camera_session ||--o| session_files : "writes"
```

## What is missing

### Data to fix (live database, 2026-11-24)

1. **Parent links.** 83 of 100 students have a `parent_id` that matches no `parents` document, 13 have none, and
   none has `parent_email`. Only 4 students appear in a parent's app. Enter each student's parent email (student
   form or Excel import): the web admin then creates `parents/{uid}` and sets `parent_id`.
2. **App sign-in.** 22 of 32 teachers cannot sign in to the teacher app (19 have no Firebase Auth account, 3 are
   stored under an ID that is not their uid), and 1 parent is in the same state. Run
   `cd backend; python -m jobs.link_accounts`, check the list, then add `--apply`.
3. **Parent reports never generated.** 1 of 48 lessons is `completed` and it has no `reports_at`;
   `students2/*/reports` is empty. Schedule `python -m jobs.parent_reports` every 10 minutes (Task Scheduler) on
   the machine that runs the camera AI.
4. **Lessons that never took place.** 39 lessons are in the past and still `scheduled` (never started, no
   attendance). The apps no longer count them; decide whether to cancel them.
5. **Mixed formats.** 33 lessons store `session_date`, `start_time` and `end_time` as timestamps, 10 students
   store `birthday` as text while 90 use timestamps, 1 parent uses `e-mail`, 2 lessons keep `day_of_week`, and
   one camera name has trailing spaces. `python -m jobs.migrate_schema` lists 37 changes and 13 items to review;
   export a backup, then run it with `--apply` (it keeps `monitored_students` and `class_attention_score`).
6. **Broken references.** 1 class points to a teacher that does not exist; 15 students belong to no class.
7. **Leftovers.** `edge_nodes` (4) and `session_evaluations` (15), plus 1 old `session_results` document, date
   from the camera AI's Firestore channel. Nothing reads them; delete them in the Firebase console.

### Gaps in the schema

8. **Security Rules.** `firebase.json` deploys the root `firestore.rules`, which only covers the old collections
   (`students`, `classes`, `schedules`, `monitoring_sessions`...), not `students2`, `classes2`, `sessions`,
   `session_results` or `reports`. `camera-ai/config/firestore.rules` covers the new ones but still has the
   removed edge-node sections. One rules file for this schema needs to be written and deployed.
9. **Privacy of the session map.** Each session document holds every seat's `student_id`, attendance, attention
   score and teacher note, and the parent app reads session documents to find its child, so any parent of the
   class can read classmates' data. Parent screens should read `students2/{id}/reports` (with attendance added
   there), and sessions should be readable by teachers and admins only.
10. **One parent per student.** `parent_id` holds a single account, so a second guardian cannot be linked. Use a
    `parent_ids` array or a `guardians` subcollection; the parent page also has no way to see or edit a parent's
    children (UC05).
11. **Attendance has two states.** There is no excused absence, lateness or reason; the parent app always shows 0
    for both. Add `attendance_status` (present, absent, excused, late) and `absence_reason` per seat.
12. **No reference data.** Subjects are hard-coded lists in the frontend and backend, the room list is rebuilt by
    reading every lesson and class on each page load, and terms ("Học kỳ 1") are date ranges computed in the app.
    `subjects`, `rooms` and `terms` collections would remove the scans and the copies.
13. **Two sources of truth.** Class membership lives in both `classes2.seat_map` and `class_members`, and each
    lesson's roster in both the `monitored_students` map and the subcollection; they can disagree (item 6).
14. **Notes.** The teacher's note sits in the session map (older notes in `students2/{id}/student_note`), so the
    report page reads every lesson on each load. A `notes` collection keyed by student and session would avoid it.
15. **Alerts and live status stay on the school machine.** Alerts (`alerts.jsonl`) and live results are local
    files, so only the web admin sees them. The design's UC09 (alerts pushed to the teacher with Firebase Cloud
    Messaging) and the teacher's own live view and session control (UC04, UC07) need an alert summary in
    Firestore and device tokens; there is no `firebase_messaging` in the app yet.
16. **No audit log or exports.** "Nhật ký hoạt động" is disabled for lack of a log collection, `system_issues`
    and `user_feedbacks` are read by the report page but nothing writes them, and report export (UC11, PDF or
    Excel) is not built.
17. **Naming.** `created_at` and `create_date`, `email` and `e-mail`, `parent_phonenumber` and `phone_number`,
    `is_active` true, false or `paused` beside `status`, and the `2` suffix of `students2` and `classes2`.
