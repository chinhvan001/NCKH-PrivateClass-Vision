/**
 * Shared API Base URL & safe JSON fetch helper.
 * Prevents "Unexpected token '<', <!doctype ..." errors when calling backend endpoints
 * across dev server, preview builds, or network errors.
 */
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:5000";

export function buildApiUrl(path) {
  if (!path) return API_BASE_URL;
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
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
        : `Máy chủ trả về lỗi HTTP ${response.status}. Vui lòng kiểm tra backend đang chạy tại ${API_BASE_URL}.`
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
