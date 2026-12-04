/**
 * Shared API Base URL & safe JSON fetch helper.
 * Prevents "Unexpected token '<', <!doctype ..." errors when calling backend endpoints
 * across dev server, preview builds, or network errors.
 */
// "": cùng địa chỉ với trang web (backend/serve.py phục vụ cả hai; khi dev Vite chuyển /api sang backend)
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

export function buildApiUrl(path) {
  if (!path) return API_BASE_URL;
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export function installApiAuthInterceptor() {
  if (typeof window === "undefined" || window.__apiAuthInterceptorInstalled) {
    return;
  }
  window.__apiAuthInterceptorInstalled = true;
  const originalFetch = window.fetch.bind(window);

  window.fetch = (input, init = {}) => {
    const url = typeof input === "string" ? input : input?.url || "";
    const isInternalApi =
      url.startsWith("/api/") || url.startsWith(`${API_BASE_URL}/api/`);

    if (!isInternalApi) {
      return originalFetch(input, init);
    }

    const token =
      localStorage.getItem("idToken") ||
      localStorage.getItem("token") ||
      localStorage.getItem("firebaseToken") ||
      "";

    if (!token) {
      return originalFetch(input, init);
    }

    const headers = new Headers(
      init?.headers || (typeof input !== "string" ? input?.headers : undefined)
    );
    if (!headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    return originalFetch(input, { ...init, headers });
  };
}

export async function safeJsonFetch(path, options = {}) {
  const url = buildApiUrl(path);
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const rawText = await response.text();

  if (!contentType.includes("application/json")) {
    throw new Error(
      response.ok
        ? "Phản hồi từ máy chủ không đúng định dạng JSON."
        : `Máy chủ trả về lỗi HTTP ${response.status}. Vui lòng kiểm tra backend đang chạy tại ${API_BASE_URL || window.location.origin}.`
    );
  }

  let data;
  try {
    data = JSON.parse(rawText);
  } catch {
    throw new Error("Không thể đọc dữ liệu JSON từ máy chủ.");
  }

  return { response, data };
}
