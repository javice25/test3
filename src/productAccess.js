export const PRODUCT_MODES = Object.freeze({
  COST_CONTROL: "COST_CONTROL",
  LEGACY_OPPORTUNITIES: "LEGACY_OPPORTUNITIES",
  BOTH: "BOTH",
});

const SAFE_DEFAULTS = Object.freeze({
  mode: null,
  canAccessCostControl: false,
  canAccessLegacyOpportunities: false,
  defaultPath: null,
});

export function normalizeProductAccess(payload) {
  const source = payload?.product_access ?? payload?.session?.product_access;
  if (!source || typeof source !== "object") return { ...SAFE_DEFAULTS };

  const mode = Object.values(PRODUCT_MODES).includes(source.mode)
    ? source.mode
    : null;
  if (!mode) return { ...SAFE_DEFAULTS };

  const canAccessCostControl = source.can_access_cost_control === true;
  const canAccessLegacyOpportunities =
    source.can_access_legacy_opportunities === true;

  const validCombination =
    (mode === PRODUCT_MODES.COST_CONTROL &&
      canAccessCostControl &&
      !canAccessLegacyOpportunities) ||
    (mode === PRODUCT_MODES.LEGACY_OPPORTUNITIES &&
      !canAccessCostControl &&
      canAccessLegacyOpportunities) ||
    (mode === PRODUCT_MODES.BOTH &&
      canAccessCostControl &&
      canAccessLegacyOpportunities);
  if (!validCombination) return { ...SAFE_DEFAULTS };

  const permittedDefaults = new Set([
    ...(canAccessCostControl ? ["/cost-control"] : []),
    ...(canAccessLegacyOpportunities ? ["/"] : []),
  ]);
  const defaultPath = permittedDefaults.has(source.default_path)
    ? source.default_path
    : canAccessCostControl
      ? "/cost-control"
      : "/";

  return {
    mode,
    canAccessCostControl,
    canAccessLegacyOpportunities,
    defaultPath,
  };
}

export function hasAnyProductAccess(productAccess) {
  return Boolean(
    productAccess?.canAccessCostControl ||
      productAccess?.canAccessLegacyOpportunities,
  );
}
