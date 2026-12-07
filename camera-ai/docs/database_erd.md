# Database ERD

On 2026-11-27 the team renamed `students2` and `classes2` to `students` and `classes` and started the live data
over. This document uses the new names; the counts are still those of 2026-11-24. Since 2026-11-28 lessons store
their date and times as Timestamps (the web API still returns "YYYY-MM-DD" and "HH:MM" in Vietnam time), birthdays
are "YYYY-MM-DD" strings, a student's class is `students.class_id`, and empty seats in a lesson's seat map keep only
their position (`student_id` null, no attendance or score).

The data model of PrivateClass Vision (EduTrack) as the code reads and writes it on 2026-11-24: the Firestore
database of project `private-class-vision`, and the JSON files the camera AI and the web admin exchange in
`edge-data/` on the school machine. Counts and findings come from read-only checks of the live database on
2026-11-24 (no values were read out, only counts, field names and types), after the fixes of the same day.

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
        string birthday "YYYY-MM-DD"
        string status "Hoat dong or Da khoa"
        bool is_active
        timestamp created_at
    }
    students {
        string id PK "auto id"
        string full_name
        string birthday "YYYY-MM-DD"
        string class_id FK "the student's class; empty when unassigned"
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
        string id PK "session id, students/{id}/reports"
        string session_id FK
        string class_id FK
        bool is_present
        bool is_attention
        float attention_score "0-100, null if not scored"
        string note "teacher note"
        int avg_concentration "camera score 0-100"
        string level "good, stable, attention"
        int observed_min
        map alerts "count per alert type"
        bool partial "interrupted session"
        timestamp created_at
        timestamp updated_at
    }
    student_notes {
        string id PK "older notes, students/{id}/student_note"
        string content
        string session_id FK
        string created_by FK "teachers"
        timestamp created_at
    }
    classes {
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
        string id PK "auto id, legacy: replaced by students.class_id"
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
        timestamp session_date "00:00 Vietnam time of the lesson day"
        string session_type "morning or afternoon"
        int period "1-5"
        timestamp start_time "Vietnam time"
        timestamp end_time "Vietnam time"
        string room
        string status "scheduled, running, paused, completed, cancelled"
        float class_attention_score "mean of present students"
        int present_student "number present: teacher app or report job"
        timestamp started_at
        timestamp ended_at
        timestamp reports_at "report job done"
        int report_count
        string note
    }
    session_seats {
        string id PK "session id"
        map monitored_students "S01...: student_id, row, column, is_present, is_attention, attention_score, note"
        array student_ids "students with a seat, backend only"
        timestamp updated_at
    }
    session_live {
        string id PK "session id"
        string teacher_id FK "only this teacher reads it"
        string session_status "running, paused, completed"
        timestamp captured_at "camera AI result time"
        map seats "S01...: status, concentration (last 60 s), avg_concentration (whole lesson); no student id"
        array alerts "20 newest: id, seat_id, type, start_sec, duration_sec"
        int alert_count
        array history "one entry per result (30 s), 240 newest: at, seat ids by status"
    }
    frozen_seats {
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

    teachers ||--o{ classes : "homeroom"
    teachers ||--o{ sessions : "teaches"
    classes ||--o{ sessions : "lessons"
    classes ||--o{ class_members : "roster"
    students ||--o{ class_members : "member of"
    classes }o--o{ students : "seat_map"
    cameras |o--o{ classes : "films"
    cameras ||--o| seat_regions : "seat boxes"
    classes ||--o| seat_regions : "drawn for"
    cameras |o--o{ sessions : "monitors"
    sessions ||--o{ frozen_seats : "roster frozen at start"
    students ||--o{ frozen_seats : "seated"
    sessions ||--o| session_seats : "seat map"
    sessions ||--o| session_live : "live summary"
    session_seats }o--o{ students : "monitored_students map"
    sessions ||--o| session_results : "attendance for the app"
    parents |o--o{ students : "parent_id"
    students ||--o{ student_reports : "one per lesson"
    sessions ||--o{ student_reports : "reported in"
    students ||--o{ student_notes : "older notes"
```

Who writes what:

| Collection | Live documents | Written by | Read by |
| --- | --- | --- | --- |
| `admins` | 2 | Firebase console | web admin (sign-in) |
| `teachers` | 30 | web admin | web admin, teacher app |
| `parents` | 4 | web admin (parent page, student form, import) | parent app |
| `students` | 100 | web admin | web admin, both apps |
| `students/*/reports` | 154 | report job (`jobs/parent_reports.py`), teacher app (attendance, notes), web admin (notes) | parent app (own children only), teacher app |
| `students/*/student_note` | 1 | web admin (older notes) | web admin |
| `classes` | 5 | web admin, teacher app (seat map) | web admin, both apps |
| `class_members` | 4 | web admin | web admin |
| `cameras` | 2 | web admin | web admin, camera AI (through the web) |
| `seat_regions` | 1 | web admin | web admin (copied to the camera AI at start) |
| `sessions` | 48 | web admin; teacher app (`present_student`, `note`); report job | web admin, both apps |
| `session_seats` | 46 | web admin (new lesson, start, notes), teacher app (attendance), report job | web admin, teacher app |
| `session_live` | 1 per monitored lesson | web backend (`services/live_sync.py`, each new camera AI result, about 2 writes a minute per lesson) | teacher app (live card of the lesson's own teacher) |
| `sessions/*/monitored_students` | some | web admin at start, report job | web admin, report job |
| `session_results` | 0 | report job | teacher app (attendance screen) |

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
        string class_id FK "classes"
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
        file result_json "every 30 s: status and concentration per seat"
        file evaluations_json "per seat: avg_concentration, observed_sec"
        file windows_jsonl "30 s windows: seconds per posture"
        file alerts_jsonl "head_drop, back_turn, side_conversation"
        file handled_alerts_json "written by the web admin"
    }
    edge_camera ||--o| camera_session : "current lesson"
    edge_camera ||--o| heartbeat : "edge node status"
    camera_session ||--o| session_files : "writes"
```

## What is missing

### Fixed on 2026-11-24

- **Security Rules.** The deployed rules were `allow read, write: if true` on every document. The root
  `firebase/firestore.rules` now allows exactly what the apps do (tested in `firebase/rules-tests` and against the live
  data with a real teacher and parent); an unauthenticated read gets HTTP 403. The web admin and the jobs use the
  Admin SDK and are not bound by rules.
- **App sign-in.** `jobs.link_accounts --apply`: 29 of 30 teachers and all 4 parents are at their uid. Three
  emails had two teacher records each; two pairs were the same person and were merged, the third pair is two
  different people (the job no longer merges those).
- **Parent reports.** Task Scheduler runs `jobs.parent_reports` every 10 minutes
  (`PrivateClassVision-ParentReports`, log in `web-admin/backend/logs/`). A pass reads only lessons whose `reports_at` is
  null (set when a lesson ends) instead of every lesson of the last 7 days.
- **Classmates' data in the session document.** Parents read every session document for the timetable, and its
  `monitored_students` map held each seat's student ID, attendance, score and teacher note. The map moved to
  `session_seats/{session}` (teachers only), and each seated student's attendance and note to
  `students/{id}/reports/{session}`, where a parent reads only their own child's (camera scores join it when the
  report job runs). The teacher app saves attendance to both, the parent app reads only the second. A teacher may
  write only `is_present`, `is_attention` and `note`, and only for the students in `session_seats.student_ids`
  (written by the backend). Live check: a parent gets HTTP 403 on `session_seats` and on a classmate's record, a
  teacher gets 403 on a forged score or a student outside the lesson; no session document holds a map any more.
- **Formats and leftovers.** `jobs.migrate_schema --apply` (after `jobs.backup_firestore`, backups in `backups/`):
  dates and times of 33 lessons as strings, 79 birthdays as `YYYY-MM-DD`, the `"null"` placeholder removed from 83
  students' `parent_id`, `e-mail` merged into `email`, and the camera AI's old Firestore documents deleted.

### To enter on the web admin

1. **Parent emails.** 96 of 100 students have no parent account. Add the parent email on the student form, or
   import an Excel file: rows of students already in the system now fill in their parent.
2. **Classes.** 15 students belong to no class, and class 11B2 has no homeroom teacher.
3. **One teacher email.** Two different teachers share one test email; the one stored under the old ID cannot sign
   in until the teacher page gives him his own email (then run `python -m jobs.link_accounts --apply`).
4. **Lessons that never took place.** 39 past lessons are still `scheduled`. The apps no longer count them;
   cancel or delete them if they should not appear on the web calendar.

### Gaps in the schema

5. **Parents read every class's seat map.** The parent app finds its child's classes by reading all of
   `classes`, so a parent can see each class's `seat_map` (seat to pseudonymous student ID; no names, attendance or
   notes). A class list on the student (`students.class_ids`) would let the Rules drop that read.
6. **One parent per student.** `parent_id` holds a single account, so a second guardian cannot be linked, and the
   parent page cannot show or change a parent's children (UC05). Use a `parent_ids` array.
7. **Attendance has two states.** No excused absence, lateness or reason; the parent app shows 0 for both. Add
   `attendance_status` (present, absent, excused, late) and `absence_reason` per seat.
8. **No reference data.** Subjects are hard-coded in the frontend and backend, the room list is rebuilt by reading
   every lesson and class on each page load, and terms are date ranges computed in the app.
9. **Two sources of truth.** Lesson rosters live in both the `session_seats` map and the frozen subcollection.
   Class membership was split between `classes.seat_map` and `class_members` until 2026-11-28; now
   `students.class_id` decides the class and `seat_map` is only seating. Seating refuses a student of another class,
   seating a student without a class puts them in it, and a class change frees the old seat.
10. **Notes.** The teacher's note sits in the lesson's seat map and the student's record, so the report page reads
   every lesson and seat map on each load. A `notes` collection keyed by student and lesson would avoid it.
11. **Alerts and live status stay on the school machine.** Alerts pushed to the teacher with Firebase Cloud
    Messaging (UC09) and the teacher's own live view and session control (UC04, UC07) need an alert summary in
    Firestore and device tokens; the app has no `firebase_messaging`.
12. **No audit log or exports.** "Nhật ký hoạt động" is disabled for lack of a log collection, and report export
    (UC11, PDF or Excel) is not built.
13. **Naming.** `created_at` and `create_date`, `parent_phonenumber` and `phone_number`, `is_active` true, false or
    `paused` beside `status`. (The `2` suffix of `students2` and `classes2` is gone: the team renamed them to
    `students` and `classes` on 2026-11-27.)
