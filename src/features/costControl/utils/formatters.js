const EMPTY_VALUE = "\u2014";
const DATE_ONLY_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

export function humanizeCostControlValue(value, fallback = EMPTY_VALUE) {
  const normalized = String(value ?? "").trim();
  if (!normalized) return fallback;
  return normalized
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function formatCostControlDate(
  value,
  { locale = "en-US", fallback = EMPTY_VALUE } = {},
) {
  if (!value) return fallback;
  const match = String(value).match(DATE_ONLY_PATTERN);
  const date = match
    ? new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])))
    : new Date(value);
  if (Number.isNaN(date.getTime())) return fallback;
  return new Intl.DateTimeFormat(locale, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(date);
}

export function formatCostControlDateTime(
  value,
  { locale = "en-US", timeZone, fallback = EMPTY_VALUE } = {},
) {
  if (!value) return fallback;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return fallback;
  const options = {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  };
  if (timeZone) options.timeZone = timeZone;
  return new Intl.DateTimeFormat(locale, options).format(date);
}

export function isCostControlRecordActive(record) {
  if (!record || typeof record !== "object") return false;
  if (typeof record.is_active === "boolean") return record.is_active;
  return String(record.status ?? "").trim().toLowerCase() === "active";
}

export function costControlStatusValue(recordOrStatus) {
  if (recordOrStatus && typeof recordOrStatus === "object") {
    if (typeof recordOrStatus.is_active === "boolean") {
      return recordOrStatus.is_active ? "active" : "inactive";
    }
    return String(recordOrStatus.status ?? "").trim().toLowerCase();
  }
  return String(recordOrStatus ?? "").trim().toLowerCase();
}

export function formatCostControlStatus(recordOrStatus) {
  return humanizeCostControlValue(costControlStatusValue(recordOrStatus));
}

export function formatEntityName(entity, fallback = "Unnamed entity") {
  if (!entity || typeof entity !== "object") return fallback;
  return (
    entity.display_name || entity.legal_name || entity.code || fallback
  );
}

export function formatProjectName(project, fallback = "Unnamed project") {
  if (!project || typeof project !== "object") return fallback;
  return project.name || project.code || fallback;
}

export function formatCostCodeLabel(costCode, fallback = "Unnamed cost code") {
  if (!costCode || typeof costCode !== "object") return fallback;
  if (costCode.code && costCode.name) {
    return `${costCode.code} \u00b7 ${costCode.name}`;
  }
  return costCode.code || costCode.name || fallback;
}

export function formatProjectCostCodeName(
  assignment,
  costCode,
  fallback = "Unnamed assignment",
) {
  return (
    assignment?.project_alias ||
    formatCostCodeLabel(costCode, fallback)
  );
}

export function formatCostControlCount(value, locale = "en-US") {
  const count = Number(value);
  return Number.isFinite(count)
    ? new Intl.NumberFormat(locale).format(Math.max(0, Math.trunc(count)))
    : "0";
}

export const formatDate = formatCostControlDate;
export const formatDateTime = formatCostControlDateTime;
export const formatStatus = formatCostControlStatus;
export const formatProjectType = humanizeCostControlValue;
