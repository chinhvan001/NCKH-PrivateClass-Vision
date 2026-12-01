# EduTrack Vision

<img src="docs/brand/edutrack-icon.svg" alt="EduTrack Vision logo" width="96" align="right">

EduTrack Vision measures how focused a class is from camera footage, using pose skeletons only. Each student is tracked by seat position, never by face or identity. The school manages classes, cameras and lessons on a web admin. Teachers and parents follow lessons, attendance and focus scores in a mobile app.

## Repository layout

| Folder | What it is | Stack | Read first |
| --- | --- | --- | --- |
| `mobile/` | Teacher and parent app | Flutter, Firebase Auth, Cloud Firestore | [mobile/README.md](mobile/README.md) |
| `web-admin/backend/` | Admin API, parent report job, bridge to camera AI | Flask, Firebase Admin SDK | [web-admin/README.md](web-admin/README.md) |
| `web-admin/frontend/` | Admin web UI | React 19, Vite | [web-admin/README.md](web-admin/README.md) |
| `camera-ai/` | Classroom edge node: camera, pose, seats, engagement | Python, YOLOv8-pose | [camera-ai/docs/edge_node.md](camera-ai/docs/edge_node.md) |
| `firebase/` | Firestore Security Rules, their emulator tests, schema export | Firebase CLI, Node | [firebase/README.md](firebase/README.md) |
| `docs/` | Shared documents: Firestore schema, logo sources | | [docs/brand/README.md](docs/brand/README.md) |
| `.github/workflows/` | CI for camera AI, the web admin and the Rules | GitHub Actions | |

## How the parts talk

- The mobile app reads and writes Firestore directly, within `firebase/firestore.rules`.
- The web backend uses Firestore through the Admin SDK.
- Camera AI and the web backend run on the same machine and exchange JSON files in `edge-data/` at the repository root. Camera AI has no Firebase access. See [camera-ai/src/sync/README.md](camera-ai/src/sync/README.md).
- Frames never leave the camera AI's RAM. Only seat IDs, scores, counts and alerts reach the web backend. See [camera-ai/docs/cloud_data_compliance_checklist.md](camera-ai/docs/cloud_data_compliance_checklist.md).

## Run on one machine (Windows, PowerShell, from the repository root)

```powershell
# Web backend on http://127.0.0.1:5000 (needs web-admin/backend/.env and the Firebase service account key)
cd web-admin\backend; ..\..\camera-ai\venv\Scripts\python app.py

# Web admin on http://localhost:5173 (needs web-admin/frontend/src/firebase.js)
cd web-admin\frontend; npm ci; npm run dev

# Camera AI for every camera added on the web admin's camera page
cd camera-ai; venv\Scripts\python -m src.main

# Mobile app on a connected device or emulator
cd mobile; flutter pub get; flutter run
```

`camera-ai\tools\start_demo.ps1` starts the first three together. The five-camera rehearsal is in [camera-ai/docs/five_camera_test.md](camera-ai/docs/five_camera_test.md).

## Tests

| Part | Command | CI |
| --- | --- | --- |
| Camera AI | `cd camera-ai; python -m pytest tests -q; flake8 src tests tools; black --check src tests tools` | `camera-ai-ci.yml` |
| Web backend | `camera-ai\venv\Scripts\python -m pytest web-admin\backend\tests -q` | `web-ci.yml` |
| Web frontend | `cd web-admin\frontend; npm run lint -- --max-warnings 0; npm run build` | `web-ci.yml` |
| Firestore Rules | `cd firebase\rules-tests; npm ci; npm test` (Node 24, Java 21) | `firebase-rules-ci.yml` |
| Mobile app | `cd mobile; flutter analyze; flutter test` | |
