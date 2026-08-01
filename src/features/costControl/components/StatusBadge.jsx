function normalizedStatus(value) {
  return String(value || "unknown")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

export function StatusBadge({ active, status, value, label }) {
  const resolved = status || value || (active === false ? "inactive" : active === true ? "active" : "unknown");
  const normalized = normalizedStatus(resolved);
  const text =
    label ||
    String(resolved || "Unknown")
      .replaceAll("_", " ")
      .replace(/\b\w/g, (letter) => letter.toUpperCase());

  return (
    <span className={`cost-control-status status-${normalized}`}>
      <span className="cost-control-status-dot" aria-hidden="true" />
      {text}
    </span>
  );
}
