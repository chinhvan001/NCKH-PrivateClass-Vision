================================================================================
EDUTRACK VISION - SOURCE CODE
Team C1SE.31
Installation, configuration, deployment and run guide
================================================================================

EduTrack Vision measures how focused a class is from camera footage. It uses
pose skeletons only: each student is tracked by seat position, never by face or
identity. The school manages classes, cameras and lessons on a web admin.
Teachers and parents follow lessons, attendance and focus scores in a mobile
app.

Repository : https://github.com/chinhvan001/NCKH-PrivateClass-Vision
Branch     : restructure-edutrack

CONTENTS
  1. What is in this package
  2. Requirements
  3. Get the source code
  4. Quick start: offline demo (no Firebase, no camera, no AI model)
  5. Full installation and configuration
  6. Run the system
  7. First lesson, step by step
  8. Mobile app
  9. Deploy at a school (production)
 10. Tests
 11. Troubleshooting
 12. What is not in this package, and why


--------------------------------------------------------------------------------
1. WHAT IS IN THIS PACKAGE
--------------------------------------------------------------------------------

  mobile\               Teacher and parent app (Flutter)
  web-admin\backend\    Admin API, parent report job, link to camera AI (Flask)
  web-admin\frontend\   Admin web pages (React 19, Vite)
  camera-ai\            Classroom camera AI (Python, YOLOv8-pose)
  firebase\             Firestore Security Rules and their tests
  docs\                 Firestore schema and logo sources
  .github\workflows\    Automated checks on GitHub Actions
  README.md             Short overview for developers

How the parts talk:
  - The mobile app reads and writes Cloud Firestore directly, within
    firebase\firestore.rules.
  - The web backend uses Firestore through the Firebase Admin SDK.
  - Camera AI and the web backend run on the SAME machine and exchange JSON
    files in the folder edge-data\, which is created at run time. Camera AI
    needs no Firebase account.


--------------------------------------------------------------------------------
2. REQUIREMENTS
--------------------------------------------------------------------------------

The commands in this guide are for Windows 10/11 and PowerShell.

  Software             Version                 Needed for
  -------------------  ----------------------  --------------------------------
  Python (64-bit)      3.12 or 3.14            camera AI, web backend
  Node.js              24 LTS (at least        web admin pages, Rules tests
                       22.13)
  Git                  any recent version      getting the source code
  Flutter SDK          3.47.9                  mobile app only
  JDK                  17 or 21                mobile app; 21 for Rules tests
  Android Studio       with Android SDK        mobile app only
  Web browser          Chrome or Edge          web admin

  Hardware for camera AI: 8 GB of RAM (16 GB recommended). An NVIDIA GPU is
  optional; without one the AI runs on the CPU, several times slower.
  Disk: about 3 GB for the Python and Node packages.

An internet connection is needed during installation, and for Firebase.
The offline demo in section 4 runs without internet once it is installed.


--------------------------------------------------------------------------------
3. GET THE SOURCE CODE
--------------------------------------------------------------------------------

Either extract the .rar file, or clone the repository:

  git clone --branch restructure-edutrack https://github.com/chinhvan001/NCKH-PrivateClass-Vision.git EduTrackVision
  cd EduTrackVision

Use a short path such as D:\EduTrackVision. This folder is called the PROJECT
FOLDER below. Every block of commands starts in the project folder, in a new
PowerShell window.


--------------------------------------------------------------------------------
4. QUICK START: OFFLINE DEMO
--------------------------------------------------------------------------------

The fastest way to see the system work. The backend runs on an in-memory
database with sample data, and the real camera AI code runs on simulated
students. No Firebase project, camera or AI model is needed.

Step 1. Install the Python packages (one virtual environment for camera AI and
        the web backend):

  cd camera-ai
  py -3.12 -m venv venv
  .\venv\Scripts\python -m pip install -r requirements-dev.txt
  .\venv\Scripts\python -m pip install -r ..\web-admin\backend\requirements.txt

  Run the two installs in this order. With Python 3.14, use "py -3.14".

Step 2. Install the web packages:

  cd web-admin\frontend
  npm ci

Step 3. Start the demo server and leave this window open:

  .\camera-ai\venv\Scripts\python web-admin\backend\tests\demo_server.py

  If web-admin\frontend\src\firebase.js does not exist, the demo writes a
  placeholder there. Replace it later for the full system (section 5.4).

Step 4. In a second window, start the web pages:

  cd web-admin\frontend
  npm run dev

Step 5. Open this address in the browser. It signs in as the demo admin:

  http://localhost:5173/api/demo-login

  Open "Quản lý lịch học" (timetable) and click the lesson of class 11B2. Press
  "Mở bảng giám sát" (open the monitoring panel), then "Bắt đầu giám sát"
  (start monitoring). The seats fill in with live scores within a minute.

Step 6. Press Ctrl+C in both windows to stop. The demo data is not kept.


--------------------------------------------------------------------------------
5. FULL INSTALLATION AND CONFIGURATION
--------------------------------------------------------------------------------

5.1 Install the packages
  Do steps 1 and 2 of section 4.

5.2 AI model
  Camera AI downloads the YOLOv8-pose weights (about 7 MB) by itself on its
  first start. To download them beforehand:

  cd camera-ai
  .\venv\Scripts\python -c "from ultralytics.utils.downloads import attempt_download_asset as d; d('models/yolov8n-pose.pt')"

  Optional, NVIDIA GPU: install the CUDA build of PyTorch.

  cd camera-ai
  .\venv\Scripts\python -m pip install torch==2.14.0+cu130 torchvision==0.29.0+cu130 --index-url https://download.pytorch.org/whl/cu130

5.3 Firebase project
  To use the team's project, ask the team for the service account key and the
  web configuration, then go to 5.4. To use your own project:

  a. Create a project at https://console.firebase.google.com
  b. Authentication > Sign-in method: enable Email/Password and Google.
  c. Authentication > Settings > Authorized domains: check that "localhost" is
     in the list; add it if it is missing.
  d. Firestore Database: create a database in production mode.
  e. Project settings > Service accounts > Generate new private key. This
     downloads the service account key (a JSON file). Keep it secret.
  f. Project settings > General > Your apps: add a Web app and copy its
     firebaseConfig values.
  g. Deploy the Security Rules:

  cd firebase
  npx firebase-tools login
  npx firebase-tools deploy --only firestore:rules --project YOUR_PROJECT_ID

5.4 Configuration files
  These files hold secrets or settings of one machine, so they are not in the
  source code. Create them by hand.

  a. web-admin\backend\serviceAccountKey.json
     The service account key from 5.3 e, renamed.

  b. web-admin\backend\.env
     Create it from the example, then edit it:

  Copy-Item web-admin\backend\.env.example web-admin\backend\.env

     Name                      Value
     ------------------------  ------------------------------------------------
     FIREBASE_API_KEY          apiKey of the web app (5.3 f). Add this line.
     FIREBASE_SERVICE_ACCOUNT  Path of the service account key. Only needed if
                               the key is not at the place in 5.4 a.
     SMTP_EMAIL                Gmail address that sends account e-mails. Leave
     SMTP_APP_PASSWORD         both empty if you do not need e-mails.
     FRONTEND_BASE_URL         Address of the web admin, used in e-mails.
     CAMERA_SNAPSHOT           Add CAMERA_SNAPSHOT=1 to see camera pictures on
                               the camera page (to draw seats). Off by default.
     WEB_HOST, WEB_PORT        Address of the production server. Default
                               127.0.0.1 and 8000.

  c. web-admin\frontend\src\firebase.js
     Create the file with this content and your own values from 5.3 f:

       import { initializeApp } from "firebase/app";
       import { getAuth, GoogleAuthProvider } from "firebase/auth";

       const app = initializeApp({
         apiKey: "YOUR_API_KEY",
         authDomain: "YOUR_PROJECT_ID.firebaseapp.com",
         projectId: "YOUR_PROJECT_ID",
         storageBucket: "YOUR_PROJECT_ID.firebasestorage.app",
         messagingSenderId: "YOUR_SENDER_ID",
         appId: "YOUR_APP_ID",
       });

       export const auth = getAuth(app);
       export const googleProvider = new GoogleAuthProvider();

  d. camera-ai\config\settings.json (optional)
     Frame rate, thresholds, and the days and hours when cameras may open
     (default: Monday to Saturday, 06:30 to 18:00). Without this file, camera
     AI uses the default values. See camera-ai\config\README.md.

  Copy-Item camera-ai\config\settings.example.json camera-ai\config\settings.json

5.5 First admin account
  a. Firebase console > Authentication > Users > Add user: enter an e-mail and
     a password. Copy the new user's UID.
  b. Firestore Database: create the collection "admins" and in it a document
     whose ID is that UID, with these fields:

       name       string    the admin's name
       email      string    the same e-mail
       is_active  boolean   true


--------------------------------------------------------------------------------
6. RUN THE SYSTEM
--------------------------------------------------------------------------------

Open three PowerShell windows in the project folder.

Window 1, web backend (http://127.0.0.1:5000):

  cd web-admin\backend
  ..\..\camera-ai\venv\Scripts\python app.py

Window 2, web admin (http://localhost:5173):

  cd web-admin\frontend
  npm run dev

Window 3, camera AI for every camera added on the web admin:

  cd camera-ai
  .\venv\Scripts\python -m src.main

  With your own settings file, add: --settings config/settings.json
  To play a video file instead of the cameras, add: --video D:\lesson.mp4

Open http://localhost:5173 and sign in with the admin account from 5.5.

Reports for parents are built when a lesson ends. A job also finishes lessons
that nobody ended. Keep it running in a fourth window:

  cd web-admin\backend
  ..\..\camera-ai\venv\Scripts\python -m jobs.parent_reports --every 600

Press Ctrl+C in a window to stop its program.


--------------------------------------------------------------------------------
7. FIRST LESSON, STEP BY STEP
--------------------------------------------------------------------------------

On the web admin:

  1. "Quản lý giáo viên": add a teacher.
  2. "Quản lý lớp học": add a class with its number of rows and columns.
  3. "Quản lý học sinh": add students, then give them seats in the class.
  4. "Quản lý camera" > "Thêm camera": choose the class and the camera angle,
     then enter the IP address, port and account of an RTSP camera. Common
     stream paths are listed in camera-ai\docs\edge_node.md.
  5. On the camera's row, choose "Xác định chỗ ngồi" and draw one rectangle per
     seat over a picture of the room. A lesson cannot start before this.
  6. Check the connection from the camera AI side:

  cd camera-ai
  .\venv\Scripts\python -m src.main --check-camera

  7. "Quản lý lịch học": add a lesson for the class, click it, then press "Mở
     bảng giám sát" and "Bắt đầu giám sát". Scores update every 30 seconds.
  8. Press "Kết thúc" to end the lesson. The reports then appear on the web
     admin and in the parent app.


--------------------------------------------------------------------------------
8. MOBILE APP
--------------------------------------------------------------------------------

Connect an Android phone with USB debugging on, or start an emulator, then:

  cd mobile
  flutter pub get
  flutter run

To build an installable file (build\app\outputs\flutter-apk\app-release.apk):

  cd mobile
  flutter build apk --release

Sign-in uses Google. An account must first be added as a teacher or a parent on
the web admin.

  - The included configuration points to the team's Firebase project. For your
    own project, run "flutterfire configure" in mobile\ (FlutterFire CLI).
  - Google sign-in on a new computer needs that computer's debug SHA-1 in
    Firebase console > Project settings > the Android app. To print it:

  keytool -list -v -keystore "$env:USERPROFILE\.android\debug.keystore" -alias androiddebugkey -storepass android -keypass android

  - Optional AI assistant for parents: create mobile\gemini.json containing
    {"GEMINI_API_KEY": "YOUR_KEY"} with a key from
    https://aistudio.google.com/apikey, and add
    --dart-define-from-file=gemini.json to "flutter run" or "flutter build".
    Without a key, everything else still works.


--------------------------------------------------------------------------------
9. DEPLOY AT A SCHOOL (PRODUCTION)
--------------------------------------------------------------------------------

One Windows machine at the school runs everything. Finish section 5 on it, then
build the web admin and start the production server, which serves the pages and
the API on one port:

  cd web-admin\frontend
  npm run build
  cd ..\backend
  ..\..\camera-ai\venv\Scripts\python serve.py

Open http://localhost:8000 on that machine. Start camera AI and the report job
in their own windows as in section 6.

Other computers in the school network connect through HTTPS. Download Caddy for
Windows from https://caddyserver.com/download, then run in PowerShell opened as
administrator:

  powershell -ExecutionPolicy Bypass -File web-admin\backend\deploy\install_caddy.ps1 -Address SERVER_IP -CaddyExe PATH_TO_CADDY_EXE

Then add the server's address to Firebase console > Authentication > Settings >
Authorized domains, and install the root certificate on each admin computer.
Full steps: web-admin\backend\deploy\README.md.


--------------------------------------------------------------------------------
10. TESTS
--------------------------------------------------------------------------------

The tests need no camera, GPU, AI model or Firebase account.

Camera AI:

  cd camera-ai
  .\venv\Scripts\python -m pytest tests -q

Web backend:

  .\camera-ai\venv\Scripts\python -m pytest web-admin\backend\tests -q

Web admin pages (the build needs src\firebase.js, see 5.4 c):

  cd web-admin\frontend
  npm run lint
  npm run build

Firestore Security Rules (Java 21):

  cd firebase\rules-tests
  npm ci
  npm test

Mobile app:

  cd mobile
  flutter analyze
  flutter test


--------------------------------------------------------------------------------
11. TROUBLESHOOTING
--------------------------------------------------------------------------------

  "py" is not recognized
      Install Python from https://www.python.org and tick "py launcher", or use
      the full path of python.exe.
  "npm.ps1 cannot be loaded because running scripts is disabled"
      Type npm.cmd instead of npm.
  Port 5000, 5173 or 8000 is already in use
      Close the other program, for example a demo that is still running.
  The backend stops with "No such file ... serviceAccountKey.json"
      The key is missing. See 5.4 a and b.
  The web pages or the build cannot resolve "../firebase"
      web-admin\frontend\src\firebase.js is missing. See 5.4 c.
  The web admin refuses the account after a correct sign-in
      The document admins/UID is missing or its ID is not the UID. See 5.5.
  "flutter pub get" asks for Developer Mode
      Run "start ms-settings:developers", turn Developer Mode on, and run the
      command again.
  Google sign-in in the app fails with "ApiException: 10"
      The computer's SHA-1 is not registered. See section 8.
  A lesson runs but the camera stays closed
      The time is outside the schedule. Change "schedule" in
      camera-ai\config\settings.json and start camera AI with --settings.


--------------------------------------------------------------------------------
12. WHAT IS NOT IN THIS PACKAGE, AND WHY
--------------------------------------------------------------------------------

  Installed by the commands above, left out to keep the package small:
    Python virtual environment (venv), node_modules, build outputs, the Flutter
    SDK and AI model weights (*.pt).
  Secrets and personal data, never published:
    service account key, .env files, src\firebase.js, gemini.json, edge-data\
    (camera addresses and lesson results), database backups and classroom
    videos.
  Git history (.git):
    see the repository on GitHub.
