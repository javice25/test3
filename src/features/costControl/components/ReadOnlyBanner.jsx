import { Eye } from "lucide-react";

export function ReadOnlyBanner({
  title = "Read-only cost control",
  message = "You can review cost-control records, but your workspace role cannot create or change them.",
}) {
  return (
    <div className="cost-control-readonly" role="status">
      <Eye size={18} aria-hidden="true" />
      <div>
        <strong>{title}</strong>
        <span>{message}</span>
      </div>
    </div>
  );
}
