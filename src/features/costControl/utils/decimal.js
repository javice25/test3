const DEFAULT_SCALE = 2;
const MAX_MONEY_WHOLE_DIGITS = 18;
const EMPTY_VALUE = "\u2014";

function rawDecimalText(value) {
  if (typeof value === "string") return value.trim();
  if (typeof value === "bigint") return value.toString();
  if (typeof value === "number" && Number.isSafeInteger(value)) {
    return String(value);
  }
  if (value === null || value === undefined) return "";
  return null;
}

function decimalParts(value) {
  const text = rawDecimalText(value);
  if (text === null || text === "") return null;
  const match = text.match(
    /^([+-]?)(?:(\d+)(?:\.(\d*))?|\.(\d+))$/,
  );
  if (!match) return null;
  const whole = (match[2] || "0").replace(/^0+(?=\d)/, "");
  const fraction = match[3] ?? match[4] ?? "";
  const nonzero = /[1-9]/.test(`${whole}${fraction}`);
  return {
    negative: match[1] === "-" && nonzero,
    whole,
    fraction,
  };
}

function scaledInteger(value, { scale = DEFAULT_SCALE, round = false } = {}) {
  const parts = decimalParts(value);
  if (!parts || !Number.isInteger(scale) || scale < 0) return null;
  if (!round && parts.fraction.length > scale) return null;

  const retained = parts.fraction.padEnd(scale + 1, "0");
  const scaleFactor = 10n ** BigInt(scale);
  let magnitude =
    BigInt(parts.whole) * scaleFactor +
    BigInt((retained.slice(0, scale) || "0").padEnd(scale, "0"));
  if (round && retained[scale] >= "5") magnitude += 1n;
  return parts.negative ? -magnitude : magnitude;
}

function decimalFromScaled(value, scale = DEFAULT_SCALE) {
  const negative = value < 0n;
  const absolute = (negative ? -value : value)
    .toString()
    .padStart(scale + 1, "0");
  const whole = scale === 0 ? absolute : absolute.slice(0, -scale) || "0";
  const fraction = scale === 0 ? "" : absolute.slice(-scale);
  return `${negative ? "-" : ""}${whole}${fraction ? `.${fraction}` : ""}`;
}

function groupedRoundedDecimal(value, locale, fallback) {
  const scaled = scaledInteger(value, { round: true });
  if (scaled === null) return null;
  const normalized = decimalFromScaled(scaled);
  const negative = normalized.startsWith("-");
  const [whole, fraction] = normalized.replace(/^-/, "").split(".");
  let grouped;
  try {
    grouped = BigInt(whole).toLocaleString(locale);
  } catch {
    grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }
  return {
    negative,
    text: `${grouped}.${fraction || "00"}`,
    fallback,
  };
}

function currencyAffixes(currency, locale) {
  const normalized = String(currency || "USD").trim().toUpperCase();
  try {
    const parts = new Intl.NumberFormat(locale, {
      style: "currency",
      currency: normalized,
      currencyDisplay: "narrowSymbol",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).formatToParts(0);
    const numericTypes = new Set([
      "integer",
      "group",
      "decimal",
      "fraction",
    ]);
    const firstNumeric = parts.findIndex((part) => numericTypes.has(part.type));
    let lastNumeric = -1;
    parts.forEach((part, index) => {
      if (numericTypes.has(part.type)) lastNumeric = index;
    });
    return {
      prefix: parts
        .slice(0, firstNumeric)
        .filter((part) => part.type !== "minusSign")
        .map((part) => part.value)
        .join(""),
      suffix: parts
        .slice(lastNumeric + 1)
        .map((part) => part.value)
        .join(""),
    };
  } catch {
    return { prefix: `${normalized || "USD"} `, suffix: "" };
  }
}

/**
 * Canonicalize a valid money input without ever converting it to Number.
 * Invalid input is returned trimmed so the caller can preserve and validate it.
 */
export function normalizeDecimalInput(value, { allowBlank = false } = {}) {
  const text = rawDecimalText(value);
  if (text === "") return allowBlank ? "" : "0.00";
  if (text === null) return "";
  const scaled = scaledInteger(text);
  return scaled === null ? text : decimalFromScaled(scaled);
}

/**
 * Return an empty string when valid, otherwise a user-facing field error.
 */
export function validateNonnegativeDecimal(
  value,
  { required = true, label = "Amount" } = {},
) {
  const text = rawDecimalText(value);
  if (text === "") return required ? `${label} is required.` : "";
  const parts = decimalParts(value);
  if (!parts) return `${label} must be a valid decimal amount.`;
  if (parts.negative) return `${label} must be zero or greater.`;
  if (parts.fraction.length > DEFAULT_SCALE) {
    return `${label} cannot have more than two decimal places.`;
  }
  if (parts.whole.length > MAX_MONEY_WHOLE_DIGITS) {
    return `${label} cannot exceed 18 digits before the decimal point.`;
  }
  return "";
}

/** Sum two-decimal strings exactly and return a canonical two-decimal string. */
export function sumDecimalStrings(values) {
  if (!values || typeof values[Symbol.iterator] !== "function") {
    throw new TypeError("Decimal values must be iterable.");
  }
  let total = 0n;
  let index = 0;
  for (const value of values) {
    const text = rawDecimalText(value);
    if (text === "") {
      index += 1;
      continue;
    }
    const scaled = scaledInteger(value);
    if (scaled === null) {
      throw new TypeError(`Invalid decimal value at index ${index}.`);
    }
    total += scaled;
    index += 1;
  }
  return decimalFromScaled(total);
}

export function formatCurrencyDecimal(
  value,
  currency = "USD",
  { locale = "en-US", fallback = EMPTY_VALUE } = {},
) {
  const formatted = groupedRoundedDecimal(value, locale, fallback);
  if (!formatted) return fallback;
  const { prefix, suffix } = currencyAffixes(currency, locale);
  return `${formatted.negative ? "-" : ""}${prefix}${formatted.text}${suffix}`;
}

export function formatPercentDecimal(
  value,
  { locale = "en-US", fallback = EMPTY_VALUE } = {},
) {
  const formatted = groupedRoundedDecimal(value, locale, fallback);
  if (!formatted) return fallback;
  return `${formatted.negative ? "-" : ""}${formatted.text}%`;
}

export function compareDecimalStrings(left, right) {
  const leftScaled = scaledInteger(left);
  const rightScaled = scaledInteger(right);
  if (leftScaled === null || rightScaled === null) {
    throw new TypeError("Both values must be valid two-decimal strings.");
  }
  if (leftScaled === rightScaled) return 0;
  return leftScaled < rightScaled ? -1 : 1;
}

export function isNegativeDecimalString(value) {
  const scaled = scaledInteger(value);
  return scaled !== null && scaled < 0n;
}
