# Running the System with Five Simulated Cameras

This guide runs the whole system on one machine with five classroom videos playing as five cameras. Everything runs as in a real school day:

- the camera AI scores each seat every 30 seconds;
- the web admin shows the live view;
- the teacher app shows the live state of its lesson and new alerts;
- the parent app shows each child's results once a lesson ends.

The data lives in the real Firestore project. The videos never leave the machine.

## What is already set up

The test data was created on 28 November 2026.

| Class | Room | Camera | Video | Camera angle | Seats | Teacher |
| --- | --- | --- | --- | --- | --- | --- |
| Thử luồng 1 | L1 | CAM-L1 | `D:\Videos\Video_real\luong1.mov` | front (`frontal`) | 30 | your teacher account |
| Thử luồng 2 | L2 | CAM-L2 | `luong2.mov` | front (`frontal`) | 30 | GV thử luồng 2 |
| Thử luồng 3 | L3 | CAM-L3 | `luong3.mov` | front (`frontal`) | 28 | GV thử luồng 3 |
| Thử luồng 4 | L4 | CAM-L4 | `luong4.mov` | from above (`top_down`) | 31 | GV thử luồng 4 |
| Thử luồng 5 | L5 | CAM-L5 | `luong5.mov` | from above (`top_down`) | 33 | GV thử luồng 5 |

Videos 1–3 are filmed from the left side at mid height. Videos 4–5 are filmed from the middle, high up.

**Students and seats.** Every seat has a student named `HS L<n>-S<seat>`, for example `HS L1-S03`. The seat rectangles were drawn automatically from where people sit in each video.

**Placeholder teachers.** "GV thử luồng 2–5" are teacher records without a login. The web refuses two overlapping lessons for one teacher, so five lessons at the same time need five teachers.

**Your two Google accounts** were added on 29 November 2026. They are listed under "Quản lý giáo viên" and "Quản lý phụ huynh" on the web admin.

- **The teacher account** teaches "Thử luồng 1".
- **The parent account** has two children: `HS L1-S03` (class 1, front camera) and `HS L4-S03` (class 4, camera from above).

Where things are stored:

| What | Where |
| --- | --- |
| Classes, students, cameras, seat rectangles, lessons | Firestore |
| Each camera's video path | `edge-data/cameras/CAM-L<n>.json`, field `source` (local, git-ignored) |
| IDs of everything created for the test | `backups/test-5cam-20261128.json` (local, git-ignored) |
| Helper that creates and starts today's five lessons | `backups/start-test-lessons.py` (local) |
| Helper that deletes the test data | `backups/cleanup-test-5cam.py` (local) |

**How a video becomes a camera.** A camera whose `source` is a video file on this machine plays it in real time and loops at the end, as with `--video`. This is in `src/config/local_schema.py::to_capture_config`. Each camera plays its own file, and all five share one pose model on the GPU.

## Before the first run (once)

### 1. Check the tools and settings

Run these in PowerShell at the repository root (`D:\Code\PrivateVisionClass\NCKH-PrivateClass-Vision`).

```powershell
flutter --version                     # Flutter SDK in C:\Users\TheHuy\flutter\bin, on PATH
(Get-Command keytool).Source       # keytool comes with the JDK on PATH
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb version                        # adb is not on PATH: always call it through $adb
Test-Path web-admin\backend\.env      # must be True
Test-Path web-admin\frontend\src\firebase.js  # must be True (git-ignored, needed by the web admin)
Test-Path web-admin\frontend\node_modules  # if False: cd web-admin\frontend; npm ci
```

`$adb` is only kept in the current terminal. Define it again in every new PowerShell window that uses it.

`backend\.env` must contain:

- `FIREBASE_SERVICE_ACCOUNT`: the path of the service-account key;
- `FIREBASE_API_KEY`: the project's web API key;
- `CAMERA_SNAPSHOT=1`: only needed to draw seats from a camera frame.

`flutter doctor -v` lists anything missing in the Flutter or Android setup.

### 2. Register this machine's key for Google sign-in

The app signs in with Google. Google accepts the sign-in only from an app signed with a key registered in Firebase. Until this machine's debug key is registered, sign-in fails with `ApiException: 10`. This is needed once per machine, and again only if the file `%USERPROFILE%\.android\debug.keystore` is deleted.

1. Print the SHA-1 of the debug key that Flutter signs debug builds with:

   ```powershell
   keytool -list -v -keystore "$env:USERPROFILE\.android\debug.keystore" -alias androiddebugkey -storepass android -keypass android | Select-String "SHA1"
   ```

   The line looks like `SHA1: A5:C2:1D:...:01:BD`. Copy the value after `SHA1:`.

2. Open <https://console.firebase.google.com>, choose the project `private-class-vision`, then the gear icon next to "Project Overview" and "Project settings".
3. On the "General" tab, scroll down to "Your apps". Choose the Android app `com.example.flutter_privateclass_vision`. Do not pick the look-alike `com.example.private_class_vision`.
4. Under "SHA certificate fingerprints", press "Add fingerprint", paste the SHA-1 and press "Save". Firebase also creates the matching Android OAuth client in Google Cloud. It can take a few minutes to take effect.
5. On the same app card, press "google-services.json" to download the updated file.

### 3. Put the new google-services.json in the project

Replace the old file, keeping a copy, and check that the new one contains this machine's key. Firebase writes the SHA-1 in lower case without colons.

```powershell
Copy-Item android\app\google-services.json "$env:TEMP\google-services.old.json"
Copy-Item "$env:USERPROFILE\Downloads\google-services.json" android\app\google-services.json -Force
Select-String -Path android\app\google-services.json -Pattern "certificate_hash"
```

One of the `certificate_hash` lines must equal your SHA-1 in that form. For this machine that is `a5c21d3fd49d95562a92c871d2e73dc13f0d01bd`. If the browser saved the download as `google-services (1).json`, use that name in the second line.

Then rebuild and reinstall the app as in [Build or rebuild the app](#build-or-rebuild-the-app). The file is read at build time, so an app already installed keeps failing until it is rebuilt.

### 4. Free memory

The machine has 16 GB of RAM. Each line below was measured on this machine in November 2026:

| What | RAM |
| --- | --- |
| Camera AI with the five videos | about 2.2 GB (4.8 GB committed) |
| Each Android emulator | about 2.9 GB |
| VS Code with every extension installed here | about 4.7 GB, of which 1.35 GB is the Java language server |
| Android Studio | about 1.8 GB, plus about 1.1 GB for its Gradle process |
| WSL or Docker (`vmmem`) | about 0.7 GB |
| An Android build, while it runs | about 2 GB |
| Backend and web admin dev server | about 0.3 GB |

When memory runs out, Windows pages the camera AI out to disk. Each camera then drops from 3 to about 1.4 frames a second. This happened on 29 November with VS Code, Android Studio, one emulator and a browser open.

After building the app, stop the build's background processes:

```powershell
cd android; .\gradlew.bat --stop; cd ..
```

### 5. Make VS Code lighter

Most of VS Code's memory goes to extensions this project does not use: Java, C#, C++, containers and several AI assistants. A separate VS Code profile with only this project's extensions avoids them without changing your normal setup.

On this machine the profile was created on 30 November 2026, with the settings below. Open the project with `code --profile PCV D:\Code\PrivateVisionClass\NCKH-PrivateClass-Vision`; VS Code then remembers the profile for this folder. To set it up on another machine, close VS Code first, then run:

```powershell
$repo = "D:\Code\PrivateVisionClass\NCKH-PrivateClass-Vision"
code --profile PCV $repo        # creates the empty profile "PCV" and opens the project with it; close that window
foreach ($ext in "dart-code.flutter", "ms-python.python", "ms-python.vscode-pylance", "anthropic.claude-code", "davidanson.vscode-markdownlint") {
  code --profile PCV --install-extension $ext
}
code --profile PCV $repo        # from now on, open the project this way
```

In that profile, open the settings (Ctrl+Shift+P, then "Preferences: Open User Settings (JSON)") and add:

```json
{
  "dart.flutterWidgetPreview": "disabled",
  "dart.analysisExcludedFolders": ["camera-ai", "backend", "frontend", "build", "backups", "edge-data"],
  "files.watcherExclude": {
    "**/venv/**": true, "**/node_modules/**": true, "**/build/**": true,
    "**/.dart_tool/**": true, "**/edge-data/**": true, "**/backups/**": true
  },
  "search.exclude": {
    "**/venv": true, "**/node_modules": true, "**/build": true,
    "**/.dart_tool": true, "edge-data": true, "backups": true
  },
  "python.analysis.exclude": ["**/venv", "**/node_modules", "**/build", "**/.dart_tool", "edge-data", "backups"],
  "workbench.editor.limit.enabled": true,
  "workbench.editor.limit.value": 10
}
```

What these settings do:

- **No Flutter widget preview.** It runs a second Flutter process, about 0.2 GB.
- **No Dart analysis outside the app.** The Dart analyzer stops looking inside `camera-ai/` (including the rules tests' `node_modules`), `web-admin/backend/` and `web-admin/frontend/`.
- **Fewer watched folders.** VS Code and Pylance stop watching and indexing the virtual environment, `node_modules` and build output.
- **At most 10 open editors.**

To go back to everything, open VS Code normally: the default profile is unchanged.

## Demo day: keep memory free

Rehearse the day before with the same setup. On the day:

1. **Restart the laptop** and plug it in. Set Windows to the best-performance power mode.
2. **Leave closed** VS Code, Android Studio, Discord and anything else you do not show. Run `wsl --shutdown` if you do not use WSL or Docker.
3. **Start the demo with one command** from a plain PowerShell window: `powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons` (see [Run](#run)).
4. **Show the apps on real phones** connected by USB, instead of emulators. Each emulator costs about 2.9 GB, and a phone looks better in front of a jury.
   - Install with `& $adb -s <phone id> install -r mobile\build\app\outputs\flutter-apk\app-debug.apk`; `& $adb devices` lists the phone IDs.
   - The phone must allow USB debugging.
   - Google sign-in works on a phone with the debug build once this machine's key is registered ([step 2](#2-register-this-machines-key-for-google-sign-in)).
   - With a single phone, sign in as the teacher, then sign out and sign in as the parent. If you need both at once, use at most one emulator.
5. **Use one browser window** for the web admin, with no other tabs.
6. **Before the jury arrives, check Task Manager:**
   - memory should stay below about 80%;
   - "Quản lý camera" should show each camera near 3 frames a second.

   If not, close more programs, or show fewer video cameras.

With this setup, the machine needs about:

- 2.2 GB for the camera AI;
- 0.3 GB for the services;
- 0.5–1 GB for the browser;
- the memory Windows itself uses.

That leaves room for one emulator if needed.

## Run

### With one command

`camera-ai/tools/start_demo.ps1` runs the system as on the school machine: `serve.py` serves the API and the built web
admin on port 8000, next to camera AI. Build the web admin first (`cd web-admin\frontend; npm run build`). The script:

1. Checks the settings files, the built web admin (it warns when the source is newer than the build), the free port and
   the free memory, and names the programs worth closing.
2. Opens one PowerShell window for each service ("EduTrack web", "EduTrack camera AI"), so each shows its own log.
3. Waits until each service is up.
4. With `-Lessons`, starts today's five lessons through the helper.
5. If Caddy is installed ([web-admin/backend/deploy](../../web-admin/backend/deploy/README.md)), checks the
   `EduTrackCaddy` service, that Caddy serves this machine's current IP, and that no network is marked Public. It prints
   the command that fixes each problem, and the `https://` addresses other computers use.
6. Opens <http://localhost:8000> in the browser. Use `localhost`, not `127.0.0.1`: Firebase allows Google sign-in from
   `localhost` by default.

This machine blocks `.ps1` files by default, so start it through `powershell -ExecutionPolicy Bypass`:

```powershell
powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1                 # both services
powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons        # and the five lessons until 23:59
powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Lessons -End 21:30
powershell -ExecutionPolicy Bypass -File camera-ai\tools\start_demo.ps1 -Stop           # close both services
```

End the lessons on the web before `-Stop`. Otherwise they stay running until the report job closes them, with partial reports.

### By hand

Open three PowerShell terminals at the repository root.

**Terminal 1, web backend** (127.0.0.1:5000, real Firebase):

```powershell
cd web-admin\backend
..\..\camera-ai\venv\Scripts\python app.py
```

The backend also copies each new camera AI result to Firestore for the teacher app (`services/live_sync.py`). It must keep running during lessons.

**Terminal 2, web admin:**

```powershell
cd web-admin\frontend
npm run dev
```

Open <http://localhost:5173> and sign in with your admin Google account.

**Terminal 3, camera AI:**

```powershell
cd camera-ai
venv\Scripts\python -m src.main --settings config/settings.json
```

**Why `--settings config/settings.json`.** That file keeps the cameras open all day, every day. Without it, cameras open only Monday to Saturday, 06:30 to 18:00.

**Check that the cameras are up.**

- Within a few seconds the log shows `Bat edge node cho CAM-L1 (goc frontal)` and the same line for every camera.
- On "Quản lý camera", the five cameras turn online.
- "Camera 201" is an older test camera whose address does not answer. Ignore it.

### Start the five lessons

**Any time of day (recommended): the helper.** It creates today's five lessons, from now to 23:59, and starts them. Run it from `web-admin/backend/` while the camera AI is running:

```powershell
cd web-admin\backend
..\..\camera-ai\venv\Scripts\python ..\..\backups\start-test-lessons.py              # until 23:59
..\..\camera-ai\venv\Scripts\python ..\..\backups\start-test-lessons.py --end 21:30  # or another end time
```

It prints one line per class, ending with `đang giám sát`. It applies the same checks as the web: schedule conflicts, seats drawn, camera AI online. With `--no-start` it only creates the lessons, and you press "Bắt đầu giám sát" on the web.

**During school hours only: the web.** On "Quản lý lịch học", press "Thêm lịch học mới" and create one lesson for each class, all in the period that covers the current time. Give each class its own teacher from the table above. Then open each lesson and press "Bắt đầu giám sát".

The web form offers only periods 1–5, morning and afternoon (07:00–17:25). The report job ends any lesson still running 30 minutes after its timetable end, so outside those hours use the helper.

### Watch on the web

On "Quản lý lịch học", click a lesson. The live view shows:

- every seat's state and score;
- the camera status;
- the newest alerts.

It updates after each camera AI write, every 30 seconds.

## Build or rebuild the app

Rebuild after any change to:

- `mobile/lib/`;
- `mobile/pubspec.yaml`;
- `mobile/android/`, including `google-services.json`.

The emulators do not need to be running to build.

```powershell
cd D:\Code\PrivateVisionClass\NCKH-PrivateClass-Vision\mobile
flutter pub get             # only needed after pubspec.yaml changes; the build also runs it
flutter build apk --debug
```

- **Time:** the first build takes about 4 minutes; later ones about 1.5 minutes.
- **Output:** `mobile\build\app\outputs\flutter-apk\app-debug.apk` (about 180 MB).
- **Signing:** the APK is signed with this machine's debug key, the one registered above.

To confirm the signing key matches, check the APK's SHA-1. It must equal the registered one: `a5c21d3f...0d01bd` on this machine.

```powershell
$apksigner = (Get-ChildItem "$env:LOCALAPPDATA\Android\Sdk\build-tools" | Sort-Object Name -Descending | Select-Object -First 1).FullName + "\apksigner.bat"
& $apksigner verify --print-certs build\app\outputs\flutter-apk\app-debug.apk | Select-String "SHA-1"   # in mobile\
```

**Clean rebuild.** Use it only when a normal build behaves oddly, for example after switching branches.

```powershell
cd mobile
flutter clean
flutter build apk --debug
```

Two build errors seen on this machine, and their fixes:

- **`cannot find symbol FlutterFirebaseCorePlugin`** after a clean build. Gradle packed `firebase_core` before its classes were compiled. Rebuild that one part, then build again:

  ```powershell
  cd android; .\gradlew.bat :firebase_core:bundleLibCompileToJarDebug --rerun; cd ..
  flutter build apk --debug
  ```

- **`Package ndk not found`**: the Android NDK is missing. `sdkmanager` cannot install it on this machine, because it splits the package name at `;`. Install it with the Android CLI:

  ```powershell
  & "$env:LOCALAPPDATA\Android\Sdk\cmdline-tools\latest\bin\android.exe" --sdk="$env:LOCALAPPDATA\Android\Sdk" sdk install ndk/28.2.13676358
  ```

**During development: `flutter run` (in `mobile\`).** It builds, installs and starts the app on one device in one step. It also hot-reloads code changes: press `r` to reload, `R` to restart, `q` to quit. Use one terminal per emulator:

```powershell
flutter devices                    # lists emulator-5554 and emulator-5556 once they run
flutter run -d emulator-5554       # terminal A: teacher
flutter run -d emulator-5556       # terminal B: parent
```

## Open the apps

### 1. Start the two emulators

The same virtual device can run twice only when every instance is read-only. Changes made inside a read-only emulator, including the Google account and the signed-in app, are lost when it closes. The installed app itself stays.

```powershell
$emu = "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe"
Start-Process $emu "-avd Medium_Phone_API_37.0 -read-only -memory 2048 -port 5554"   # teacher
Start-Process $emu "-avd Medium_Phone_API_37.0 -read-only -memory 2048 -port 5556"   # parent
```

Wait until both have booted. Each of these lines prints `1` when its emulator is ready; run them again until both do (the first boot takes 1–2 minutes):

```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb devices                                         # both emulator-5554 and emulator-5556 listed as "device"
& $adb -s emulator-5554 shell getprop sys.boot_completed
& $adb -s emulator-5556 shell getprop sys.boot_completed
```

### 2. Install the app, set the time zone and launch it

Build the APK first if needed. Without the Vietnam time zone, lesson times show 7 hours early.

```powershell
foreach ($d in "emulator-5554", "emulator-5556") {
  & $adb -s $d install -r mobile\build\app\outputs\flutter-apk\app-debug.apk
  & $adb -s $d shell cmd alarm set-timezone Asia/Ho_Chi_Minh
  & $adb -s $d shell am start -n com.example.flutter_privateclass_vision/.MainActivity
}
```

`install -r` replaces the app and keeps its data, so a signed-in account stays signed in. After installing a new build, restart the app so it runs the new code:

```powershell
foreach ($d in "emulator-5554", "emulator-5556") {
  & $adb -s $d shell am force-stop com.example.flutter_privateclass_vision
  & $adb -s $d shell am start -n com.example.flutter_privateclass_vision/.MainActivity
}
```

To start from a clean state, which also signs out, clear the app's data:

```powershell
& $adb -s emulator-5554 shell pm clear com.example.flutter_privateclass_vision
```

### 3. Sign in

1. On **emulator-5554**, tap "Giáo viên", then "Tiếp tục với Google".
2. Choose the teacher Google account. The first time, choose "Add another account" and sign in to Google on the emulator.
3. On **emulator-5556**, tap "Phụ huynh", then "Tiếp tục với Google", and choose the parent Google account.

To switch accounts, sign out with "Đăng xuất". In the teacher app it is on the "Tài khoản" tab; in the parent app, on the "Hồ sơ" tab.

### 4. What to check

- **Teacher app:** open "Lịch dạy" and then the running lesson of "Thử luồng 1". The "Giám sát trực tiếp" card shows:
  - how many students are focused, distracted, drowsy or not present;
  - the students who need attention;
  - recent alerts, with names.

  It refreshes every 30 seconds, and a banner reports each batch of new alerts. The card is shown only while the lesson is running, and only to that lesson's teacher.
- **Parent app:** the home screen, timetable and statistics of each child. Use "Đổi" to switch between the two children. A lesson's score appears a few seconds after it ends. The app reads data when a screen opens, so go back and reopen a screen to see a new report.

## End the lessons

On the web, open each lesson and press "Kết thúc".

- The camera AI writes its final result.
- The backend then builds the parent reports within seconds.
- The teacher and parent apps show the lesson as ended straight away.

If a lesson is left running, the report job (Task Scheduler, every 10 minutes) ends it 30 minutes after its timetable end and builds the reports. If the camera AI was stopped first, those reports are marked partial.

## Shut down

1. End the lessons on the web, if not done.
2. Run `start_demo.ps1 -Stop`. If you started the services by hand, press Ctrl+C in the camera AI terminal, then the web admin terminal, then the backend terminal.
3. Close the emulators with `& $adb -s emulator-5554 emu kill` and `& $adb -s emulator-5556 emu kill`.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| The app shows `ApiException: 10` at Google sign-in | Google does not accept this app's signing key. Check, in order: (1) the SHA-1 was added to the right Firebase app ([step 2](#2-register-this-machines-key-for-google-sign-in)); (2) `android\app\google-services.json` contains it ([step 3](#3-put-the-new-google-servicesjson-in-the-project)); (3) the app was rebuilt and reinstalled after that; (4) the APK's SHA-1 matches ([Build or rebuild the app](#build-or-rebuild-the-app)). A new fingerprint can take a few minutes to work. |
| The account picker does not show the Google account | Read-only emulators forget Google accounts when they close: choose "Add another account" and sign in again. |
| The app shows a white screen after launch | It started before the emulator's network was ready. Close the app and open it again. |
| Starting a lesson says the camera AI is offline (`edge_offline`) | The camera AI is not running, or has not started that camera yet: wait until the camera page shows it online. |
| Starting a lesson says no seats are drawn (`no_seat_regions`) | The class's seat rectangles are missing or belong to another class: draw them with "Xác định chỗ ngồi" on the camera's row. |
| Lesson times in the app are 7 hours early | The emulator is on UTC: run the `set-timezone` command above. |
| The teacher app shows no live card | The lesson is not running, or the signed-in teacher is not that lesson's teacher. The backend must also be running. |
| A lesson ends by itself about 30 minutes after its end time | This is the report job's forgotten-lesson rule: create lessons that end after your test, for example with the helper. |
| Many alerts (about 20 a minute per camera) | The alert rules are tuned on one classroom video (`docs/calibration.md`). Video 4 also shows many students as not present, because its 768x432 frames make far-away students too small to detect. |

## Add another simulated camera

1. On "Quản lý lớp học", add a class, and add its students on "Quản lý học sinh". Then seat them: open the class with "Xem chi tiết & sơ đồ lớp", click a seat, pick a student and press "Lưu chỗ ngồi".
2. On "Quản lý camera", press "Thêm camera" and choose the class and the angle. Enter any IP address (for example `127.0.0.1`), port and stream path, because the form requires them.
3. Edit `edge-data/cameras/<camera name>.json` and set `source` to the video path, for example `"D:/Videos/lesson.mp4"`. Keep `angle_type`. The camera AI picks it up at the next lesson. Saving the camera again on the web rewrites `source` with the RTSP address, so edit the file again after that.
4. Draw the seats with "Xác định chỗ ngồi". "Lấy ảnh từ camera" takes a frame from the video file. It needs `CAMERA_SNAPSHOT=1` in `web-admin/backend/.env`.

Use only recordings made with consent. Keep them outside the repository and delete them after testing.

## Remove the test data

The cleanup helper makes no backup, so run `python -m jobs.backup_firestore` in `web-admin/backend/` first. Then run the helper from `web-admin/backend/` while the backend is running:

```powershell
..\..\camera-ai\venv\Scripts\python ..\..\backups\cleanup-test-5cam.py           # lists what it would delete
..\..\camera-ai\venv\Scripts\python ..\..\backups\cleanup-test-5cam.py --apply   # deletes
```

It ends and deletes the test lessons and the five cameras through the web API. It then deletes the students, classes, placeholder teachers and seat rectangles. Your two Google accounts are kept; the parent account is left without children.
