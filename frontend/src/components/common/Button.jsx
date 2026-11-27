import React from "react";

/**
 * Standardized Action Button Component
 * Supports variants: primary, secondary, outline, danger, ghost, icon
 * Sizes: sm, md, lg
 * Integrated loading state and icon support
 */
export const Button = ({
  children,
  variant = "primary",
  size = "md",
  loading = false,
  icon = null,
  disabled = false,
  className = "",
  type = "button",
  ...props
}) => {
  const sizeClass = size === "sm" ? "btn-sm" : size === "lg" ? "btn-lg" : "";
  const variantClass = variant ? `btn-${variant}` : "btn-primary";
  const loadingClass = loading ? "btn-loading" : "";

  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`btn ${variantClass} ${sizeClass} ${loadingClass} ${className}`.trim()}
      {...props}
    >
      {loading ? (
        <>
          <span className="spinner" aria-hidden="true" />
          <span>{children}</span>
        </>
      ) : (
        <>
          {icon && <span className="btn-icon-wrapper" style={{ display: "inline-flex", alignItems: "center" }}>{icon}</span>}
          {children}
        </>
      )}
    </button>
  );
};

export default Button;
