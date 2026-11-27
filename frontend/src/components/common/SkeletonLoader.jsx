import React from "react";

export const SkeletonBox = ({ width = "100%", height = "16px", borderRadius = "4px", className = "", style = {} }) => (
  <div
    className={`skeleton ${className}`}
    style={{
      width,
      height,
      borderRadius,
      ...style,
    }}
  />
);

export const SkeletonTable = ({ rows = 5, columns = 5 }) => (
  <div className="skeleton-table" style={{ width: "100%" }}>
    {Array.from({ length: rows }).map((_, rIdx) => (
      <div key={`srow-${rIdx}`} className="skeleton-table-row">
        {Array.from({ length: columns }).map((_, cIdx) => (
          <div
            key={`scell-${rIdx}-${cIdx}`}
            className="skeleton skeleton-table-cell"
            style={{
              height: "18px",
              flex: cIdx === 0 ? "0.6" : cIdx === 1 ? "1.5" : "1",
            }}
          />
        ))}
      </div>
    ))}
  </div>
);

export const SkeletonCard = ({ count = 3 }) => (
  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: "16px" }}>
    {Array.from({ length: count }).map((_, idx) => (
      <div key={`scard-${idx}`} className="skeleton-card">
        <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "16px" }}>
          <div className="skeleton skeleton-avatar" />
          <div style={{ flex: 1 }}>
            <div className="skeleton skeleton-text" style={{ width: "60%" }} />
            <div className="skeleton skeleton-text" style={{ width: "40%", height: "12px" }} />
          </div>
        </div>
        <div className="skeleton skeleton-text" style={{ width: "90%" }} />
        <div className="skeleton skeleton-text" style={{ width: "75%" }} />
      </div>
    ))}
  </div>
);

export const LoadingOverlay = ({ message = "Đang tải dữ liệu..." }) => (
  <div className="loading-overlay">
    <div className="spinner spinner-primary spinner-lg" />
    {message && <div className="loading-overlay-text">{message}</div>}
  </div>
);

export default {
  SkeletonBox,
  SkeletonTable,
  SkeletonCard,
  LoadingOverlay,
};
