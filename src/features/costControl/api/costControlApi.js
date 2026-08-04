import { api, fieldErrors } from "../../../api.js";
import {
  fetchAllPages,
  fetchPageCount,
  normalizePagination,
} from "../utils/pagination.js";

const API_BASE = "/api/cost-control";
const COMMON_LIST_FILTERS = [
  "search",
  "ordering",
  "page",
  "page_size",
  "include_inactive",
];

const ENTITY_FIELDS = [
  "code",
  "legal_name",
  "display_name",
  "entity_type",
  "external_id",
  "notes",
];
const PROJECT_FIELDS = [
  "entity",
  "code",
  "name",
  "description",
  "project_type",
  "currency",
  "timezone",
  "start_date",
  "target_completion_date",
  "external_id",
];
const PHASE_FIELDS = [
  "project",
  "code",
  "name",
  "description",
  "sort_order",
  "start_date",
  "target_end_date",
  "actual_end_date",
];
const COST_CODE_FIELDS = [
  "parent",
  "code",
  "name",
  "description",
  "sort_order",
  "external_id",
];
const PROJECT_COST_CODE_FIELDS = [
  "project",
  "phase",
  "cost_code",
  "project_alias",
  "description_override",
  "sort_order",
];
const PROJECT_BUDGET_CREATE_FIELDS = [
  "project",
  "name",
  "version_number",
  "currency",
  "notes",
];
const PROJECT_BUDGET_UPDATE_FIELDS = [
  "name",
  "version_number",
  "currency",
  "notes",
];
const BUDGET_LINE_CREATE_FIELDS = [
  "budget",
  "project_cost_code",
  "original_amount",
  "forecast_to_complete",
  "notes",
  "sort_order",
];
const BUDGET_LINE_UPDATE_FIELDS = [
  "original_amount",
  "forecast_to_complete",
  "notes",
  "sort_order",
];
const BUDGET_LINE_BULK_FIELDS = [
  "project_cost_code",
  "original_amount",
  "forecast_to_complete",
  "notes",
  "sort_order",
];
const VENDOR_FIELDS = [
  "vendor_code",
  "legal_name",
  "display_name",
  "vendor_type",
  "tax_id_last_four",
  "email",
  "phone",
  "website",
  "address_line_1",
  "address_line_2",
  "city",
  "state_or_region",
  "postal_code",
  "country",
  "notes",
];
const VENDOR_CONTACT_CREATE_FIELDS = [
  "first_name",
  "last_name",
  "title",
  "email",
  "phone",
  "is_primary",
];
const VENDOR_CONTACT_UPDATE_FIELDS = [
  "first_name",
  "last_name",
  "title",
  "email",
  "phone",
];
const COMMITMENT_FIELDS = [
  "vendor",
  "commitment_number",
  "title",
  "commitment_type",
  "description",
  "executed_date",
  "start_date",
  "completion_date",
  "currency",
  "retention_percent",
  "payment_terms",
  "external_reference",
  "notes",
];
const COMMITMENT_LINE_FIELDS = [
  "project_cost_code",
  "line_number",
  "description",
  "quantity",
  "unit_cost",
  "notes",
];

function pick(source, allowedFields) {
  const result = {};
  if (!source || typeof source !== "object" || Array.isArray(source)) {
    return result;
  }
  for (const field of allowedFields) {
    if (
      Object.prototype.hasOwnProperty.call(source, field) &&
      source[field] !== undefined
    ) {
      result[field] = source[field];
    }
  }
  return result;
}

function resourceId(value, label) {
  const normalized = String(value ?? "").trim();
  if (!normalized) throw new TypeError(`${label} is required.`);
  return encodeURIComponent(normalized);
}

function queryValue(value) {
  if (Array.isArray(value)) return value.join(",");
  return String(value);
}

function collectionPath(resource, filters = {}, resourceFilters = []) {
  const query = new URLSearchParams();
  const safeFilters = pick(filters, [
    ...COMMON_LIST_FILTERS,
    ...resourceFilters,
  ]);
  for (const [key, value] of Object.entries(safeFilters)) {
    if (value !== null && value !== "") query.set(key, queryValue(value));
  }
  const suffix = query.toString();
  return `${API_BASE}/${resource}/${suffix ? `?${suffix}` : ""}`;
}

function detailPath(resource, id, action = "") {
  const base = `${API_BASE}/${resource}/${resourceId(id, `${resource} id`)}/`;
  return action ? `${base}${action}/` : base;
}

function createResource(resource, fields, values) {
  return api(`${API_BASE}/${resource}/`, {
    method: "POST",
    body: pick(values, fields),
  });
}

function updateResource(resource, fields, id, values) {
  return api(detailPath(resource, id), {
    method: "PATCH",
    body: pick(values, fields),
  });
}

function deactivateResource(resource, id) {
  return api(detailPath(resource, id, "deactivate"), {
    method: "POST",
    body: {},
  });
}

function nestedCollectionPath(
  parentResource,
  parentId,
  childResource,
  filters = {},
  resourceFilters = [],
) {
  const query = new URLSearchParams();
  const safeFilters = pick(filters, [
    ...COMMON_LIST_FILTERS,
    ...resourceFilters,
  ]);
  for (const [key, value] of Object.entries(safeFilters)) {
    if (value !== null && value !== "") query.set(key, queryValue(value));
  }
  const suffix = query.toString();
  return (
    `${API_BASE}/${parentResource}/` +
    `${resourceId(parentId, `${parentResource} id`)}/${childResource}/` +
    `${suffix ? `?${suffix}` : ""}`
  );
}

function detailActionPath(resource, id, action, filters = {}, resourceFilters = []) {
  const query = new URLSearchParams();
  const safeFilters = pick(filters, [
    ...COMMON_LIST_FILTERS,
    ...resourceFilters,
  ]);
  for (const [key, value] of Object.entries(safeFilters)) {
    if (value !== null && value !== "") query.set(key, queryValue(value));
  }
  const suffix = query.toString();
  return `${detailPath(resource, id, action)}${suffix ? `?${suffix}` : ""}`;
}

function scopedProjectFilters(projectOrFilters, filters = {}) {
  if (
    projectOrFilters &&
    typeof projectOrFilters === "object" &&
    !Array.isArray(projectOrFilters)
  ) {
    return projectOrFilters;
  }
  return { ...filters, project: projectOrFilters };
}

function scopedBudgetFilters(budgetOrFilters, filters = {}) {
  if (
    budgetOrFilters &&
    typeof budgetOrFilters === "object" &&
    !Array.isArray(budgetOrFilters)
  ) {
    return budgetOrFilters;
  }
  return { ...filters, budget: budgetOrFilters };
}

export { fieldErrors, normalizePagination };
export const costControlFieldErrors = fieldErrors;

export function listEntities(filters = {}) {
  return api(collectionPath("entities", filters, ["status", "entity_type"]));
}

export function getEntity(entityId) {
  return api(detailPath("entities", entityId));
}

export function createEntity(values) {
  return createResource("entities", ENTITY_FIELDS, values);
}

export function updateEntity(entityId, values) {
  return updateResource("entities", ENTITY_FIELDS, entityId, values);
}

export function deactivateEntity(entityId) {
  return deactivateResource("entities", entityId);
}

export function listProjects(filters = {}) {
  return api(
    collectionPath("projects", filters, ["entity", "status", "project_type"]),
  );
}

export function getProject(projectId) {
  return api(detailPath("projects", projectId));
}

export function createProject(values) {
  return createResource("projects", PROJECT_FIELDS, values);
}

export function updateProject(projectId, values) {
  return updateResource("projects", PROJECT_FIELDS, projectId, values);
}

export function deactivateProject(projectId) {
  return deactivateResource("projects", projectId);
}

export function listPhases(projectOrFilters, filters = {}) {
  return api(
    collectionPath(
      "phases",
      scopedProjectFilters(projectOrFilters, filters),
      ["project", "status"],
    ),
  );
}

export function getPhase(phaseId) {
  return api(detailPath("phases", phaseId));
}

export function createPhase(values) {
  return createResource("phases", PHASE_FIELDS, values);
}

export function updatePhase(phaseId, values) {
  return updateResource("phases", PHASE_FIELDS, phaseId, values);
}

export function deactivatePhase(phaseId) {
  return deactivateResource("phases", phaseId);
}

export function reorderPhases(projectId, orderedPhaseIds) {
  return api(`${API_BASE}/phases/reorder/`, {
    method: "POST",
    body: {
      project: String(projectId ?? ""),
      ordered_phase_ids: Array.isArray(orderedPhaseIds)
        ? orderedPhaseIds.map((id) => String(id))
        : [],
    },
  });
}

export const reorderProjectPhases = reorderPhases;

export function listCostCodes(filters = {}) {
  return api(collectionPath("cost-codes", filters, ["is_active", "parent"]));
}

export function getCostCode(costCodeId) {
  return api(detailPath("cost-codes", costCodeId));
}

export function createCostCode(values) {
  return createResource("cost-codes", COST_CODE_FIELDS, values);
}

export function updateCostCode(costCodeId, values) {
  return updateResource("cost-codes", COST_CODE_FIELDS, costCodeId, values);
}

export function deactivateCostCode(costCodeId) {
  return deactivateResource("cost-codes", costCodeId);
}

export function getCostCodeHierarchy(filters = {}) {
  const path = collectionPath("cost-codes/hierarchy", filters, [
    "is_active",
    "parent",
  ]);
  return api(path);
}

export const listCostCodeHierarchy = getCostCodeHierarchy;

export function listProjectCostCodes(projectOrFilters, filters = {}) {
  return api(
    collectionPath(
      "project-cost-codes",
      scopedProjectFilters(projectOrFilters, filters),
      ["project", "phase", "is_active"],
    ),
  );
}

export function getProjectCostCode(projectCostCodeId) {
  return api(detailPath("project-cost-codes", projectCostCodeId));
}

export function createProjectCostCode(values) {
  return createResource(
    "project-cost-codes",
    PROJECT_COST_CODE_FIELDS,
    values,
  );
}

export function updateProjectCostCode(projectCostCodeId, values) {
  return updateResource(
    "project-cost-codes",
    PROJECT_COST_CODE_FIELDS,
    projectCostCodeId,
    values,
  );
}

export function deactivateProjectCostCode(projectCostCodeId) {
  return deactivateResource("project-cost-codes", projectCostCodeId);
}

export const listProjectCostCodeAssignments = listProjectCostCodes;
export const getProjectCostCodeAssignment = getProjectCostCode;
export const createProjectCostCodeAssignment = createProjectCostCode;
export const updateProjectCostCodeAssignment = updateProjectCostCode;
export const deactivateProjectCostCodeAssignment = deactivateProjectCostCode;

export function listProjectBudgets(projectOrFilters, filters = {}) {
  return api(
    collectionPath(
      "budgets",
      scopedProjectFilters(projectOrFilters, filters),
      ["project", "status", "version_number"],
    ),
  );
}

export function getBudget(budgetId) {
  return api(detailPath("budgets", budgetId));
}

export function createBudget(values) {
  return createResource("budgets", PROJECT_BUDGET_CREATE_FIELDS, values);
}

export function updateDraftBudget(budgetId, values) {
  return updateResource(
    "budgets",
    PROJECT_BUDGET_UPDATE_FIELDS,
    budgetId,
    values,
  );
}

export function activateBudget(budgetId) {
  return api(detailPath("budgets", budgetId, "activate"), {
    method: "POST",
    body: {},
  });
}

export function archiveBudget(budgetId, reasonOrValues = "") {
  const reason =
    reasonOrValues && typeof reasonOrValues === "object"
      ? reasonOrValues.reason
      : reasonOrValues;
  return api(detailPath("budgets", budgetId, "archive"), {
    method: "POST",
    body: { reason: String(reason ?? "") },
  });
}

export function getBudgetSummary(budgetId) {
  return api(detailPath("budgets", budgetId, "summary"));
}

export function listBudgetLines(budgetOrFilters, filters = {}) {
  return api(
    collectionPath(
      "budget-lines",
      scopedBudgetFilters(budgetOrFilters, filters),
      ["budget", "phase", "project_cost_code", "is_active"],
    ),
  );
}

export function getBudgetLine(budgetLineId) {
  return api(detailPath("budget-lines", budgetLineId));
}

export function createBudgetLine(values) {
  return createResource(
    "budget-lines",
    BUDGET_LINE_CREATE_FIELDS,
    values,
  );
}

export function updateDraftBudgetLine(budgetLineId, values) {
  return updateResource(
    "budget-lines",
    BUDGET_LINE_UPDATE_FIELDS,
    budgetLineId,
    values,
  );
}

export function deactivateBudgetLine(budgetLineId) {
  return api(detailPath("budget-lines", budgetLineId, "deactivate"), {
    method: "POST",
    body: {},
  });
}

export function bulkUpsertBudgetLines(budgetId, linesOrPayload = []) {
  const source = Array.isArray(linesOrPayload)
    ? linesOrPayload
    : linesOrPayload?.lines;
  const lines = Array.isArray(source)
    ? source.map((line) => pick(line, BUDGET_LINE_BULK_FIELDS))
    : [];
  return api(detailPath("budgets", budgetId, "lines/bulk-upsert"), {
    method: "POST",
    body: { lines },
  });
}

export function updateBudgetLineForecast(
  budgetLineId,
  valuesOrAmount,
  reason = "",
) {
  const values =
    valuesOrAmount &&
    typeof valuesOrAmount === "object" &&
    !Array.isArray(valuesOrAmount)
      ? valuesOrAmount
      : {
          forecast_to_complete: valuesOrAmount,
          reason,
        };
  return api(detailPath("budget-lines", budgetLineId, "forecast"), {
    method: "POST",
    body: pick(values, ["forecast_to_complete", "reason"]),
  });
}

export const listBudgets = listProjectBudgets;
export const getProjectBudget = getBudget;
export const createProjectBudget = createBudget;
export const updateProjectBudget = updateDraftBudget;
export const activateProjectBudget = activateBudget;
export const archiveProjectBudget = archiveBudget;
export const getProjectBudgetSummary = getBudgetSummary;
export const bulkSaveDraftBudgetLines = bulkUpsertBudgetLines;
export const saveDraftBudgetLines = bulkUpsertBudgetLines;
export const updateActiveBudgetForecast = updateBudgetLineForecast;

export function listVendors(filters = {}) {
  return api(collectionPath("vendors", filters, ["vendor_type", "is_active"]));
}

export function getVendor(vendorId) {
  return api(detailPath("vendors", vendorId));
}

export function createVendor(values) {
  return createResource("vendors", VENDOR_FIELDS, values);
}

export function updateVendor(vendorId, values) {
  return updateResource("vendors", VENDOR_FIELDS, vendorId, values);
}

export function deactivateVendor(vendorId) {
  return deactivateResource("vendors", vendorId);
}

export function reactivateVendor(vendorId) {
  return api(detailPath("vendors", vendorId, "reactivate"), {
    method: "POST",
    body: {},
  });
}

export function listVendorContacts(vendorId, filters = {}) {
  return api(
    nestedCollectionPath("vendors", vendorId, "contacts", filters, [
      "is_active",
      "is_primary",
    ]),
  );
}

export function createVendorContact(vendorId, values) {
  return api(nestedCollectionPath("vendors", vendorId, "contacts"), {
    method: "POST",
    body: pick(values, VENDOR_CONTACT_CREATE_FIELDS),
  });
}

export function updateVendorContact(contactId, values) {
  return updateResource(
    "vendor-contacts",
    VENDOR_CONTACT_UPDATE_FIELDS,
    contactId,
    values,
  );
}

export function deactivateVendorContact(contactId) {
  return deactivateResource("vendor-contacts", contactId);
}

export function makeVendorContactPrimary(contactId) {
  return api(detailPath("vendor-contacts", contactId, "make-primary"), {
    method: "POST",
    body: {},
  });
}

export function listAllVendors(filters = {}, options) {
  return fetchAllPages(listVendors, filters, options);
}

export function countVendors(filters = {}) {
  return fetchPageCount(listVendors, filters);
}

export function listAllVendorContacts(vendorId, filters = {}, options) {
  return fetchAllPages(
    (pageFilters) => listVendorContacts(vendorId, pageFilters),
    filters,
    options,
  );
}

export function listCommitments(projectId, filters = {}) {
  return api(
    nestedCollectionPath("projects", projectId, "commitments", filters, [
      "status",
      "commitment_type",
      "vendor",
    ]),
  );
}

export function getCommitment(commitmentId) {
  return api(detailPath("commitments", commitmentId));
}

export function createCommitment(projectId, values) {
  return api(nestedCollectionPath("projects", projectId, "commitments"), {
    method: "POST",
    body: pick(values, COMMITMENT_FIELDS),
  });
}

export function updateDraftCommitment(commitmentId, values) {
  return updateResource("commitments", COMMITMENT_FIELDS, commitmentId, values);
}

export function executeCommitment(commitmentId) {
  return api(detailPath("commitments", commitmentId, "execute"), {
    method: "POST",
    body: {},
  });
}

export function voidCommitment(commitmentId, reason) {
  return api(detailPath("commitments", commitmentId, "void"), {
    method: "POST",
    body: { reason: String(reason ?? "") },
  });
}

export function getCommitmentSummary(commitmentId) {
  return api(detailPath("commitments", commitmentId, "summary"));
}

export function getCommitmentHistory(commitmentId, filters = {}) {
  return api(
    detailActionPath("commitments", commitmentId, "history", filters, [
      "page",
      "page_size",
    ]),
  );
}

export function listAllCommitments(projectId, filters = {}, options) {
  return fetchAllPages(
    (pageFilters) => listCommitments(projectId, pageFilters),
    filters,
    options,
  );
}

export function listCommitmentLines(commitmentId, filters = {}) {
  return api(
    nestedCollectionPath("commitments", commitmentId, "lines", filters, [
      "is_active",
      "project_cost_code",
    ]),
  );
}

export function getCommitmentLine(lineId) {
  return api(detailPath("commitment-lines", lineId));
}

export function createCommitmentLine(commitmentId, values) {
  return api(nestedCollectionPath("commitments", commitmentId, "lines"), {
    method: "POST",
    body: pick(values, COMMITMENT_LINE_FIELDS),
  });
}

export function updateCommitmentLine(lineId, values) {
  return updateResource(
    "commitment-lines",
    COMMITMENT_LINE_FIELDS,
    lineId,
    values,
  );
}

export function deactivateCommitmentLine(lineId) {
  return deactivateResource("commitment-lines", lineId);
}

export function listAllCommitmentLines(commitmentId, filters = {}, options) {
  return fetchAllPages(
    (pageFilters) => listCommitmentLines(commitmentId, pageFilters),
    filters,
    options,
  );
}

export function listAllEntities(filters = {}, options) {
  return fetchAllPages(listEntities, filters, options);
}

export function listAllProjects(filters = {}, options) {
  return fetchAllPages(listProjects, filters, options);
}

export function listAllPhases(projectOrFilters, filters = {}, options) {
  const scoped = scopedProjectFilters(projectOrFilters, filters);
  return fetchAllPages(listPhases, scoped, options);
}

export function listAllCostCodes(filters = {}, options) {
  return fetchAllPages(listCostCodes, filters, options);
}

export function listAllProjectCostCodes(
  projectOrFilters,
  filters = {},
  options,
) {
  const scoped = scopedProjectFilters(projectOrFilters, filters);
  return fetchAllPages(listProjectCostCodes, scoped, options);
}

export function listAllProjectBudgets(
  projectOrFilters,
  filters = {},
  options,
) {
  const scoped = scopedProjectFilters(projectOrFilters, filters);
  return fetchAllPages(listProjectBudgets, scoped, options);
}

export function listAllBudgetLines(
  budgetOrFilters,
  filters = {},
  options,
) {
  const scoped = scopedBudgetFilters(budgetOrFilters, filters);
  return fetchAllPages(listBudgetLines, scoped, options);
}

export function countEntities(filters = {}) {
  return fetchPageCount(listEntities, filters);
}

export function countProjects(filters = {}) {
  return fetchPageCount(listProjects, filters);
}

export function countPhases(projectOrFilters, filters = {}) {
  return fetchPageCount(
    listPhases,
    scopedProjectFilters(projectOrFilters, filters),
  );
}

export function countCostCodes(filters = {}) {
  return fetchPageCount(listCostCodes, filters);
}

export function countProjectCostCodes(projectOrFilters, filters = {}) {
  return fetchPageCount(
    listProjectCostCodes,
    scopedProjectFilters(projectOrFilters, filters),
  );
}

export function countProjectBudgets(projectOrFilters, filters = {}) {
  return fetchPageCount(
    listProjectBudgets,
    scopedProjectFilters(projectOrFilters, filters),
  );
}

export function countBudgetLines(budgetOrFilters, filters = {}) {
  return fetchPageCount(
    listBudgetLines,
    scopedBudgetFilters(budgetOrFilters, filters),
  );
}

async function projectScopedCounts(projects, workerCount = 6) {
  let nextIndex = 0;
  let activePhases = 0;
  let projectCostCodeAssignments = 0;

  async function worker() {
    while (nextIndex < projects.length) {
      const project = projects[nextIndex];
      nextIndex += 1;
      const [phaseCount, assignmentCount] = await Promise.all([
        countPhases(project.id, { status: "active" }),
        countProjectCostCodes(project.id, { include_inactive: true }),
      ]);
      activePhases += phaseCount;
      projectCostCodeAssignments += assignmentCount;
    }
  }

  await Promise.all(
    Array.from(
      { length: Math.min(workerCount, projects.length) },
      () => worker(),
    ),
  );
  return { activePhases, projectCostCodeAssignments };
}

export async function getCostControlCounts() {
  const [entities, projects, activeCostCodes, activeVendors] = await Promise.all([
    countEntities({ include_inactive: true }),
    listAllProjects({ include_inactive: true }),
    countCostCodes({ is_active: true }),
    countVendors({ is_active: true }),
  ]);
  const scopedCounts = await projectScopedCounts(projects);
  return {
    entities,
    projects: projects.length,
    activePhases: scopedCounts.activePhases,
    activeCostCodes,
    projectCostCodeAssignments: scopedCounts.projectCostCodeAssignments,
    activeVendors,
  };
}

export const getCostControlSummary = getCostControlCounts;
