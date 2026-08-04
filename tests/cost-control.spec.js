import { expect, test } from "@playwright/test";

const NOW = "2026-07-31T16:00:00Z";
const LATER = "2026-07-31T17:00:00Z";

const IDS = {
  organization: "00000000-0000-4000-8000-000000000001",
  entity: "00000000-0000-4000-8000-000000000101",
  secondEntity: "00000000-0000-4000-8000-000000000102",
  project: "00000000-0000-4000-8000-000000000201",
  secondProject: "00000000-0000-4000-8000-000000000202",
  phase: "00000000-0000-4000-8000-000000000301",
  secondPhase: "00000000-0000-4000-8000-000000000302",
  foreignPhase: "00000000-0000-4000-8000-000000000303",
  costCode: "00000000-0000-4000-8000-000000000401",
  childCostCode: "00000000-0000-4000-8000-000000000402",
  grandchildCostCode: "00000000-0000-4000-8000-000000000403",
  inactiveCostCode: "00000000-0000-4000-8000-000000000404",
  assignment: "00000000-0000-4000-8000-000000000501",
  secondAssignment: "00000000-0000-4000-8000-000000000502",
  foreignAssignment: "00000000-0000-4000-8000-000000000503",
  budget: "00000000-0000-4000-8000-000000000601",
  secondBudget: "00000000-0000-4000-8000-000000000602",
  archivedBudget: "00000000-0000-4000-8000-000000000603",
  budgetLine: "00000000-0000-4000-8000-000000000701",
  secondBudgetLine: "00000000-0000-4000-8000-000000000702",
};

const USERS = {
  owner: {
    id: "cost-control-owner",
    email: "owner@cost-control.example",
    first_name: "Avery",
    last_name: "Owner",
    email_verified: true,
  },
  team_member: {
    id: "cost-control-team-member",
    email: "team@cost-control.example",
    first_name: "Taylor",
    last_name: "Builder",
    email_verified: true,
  },
  viewer: {
    id: "cost-control-viewer",
    email: "viewer@cost-control.example",
    first_name: "Reese",
    last_name: "Viewer",
    email_verified: true,
  },
};

const ORGANIZATION = {
  id: IDS.organization,
  name: "Cost Control Test Development",
  slug: "cost-control-test-development",
  timezone_name: "America/Los_Angeles",
};

function entity(overrides = {}) {
  return {
    id: IDS.entity,
    organization: IDS.organization,
    code: "ENTITY-A",
    legal_name: "Foundation Entity LLC",
    display_name: "Foundation Entity",
    entity_type: "LLC",
    status: "active",
    external_id: "",
    notes: "",
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function project(overrides = {}) {
  return {
    id: IDS.project,
    organization: IDS.organization,
    entity: IDS.entity,
    code: "PROJECT-A",
    name: "Foundation Project",
    description: "A cost-control foundation project.",
    project_type: "Mixed-use",
    status: "active",
    currency: "USD",
    timezone: "America/Los_Angeles",
    start_date: "2026-08-01",
    target_completion_date: "2028-12-31",
    external_id: "",
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function phase(overrides = {}) {
  return {
    id: IDS.phase,
    organization: IDS.organization,
    project: IDS.project,
    code: "PRECON",
    name: "Preconstruction",
    description: "Configurable project cost-control phase.",
    sort_order: 10,
    status: "active",
    start_date: "2026-08-01",
    target_end_date: "2026-12-31",
    actual_end_date: null,
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function costCode(overrides = {}) {
  return {
    id: IDS.costCode,
    organization: IDS.organization,
    parent: null,
    code: "01-000",
    name: "General requirements",
    description: "Reusable organization cost code.",
    sort_order: 10,
    is_active: true,
    external_id: "",
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function assignment(overrides = {}) {
  return {
    id: IDS.assignment,
    organization: IDS.organization,
    project: IDS.project,
    phase: IDS.phase,
    cost_code: IDS.costCode,
    project_alias: "Project general conditions",
    description_override: "Project-specific general conditions scope.",
    sort_order: 10,
    is_active: true,
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function budget(overrides = {}) {
  return {
    id: IDS.budget,
    organization: IDS.organization,
    project: IDS.project,
    name: "Approved development budget",
    version_number: 1,
    status: "draft",
    currency: "USD",
    notes: "Working project budget.",
    activated_at: null,
    activated_by: null,
    archived_at: null,
    archived_by: null,
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function moneyMetrics(overrides = {}) {
  return {
    original_budget: "1000.00",
    approved_changes: "0.00",
    revised_budget: "1000.00",
    committed: "0.00",
    incurred: "0.00",
    paid: "0.00",
    retainage_held: "0.00",
    effective_forecast_to_complete: "1000.00",
    projected_final_cost: "1000.00",
    variance_to_budget: "0.00",
    uncommitted_balance: "1000.00",
    unpaid_budget_balance: "1000.00",
    percent_paid: "0.00",
    ...overrides,
  };
}

function budgetLine(overrides = {}) {
  return {
    id: IDS.budgetLine,
    organization: IDS.organization,
    budget: IDS.budget,
    project_cost_code: IDS.assignment,
    original_amount: "1000.00",
    forecast_to_complete: null,
    notes: "Initial allowance.",
    sort_order: 10,
    is_active: true,
    calculations: moneyMetrics(),
    created_at: NOW,
    updated_at: LATER,
    ...overrides,
  };
}

function budgetSummary(overrides = {}) {
  const totals = moneyMetrics();
  return {
    budget_id: IDS.budget,
    project_id: IDS.project,
    currency: "USD",
    lines: [
      {
        budget_line_id: IDS.budgetLine,
        project_cost_code_id: IDS.assignment,
        phase_id: IDS.phase,
        cost_code_id: IDS.costCode,
        top_level_cost_code_id: IDS.costCode,
        ...moneyMetrics(),
      },
    ],
    phases: [
      {
        phase_id: IDS.phase,
        phase_code: "PRECON",
        phase_name: "Preconstruction",
        ...totals,
      },
    ],
    divisions: [
      {
        cost_code_id: IDS.costCode,
        cost_code_code: "01-000",
        cost_code_name: "General requirements",
        ...totals,
      },
    ],
    totals,
    ...overrides,
  };
}

function livingBudgetScenario(overrides = {}) {
  return {
    entities: [{}],
    projects: [{}],
    phases: [{}],
    costCodes: [{}],
    assignments: [{}],
    budgets: [{}],
    budgetLines: [{}],
    summaries: [{}],
    ...overrides,
  };
}

function bodyOf(request) {
  try {
    return request.postDataJSON();
  } catch {
    return {};
  }
}

async function fulfillJson(route, body, status = 200) {
  await route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

function pageOf(items, url) {
  const page = Math.max(1, Number(url.searchParams.get("page")) || 1);
  const pageSize = Math.min(
    100,
    Math.max(1, Number(url.searchParams.get("page_size")) || 50),
  );
  const start = (page - 1) * pageSize;
  const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
  return {
    count: items.length,
    page,
    page_size: pageSize,
    total_pages: totalPages,
    next: page < totalPages ? page + 1 : null,
    previous: page > 1 ? page - 1 : null,
    results: items.slice(start, start + pageSize),
  };
}

function booleanParam(value) {
  return ["1", "true", "yes", "on"].includes(
    String(value || "").toLowerCase(),
  );
}

function searched(items, url, fields) {
  const needle = (url.searchParams.get("search") || "").trim().toLowerCase();
  if (!needle) return [...items];
  return items.filter((item) =>
    fields.some((field) =>
      String(item[field] || "")
        .toLowerCase()
        .includes(needle),
    ),
  );
}

function sorted(items, url, fallbackFields) {
  const raw = url.searchParams.get("ordering") || fallbackFields.join(",");
  const fields = raw.split(",").filter(Boolean);
  return [...items].sort((left, right) => {
    for (const rawField of fields) {
      const descending = rawField.startsWith("-");
      const field = descending ? rawField.slice(1) : rawField;
      const comparison = String(left[field] ?? "").localeCompare(
        String(right[field] ?? ""),
        undefined,
        { numeric: true },
      );
      if (comparison) return descending ? -comparison : comparison;
    }
    return 0;
  });
}

function hierarchyFrom(items) {
  const nodes = new Map(
    items.map((item) => [item.id, { ...item, children: [] }]),
  );
  const roots = [];
  for (const node of nodes.values()) {
    if (node.parent && nodes.has(node.parent)) {
      nodes.get(node.parent).children.push(node);
    } else {
      roots.push(node);
    }
  }
  const order = (values) => {
    values.sort(
      (left, right) =>
        left.sort_order - right.sort_order || left.code.localeCompare(right.code),
    );
    values.forEach((value) => order(value.children));
  };
  order(roots);
  return roots;
}

function sessionPayload(state) {
  if (!state.authenticated) return { authenticated: false };
  return {
    authenticated: true,
    user: state.user,
    organization: state.organization,
    membership:
      state.organization && state.role
        ? {
            id: "cost-control-membership",
            user: state.user,
            role: state.role,
            role_label:
              state.role === "viewer"
                ? "Viewer"
                : state.role === "team_member"
                  ? "Team Member"
                  : "Owner",
          }
        : null,
    product_access: state.productAccess,
  };
}

function consumeFailure(state, key) {
  const configured = state.failures.get(key);
  if (!configured) return null;
  if (Array.isArray(configured)) {
    const next = configured.shift() || null;
    if (!configured.length) state.failures.delete(key);
    return next;
  }
  if (configured.once !== false) state.failures.delete(key);
  return configured;
}

async function installCostControlApiMock(page, options = {}) {
  const role = options.role === undefined ? "owner" : options.role;
  const state = {
    authenticated: options.authenticated ?? true,
    organization:
      options.organization === undefined ? ORGANIZATION : options.organization,
    role,
    user: options.user || USERS[role] || USERS.owner,
    productAccess: options.productAccess || {
      mode: "COST_CONTROL",
      can_access_cost_control: true,
      can_access_legacy_opportunities: false,
      default_path: "/cost-control",
    },
    memberships: structuredClone(options.memberships || [
      {
        id: "cost-control-membership",
        user: USERS.owner,
        role: "owner",
        role_label: "Owner",
        is_active: true,
      },
      {
        id: "cost-control-viewer-membership",
        user: USERS.viewer,
        role: "viewer",
        role_label: "Viewer",
        is_active: true,
      },
    ]),
    invitations: structuredClone(options.invitations || []),
    invitationToken: options.invitationToken || "valid-invitation-token",
    invitationFailure: options.invitationFailure || null,
    entities: (options.entities || []).map((item) => entity(item)),
    projects: (options.projects || []).map((item) => project(item)),
    phases: (options.phases || []).map((item) => phase(item)),
    costCodes: (options.costCodes || []).map((item) => costCode(item)),
    assignments: (options.assignments || []).map((item) => assignment(item)),
    vendors: options.vendors || [],
    budgets: (options.budgets || []).map((item) => budget(item)),
    budgetLines: (options.budgetLines || []).map((item) => budgetLine(item)),
    summaries: (options.summaries || []).map((item) =>
      structuredClone(budgetSummary(item)),
    ),
    calls: [],
    failures: new Map(),
    delays: new Map(),
  };

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();
    const body = bodyOf(request);
    const key = `${method} ${path}`;
    state.calls.push({
      method,
      path,
      query: Object.fromEntries(url.searchParams.entries()),
      body,
    });

    const delay = state.delays.get(key) || 0;
    if (delay) await new Promise((resolve) => setTimeout(resolve, delay));

    const failure = consumeFailure(state, key);
    if (failure) {
      return fulfillJson(
        route,
        failure.body || { detail: failure.detail || "The request failed." },
        failure.status || 400,
      );
    }

    if (path === "/api/auth/csrf/" && method === "GET") {
      return fulfillJson(route, { csrfToken: "cost-control-csrf" });
    }
    if (path === "/api/auth/session/" && method === "GET") {
      return fulfillJson(route, sessionPayload(state));
    }
    if (path === "/api/auth/login/" && method === "POST") {
      state.authenticated = true;
      state.user = options.invitedUser || state.user;
      return fulfillJson(route, { detail: "Signed in." });
    }
    if (path === "/api/auth/register/" && method === "POST") {
      state.user = {
        id: "registered-invitee",
        email: body.email,
        first_name: body.first_name,
        last_name: body.last_name,
        email_verified: false,
      };
      return fulfillJson(route, state.user, 201);
    }
    if (path === "/api/auth/logout/" && method === "POST") {
      state.authenticated = false;
      return fulfillJson(route, { detail: "Logged out." });
    }
    if (path === "/api/organizations/" && method === "GET") {
      return state.organization
        ? fulfillJson(route, state.organization)
        : fulfillJson(route, { detail: "Workspace not found." }, 404);
    }

    // Legacy shell requests remain explicit so navigation tests fail on a new,
    // undocumented dependency instead of silently returning a misleading value.
    if (path === "/api/dashboard/" && method === "GET") {
      return fulfillJson(route, {
        summary: {
          total_opportunities: 0,
          total_asking_price_pipeline: "0.00",
          approved_project_cost: "0.00",
          approved_projected_profit: "0.00",
          pending_approval_count: 0,
          overdue_task_count: 0,
          ai_analyses_used: 0,
          ai_allowance_remaining: 20,
        },
        opportunities_by_stage: [],
        opportunities_by_status: [],
        pending_approvals: [],
        overdue_tasks: [],
        ai_usage: {},
        recent_activity: [],
      });
    }
    if (path === "/api/memberships/" && method === "GET") {
      return fulfillJson(route, state.memberships);
    }
    const membershipDetail = path.match(/^\/api\/memberships\/([^/]+)\/$/);
    if (membershipDetail && method === "PATCH") {
      const member = state.memberships.find((item) => item.id === membershipDetail[1]);
      if (!member) return fulfillJson(route, { detail: "Not found." }, 404);
      member.role = body.role;
      member.role_label = body.role === "viewer" ? "Viewer" : "Team Member";
      return fulfillJson(route, member);
    }
    const membershipDeactivate = path.match(/^\/api\/memberships\/([^/]+)\/deactivate\/$/);
    if (membershipDeactivate && method === "POST") {
      const member = state.memberships.find((item) => item.id === membershipDeactivate[1]);
      if (!member) return fulfillJson(route, { detail: "Not found." }, 404);
      member.is_active = false;
      return fulfillJson(route, member);
    }
    if (path === "/api/invitations/" && method === "GET") {
      return fulfillJson(route, state.invitations);
    }
    if (path === "/api/invitations/" && method === "POST") {
      const invitation = {
        id: `invitation-${state.invitations.length + 1}`,
        email: body.email,
        role: body.role,
        role_label: body.role === "viewer" ? "Viewer" : "Team Member",
        status: "pending",
        expires_at: "2026-08-08T12:00:00Z",
      };
      state.invitations.push(invitation);
      return fulfillJson(route, invitation, 201);
    }
    const invitationResend = path.match(/^\/api\/invitations\/([^/]+)\/resend\/$/);
    if (invitationResend && method === "POST") {
      const invitation = state.invitations.find((item) => item.id === invitationResend[1]);
      if (!invitation) return fulfillJson(route, { detail: "Not found." }, 404);
      invitation.status = "pending";
      invitation.expires_at = "2026-08-15T12:00:00Z";
      return fulfillJson(route, invitation);
    }
    const invitationDetail = path.match(/^\/api\/invitations\/([^/]+)\/$/);
    if (invitationDetail && method === "DELETE") {
      const invitation = state.invitations.find((item) => item.id === invitationDetail[1]);
      if (invitation) invitation.status = "revoked";
      return route.fulfill({ status: 204, body: "" });
    }
    if (path === "/api/invitations/accept/" && method === "POST") {
      if (state.invitationFailure) {
        return fulfillJson(
          route,
          state.invitationFailure.body || { token: state.invitationFailure.message },
          state.invitationFailure.status || 400,
        );
      }
      if (body.token !== state.invitationToken) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      state.organization = ORGANIZATION;
      state.role = "viewer";
      state.productAccess = {
        mode: "COST_CONTROL",
        can_access_cost_control: true,
        can_access_legacy_opportunities: false,
        default_path: "/cost-control",
      };
      return fulfillJson(route, state.memberships[1]);
    }
    if (path === "/api/opportunities/search/" && method === "GET") {
      return fulfillJson(route, {
        count: 0,
        page: 1,
        page_size: 12,
        total_pages: 1,
        next: null,
        previous: null,
        results: [],
      });
    }
    if (path === "/api/opportunities/" && method === "GET") {
      return fulfillJson(route, []);
    }
    if (path === "/api/notifications/unread-count/" && method === "GET") {
      return fulfillJson(route, { unread_count: 0 });
    }

    const costControlMutation =
      path.startsWith("/api/cost-control/") &&
      !["GET", "HEAD", "OPTIONS"].includes(method);
    if (costControlMutation && state.role === "viewer") {
      return fulfillJson(
        route,
        { detail: "Your workspace role cannot perform this action." },
        403,
      );
    }
    const foundationDeactivate = path.match(
      /^\/api\/cost-control\/(?:entities|projects|phases|cost-codes|project-cost-codes)\/[^/]+\/deactivate\/$/,
    );
    if (costControlMutation && foundationDeactivate && state.role !== "owner") {
      return fulfillJson(
        route,
        { detail: "Your workspace role cannot perform this action." },
        403,
      );
    }
    const budgetLifecycle = path.match(
      /^\/api\/cost-control\/budgets\/[^/]+\/(?:activate|archive)\/$/,
    );
    if (costControlMutation && budgetLifecycle && state.role !== "owner") {
      return fulfillJson(
        route,
        { detail: "Your workspace role cannot perform this action." },
        403,
      );
    }

    if (path === "/api/cost-control/entities/" && method === "GET") {
      let items = searched(state.entities, url, [
        "code",
        "legal_name",
        "display_name",
        "entity_type",
      ]);
      const status = url.searchParams.get("status");
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      if (status) items = items.filter((item) => item.status === status);
      else if (!includeInactive) {
        items = items.filter((item) => item.status === "active");
      }
      return fulfillJson(route, pageOf(sorted(items, url, ["code", "id"]), url));
    }
    if (path === "/api/cost-control/entities/" && method === "POST") {
      const created = entity({
        ...body,
        id: `00000000-0000-4000-8000-${String(
          100000000100 + state.entities.length + 1,
        )}`,
        organization: IDS.organization,
        status: "active",
      });
      state.entities.push(created);
      return fulfillJson(route, created, 201);
    }
    const entityDeactivate = path.match(
      /^\/api\/cost-control\/entities\/([^/]+)\/deactivate\/$/,
    );
    if (entityDeactivate && method === "POST") {
      const record = state.entities.find((item) => item.id === entityDeactivate[1]);
      if (!record) return fulfillJson(route, { detail: "Not found." }, 404);
      record.status = "inactive";
      record.updated_at = LATER;
      return fulfillJson(route, record);
    }
    const entityDetail = path.match(
      /^\/api\/cost-control\/entities\/([^/]+)\/$/,
    );
    if (entityDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.entities.find((item) => item.id === entityDetail[1]);
      if (!record) return fulfillJson(route, { detail: "Entity not found." }, 404);
      if (method === "PATCH") Object.assign(record, body, { updated_at: LATER });
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/projects/" && method === "GET") {
      let items = searched(state.projects, url, [
        "code",
        "name",
        "description",
        "project_type",
      ]);
      const status = url.searchParams.get("status");
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      const entityId = url.searchParams.get("entity");
      if (entityId) items = items.filter((item) => item.entity === entityId);
      if (status) items = items.filter((item) => item.status === status);
      else if (!includeInactive) {
        items = items.filter((item) => item.status === "active");
      }
      return fulfillJson(route, pageOf(sorted(items, url, ["code", "id"]), url));
    }
    if (path === "/api/cost-control/projects/" && method === "POST") {
      const created = project({
        ...body,
        id: `00000000-0000-4000-8000-${String(
          100000000200 + state.projects.length + 1,
        )}`,
        organization: IDS.organization,
        status: "active",
      });
      state.projects.push(created);
      return fulfillJson(route, created, 201);
    }
    const projectDeactivate = path.match(
      /^\/api\/cost-control\/projects\/([^/]+)\/deactivate\/$/,
    );
    if (projectDeactivate && method === "POST") {
      const record = state.projects.find((item) => item.id === projectDeactivate[1]);
      if (!record) return fulfillJson(route, { detail: "Not found." }, 404);
      record.status = "inactive";
      record.updated_at = LATER;
      return fulfillJson(route, record);
    }
    const projectDetail = path.match(
      /^\/api\/cost-control\/projects\/([^/]+)\/$/,
    );
    if (projectDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.projects.find((item) => item.id === projectDetail[1]);
      if (!record) return fulfillJson(route, { detail: "Project not found." }, 404);
      if (method === "PATCH") Object.assign(record, body, { updated_at: LATER });
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/phases/reorder/" && method === "POST") {
      const ordered = body.ordered_phase_ids || [];
      const records = ordered
        .map((id, index) => {
          const record = state.phases.find(
            (item) => item.id === id && item.project === body.project,
          );
          if (record) record.sort_order = index;
          return record;
        })
        .filter(Boolean);
      return fulfillJson(route, records);
    }
    if (path === "/api/cost-control/phases/" && method === "GET") {
      const projectId = url.searchParams.get("project");
      if (!projectId) {
        return fulfillJson(
          route,
          { project: "This query parameter is required." },
          400,
        );
      }
      let items = searched(
        state.phases.filter((item) => item.project === projectId),
        url,
        ["code", "name", "description"],
      );
      const status = url.searchParams.get("status");
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      if (status) items = items.filter((item) => item.status === status);
      else if (!includeInactive) {
        items = items.filter((item) => item.status === "active");
      }
      return fulfillJson(
        route,
        pageOf(sorted(items, url, ["sort_order", "code", "id"]), url),
      );
    }
    if (path === "/api/cost-control/phases/" && method === "POST") {
      const created = phase({
        ...body,
        id: `00000000-0000-4000-8000-${String(
          100000000300 + state.phases.length + 1,
        )}`,
        organization: IDS.organization,
        status: "active",
      });
      state.phases.push(created);
      return fulfillJson(route, created, 201);
    }
    const phaseDeactivate = path.match(
      /^\/api\/cost-control\/phases\/([^/]+)\/deactivate\/$/,
    );
    if (phaseDeactivate && method === "POST") {
      const record = state.phases.find((item) => item.id === phaseDeactivate[1]);
      if (!record) return fulfillJson(route, { detail: "Not found." }, 404);
      record.status = "inactive";
      record.updated_at = LATER;
      return fulfillJson(route, record);
    }
    const phaseDetail = path.match(
      /^\/api\/cost-control\/phases\/([^/]+)\/$/,
    );
    if (phaseDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.phases.find((item) => item.id === phaseDetail[1]);
      if (!record) return fulfillJson(route, { detail: "Phase not found." }, 404);
      if (method === "PATCH") Object.assign(record, body, { updated_at: LATER });
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/cost-codes/hierarchy/" && method === "GET") {
      let items = searched(state.costCodes, url, [
        "code",
        "name",
        "description",
      ]);
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      const active = url.searchParams.get("is_active");
      if (active !== null) {
        items = items.filter((item) => item.is_active === booleanParam(active));
      } else if (!includeInactive) {
        items = items.filter((item) => item.is_active);
      }
      return fulfillJson(route, {
        count: items.length,
        results: hierarchyFrom(items),
      });
    }
    if (path === "/api/cost-control/cost-codes/" && method === "GET") {
      let items = searched(state.costCodes, url, [
        "code",
        "name",
        "description",
      ]);
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      const active = url.searchParams.get("is_active");
      if (active !== null) {
        items = items.filter((item) => item.is_active === booleanParam(active));
      } else if (!includeInactive) {
        items = items.filter((item) => item.is_active);
      }
      return fulfillJson(
        route,
        pageOf(sorted(items, url, ["sort_order", "code", "id"]), url),
      );
    }
    if (path === "/api/cost-control/cost-codes/" && method === "POST") {
      const created = costCode({
        ...body,
        id: `00000000-0000-4000-8000-${String(
          100000000400 + state.costCodes.length + 1,
        )}`,
        organization: IDS.organization,
        is_active: true,
      });
      state.costCodes.push(created);
      return fulfillJson(route, created, 201);
    }
    const costCodeDeactivate = path.match(
      /^\/api\/cost-control\/cost-codes\/([^/]+)\/deactivate\/$/,
    );
    if (costCodeDeactivate && method === "POST") {
      const record = state.costCodes.find(
        (item) => item.id === costCodeDeactivate[1],
      );
      if (!record) return fulfillJson(route, { detail: "Not found." }, 404);
      record.is_active = false;
      record.updated_at = LATER;
      return fulfillJson(route, record);
    }
    const costCodeDetail = path.match(
      /^\/api\/cost-control\/cost-codes\/([^/]+)\/$/,
    );
    if (costCodeDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.costCodes.find((item) => item.id === costCodeDetail[1]);
      if (!record) return fulfillJson(route, { detail: "Cost code not found." }, 404);
      if (method === "PATCH") Object.assign(record, body, { updated_at: LATER });
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/project-cost-codes/" && method === "GET") {
      const projectId = url.searchParams.get("project");
      if (!projectId) {
        return fulfillJson(
          route,
          { project: "This query parameter is required." },
          400,
        );
      }
      let items = searched(
        state.assignments.filter((item) => item.project === projectId),
        url,
        ["project_alias", "description_override"],
      );
      const phaseId = url.searchParams.get("phase");
      if (phaseId) items = items.filter((item) => item.phase === phaseId);
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      const active = url.searchParams.get("is_active");
      if (active !== null) {
        items = items.filter((item) => item.is_active === booleanParam(active));
      } else if (!includeInactive) {
        items = items.filter((item) => item.is_active);
      }
      return fulfillJson(
        route,
        pageOf(sorted(items, url, ["sort_order", "id"]), url),
      );
    }
    if (path === "/api/cost-control/project-cost-codes/" && method === "POST") {
      const created = assignment({
        ...body,
        id: `00000000-0000-4000-8000-${String(
          100000000500 + state.assignments.length + 1,
        )}`,
        organization: IDS.organization,
        is_active: true,
      });
      state.assignments.push(created);
      return fulfillJson(route, created, 201);
    }
    const assignmentDeactivate = path.match(
      /^\/api\/cost-control\/project-cost-codes\/([^/]+)\/deactivate\/$/,
    );
    if (assignmentDeactivate && method === "POST") {
      const record = state.assignments.find(
        (item) => item.id === assignmentDeactivate[1],
      );
      if (!record) return fulfillJson(route, { detail: "Not found." }, 404);
      record.is_active = false;
      record.updated_at = LATER;
      return fulfillJson(route, record);
    }
    const assignmentDetail = path.match(
      /^\/api\/cost-control\/project-cost-codes\/([^/]+)\/$/,
    );
    if (assignmentDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.assignments.find(
        (item) => item.id === assignmentDetail[1],
      );
      if (!record) return fulfillJson(route, { detail: "Assignment not found." }, 404);
      if (method === "PATCH") Object.assign(record, body, { updated_at: LATER });
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/budgets/" && method === "GET") {
      const projectId = url.searchParams.get("project");
      if (!projectId) {
        return fulfillJson(
          route,
          { project: "This query parameter is required." },
          400,
        );
      }
      let items = state.budgets.filter((item) => item.project === projectId);
      const budgetStatus = url.searchParams.get("status");
      const versionNumber = url.searchParams.get("version_number");
      if (budgetStatus) {
        items = items.filter((item) => item.status === budgetStatus);
      }
      if (versionNumber) {
        items = items.filter(
          (item) => String(item.version_number) === versionNumber,
        );
      }
      items = searched(items, url, ["name", "notes"]);
      return fulfillJson(
        route,
        pageOf(sorted(items, url, ["-version_number", "id"]), url),
      );
    }
    if (path === "/api/cost-control/budgets/" && method === "POST") {
      const created = budget({
        ...body,
        id: `00000000-0000-4000-8000-${String(
          100000000600 + state.budgets.length + 1,
        )}`,
        organization: IDS.organization,
        status: "draft",
        activated_at: null,
        activated_by: null,
        archived_at: null,
        archived_by: null,
      });
      state.budgets.push(created);
      return fulfillJson(route, created, 201);
    }

    const budgetActivate = path.match(
      /^\/api\/cost-control\/budgets\/([^/]+)\/activate\/$/,
    );
    if (budgetActivate && method === "POST") {
      const record = state.budgets.find((item) => item.id === budgetActivate[1]);
      if (!record) return fulfillJson(route, { detail: "Budget not found." }, 404);
      if (record.status !== "draft") {
        return fulfillJson(
          route,
          { code: "budget_not_draft", detail: "Only a draft budget may be activated." },
          409,
        );
      }
      if (
        !state.budgetLines.some(
          (item) => item.budget === record.id && item.is_active,
        )
      ) {
        return fulfillJson(
          route,
          {
            code: "budget_has_no_active_lines",
            detail: "Add at least one active budget line before activation.",
          },
          409,
        );
      }
      const conflicting = state.budgets.some(
        (item) =>
          item.id !== record.id &&
          item.project === record.project &&
          item.status === "active",
      );
      if (conflicting) {
        return fulfillJson(
          route,
          {
            code: "active_budget_exists",
            detail: "This project already has an active budget.",
          },
          409,
        );
      }
      Object.assign(record, {
        status: "active",
        activated_at: LATER,
        activated_by: state.user.id,
        updated_at: LATER,
      });
      return fulfillJson(route, record);
    }

    const budgetArchive = path.match(
      /^\/api\/cost-control\/budgets\/([^/]+)\/archive\/$/,
    );
    if (budgetArchive && method === "POST") {
      const record = state.budgets.find((item) => item.id === budgetArchive[1]);
      if (!record) return fulfillJson(route, { detail: "Budget not found." }, 404);
      if (!String(body.reason || "").trim()) {
        return fulfillJson(route, { reason: ["This field may not be blank."] }, 400);
      }
      if (record.status !== "active") {
        return fulfillJson(
          route,
          { code: "budget_not_active", detail: "Only an active budget may be archived." },
          409,
        );
      }
      Object.assign(record, {
        status: "archived",
        archived_at: LATER,
        archived_by: state.user.id,
        updated_at: LATER,
      });
      return fulfillJson(route, record);
    }

    const budgetSummaryRoute = path.match(
      /^\/api\/cost-control\/budgets\/([^/]+)\/summary\/$/,
    );
    if (budgetSummaryRoute && method === "GET") {
      const record = state.budgets.find(
        (item) => item.id === budgetSummaryRoute[1],
      );
      if (!record) return fulfillJson(route, { detail: "Budget not found." }, 404);
      let response;
      if (state.summaries.length > 1) response = state.summaries.shift();
      else if (state.summaries.length === 1) response = state.summaries[0];
      else {
        const activeLines = state.budgetLines.filter(
          (item) => item.budget === record.id && item.is_active,
        );
        response = budgetSummary({
          budget_id: record.id,
          project_id: record.project,
          currency: record.currency,
          lines: activeLines.map((item) => ({
            budget_line_id: item.id,
            project_cost_code_id: item.project_cost_code,
            ...item.calculations,
          })),
        });
      }
      return fulfillJson(route, response);
    }

    const budgetBulkUpsert = path.match(
      /^\/api\/cost-control\/budgets\/([^/]+)\/lines\/bulk-upsert\/$/,
    );
    if (budgetBulkUpsert && method === "POST") {
      const record = state.budgets.find(
        (item) => item.id === budgetBulkUpsert[1],
      );
      if (!record) return fulfillJson(route, { detail: "Budget not found." }, 404);
      if (record.status !== "draft") {
        return fulfillJson(
          route,
          { code: "budget_not_draft", detail: "Only draft budget lines may be changed." },
          409,
        );
      }
      const submitted = Array.isArray(body.lines) ? body.lines : [];
      if (!submitted.length) {
        return fulfillJson(route, { lines: ["This list may not be empty."] }, 400);
      }
      let createdCount = 0;
      let updatedCount = 0;
      const results = submitted.map((values) => {
        let lineRecord = state.budgetLines.find(
          (item) =>
            item.budget === record.id &&
            item.project_cost_code === values.project_cost_code,
        );
        if (lineRecord) {
          updatedCount += 1;
        } else {
          createdCount += 1;
          lineRecord = budgetLine({
            id: `00000000-0000-4000-8000-${String(
              100000000700 + state.budgetLines.length + 1,
            )}`,
            budget: record.id,
            project_cost_code: values.project_cost_code,
          });
          state.budgetLines.push(lineRecord);
        }
        const originalAmount = String(values.original_amount);
        const forecast =
          values.forecast_to_complete === undefined
            ? lineRecord.forecast_to_complete
            : values.forecast_to_complete;
        Object.assign(lineRecord, values, {
          original_amount: originalAmount,
          forecast_to_complete: forecast,
          calculations: moneyMetrics({
            original_budget: originalAmount,
            revised_budget: originalAmount,
            effective_forecast_to_complete:
              forecast === null || forecast === undefined
                ? originalAmount
                : String(forecast),
            projected_final_cost:
              forecast === null || forecast === undefined
                ? originalAmount
                : String(forecast),
            uncommitted_balance: originalAmount,
            unpaid_budget_balance: originalAmount,
          }),
          updated_at: LATER,
        });
        return lineRecord;
      });
      return fulfillJson(route, {
        count: results.length,
        created_count: createdCount,
        updated_count: updatedCount,
        results,
      });
    }

    const budgetDetail = path.match(
      /^\/api\/cost-control\/budgets\/([^/]+)\/$/,
    );
    if (budgetDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.budgets.find((item) => item.id === budgetDetail[1]);
      if (!record) return fulfillJson(route, { detail: "Budget not found." }, 404);
      if (method === "PATCH") {
        if (record.status !== "draft") {
          return fulfillJson(
            route,
            { code: "budget_not_draft", detail: "Archived budgets are read-only." },
            409,
          );
        }
        Object.assign(record, body, { updated_at: LATER });
      }
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/budget-lines/" && method === "GET") {
      const budgetId = url.searchParams.get("budget");
      if (!budgetId) {
        return fulfillJson(
          route,
          { budget: "This query parameter is required." },
          400,
        );
      }
      let items = state.budgetLines.filter((item) => item.budget === budgetId);
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      const active = url.searchParams.get("is_active");
      if (active !== null) {
        items = items.filter((item) => item.is_active === booleanParam(active));
      } else if (!includeInactive) {
        items = items.filter((item) => item.is_active);
      }
      return fulfillJson(
        route,
        pageOf(sorted(items, url, ["sort_order", "id"]), url),
      );
    }

    const budgetLineForecast = path.match(
      /^\/api\/cost-control\/budget-lines\/([^/]+)\/forecast\/$/,
    );
    if (budgetLineForecast && method === "POST") {
      const lineRecord = state.budgetLines.find(
        (item) => item.id === budgetLineForecast[1],
      );
      if (!lineRecord) return fulfillJson(route, { detail: "Budget line not found." }, 404);
      const parentBudget = state.budgets.find(
        (item) => item.id === lineRecord.budget,
      );
      if (parentBudget?.status !== "active") {
        return fulfillJson(
          route,
          { code: "budget_not_active", detail: "Forecasts may only be changed on an active budget." },
          409,
        );
      }
      if (!String(body.reason || "").trim()) {
        return fulfillJson(route, { reason: ["This field may not be blank."] }, 400);
      }
      lineRecord.forecast_to_complete = body.forecast_to_complete;
      lineRecord.updated_at = LATER;
      return fulfillJson(route, lineRecord);
    }

    const budgetLineDetail = path.match(
      /^\/api\/cost-control\/budget-lines\/([^/]+)\/$/,
    );
    if (budgetLineDetail && ["GET", "PATCH"].includes(method)) {
      const record = state.budgetLines.find(
        (item) => item.id === budgetLineDetail[1],
      );
      if (!record) return fulfillJson(route, { detail: "Budget line not found." }, 404);
      if (method === "PATCH") Object.assign(record, body, { updated_at: LATER });
      return fulfillJson(route, record);
    }

    if (path === "/api/cost-control/vendors/" && method === "GET") {
      let items = searched(state.vendors, url, [
        "vendor_code",
        "legal_name",
        "display_name",
        "email",
        "phone",
        "city",
        "state_or_region",
      ]);
      const includeInactive = booleanParam(
        url.searchParams.get("include_inactive"),
      );
      const active = url.searchParams.get("is_active");
      if (active !== null) {
        items = items.filter((item) => item.is_active === booleanParam(active));
      } else if (!includeInactive) {
        items = items.filter((item) => item.is_active);
      }
      return fulfillJson(
        route,
        pageOf(sorted(items, url, ["vendor_code", "id"]), url),
      );
    }

    return fulfillJson(
      route,
      { detail: `Unhandled cost-control test route: ${method} ${path}` },
      501,
    );
  });

  return state;
}

function costControlCalls(state, { method, path } = {}) {
  return state.calls.filter(
    (call) =>
      call.path.startsWith("/api/cost-control/") &&
      (!method || call.method === method) &&
      (!path || call.path === path),
  );
}

function watchBrowserErrors(page) {
  const errors = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
}

async function expectNoBrokenValues(page) {
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/\b(?:NaN|undefined|Infinity)\b|\[object Object\]/);
}

async function expectDocumentFitsViewport(page) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewport + 1);
}

async function openEntityEditor(page) {
  await page.getByRole("button", { name: "Add entity" }).click();
  await expect(page.getByLabel("Entity code")).toBeVisible();
}

async function fillEntityForm(page, values = {}) {
  await page.getByLabel("Entity code").fill(values.code || "ENTITY-NEW");
  await page.getByLabel("Entity type").fill(values.entityType || "LLC");
  await page
    .getByLabel("Legal name")
    .fill(values.legalName || "New Foundation Entity LLC");
  await page
    .getByLabel("Display name")
    .fill(values.displayName || "New Foundation Entity");
}

async function openProjectEditor(page) {
  await page.getByRole("button", { name: "Add project" }).click();
  await expect(page.getByLabel("Project code")).toBeVisible();
}

async function fillProjectForm(page, values = {}) {
  await page.getByLabel("Legal entity").selectOption(values.entity || IDS.entity);
  await page.getByLabel("Project code").fill(values.code || "PROJECT-NEW");
  await page.getByLabel("Project name").fill(values.name || "New Cost Project");
  await page
    .getByLabel("Project type")
    .fill(values.projectType || "Adaptive-reuse laboratory");
}

test("cost-control customers land in Cost Control and cannot enter legacy routes", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installCostControlApiMock(page);

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Cost control overview" }),
  ).toBeVisible();
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(page.getByRole("link", { name: "Back to opportunities" })).toHaveCount(0);

  await page.goto("/opportunities");
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(page.getByRole("heading", { name: "Saved opportunities" })).toHaveCount(0);
  expect(state.calls.filter((call) => call.path === "/api/opportunities/search/")).toHaveLength(0);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("BOTH product access exposes an explicit switch without legacy fallthrough", async ({ page }) => {
  await installCostControlApiMock(page, {
    productAccess: {
      mode: "BOTH",
      can_access_cost_control: true,
      can_access_legacy_opportunities: true,
      default_path: "/cost-control",
    },
  });

  await page.goto("/");
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await page.getByRole("link", { name: "Opportunities" }).click();
  await expect(page).toHaveURL(/\/opportunities\/?$/);
  await expect(page.getByRole("heading", { name: "Saved opportunities" })).toBeVisible();
  await page.getByRole("link", { name: "Cost Control" }).click();
  await expect(page).toHaveURL(/\/cost-control\/?$/);
});

test("legacy-only product access redirects Cost Control without exposing its switch", async ({ page }) => {
  await installCostControlApiMock(page, {
    productAccess: {
      mode: "LEGACY_OPPORTUNITIES",
      can_access_cost_control: false,
      can_access_legacy_opportunities: true,
      default_path: "/",
    },
  });
  await page.goto("/cost-control/projects");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "Saved opportunities" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Cost Control" })).toHaveCount(0);
});

test("malformed product access fails closed", async ({ page }) => {
  await installCostControlApiMock(page, {
    productAccess: {
      mode: "COST_CONTROL",
      can_access_cost_control: false,
      can_access_legacy_opportunities: true,
      default_path: "/",
    },
  });
  await page.goto("/cost-control");
  await expect(page.getByRole("heading", { name: "Product access unavailable" })).toBeVisible();
});

test("login success uses server product access and lands in Cost Control", async ({ page }) => {
  await installCostControlApiMock(page, { authenticated: false });
  await page.goto("/login");
  await page.getByLabel("Work email").fill("owner@example.test");
  await page.getByLabel("Password").fill("not-a-real-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(page.getByRole("heading", { name: "Cost control overview" })).toBeVisible();
});

test("staging review locks public auth routes and keeps its safety banner visible", async ({
  page,
}) => {
  test.skip(
    process.env.BUILDSIGHT_TEST_STAGING !== "1",
    "Runs against a Vite staging-mode build.",
  );
  const browserErrors = watchBrowserErrors(page);
  const state = await installCostControlApiMock(page, { authenticated: false });
  const banner = page.getByRole("status", {
    name: "Staging review environment",
  });

  await page.goto("/register");
  await expect(page).toHaveURL(/\/login\/?$/);
  await expect(
    page.getByRole("heading", { name: "Sign in to the staging review" }),
  ).toBeVisible();
  await expect(banner).toContainText("STAGING REVIEW");
  await expect(banner).toContainText("SYNTHETIC DATA ONLY");
  await expect(banner).toContainText("PAID AI + EMAIL DELIVERY DISABLED");
  await expect(
    page.getByRole("button", { name: "Create an account" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Forgot password?" }),
  ).toHaveCount(0);

  await page.goto("/forgot-password");
  await expect(page).toHaveURL(/\/login\/?$/);
  await expect(page.getByText("password recovery are disabled")).toBeVisible();

  await page.getByLabel("Work email").fill("owner@example.test");
  await page.getByLabel("Password").fill("not-a-real-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(banner).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Cost control overview" }),
  ).toBeVisible();
  expect(
    state.calls.filter((call) => call.path === "/api/auth/register/"),
  ).toHaveLength(0);
  expect(browserErrors).toEqual([]);
});

test("invitation link preserves a transient token through login and enters the intended workspace", async ({ page }) => {
  const state = await installCostControlApiMock(page, {
    authenticated: false,
    organization: null,
    role: "",
    invitedUser: USERS.viewer,
  });

  await page.goto(`/accept-invitation?token=${state.invitationToken}`);
  await expect(page).toHaveURL("/accept-invitation");
  await expect(page.getByRole("heading", { name: "Join your BuildSight workspace" })).toBeVisible();
  expect(await page.evaluate(() => window.history.state?.buildsightInvitationToken)).toBeUndefined();
  await page.getByRole("button", { name: "Sign in to accept" }).click();
  await page.getByLabel("Work email").fill(USERS.viewer.email);
  await page.getByLabel("Password").fill("not-a-real-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Accept your invitation" })).toBeVisible();
  await page.getByRole("button", { name: "Accept invitation" }).click();

  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(page.getByRole("heading", { name: "Cost control overview" })).toBeVisible();
  expect(state.organization.id).toBe(ORGANIZATION.id);
  expect(state.calls.filter((call) => call.path === "/api/invitations/accept/")).toEqual([
    expect.objectContaining({ method: "POST", body: { token: state.invitationToken } }),
  ]);
  expect(await page.evaluate(() => window.history.state?.buildsightInvitationToken)).toBeUndefined();
});

test("invitation registration handoff retains the invitation without leaving it in the URL", async ({ page }) => {
  const state = await installCostControlApiMock(page, {
    authenticated: false,
    organization: null,
    role: "",
  });
  await page.goto(`/accept-invitation?token=${state.invitationToken}`);
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("First name").fill("Invited");
  await page.getByLabel("Last name").fill("Viewer");
  await page.getByLabel("Work email").fill("invited@example.test");
  await page.locator("#input-password").fill("a-long-test-password");
  await page.getByLabel("Confirm password").fill("a-long-test-password");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await expect(page).toHaveURL("/accept-invitation");
  expect(await page.evaluate(() => window.history.state?.buildsightInvitationToken)).toBeUndefined();

  state.user.email_verified = true;
  await page.getByRole("button", { name: "I have verified my email" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to your workspace" })).toBeVisible();
  await page.getByLabel("Work email").fill("invited@example.test");
  await page.getByLabel("Password").fill("a-long-test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Accept your invitation" })).toBeVisible();
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(page.getByRole("heading", { name: "Cost control overview" })).toBeVisible();
  expect(await page.evaluate(() => window.history.state?.buildsightInvitationToken)).toBeUndefined();
});

for (const invitationCase of [
  { name: "expired", title: "Invitation expired", failure: { status: 400, message: "This invitation has expired. Ask an organization owner to resend it." } },
  { name: "already used", title: "Invitation already used", failure: { status: 400, message: "This invitation has already been used." } },
  { name: "revoked", title: "Invitation revoked", failure: { status: 400, message: "This invitation has been revoked." } },
  { name: "wrong email", title: "Use the invited email address", failure: { status: 403, body: { detail: "Log in with the email address that received this invitation." } } },
  { name: "invalid", title: "Invitation not found", failure: { status: 404, body: { detail: "Not found." } } },
]) {
  test(`${invitationCase.name} invitation renders a safe terminal state`, async ({ page }) => {
    const state = await installCostControlApiMock(page, {
      organization: null,
      role: "",
      invitationFailure: invitationCase.failure,
    });
    await page.goto(`/accept-invitation?token=${state.invitationToken}`);
    await page.getByRole("button", { name: "Accept invitation" }).click();
    await expect(page.getByRole("heading", { name: invitationCase.title })).toBeVisible();
    await expect(page).toHaveURL("/accept-invitation");
  });
}

test("owners manage roles, deactivation, and pending invitations without deleting membership history", async ({ page }) => {
  const state = await installCostControlApiMock(page, {
    invitations: [{
      id: "pending-invitation",
      email: "pending@example.test",
      role: "team_member",
      role_label: "Team Member",
      status: "expired",
      expires_at: "2026-07-31T12:00:00Z",
    }],
  });
  await page.goto("/cost-control/members");
  await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Organization members" })).toContainText(USERS.viewer.email);

  await page.getByLabel(`Role for ${USERS.viewer.email}`).selectOption("team_member");
  await expect.poll(() => state.memberships[1].role).toBe("team_member");

  await page.getByRole("button", { name: "Deactivate access" }).click();
  await page.getByRole("dialog", { name: "Deactivate member access?" }).getByRole("button", { name: "Deactivate access" }).click();
  await expect.poll(() => state.memberships[1].is_active).toBe(false);
  expect(state.memberships).toHaveLength(2);

  await page.getByLabel("Email address").fill("new-member@example.test");
  await page.getByLabel("Workspace role").selectOption("viewer");
  await page.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByRole("table", { name: "Pending invitations" })).toContainText("new-member@example.test");

  const pendingRow = page.getByRole("table", { name: "Pending invitations" }).getByRole("row", { name: /pending@example\.test/ });
  await pendingRow.getByRole("button", { name: "Resend" }).click();
  await expect.poll(() => state.invitations[0].status).toBe("pending");
  await pendingRow.getByRole("button", { name: "Revoke" }).click();
  await expect.poll(() => state.invitations[0].status).toBe("revoked");
});

test("team members and viewers receive no member-management navigation or controls", async ({ page }) => {
  const state = await installCostControlApiMock(page, { role: "viewer" });
  await page.goto("/cost-control");
  await expect(page.getByRole("link", { name: "Members" })).toHaveCount(0);
  await page.goto("/cost-control/members");
  await expect(page.getByRole("heading", { name: "Owner access required" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Send invitation" })).toHaveCount(0);
  expect(state.calls.filter((call) => ["/api/memberships/", "/api/invitations/"].includes(call.path))).toHaveLength(0);
});

test("authenticated Cost Control rendering failures show a safe recovery screen", async ({ page }) => {
  const state = await installCostControlApiMock(page, {
    organization: { ...ORGANIZATION, name: {} },
  });
  await page.goto("/cost-control");
  await expect(page.getByRole("heading", { name: "Cost Control could not display this page" })).toBeVisible();
  state.organization.name = "Recovered Cost Control Organization";
  await page.getByRole("button", { name: "Return to Cost Control" }).click();
  await expect(page.getByRole("heading", { name: "Cost control overview" })).toBeVisible();
});

test("dirty draft rows block route changes while clean budgets navigate immediately", async ({ page }) => {
  await installCostControlApiMock(page, livingBudgetScenario());
  const budgetUrl = `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`;
  await page.goto(budgetUrl);

  const projectSections = page.getByRole("navigation", { name: /sections$/i });
  await projectSections.getByRole("link", { name: "Overview", exact: true }).click();
  await expect(page).toHaveURL(`/cost-control/projects/${IDS.project}`);
  await expect(page.getByRole("dialog", { name: "Discard unsaved budget changes?" })).toHaveCount(0);
  await page.goBack();

  await page.getByLabel("Original budget for 01-000").fill("250000.00");
  await projectSections.getByRole("link", { name: "Overview", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Discard unsaved budget changes?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page).toHaveURL(budgetUrl);
  await projectSections.getByRole("link", { name: "Overview", exact: true }).click();
  await dialog.getByRole("button", { name: "Discard and leave" }).click();
  await expect(page).toHaveURL(`/cost-control/projects/${IDS.project}`);
});

test("unauthenticated cost-control deep links use the existing sign-in behavior", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    authenticated: false,
    organization: null,
    role: "",
  });

  await page.goto(`/cost-control/projects/${IDS.project}/phases`);
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await expect(page.getByText("Cost control overview")).toHaveCount(0);
  expect(costControlCalls(state)).toHaveLength(0);
});

test("empty cost-control overview renders counts actions and setup order without fake records", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page);

  await page.goto("/cost-control");
  await expect(
    page.getByRole("heading", { name: "Cost control overview" }),
  ).toBeVisible();

  const summary = page.getByLabel("Cost-control record counts");
  for (const label of [
    "ENTITIES",
    "PROJECTS",
    "PHASES",
    "COST CODES",
    "PROJECT ASSIGNMENTS",
  ]) {
    await expect(
      summary.locator("article").filter({ hasText: label }).getByText("0", {
        exact: true,
      }),
    ).toBeVisible();
  }
  await expect(page.getByRole("link", { name: "Add entity" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Add project" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Manage cost codes" }),
  ).toBeVisible();

  const setup = page.locator(".cost-control-setup");
  await expect(setup.getByRole("listitem")).toHaveText([
    "Create a legal entity.",
    "Create a project.",
    "Create phases.",
    "Create or select cost codes.",
    "Assign cost codes to the project.",
    "Add vendors and record project commitments.",
  ]);
  expect(costControlCalls(state, { method: "POST" })).toHaveLength(0);
});

test("entity list and create form use only the tenant-scoped API contract", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installCostControlApiMock(page, {
    entities: [{}],
  });

  await page.goto("/cost-control/entities");
  await expect(page.getByRole("heading", { name: "Entities" })).toBeVisible();
  const table = page.getByRole("table", { name: "Entities" });
  await expect(table.getByRole("row", { name: /ENTITY-A/ })).toContainText(
    "Foundation Entity LLC",
  );

  await openEntityEditor(page);
  await fillEntityForm(page);
  await page.getByRole("button", { name: "Create entity" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Entity created successfully." }),
  ).toBeVisible();
  await expect(page.getByText("New Foundation Entity LLC")).toBeVisible();

  const createCall = costControlCalls(state, {
    method: "POST",
    path: "/api/cost-control/entities/",
  });
  expect(createCall).toHaveLength(1);
  expect(createCall[0].body).toMatchObject({
    code: "ENTITY-NEW",
    legal_name: "New Foundation Entity LLC",
    display_name: "New Foundation Entity",
    entity_type: "LLC",
  });
  expect(createCall[0].body).not.toHaveProperty("organization");
  expect(createCall[0].body).not.toHaveProperty("organization_id");
  expect(browserErrors).toEqual([]);
});

test("project list and create form source entity choices from the API and accept a free project type", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    entities: [
      {},
      {
        id: IDS.secondEntity,
        code: "ENTITY-B",
        legal_name: "Second Visible Entity LP",
        display_name: "Second Visible Entity",
      },
    ],
    projects: [{}],
  });

  await page.goto("/cost-control/projects");
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await expect(
    page.getByRole("table", { name: "Projects" }).getByRole("row", {
      name: /PROJECT-A/,
    }),
  ).toContainText("Foundation Project");

  await openProjectEditor(page);
  const entitySelect = page.getByLabel("Legal entity");
  await expect(entitySelect.locator("option")).toHaveText([
    "Select an entity",
    /ENTITY-A.*Foundation Entity/,
    /ENTITY-B.*Second Visible Entity/,
  ]);
  await expect(page.getByLabel("Project type")).toHaveAttribute(
    "list",
    "project-type-suggestions",
  );
  await fillProjectForm(page, { entity: IDS.secondEntity });
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Project created successfully." }),
  ).toBeVisible();
  await expect(page.getByText("New Cost Project")).toBeVisible();

  const createCall = costControlCalls(state, {
    method: "POST",
    path: "/api/cost-control/projects/",
  });
  expect(createCall).toHaveLength(1);
  expect(createCall[0].body).toMatchObject({
    entity: IDS.secondEntity,
    code: "PROJECT-NEW",
    name: "New Cost Project",
    project_type: "Adaptive-reuse laboratory",
  });
  expect(createCall[0].body).not.toHaveProperty("organization");
});

test("project detail exposes nested sections and keeps later-phase placeholders inactive", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    entities: [{}],
    projects: [{}],
    phases: [{}],
    costCodes: [{}],
  });

  await page.goto(`/cost-control/projects/${IDS.project}`);
  await expect(
    page.getByRole("heading", { name: "Foundation Project", exact: true }),
  ).toBeVisible();
  const sections = page.getByRole("navigation", {
    name: "Foundation Project sections",
  });
  await expect(sections.getByRole("link", { name: "Overview" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(sections.getByRole("link", { name: "Phases" })).toHaveAttribute(
    "href",
    `/cost-control/projects/${IDS.project}/phases`,
  );
  await expect(
    sections.getByRole("link", { name: "Cost Codes" }),
  ).toHaveAttribute(
    "href",
    `/cost-control/projects/${IDS.project}/cost-codes`,
  );
  await expect(
    sections.getByRole("link", { name: "Budgets" }),
  ).toHaveAttribute(
    "href",
    `/cost-control/projects/${IDS.project}/budgets`,
  );

  const future = page.locator(".cost-control-future");
  for (const label of [
    "Commitments",
    "Change Orders",
    "Invoices",
    "Documents",
    "Draws",
  ]) {
    const card = future.locator("article").filter({ hasText: label });
    await expect(card).toContainText("Not available");
    await expect(card.getByRole("button")).toHaveCount(0);
    await expect(card.getByRole("link")).toHaveCount(0);
  }

  await sections.getByRole("link", { name: "Phases" }).click();
  await expect(page).toHaveURL(
    `/cost-control/projects/${IDS.project}/phases`,
  );
  await expect(
    page.getByRole("heading", { name: "Foundation Project phases" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Cost Codes" }).last().click();
  await expect(page).toHaveURL(
    `/cost-control/projects/${IDS.project}/cost-codes`,
  );
  expect(
    state.calls.filter((call) =>
      /commitment|change-order|invoice|document|draw/i.test(call.path),
    ),
  ).toHaveLength(0);
});

test("project phases stay route-scoped and create no legacy StageRecord relationship", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    projects: [
      {},
      { id: IDS.secondProject, code: "PROJECT-B", name: "Foreign Route Project" },
    ],
    phases: [
      {},
      {
        id: IDS.foreignPhase,
        project: IDS.secondProject,
        code: "FOREIGN",
        name: "Other Project Phase",
      },
    ],
  });

  await page.goto(`/cost-control/projects/${IDS.project}/phases`);
  await expect(
    page.getByRole("heading", { name: "Foundation Project phases" }),
  ).toBeVisible();
  await expect(page.getByText("Preconstruction")).toBeVisible();
  await expect(page.getByText("Other Project Phase")).toHaveCount(0);

  await page.getByRole("button", { name: "Add phase" }).click();
  await page.getByLabel("Phase code").fill("BUILD");
  await page.getByLabel("Phase name").fill("Vertical construction");
  await page.getByLabel("Sort order").fill("20");
  await page.getByRole("button", { name: "Create phase" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Phase created." }),
  ).toBeVisible();
  await expect(page.getByText("Vertical construction")).toBeVisible();

  const listCalls = costControlCalls(state, {
    method: "GET",
    path: "/api/cost-control/phases/",
  });
  expect(listCalls.length).toBeGreaterThan(0);
  expect(listCalls.every((call) => call.query.project === IDS.project)).toBe(
    true,
  );
  const createCall = costControlCalls(state, {
    method: "POST",
    path: "/api/cost-control/phases/",
  });
  expect(createCall).toHaveLength(1);
  expect(createCall[0].body.project).toBe(IDS.project);
  expect(createCall[0].body).not.toHaveProperty("organization");
  expect(state.calls.some((call) => /stage-?records?/i.test(call.path))).toBe(
    false,
  );
});

test("cost-code hierarchy renders nested depth and excludes invalid parent choices", async ({
  page,
}) => {
  await installCostControlApiMock(page, {
    costCodes: [
      {},
      {
        id: IDS.childCostCode,
        parent: IDS.costCode,
        code: "01-100",
        name: "Project administration",
        sort_order: 20,
      },
      {
        id: IDS.grandchildCostCode,
        parent: IDS.childCostCode,
        code: "01-110",
        name: "Site administration",
        sort_order: 30,
      },
      {
        id: IDS.inactiveCostCode,
        code: "99-999",
        name: "Inactive parent",
        is_active: false,
        sort_order: 40,
      },
    ],
  });

  await page.goto("/cost-control/cost-codes");
  await expect(page.getByRole("heading", { name: "Cost codes" })).toBeVisible();
  const rows = page.getByRole("table").getByRole("row");
  const rowForCode = (code) =>
    rows.filter({
      has: page.locator("td.cc-code", {
        hasText: new RegExp(`^${code.replace("-", "\\-")}$`),
      }),
    });
  const root = rowForCode("01-000");
  const child = rowForCode("01-100");
  const grandchild = rowForCode("01-110");
  await expect(root.getByRole("cell").nth(3)).toHaveText("0");
  await expect(child.getByRole("cell").nth(2)).toContainText("01-000");
  await expect(child.getByRole("cell").nth(3)).toHaveText("1");
  await expect(grandchild.getByRole("cell").nth(2)).toContainText("01-100");
  await expect(grandchild.getByRole("cell").nth(3)).toHaveText("2");
  await expect(page.getByText("Inactive parent")).toHaveCount(0);

  await root.getByRole("button", { name: "Add child" }).click();
  await expect(page.getByLabel("Parent cost code")).toHaveValue(IDS.costCode);
  await page.getByRole("button", { name: "Cancel" }).click();
  await child.getByRole("button", { name: "Edit" }).click();
  const parent = page.getByLabel("Parent cost code");
  await expect(parent.locator(`option[value="${IDS.childCostCode}"]`)).toHaveCount(
    0,
  );
  await expect(
    parent.locator(`option[value="${IDS.inactiveCostCode}"]`),
  ).toHaveCount(0);
  await expect(parent.locator(`option[value="${IDS.costCode}"]`)).toHaveCount(1);
});

test("project cost-code assignment uses scoped choices and never sends budget data", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    projects: [
      {},
      { id: IDS.secondProject, code: "PROJECT-B", name: "Other Project" },
    ],
    phases: [
      {},
      {
        id: IDS.secondPhase,
        project: IDS.project,
        code: "BUILD",
        name: "Construction",
        sort_order: 20,
      },
      {
        id: IDS.foreignPhase,
        project: IDS.secondProject,
        code: "FOREIGN",
        name: "Foreign project phase",
      },
    ],
    costCodes: [
      {},
      {
        id: IDS.childCostCode,
        parent: IDS.costCode,
        code: "03-000",
        name: "Concrete",
        sort_order: 20,
      },
      {
        id: IDS.inactiveCostCode,
        code: "99-999",
        name: "Inactive catalog code",
        is_active: false,
      },
    ],
    assignments: [{}],
  });

  await page.goto(`/cost-control/projects/${IDS.project}/cost-codes`);
  await expect(
    page.getByRole("heading", { name: "Foundation Project cost codes" }),
  ).toBeVisible();
  await expect(page.getByText("Project general conditions")).toBeVisible();
  await page.getByRole("button", { name: "Assign cost code" }).click();

  const phaseSelect = page.getByLabel("Project phase");
  await expect(phaseSelect.locator("option")).toHaveText([
    "Select a phase",
    /PRECON.*Preconstruction/,
    /BUILD.*Construction/,
  ]);
  await expect(phaseSelect.locator(`option[value="${IDS.foreignPhase}"]`)).toHaveCount(
    0,
  );
  const codeSelect = page.getByLabel("Organization cost code");
  await expect(
    codeSelect.locator(`option[value="${IDS.inactiveCostCode}"]`),
  ).toHaveCount(0);
  await phaseSelect.selectOption(IDS.secondPhase);
  await codeSelect.selectOption(IDS.childCostCode);
  await page.getByLabel("Project alias").fill("Project concrete");
  await page
    .getByLabel("Description override")
    .fill("Concrete scope configured for this project.");
  await page.getByRole("button", { name: "Create assignment" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Cost code assigned to project." }),
  ).toBeVisible();
  await expect(page.getByText("Project concrete")).toBeVisible();

  const createCall = costControlCalls(state, {
    method: "POST",
    path: "/api/cost-control/project-cost-codes/",
  });
  expect(createCall).toHaveLength(1);
  expect(createCall[0].body).toMatchObject({
    project: IDS.project,
    phase: IDS.secondPhase,
    cost_code: IDS.childCostCode,
    project_alias: "Project concrete",
  });
  for (const forbidden of [
    "organization",
    "organization_id",
    "budget",
    "budget_amount",
    "amount",
  ]) {
    expect(createCall[0].body).not.toHaveProperty(forbidden);
  }
  expect(state.calls.some((call) => /budgets?/i.test(call.path))).toBe(false);
});

test("backend field validation remains visible preserves values and prevents double submit", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page);
  state.delays.set("POST /api/cost-control/entities/", 250);
  state.failures.set("POST /api/cost-control/entities/", {
    status: 400,
    body: {
      code: ["Entity code must be unique within your organization."],
    },
  });

  await page.goto("/cost-control/entities");
  await openEntityEditor(page);
  await fillEntityForm(page, {
    code: "DUPLICATE",
    legalName: "Preserved Legal Entity LLC",
  });
  const submit = page.getByRole("button", { name: "Create entity" });
  await submit.dblclick();
  await expect(
    page.getByText("Entity code must be unique within your organization."),
  ).toBeVisible();
  await expect(page.getByLabel("Entity code")).toHaveValue("DUPLICATE");
  await expect(page.getByLabel("Legal name")).toHaveValue(
    "Preserved Legal Entity LLC",
  );
  await expect(submit).toBeEnabled();
  expect(
    costControlCalls(state, {
      method: "POST",
      path: "/api/cost-control/entities/",
    }),
  ).toHaveLength(1);
});

test("viewer sees read-only cost control and produces no mutations", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    role: "viewer",
    entities: [{}],
    projects: [{}],
    phases: [{}],
    costCodes: [{}],
    assignments: [{}],
  });

  await page.goto("/cost-control/entities");
  await expect(
    page.getByRole("status").filter({ hasText: "Read-only cost control" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Add entity" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Edit" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Deactivate" })).toHaveCount(0);

  await page.getByRole("link", { name: "Projects" }).click();
  await expect(page.getByRole("button", { name: "Add project" })).toHaveCount(0);
  await page.goto(`/cost-control/projects/${IDS.project}/phases`);
  await expect(page.getByRole("button", { name: "Add phase" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Move .* (?:up|down)/ })).toHaveCount(
    0,
  );
  expect(costControlCalls(state).every((call) => call.method === "GET")).toBe(
    true,
  );
});

test("organization query strings and form bodies never become tenant authority", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    entities: [{}],
  });
  const foreignOrganization = "ffffffff-ffff-4fff-8fff-ffffffffffff";

  await page.goto(
    `/cost-control/entities?organization=${foreignOrganization}&organization_id=${foreignOrganization}`,
  );
  await expect(page.getByRole("heading", { name: "Entities" })).toBeVisible();
  await openEntityEditor(page);
  await fillEntityForm(page, { code: "TENANT-SAFE" });
  await page.getByRole("button", { name: "Create entity" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Entity created successfully." }),
  ).toBeVisible();

  await expect(page.getByLabel(/organization id/i)).toHaveCount(0);
  expect((await page.locator("body").innerText()).includes(foreignOrganization)).toBe(
    false,
  );
  for (const call of costControlCalls(state)) {
    expect(call.query).not.toHaveProperty("organization");
    expect(call.query).not.toHaveProperty("organization_id");
    expect(call.body || {}).not.toHaveProperty("organization");
    expect(call.body || {}).not.toHaveProperty("organization_id");
  }
});

test("API 403 mutation responses render a safe permission error and preserve form input", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page);
  state.failures.set("POST /api/cost-control/entities/", {
    status: 403,
    body: { detail: "Your workspace role cannot perform this action." },
  });

  await page.goto("/cost-control/entities");
  await openEntityEditor(page);
  await fillEntityForm(page, {
    code: "NO-PERMISSION",
    legalName: "Permission Preserved LLC",
  });
  await page.getByRole("button", { name: "Create entity" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Your workspace role cannot perform this action.",
  );
  await expect(page.getByLabel("Entity code")).toHaveValue("NO-PERMISSION");
  await expect(page.getByLabel("Legal name")).toHaveValue(
    "Permission Preserved LLC",
  );
  await expect(page.getByText("Permission Preserved LLC")).toHaveCount(0);
});

test("API 404 detail responses render a safe not-found state", async ({ page }) => {
  const state = await installCostControlApiMock(page, {
    entities: [{}],
  });

  await page.goto(
    "/cost-control/projects/ffffffff-ffff-4fff-8fff-ffffffffffff",
  );
  await expect(
    page.getByRole("heading", { name: "Project not found" }).first(),
  ).toBeVisible();
  await expect(page.getByText(/Project not found\./i)).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Projects" }).first(),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit project" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Deactivate" })).toHaveCount(0);
  expect(costControlCalls(state).every((call) => call.method === "GET")).toBe(
    true,
  );
});

test("missing workspace role blocks cost-control records and API calls", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    role: "",
    user: USERS.owner,
  });

  await page.goto("/cost-control/projects");
  await expect(
    page.getByRole("heading", { name: "Cost control access unavailable" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "A workspace membership is required" }),
  ).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Cost control" })).toHaveCount(
    0,
  );
  expect(costControlCalls(state)).toHaveLength(0);
});

test("owner deactivation requires confirmation and keeps the record recoverably inactive", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    entities: [{}],
  });

  await page.goto("/cost-control/entities");
  const row = page.getByRole("table", { name: "Entities" }).getByRole("row", {
    name: /ENTITY-A/,
  });
  await row.getByRole("button", { name: "Deactivate" }).click();
  const dialog = page.getByRole("dialog", { name: "Deactivate entity?" });
  await expect(dialog).toContainText("Related records are retained");
  await dialog.getByRole("button", { name: "Deactivate entity" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Entity deactivated" }),
  ).toBeVisible();
  await expect(row).toHaveCount(0);
  expect(state.entities[0].status).toBe("inactive");
  expect(
    costControlCalls(state, {
      method: "POST",
      path: `/api/cost-control/entities/${IDS.entity}/deactivate/`,
    }),
  ).toHaveLength(1);
});

test("team members can create and edit but cannot deactivate foundation records", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    role: "team_member",
    entities: [{}],
  });

  await page.goto("/cost-control/entities");
  await expect(page.getByRole("button", { name: "Add entity" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Edit" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Deactivate" })).toHaveCount(0);
  expect(
    costControlCalls(state).filter((call) => call.path.endsWith("/deactivate/")),
  ).toHaveLength(0);
});

test("entity search and active-state filters send supported backend parameters", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    entities: [
      { code: "OTHER", legal_name: "Other Active LLC" },
      {
        id: IDS.secondEntity,
        code: "NEEDLE",
        legal_name: "Needle Inactive LLC",
        display_name: "Needle",
        status: "inactive",
      },
    ],
  });

  await page.goto("/cost-control/entities");
  await page.getByRole("searchbox", { name: "Search entities" }).fill("Needle");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page).toHaveURL(/search=Needle/);
  await page.getByLabel("Entity status").selectOption("inactive");
  await expect(page).toHaveURL(/status=inactive/);
  await expect(page.getByText("Needle Inactive LLC")).toBeVisible();

  const calls = costControlCalls(state, {
    method: "GET",
    path: "/api/cost-control/entities/",
  });
  const filtered = calls.at(-1);
  expect(filtered.query).toMatchObject({
    search: "Needle",
    status: "inactive",
    ordering: "code,id",
    page: "1",
    page_size: "50",
  });
  expect(filtered.query).not.toHaveProperty("organization");
});

test("failed phase reorder submits the exact graph and restores visible order", async ({
  page,
}) => {
  const state = await installCostControlApiMock(page, {
    projects: [{}],
    phases: [
      {},
      {
        id: IDS.secondPhase,
        code: "BUILD",
        name: "Construction",
        sort_order: 20,
      },
    ],
  });
  state.failures.set("POST /api/cost-control/phases/reorder/", {
    status: 400,
    body: { ordered_phase_ids: ["Submit every phase exactly once."] },
  });

  await page.goto(`/cost-control/projects/${IDS.project}/phases`);
  const codes = page.locator("tbody .cc-code");
  await expect(codes).toHaveText(["PRECON", "BUILD"]);
  await page
    .getByRole("button", { name: "Move Preconstruction down" })
    .click();
  await expect(page.locator(".cost-control-form-error")).toContainText(
    "The previous phase order was restored.",
  );
  await expect(codes).toHaveText(["PRECON", "BUILD"]);

  const reorder = costControlCalls(state, {
    method: "POST",
    path: "/api/cost-control/phases/reorder/",
  });
  expect(reorder).toHaveLength(1);
  expect(reorder[0].body).toEqual({
    project: IDS.project,
    ordered_phase_ids: [IDS.secondPhase, IDS.phase],
  });
});

test("cost-control route links support direct entry and browser history", async ({
  page,
}) => {
  await installCostControlApiMock(page, {
    entities: [{}],
    projects: [{}],
  });

  await page.goto(`/cost-control/entities/${IDS.entity}`);
  await expect(
    page.getByRole("heading", { name: "Foundation Entity", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Projects" }).first().click();
  await expect(page).toHaveURL(/\/cost-control\/projects/);
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(`/cost-control/entities/${IDS.entity}`);
  await expect(
    page.getByRole("heading", { name: "Foundation Entity", exact: true }),
  ).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
});

test("dense cost-control tables stay inside 390 and 768 pixel viewports", async ({
  page,
}) => {
  await installCostControlApiMock(page, {
    entities: Array.from({ length: 8 }, (_, index) => ({
      id: `00000000-0000-4000-8000-${String(100000000600 + index)}`,
      code: `ENTITY-${index + 1}`,
      legal_name: `Responsive Entity ${index + 1} Holdings LLC`,
      display_name: `Responsive Entity ${index + 1}`,
    })),
  });

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
  ]) {
    await page.setViewportSize(viewport);
    await page.goto("/cost-control/entities");
    await expect(page.getByRole("table", { name: "Entities" })).toBeVisible();
    await expectDocumentFitsViewport(page);
  }
});

test.describe("living budget frontend", () => {
  async function fillBudgetForm(page, values = {}) {
    await page
      .getByLabel("Budget name")
      .fill(values.name || "Development budget v2");
    await page
      .getByLabel("Version number")
      .fill(String(values.versionNumber || 2));
    await page
      .getByLabel("Notes")
      .fill(values.notes || "Created for the current project.");
  }

  test("Budget tab navigates to the scoped empty state and later placeholders stay inactive", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ budgets: [], budgetLines: [], summaries: [] }),
    );

    await page.goto(`/cost-control/projects/${IDS.project}`);
    const sections = page.getByRole("navigation", {
      name: "Foundation Project sections",
    });
    const budgetLink = sections.getByRole("link", { name: "Budgets" });
    await expect(budgetLink).toHaveAttribute(
      "href",
      `/cost-control/projects/${IDS.project}/budgets`,
    );
    await expect(
      page.locator(".cost-control-future").getByText("Budget", { exact: true }),
    ).toHaveCount(0);

    await budgetLink.click();
    await expect(page).toHaveURL(
      `/cost-control/projects/${IDS.project}/budgets`,
    );
    await expect(
      page.getByRole("heading", { name: "Foundation Project budgets" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "No budgets yet" }),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "Create budget" })).toHaveAttribute(
      "href",
      `/cost-control/projects/${IDS.project}/budgets/new`,
    );
    const calls = costControlCalls(state, {
      method: "GET",
      path: "/api/cost-control/budgets/",
    });
    expect(calls).toHaveLength(1);
    expect(calls[0].query.project).toBe(IDS.project);
  });

  test("budget list renders loading, draft, active, archived, dates, and API failures", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        budgets: [
          {},
          {
            id: IDS.secondBudget,
            name: "Current control budget",
            version_number: 2,
            status: "active",
            activated_at: LATER,
          },
          {
            id: IDS.archivedBudget,
            name: "Historical baseline",
            version_number: 0 + 3,
            status: "archived",
            activated_at: NOW,
            archived_at: LATER,
          },
        ],
      }),
    );
    state.delays.set("GET /api/cost-control/budgets/", 200);

    await page.goto(`/cost-control/projects/${IDS.project}/budgets`);
    await expect(
      page.getByRole("heading", { name: "Loading budgets" }),
    ).toBeVisible();
    const table = page.getByRole("table", { name: "Project budgets" });
    await expect(table).toBeVisible();
    for (const name of [
      "Approved development budget",
      "Current control budget",
      "Historical baseline",
    ]) {
      await expect(table.getByRole("link", { name })).toBeVisible();
    }
    await expect(table.getByText("Draft", { exact: true })).toBeVisible();
    await expect(table.getByText("Active", { exact: true })).toBeVisible();
    await expect(
      table.locator("tbody").getByText("Archived", { exact: true }),
    ).toBeVisible();
    await expect(table.getByText("Jul 31, 2026").first()).toBeVisible();
    await expect(table.getByRole("link", { name: "Open" })).toHaveCount(3);

    state.failures.set("GET /api/cost-control/budgets/", {
      status: 403,
      body: { detail: "Budget access is not available." },
    });
    await page.reload();
    await expect(
      page.getByRole("heading", { name: "Budget access denied" }).first(),
    ).toBeVisible();
    await expect(page.getByRole("alert")).toContainText(
      "Budget access is not available.",
    );
  });

  test("create draft budget uses route project, prevents double submit, and sends no tenant authority", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ budgets: [], budgetLines: [], summaries: [] }),
    );
    state.delays.set("POST /api/cost-control/budgets/", 200);

    await page.goto(`/cost-control/projects/${IDS.project}/budgets/new`);
    await expect(
      page.getByRole("heading", { name: "Create budget", exact: true }),
    ).toBeVisible();
    await expect(page.getByText("Project: Foundation Project")).toBeVisible();
    await expect(page.getByLabel("Currency")).toHaveValue("USD");
    await expect(page.getByLabel("Currency")).toHaveAttribute("readonly", "");
    await expect(page.getByLabel(/organization id/i)).toHaveCount(0);
    await fillBudgetForm(page, {
      name: "Project control budget",
      versionNumber: 2,
      notes: "Preserve this project context.",
    });

    const submit = page.getByRole("button", { name: "Save draft budget" });
    await submit.dblclick();
    await expect(page).toHaveURL(
      new RegExp(`/cost-control/projects/${IDS.project}/budgets/(?!new$)[^/]+$`),
    );
    const calls = costControlCalls(state, {
      method: "POST",
      path: "/api/cost-control/budgets/",
    });
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({
      project: IDS.project,
      name: "Project control budget",
      version_number: 2,
      currency: "USD",
      notes: "Preserve this project context.",
    });
    expect(calls[0].body).not.toHaveProperty("organization");
    expect(calls[0].body).not.toHaveProperty("organization_id");
    expect(calls[0].body.project).not.toBe(IDS.secondProject);
  });

  test("duplicate version, invalid currency, invalid project, and permission errors remain visible without clearing create values", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ budgets: [], budgetLines: [], summaries: [] }),
    );
    state.failures.set("POST /api/cost-control/budgets/", [
      {
        status: 400,
        body: {
          version_number: ["A budget with this version already exists for the project."],
        },
      },
      {
        status: 400,
        body: {
          currency: ["Budget currency must match the selected project's currency."],
        },
      },
      {
        status: 400,
        body: { project: ["Select a project in your organization."] },
      },
      {
        status: 403,
        body: { detail: "Your workspace role cannot perform this action." },
      },
    ]);

    await page.goto(`/cost-control/projects/${IDS.project}/budgets/new`);
    await fillBudgetForm(page, {
      name: "Preserved duplicate budget",
      versionNumber: 1,
      notes: "Do not clear me.",
    });
    const submit = page.getByRole("button", { name: "Save draft budget" });

    await submit.click();
    await expect(page.getByText(/version already exists/i)).toBeVisible();
    await expect(page.getByLabel("Budget name")).toHaveValue(
      "Preserved duplicate budget",
    );

    await submit.click();
    await expect(page.getByText(/Budget currency must match/i)).toBeVisible();
    await expect(page.getByLabel("Currency")).toHaveValue("USD");
    await expect(page.getByLabel("Currency")).toHaveAttribute("readonly", "");

    await submit.click();
    await expect(
      page.getByText("Select a project in your organization."),
    ).toBeVisible();
    await expect(page.getByLabel("Notes")).toHaveValue("Do not clear me.");

    await submit.click();
    await expect(page.getByRole("alert")).toContainText(
      "Your workspace role cannot perform this action.",
    );
    expect(
      costControlCalls(state, {
        method: "POST",
        path: "/api/cost-control/budgets/",
      }),
    ).toHaveLength(4);
  });

  test("project assignments load into the complete draft budget table with scoped phases, aliases, and backend zeroes", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        phases: [
          {},
          {
            id: IDS.secondPhase,
            code: "CONST",
            name: "Construction",
            sort_order: 20,
          },
        ],
        costCodes: [
          {},
          {
            id: IDS.childCostCode,
            parent: IDS.costCode,
            code: "01-100",
            name: "Site supervision",
            sort_order: 20,
          },
          {
            id: IDS.grandchildCostCode,
            parent: null,
            code: "99-000",
            name: "Foreign project code",
          },
        ],
        assignments: [
          {},
          {
            id: IDS.secondAssignment,
            phase: IDS.secondPhase,
            cost_code: IDS.childCostCode,
            project_alias: "Field operations",
            description_override: "Project field supervision scope.",
            sort_order: 20,
          },
          {
            id: IDS.foreignAssignment,
            project: IDS.secondProject,
            phase: IDS.foreignPhase,
            cost_code: IDS.grandchildCostCode,
            project_alias: "Never render this assignment",
          },
        ],
      }),
    );
    state.delays.set("GET /api/cost-control/project-cost-codes/", 150);

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await expect(page.getByRole("status").filter({ hasText: /Loading/i })).toBeVisible();
    const table = page.getByRole("table", { name: "Living budget" });
    await expect(table).toBeVisible();
    const expectedColumns = [
      "Phase",
      "Cost code",
      "Description",
      "Original budget",
      "Approved changes",
      "Revised budget",
      "Committed",
      "Incurred",
      "Paid",
      "Retainage",
      "Forecast to complete",
      "Projected final cost",
      "Variance",
      "Uncommitted balance",
      "Percent paid",
    ];
    for (const column of expectedColumns) {
      await expect(
        table.getByRole("columnheader", { name: column, exact: true }),
      ).toBeAttached();
    }
    await expect(table.getByText("01-000", { exact: true })).toBeVisible();
    await expect(table.getByText("General requirements", { exact: true })).toBeVisible();
    await expect(table.getByText("01-100", { exact: true })).toBeVisible();
    await expect(table.getByText("Site supervision", { exact: true })).toBeVisible();
    await expect(table.getByText("Project field supervision scope.")).toBeVisible();
    await expect(table.getByText("Alias: Field operations")).toBeVisible();
    await expect(table.getByText("Never render this assignment")).toHaveCount(0);
    await expect(table.getByText("$0.00").first()).toBeVisible();
    await expect(table.getByText("0.00%").first()).toBeVisible();

    const assignmentCall = costControlCalls(state, {
      method: "GET",
      path: "/api/cost-control/project-cost-codes/",
    }).at(-1);
    expect(assignmentCall.query.project).toBe(IDS.project);
    expect(assignmentCall.query.organization).toBeUndefined();

    await page
      .getByRole("combobox", { name: "Phase", exact: true })
      .selectOption(IDS.secondPhase);
    await expect(table.getByText("01-100", { exact: true })).toBeVisible();
    await expect(table.getByText("01-000", { exact: true })).toHaveCount(0);
  });

  test("a project without cost-code assignments explains setup and links to Cost Codes", async ({
    page,
  }) => {
    await installCostControlApiMock(
      page,
      livingBudgetScenario({
        assignments: [],
        budgetLines: [],
        summaries: [
          {
            lines: [],
            phases: [],
            divisions: [],
            totals: moneyMetrics({
              original_budget: "0.00",
              revised_budget: "0.00",
              effective_forecast_to_complete: "0.00",
              projected_final_cost: "0.00",
              variance_to_budget: "0.00",
              uncommitted_balance: "0.00",
              unpaid_budget_balance: "0.00",
            }),
          },
        ],
      }),
    );

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await expect(page.getByText(/no cost-code assignments/i)).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Set up project cost codes" }),
    ).toHaveAttribute(
      "href",
      `/cost-control/projects/${IDS.project}/cost-codes`,
    );
    await expect(page.getByRole("table", { name: "Living budget" })).toHaveCount(0);
  });

  test("owner can edit and save the sole active assignment on a draft budget", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        role: "owner",
        budgets: [{ status: "draft" }],
        assignments: [{ is_active: true }],
        budgetLines: [],
        summaries: [
          {
            lines: [],
            phases: [],
            divisions: [],
            totals: Object.fromEntries(
              Object.keys(moneyMetrics()).map((key) => [key, "0.00"]),
            ),
          },
        ],
      }),
    );
    const bulkPath = `/api/cost-control/budgets/${IDS.budget}/lines/bulk-upsert/`;

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );

    const budgetTable = page.getByRole("table", { name: "Living budget" });
    const assignmentRow = budgetTable.getByRole("row", { name: /01-000/ });
    const originalInput = page.getByLabel("Original budget for 01-000");
    const notesInput = page.getByLabel("Notes for 01-000");
    await expect(originalInput).toBeVisible();
    await expect(originalInput).toBeEnabled();
    await expect(originalInput).toHaveValue("0.00");
    await expect(notesInput).toBeVisible();
    await expect(notesInput).toBeEnabled();

    await originalInput.fill("250000.00");
    await expect(assignmentRow).toHaveClass(/budget-row-dirty/);
    await expect(assignmentRow).toContainText("Unsaved changes");

    const saveButton = page.getByRole("button", { name: "Save draft lines" });
    await expect(saveButton).toBeEnabled();
    await saveButton.click();
    await expect(
      page.getByRole("status").filter({ hasText: "Budget lines saved." }),
    ).toBeVisible();

    const calls = costControlCalls(state, { method: "POST", path: bulkPath });
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({
      lines: [
        {
          project_cost_code: IDS.assignment,
          original_amount: "250000.00",
          forecast_to_complete: null,
          notes: "",
          sort_order: 10,
        },
      ],
    });
  });

  test("bulk draft save highlights changes, totals decimal strings exactly, and submits once without authority fields", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        phases: [
          {},
          {
            id: IDS.secondPhase,
            code: "CONST",
            name: "Construction",
            sort_order: 20,
          },
        ],
        costCodes: [
          {},
          {
            id: IDS.childCostCode,
            code: "02-000",
            name: "Existing conditions",
            sort_order: 20,
          },
        ],
        assignments: [
          {},
          {
            id: IDS.secondAssignment,
            phase: IDS.secondPhase,
            cost_code: IDS.childCostCode,
            sort_order: 20,
          },
        ],
        budgetLines: [{}],
      }),
    );
    const bulkPath = `/api/cost-control/budgets/${IDS.budget}/lines/bulk-upsert/`;
    state.delays.set(`POST ${bulkPath}`, 200);

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    const budgetTable = page.getByRole("table", { name: "Living budget" });
    const firstRow = budgetTable.getByRole("row", { name: /01-000/ });
    const secondRow = budgetTable.getByRole("row", { name: /02-000/ });
    await page.getByLabel("Original budget for 01-000").fill("1250.10");
    await page.getByLabel("Original budget for 02-000").fill("250.20");
    await page.getByLabel("Forecast to complete for 02-000").fill("225.05");
    await page.getByLabel("Notes for 02-000").fill("New exact decimal line.");
    await expect(firstRow).toHaveClass(/budget-row-dirty/);
    await expect(secondRow).toHaveClass(/budget-row-dirty/);
    await expect(firstRow).toContainText("Unsaved changes");
    await expect(
      page.getByRole("status").filter({ hasText: /entered original total/i }),
    ).toContainText("$1,500.30");

    await page.getByRole("button", { name: "Save draft lines" }).dblclick();
    await expect(
      page.getByRole("status").filter({ hasText: "Budget lines saved." }),
    ).toBeVisible();
    const calls = costControlCalls(state, { method: "POST", path: bulkPath });
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({
      lines: [
        {
          project_cost_code: IDS.assignment,
          original_amount: "1250.10",
          forecast_to_complete: null,
          notes: "Initial allowance.",
          sort_order: 10,
        },
        {
          project_cost_code: IDS.secondAssignment,
          original_amount: "250.20",
          forecast_to_complete: "225.05",
          notes: "New exact decimal line.",
          sort_order: 20,
        },
      ],
    });
    for (const linePayload of calls[0].body.lines) {
      expect(typeof linePayload.original_amount).toBe("string");
      expect(linePayload).not.toHaveProperty("organization");
      expect(linePayload).not.toHaveProperty("budget");
    }
    expect(calls[0].body).not.toHaveProperty("organization");
    expect(calls[0].body).not.toHaveProperty("budget");
  });

  test("negative amounts are rejected locally and backend row errors preserve every unsaved value", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        costCodes: [
          {},
          {
            id: IDS.childCostCode,
            code: "02-000",
            name: "Existing conditions",
          },
        ],
        assignments: [
          {},
          {
            id: IDS.secondAssignment,
            cost_code: IDS.childCostCode,
            sort_order: 20,
          },
        ],
      }),
    );
    const bulkPath = `/api/cost-control/budgets/${IDS.budget}/lines/bulk-upsert/`;

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    const firstAmount = page.getByLabel("Original budget for 01-000");
    const secondAmount = page.getByLabel("Original budget for 02-000");
    await firstAmount.fill("-1.00");
    await page.getByRole("button", { name: "Save draft lines" }).click();
    await expect(page.getByText("Original budget must be zero or greater.")).toBeVisible();
    expect(costControlCalls(state, { method: "POST", path: bulkPath })).toHaveLength(0);

    await firstAmount.fill("1111.11");
    await secondAmount.fill("222.22");
    await page.getByLabel("Notes for 02-000").fill("Keep this note.");
    state.failures.set(`POST ${bulkPath}`, {
      status: 400,
      body: {
        lines: [
          {},
          { original_amount: ["Backend rejected this assigned amount."] },
        ],
      },
    });
    await page.getByRole("button", { name: "Save draft lines" }).click();
    await expect(page.getByText("Backend rejected this assigned amount.")).toBeVisible();
    await expect(firstAmount).toHaveValue("1111.11");
    await expect(secondAmount).toHaveValue("222.22");
    await expect(page.getByLabel("Notes for 02-000")).toHaveValue(
      "Keep this note.",
    );
    await expect(
      page
        .getByRole("table", { name: "Living budget" })
        .getByRole("row", { name: /02-000/ }),
    ).toHaveClass(
      /budget-row-dirty/,
    );
    expect(costControlCalls(state, { method: "POST", path: bulkPath })).toHaveLength(1);
  });

  test("draft metadata validation and unsaved-line guards prevent unsafe activation", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario(),
    );
    const detailPath = `/api/cost-control/budgets/${IDS.budget}/`;
    const activationPath = `/api/cost-control/budgets/${IDS.budget}/activate/`;

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await page.getByRole("button", { name: "Edit details" }).click();
    await page.getByLabel("Budget name").fill("Revised approved budget");
    await page.getByLabel("Version number").fill("1.5");
    await page
      .getByRole("textbox", { name: "Notes", exact: true })
      .fill("Preserve this metadata revision.");
    await page.getByRole("button", { name: "Save budget details" }).click();
    await expect(
      page.getByText("Version number must be a positive whole number."),
    ).toBeVisible();
    await expect(page.getByLabel("Budget name")).toHaveValue(
      "Revised approved budget",
    );
    await expect(page.getByLabel("Version number")).toHaveValue("1.5");
    await expect(page.getByRole("textbox", { name: "Notes", exact: true })).toHaveValue(
      "Preserve this metadata revision.",
    );
    expect(costControlCalls(state, { method: "PATCH", path: detailPath })).toHaveLength(0);

    await page.getByLabel("Version number").fill("2");
    await page.getByRole("button", { name: "Save budget details" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Draft budget details saved." }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Revised approved budget", exact: true }),
    ).toBeVisible();
    await expect(page.getByText("v2", { exact: true }).first()).toBeVisible();
    const successfulPatch = costControlCalls(state, {
      method: "PATCH",
      path: detailPath,
    });
    expect(successfulPatch).toHaveLength(1);
    expect(successfulPatch[0].body).toEqual({
      name: "Revised approved budget",
      version_number: 2,
      currency: "USD",
      notes: "Preserve this metadata revision.",
    });
    expect(successfulPatch[0].body).not.toHaveProperty("project");
    expect(successfulPatch[0].body).not.toHaveProperty("organization");
    expect(successfulPatch[0].body).not.toHaveProperty("organization_id");

    await page.getByRole("button", { name: "Edit details" }).click();
    await page.getByLabel("Budget name").fill("Duplicate version attempt");
    await page.getByLabel("Version number").fill("3");
    state.failures.set(`PATCH ${detailPath}`, {
      status: 400,
      body: {
        version_number: [
          "A budget with this version already exists for the project.",
        ],
      },
    });
    await page.getByRole("button", { name: "Save budget details" }).click();
    await expect(page.getByText(/version already exists/i)).toBeVisible();
    await expect(page.getByLabel("Budget name")).toHaveValue(
      "Duplicate version attempt",
    );
    await expect(page.getByLabel("Version number")).toHaveValue("3");
    await page.getByRole("button", { name: "Cancel" }).click();

    const activation = page.getByRole("button", { name: "Activate budget" });
    await expect(activation).toBeEnabled();
    const original = page.getByLabel("Original budget for 01-000");
    await original.fill("1200.00");
    await expect(page.getByText("Unsaved changes")).toBeVisible();
    await expect(activation).toBeDisabled();
    await expect(activation).toHaveAttribute(
      "title",
      "Save or discard draft changes before activation.",
    );
    expect(costControlCalls(state, { method: "POST", path: activationPath })).toHaveLength(0);

    await page.getByRole("button", { name: "Discard unsaved lines" }).click();
    await expect(original).toHaveValue("1000.00");
    await expect(page.getByText("Unsaved changes")).toHaveCount(0);
    await expect(activation).toBeEnabled();
    expect(costControlCalls(state, { method: "POST", path: activationPath })).toHaveLength(0);
  });

  test("owner activation confirmation explains every lock and successful activation removes original editing", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario(),
    );
    const activationPath = `/api/cost-control/budgets/${IDS.budget}/activate/`;

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await expect(page.getByLabel("Original budget for 01-000")).toBeVisible();
    await page.getByRole("button", { name: "Activate budget" }).click();
    const dialog = page.getByRole("dialog", { name: "Activate budget?" });
    for (const warning of [
      "Original amounts become locked",
      "At least one active budget line is required",
      "Only one active budget may exist",
      "Activation cannot be undone",
    ]) {
      await expect(dialog).toContainText(warning);
    }
    await dialog.getByRole("button", { name: "Activate budget" }).click();

    await expect(
      page.getByRole("status").filter({ hasText: "Budget activated." }),
    ).toBeVisible();
    await expect(page.getByRole("note")).toContainText(
      /Active budget.+original amounts locked/,
    );
    await expect(page.getByLabel("Original budget for 01-000")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Save draft lines" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Activate budget" })).toHaveCount(0);
    await expect(page.getByText("$1,000.00").first()).toBeVisible();

    const calls = costControlCalls(state, {
      method: "POST",
      path: activationPath,
    });
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({});
    expect(
      costControlCalls(state, {
        method: "GET",
        path: `/api/cost-control/budgets/${IDS.budget}/`,
      }).length,
    ).toBeGreaterThanOrEqual(2);
  });

  test("activation backend conflicts are clearly shown without mutating the draft", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario(),
    );
    const activationPath = `/api/cost-control/budgets/${IDS.budget}/activate/`;
    state.failures.set(`POST ${activationPath}`, {
      status: 409,
      body: {
        code: "active_budget_exists",
        detail: "This project already has an active budget.",
      },
    });

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await page.getByRole("button", { name: "Activate budget" }).click();
    await page
      .getByRole("dialog", { name: "Activate budget?" })
      .getByRole("button", { name: "Activate budget" })
      .click();
    await expect(page.getByRole("alert")).toContainText(
      "This project already has an active budget.",
    );
    await expect(page.getByLabel("Original budget for 01-000")).toBeVisible();
    await expect(page.getByRole("button", { name: "Activate budget" })).toBeVisible();
    expect(state.budgets[0].status).toBe("draft");
  });

  test("active forecast requires a reason, preserves backend lifecycle errors, and refreshes authoritative totals", async ({
    page,
  }) => {
    const beforeMetrics = moneyMetrics();
    const afterMetrics = moneyMetrics({
      effective_forecast_to_complete: "875.25",
      projected_final_cost: "875.25",
      variance_to_budget: "124.75",
    });
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        budgets: [
          {
            status: "active",
            activated_at: NOW,
            activated_by: USERS.owner.id,
          },
        ],
        summaries: [
          {
            totals: beforeMetrics,
            lines: [
              {
                budget_line_id: IDS.budgetLine,
                project_cost_code_id: IDS.assignment,
                phase_id: IDS.phase,
                cost_code_id: IDS.costCode,
                top_level_cost_code_id: IDS.costCode,
                ...beforeMetrics,
              },
            ],
          },
          {
            totals: afterMetrics,
            lines: [
              {
                budget_line_id: IDS.budgetLine,
                project_cost_code_id: IDS.assignment,
                phase_id: IDS.phase,
                cost_code_id: IDS.costCode,
                top_level_cost_code_id: IDS.costCode,
                ...afterMetrics,
              },
            ],
          },
        ],
      }),
    );
    const forecastPath = `/api/cost-control/budget-lines/${IDS.budgetLine}/forecast/`;
    state.failures.set(`POST ${forecastPath}`, {
      status: 409,
      body: {
        code: "forecast_locked",
        detail: "The budget lifecycle changed before this forecast was saved.",
      },
    });

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await expect(page.getByLabel("Original budget for 01-000")).toHaveCount(0);
    await page.getByRole("button", { name: "Update forecast" }).click();
    const dialog = page.getByRole("dialog", { name: "Update forecast" });
    await dialog.getByRole("button", { name: "Update forecast" }).click();
    await expect(dialog.getByText("Forecast reason is required.")).toBeVisible();
    expect(costControlCalls(state, { method: "POST", path: forecastPath })).toHaveLength(0);

    await dialog.getByLabel("Forecast to complete").fill("875.25");
    await dialog.getByLabel("Forecast reason").pressSequentially(
      "Updated subcontractor estimate.",
    );
    await expect(dialog.getByLabel("Forecast reason")).toBeFocused();
    await dialog.getByRole("button", { name: "Update forecast" }).click();
    await expect(dialog).toContainText(
      "The budget lifecycle changed before this forecast was saved.",
    );
    await expect(dialog.getByLabel("Forecast to complete")).toHaveValue("875.25");
    await expect(dialog.getByLabel("Forecast reason")).toHaveValue(
      "Updated subcontractor estimate.",
    );

    await dialog.getByRole("button", { name: "Update forecast" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: /Forecast updated for 01-000/ }),
    ).toBeVisible();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByText("$875.25").first()).toBeVisible();
    await expect(page.getByText("$124.75").first()).toBeVisible();
    await expect(page.getByText("Under budget").first()).toBeVisible();

    const calls = costControlCalls(state, { method: "POST", path: forecastPath });
    expect(calls).toHaveLength(2);
    expect(calls[0].body).toEqual({
      forecast_to_complete: "875.25",
      reason: "Updated subcontractor estimate.",
    });
    expect(calls[1].body).toEqual(calls[0].body);
    expect(
      costControlCalls(state, {
        method: "GET",
        path: `/api/cost-control/budgets/${IDS.budget}/summary/`,
      }).length,
    ).toBeGreaterThanOrEqual(2);
  });

  test("archive requires a reason and successful archive leaves historical budget values read-only", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({
        budgets: [{ status: "active", activated_at: NOW }],
      }),
    );
    const archivePath = `/api/cost-control/budgets/${IDS.budget}/archive/`;

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await page.getByRole("button", { name: "Archive budget" }).click();
    const dialog = page.getByRole("dialog", { name: "Archive budget?" });
    await expect(dialog).toContainText("becomes read-only");
    await expect(dialog).toContainText("Historical values remain available");
    await dialog.getByRole("button", { name: "Archive budget" }).click();
    await expect(dialog.getByText("Archive reason is required.")).toBeVisible();
    expect(costControlCalls(state, { method: "POST", path: archivePath })).toHaveLength(0);

    await dialog.getByLabel("Archive reason").fill(
      "Superseded by the approved control budget.",
    );
    await dialog.getByRole("button", { name: "Archive budget" }).click();
    await expect(
      page.getByRole("status").filter({ hasText: "Budget archived." }),
    ).toBeVisible();
    await expect(page.getByRole("note")).toContainText(/Archived budget.+read-only/);
    await expect(page.getByRole("button", { name: "Archive budget" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Update forecast" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Edit details" })).toHaveCount(0);
    await expect(page.getByLabel("Original budget for 01-000")).toHaveCount(0);
    await expect(page.getByText("$1,000.00").first()).toBeVisible();
    const calls = costControlCalls(state, { method: "POST", path: archivePath });
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({
      reason: "Superseded by the approved control budget.",
    });
    expect(state.budgets[0].status).toBe("archived");
    expect(state.budgets[0].archived_at).toBe(LATER);
  });

  test("team members may create and edit drafts and update forecasts but never see lifecycle controls", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ role: "team_member" }),
    );

    await page.goto(`/cost-control/projects/${IDS.project}/budgets`);
    await expect(page.getByRole("link", { name: "Create budget" })).toBeVisible();
    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await expect(page.getByRole("button", { name: "Edit details" })).toBeVisible();
    await expect(page.getByLabel("Original budget for 01-000")).toBeVisible();
    await expect(page.getByRole("button", { name: "Save draft lines" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Activate budget" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Archive budget" })).toHaveCount(0);

    Object.assign(state.budgets[0], {
      status: "active",
      activated_at: NOW,
    });
    await page.reload();
    await expect(page.getByRole("button", { name: "Update forecast" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Archive budget" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Activate budget" })).toHaveCount(0);
    await expect(page.getByLabel("Original budget for 01-000")).toHaveCount(0);
    expect(
      costControlCalls(state).filter((call) =>
        /\/(?:activate|archive)\/$/.test(call.path),
      ),
    ).toHaveLength(0);
  });

  test("viewers see budgets and exact values read-only while producing no mutation requests", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ role: "viewer" }),
    );

    await page.goto(`/cost-control/projects/${IDS.project}/budgets`);
    await expect(page.getByRole("table", { name: "Project budgets" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Create budget" })).toHaveCount(0);
    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    await expect(
      page.getByRole("status").filter({ hasText: "Read-only cost control" }),
    ).toBeVisible();
    await expect(page.getByRole("table", { name: "Living budget" })).toBeVisible();
    await expect(page.getByText("$1,000.00").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Edit details" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Save draft lines" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Activate budget" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Archive budget" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Update forecast" })).toHaveCount(0);
    await expect(page.getByLabel("Original budget for 01-000")).toHaveCount(0);
    expect(costControlCalls(state).every((call) => call.method === "GET")).toBe(true);
  });

  test("an unknown workspace role fails closed before any budget API request", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ role: "", user: USERS.owner }),
    );

    await page.goto(`/cost-control/projects/${IDS.project}/budgets`);
    await expect(
      page.getByRole("heading", { name: "Cost control access unavailable" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "A workspace membership is required" }),
    ).toBeVisible();
    expect(costControlCalls(state)).toHaveLength(0);
  });

  test("a budget mutation 401 refreshes the session and returns safely to sign in", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ budgets: [], budgetLines: [], summaries: [] }),
    );
    const createPath = "/api/cost-control/budgets/";

    await page.goto(`/cost-control/projects/${IDS.project}/budgets/new`);
    await fillBudgetForm(page, { name: "Expired session budget" });
    state.authenticated = false;
    state.failures.set(`POST ${createPath}`, {
      status: 401,
      body: { detail: "Authentication credentials were not provided." },
    });
    await page.getByRole("button", { name: "Save draft budget" }).click();
    await expect(
      page.getByRole("heading", { name: "Sign in to your workspace" }),
    ).toBeVisible();
    expect(costControlCalls(state, { method: "POST", path: createPath })).toHaveLength(1);
  });

  test("budget 404 and project-route mismatch stay opaque and expose no actions", async ({
    page,
  }) => {
    const state = await installCostControlApiMock(
      page,
      livingBudgetScenario({ budgets: [], budgetLines: [], summaries: [] }),
    );

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/ffffffff-ffff-4fff-8fff-ffffffffffff`,
    );
    await expect(
      page.getByRole("heading", { name: "Budget not found" }).first(),
    ).toBeVisible();
    await expect(page.getByText("Budget not found.").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Edit details" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Activate budget" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Archive budget" })).toHaveCount(0);
    expect(costControlCalls(state).every((call) => call.method === "GET")).toBe(true);
  });

  test("hierarchical summary rolls child assignments into their phase and top-level division", async ({
    page,
  }) => {
    const metrics = moneyMetrics({
      original_budget: "2500.00",
      revised_budget: "2500.00",
      effective_forecast_to_complete: "2300.00",
      projected_final_cost: "2300.00",
      variance_to_budget: "200.00",
      uncommitted_balance: "2500.00",
      unpaid_budget_balance: "2500.00",
    });
    await installCostControlApiMock(
      page,
      livingBudgetScenario({
        costCodes: [
          {},
          {
            id: IDS.childCostCode,
            parent: IDS.costCode,
            code: "01-100",
            name: "Site supervision",
          },
        ],
        assignments: [
          {
            cost_code: IDS.childCostCode,
            project_alias: "Field operations",
          },
        ],
        budgetLines: [
          {
            original_amount: "2500.00",
            calculations: metrics,
          },
        ],
        summaries: [
          {
            lines: [
              {
                budget_line_id: IDS.budgetLine,
                project_cost_code_id: IDS.assignment,
                phase_id: IDS.phase,
                cost_code_id: IDS.childCostCode,
                top_level_cost_code_id: IDS.costCode,
                ...metrics,
              },
            ],
            phases: [
              {
                phase_id: IDS.phase,
                phase_code: "PRECON",
                phase_name: "Preconstruction",
                ...metrics,
              },
            ],
            divisions: [
              {
                cost_code_id: IDS.costCode,
                cost_code_code: "01-000",
                cost_code_name: "General requirements",
                ...metrics,
              },
            ],
            totals: metrics,
          },
        ],
      }),
    );

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    const phaseTable = page.getByRole("table", { name: "Phase totals" });
    const divisionTable = page.getByRole("table", { name: "Division totals" });
    await expect(phaseTable.getByRole("row", { name: /PRECON.+Preconstruction/ })).toContainText(
      "$2,500.00",
    );
    await expect(
      divisionTable.getByRole("row", { name: /01-000.+General requirements/ }),
    ).toContainText("$2,500.00");
    await expect(divisionTable.getByText("01-100", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Under budget").first()).toBeVisible();
  });

  test("flat catalog rollups retain every root and display zero percent plus positive and negative variance semantics", async ({
    page,
  }) => {
    const under = moneyMetrics({
      original_budget: "1234567890123456.78",
      revised_budget: "1234567890123456.78",
      effective_forecast_to_complete: "1234567890123306.78",
      projected_final_cost: "1234567890123306.78",
      variance_to_budget: "150.00",
      uncommitted_balance: "1234567890123456.78",
      unpaid_budget_balance: "1234567890123456.78",
    });
    const over = moneyMetrics({
      original_budget: "500.00",
      revised_budget: "500.00",
      effective_forecast_to_complete: "575.00",
      projected_final_cost: "575.00",
      variance_to_budget: "-75.00",
      uncommitted_balance: "500.00",
      unpaid_budget_balance: "500.00",
    });
    const zero = moneyMetrics({
      original_budget: "0.00",
      revised_budget: "0.00",
      effective_forecast_to_complete: "0.00",
      projected_final_cost: "0.00",
      variance_to_budget: "0.00",
      uncommitted_balance: "0.00",
      unpaid_budget_balance: "0.00",
      percent_paid: "0.00",
    });
    await installCostControlApiMock(
      page,
      livingBudgetScenario({
        budgets: [{ status: "active", activated_at: NOW }],
        costCodes: [
          {},
          {
            id: IDS.childCostCode,
            parent: null,
            code: "02-000",
            name: "Existing conditions",
          },
        ],
        assignments: [
          {},
          {
            id: IDS.secondAssignment,
            cost_code: IDS.childCostCode,
            sort_order: 20,
          },
        ],
        budgetLines: [
          { calculations: under, original_amount: under.original_budget },
          {
            id: IDS.secondBudgetLine,
            project_cost_code: IDS.secondAssignment,
            calculations: over,
            original_amount: over.original_budget,
          },
        ],
        summaries: [
          {
            totals: zero,
            lines: [
              {
                budget_line_id: IDS.budgetLine,
                project_cost_code_id: IDS.assignment,
                phase_id: IDS.phase,
                cost_code_id: IDS.costCode,
                top_level_cost_code_id: IDS.costCode,
                ...under,
              },
              {
                budget_line_id: IDS.secondBudgetLine,
                project_cost_code_id: IDS.secondAssignment,
                phase_id: IDS.phase,
                cost_code_id: IDS.childCostCode,
                top_level_cost_code_id: IDS.childCostCode,
                ...over,
              },
            ],
            phases: [],
            divisions: [
              {
                cost_code_id: IDS.costCode,
                cost_code_code: "01-000",
                cost_code_name: "General requirements",
                ...under,
              },
              {
                cost_code_id: IDS.childCostCode,
                cost_code_code: "02-000",
                cost_code_name: "Existing conditions",
                ...over,
              },
            ],
          },
        ],
      }),
    );

    await page.goto(
      `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
    );
    const divisionTable = page.getByRole("table", { name: "Division totals" });
    await expect(divisionTable.getByRole("row", { name: /01-000/ })).toBeVisible();
    await expect(divisionTable.getByRole("row", { name: /02-000/ })).toBeVisible();
    await expect(page.getByText("$1,234,567,890,123,456.78").first()).toBeVisible();
    await expect(page.getByText("Under budget").first()).toBeVisible();
    await expect(page.getByText("Over budget").first()).toBeVisible();
    await expect(page.getByText("-$75.00").first()).toBeVisible();
    await expect(page.getByText("0.00%").first()).toBeVisible();
    await expectNoBrokenValues(page);
  });

  test("wide budget tables retain all financial columns inside 390 and 768 pixel viewports", async ({
    page,
  }) => {
    await installCostControlApiMock(page, livingBudgetScenario());

    for (const viewport of [
      { width: 390, height: 844 },
      { width: 768, height: 1024 },
    ]) {
      await page.setViewportSize(viewport);
      await page.goto(
        `/cost-control/projects/${IDS.project}/budgets/${IDS.budget}`,
      );
      const table = page.getByRole("table", { name: "Living budget" });
      await expect(table).toBeVisible();
      expect(await table.getByRole("columnheader").count()).toBe(16);
      await expectDocumentFitsViewport(page);
      const scrollState = await page.locator(".budget-table-wrap").evaluate((element) => ({
        clientWidth: element.clientWidth,
        scrollWidth: element.scrollWidth,
        overflowX: window.getComputedStyle(element).overflowX,
      }));
      expect(scrollState.scrollWidth).toBeGreaterThan(scrollState.clientWidth);
      expect(scrollState.overflowX).toBe("auto");
      for (const selector of [
        ".budget-sticky-phase",
        ".budget-sticky-code",
      ]) {
        const position = await page.locator(`thead ${selector}`).evaluate(
          (element) => window.getComputedStyle(element).position,
        );
        expect(position).toBe("sticky");
      }
    }
  });
});
