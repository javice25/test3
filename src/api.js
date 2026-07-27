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

async function ensureCsrfCookie() {
  if (getCsrfToken()) return;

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

export async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  if (!SAFE_METHODS.has(method)) {
    await ensureCsrfCookie();
  }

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
