import { signOut } from "firebase/auth";

import { auth } from "../firebase";

export const SESSION_DURATION = 30 * 60 * 1000; // 30 phút không hoạt động sẽ tự động đăng xuất
const TOUCH_THROTTLE_MS = 5 * 1000; // Tối ưu ghi localStorage: tối đa 1 lần / 5 giây

let lastTouchTimestamp = 0;

export const saveAdminSession = (user, idToken) => {
  const now = Date.now();
  const expiresAt = now + SESSION_DURATION;
  lastTouchTimestamp = now;

  localStorage.setItem("adminUser", JSON.stringify(user));
  localStorage.setItem("idToken", idToken);
  localStorage.setItem("sessionExpiresAt", expiresAt.toString());
  localStorage.setItem("sessionLastActivity", now.toString());
};

export const touchAdminSession = (force = false) => {
  const storedUser = localStorage.getItem("adminUser");
  const idToken = localStorage.getItem("idToken");
  const expiresAt = Number(localStorage.getItem("sessionExpiresAt") || 0);

  if (!storedUser || !idToken || !expiresAt) {
    return false;
  }

  const now = Date.now();
  if (now >= expiresAt) {
    clearAdminSession();
    return false;
  }

  if (!force && now - lastTouchTimestamp < TOUCH_THROTTLE_MS) {
    return true;
  }

  lastTouchTimestamp = now;
  const nextExpiresAt = now + SESSION_DURATION;
  localStorage.setItem("sessionExpiresAt", nextExpiresAt.toString());
  localStorage.setItem("sessionLastActivity", now.toString());
  return true;
};

export const getRemainingSessionMs = () => {
  const expiresAt = Number(localStorage.getItem("sessionExpiresAt") || 0);
  if (!expiresAt) return 0;
  return Math.max(0, expiresAt - Date.now());
};

export const getAdminSession = () => {
  const storedUser = localStorage.getItem("adminUser");
  const idToken = localStorage.getItem("idToken");
  const expiresAt = localStorage.getItem("sessionExpiresAt");

  if (!storedUser || !idToken || !expiresAt) {
    return null;
  }

  const now = Date.now();

  if (now >= Number(expiresAt)) {
    clearAdminSession();
    return null;
  }

  try {
    const user = JSON.parse(storedUser);

    return {
      user,
      idToken,
      expiresAt: Number(expiresAt),
    };
  } catch (error) {
    console.error("Không thể đọc admin session:", error);
    clearAdminSession();
    return null;
  }
};

export const clearAdminSession = () => {
  lastTouchTimestamp = 0;
  localStorage.removeItem("adminUser");
  localStorage.removeItem("idToken");
  localStorage.removeItem("sessionExpiresAt");
  localStorage.removeItem("sessionLastActivity");
};

// Header cho API backend: token Firebase mới (SDK tự làm mới khi hết hạn), hoặc token lúc đăng nhập.
export const getAuthHeaders = async () => {
  const token = (await auth?.currentUser?.getIdToken()) || localStorage.getItem("idToken");

  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
};

export const logoutAdmin = async (navigate, options = {}) => {
  try {
    if (auth) {
      await signOut(auth);
    }
  } catch (error) {
    console.error("Firebase logout error:", error);
  }

  clearAdminSession();

  if (navigate) {
    navigate(options.expired ? "/login?expired=1" : "/login", { replace: true });
  }

  return true;
};
