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
    entities: (options.entities || []).map((item) => entity(item)),
    projects: (options.projects || []).map((item) => project(item)),
    phases: (options.phases || []).map((item) => phase(item)),
    costCodes: (options.costCodes || []).map((item) => costCode(item)),
    assignments: (options.assignments || []).map((item) => assignment(item)),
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
      return fulfillJson(route, []);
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
    if (
      costControlMutation &&
      path.endsWith("/deactivate/") &&
      state.role !== "owner"
    ) {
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

test("legacy navigation opens Cost Control and preserves the opportunity home", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installCostControlApiMock(page);

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Cost Control" }).click();
  await expect(page).toHaveURL(/\/cost-control\/?$/);
  await expect(
    page.getByRole("heading", { name: "Cost control overview" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Back to opportunities" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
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

test("project detail exposes nested sections and clearly nonfunctional later-phase placeholders", async ({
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

  const future = page.locator(".cost-control-future");
  for (const label of [
    "Budget",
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
      /budget|commitment|change-order|invoice|document|draw/i.test(call.path),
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
