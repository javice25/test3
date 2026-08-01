import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

const ICONS = {
  error: AlertTriangle,
  info: Info,
  success: CheckCircle2,
};

export function Flash({ message, tone = "success", onDismiss }) {
  if (!message) return null;
  const normalizedTone = ICONS[tone] ? tone : "info";
  const Icon = ICONS[normalizedTone];

  return (
    <div
      className={`cost-control-flash flash-${normalizedTone}`}
      role={normalizedTone === "error" ? "alert" : "status"}
      aria-live={normalizedTone === "error" ? "assertive" : "polite"}
    >
      <Icon size={18} aria-hidden="true" />
      <span>{message}</span>
      {onDismiss && (
        <button type="button" onClick={onDismiss} aria-label="Dismiss message">
          <X size={16} />
        </button>
      )}
    </div>
  );
}
