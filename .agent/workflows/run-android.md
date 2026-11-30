---
description: CHỈ kích hoạt khi người dùng gõ tường minh lệnh `/run-android` (TUYỆT ĐỐI KHÔNG tự động kích hoạt hoặc tự chạy emulator / `flutter run`). Kiểm tra/khởi chạy máy ảo Pixel_7, build và chạy Flutter kèm theo dõi log và chẩn đoán lỗi.
---

# Workflow: Khởi chạy Flutter trên Android Emulator (`run-android`)

> **QUY TẮC KÍCH HOẠT BẮT BUỘC (MANUAL-ONLY):**
> **TUYỆT ĐỐI KHÔNG** tự động kích hoạt workflow này và **TUYỆT ĐỐI KHÔNG** tự động chạy bất kỳ lệnh máy ảo (`emulator.exe`, `flutter emulators --launch`, `adb ... emu ...`) hoặc `flutter run` trong bất kỳ trường hợp nào, **trừ khi người dùng gõ tường minh lệnh `/run-android`**.

Quy trình kiểm tra thiết bị Android đang chạy, khởi chạy máy ảo AVD có sẵn trên máy (`Pixel_7`) nếu chưa mở, build & khởi chạy ứng dụng Flutter, đồng thời giám sát log khởi động để đảm bảo app lên màn hình chính không crash.

## Thông tin môi trường đã xác nhận trên máy

- **AVD mặc định:** `Pixel_7` (`Pixel 7` • Google • Android)
- **Flutter SDK:** ưu tiên lệnh `flutter` trên `PATH`; nếu không có trong `PATH` của phiên shell hiện tại, đọc `flutter.sdk` trong `android/local.properties` hoặc dùng đường dẫn mặc định trên máy này:
  `C:\Users\Lenovo\Flutter'\flutter\bin\flutter.bat`
  *(Lưu ý: tên thư mục `Flutter'` có chứa dấu nháy đơn `'`, trong PowerShell bắt buộc bọc đường dẫn trong ngoặc kép `"..."` khi gọi bằng toán tử `&`).*
- **Android SDK:** `C:\Users\Lenovo\AppData\Local\Android\sdk`
  - Emulator: `C:\Users\Lenovo\AppData\Local\Android\sdk\emulator\emulator.exe`
  - ADB: `C:\Users\Lenovo\AppData\Local\Android\sdk\platform-tools\adb.exe`
- **Lưu ý thực thi trong Agent:** Các lệnh truy cập Flutter SDK, Android SDK, ADB và máy ảo nằm ngoài thư mục workspace nên cần chạy ngoài sandbox (ví dụ `BypassSandbox: true`).

---

## Bước 0: Xác định đường dẫn `flutter` và `adb`

Trong mọi lệnh PowerShell bên dưới, xác định biến `$Flutter` và `$Adb` theo thứ tự ưu tiên `PATH` → `android/local.properties` → đường dẫn mặc định:

```powershell
$Flutter = (Get-Command flutter -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
if (-not $Flutter) { $Flutter = "C:\Users\Lenovo\Flutter'\flutter\bin\flutter.bat" }

$Adb = (Get-Command adb -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
if (-not $Adb) { $Adb = "C:\Users\Lenovo\AppData\Local\Android\sdk\platform-tools\adb.exe" }
```

---

## Bước 1: Kiểm tra thiết bị Android đang hoạt động (`flutter devices`)

1. Chạy lệnh kiểm tra danh sách thiết bị kết nối:
   ```powershell
   & $Flutter devices --machine
   ```
   *(Hoặc `& $Flutter devices` để xem dạng bảng dễ đọc.)*
2. Lọc các thiết bị có `targetPlatform` bắt đầu bằng `android` (ví dụ `android-x64`, `android-arm64`) và không ở trạng thái `offline` / `unauthorized`.
3. **Phân nhánh:**
   - **Đã có thiết bị Android đang chạy:** Lưu lại `id` của thiết bị (ví dụ `emulator-5554` hoặc serial thiết bị thật) vào `<device_id>` và **chuyển thẳng sang Bước 3**.
   - **Chưa có thiết bị Android nào:** Chuyển sang **Bước 2**.

---

## Bước 2: Khởi chạy máy ảo `Pixel_7` có cửa sổ GUI và đợi sẵn sàng (tối đa 60 giây)

1. Khởi chạy AVD `Pixel_7`:
   - **Chế độ hiển thị cửa sổ GUI trên Desktop Windows (khuyến nghị khi người dùng thao tác trực tiếp):**
     Chạy lệnh sau trong **PowerShell / Windows Terminal / VS Code Terminal của người dùng** (không dùng `IsDaemon: true` cho `emulator.exe`):
     ```powershell
     powershell -Command "Start-Process -FilePath 'C:\Users\Lenovo\AppData\Local\Android\sdk\emulator\emulator.exe' -ArgumentList '-avd','Pixel_7','-no-snapshot-load' -WindowStyle Normal"
     ```
     > **Lưu ý giới hạn môi trường Agent trên Windows (`exebox`):** Mọi tiến trình do công cụ `run_command` của Agent khởi chạy đều nằm trên một Windows Desktop ảo tách biệt (`WinSta0\exebox-*`, không phải `WinSta0\Default`) và bị thu hồi tiến trình con khi lệnh không phải daemon kết thúc. Do đó:
     > - Nếu người dùng **cần nhìn thấy cửa sổ GUI Pixel 7 để thao tác**: Agent **dừng ở Bước 2**, nhắc người dùng chạy lệnh `Start-Process` ở trên trong terminal cục bộ (hoặc mở `Pixel_7` từ Android Studio Device Manager); ngay khi máy ảo mở, Agent nhận diện `emulator-5554` qua `adb`/`flutter devices` và chạy tiếp **Bước 3–4**.
     > - Nếu chỉ cần **kiểm thử tự động chạy ngầm (headless / đọc log & `adb`)** không cần cửa sổ GUI: Agent có thể chạy `Start-Process -FilePath 'C:\Users\Lenovo\AppData\Local\Android\sdk\emulator\emulator.exe' -ArgumentList '-avd','Pixel_7','-no-snapshot-load' -WindowStyle Normal -Wait` trong một daemon task (`IsDaemon: true`, `BypassSandbox: true`).
   - Nếu trước đó có tiến trình máy ảo chạy ẩn bị kẹt (chiếm lock AVD `Pixel_7` không cho mở cửa sổ mới), dừng sạch trước khi mở lại:
     ```powershell
     & $Adb -s emulator-5554 emu kill
     taskkill /F /IM qemu-system-x86_64.exe 2>$null
     ```
   - *(Nếu chạy trên máy khác chưa có `Pixel_7`, chạy `& $Flutter emulators` hoặc `& "C:\Users\Lenovo\AppData\Local\Android\sdk\emulator\emulator.exe" -list-avds` để lấy tên AVD khả dụng đầu tiên thay thế.)*
2. Chờ tối đa **60 giây** cho tới khi thiết bị xuất hiện ở trạng thái sẵn sàng trong `flutter devices` và hệ điều hành Android hoàn tất quá trình boot (`sys.boot_completed == 1`):

   ```powershell
   $timeoutSec = 60
   $elapsed = 0
   $deviceId = $null

   while ($elapsed -lt $timeoutSec) {
     $json = & $Flutter devices --machine 2>$null | Out-String
     if ($json.Trim().StartsWith("[")) {
       $androidDev = ($json | ConvertFrom-Json) | Where-Object { $_.targetPlatform -like "android*" } | Select-Object -First 1
       if ($androidDev) {
         $bootDone = (& $Adb -s $androidDev.id shell getprop sys.boot_completed 2>$null | Out-String).Trim()
         if ($bootDone -eq "1") {
           $deviceId = $androidDev.id
           break
         }
       }
     }
     Start-Sleep -Seconds 3
     $elapsed += 3
   }

   if (-not $deviceId) {
     Write-Error "Timeout sau ${timeoutSec}s: máy ảo Pixel_7 chưa sẵn sàng trong flutter devices."
     & $Flutter devices
     & $Adb devices
     exit 1
   }
   Write-Output "READY_DEVICE_ID=$deviceId"
   ```

3. **Xử lý khi quá thời gian chờ (60 giây):**
   - Không chạy tiếp `flutter run`.
   - Báo cáo kết quả hiện tại của `flutter devices` và `adb devices`, đồng thời nêu nguyên nhân thường gặp (cold boot lần đầu lâu hơn 60 giây, thiếu RAM, chưa bật ảo hóa WHPX/Hyper-V, hoặc `adb` bị treo cần `adb kill-server && adb start-server`).

---

## Bước 3: Build, chạy nền và giám sát log khởi động (`flutter run -d <device_id>`)

1. Khởi chạy ứng dụng trên `<device_id>` ở chế độ nền (daemon / background task) để giữ phiên chạy & hot-reload mở, đồng thời ghi/đọc trực tiếp log khởi động:
   ```powershell
   & $Flutter run -d <device_id>
   ```
   *(Khi thực thi qua tool chạy lệnh của Agent: bật chế độ chạy nền `IsDaemon: true` hoặc `WaitMsBeforeAsync` phù hợp và dùng `manage_task` để đọc log tiến trình mà không tắt app.)*
2. Theo dõi luồng log stdout/stderr cho tới khi xác nhận đủ **3 mốc thành công**:
   - **Build APK thành công:** xuất hiện dòng `✓ Built build\app\outputs\flutter-apk\app-debug.apk`.
   - **Cài đặt & đồng bộ lên thiết bị:** xuất hiện `Installing build\app\outputs\flutter-apk\app-debug.apk...` và `Syncing files to device...`.
   - **Ứng dụng đã mở và sẵn sàng:** xuất hiện `Flutter run key commands.` và/hoặc `A Dart VM Service on ... is available at: http://...`.
3. **Kiểm tra ổn định sau khởi động (5–10 giây):**
   - Tiếp tục đọc phần cuối log của `flutter run` sau khi app mở để chắc chắn **không có** các dấu hiệu crash:
     - `Lost connection to device.`
     - `Unhandled Exception` / `══╡ EXCEPTION CAUGHT BY ... ╞══`
     - `FATAL EXCEPTION` / `AndroidRuntime`
     - `FirebaseException` / `PlatformException` / `MissingPluginException`
   - Kiểm tra nhanh thêm lỗi Android native nếu cần:
     ```powershell
     & $Adb -s <device_id> logcat -d -t 40 AndroidRuntime:E flutter:E *:S
     ```
   - Nếu có kết nối `flutter_dart-mcp-server` (DTD / VM Service), gọi thêm `get_runtime_errors` để xác nhận `0` runtime error.
4. Khi mọi kiểm tra đều sạch, báo cáo gọn cho người dùng:
   - Thiết bị đang chạy (`<device_id>` — `Pixel_7`)
   - URL Dart VM Service / DevTools (nếu có trong log)
   - Xác nhận app đã build thành công và mở lên màn hình chính không crash.

---

## Bước 4: Tự động đọc log & báo cáo kèm hướng sửa khi có lỗi

Nếu phát hiện lỗi ở **Bước 3** (lỗi biên dịch Gradle/Dart hoặc crash/exception lúc mở app):

1. **Thu thập đầy đủ bằng chứng lỗi:**
   - Đọc toàn bộ phần log lỗi từ đầu ngoại lệ cho tới cuối stack trace trong log tiến trình `flutter run`.
   - Nếu app văng ngay lúc mở (native crash), thu thập thêm log từ `adb -s <device_id> logcat -d -t 100 AndroidRuntime:E flutter:E *:S`.
   - Nếu là lỗi biên dịch Dart, chạy thêm `flutter_dart-mcp-server` (`analyze_files`) để định vị chính xác file và số dòng.
2. **Phân loại nguyên nhân gốc rễ (Root Cause):**
   - **Lỗi Gradle / Android Build:** xung đột phiên bản `compileSdk`/`minSdk`/AGP/Kotlin, thiếu `android/app/google-services.json`, hoặc cache Gradle hỏng (`cd android && .\gradlew.bat clean`).
   - **Lỗi Dart / Dependencies:** thiếu gói (`& $Flutter pub get`), xung đột version trong `pubspec.yaml`, lỗi cú pháp hoặc null-safety.
   - **Lỗi Firebase / Google Sign-In / Firestore khi mở app:** chưa cấu hình `google-services.json` hoặc SHA-1 trên Firebase Console, `Firebase.initializeApp()` thất bại, hoặc bị chặn quyền truy cập Firestore *(lưu ý không tự ý chỉnh `firestore.rules` nếu có yêu cầu giữ nguyên)*.
   - **Lỗi Runtime UI / Plugin:** `MissingPluginException` (cần dừng app và build lại toàn bộ thay vì hot reload), `RenderFlex overflowed`, `Null check operator used on a null value`, `LateInitializationError`.
3. **Báo cáo chuẩn gửi người dùng:**
   - **Giai đoạn xảy ra lỗi:** Build Gradle / Biên dịch Dart / Khởi động Runtime.
   - **Trích đoạn log & Stack trace chính xác** (kèm link file và số dòng liên quan trong codebase).
   - **Nguyên nhân gốc rễ** (ngắn gọn, đi thẳng vào vấn đề).
   - **Hướng sửa cụ thể từng bước** (các lệnh hoặc vị trí code cần chỉnh để khắc phục triệt để).

---

## Lệnh điều khiển nhanh sau khi app đã chạy

- Trong phiên `flutter run`: gửi `r` để **Hot Reload**, `R` để **Hot Restart**, `q` để **dừng ứng dụng**.
- Dừng máy ảo khi hoàn tất:
  ```powershell
  & $Adb -s <device_id> emu kill
  ```
