import { cloneElement, isValidElement } from "react";

export function FormField({
  label,
  htmlFor,
  required = false,
  error,
  hint,
  children,
}) {
  const errorId = error ? `${htmlFor}-error` : undefined;
  const hintId = hint ? `${htmlFor}-hint` : undefined;
  const describedBy = [errorId, hintId].filter(Boolean).join(" ") || undefined;
  const accessibilityProps = {
    id: htmlFor,
    required,
    "aria-invalid": Boolean(error),
    "aria-describedby": describedBy,
  };
  const control =
    typeof children === "function"
      ? children(accessibilityProps)
      : isValidElement(children)
        ? cloneElement(children, {
            ...accessibilityProps,
            ...children.props,
            id: children.props.id || htmlFor,
            required: children.props.required ?? required,
            "aria-invalid": children.props["aria-invalid"] ?? Boolean(error),
            "aria-describedby":
              children.props["aria-describedby"] || describedBy,
          })
        : children;

  return (
    <div className={`cost-control-form-field ${error ? "has-error" : ""}`}>
      <label className="cost-control-field-label mono" htmlFor={htmlFor}>
        {label}
        {required && (
          <span className="cost-control-required" aria-hidden="true">
            *
          </span>
        )}
        {required && <span className="sr-only"> (required)</span>}
      </label>
      {control}
      {error && (
        <p className="cost-control-field-error" id={errorId}>
          {error}
        </p>
      )}
      {hint && (
        <p className="cost-control-field-hint" id={hintId}>
          {hint}
        </p>
      )}
    </div>
  );
}
