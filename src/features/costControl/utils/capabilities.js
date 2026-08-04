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
  canViewBudgets: false,
  canCreateBudget: false,
  canEditDraftBudget: false,
  canEditDraftBudgetLines: false,
  canDeactivateDraftBudgetLine: false,
  canActivateBudget: false,
  canArchiveBudget: false,
  canUpdateBudgetForecast: false,
  canManageMembers: false,
  canManageVendors: false,
  canManageVendorStatus: false,
  canManageCommitmentDraft: false,
  canManageCommitmentLifecycle: false,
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
    canViewBudgets: true,
    canCreateBudget: true,
    canEditDraftBudget: true,
    canEditDraftBudgetLines: true,
    canDeactivateDraftBudgetLine: true,
    canActivateBudget: true,
    canArchiveBudget: true,
    canUpdateBudgetForecast: true,
    canManageMembers: true,
    canManageVendors: true,
    canManageVendorStatus: true,
    canManageCommitmentDraft: true,
    canManageCommitmentLifecycle: true,
    readOnly: false,
  }),
  [COST_CONTROL_ROLES.TEAM_MEMBER]: Object.freeze({
    knownRole: true,
    canView: true,
    canCreate: true,
    canEdit: true,
    canReorder: true,
    canDeactivate: false,
    canViewBudgets: true,
    canCreateBudget: true,
    canEditDraftBudget: true,
    canEditDraftBudgetLines: true,
    canDeactivateDraftBudgetLine: true,
    canActivateBudget: false,
    canArchiveBudget: false,
    canUpdateBudgetForecast: true,
    canManageMembers: false,
    canManageVendors: true,
    canManageVendorStatus: false,
    canManageCommitmentDraft: true,
    canManageCommitmentLifecycle: false,
    readOnly: false,
  }),
  [COST_CONTROL_ROLES.VIEWER]: Object.freeze({
    knownRole: true,
    canView: true,
    canCreate: false,
    canEdit: false,
    canReorder: false,
    canDeactivate: false,
    canViewBudgets: true,
    canCreateBudget: false,
    canEditDraftBudget: false,
    canEditDraftBudgetLines: false,
    canDeactivateDraftBudgetLine: false,
    canActivateBudget: false,
    canArchiveBudget: false,
    canUpdateBudgetForecast: false,
    canManageMembers: false,
    canManageVendors: false,
    canManageVendorStatus: false,
    canManageCommitmentDraft: false,
    canManageCommitmentLifecycle: false,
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
  view_budget: "canViewBudgets",
  view_budgets: "canViewBudgets",
  create_budget: "canCreateBudget",
  edit_budget: "canEditDraftBudget",
  edit_draft_budget: "canEditDraftBudget",
  edit_budget_lines: "canEditDraftBudgetLines",
  edit_draft_budget_lines: "canEditDraftBudgetLines",
  deactivate_budget_line: "canDeactivateDraftBudgetLine",
  activate_budget: "canActivateBudget",
  archive_budget: "canArchiveBudget",
  forecast: "canUpdateBudgetForecast",
  update_budget_forecast: "canUpdateBudgetForecast",
  manage_members: "canManageMembers",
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

export function canViewCostControlBudgets(roleOrSession) {
  return costControlCapabilities(roleOrSession).canViewBudgets;
}

export function canCreateCostControlBudget(roleOrSession) {
  return costControlCapabilities(roleOrSession).canCreateBudget;
}

export function canEditCostControlDraftBudget(roleOrSession) {
  return costControlCapabilities(roleOrSession).canEditDraftBudget;
}

export function canEditCostControlDraftBudgetLines(roleOrSession) {
  return costControlCapabilities(roleOrSession).canEditDraftBudgetLines;
}

export function canDeactivateCostControlDraftBudgetLine(roleOrSession) {
  return costControlCapabilities(roleOrSession).canDeactivateDraftBudgetLine;
}

export function canActivateCostControlBudget(roleOrSession) {
  return costControlCapabilities(roleOrSession).canActivateBudget;
}

export function canArchiveCostControlBudget(roleOrSession) {
  return costControlCapabilities(roleOrSession).canArchiveBudget;
}

export function canUpdateCostControlBudgetForecast(roleOrSession) {
  return costControlCapabilities(roleOrSession).canUpdateBudgetForecast;
}
