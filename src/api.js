const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
let csrfTokenCache = "";

function readCookie(name) {
  const prefix = `${encodeURIComponent(name)}=`;
  const cookie = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix));

  return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : "";
}

function getCsrfToken() {
  return (
    readCookie("csrftoken") ||
    readCookie("csrf_token") ||
    csrfTokenCache
  );
}

async function ensureCsrfCookie(forceRefresh = false) {
  if (!forceRefresh && getCsrfToken()) return;

  const response = await fetch("/api/auth/csrf/", {
    credentials: "include",
    headers: { Accept: "application/json" },
  });

  if (!response.ok) {
    throw new ApiError(
      "The secure session could not be initialized. Refresh and try again.",
      response.status,
    );
  }

  try {
    const payload = await response.json();
    csrfTokenCache =
      payload?.csrfToken || payload?.csrf_token || getCsrfToken();
  } catch {
    csrfTokenCache = getCsrfToken();
  }

  if (!getCsrfToken()) {
    throw new ApiError(
      "The secure session could not be initialized. Refresh and try again.",
      response.status,
    );
  }
}

// The CSRF cookie name is deployment-specific (e.g. staging/production use
// a non-default name getCsrfToken() can't read directly), so requests rely
// on a cached token fetched once via /api/auth/csrf/. That cached token can
// go stale the moment the server rotates it (Django rotates the CSRF token
// on login, among other things), which a plain cookie read would otherwise
// pick up automatically. Detect that specific failure and retry once with
// a freshly fetched token instead of surfacing a confusing error.
function looksLikeCsrfFailure(status, payload) {
  if (status !== 403) return false;
  const detail = typeof payload?.detail === "string" ? payload.detail : "";
  return detail.toLowerCase().includes("csrf");
}

function firstError(value) {
  if (!value) return "";
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return firstError(value[0]);
  if (typeof value === "object") {
    for (const nested of Object.values(value)) {
      const message = firstError(nested);
      if (message) return message;
    }
  }
  return "";
}

function errorMessage(payload, status) {
  const message =
    firstError(payload?.detail) ||
    firstError(payload?.message) ||
    firstError(payload?.error) ||
    firstError(payload?.errors) ||
    firstError(payload);

  if (message) return message;
  if (status === 401) return "Please sign in to continue.";
  if (status === 403) return "You do not have permission to do that.";
  if (status === 404) return "The requested record could not be found.";
  if (status >= 500) return "BuildSight is temporarily unavailable.";
  return "The request could not be completed.";
}

export class ApiError extends Error {
  constructor(message, status = 0, details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

async function performRequest(path, options, method) {
  const headers = {
    Accept: "application/json",
    ...options.headers,
  };

  let body = options.body;
  if (body !== undefined && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(body);
  }

  const csrfToken = getCsrfToken();
  if (!SAFE_METHODS.has(method) && csrfToken) {
    headers["X-CSRFToken"] = csrfToken;
  }

  let response;
  try {
    response = await fetch(path, {
      ...options,
      method,
      body,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      "BuildSight could not reach the server. Check your connection and try again.",
    );
  }

  const contentType = response.headers.get("content-type") || "";
  let payload = null;

  if (response.status !== 204) {
    try {
      payload = contentType.includes("application/json")
        ? await response.json()
        : await response.text();
    } catch {
      payload = null;
    }
  }

  return { response, payload };
}

export async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  if (!SAFE_METHODS.has(method)) {
    await ensureCsrfCookie();
  }

  let { response, payload } = await performRequest(path, options, method);

  if (
    !response.ok &&
    !SAFE_METHODS.has(method) &&
    looksLikeCsrfFailure(response.status, payload)
  ) {
    await ensureCsrfCookie(true);
    ({ response, payload } = await performRequest(path, options, method));
  }

  if (!response.ok) {
    throw new ApiError(
      errorMessage(payload, response.status),
      response.status,
      payload,
    );
  }

  return payload;
}

function stageApprovalPath(opportunityId, sequence, action) {
  return `/api/opportunities/${opportunityId}/stages/${sequence}/approval/${action}/`;
}

export function submitStageApproval(opportunityId, sequence) {
  return api(stageApprovalPath(opportunityId, sequence, "submit"), {
    method: "POST",
    body: {},
  });
}

export function approveStageApproval(
  opportunityId,
  sequence,
  { comment = "", confirmSelfApproval = false } = {},
) {
  return api(stageApprovalPath(opportunityId, sequence, "approve"), {
    method: "POST",
    body: {
      comment,
      confirm_self_approval: confirmSelfApproval,
    },
  });
}

export function rejectStageApproval(
  opportunityId,
  sequence,
  { comment } = {},
) {
  return api(stageApprovalPath(opportunityId, sequence, "reject"), {
    method: "POST",
    body: { comment },
  });
}

export function listAcquisitions(opportunityId) {
  const query = new URLSearchParams({ opportunity: opportunityId });
  return api(`/api/acquisitions/?${query.toString()}`);
}

export function createAcquisition(opportunityId) {
  return api("/api/acquisitions/", {
    method: "POST",
    body: { opportunity: opportunityId },
  });
}

export function updateAcquisition(acquisitionId, values) {
  return api(`/api/acquisitions/${encodeURIComponent(acquisitionId)}/`, {
    method: "PATCH",
    body: values,
  });
}

export function updateAcquisitionContact(
  acquisitionId,
  role,
  values,
) {
  return api(
    `/api/acquisitions/${encodeURIComponent(acquisitionId)}/contacts/${encodeURIComponent(role)}/`,
    {
      method: "PATCH",
      body: values,
    },
  );
}

export function updateAcquisitionChecklist(
  acquisitionId,
  itemType,
  values,
) {
  return api(
    `/api/acquisitions/${encodeURIComponent(acquisitionId)}/checklist/${encodeURIComponent(itemType)}/`,
    {
      method: "PATCH",
      body: values,
    },
  );
}

export function acquisitionGateAction(
  acquisitionId,
  gate,
  action,
  values = {},
) {
  return api(
    `/api/acquisitions/${encodeURIComponent(acquisitionId)}/gates/${encodeURIComponent(gate)}/${encodeURIComponent(action)}/`,
    {
      method: "POST",
      body: values,
    },
  );
}

export function setAcquisitionPreclosingPolicy(
  acquisitionId,
  enabled,
) {
  return api(
    `/api/acquisitions/${encodeURIComponent(acquisitionId)}/preclosing-finance-policy/`,
    {
      method: "POST",
      body: { enabled },
    },
  );
}

export function listFinancialScenarios(opportunityId) {
  const query = new URLSearchParams({ opportunity: opportunityId });
  return api(`/api/financial-scenarios/?${query.toString()}`);
}

export function createFinancialScenario(values) {
  return api("/api/financial-scenarios/", {
    method: "POST",
    body: values,
  });
}

export function updateFinancialScenario(scenarioId, values) {
  return api(`/api/financial-scenarios/${scenarioId}/`, {
    method: "PATCH",
    body: values,
  });
}

export function financialScenarioAction(
  scenarioId,
  action,
  values = {},
) {
  return api(`/api/financial-scenarios/${scenarioId}/${action}/`, {
    method: "POST",
    body: values,
  });
}

export function listAiAnalyses(opportunityId) {
  const query = new URLSearchParams({ opportunity: opportunityId });
  return api(`/api/ai-analyses/?${query.toString()}`);
}

export function createAiAnalysis(opportunityId, idempotencyKey) {
  return api("/api/ai-analyses/", {
    method: "POST",
    body: {
      opportunity: opportunityId,
      idempotency_key: idempotencyKey,
    },
  });
}

export function getAiAnalysis(analysisId) {
  return api(`/api/ai-analyses/${analysisId}/`);
}

export function aiAnalysisAction(
  analysisId,
  action,
  values = {},
) {
  return api(`/api/ai-analyses/${analysisId}/${action}/`, {
    method: "POST",
    body: values,
  });
}

export function getAiAnalysisUsage() {
  return api("/api/ai-analyses/usage/");
}

function documentFormData(opportunityId, file, stageRecordId = null) {
  const body = new FormData();
  body.append("opportunity", opportunityId);
  if (stageRecordId) body.append("stage_record", stageRecordId);
  body.append("file", file);
  return body;
}

export function listDocuments(opportunityId) {
  const query = new URLSearchParams({ opportunity: opportunityId });
  return api(`/api/documents/?${query.toString()}`);
}

export function getDocument(documentId) {
  return api(`/api/documents/${encodeURIComponent(documentId)}/`);
}

export function uploadDocument(
  opportunityId,
  file,
  stageRecordId = null,
) {
  return api("/api/documents/", {
    method: "POST",
    body: documentFormData(opportunityId, file, stageRecordId),
  });
}

export function replaceDocument(documentId, file) {
  const body = new FormData();
  body.append("file", file);
  return api(
    `/api/documents/${encodeURIComponent(documentId)}/replace/`,
    {
      method: "POST",
      body,
    },
  );
}

export function archiveDocument(documentId) {
  return api(
    `/api/documents/${encodeURIComponent(documentId)}/archive/`,
    {
      method: "POST",
      body: {},
    },
  );
}

function queryPath(path, filters = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  const suffix = query.toString();
  return `${path}${suffix ? `?${suffix}` : ""}`;
}

export function getDashboardSummary() {
  return api("/api/dashboard/");
}

export function listOpportunitySearch(filters = {}) {
  return api(queryPath("/api/opportunities/search/", filters));
}

export function listExports(filters = {}) {
  return api(queryPath("/api/exports/", filters));
}

export function createExport(values) {
  return api("/api/exports/", {
    method: "POST",
    body: values,
  });
}

export function getExport(exportId) {
  return api(`/api/exports/${encodeURIComponent(exportId)}/`);
}

export function exportAction(exportId, action, values = {}) {
  return api(
    `/api/exports/${encodeURIComponent(exportId)}/${encodeURIComponent(action)}/`,
    {
      method: "POST",
      body: values,
    },
  );
}

export function listMemberships() {
  return api("/api/memberships/");
}

export function updateMembershipRole(membershipId, role) {
  return api(`/api/memberships/${encodeURIComponent(membershipId)}/`, {
    method: "PATCH",
    body: { role },
  });
}

export function deactivateMembership(membershipId) {
  return api(
    `/api/memberships/${encodeURIComponent(membershipId)}/deactivate/`,
    { method: "POST", body: {} },
  );
}

export function listInvitations() {
  return api("/api/invitations/");
}

export function createInvitation(values) {
  return api("/api/invitations/", { method: "POST", body: values });
}

export function resendInvitation(invitationId) {
  return api(
    `/api/invitations/${encodeURIComponent(invitationId)}/resend/`,
    { method: "POST", body: {} },
  );
}

export function revokeInvitation(invitationId) {
  return api(`/api/invitations/${encodeURIComponent(invitationId)}/`, {
    method: "DELETE",
  });
}

export function acceptInvitation(token) {
  return api("/api/invitations/accept/", {
    method: "POST",
    body: { token },
  });
}

export function listTasks(filters = {}) {
  return api(queryPath("/api/tasks/", filters));
}

export function createTask(values) {
  return api("/api/tasks/", {
    method: "POST",
    body: values,
  });
}

export function updateTask(taskId, values) {
  return api(`/api/tasks/${encodeURIComponent(taskId)}/`, {
    method: "PATCH",
    body: values,
  });
}

export function listComments(filters = {}) {
  return api(queryPath("/api/comments/", filters));
}

export function createComment(values) {
  return api("/api/comments/", {
    method: "POST",
    body: values,
  });
}

export function updateComment(commentId, body) {
  return api(`/api/comments/${encodeURIComponent(commentId)}/`, {
    method: "PATCH",
    body: { body },
  });
}

export function listNotifications(filters = {}) {
  return api(queryPath("/api/notifications/", filters));
}

export function getUnreadNotificationCount() {
  return api("/api/notifications/unread-count/");
}

export function markNotificationRead(notificationId) {
  return api(
    `/api/notifications/${encodeURIComponent(notificationId)}/read/`,
    {
      method: "POST",
      body: {},
    },
  );
}

export function markAllNotificationsRead() {
  return api("/api/notifications/mark-all-read/", {
    method: "POST",
    body: {},
  });
}

function downloadFilename(response, fallback) {
  const disposition =
    response.headers.get("content-disposition") || "";
  const encoded = disposition.match(
    /filename\*=UTF-8''([^;]+)/i,
  )?.[1];
  const plain = disposition.match(/filename="?([^";]+)"?/i)?.[1];
  let candidate = fallback || "document";

  if (encoded) {
    try {
      candidate = decodeURIComponent(encoded);
    } catch {
      candidate = fallback || "document";
    }
  } else if (plain) {
    candidate = plain;
  }

  return candidate.split(/[\\/]/).pop() || "document";
}

async function downloadPrivateFile(path, fallbackFilename) {
  let response;
  try {
    response = await fetch(path, {
      credentials: "include",
      headers: { Accept: "application/octet-stream" },
    });
  } catch {
    throw new ApiError(
      "BuildSight could not reach the server. Check your connection and try again.",
    );
  }

  if (!response.ok) {
    const contentType = response.headers.get("content-type") || "";
    let payload = null;
    try {
      payload = contentType.includes("application/json")
        ? await response.json()
        : await response.text();
    } catch {
      payload = null;
    }
    throw new ApiError(
      errorMessage(payload, response.status),
      response.status,
      payload,
    );
  }

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = downloadFilename(response, fallbackFilename);
  link.hidden = true;
  document.body.append(link);
  try {
    link.click();
  } finally {
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
  }
}

export function downloadDocument(documentId, fallbackFilename) {
  return downloadPrivateFile(
    `/api/documents/${encodeURIComponent(documentId)}/download/`,
    fallbackFilename,
  );
}

export function downloadExport(exportId, fallbackFilename) {
  return downloadPrivateFile(
    `/api/exports/${encodeURIComponent(exportId)}/download/`,
    fallbackFilename,
  );
}

export function fieldErrors(error) {
  const details = error?.details;
  if (!details || typeof details !== "object" || Array.isArray(details)) {
    return {};
  }

  const source =
    details.errors && typeof details.errors === "object"
      ? details.errors
      : details;

  const result = {};
  const collect = (value) => {
    if (!value || typeof value !== "object" || Array.isArray(value)) return;
    for (const [key, nested] of Object.entries(value)) {
      if (["detail", "message", "error", "non_field_errors"].includes(key)) {
        continue;
      }
      if (nested && typeof nested === "object" && !Array.isArray(nested)) {
        collect(nested);
      } else {
        const message = firstError(nested);
        if (message) result[key] = message;
      }
    }
  };

  collect(source);
  return result;
}
