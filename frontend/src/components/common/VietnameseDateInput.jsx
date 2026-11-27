import React from "react";

/**
 * Bộ chọn Ngày / Tháng / Năm sinh 100% Tiếng Việt (dễ dùng cho phụ huynh lớn tuổi).
 * Nhận & trả về chuỗi chuẩn "YYYY-MM-DD" (hoặc "" nếu chưa chọn đủ).
 */
export default function VietnameseDateInput({
  value = "",
  onChange,
  disabled = false,
  minYear = 1940,
  maxYear = new Date().getFullYear(),
}) {
  const parseValue = (val) => {
    if (!val || typeof val !== "string") return { y: "", m: "", d: "" };
    const clean = val.trim().split("T")[0];
    const parts = clean.split("-");
    if (parts.length === 3) {
      return {
        y: parts[0] || "",
        m: parts[1] ? String(Number(parts[1])) : "",
        d: parts[2] ? String(Number(parts[2])) : "",
      };
    }
    return { y: "", m: "", d: "" };
  };

  const { y, m, d } = parseValue(value);

  const daysInMonth = (yearStr, monthStr) => {
    const mNum = Number(monthStr);
    const yNum = Number(yearStr) || 2000;
    if (!mNum) return 31;
    return new Date(yNum, mNum, 0).getDate();
  };

  const maxDay = daysInMonth(y, m);

  const emitChange = (nextD, nextM, nextY) => {
    if (!nextD && !nextM && !nextY) {
      onChange?.("");
      return;
    }
    const clampedDay = nextD ? Math.min(Number(nextD), daysInMonth(nextY, nextM)) : "";
    const pad2 = (n) => (n ? String(n).padStart(2, "0") : "");
    // Lưu tạm kể cả khi đang chọn dở để giữ trạng thái trên UI
    onChange?.(`${nextY || ""}-${pad2(nextM)}-${pad2(clampedDay)}`);
  };

  const years = [];
  for (let yr = maxYear; yr >= minYear; yr -= 1) {
    years.push(String(yr));
  }

  return (
    <div
      className="vn-date-input"
      style={{
        display: "grid",
        gridTemplateColumns: "1fr 1.25fr 1.1fr",
        gap: "10px",
        width: "100%",
      }}
    >
      <select
        aria-label="Ngày sinh"
        value={d}
        disabled={disabled}
        onChange={(e) => emitChange(e.target.value, m, y)}
      >
        <option value="">Ngày</option>
        {Array.from({ length: maxDay }, (_, i) => i + 1).map((day) => (
          <option key={day} value={String(day)}>
            Ngày {day}
          </option>
        ))}
      </select>

      <select
        aria-label="Tháng sinh"
        value={m}
        disabled={disabled}
        onChange={(e) => emitChange(d, e.target.value, y)}
      >
        <option value="">Tháng</option>
        {Array.from({ length: 12 }, (_, i) => i + 1).map((month) => (
          <option key={month} value={String(month)}>
            Tháng {month}
          </option>
        ))}
      </select>

      <select
        aria-label="Năm sinh"
        value={y}
        disabled={disabled}
        onChange={(e) => emitChange(d, m, e.target.value)}
      >
        <option value="">Năm</option>
        {years.map((year) => (
          <option key={year} value={year}>
            {year}
          </option>
        ))}
      </select>
    </div>
  );
}
