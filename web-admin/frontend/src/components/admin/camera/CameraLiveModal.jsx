import { useEffect, useState } from "react";
import Icon from "../../common/Icon";
import { streamCameraLive } from "../../../services/CameraService";

// Xem camera trực tiếp (chỉ có khi backend bật CAMERA_SNAPSHOT=1), kể cả trong giờ học: khoảng 5 khung hình/giây,
// tự dừng sau 5 phút. Mỗi khung hình chỉ nằm trong bộ nhớ trình duyệt (object URL, thu hồi khi có khung mới hoặc
// đóng), không lưu ở đâu.
const CameraLiveModal = ({ camera, onClose }) => {
  const [url, setUrl] = useState(null);
  const [state, setState] = useState("connecting"); // connecting | live | stopped | error
  const [error, setError] = useState("");
  const [run, setRun] = useState(0); // tăng để xem lại

  useEffect(() => {
    const controller = new AbortController();
    let current = null;

    streamCameraLive(
      camera.camera_id,
      (blob) => {
        const next = URL.createObjectURL(blob);
        setUrl(next);
        setState("live");
        if (current) URL.revokeObjectURL(current);
        current = next;
      },
      controller.signal
    )
      .then(() => setState("stopped"))
      .catch((liveError) => {
        if (controller.signal.aborted) return;
        setError(liveError.message);
        setState("error");
      });

    return () => {
      controller.abort();
      if (current) URL.revokeObjectURL(current);
    };
  }, [camera.camera_id, run]);

  const restart = () => {
    setUrl(null);
    setError("");
    setState("connecting");
    setRun((value) => value + 1);
  };

  return (
    <div className="camera-modal-overlay">
      <div
        className="camera-modal camera-snapshot-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="camera-live-title"
      >
        <div className="camera-modal-header">
          <div>
            <h2 id="camera-live-title">Camera trực tiếp</h2>

            <p>
              {camera.name} · {camera.room_name}. Chỉ để kiểm tra: hình không được lưu, tự dừng sau 5 phút.
            </p>
          </div>

          <button type="button" className="camera-modal-close" onClick={onClose} aria-label="Đóng">
            <Icon name="close" size={19} />
          </button>
        </div>

        <div className="camera-snapshot-body">
          {error ? (
            <p className="camera-form-error">{error}</p>
          ) : (
            url && <img src={url} alt={`Hình trực tiếp từ ${camera.camera_name}`} />
          )}

          {state === "connecting" && <p className="camera-snapshot-loading">Đang kết nối camera...</p>}

          {state === "live" && <p className="camera-snapshot-loading">● Đang xem trực tiếp</p>}

          {state === "stopped" && (
            <p className="camera-snapshot-loading">
              Đã dừng: quá 5 phút hoặc camera mất hình.
            </p>
          )}

          <div className="camera-modal-actions">
            <button type="button" className="camera-cancel-button" onClick={onClose}>
              Đóng
            </button>

            <button
              type="button"
              className="camera-save-button"
              onClick={restart}
              disabled={state === "connecting" || state === "live"}
            >
              <Icon name="refresh" size={16} />

              <span>Xem lại</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CameraLiveModal;
