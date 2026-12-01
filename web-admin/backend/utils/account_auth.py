"""
Account Auth & Email Notification Utility (Google Sign-In Role Provisioning)
Quản lý cấp quyền truy cập bằng Gmail (Google Sign-In) cho Giáo viên (teachers) và Phụ huynh (parents):
- Tạo hoặc liên kết user trong Firebase Authentication theo Gmail (không cần đặt mật khẩu).
- Gán Custom Claims phân quyền (role / roles: teacher, parent, hoặc cả hai nếu giáo viên có con học tại trường).
- Gửi email thông báo đã cấp quyền truy cập ứng dụng EduTrack Vision (không cần link đổi mật khẩu).
"""

import logging
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from firebase_admin import auth
from werkzeug.security import check_password_hash, generate_password_hash

logger = logging.getLogger(__name__)


def hash_password(password: str) -> str:
    return generate_password_hash(str(password), method="pbkdf2:sha256")


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or password is None:
        return False
    try:
        return check_password_hash(password_hash, str(password))
    except Exception:
        return False


def validate_new_password(password: str):
    pwd = str(password or "")
    if len(pwd) <= 8:
        return False, "Mật khẩu mới phải có trên 8 ký tự (từ 9 ký tự trở lên)."
    if not re.search(r"\d", pwd):
        return False, "Mật khẩu mới phải chứa ít nhất 1 chữ số (0-9)."
    if not re.search(r"[^A-Za-z0-9\s]", pwd):
        return False, "Mật khẩu mới phải chứa ít nhất 1 ký tự đặc biệt (ví dụ: !@#$%^&*)."
    return True, ""


def grant_google_role_access(email: str, name: str = "", roles=None):
    """
    Cấp quyền truy cập Firebase Authentication cho tài khoản Gmail với vai trò tương ứng:
    - Nếu Gmail chưa có trong Firebase Auth: tạo user mới theo Gmail (đăng nhập bằng Google Sign-In).
    - Nếu Gmail đã tồn tại: giữ nguyên UID và gộp thêm role mới vào custom claims.
    Trả về: (uid: str | None, merged_roles: list[str], error: str | None)
    """
    clean_email = str(email or "").strip().lower()
    if not clean_email:
        return None, [], "Email không được để trống."

    clean_name = str(name or "").strip()
    requested_roles = roles if isinstance(roles, (list, tuple, set)) else [roles or "teacher"]
    normalized_requested = {str(r).strip().lower() for r in requested_roles if str(r or "").strip()}
    if not normalized_requested:
        normalized_requested = {"teacher"}

    try:
        try:
            existing_user = auth.get_user_by_email(clean_email)
            uid = existing_user.uid
            current_claims = dict(existing_user.custom_claims or {})
        except auth.UserNotFoundError:
            new_user = auth.create_user(
                email=clean_email,
                display_name=clean_name or clean_email,
            )
            uid = new_user.uid
            current_claims = {}

        merged = set(current_claims.get("roles", []) or [])
        if isinstance(current_claims.get("role"), str):
            merged.add(current_claims["role"].strip().lower())
        elif isinstance(current_claims.get("role"), list):
            for r in current_claims["role"]:
                if r:
                    merged.add(str(r).strip().lower())
        merged.update(normalized_requested)

        sorted_roles = sorted(merged)
        updated_claims = {
            **current_claims,
            "role": sorted_roles[0] if len(sorted_roles) == 1 else sorted_roles,
            "roles": sorted_roles,
        }
        auth.set_custom_user_claims(uid, updated_claims)
        logger.info("Granted Google role access for %s (uid=%s, roles=%s)", clean_email, uid, sorted_roles)
        return uid, sorted_roles, None

    except Exception as exc:
        logger.warning("Could not grant Firebase Auth role for %s: %s", clean_email, exc)
        return None, sorted(normalized_requested), str(exc)


def _format_roles_vietnamese(roles):
    role_set = {str(r).strip().lower() for r in (roles if isinstance(roles, (list, tuple, set)) else [roles])}
    if "teacher" in role_set and "parent" in role_set:
        return "Giáo viên & Phụ huynh"
    if "parent" in role_set:
        return "Phụ huynh"
    return "Giáo viên"


def send_account_granted_email(email: str, name: str, roles):
    """
    Gửi email thông báo Gmail đã được cấp quyền truy cập vào ứng dụng EduTrack Vision
    (đăng nhập trực tiếp bằng Google, không cần mật khẩu hay link đổi mật khẩu).
    """
    clean_email = str(email or "").strip().lower()
    role_label = _format_roles_vietnamese(roles)
    display_name = str(name or "").strip() or role_label

    if not clean_email:
        return {
            "email_sent": False,
            "smtp_configured": False,
            "role_label": role_label,
            "error": "Thiếu địa chỉ email người nhận.",
        }

    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_email = os.getenv("SMTP_EMAIL", "").strip()
    smtp_password = os.getenv("SMTP_APP_PASSWORD", "").strip()

    subject = f"[EduTrack Vision] Thông báo cấp quyền truy cập tài khoản {role_label}"

    text_body = (
        f"Xin chào {display_name},\n\n"
        f"Nhà trường thông báo tài khoản Gmail của bạn đã được cấp quyền truy cập "
        f"vào ứng dụng EduTrack Vision.\n"
        f"- Gmail được cấp quyền: {clean_email}\n"
        f"- Vai trò truy cập: {role_label}\n\n"
        f"Hướng dẫn đăng nhập:\n"
        f"Bạn chỉ cần mở ứng dụng EduTrack Vision và chọn \"Đăng nhập bằng Google\" "
        f"với đúng địa chỉ Gmail này để sử dụng ngay (không cần nhập mật khẩu riêng).\n\n"
        f"Trân trọng,\nBan quản trị EduTrack Vision"
    )

    html_body = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 24px; background: #f7f9fc; color: #14213d;">
      <div style="background: #ffffff; border-radius: 14px; padding: 28px; border: 1px solid #dce4f0;">
        <h2 style="margin: 0 0 10px; color: #1d4ed8; font-size: 20px;">
          Thông báo cấp quyền truy cập EduTrack Vision
        </h2>
        <p style="margin: 0 0 18px; color: #334155; font-size: 15px; line-height: 1.65;">
          Xin chào <strong>{display_name}</strong>,<br/>
          Nhà trường đã cấp quyền truy cập ứng dụng <strong>EduTrack Vision</strong> cho địa chỉ Gmail của bạn.
        </p>

        <div style="background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 16px; margin-bottom: 18px; font-size: 15px; line-height: 1.7;">
          <div><strong>Gmail đăng nhập:</strong> {clean_email}</div>
          <div><strong>Vai trò được cấp:</strong> <strong style="color: #1d4ed8;">{role_label}</strong></div>
        </div>

        <p style="margin: 0 0 12px; font-size: 15px; color: #334155; line-height: 1.65;">
          <strong>Cách đăng nhập:</strong> Mở ứng dụng <strong>EduTrack Vision</strong> và chọn
          <strong>Đăng nhập bằng tài khoản Google</strong> với chính Gmail này để truy cập ngay.
        </p>

        <p style="margin: 18px 0 0; font-size: 13.5px; color: #64748b;">
          Trân trọng,<br/>Ban quản trị EduTrack Vision
        </p>
      </div>
    </div>
    """

    if not smtp_email or not smtp_password:
        logger.info(
            "SMTP chưa cấu hình. [ACCOUNT GRANTED EMAIL] To=%s | Role=%s",
            clean_email,
            role_label,
        )
        return {
            "email_sent": False,
            "smtp_configured": False,
            "role_label": role_label,
            "error": "Chưa cấu hình SMTP_EMAIL / SMTP_APP_PASSWORD trong backend/.env",
        }

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = smtp_email
        msg["To"] = clean_email
        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
                server.login(smtp_email, smtp_password)
                server.sendmail(smtp_email, [clean_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                server.starttls()
                server.login(smtp_email, smtp_password)
                server.sendmail(smtp_email, [clean_email], msg.as_string())

        logger.info("Sent account-granted email to %s (role=%s)", clean_email, role_label)
        return {
            "email_sent": True,
            "smtp_configured": True,
            "role_label": role_label,
            "error": None,
        }
    except Exception as exc:
        logger.warning("Failed to send SMTP email to %s: %s", clean_email, exc)
        return {
            "email_sent": False,
            "smtp_configured": True,
            "role_label": role_label,
            "error": str(exc),
        }
