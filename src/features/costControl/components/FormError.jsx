import { AlertTriangle } from "lucide-react";

function errorText(value) {
  if (!value) return "";
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return errorText(value[0]);
  if (value instanceof Error || typeof value?.message === "string") {
    return value.message;
  }
  return "The request could not be completed.";
}

export function FormError({ error, message }) {
  const text = errorText(message || error);
  if (!text) return null;

  return (
    <div className="form-error cost-control-form-error" role="alert">
      <AlertTriangle size={16} aria-hidden="true" />
      <span>{text}</span>
    </div>
  );
}
