import { useEffect, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { CheckCircle2, Circle, Eye, EyeOff, KeyRound, ShieldCheck, AlertCircle } from "lucide-react";
import { safeJsonFetch } from "../utils/api";

/**
 * Trang Đổi mật khẩu thân thiện với người lớn tuổi (Phụ huynh & Giáo viên).
 * Yêu cầu mật khẩu mới:
 *  - Trên 8 ký tự (ít nhất 9 ký tự)
 *  - Có ít nhất 1 chữ số (0-9)
 *  - Có ít nhất 1 ký tự đặc biệt (!@#$%^&*...)
 */
export default function ChangePassword() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const role = searchParams.get("role") || "teacher";

  const [verifying, setVerifying] = useState(true);
  const [account, setAccount] = useState(null);
  const [verifyError, setVerifyError] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const hasLength = newPassword.length > 8;
  const hasDigit = /\d/.test(newPassword);
  const hasSpecial = /[^A-Za-z0-9\s]/.test(newPassword);
  const passwordsMatch = newPassword.length > 0 && newPassword === confirmPassword;
  const canSubmit = hasLength && hasDigit && hasSpecial && passwordsMatch && currentPassword.length > 0;

  useEffect(() => {
    const verifyToken = async () => {
      if (!token) {
        setVerifyError("Đường dẫn đổi mật khẩu không hợp lệ (thiếu mã xác thực).");
        setVerifying(false);
        return;
      }
      try {
        const { response, data } = await safeJsonFetch(
          `/api/auth/verify-reset-token?token=${encodeURIComponent(token)}&role=${encodeURIComponent(role)}`
        );
        if (!response.ok || !data.success) {
          setVerifyError(data.message || "Đường dẫn đổi mật khẩu không hợp lệ hoặc đã hết hạn.");
        } else {
          setAccount(data.account);
        }
      } catch (err) {
        setVerifyError(err.message || "Không thể kết nối đến máy chủ.");
      } finally {
        setVerifying(false);
      }
    };
    verifyToken();
  }, [token, role]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (!canSubmit) {
      setError("Vui lòng nhập đầy đủ thông tin và đáp ứng tất cả điều kiện mật khẩu mới.");
      return;
    }

    setSubmitting(true);
    try {
      const { response, data } = await safeJsonFetch("/api/auth/change-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token,
          role,
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });

      if (!response.ok || !data.success) {
        setError(data.message || "Không thể đổi mật khẩu. Vui lòng thử lại.");
      } else {
        setSuccessMsg(data.message || "Đổi mật khẩu thành công!");
      }
    } catch (err) {
      setError(err.message || "Lỗi kết nối máy chủ.");
    } finally {
      setSubmitting(false);
    }
  };

  const roleLabel = account?.role_label || (role === "parent" ? "Phụ huynh" : "Giáo viên");

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "linear-gradient(135deg, #eff6ff 0%, #f8fafc 55%, #eef2ff 100%)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "24px 16px",
        fontFamily: "'Inter', 'Segoe UI', system-ui, sans-serif",
      }}
    >
      <div
        style={{
          width: "100%",
          maxWidth: "540px",
          background: "#ffffff",
          borderRadius: "20px",
          border: "1px solid #dbeafe",
          boxShadow: "0 20px 45px rgba(15, 23, 42, 0.08)",
          padding: "36px 32px",
        }}
      >
        {/* Header rõ ràng, cỡ chữ lớn dễ đọc */}
        <div style={{ textAlign: "center", marginBottom: "28px" }}>
          <div
            style={{
              width: "64px",
              height: "64px",
              borderRadius: "18px",
              background: "linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%)",
              color: "#ffffff",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              marginBottom: "16px",
              boxShadow: "0 10px 24px rgba(37, 99, 235, 0.25)",
            }}
          >
            <KeyRound size={32} />
          </div>
          <h1 style={{ margin: "0 0 8px", fontSize: "24px", fontWeight: 800, color: "#0f172a" }}>
            Đổi Mật Khẩu Tài Khoản
          </h1>
          <p style={{ margin: 0, fontSize: "16px", color: "#475569", lineHeight: 1.5 }}>
            Dành cho tài khoản <strong>{roleLabel}</strong> — PrivateClass Vision
          </p>
        </div>

        {verifying ? (
          <div style={{ textAlign: "center", padding: "32px 0", color: "#475569", fontSize: "16px" }}>
            <div className="spinner spinner-primary spinner-lg" style={{ marginBottom: "14px" }} />
            <div>Đang kiểm tra đường dẫn đổi mật khẩu...</div>
          </div>
        ) : verifyError ? (
          <div
            style={{
              background: "#fef2f2",
              border: "1.5px solid #fecaca",
              borderRadius: "14px",
              padding: "24px",
              textAlign: "center",
            }}
          >
            <AlertCircle size={40} color="#dc2626" style={{ marginBottom: "12px" }} />
            <h2 style={{ margin: "0 0 8px", fontSize: "18px", color: "#991b1b" }}>
              Không thể xác thực đường dẫn
            </h2>
            <p style={{ margin: "0 0 20px", fontSize: "15px", color: "#7f1d1d", lineHeight: 1.6 }}>
              {verifyError}
            </p>
            <Link to="/login" className="btn btn-primary btn-lg" style={{ width: "100%" }}>
              Quay về trang đăng nhập
            </Link>
          </div>
        ) : successMsg ? (
          <div
            style={{
              background: "#f0fdf4",
              border: "1.5px solid #bbf7d0",
              borderRadius: "14px",
              padding: "28px 24px",
              textAlign: "center",
            }}
          >
            <ShieldCheck size={48} color="#16a34a" style={{ marginBottom: "12px" }} />
            <h2 style={{ margin: "0 0 10px", fontSize: "20px", color: "#14532d" }}>
              {successMsg}
            </h2>
            <p style={{ margin: "0 0 22px", fontSize: "15px", color: "#166534", lineHeight: 1.6 }}>
              Tài khoản <strong>{roleLabel}</strong> ({account?.email}) đã được cập nhật mật khẩu mới an toàn.
              Quý thầy/cô hoặc phụ huynh có thể sử dụng mật khẩu mới để đăng nhập ngay bây giờ.
            </p>
            <Link to="/login" className="btn btn-primary btn-lg" style={{ width: "100%" }}>
              Đi đến trang đăng nhập
            </Link>
          </div>
        ) : (
          <>
            {/* Khung thông tin tài khoản giúp phụ huynh lớn tuổi nhận diện đúng tài khoản */}
            <div
              style={{
                background: "#f8fafc",
                border: "1.5px solid #e2e8f0",
                borderRadius: "14px",
                padding: "16px 20px",
                marginBottom: "22px",
                fontSize: "15px",
                lineHeight: 1.7,
              }}
            >
              <div>
                <span style={{ color: "#64748b" }}>Họ và tên: </span>
                <strong style={{ color: "#0f172a" }}>{account?.name}</strong>
              </div>
              <div>
                <span style={{ color: "#64748b" }}>Gmail: </span>
                <strong style={{ color: "#1d4ed8" }}>{account?.email}</strong>
              </div>
              <div>
                <span style={{ color: "#64748b" }}>Loại tài khoản: </span>
                <span
                  style={{
                    display: "inline-block",
                    padding: "2px 10px",
                    borderRadius: "999px",
                    fontSize: "13px",
                    fontWeight: 700,
                    background: role === "parent" ? "#ecfdf5" : "#eff6ff",
                    color: role === "parent" ? "#047857" : "#1d4ed8",
                  }}
                >
                  {roleLabel}
                </span>
              </div>
            </div>

            <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
              {/* Mật khẩu khởi tạo */}
              <div>
                <label
                  htmlFor="current-password"
                  style={{ display: "block", fontSize: "15px", fontWeight: 700, color: "#0f172a", marginBottom: "8px" }}
                >
                  Bước 1: Nhập mật khẩu hiện tại (mặc định ban đầu là số 1)
                </label>
                <div style={{ position: "relative" }}>
                  <input
                    id="current-password"
                    type={showCurrent ? "text" : "password"}
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="Nhập số 1"
                    disabled={submitting}
                    style={{
                      width: "100%",
                      height: "48px",
                      padding: "0 48px 0 16px",
                      fontSize: "16px",
                      borderRadius: "10px",
                      border: "1.5px solid #cbd5e1",
                      boxSizing: "border-box",
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => setShowCurrent((v) => !v)}
                    aria-label="Hiện hoặc ẩn mật khẩu hiện tại"
                    style={{
                      position: "absolute",
                      right: "10px",
                      top: "50%",
                      transform: "translateY(-50%)",
                      background: "transparent",
                      border: "none",
                      color: "#64748b",
                      cursor: "pointer",
                      padding: "6px",
                    }}
                  >
                    {showCurrent ? <EyeOff size={20} /> : <Eye size={20} />}
                  </button>
                </div>
              </div>

              {/* Mật khẩu mới */}
              <div>
                <label
                  htmlFor="new-password"
                  style={{ display: "block", fontSize: "15px", fontWeight: 700, color: "#0f172a", marginBottom: "8px" }}
                >
                  Bước 2: Nhập mật khẩu mới
                </label>
                <div style={{ position: "relative" }}>
                  <input
                    id="new-password"
                    type={showNew ? "text" : "password"}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Ví dụ: PhuHuynh@2026"
                    disabled={submitting}
                    style={{
                      width: "100%",
                      height: "48px",
                      padding: "0 48px 0 16px",
                      fontSize: "16px",
                      borderRadius: "10px",
                      border: "1.5px solid #cbd5e1",
                      boxSizing: "border-box",
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => setShowNew((v) => !v)}
                    aria-label="Hiện hoặc ẩn mật khẩu mới"
                    style={{
                      position: "absolute",
                      right: "10px",
                      top: "50%",
                      transform: "translateY(-50%)",
                      background: "transparent",
                      border: "none",
                      color: "#64748b",
                      cursor: "pointer",
                      padding: "6px",
                    }}
                  >
                    {showNew ? <EyeOff size={20} /> : <Eye size={20} />}
                  </button>
                </div>
              </div>

              {/* Checklist điều kiện mật khẩu trực quan */}
              <div
                style={{
                  background: "#f8fafc",
                  border: "1px solid #e2e8f0",
                  borderRadius: "12px",
                  padding: "14px 16px",
                  display: "flex",
                  flexDirection: "column",
                  gap: "8px",
                  fontSize: "14px",
                }}
              >
                <div style={{ fontWeight: 700, color: "#334155", marginBottom: "2px" }}>
                  Kiểm tra điều kiện mật khẩu mới:
                </div>
                <RuleItem met={hasLength} text="Có trên 8 ký tự (từ 9 ký tự trở lên)" />
                <RuleItem met={hasDigit} text="Có ít nhất 1 chữ số (0 – 9)" />
                <RuleItem met={hasSpecial} text="Có ít nhất 1 ký tự đặc biệt (ví dụ: ! @ # $ % ^ & *)" />
              </div>

              {/* Xác nhận mật khẩu mới */}
              <div>
                <label
                  htmlFor="confirm-password"
                  style={{ display: "block", fontSize: "15px", fontWeight: 700, color: "#0f172a", marginBottom: "8px" }}
                >
                  Bước 3: Nhập lại mật khẩu mới để xác nhận
                </label>
                <div style={{ position: "relative" }}>
                  <input
                    id="confirm-password"
                    type={showConfirm ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Nhập giống hệt mật khẩu mới ở trên"
                    disabled={submitting}
                    style={{
                      width: "100%",
                      height: "48px",
                      padding: "0 48px 0 16px",
                      fontSize: "16px",
                      borderRadius: "10px",
                      border: "1.5px solid #cbd5e1",
                      boxSizing: "border-box",
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirm((v) => !v)}
                    aria-label="Hiện hoặc ẩn xác nhận mật khẩu"
                    style={{
                      position: "absolute",
                      right: "10px",
                      top: "50%",
                      transform: "translateY(-50%)",
                      background: "transparent",
                      border: "none",
                      color: "#64748b",
                      cursor: "pointer",
                      padding: "6px",
                    }}
                  >
                    {showConfirm ? <EyeOff size={20} /> : <Eye size={20} />}
                  </button>
                </div>
                {confirmPassword.length > 0 && !passwordsMatch && (
                  <small style={{ color: "#dc2626", fontSize: "13px", marginTop: "6px", display: "block" }}>
                    Mật khẩu nhập lại chưa khớp với mật khẩu mới.
                  </small>
                )}
              </div>

              {error && (
                <div
                  style={{
                    background: "#fef2f2",
                    border: "1px solid #fecaca",
                    color: "#b91c1c",
                    borderRadius: "10px",
                    padding: "12px 14px",
                    fontSize: "14px",
                    fontWeight: 500,
                  }}
                >
                  {error}
                </div>
              )}

              <button
                type="submit"
                className="btn btn-primary btn-lg"
                disabled={!canSubmit || submitting}
                style={{ width: "100%", height: "50px", fontSize: "16px", fontWeight: 700, marginTop: "6px" }}
              >
                {submitting ? (
                  <>
                    <span className="spinner" aria-hidden="true" />
                    <span>Đang cập nhật mật khẩu...</span>
                  </>
                ) : (
                  "Xác nhận đổi mật khẩu"
                )}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}

function RuleItem({ met, text }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "10px", color: met ? "#15803d" : "#64748b", fontWeight: met ? 600 : 400 }}>
      {met ? <CheckCircle2 size={18} color="#16a34a" /> : <Circle size={18} color="#94a3b8" />}
      <span>{text}</span>
    </div>
  );
}
