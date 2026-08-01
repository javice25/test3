export const COST_CONTROL_ROLES = Object.freeze({
  OWNER: "owner",
  TEAM_MEMBER: "team_member",
  VIEWER: "viewer",
});

const NO_ACCESS = Object.freeze({
  knownRole: false,
  canView: false,
  canCreate: false,
  canEdit: false,
  canReorder: false,
  canDeactivate: false,
  readOnly: true,
});

const CAPABILITIES = Object.freeze({
  [COST_CONTROL_ROLES.OWNER]: Object.freeze({
    knownRole: true,
    canView: true,
    canCreate: true,
    canEdit: true,
    canReorder: true,
    canDeactivate: true,
    readOnly: false,
  }),
  [COST_CONTROL_ROLES.TEAM_MEMBER]: Object.freeze({
    knownRole: true,
    canView: true,
    canCreate: true,
    canEdit: true,
    canReorder: true,
    canDeactivate: false,
    readOnly: false,
  }),
  [COST_CONTROL_ROLES.VIEWER]: Object.freeze({
    knownRole: true,
    canView: true,
    canCreate: false,
    canEdit: false,
    canReorder: false,
    canDeactivate: false,
    readOnly: true,
  }),
});

export function normalizeCostControlRole(roleOrSession) {
  const value =
    typeof roleOrSession === "object" && roleOrSession !== null
      ? roleOrSession.membership?.role ?? roleOrSession.role
      : roleOrSession;
  return String(value ?? "").trim().toLowerCase();
}

export function costControlCapabilities(roleOrSession) {
  const role = normalizeCostControlRole(roleOrSession);
  return CAPABILITIES[role] ?? NO_ACCESS;
}

export const getCostControlCapabilities = costControlCapabilities;
export const capabilitiesForRole = costControlCapabilities;

const ACTION_CAPABILITY = Object.freeze({
  view: "canView",
  create: "canCreate",
  edit: "canEdit",
  update: "canEdit",
  reorder: "canReorder",
  deactivate: "canDeactivate",
});

export function canPerformCostControlAction(roleOrSession, action) {
  const capability = ACTION_CAPABILITY[String(action ?? "").toLowerCase()];
  return capability
    ? Boolean(costControlCapabilities(roleOrSession)[capability])
    : false;
}

export function isCostControlReadOnly(roleOrSession) {
  return costControlCapabilities(roleOrSession).readOnly;
}

export function canViewCostControl(roleOrSession) {
  return costControlCapabilities(roleOrSession).canView;
}

export function canCreateCostControl(roleOrSession) {
  return costControlCapabilities(roleOrSession).canCreate;
}

export function canEditCostControl(roleOrSession) {
  return costControlCapabilities(roleOrSession).canEdit;
}

export function canReorderCostControlPhases(roleOrSession) {
  return costControlCapabilities(roleOrSession).canReorder;
}

export function canDeactivateCostControl(roleOrSession) {
  return costControlCapabilities(roleOrSession).canDeactivate;
}
