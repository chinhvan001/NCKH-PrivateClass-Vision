# EduTrack Vision mobile app

Flutter app for teachers and parents. Teachers see their lessons, classes, seat maps and the live state of a running lesson, and take attendance and notes. Parents see their children's lessons, attendance, focus scores and teacher notes.

## Layout

| Path | Content |
| --- | --- |
| `lib/main.dart`, `lib/app.dart` | Entry point and `EduTrackApp` |
| `lib/core/` | Firestore constants, models, parsers, services shared by both roles |
| `lib/features/auth/` | Google sign-in and the teacher/parent role switch |
| `lib/features/teacher/` | Home (session list), classes, class detail, session detail and live monitor, seating manager, account |
| `lib/features/parent/` | Home, lesson history, notifications, profile, AI assistant |
| `lib/global_widgets/` | Widgets used by both roles |
| `test/` | Unit and widget tests, on `fake_cloud_firestore` |
| `tool/parent_preview.dart` | Parent screens on fake data, no sign-in |
| `assets/` | Login images and the logo; `assets/brand/` holds the app icon sources |

## Run and test

```powershell
flutter pub get
flutter analyze
flutter test
flutter run                      # on a connected device or emulator
flutter build apk --debug        # build\app\outputs\flutter-apk\app-debug.apk
```

`firebase.json` here is the FlutterFire configuration (`lib/firebase_options.dart`, `android/app/google-services.json`). Firebase registers the app as `com.example.flutter_privateclass_vision` on Android and `com.example.flutterPrivateclassVision` on iOS. Keep these IDs: Google sign-in and Firestore depend on them. The Dart package is `edutrack_vision`.

Google sign-in on a new machine needs that machine's debug SHA-1 in the Firebase console. See [../camera-ai/docs/five_camera_test.md](../camera-ai/docs/five_camera_test.md).

## Parent AI assistant

The floating button on the parent screens opens a chat with Gemini about the selected child. It is in `lib/features/parent/screens/ai_chat_screen.dart` and `lib/core/services/parent_ai_service.dart`. The app sends Gemini a summary of the child's lessons: focus averages and counts per half-day, period, weekday, subject and week, attendance counts, and the grade (10, 11 or 12). Names, the class, teachers, rooms, notes and dates never leave the phone (`test/parent_ai_test.dart`).

The app calls the Gemini API directly with a key compiled into the build. Put the key in `gemini.json` here (git-ignored):

```json
{"GEMINI_API_KEY": "<key from https://aistudio.google.com/apikey>"}
```

Then add `--dart-define-from-file=gemini.json` to `flutter run` or `flutter build apk`. `GEMINI_MODEL` in the same file overrides the model (default `gemini-flash-lite-latest`, which answers in about 2 s; `gemini-flash-latest` took 50 to 70 s on the free tier in December 2026, longer than the app's 60 s timeout). Without a key, the button still shows, and the chat says that the feature is still in development.

Anyone who unpacks the APK can read the key. Take it from an AI Studio project without billing, so the free quota is the most anyone can use. On the free tier, Google may use prompts to improve its products. That is why only the summary above is sent.

## App icons

The icons for every platform come from the EduTrack logo. Edit the sources in [../docs/brand](../docs/brand/README.md), then run `dart run flutter_launcher_icons`. flutter_launcher_icons 0.13.1 also sets `ASSETCATALOG_COMPILER_GENERATE_SWIFT_ASSET_SYMBOL_EXTENSIONS = AppIcon` in `ios/Runner.xcodeproj/project.pbxproj`, which breaks that build setting. Revert that file afterwards.
