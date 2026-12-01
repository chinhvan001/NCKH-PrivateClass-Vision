const API_BASE_URL = "http://127.0.0.1:5000";


const getAuthHeaders = () => {
    const idToken = localStorage.getItem("idToken");

    if (!idToken) {
        throw new Error("Không tìm thấy ID Token.");
    }

    return {
        Authorization: `Bearer ${idToken}`,
    };
};

export const getCameras = async () => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/cameras`,
        {
            method: "GET",
            headers: getAuthHeaders(),
        }
    );

    const data = await response.json();

    if (!response.ok || !data.success) {
        throw new Error(
            data.message ||
            "Không thể lấy danh sách camera."
        );
    }

    return data.cameras || [];
};

export const getClassrooms = async () => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/classrooms`,
        {
            method: "GET",
            headers: getAuthHeaders(),
        }
    );

    const data = await response.json();

    if (!response.ok || !data.success) {
        throw new Error(
            data.message ||
            "Không thể lấy danh sách phòng học."
        );
    }

    return data.classrooms || [];
};

export const createCamera = async (cameraData) => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/cameras`,
        {
            method: "POST",
            headers: {
                ...getAuthHeaders(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify(cameraData),
        }
    );

    const data = await response.json();

    if (!response.ok || !data.success) {
        throw new Error(
            data.message ||
            "Không thể thêm camera."
        );
    }

    return data;
};

export const updateCamera = async (cameraId, cameraData) => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/cameras/${encodeURIComponent(cameraId)}`,
        {
            method: "PUT",
            headers: {
                ...getAuthHeaders(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify(cameraData),
        }
    );

    const data = await response.json();

    if (!response.ok || !data.success) {
        throw new Error(
            data.message ||
            "Không thể lưu camera."
        );
    }

    return data;
};

// Ảnh camera để test (backend bật CAMERA_SNAPSHOT=1): object URL trong bộ nhớ trình duyệt, không lưu ở đâu.
// Người gọi thu hồi bằng URL.revokeObjectURL khi không dùng nữa.
export const getCameraSnapshot = async (cameraId) => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/cameras/${encodeURIComponent(cameraId)}/snapshot`,
        {
            method: "GET",
            headers: getAuthHeaders(),
            cache: "no-store",
        }
    );

    if (!response.ok) {
        const data = await response.json().catch(() => ({}));

        throw new Error(
            data.message ||
            "Không lấy được hình từ camera."
        );
    }

    return URL.createObjectURL(await response.blob());
};

const CRLF2 = [13, 10, 13, 10];

const headerEnd = (bytes) => {
    for (let i = 0; i + 3 < bytes.length; i += 1) {
        if (CRLF2.every((byte, k) => bytes[i + k] === byte)) return i;
    }
    return -1;
};

// Camera trực tiếp để test (backend bật CAMERA_SNAPSHOT=1): luồng MJPEG đọc bằng fetch để gửi token qua header
// (thẻ <img> không gửi được). Gọi onFrame(blob) cho mỗi khung hình JPEG; xong khi luồng dừng (5 phút, camera mất
// hình) hoặc signal hủy. Khung hình chỉ nằm trong bộ nhớ trình duyệt.
export const streamCameraLive = async (cameraId, onFrame, signal) => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/cameras/${encodeURIComponent(cameraId)}/live`,
        {
            method: "GET",
            headers: getAuthHeaders(),
            cache: "no-store",
            signal,
        }
    );

    if (!response.ok) {
        const data = await response.json().catch(() => ({}));

        throw new Error(
            data.message ||
            "Không xem được camera."
        );
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = new Uint8Array(0);

    for (;;) {
        const { done, value } = await reader.read();

        if (done) return;

        const merged = new Uint8Array(buffer.length + value.length);
        merged.set(buffer);
        merged.set(value, buffer.length);
        buffer = merged;

        // Mỗi phần: "--frame\r\nContent-Type: image/jpeg\r\nContent-Length: N\r\n\r\n", N byte JPEG, "\r\n"
        for (;;) {
            const end = headerEnd(buffer);

            if (end < 0) break;

            const length = Number(/Content-Length:\s*(\d+)/i.exec(decoder.decode(buffer.subarray(0, end)))?.[1]);
            const start = end + 4;

            if (!length || buffer.length < start + length) break;

            onFrame(new Blob([buffer.slice(start, start + length)], { type: "image/jpeg" }));
            buffer = buffer.slice(start + length + 2);
        }
    }
};

export const deleteCamera = async (cameraId) => {
    const response = await fetch(
        `${API_BASE_URL}/api/admin/cameras/${encodeURIComponent(cameraId)}`,
        {
            method: "DELETE",
            headers: getAuthHeaders(),
        }
    );

    const data = await response.json();

    if (!response.ok || !data.success) {
        throw new Error(
            data.message ||
            "Không thể xóa camera."
        );
    }

    return data;
};