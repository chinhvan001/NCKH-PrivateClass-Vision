# CẨM NANG HIỂU SÂU TÀI LIỆU & PHẢN BIỆN HỘI ĐỒNG BẢO VỆ
**Dự án:** **EduTrack Vision** *(Internal Firebase ID: `private-class-vision` / PrivateClass Vision)*  
**Môn học:** Capstone Project 1 (`CMU-SE 450`) — **Nhóm C1SE.31**  
**Đối tượng sử dụng:** Team Leader / Scrum Master / Product Owner — **Nguyễn Văn Chinh (`29211165254`)** & 4 thành viên (`Nguyễn Thế Huy`, `Trần Công Danh`, `Nguyễn Phương Ngân`, `Hoàng Tiến Đạt`)  
**Giảng viên hướng dẫn (Mentor):** MSc. Nguyễn Chiến Thắng — International School, Duy Tan University  
**Phạm vi tài liệu đối chiếu:** `Proposal v1.0`, `Architecture Design v1.0 (+ Scope Note v1.1 / Release v1.2)`, `Project Plan v1.0`, `Product & Sprint Backlog (15 sheets, 27 Stories, 393 Tasks)` và mã nguồn thực tế (`419/419` unit/contract tests PASS).

---

## PHẦN 1: BỨC TRANH TOÀN CẢNH & BÀI TOÁN CỐT LÕI (WHY THIS PROJECT EXISTS)

> **Mục tiêu của Phần 1:** Giúp Leader mở màn buổi bảo vệ trong 60 giây đầu tiên một cách thuyết phục — chứng minh dự án giải quyết một **nỗi đau có thật (Real-World Pain Point)** bằng một **kiến trúc kỹ thuật có chiều sâu**, chứ không phải "lắp đại model AI vào camera".

### 1.1. Ba "Nỗi Đau" Cốt Lõi (Pain Points) của Lớp Học Truyền Thống & Camera Giám Sát Cũ

1. **Quá tải quan sát đối với Giáo viên (Teacher Cognitive Overload):**
   - Trong một lớp học phổ thông / trung tâm dạy thêm có **30–50 học sinh**, giáo viên phải đồng thời giảng bài, điều phối hoạt động và giữ kỷ luật. Việc quan sát đồng đều từng học sinh — đặc biệt là các dãy bàn cuối lớp — trong suốt 45–90 phút là bất khả thi.
   - Hệ quả: Học sinh buồn ngủ (`head_drop`), gục xuống bàn (`slumping`), quay lưng (`back_turn`) hoặc nói chuyện riêng (`side_conversation`) thường bị phát hiện muộn, dẫn đến tụt giảm hiệu quả tiếp thu mà giáo viên không có dữ liệu định lượng để điều chỉnh bài giảng.

2. **Khoảng trống thông tin đối với Phụ huynh & Nhà trường (Lack of Objective Learning Analytics):**
   - Phụ huynh thường chỉ biết tình hình học tập của con qua điểm kiểm tra định kỳ hoặc nhận xét cảm tính cuối kỳ, thiếu góc nhìn khách quan theo từng buổi học, từng môn học (*session-level & subject-specific focus trends*).
   - Nhà trường thiếu công cụ tổng hợp dữ liệu mức độ tập trung toàn trường để đánh giá chất lượng giảng dạy mà không tạo thêm gánh nặng nhập liệu thủ công cho giáo viên.

3. **Bế tắc về Quyền riêng tư & Chi phí hạ tầng ở các giải pháp Camera AI truyền thống (Privacy Violation & Cloud Bandwidth Bottleneck):**
   - **Camera CCTV truyền thống:** Chỉ quay và lưu trữ video thô liên tục lên ổ cứng hoặc Cloud — vừa **không có cảnh báo thời gian thực**, vừa tạo ra kho dữ liệu nhạy cảm dễ bị rò rỉ hình ảnh trẻ vị thành niên.
   - **Hệ thống AI nhận diện khuôn mặt (Facial Recognition AI):** Quét đặc trưng sinh trắc học khuôn mặt học sinh và gửi khung hình lên máy chủ đám mây. Cách tiếp cận này **vi phạm nghiêm trọng quyền riêng tư & quy định bảo vệ dữ liệu trẻ em (Biometric Risk / Legal Liability)**, gây phản ứng dữ dội từ phụ huynh, đồng thời tiêu tốn băng thông tải lên (upload bandwidth) và chi phí lưu trữ/GPU Cloud khổng lồ khi mở rộng lên 50 lớp học chạy song song.

---

### 1.2. Giải Pháp & Giá Trị Độc Bản (Value Proposition — Tại Sao EduTrack Vision Khác Biệt?)

EduTrack Vision giải quyết đồng thời cả 3 nỗi đau trên thông qua **hai trụ cột kiến trúc cốt lõi**:

#### Trụ cột 1: Triết lý Bảo Mật Từ Thiết Kế (*Privacy-by-Design*) & Theo Dõi Phi Sinh Trắc (*Zero-Biometric Tracking*)
- **Không nhận diện khuôn mặt — Chỉ phân tích 17 điểm khung xương (`17 COCO skeletal keypoints`):** Thay vì lưu mặt hay phân tích cảm xúc khuôn mặt, mô hình `YOLOv8-pose` (Ultralytics) chỉ trích xuất tọa độ khung xương (mũi, vai, khuỷu tay, cổ tay, hông...) để suy luận **động học tư thế (posture dynamics)**: ngồi thẳng (`normal`), gục/chùng người (`slumping`), gục đầu ngủ (`head_drop`), quay lưng (`back_turn`), nói chuyện riêng (`side_conversation`).
- **Ánh xạ không gian ẩn danh qua Mã Ghế (*Pseudonymous Spatial Seating Mapping*):** Thay vì nhận diện "đây là em A", Camera AI chỉ biết vùng tọa độ pixel của từng chiếc ghế (`seat_regions`: `S01, S02, ..., Snn`) do Admin vẽ trên ảnh chụp thử. Toàn bộ dữ liệu Edge AI gửi lên chỉ gắn với `seat_id` (`S01`), **tuyệt đối không chứa tên, ảnh hay mã số học sinh**.
- **Tách biệt danh tính ở cấp CSDL (*Zero-Knowledge Identity Separation*):** Bản đồ ánh xạ ghế $\leftrightarrow$ học sinh của từng tiết học được đóng băng trong subcollection riêng `sessions/{id}/monitored_students/{seat_id}` — nơi **Firestore Security Rules chặn cứng quyền đọc của Edge Node**. Nhờ đó, ngay cả khi máy Edge tại lớp bị xâm nhập, kẻ tấn công cũng không biết ghế `S05` là học sinh nào.
- **Xóa sạch khung hình gốc trong RAM ngay lập tức (*Immediate RAM-Only Frame Disposal*):** Mọi khung hình từ camera IP/RTSP chỉ tồn tại tích tắc trong bộ đệm đơn 1 slot (`frame_buffer_size = 1`, cơ chế *drop-oldest*). Ngay sau khi `PoseDetector` trích xuất xong tọa độ khung xương, hệ thống gọi `dispose_frame()` → `wipe_image()` (`image.fill(0)`) để ghi đè `0` lên buffer pixel và giải phóng tham chiếu. **0% ảnh thô được ghi xuống ổ đĩa, 0% video được đẩy lên Cloud Storage.**

#### Trụ cột 2: Kiến Trúc Lai Biên – Đám Mây (*Edge-to-Cloud Hybrid Architecture*)
- **Tính toán nặng tại Biên (Edge AI Node):** Máy tính phổ thông đặt tại lớp/trường gánh toàn bộ việc giải mã RTSP và chạy `YOLOv8-pose`. Vì chỉ gửi JSON thống kê tư thế siêu nhẹ (vài KB mỗi **10 giây** vào `session_windows`), hệ thống:
  1. **Giảm >99.9% băng thông mạng** so với streaming video HD lên Cloud.
  2. **Giảm chi phí Cloud về mức gần bằng 0** (tận dụng tối ưu tầng miễn phí/giá thấp của Firebase Cloud Firestore thay vì thuê máy chủ GPU Cloud đắt đỏ).
  3. **Chạy mượt trên CPU phổ thông** nhờ cơ chế chia ô (*tiled inference* `tile_size=960, overlap=0.2`), lấy mẫu `capture_fps=10`, suy luận cách nhịp `inference_every_n_frames=2`, và tính ngưỡng hành vi theo **thời gian thực (real-timestamp duration)** thay vì đếm số khung hình cố định.

| Tiêu chí so sánh | CCTV Truyền thống | AI Nhận diện Khuôn mặt (Cloud) | **EduTrack Vision (Nhóm C1SE.31)** |
|---|---|---|---|
| Phương thức xử lý | Ghi hình liên tục lên ổ cứng / Cloud | Gửi video/ảnh mặt lên Cloud phân tích | Xử lý khung xương 17 điểm tại Edge (`YOLOv8-pose`) |
| Lưu trữ hình ảnh / sinh trắc | Lưu 100% video thô (Rủi ro cao) | Lưu đặc trưng khuôn mặt (Vi phạm nặng) | **0% video/ảnh/khuôn mặt** (`dispose_frame()` trong RAM) |
| Xác định đối tượng | Tự soi lại bằng mắt | Facial Recognition | **Mã ghế ẩn danh (`S01..Snn`)** + tách subcollection danh tính |
| Băng thông & Chi phí Cloud | Rất lớn | Cực lớn (GPU + Video Storage) | **Siêu nhẹ** (chỉ đẩy JSON metadata mỗi 10 giây lên Firestore) |
| Cảnh báo & Báo cáo thời gian thực | Không | Có | **Có** (chấm điểm 0–100, cảnh báo khử trùng lặp, tách biệt theo từng phụ huynh) |

---

## PHẦN 2: GIẢI MÃ CHI TIẾT TỪNG TÀI LIỆU (MỤC ĐÍCH & NỘI DUNG TỪNG CHƯƠNG)

Bộ hồ sơ của nhóm C1SE.31 gồm **4 tài liệu liên kết chặt chẽ theo chuẩn CMU-SE 450**:
- **Proposal** trả lời: *"Bài toán là gì, xây cái gì (WHAT) và tại sao đáng làm (WHY)?"*
- **Architecture Design** trả lời: *"Thiết kế hệ thống như thế nào (HOW) để đạt chất lượng & bảo mật?"*
- **Project Plan** trả lời: *"Lập kế hoạch người, thời gian, chi phí và quản trị rủi ro ra sao (WHEN / WHO / HOW MUCH)?"*
- **Product & Sprint Backlog (Excel)** trả lời: *"Thực tế 5 thành viên đã thi công từng tuần như thế nào (EXECUTION EVIDENCE)?"*

---

### 2.1. Tài liệu 1: Project Proposal (`C1SE.31-Proposal_EduTrack_Vision_ver_1.0 (1).docx`)

#### A. Mục đích & Câu hỏi Hội đồng cần tài liệu này trả lời
- Là **hợp đồng định hướng ban đầu** giữa nhóm và hội đồng phê duyệt đề tài (chấm theo Rubric 100 điểm, đạt $\ge 75$ điểm là *Approved*).
- Trả lời câu hỏi: *Đề tài có giải quyết vấn đề thực tế không? Khác gì các giải pháp đang có? Ranh giới phạm vi (In-scope / Out-of-scope) rõ ràng không? Có đủ hàm lượng kỹ thuật (Complex Engineering Problem) của đồ án tốt nghiệp không?*

#### B. Tóm tắt chi tiết từng chương/mục quan trọng
1. **Project Information, Approvals & Team Roster (Trang 1–4):**
   - Mã môn: `CMU-SE 450`, Nhóm: `C1SE.31`, Thời gian: `15 Aug 2026 – 15 Dec 2026`.
   - Danh sách 5 thành viên + MSSV + vai trò chính, GVHD: `MSc. Nguyen Chien Thang`.
2. **Problem Statement & Survey / Existing Solutions (Bài toán & Khảo sát giải pháp hiện có):**
   - So sánh trực diện 3 nhóm giải pháp (*Traditional CCTV*, *Facial Recognition AI*, *Manual Observation*) với **EduTrack Vision** qua Bảng so sánh 5 tiêu chí (*Operation Method, Privacy Protection, Real-time Alert, Biometric Risk*).
3. **Objectives and Scope (Mục tiêu & Phạm vi — Cực kỳ quan trọng để tự vệ):**
   - **In-Scope:** Phân tích tư thế cục bộ bằng khung xương, sơ đồ ghế ẩn danh, cảnh báo mất tập trung/buồn ngủ, báo cáo tổng hợp và 3 cổng người dùng phân quyền RBAC (*Admin Web, Teacher Mobile, Parent Mobile*).
   - **Out-of-Scope (Ranh giới bảo vệ nhóm):**
     - *No Video Streaming or Storage:* Tuyệt đối không stream trực tiếp hay lưu trữ video lên Cloud.
     - *No Automated Grading or Psychological Diagnosis:* Hệ thống là **công cụ hỗ trợ ra quyết định cho giáo viên (assistive decision-support tool)**, KHÔNG dùng để tự động chấm điểm đạo đức/học lực hay chẩn đoán tâm lý học sinh.
4. **Key Features & Requirements (7 FR & 6 NFR):**
   - **Functional Requirements (`FR01`–`FR07`):**
     - `FR01`: Xử lý pose cục bộ tại Edge & xóa frame khỏi RAM (*Local Pose Estimation & Frame Erasure*).
     - `FR02`: Quản lý lớp & sơ đồ chỗ ngồi tương tác (*Classroom & Seating Mapping*).
     - `FR03`: Phát hiện tập trung & buồn ngủ thời gian thực (*Real-Time Concentration & Drowsiness Detection*).
     - `FR04`: Cảnh báo tức thời cho giáo viên (*Instant Teacher Notifications*).
     - `FR05`: Tổng hợp báo cáo & phân tích phiên học (*Session Analytics & Reporting*).
     - `FR06`: Bảng điều khiển cô lập riêng cho phụ huynh (*Isolated Parent Dashboard*).
     - `FR07`: Quản trị hệ thống & phân quyền tài khoản (*System Administration & User Management*).
   - **Non-Functional Requirements (`NFR01`–`NFR06`):**
     - `NFR01` (*Privacy-by-Design*): 100% khung hình thô bị hủy khỏi RAM sau khi trích xuất keypoint.
     - `NFR02` (*Security & RBAC*): Theo chuẩn OWASP ASVS, mã hóa đường truyền TLS, kiểm soát quyền theo vai trò.
     - `NFR03` (*Real-Time Performance*): Duy trì pipeline xử lý thực tế ở tốc độ 10–15 FPS, độ trễ thấp.
     - `NFR04` (*Availability*): Backend/DB duy trì uptime $\ge 99\%$ trong giờ học chính khóa (07:00–17:00).
     - `NFR05` (*Scalability*): Kiến trúc hỗ trợ $\ge 50$ phiên lớp học giám sát đồng thời, độ trễ API $< 500\text{ ms}$.
     - `NFR06` (*Usability*): Giao diện Web/Mobile phản hồi nhanh (màn hình đăng nhập/hiển thị $< 2\text{ s}$).
5. **Target Users / Stakeholders & Constraints (Nhóm người dùng & Ràng buộc):**
   - 3 nhóm người dùng chính: *Teachers*, *School Administrators*, *Parents*.
   - Ràng buộc kinh tế (*Economic Constraint*): Tận dụng 100% framework mã nguồn mở (`YOLOv8-pose`, `OpenCV`, `Flask`, `React.js`, `Flutter`, `Firebase`), không phụ thuộc API thương mại trả phí.
6. **Technology Stack & Section 12 "Illustrated Flow" (Luồng kiến trúc minh họa 5 bước):**
   - Đã chuẩn hóa đồng bộ 100% với code thật: `IP/RTSP Camera` → `Edge AI Node (Python, OpenCV, Ultralytics YOLOv8-pose)` → `dispose_frame()` & đẩy `session_windows` / `alerts` mỗi 10s lên `Cloud Firestore` (zero raw frame storage) → `Flask Backend (scoring_service.py / scoring_worker.py)` tính điểm 0–100 (`session_results`, `session_evaluations`, `students/{id}/reports`) → `Admin Web (React.js)` & `Teacher/Parent App (Flutter)` đọc dữ liệu qua HTTPS/Firestore với RBAC.
7. **Methodology, Risks, References & AI Usage Declaration (Mục 13–15 & Phụ lục):**
   - Áp dụng **Agile/Scrum**, nhận diện 7 nhóm rủi ro (*Insufficient Data, Data Consistency, Schedule Delay, Scalability, AI Accuracy, UX Overload, Legal/Privacy*) và bản kê khai minh bạch việc dùng công cụ AI hỗ trợ học tập/gỡ lỗi (~20% boilerplate/debug) cùng tài liệu tham khảo chuẩn học thuật.

#### C. Điểm "nhạy cảm" dễ bị Hội đồng hỏi xoáy trong Proposal
1. **`NFR03` ghi 10–15 FPS & `NFR05` ghi 50 lớp đồng thời:** Hội đồng sẽ hỏi *"Nhóm test thực tế trên CPU được bao nhiêu FPS và đã benchmark 50 lớp chưa?"* → Trả lời bằng thực tế trong `IMP01` & `camera-ai`: camera capture ổn định ở `10 FPS`, suy luận cách nhịp `inference_every_n_frames=2` (5 inference/s), ngưỡng tư thế tính bằng **giây thực (`real-timestamp`)** nên ngay cả khi CPU tụt xuống 2–3 FPS ở chế độ tiled độ phân giải cao, logic phát hiện gục đầu vẫn chính xác không sai lệch; còn về 50 lớp đồng thời, vì AI xử lý phân tán tại từng máy Edge riêng của lớp, Cloud Firestore chỉ nhận ~50 lượt ghi JSON nhỏ mỗi 10 giây (= 5 writes/sec, cực thấp so với hạn mức 10,000 writes/sec của Firestore).
2. **Mục 12 ghi `TiledPoseDetector`:** Trong code thực tế ([pose_detector.py](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/camera-ai/src/detection/pose_detector.py#L86-L107)), kỹ thuật chia ô (*tiling*) được gộp thẳng thành tham số `tile_size=960, tile_overlap=0.2` bên trong class `PoseDetector` thay vì tách class riêng — nếu hội đồng soi tên class thì giải thích gọn gàng rằng nhóm đã refactor gọn vào `PoseDetector` để giảm trùng lặp code.

---

### 2.2. Tài liệu 2: Architecture Design (`C1SE31-AchitectureDesign_EduTrack_Vision_ver1.0 (1).docx`)

#### A. Mục đích & Câu hỏi Hội đồng cần tài liệu này trả lời
- Là **bản thiết kế kỹ thuật (Blueprint)** theo phương pháp **ADD (Attribute-Driven Design)** / chuẩn **SEI Views and Beyond** (CMU).
- Trả lời câu hỏi: *Hệ thống được chia thành bao nhiêu thành phần, giao tiếp với nhau qua giao thức nào? Các Use Case vận hành ra sao? Làm sao kiến trúc đảm bảo được các thuộc tính chất lượng (`Quality Attributes`: Performance, Security/Privacy, Availability)?*

#### B. Tóm tắt chi tiết từng chương/mục quan trọng
1. **Introduction, Business Drivers & System Context (Bối cảnh hệ thống):**
   - Xác định **6 thực thể tương tác (`E01`–`E06`)**:
     - `E01`: School Admin | `E02`: Teacher | `E03`: Parent
     - `E04`: Model AI / CV Processing Engine | `E05`: Classroom Camera | `E06`: Firebase Services (Auth, Cloud Firestore, FCM).
2. **Operational Use Cases (`UC01`–`UC11` — Xương sống nghiệp vụ):**
   - `UC01`: *Configure Classroom Seating Map* (Cấu hình sơ đồ chỗ ngồi)
   - `UC02`: *Monitor Classroom Engagement* (Giám sát mức độ tập trung qua Edge AI)
   - `UC03`: *Access Reports and Analytics* (Xem báo cáo & phân tích theo phân quyền)
   - `UC04`: *Manage Classroom Monitoring Session* (Khởi tạo/tạm dừng/kết thúc phiên giám sát)
   - `UC05`: *Manage Users and Parent-Student Links* (Quản lý tài khoản & liên kết Phụ huynh–Học sinh)
   - `UC06`: *Manage Classes and Schedules* (Quản lý lớp học & thời khóa biểu)
   - `UC07`: *View Real-Time Classroom Status* (Xem trạng thái tập trung thời gian thực theo từng ghế)
   - `UC08`: *Authenticate and Authorize User Access* (Đăng nhập & phân quyền RBAC)
   - `UC09`: *Manage Alert Notifications* (Nhận, xác nhận hoặc bỏ qua cảnh báo mất tập trung)
   - `UC10`: *Configure Camera and Edge AI Node* (Cấu hình camera, test snapshot, vẽ ROI ghế & giám sát trạng thái Edge Node)
   - `UC11`: *Export Reports and Analytics* (Xuất báo cáo ra tệp PDF/Excel)
3. **Quality Attribute Scenarios (`QA01`–`QA03`):**
   - `QA01 (Performance)`: Xử lý stream thời gian thực, hỗ trợ tải đồng thời nhiều lớp mà vẫn giữ phản hồi giao diện/API ổn định.
   - `QA02 (Security & Privacy)`: Mọi khung hình có mặt học sinh đều bị hủy 100% trong RAM; truyền tải mã hóa TLS; truy cập trái phép giữa các vai trò bị chặn ở tầng Database Rules.
   - `QA03 (Availability)`: Đảm bảo hệ thống hoạt động ổn định trong khung giờ học chính khóa (07:00–17:00) và chịu lỗi cục bộ khi mất mạng tạm thời.
4. **High-Level Architecture — 3 Góc Nhìn Chuẩn SEI (3 Architectural Views):**
   - **Component and Connector View (C&C View):** Mô tả tương tác runtime giữa *Local Edge AI Node* (`Python, OpenCV, YOLOv8-pose`), *Flask Backend*, *Cloud Firestore*, *React.js Admin Web* và *Flutter Mobile App*.
   - **Module View (Layered Decomposition):** Chia mã nguồn thành 4 lớp rõ rệt:
     1. *Presentation Layer (React.js Web — HTML/CSS/JSX)*
     2. *Application Layer (Flutter Mobile — Feature-first: `auth`, `teacher`, `parent` + `core`)*
     3. *Application Layer (Python — `camera-ai/src/` và `backend/routes|services|repositories|jobs`)*
     4. *Database Layer (Firebase Auth + Cloud Firestore + Security Rules)*
   - **Allocation View (Deployment Topology):** Ánh xạ phần mềm lên phần cứng vật lý: *Desktop/Browser (Admin)*, *Classroom Camera (RTSP/USB)*, *Computer Vision Edge Server (Local PC)* và *Firebase Cloud Service*.

#### C. Các Quyết Định Kỹ Thuật & Phạm Vi Quan Trọng Nhất
1. **`Implementation Scope Note (v1.1)` tại cuối bảng `UC04`, `UC09`, `UC11`:**
   - Khẳng định minh bạch ranh giới bản **Release v1.2** hiện tại:
     - `UC04` (bắt đầu/tạm dừng/kết thúc phiên giám sát) và `UC09` (xác nhận/bỏ qua cảnh báo) đã vận hành hoàn chỉnh qua **Admin Web Portal & Edge AI Node** (`backend/services/monitoring_service.py`, `frontend/src/components/admin/session/SessionMonitorModal.jsx`).
     - **Phase 2 (lộ trình mở rộng):** Đẩy thông báo FCM trực tiếp lên app Mobile Giáo viên (`UC09 mobile`) và xuất báo cáo file PDF/Excel (`UC11`).
2. **Công thức chấm điểm tập trung 0–100 chuẩn hóa (`backend/services/scoring_service.py`):**
   - Trọng số cốt lõi: `SLUMP_CREDIT = 0.5`, ngưỡng rời chỗ `AWAY_THRESHOLD_SEC = 30.0s`, thời gian giữ trạng thái hành vi `BEHAVIOUR_HOLD_SEC = 5.0s`.
   - Công thức chuẩn (đã có bộ test đối khớp `test_scoring_parity.py` đảm bảo Backend và Edge AI tính ra kết quả giống hệt nhau):
     $$\text{Score} = \text{round}\left(100 \times \frac{n + 0.5 \times s}{n + s + h}\right) \in [0, 100]$$
     *(Trong đó: $n = \text{normal\_sec}$ [ngồi tập trung], $s = \text{slumping\_sec}$ [gục nhẹ/chùng người — tính 50% tín chỉ vì học sinh có thể đang cúi viết bài], $h = \text{head\_drop\_sec}$ [gục đầu ngủ sâu — 0% tín chỉ]).*
   - Phân tách 2 chỉ số rất thông minh: **`concentration`** (điểm tức thời trượt trên **6 cửa sổ gần nhất = 60 giây** để hiển thị live) và **`avg_concentration`** (điểm trung bình toàn buổi học dùng cho báo cáo phụ huynh/nhà trường).
   - Máy trạng thái 4 mức của từng ghế: `away` (quá 30s không thấy) → `drowsy` (`head_drop`) → `distracted` (`slumping` hoặc vừa có cảnh báo `back_turn`/`side_conversation` trong 5s) → `focused`.
3. **Kiến trúc 16 bảng / collections & subcollections Firestore v3 (đồng bộ 100% giữa [doc/firestore_schema.json](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/doc/firestore_schema.json), [firestore.rules](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/firestore.rules) và Code):**
   - **Nhóm Người dùng & Tổ chức (6 collections):** `admins`, `teachers`, `parents`, `students`, `classes`, `class_members`.
   - **Nhóm Thiết bị & Biên (4 collections):** `cameras`, `camera_configs` *(chứa RTSP URL/mật khẩu — CHỈ Edge Node & Admin được quyền đọc)*, `seat_regions` *(tọa độ pixel từng ghế do Admin vẽ)*, `edge_nodes` *(heartbeat trạng thái online/FPS 10 giây/lần)*.
   - **Nhóm Phiên học & Phân tích (4 collections + 3 subcollections):** `sessions` *(chứa subcollections `alerts` và `monitored_students`)*, `session_windows` *(gói thời lượng tư thế mỗi 10s)*, `session_results` *(trạng thái live từng ghế)*, `session_evaluations` *(đánh giá tổng kết theo `{session_id}_{seat_id}`)*, và subcollection cô lập phụ huynh `students/{id}/reports/{session_id}`.

#### D. Điểm "nhạy cảm" dễ bị Hội đồng hỏi xoáy trong Architecture Design
1. **Tiến hóa Schema v1 → v3:** Tài liệu Architecture Design v1.0 (chốt ngày `17/09/2026`) vẽ mô hình dữ liệu baseline v1, trong khi code thực tế đã nâng cấp lên schema v3 (`classes`, `students`, `class_members`, `session_windows`, `seat_regions`, `edge_nodes`, `camera_configs`). → *Cách giải trình:* Đây là quá trình **kiến trúc tiến hóa (Evolutionary Architecture)** trong Agile/Scrum (được ghi nhận minh bạch tại `IMP03`, `PB03`, `backend/jobs/migrate_schema.py` và chuẩn hóa thành Single Source of Truth tại `doc/firestore_schema.json`).
2. **Hai file `firestore.rules` trong repo:** Root [firestore.rules](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/firestore.rules) (`26.6 KB`, được khai báo deploy trong `firebase.json`) là bộ luật hợp nhất đầy đủ cho toàn hệ thống (Admin + Teacher + Parent + Edge), còn [camera-ai/config/firestore.rules](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/camera-ai/config/firestore.rules) (`9.5 KB`) là tập luật nhánh phục vụ chạy tự động Emulator test trong CI `camera-ai/rules-tests`.

---

### 2.3. Tài liệu 3: Project Plan (`C1SE.31_Project Plan_EduTrack_Vision_ver_1.0.docx`)

#### A. Mục đích & Câu hỏi Hội đồng cần tài liệu này trả lời
- Là **tài liệu quản trị dự án (Project Management Plan)** định rõ cách tổ chức đội ngũ Scrum, lịch trình, ngân sách, kênh giao tiếp và quản lý rủi ro.
- Trả lời câu hỏi: *Nhóm có biết cách ước lượng công sức (Effort Estimation) thực tế không? Phân công vai trò có rõ ràng không? Nếu gặp rủi ro kỹ thuật hay chậm tiến độ thì kiểm soát bằng cách nào?*

#### B. Tóm tắt chi tiết từng chương/mục quan trọng
1. **Introduction & Deliverables:** Tóm tắt mục tiêu, 4 sản phẩm cốt lõi (*Edge AI Node, Flask Backend + Firestore, React.js Web Admin, Flutter Mobile App*) và các cột mốc bàn giao tài liệu (`10–11 Dec 2026`).
2. **Team Organization & Roles (Bảng tổ chức Scrum):**
   - `Nguyễn Văn Chinh`: Project Leader, Product Owner, Scrum Master (luân phiên hỗ trợ theo Sprint), Flutter & Backend Scoring Dev.
   - `Nguyễn Thế Huy`: Edge AI / CV Dev, Privacy Pipeline, Security Rules & CI/CD Dev.
   - `Trần Công Danh`: Web Admin Full-Stack Dev (React.js + Flask) & Team Secretary.
   - `Nguyễn Phương Ngân`: Flutter Parent/Teacher App Dev, Backend Dev & Technical Writer.
   - `Hoàng Tiến Đạt`: Database Engineer (Firebase Firestore) & Flutter Seating Map Dev.
   - **Communication Methodology:** Họp Scrum định kỳ 2 ngày/lần (*Every two days*), họp báo cáo tiến độ với GVHD hàng tuần (*Weekly* qua Meeting/Zalo/Email), quản lý đầu việc trên Trello & GitHub.
3. **Development Process & Master Schedule (Bảng 11–12):**
   - Quy trình **Agile Scrum** chia làm 5 giai đoạn vĩ mô từ `15/08/2026` đến `15/12/2026`:
     - *Phase I — Initiation* (`15/08 – 29/08`): Chốt scope, stack, SRS, kiến trúc.
     - *Sprint 1 — Foundation* (`01/09 – 26/09`): RBAC Auth, Base UI, Release v1.0.
     - *Sprint 2 — Core Business & AI* (`29/09 – 07/11`): YOLOv8-pose, Seating Map, Real-time Alerts, Release v1.1.
     - *Sprint 3 — Administration & Refinement* (`10/11 – 12/12`): Analytics Dashboard, Parent Reports, Latency Tuning, UAT, Release v1.2.
     - *Phase V — Project Closure* (`15/12/2026`): Bàn giao mã nguồn & bảo vệ nghiệm thu.
4. **Cost & Effort Estimation (Table 7, Table 8 & `P[139]` — Đã hiệu chuẩn chuẩn xác):**
   - **Ngân sách giờ công kế hoạch:** `5 thành viên × 4 giờ/ngày × 85 ngày làm việc = 1,700 giờ` (tuân thủ giới hạn $\le 30\text{ giờ/tuần/sinh viên}$ của môn Capstone).
   - **Tổng chi phí ước tính:** `1,700 giờ × 1 USD/giờ` + `250 USD` chi phí khác (`50 USD × 5` cho hạ tầng/thiết bị thử nghiệm) = **`1,950 USD`**.
5. **Project Risk Matrix (Ma trận 7 rủi ro theo Seriousness × Likelihood):**
   - Rủi ro cao nhất (*High/High*): **Data & Environmental Constraints** (che khuất, góc quay, ánh sáng lớp học làm lệch khung xương) → khắc phục bằng `seat_regions` ROI, tiled inference, dữ liệu tổng hợp (`generate_synthetic_classroom.py`) và kiểm chứng 120 clip thật.
   - Các rủi ro còn lại: *Integration Delay*, *Insufficient Training Data*, *Privacy/Unauthorized Access*, *Ethical & User Acceptance*, *Edge Hardware Load*, *Backend Scalability*.

#### C. Điểm "nhạy cảm" dễ bị Hội đồng hỏi xoáy trong Project Plan
- **Tại sao Project Plan ghi 3 Sprint lớn (4–6 tuần/Sprint) nhưng Trello & Excel Backlog lại chia thành 5 Sprint (3 tuần/Sprint)?**
  - *Cách giải trình chuẩn Scrum (ghi điểm cực mạnh):* Project Plan lập đầu kỳ (`22/08/2026`) xác định **3 mốc Release vĩ mô** (*v1.0 Foundation, v1.1 Core AI, v1.2 Integration & Refinement*). Khi bắt tay vào thi công trên Trello, nhóm áp dụng **nhịp Sprint 3 tuần chuẩn Scrum (15 ngày làm việc/Sprint)** để rút ngắn vòng lặp phản hồi (feedback loop) và kiểm soát Burn Down Chart sát hơn → chia 3 mốc Release thành **5 Sprint thực thi** (`S1–S5`), với bảng ánh xạ minh bạch ngay tại sheet `Main` của Excel!
- **Đối chiếu 1,700 giờ (kế hoạch) vs. 1,459 giờ (cam kết) vs. 1,425 giờ (thực tế):**
  - `1,459h / 1,700h = 85.8%` ngân sách và `1,425h / 1,700h = 83.8%` thực chi — để lại **275 giờ dự phòng (16.2% buffer)** rất chuẩn mực trong quản lý dự án (không bị vượt ngân sách, cũng không ước lượng khống) dành cho đóng 7 task cuối Sprint 5 và chuẩn bị bảo vệ.

---

### 2.4. Tài liệu 4: Product & Sprint Backlog (`C1SE31_EduTrack_Vision_Backlog_Completed.xlsx`)

#### A. Mục đích & Câu hỏi Hội đồng cần tài liệu này trả lời
- Là **bằng chứng thi công chi tiết (Execution Audit Trail)** chứng minh nhóm thật sự làm việc theo Agile/Scrum chứ không "nước đến chân mới nhảy".
- Trả lời câu hỏi: *Mỗi yêu cầu FR/NFR/UC được hiện thực thành những User Story và task cụ thể nào? Tốc độ nhóm (Velocity) qua từng Sprint ra sao? Nhóm gặp những trở ngại (`Impediments`) nào và rút ra bài học (`Retrospective`) gì?*

#### B. Cấu trúc 15 Sheet & Các Con Số Vàng Cần Nhớ Thuộc Lòng
- **Tổng quan kỹ thuật file Excel:** `15 sheets` (`Main`, `Product Backlog`, `Sprint 1–5 Backlog`, `Sprint 1–5 Reports`, `Impediment`, `Retrospective`, `References`), **`1,527` công thức động** (`0` lỗi công thức), **`10` biểu đồ Burn Down / Burn Up**.
- **`Product Backlog` — 27 User Stories (`PB01`–`PB27`) chia làm 7 Epics:**
  1. `EPIC-01 Foundation & RBAC` (`PB01–PB03`): Auth Mobile/Web, Firestore Schema & Security Rules.
  2. `EPIC-02 Edge AI & Privacy` (`PB04–PB10`): Camera Capture, YOLOv8-pose Tiling, RAM Disposal, Seat Mapping, Posture/Engagement, EdgeRuntime/AlertManager, Remote Config & CI.
  3. `EPIC-03 Backend Scoring & Reporting` (`PB11–PB13`): Centralized `scoring_service`/`worker`, Parent Reports & Auto-close, Video Accuracy Validation.
  4. `EPIC-04 Teacher Mobile App` (`PB14–PB17`): Class List/Detail, Seating Map Builder, Schedule/Session List, Session Detail & Student Drill-down.
  5. `EPIC-05 Parent Mobile App` (`PB18–PB20`): Parent Home/Multi-Child, Daily Overview & Attendance History, Weekly Timetable & Smart Notifications.
  6. `EPIC-06 Admin Web Portal` (`PB21–PB25`): Account Management & Excel Import, Class/Student/Seating, Camera Snapshot & Seat ROI Drawing, Scheduling & Live Monitoring, School-wide Analytics.
  7. `EPIC-07 Governance, Docs & QA` (`PB26–PB27`): Documentation & End-to-End Integration/Security QA.
- **Khối lượng thực thi 5 Sprints (khớp 100% với `393` thẻ Trello thực tế):**
  - **Sprint 1 (`17/08 – 07/09`):** `105/105` Done | `350h` est / `350h` act.
  - **Sprint 2 (`08/09 – 27/09`):** `106/106` Done | `335h` est / `335h` act.
  - **Sprint 3 (`28/09 – 18/10`):** `86/86` Done | `325h` est / `325h` act.
  - **Sprint 4 (`19/10 – 08/11`):** `63/63` Done | `299h` est / `299h` act.
  - **Sprint 5 (`09/11 – 29/11` — *In Progress*):** `26/33` Done (`7` task active To Do về tối ưu thuật toán & test cuối kỳ) | `150h` est / `116h` act.
  - **Tổng cộng:** **`386 / 393` task Done (98.2%)**, **`1,459h` cam kết**, **`1,425h` thực tế**.
- **`Impediment` (`IMP01`–`IMP08` — Kho vàng để trả lời câu hỏi sự cố thực tế):**
  - `IMP01` (S1 — Done): CPU Edge chạy YOLOv8-pose chỉ đạt ~1–3 FPS → đổi bộ đếm frame cố định sang **thời gian thực (timestamp)** + chia ô (`tile_size=960, overlap=0.2`) + `inference_every_n_frames=2`.
  - `IMP02` (S3 — Done): Lỗi encoding làm hỏng file `session_list_controller.dart` → viết lại sạch chuẩn UTF-8 và chuẩn hóa cấu hình UTF-8 toàn nhóm.
  - `IMP03` (S3 — Done): Lệch tên collection Firestore giữa Web/Mobile/AI (`classes` vs `classes`, `seatmap` vs `seat_map`) → chốt `doc/firestore_schema.json` + `firestore_constants.dart` + script `migrate_schema.py`.
  - `IMP04` (S3 — Done): Rủi ro lộ mật khẩu RTSP & tăng RAM kéo dài → tách `camera_configs` riêng cho Edge, thêm `redact_source()`, dọn buffer `_last_seen` trong `AlertManager`, ép `frame_buffer_size=1`.
  - `IMP05` (S2 — Done): Che khuất học sinh cuối lớp (35–40 HS) & giới hạn cứng 36 ghế trong `SessionModel` → làm chức năng vẽ `seat_regions` ROI trên Web (`SeatRegionModal.jsx`) và gỡ trần 36 học sinh.
  - `IMP06` (S4 — Done): Giáo viên quên kết thúc tiết làm camera chạy mãi & yêu cầu cô lập báo cáo phụ huynh → thêm `close_forgotten_sessions()` (tự đóng sau 30 phút) và subcollection `students/{id}/reports/{session_id}` có test Emulator.
  - `IMP07` (S5 — Ongoing): Lệch nhỏ trong parity & tối ưu độ phức tạp thuật toán chấm điểm khi kiểm chứng trên `120` clip 2.0s (`danh_gia_clip.csv`).
  - `IMP08` (S5 — Ongoing): Kiểm toán trước bảo vệ phát hiện nhánh phụ huynh chưa merge, 2 file rules lệch nhau và lộ mật khẩu RTSP trong schema → đã xử lý sạch secret, hợp nhất root `firestore.rules`, sửa UTF-8 `requirements.txt`, chuẩn hóa CORS/debug.
- **`Retrospective` (5 kỳ hồi cứu Sprint 1–5):** Thể hiện sự trưởng thành rõ rệt của nhóm qua từng Sprint: *S1 (đóng băng schema)* → *S2 (áp dụng pytest CI & Rules Emulator)* → *S3 (chốt hợp đồng Web-Edge & pair programming)* → *S4 (đánh giá định lượng bằng clip 2.0s)* → *S5 (đóng 7 task cuối & nghiệm thu)*.

#### C. Điểm "nhạy cảm" dễ bị Hội đồng hỏi xoáy trong Backlog Excel
- **Tại sao Sprint 5 vẫn còn `7` task ở trạng thái `Not started` (`In Progress`)?** → Đây là minh chứng **trung thực (honesty)** khớp 100% với ngày hiện tại trong kỳ (`26/11/2026`, Sprint 5 kéo dài đến `29/11` và ngày kết thúc dự án là `15/12/2026`): 7 task này là nhóm tối ưu hiệu năng tuyến tính, kiểm thử độ chính xác clip cuối cùng và kiểm thử E2E Web, không ảnh hưởng chức năng cốt lõi đã hoàn thành từ S1–S4.

---

## PHẦN 3: LUỒNG DỮ LIỆU & CƠ CHẾ HOẠT ĐỘNG TỪ A–Z (SYSTEM WALKTHROUGH — KỊCH BẢN KỂ CHUYỆN 3 PHÚT)

> **Mẹo trình bày cho Leader:** Khi demo, đừng chỉ click từng màn hình rời rạc. Hãy kể một **câu chuyện xuyên suốt 6 chặng** theo đường đi của một khung hình camera cho tới khi phụ huynh nhìn thấy báo cáo trên điện thoại!

```mermaid
flowchart LR
    CAM["1. IP / RTSP Camera<br/>(10 FPS, Local LAN)"] -->|"Frame vào RAM<br/>(buffer=1)"| EDGE["2. Edge AI Node<br/>edge_runtime.py<br/>pose_detector.py"]
    EDGE -->|"Trích 17 COCO keypoints<br/>+ Gán mã ghế S01..Snn"| WIPE["3. Privacy Guard<br/>frame_lifecycle.py<br/>dispose_frame() -> fill(0)"]
    EDGE -->|"Mỗi 10s: JSON siêu nhẹ<br/>(0% ảnh/mặt/tên HS)"| FS[("4. Cloud Firestore<br/>session_windows<br/>sessions/{id}/alerts<br/>edge_nodes")]
    FS -->|"Tính điểm 0-100<br/>& tạo báo cáo"| BE["5. Flask Backend<br/>scoring_service.py<br/>scoring_worker.py<br/>monitoring_service.py"]
    BE -->|"Ghi kết quả chuẩn"| FS2[("Cloud Firestore<br/>session_results<br/>session_evaluations<br/>students/{id}/reports")]
    FS2 -->|"RBAC HTTPS/Firestore"| WEB["6a. Admin Web Portal<br/>SessionMonitorModal.jsx"]
    FS2 -->|"RBAC Firestore"| MOB["6b. Flutter Mobile<br/>Teacher App &<br/>parent_service.dart"]
```

### Kịch bản thuyết trình 6 chặng (dành cho 3 phút Demo)

- **Chặng 1 — Chuẩn bị lớp học & Vẽ vùng ghế (Pre-session Setup — 30 giây):**
  - Trước buổi học, Giáo viên (trên Flutter `seating_manager/`) hoặc Admin (trên Web) xếp sơ đồ chỗ ngồi (`classes/{id}.seat_map`).
  - Admin mở trang Quản lý Camera (`CameraManagementPanel.jsx` → `SeatRegionModal.jsx`), chụp 1 ảnh test snapshot cục bộ để khoanh tọa độ pixel cho từng ghế `S01..Snn` rồi lưu tọa độ số vào `seat_regions/{camera_id}` (ảnh chụp thử không lưu trữ dài hạn).
  - Admin bấm **"Bắt đầu giám sát"** trên `SessionMonitorModal.jsx`. Hàm `check_start()` trong `backend/services/monitoring_service.py` kiểm tra 3 điều kiện: lớp không bận, đã có sơ đồ ghế hợp lệ (`1–50` hàng/cột), và Edge Node đang online (`edge_nodes` có heartbeat trong vòng `30s`). Ngay lúc đó, Backend **đóng băng danh sách học sinh theo ghế** vào subcollection riêng `sessions/{id}/monitored_students/{seat_id}` — tách biệt hoàn toàn khỏi quyền đọc của Edge Node!

- **Chặng 2 — Thu nhận & Suy luận AI tại Biên (Edge Inference — 35 giây):**
  - `EdgeRuntime` (`camera-ai/src/pipeline/edge_runtime.py`) liên tục lắng nghe trạng thái `sessions` qua Firestore Listener. Thấy phiên chuyển sang `running` (và nằm trong khung giờ lịch học), `EdgeRuntime` khởi chạy `CaptureWorker` kết nối camera RTSP (thông số đăng nhập lấy từ `camera_configs`, mật khẩu được che khỏi mọi file log bằng `redact_source()`).
  - Khung hình đi qua `FrameBuffer` dung lượng đúng **1 slot** (*drop-oldest* để không bao giờ bị trễ dồn hay tràn RAM).
  - `PoseDetector` (`camera-ai/src/detection/pose_detector.py`) chạy `YOLOv8-pose` (hỗ trợ chế độ *tiled inference* `tile_size=960, tile_overlap=0.2` cho lớp đông/hàng cuối) trích xuất **17 điểm khung xương COCO** của từng người trong khung hình.

- **Chặng 3 — Ánh xạ Ghế Ẩn Danh & Tiêu Hủy Khung Hình (Anonymization & RAM Disposal — 30 giây):**
  - `SeatMapper` ghép mỗi bộ khung xương vào đúng ô ghế `S01..Snn` từ `seat_regions`.
  - `PostureMonitor`, `BackTurnDetector` và `SideConversationDetector` phân tích góc đầu/vai/thân theo **thời gian thực (giây)** để phân loại `normal`, `slumping`, `head_drop`, `back_turn`, `side_conversation`.
  - **Chốt chặn bảo mật quan trọng nhất:** Ngay sau khi xong bước suy luận của khung hình, `edge_runtime.py` gọi `dispose_frame(frame)` trong `camera-ai/src/privacy/frame_lifecycle.py` → `wipe_image()` điền `0` đè toàn bộ mảng pixel trong RAM rồi hủy tham chiếu. Ảnh thô chấm dứt vòng đời vĩnh viễn tại đây!

- **Chặng 4 — Đồng bộ Metadata Siêu Nhẹ & Khử Trùng Lặp Cảnh Báo (Sync — 25 giây):**
  - Cứ mỗi **10 giây (`RESULT_INTERVAL_SEC = 10.0`)**, `FirestoreSink` chỉ đẩy 1 document JSON tổng hợp thời lượng tư thế của các ghế (`normal_sec`, `slumping_sec`, `head_drop_sec`) vào `session_windows`.
  - Khi phát hiện hành vi kéo dài vượt ngưỡng (ví dụ cúi đầu ngủ gật liên tục), `AlertManager` áp dụng cơ chế chống spam (*deduplication & cooldown*) trước khi ghi sự kiện vào `sessions/{id}/alerts`.
  - Song song, cứ 10 giây Edge Node gửi `EdgeHeartbeat` (trạng thái, FPS thực tế, `camera_ok`) lên `edge_nodes/{camera_id}`.

- **Chặng 5 — Chấm Điểm Tập Trung & An Toàn Vận Hành (Backend Scoring & Safeguards — 30 giây):**
  - `backend/jobs/scoring_worker.py` đọc các gói `session_windows` và gọi `backend/services/scoring_service.py` (`compute_session_scores()`):
    - Tính điểm trượt 60 giây (`concentration`) và điểm toàn phiên (`avg_concentration`) theo công thức $\text{round}(100 \times \frac{n + 0.5s}{n + s + h})$.
    - Phân loại trạng thái 4 mức (`focused`, `distracted`, `drowsy`, `away`) và ghi kết quả vào `session_results/{session_id}` + `session_evaluations/{session_id}_{seat_id}`.
  - Khi tiết học kết thúc (hoặc nếu giáo viên quên tắt, job `close_forgotten_sessions()` sẽ tự động đóng sau **30 phút** kể từ giờ hết tiết UTC+7 để camera không quay ngoài giờ học), `backend/jobs/parent_reports.py` ghép `session_evaluations` với subcollection `monitored_students` để xuất báo cáo riêng biệt cho từng học sinh vào `students/{student_id}/reports/{session_id}`.

- **Chặng 6 — Hiển thị Đa Nền Tảng Theo Phân Quyền RBAC (Multi-Role Consumption — 30 giây):**
  - **Admin Web (`SessionMonitorModal.jsx`):** Polling 10 giây/lần qua `/api/admin/schedules/{id}/monitoring`, xem bản đồ màu từng ghế theo thời gian thực, điều khiển Tạm dừng / Kết thúc tiết và Xác nhận (`acknowledged`) / Bỏ qua (`dismissed`) cảnh báo.
  - **Teacher Mobile App (Flutter):** Xem lịch dạy, danh sách phiên học, điểm tập trung tổng quan của lớp và chạm vào từng học sinh (`StudentDetailBottomSheet`) để xem chi tiết.
  - **Parent Mobile App (`lib/core/services/parent_service.dart`):** Hàm `watchChildren()` chỉ truy vấn đúng học sinh có `parent_id == uid` (hoặc `parent_email`), đọc báo cáo riêng từ `students/{id}/reports`. Nhờ `firestore.rules`, phụ huynh **tuyệt đối không thể đọc chéo dữ liệu của học sinh khác hay của cả lớp**.

---

## PHẦN 4: BỘ 12 CÂU HỎI PHẢN BIỆN "SẮC BÉN" TỪ HỘI ĐỒNG & CÁCH TRẢ LỜI GHI ĐIỂM

---

### Câu 1: *"Các em nói không lưu hình ảnh/video học sinh — lấy gì chứng minh là hệ thống không lén lưu hoặc gửi ảnh lên Cloud?"*
- **Ý đồ hội đồng:** Kiểm tra xem *Privacy-by-Design* là nói suông trên slide hay thật sự được thực thi trong kiến trúc, code và bảo mật.
- **Trả lời ghi điểm (Tiếng Việt):**
  1. **Về kiến trúc & Cloud:** Hệ thống hoàn toàn **không kích hoạt hay dùng Firebase Cloud Storage** cho luồng camera. Trong [doc/firestore_schema.json](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/doc/firestore_schema.json) và [firestore.rules](file:///c:/Users/Lenovo/Documents/pcv/pcv_main/firestore.rules), mọi document Edge Node được phép ghi (`session_windows`, `session_results`, `alerts`, `edge_nodes`) đều bị **siết allowlist trường dữ liệu** — chỉ cho phép số và chuỗi trạng thái, chặn mọi payload ảnh/base64.
  2. **Về mã nguồn Edge:** Trong `camera-ai/src/capture/frame_buffer.py`, bộ đệm chỉ giữ tối đa **1 khung hình trong RAM**; ngay sau khi `PoseDetector` trích xuất xong 17 tọa độ xương, `edge_runtime.py` gọi `dispose_frame()` → `wipe_image()` (`image.fill(0)`) trong `frame_lifecycle.py` để ghi đè `0` lên buffer pixel và bỏ tham chiếu. Không có bất kỳ lời gọi ghi đĩa nào trong pipeline sản xuất, và toàn bộ điều này được kiểm chứng tự động bằng bộ unit test `test_privacy_guards.py` và `test_privacy_anonymize.py`.
  3. **Về tính trung thực kỹ thuật (cộng điểm mạnh):** Nhóm cũng ghi chú rõ trong docstring của `frame_lifecycle.py` rằng `image.fill(0)` là xóa mức best-effort trên bộ nhớ NumPy/Python (vẫn phụ thuộc phần nào vào GC của runtime/GPU), nên lớp bảo vệ chắc chắn nhất là **tách biệt vật lý tại biên + không tồn tại đường truyền/kho lưu ảnh ra ngoài**.
- **Câu chốt tiếng Anh:**
  > *"Privacy-by-Design is enforced at three layers: single-slot RAM buffering with `dispose_frame()` zero-overwriting on the Edge, strict Firestore Security Rules field allowlists that reject non-scalar payloads, and automated `test_privacy_guards.py` checks in CI—ensuring zero raw frames ever hit disk or Cloud Storage."*

---

### Câu 2: *"Lớp học Việt Nam rất đông (35–50 học sinh), học sinh bàn trên che khuất bàn dưới (occlusion) và người ngồi cuối lớp rất nhỏ trên khung hình — AI của nhóm xử lý thế nào?"*
- **Ý đồ hội đồng:** Thử xem nhóm đã đụng thực tế lớp học chưa hay chỉ demo 1 người ngồi trước webcam.
- **Trả lời ghi điểm (Tiếng Việt):**
  - Nhóm đã gặp trực tiếp bài toán này ở Sprint 2 (`IMP05`) và xử lý bằng **3 kỹ thuật phối hợp**:
    1. **Chia ô suy luận (*Tiled Inference*) trong `PoseDetector` (`pose_detector.py`):** Thay vì ép cả khung hình 1080p/4K xuống kích thước mặc định 640px (làm học sinh cuối lớp chỉ còn vài chục pixel nên model bỏ sót), nhóm tăng `image_size=960` và chia khung hình thành các ô giao nhau (`tile_size=960`, `tile_overlap=0.2`), chạy YOLOv8-pose trên từng ô rồi gộp các pose trùng vùng giao bằng IoU.
    2. **Vẽ vùng ghế thực theo góc nhìn phối cảnh (*Browser-Drawn `seat_regions` ROI*):** Admin vẽ trực tiếp tọa độ từng ô ghế trên ảnh góc camera thực (`SeatRegionModal.jsx`), giúp ánh xạ chính xác cả hàng ghế xa nhỏ lẫn hàng ghế gần to thay vì chia lưới đều giả định.
    3. **Kiểm chứng thực nghiệm:** Nhóm không chỉ dùng bộ dữ liệu giả lập (`generate_synthetic_classroom.py`) mà còn cắt **120 đoạn clip 2.0 giây theo từng ghế thật** (`danh_gia_clip.csv`) để đánh giá độ chính xác thực tế và gỡ bỏ giới hạn cứng 36 ghế trong `SessionModel`.
- **Câu chốt tiếng Anh:**
  > *"To handle back-row scale and occlusion in 40-student classrooms, we combine overlapping tiled inference (`tile_size=960, overlap=0.2`) inside `PoseDetector` with perspective-accurate `seat_regions` ROIs drawn on the actual classroom camera view."*

---

### Câu 3: *"Tại sao nhóm chọn `YOLOv8-pose` thay vì `MediaPipe Pose`, và chọn `Cloud Firestore` + `Flask` thay vì `Realtime Database` hay `PostgreSQL`?"*
- **Ý đồ hội đồng:** Kiểm tra tư duy đánh đổi kiến trúc (*Architectural Trade-offs*).
- **Trả lời ghi điểm (Tiếng Việt):**
  1. **Tại sao `YOLOv8-pose` thay vì `MediaPipe Pose`:** Nhóm đã benchmark ngay Sprint 1 và phát hiện một giới hạn chí mạng của MediaPipe Pose Landmarker (xác nhận từ chính issue `#5842` của Google): dù có tham số `num_poses`, mô hình gốc của MediaPipe chỉ tối ưu cho **1 người**, khi vào lớp 30–40 học sinh chất lượng tụt mạnh. Ngược lại, **YOLOv8-pose** thiết kế gốc theo kiến trúc phát hiện đa đối tượng (huấn luyện trên 156,165 người của COCO-Pose), xuất tọa độ pixel trực tiếp cho hàng chục học sinh trong cùng 1 khung hình.
  2. **Tại sao `Cloud Firestore` thay vì `Realtime Database` / `PostgreSQL`:** Hệ thống có 3 nền tảng khác nhau (*Edge Python, Web React, Mobile Flutter*) cần đồng bộ trạng thái phiên học và cảnh báo theo **thời gian thực (Real-time Listeners)** mà không phải tự dựng cụm WebSocket/Redis phức tạp. Firestore mạnh hơn Realtime Database ở khả năng truy vấn phức hợp, phân cấp subcollection cô lập quyền truy cập (`students/{id}/reports`, `sessions/{id}/monitored_students`) và viết Security Rules chi tiết theo từng field.
  3. **Tại sao `Python Flask` cho Backend:** Đồng nhất hoàn toàn ngôn ngữ Python với tầng `camera-ai/`, cho phép **chia sẻ thẳng công thức tính điểm** (`scoring_service.py`) và chạy **contract test chéo** (`test_edge_contract.py`, `test_scoring_parity.py`) giữa Web Backend và EdgeRuntime trên cùng 1 fake Firestore.
- **Câu chốt tiếng Anh:**
  > *"We pivoted from MediaPipe to YOLOv8-pose because classroom monitoring is inherently multi-person—YOLOv8-pose natively detects 30–40 poses per frame—while Firestore plus Flask gives us real-time listeners, subcollection-level RBAC isolation, and 100% Python parity between the Edge node and centralized scoring."*

---

### Câu 4: *"Máy tính tại lớp yếu, FPS tụt xuống 2–3 FPS hoặc đột ngột mất mạng Internet giữa tiết thì hệ thống xử lý thế nào? Có sập hay sai số liệu không?"*
- **Ý đồ hội đồng:** Kiểm tra khả năng chịu lỗi (*Fault Tolerance / Edge Cases*) trong môi trường thực tế (`IMP01`, `IMP04`, `IMP06`).
- **Trả lời ghi điểm (Tiếng Việt):**
  1. **Khi FPS thấp / không ổn định:** Trong `posture_monitor.py` và `edge_runtime.py`, mọi ngưỡng phát hiện (gục đầu, rời chỗ) đều tính theo **thời gian thực (`clock_sec` / timestamp)** thay vì đếm số frame cố định, đồng thời giới hạn bước nhảy thời gian `MAX_FRAME_GAP_SEC = 5.0s` để lúc tạm dừng hoặc camera giật không bị cộng dồn sai vào thời lượng tập trung.
  2. **Khi mất camera tạm thời:** `CaptureWorker` tự động kết nối lại sau `CAMERA_RETRY_SEC = 10.0s`, cập nhật trạng thái `unavailable` lên `edge_nodes` để Admin thấy ngay trên `SessionMonitorModal.jsx`.
  3. **Khi Edge mất mạng lúc kết thúc tiết:** `monitoring_service.py` thiết lập cửa sổ chờ `FINALIZE_WAIT_SEC = 1800s` (30 phút) ở trạng thái `pending` để Edge đồng bộ nốt dữ liệu khi có mạng lại; quá 30 phút hệ thống đánh dấu rõ là `partial` (*dữ liệu một phần do gián đoạn*) thay vì báo cáo số liệu sai lệch như thể đầy đủ.
  4. **Khi giáo viên quên bấm kết thúc tiết:** Job `close_forgotten_sessions()` tự động đóng tiết sau **`FORGOTTEN_AFTER_SEC = 1800s` (30 phút)** tính từ giờ kết thúc theo thời khóa biểu (múi giờ `UTC+7`), buộc Edge tắt camera ngay lập tức để không bao giờ ghi hình ngoài giờ học.
- **Câu chốt tiếng Anh:**
  > *"Our runtime is timestamp-driven rather than frame-count-driven, caps pause gaps at 5 seconds, auto-closes forgotten sessions 30 minutes after schedule end via `close_forgotten_sessions()`, and explicitly flags interrupted sessions as `partial` instead of silently publishing distorted analytics."*

---

### Câu 5: *"Giả sử Edge Node bị hack hoặc có kẻ lấy được key của Edge, họ có biết ghế `S05` là học sinh nào hay đọc trộm dữ liệu lớp khác được không?"*
- **Ý đồ hội đồng:** Kiểm tra chiều sâu thiết kế bảo mật (Security Architecture & Least Privilege).
- **Trả lời ghi điểm (Tiếng Việt):**
  - **Không!** Nhóm áp dụng nguyên tắc **Đặc quyền tối thiểu (Principle of Least Privilege)** ở cả cấu trúc dữ liệu lẫn `firestore.rules`:
    1. **Không thấy danh tính học sinh:** Ánh xạ `seat_id → student_id` của phiên học được tách riêng vào subcollection `sessions/{id}/monitored_students/{seat_id}` thay vì nhét vào document `sessions/{id}`. Edge Node chỉ có quyền nghe `sessions/{id}` (biết `status: running/paused`), bị **chặn đọc** `monitored_students`, `students`, `parents` và `teachers`.
    2. **Cô lập theo từng Camera/Node:** `firestore.rules` ràng buộc `edge_node` chỉ được ghi vào đúng `edge_nodes/{camera_id}` của chính mình và chỉ được đọc `camera_configs/{camera_id}` của riêng mình; đồng thời mật khẩu RTSP không bao giờ được lưu trong collection chung `cameras` hay ghi ra log (`redact_source()`).
- **Câu chốt tiếng Anh:**
  > *"Even if an Edge Node were compromised, it operates under Zero-Knowledge separation: it only sees anonymous seat IDs (`S01..Snn`), while student identity mappings live in the restricted `monitored_students` subcollection blocked by Firestore Security Rules."*

---

### Câu 6: *"Tại sao công thức chấm điểm lại tính `slumping` (gục nhẹ/cúi người) là `0.5` (`SLUMP_CREDIT = 0.5`) thay vì `0`? Có bất công với học sinh đang cúi xuống ghi chép bài không?"*
- **Ý đồ hội đồng:** Kiểm tra tư duy miền nghiệp vụ sư phạm & tính khoa học của thuật toán chấm điểm (`scoring_service.py`).
- **Trả lời ghi điểm (Tiếng Việt):**
  - Chính vì nhận ra học sinh **cúi đầu ghi chép (`cui_dau_viet`)** có góc nghiêng thân gần giống tư thế hơi chùng người (`slumping`), nhóm **không phạt về 0 điểm** mà phân tách thành 3 mức:
    - `normal` (ngồi thẳng/hướng bảng): **1.0 tín chỉ** (100%).
    - `slumping` (chùng/cúi nhẹ, bao gồm lúc cúi viết): **0.5 tín chỉ (`SLUMP_CREDIT = 0.5`)** — giảm thiểu đáng kể cảnh báo giả (*false positives*).
    - `head_drop` (gục hẳn đầu xuống bàn kéo dài): **0.0 tín chỉ**.
  - Ngoài ra, nhóm **tách biệt điểm live trượt 60 giây** (6 cửa sổ `session_windows` gần nhất) để giáo viên thấy biến động tức thì, với **điểm trung bình cả buổi (`avg_concentration`)** để đánh giá công bằng tổng thể; và trong Proposal đã khẳng định hệ thống chỉ là công cụ tham khảo hỗ trợ sư phạm, không dùng để chấm điểm kỷ luật tự động.
- **Câu chốt tiếng Anh:**
  > *"Assigning `SLUMP_CREDIT = 0.5` intentionally avoids penalizing note-taking students as asleep; only sustained `head_drop` receives zero credit, and final reports rely on full-session `avg_concentration` as a teacher decision-support signal, never an automated grade."*

---

### Câu 7: *"Tại sao ở bản Release v1.2, `UC04` (bật/tắt phiên), `UC09` (xử lý cảnh báo) lại chạy trên Web Admin chứ chưa đẩy Push Notification FCM lên Mobile Giáo viên, và `UC11` (xuất PDF/Excel) lại để ở Phase 2?"*
- **Ý đồ hội đồng:** Kiểm tra khả năng quản trị phạm vi (*Scope Management*) và tính trung thực khi đối chiếu thiết kế với sản phẩm thật.
- **Trả lời ghi điểm (Tiếng Việt):**
  - Trong khuôn khổ 1 học kỳ Capstone 1 (15 tuần thực thi, 5 sinh viên), nhóm áp dụng chiến lược **ưu tiên rủi ro kỹ thuật cao nhất trước (Risk-First Prioritization)**: dồn lực hoàn thiện 100% luồng lõi khép kín từ đầu đến cuối (*Camera RTSP → Edge YOLOv8-pose → Privacy RAM Disposal → Seat ROI trên Web → Centralized Scoring → Isolated Parent Reports + 419 Automated Tests*).
  - Do đó, nhóm đã hoàn thiện đầy đủ điều khiển vòng đời phiên (`UC04`) và xử lý cảnh báo (`UC09`: `acknowledged`/`dismissed`) ngay trên **Admin Web Portal (`SessionMonitorModal.jsx`)** kết nối thực với Edge AI, và ghi nhận minh bạch trong **`Implementation Scope Note (v1.1)`** tại tài liệu Architecture Design rằng **Mobile Teacher FCM Push** và **xuất file PDF/Excel (`UC11`)** được xếp vào Phase 2 (dữ liệu nguồn `session_results` & `session_evaluations` đã sẵn sàng, chỉ cần nối thêm tầng FCM trigger và thư viện render file).
- **Câu chốt tiếng Anh:**
  > *"Following risk-first prioritization, Release v1.2 delivers the complete end-to-end Privacy-by-Design Edge-to-Cloud pipeline with full `UC04`/`UC09` control on the Web Admin Portal, while explicitly scoping Mobile FCM push and PDF/Excel export (`UC11`) as low-risk Phase 2 extensions."*

---

### Câu 8: *"Tại sao có sự khác nhau giữa 3 Sprint trong Project Plan và 5 Sprint trong Trello/Excel Backlog? Nhóm có bị vỡ kế hoạch không?"*
- **Ý đồ hội đồng:** Kiểm tra sự nhất quán tài liệu & hiểu biết thực chất về Agile/Scrum.
- **Trả lời ghi điểm (Tiếng Việt):**
  - **Nhóm không hề vỡ kế hoạch — tiến độ thực tế vẫn khớp chính xác khung `15/08/2026 – 15/12/2026` và tiêu thụ `1,425h / 1,700h` ngân sách (83.8%).**
  - Project Plan đầu kỳ hoạch định **3 mốc bàn giao Release vĩ mô** (`v1.0 Foundation`, `v1.1 Core AI`, `v1.2 Integration & Refinement`, mỗi mốc dài 4–6 tuần). Trong quá trình thi công thực tế, Scrum Team chia nhỏ lại thành **5 Sprint nhịp cố định 3 tuần (15 ngày làm việc/Sprint)** theo đúng best practice của Scrum để Burn Down Chart phản ánh sát tiến độ, phát hiện sớm trở ngại (`IMP01–IMP08`) và tổ chức 5 buổi Retrospective cải tiến liên tục. Bảng đối chiếu 1–1 giữa 5 Sprint Trello và 3 mốc Release được trình bày rõ ngay tại sheet `Main` của Excel.
- **Câu chốt tiếng Anh:**
  > *"We kept the exact 3 macro release milestones (`v1.0–v1.2`) and `15 Aug – 15 Dec 2026` timeline from the Project Plan, while executing in five 3-week Scrum sprints (`393` Trello tasks, `1,425 / 1,700` budget hours) for tighter velocity tracking and faster retrospectives."*

---

### Câu 9: *"Tại sao nhóm vừa chấm điểm ở Edge (`camera-ai`) vừa có `scoring_service.py` ở Backend? Như vậy có bị trùng lặp logic và lệch điểm không?"*
- **Ý đồ hội đồng:** Kiểm tra hiểu biết sâu về thiết kế hệ thống phân tán và kiểm thử đồng nhất (*Parity Testing*).
- **Trả lời ghi điểm (Tiếng Việt):**
  - Đây là bước tiến hóa kiến trúc có chủ đích ở Sprint 4 (`PB11`):
    - Ban đầu Edge AI tự tính điểm cục bộ. Tuy nhiên khi cần tinh chỉnh trọng số (`SLUMP_CREDIT`) hoặc tính lại điểm sau khi kết thúc tiết (kể cả khi 1 tiết chạy thành nhiều `run` do gián đoạn), việc cập nhật code lên hàng chục máy Edge rất tốn công.
    - Nhóm đã tách Edge AI chỉ chịu trách nhiệm ghi **dữ liệu thời lượng tư thế gốc theo cửa sổ 10 giây (`session_windows`)**, còn `backend/services/scoring_service.py` & `scoring_worker.py` đóng vai trò **bộ chấm điểm tập trung (Centralized Scoring Engine)** — dễ hiệu chỉnh công thức và tính lại lịch sử tức thì.
    - Để đảm bảo **không bao giờ lệch công thức** giữa Edge và Backend, nhóm đã viết hẳn file kiểm thử **`backend/tests/test_scoring_parity.py`** chạy đối khớp song song 2 bên trên cùng dữ liệu đầu vào (đều PASS trong `115/115` backend tests).
- **Câu chốt tiếng Anh:**
  > *"Moving scoring into `scoring_service.py` over 10-second `session_windows` lets us tune weights or recompute interrupted multi-run sessions centrally without redeploying Edge nodes, while `test_scoring_parity.py` guarantees mathematical parity between Edge and Backend."*

---

### Câu 10: *"Làm sao Phụ huynh chỉ xem được đúng con mình, kể cả khi nhà trường thêm học sinh trước rồi phụ huynh mới tạo tài khoản đăng nhập lần đầu?"*
- **Ý đồ hội đồng:** Kiểm tra xử lý tình huống nghiệp vụ thực tế (*Onboarding Flow*) và bảo mật phân quyền dữ liệu nhạy cảm.
- **Trả lời ghi điểm (Tiếng Việt):**
  - Nhóm xử lý mượt tình huống này trong `lib/core/services/parent_service.dart` (`watchChildren()`) kết hợp `firestore.rules`:
    - Khi Admin thêm học sinh trên Web (hoặc import hàng loạt từ Excel), hệ thống gắn `parent_email` (và `parent_id` khi đã liên kết).
    - Khi phụ huynh đăng nhập lần đầu bằng tài khoản Google/Email khớp `parent_email`, `watchChildren()` lắng nghe thời gian thực theo cả `parent_id == uid` lẫn `parent_email == email`, đồng thời hỗ trợ **một phụ huynh theo dõi nhiều con** qua màn hình `SwitchAccountScreen`.
    - Ở tầng bảo mật CSDL, báo cáo học tập của từng em được lưu tại subcollection riêng `students/{student_id}/reports/{session_id}` và được bảo vệ bằng `firestore.rules` (có bộ test tự động trên Firebase Emulator `camera-ai/rules-tests/firestore_rules.test.mjs`) đảm bảo Phụ huynh A gọi thẳng API với `student_id` của Phụ huynh B cũng bị Firestore từ chối `PERMISSION_DENIED`.
- **Câu chốt tiếng Anh:**
  > *"Parent-child linking supports both UID and pre-registered `parent_email` onboarding with multi-child switching, while Emulator-tested Firestore Security Rules enforce strict isolation on `students/{id}/reports` so cross-student queries are denied at the database layer."*

---

### Câu 11: *"Nhóm đã kiểm thử hệ thống như thế nào để tự tin đưa ra bảo vệ? Số liệu kiểm thử cụ thể là gì?"*
- **Ý đồ hội đồng:** Kiểm tra năng lực Đảm bảo Chất lượng Phần mềm (SQA & Automated Testing).
- **Trả lời ghi điểm (Tiếng Việt):**
  - Nhóm xây dựng chiến lược kiểm thử **4 tầng hoàn toàn tự động** chạy trên GitHub Actions (`.github/workflows/camera-ai-ci.yml` và `web-ci.yml`):
    1. **Edge AI Unit & Integration Tests (`camera-ai/tests`):** **`304 / 304` test PASS** — kiểm tra từ capture đa luồng, buffer 1-slot, `PoseDetector` (kể cả tiled mode), `SeatMapper`, `PostureMonitor`, `AlertManager`, `EdgeRuntime`, đến các rào chắn Privacy (`test_privacy_guards.py`).
    2. **Backend API, Scoring Parity & Web-Edge Contract Tests (`backend/tests`):** **`115 / 115` test PASS** — gồm `test_edge_contract.py` chạy **EdgeRuntime thật + Flask API thật trên cùng FakeFirestore**, `test_scoring_parity.py`, và `TestClipDataDriven` chạy kiểm chứng không lỗi/không `NaN` trên **120 mẫu clip thực tế (`danh_gia_clip.csv`)**.
    3. **Security Rules Emulator Tests (`camera-ai/rules-tests`):** Chạy trên Firebase Firestore Emulator kiểm thử trực tiếp quyền đọc/ghi hợp lệ và trái phép của 4 vai trò.
    4. **Frontend Production Build & Offline E2E Demo:** `npm run build` sạch trên CI và `backend/tests/demo_server.py` cho phép chạy demo offline toàn bộ Web Admin nối trực tiếp Edge AI mà không phụ thuộc mạng trường.
- **Câu chốt tiếng Anh:**
  > *"Quality is backed by 419 passing automated tests (`304` Edge AI + `115` Backend/Contract/Data-Driven tests on 120 real clip samples), Firestore Emulator security rule tests, and two green GitHub Actions CI pipelines."*

---

### Câu 12: *"Với vai trò Team Leader, em đánh giá thế nào về tiến độ & sự chênh lệch số lượng commit Git giữa 5 thành viên (ví dụ Huy rất nhiều commit còn Danh/Ngân/Đạt ít commit hơn)?"*
- **Ý đồ hội đồng:** Kiểm tra năng lực quản lý nhóm thực chất của Team Leader (câu hỏi rất hay xuất hiện ở phần chấm điểm cá nhân).
- **Trả lời ghi điểm (Tiếng Việt):**
  - Không đánh giá thành viên chỉ qua **số lượng commit đơn thuần**, mà đối chiếu song song **3 chỉ số: Khối lượng task hoàn thành trên Trello/Excel + Số dòng code ứng dụng thực chất + Độ khó kỹ thuật & công việc tài liệu**:
    - **Nguyễn Thế Huy (`63` commits, `+21k` LOC, `305h`):** Gánh lõi kỹ thuật khó nhất (Edge AI YOLOv8-pose, Privacy, 304 tests, CI) với kỷ luật commit nhỏ, liên tục.
    - **Trần Công Danh (`8` commits, `+35.7k` LOC, `300h`):** Số commit ít vì thói quen gom code theo tuần/sprint, nhưng thực tế đóng góp **38.3% tổng số dòng code ứng dụng** (gánh toàn bộ React.js Web Admin + Flask Backend API) và kiêm Thư ký nhóm.
    - **Nguyễn Văn Chinh (`21` commits, `+18k` LOC, `274h`):** Gánh Teacher Mobile App, điều phối Scrum/PO, ghép nhánh toàn đội, đồng hành làm Scoring Parity & đánh giá 120 clip thật Sprint 5.
    - **Hoàng Tiến Đạt (`13` commits, `+14.7k` LOC, `267h`, `83/83` solo task Done):** Chủ lực thiết kế Firestore Schema v1→v3, Mobile Auth và toàn bộ Seating Map Engine.
    - **Nguyễn Phương Ngân (`9` commits, `+3.85k` LOC, `279h`, `81/81` task Done):** Gánh trọn luồng Parent Mobile App, viết unit test liên kết phụ huynh (`parent_link_test.dart`), đồng thời đảm nhiệm vai trò **Technical Writer** (biên soạn hồ sơ Proposal/Docs) và làm cặp 13 task Mobile với Leader (khi gộp vào nhánh chung thì commit hiển thị dưới tên Leader).
  - *Kết luận quản trị:* Cả 5 thành viên đều có sản phẩm đóng góp rõ ràng, tỷ lệ giờ công trên Backlog cân bằng (`18.7%–21.4%`), và nhóm đã rút kinh nghiệm ở Retrospective về việc chia nhỏ commit hơn trong giai đoạn cuối.
- **Câu chốt tiếng Anh:**
  > *"Raw commit count alone can be misleading—for example, our Web Full-Stack lead committed in weekly batches yet authored 38.3% of clean application code, while our Parent App developer also led technical documentation and paired on 13 mobile tasks merged through the integration branch. Cross-checking Trello, clean LOC, and technical complexity confirms solid, verifiable delivery from all five members."*

---

## CHECKLIST 60 GIÂY TRƯỚC KHI BƯỚC VÀO PHÒNG BẢO VỆ (DÀNH CHO LEADER)

1. **Nhớ 6 con số vàng:** `CMU-SE 450` | `15 Aug – 15 Dec 2026` | `1,700h` ngân sách (`$1,950`) vs `1,459h` cam kết / `1,425h` thực tế | `27` User Stories (`PB01–PB27`) | `393` Trello tasks (`386` Done, `7` Sprint 5 active) | **`419 / 419` Automated Tests PASS** (`304` Camera-AI + `115` Backend).
2. **Nhớ 5 tên hàm/file "át chủ bài" để bật code chứng minh ngay nếu hội đồng hỏi:**
   - Bảo mật xóa RAM: `camera-ai/src/privacy/frame_lifecycle.py` → `dispose_frame()` / `wipe_image()`
   - AI đa người & chống che khuất: `camera-ai/src/detection/pose_detector.py` → `PoseDetector(tile_size=960, tile_overlap=0.2)`
   - Công thức tính điểm 0–100: `backend/services/scoring_service.py` → `compute_score_from_durations()` (`SLUMP_CREDIT = 0.5`)
   - Tự tắt tiết quên đóng & tách danh tính: `backend/services/monitoring_service.py` → `close_forgotten_sessions()` & `monitored_students`
   - Cô lập phụ huynh: `lib/core/services/parent_service.dart` → `watchChildren()` + `firestore.rules`
3. **Phương án dự phòng Demo:** Nếu mạng phòng bảo vệ yếu, kích hoạt ngay `backend/tests/demo_server.py` (offline browser demo nối Web Admin trực tiếp với `EdgeRuntime` thật) — vừa chứng minh năng lực kỹ thuật, vừa không bao giờ chết demo vì Wi-Fi!
