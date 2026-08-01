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
  const [entities, projects, activeCostCodes] = await Promise.all([
    countEntities({ include_inactive: true }),
    listAllProjects({ include_inactive: true }),
    countCostCodes({ is_active: true }),
  ]);
  const scopedCounts = await projectScopedCounts(projects);
  return {
    entities,
    projects: projects.length,
    activePhases: scopedCounts.activePhases,
    activeCostCodes,
    projectCostCodeAssignments: scopedCounts.projectCostCodeAssignments,
  };
}

export const getCostControlSummary = getCostControlCounts;
