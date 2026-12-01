# Firestore Access Review: Edge Node

Prepared 2026-10-04 for the review with the Firebase owner, updated 2026-10-17 for the team's Firestore schema 2026-10-23 for the web admin's `classes` seat plan 2026-10-25 for seats drawn on the web (`seat_regions`) and 2026-10-27 for cameras added on the web (`camera_configs`). It covers how the camera-ai edge node authenticates to Firestore, and the Security Rules draft for the paths camera-ai uses (`config/firestore.rules`). Decisions from the review update `cloud_data_compliance_checklist.md` §3.7.

**Status on 2026-11-24: Rules deployed.** The Security Rules for the current schema are `firebase/firestore.rules` (the file `firebase/firebase.json` deploys), tested by `firebase/rules-tests/`; `config/firestore.rules` is removed. They replaced rules that let anyone read and write every document. The same day the per-seat data left the session document, which parents read for the timetable: the seat map is `session_seats/{s}` (teachers read, the session's teacher writes), and each student's attendance, score and note is `students/{sid}/reports/{s}` (a parent reads their own child's; the session's teacher writes only `is_present`, `is_attention` and `note`, and only for students in `session_seats/{s}.student_ids`, which only the backend writes, from the frozen roster or the class's `seat_map`, never from the seat map; scores come from the report job). The teacher app writes those records five per batch, since Rules allow 20 document reads per batch and each record costs up to four. A teacher can still change the `student_id` inside their own lesson's seat map (Rules cannot compare it with the class's `seat_map`); that changes only what teachers see, since reports, `student_ids` and the backend's record writes take students from the frozen roster.

**Status on 2026-11-04: camera AI no longer uses Firestore.** It runs on the same machine as the web backend and exchanges files with it in `edge-data/` (`src/sync/README.md`), so it holds no service account key and needs no token. The main finding below, that a key copied from an edge box reads the whole database, no longer applies, and option B is not needed. The only Admin SDK key left is the web backend's, on the same machine. Sections 1 and 2 describe the setup before that date. In section 3, the edge node column and the rows for `session_results`, `session_evaluations`, `session_windows`, `sessions/{s}/alerts`, `edge_nodes` and `camera_configs` cover collections nobody uses any more; they can be dropped from `config/firestore.rules` and `firebase/rules-tests/`.

## 1. Current setup

- The edge node uses the Firebase Admin SDK with a service account key. `sync.firestore_client_from_env()` reads the key path from `GOOGLE_APPLICATION_CREDENTIALS` and fails fast if it is unset or the file is missing. The class seat plan reader (`config/class_layout.py`) uses the same client.
- The key never enters the repository or the local pipeline config: key file names are git-ignored, and `config/local_schema.py` rejects unknown keys. The sink never logs document contents.
- Paths the edge node uses:

| Path | Edge access | Data |
|---|---|---|
| `sessions/{s}` | listen (query `class_id == c`) | Session `status`, written by the web admin or app. The document also holds `teacher_id`, `subject`, `started_at`, `ended_at`. |
| `classes/{c}` | query `camera_id == own camera_id` asking for `camera_id` only; read `row_count`, `column_count` | Class document. It also holds `seat_map` (seat → student ID); the edge node asks for those fields only. |
| `session_results/{s}` | read once, overwrite | `SessionResult` |
| `session_evaluations/{s}_{seat}` | overwrite | `SeatEvaluation` |
| `session_windows/{s}_{run}_{seq}` | create | `SessionWindow`: per-seat posture time every 10 s, for the web backend's scoring |
| `sessions/{s}/alerts/{id}` | create | `AlertEvent` |
| `edge_nodes/{camera_id}` | overwrite | `EdgeHeartbeat`. Device status only. |
| `seat_regions/{camera_id}` | read `class_id`, `image_width`, `image_height`, `seats` | Seat rectangles an admin drew on the web admin's camera page. Coordinates only; the edge node does not ask for `updated_by`. |
| `camera_configs/{camera_id}` | read `source` | The camera's RTSP URL, its user and password included, set on the web admin. Written by the web backend. |

These paths live in the same database as the team's personal data: `students` (full name, birthday, gender), `parents` (name, email), `teachers` (email, phone) and `admins`.

## 2. Main finding: Security Rules do not restrict the edge node

Security Rules apply only to requests from client SDKs (Firebase Auth users). Server libraries, the Admin SDK included, bypass them, and only IAM controls their access. IAM cannot be limited to a document path: `roles/datastore.user`, the narrowest predefined role that can write, can read and write the whole database.

So anyone who copies the key from a classroom edge box can read and write the whole database: students' names and birthdays, parents' emails, the seat→student mapping that turns pseudonymous seat IDs back into students (checklist §3.2), and every camera's RTSP URL and password (`camera_configs`).

| Option | What changes | Result | Cost |
|---|---|---|---|
| A. Isolate by database or project | Keep the Admin SDK. Everything the edge reads or writes lives in a Firestore database or Firebase project that holds no personal data, and the edge account is granted access only there. | A stolen key exposes the session data of all classes, but no personal data. | High with the team's schema: the web backend would have to mirror every session and seat plan into the second database and read the edge output from there. |
| B. Edge signs in as a Firebase Auth user | An admin mints a custom token per edge node with claims `{role: "edge", camera_id}`; the Rules find its class through `classes/{c}.camera_id`, so moving a camera to another class needs no new token. The edge node exchanges it once for an ID token and a refresh token kept on the device, and writes through the Firestore REST API, so Rules apply. | Rules allow each node only its own class's sessions and seats and its own outputs, with field allowlists. A lost device is revoked in Firebase Auth. | Medium: a one-off token script for admins, and a REST client behind the sink's `client` interface. |
| C. Edge writes through the backend | Follows architecture §5.1 (edge → Flask backend → Firebase). Only the backend holds a service account. | The edge holds a revocable, class-scoped API token. | High: new backend endpoints for every edge read and write. |

Recommendation (changed on 2026-10-17 from A): **B**. With personal data and session data in one database, A needs a mirror that the team does not have, while B needs nothing from the web side. `config/firestore.rules` already holds the edge rules for B, tested on the emulator. Until B ships, run the Admin SDK only against a test project without real student data. Whatever is chosen:

- Give each edge node its own identity (token or key), so a lost device can be revoked alone.
- Never grant Owner, Editor or `roles/firebase.admin` to an edge identity.
- Rotate credentials on a schedule and revoke them when a node is retired.
- Restrict the credential file to the account that runs the pipeline (NTFS ACL or `chmod 600`) and enable full-disk encryption on edge nodes (checklist §3.5).

## 3. Rules draft walkthrough

`config/firestore.rules` covers only the paths camera-ai touches and must be merged into the project's rules. Roles come from documents keyed by Firebase Auth UID: a user is an admin, teacher or parent when `admins/{uid}`, `teachers/{uid}` or `parents/{uid}` exists. The web admin reads and writes through its Flask backend, which uses the Admin SDK, so these Rules bind the Flutter app, any browser code that reads Firestore directly, and the edge node once it uses option B.

| Path | Admin | Teacher | Parent | Edge node (option B claims) |
|---|---|---|---|---|
| `sessions/{s}` | read | read own (`teacher_id`); change only `status`, `started_at`, `ended_at`: `scheduled` → `running` or `cancelled`, `running` → `paused` or `completed`, `paused` → `running` or `completed` | none | read own class (`class_id`) |
| `classes/{c}` | read; change only `seat_map`, `updated_at` | read; change only `seat_map`, `updated_at` as the homeroom teacher (`classes/{c}.teacher_id`) | none | read own class. Rules cannot hide `seat_map` from it; the edge node asks for the counts only |
| `sessions/{s}/monitored_students/{seat}` | read | read for own sessions | none | none |
| `cameras/{camera_id}` | read | read | none | none |
| `session_results/{s}` | read | read for own sessions | none | write for own class's sessions: field allowlist, own `camera_id` |
| `session_evaluations/{e}` | read | read for own sessions | none | write for own class's sessions: ID `{session_id}_{seat_id}`, field allowlist |
| `session_windows/{w}` | none (the backend reads them) | none | none | create for own class's sessions: ID `{session_id}_{run}_{seq}`, field allowlist, own `camera_id` |
| `sessions/{s}/alerts/{id}` | read | read for own sessions; set only `status` (`acknowledged` or `dismissed`), `handled_by` (own UID) and `handled_at` | none | create for own class's sessions: field and type allowlists |
| `edge_nodes/{camera_id}` | read | read | none | write own `camera_id` with own `class_id`, field allowlist |
| `seat_regions/{camera_id}` | read; write with a field allowlist; delete | none | none | read own `camera_id` |
| `camera_configs/{camera_id}` | none (the backend writes it, the API never returns `source`) | none | none | read own `camera_id` |
| `students/{sid}` | read | read | read own children (`parent_id`), through a query on `parent_id` | none |
| `students/{sid}/reports/{s}` | read | none | read own child (`students/{sid}.parent_id`) | none |

Client queries must carry the filter a rule depends on: teachers query `sessions` on `teacher_id` and `session_evaluations` on `session_id`; the edge node queries `sessions` on `class_id`.

Parents get no per-seat data; their view of their own child (UC03) comes from `students/{sid}/reports`, written by the report job (`web-admin/backend/jobs/parent_reports.py`) with the Admin SDK.

`firebase/rules-tests/` checks every cell of this table, plus the query filters and a write by another class's edge node, on the Firestore emulator with `@firebase/rules-unit-testing`. CI runs it on every change under `camera-ai/`; locally run `npm ci` and `npm test` in that folder (Node 24 and Java 21 required). The merged project rules need the same tests before they are deployed.

## 4. Decisions needed

1. ~~Confirm option B, and who mints and revokes edge tokens.~~ Not needed since 2026-11-04: the edge node has no Firebase access.
2. Who may read `classes` and its `seat_map`. The draft lets any teacher read every class, so subject teachers can map the live seat view to students. Limiting it to a class's own teachers needs a list on the class (for example `teacher_ids`) that Rules can check.
3. Parent reports: confirm the fields the job writes to `students/{sid}/reports` (`docs/web_admin_integration.md`), and who links parents to students (`parent_id`).
4. Retention (checklist §3.6): the period. Camera AI deletes local session data after `privacy.retention_days`; Firestore data (sessions, rosters, reports) needs its own rule.
5. Firestore location, and whether storing students' pseudonymous data outside Vietnam triggers cross-border transfer duties under Vietnamese personal-data rules. Confirm with the mentor.
6. Who owns rotation and revocation of the web backend's service account key.
