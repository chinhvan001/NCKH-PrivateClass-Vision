import Icon from "./Icon";

const ConfirmModal = ({
  title = "Xác nhận thao tác",
  message = "Bạn có chắc chắn muốn thực hiện thao tác này không?",
  confirmText = "Xác nhận",
  cancelText = "Hủy",
  variant = "danger", // "danger" | "warning" | "primary"
  hideCancel = false,
  onConfirm,
  onCancel,
  loading = false,
}) => {
  return (
    <div className="confirm-modal-overlay" onClick={loading ? undefined : (onCancel || onConfirm)}>
      <div
        className="confirm-modal"
        role="dialog"
        aria-modal="true"
        onClick={(event) => event.stopPropagation()}
      >
        <div className={`confirm-modal-icon variant-${variant}`}>
          <Icon name={variant === "primary" ? "checkCircle" : "alertCircle"} size={26} />
        </div>

        <div className="confirm-modal-content">
          <h2>{title}</h2>
          <p>{message}</p>
        </div>

        <div className="confirm-modal-actions">
          {!hideCancel && (
            <button
              type="button"
              className="confirm-modal-cancel"
              onClick={onCancel}
              disabled={loading}
            >
              {cancelText}
            </button>
          )}

          <button
            type="button"
            className={`confirm-modal-confirm variant-${variant}`}
            onClick={onConfirm}
            disabled={loading}
          >
            {loading ? "Đang xử lý..." : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
};

export default ConfirmModal;
