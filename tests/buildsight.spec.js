import { expect, test } from "@playwright/test";

const STAGES = [
  ["find_land", "Find Land"],
  ["analyze_with_ai", "Analyze with AI"],
  ["acquire_land", "Acquire Land"],
  ["finance_project", "Finance Project"],
  ["develop_infrastructure", "Develop Infrastructure"],
  ["build_homes", "Build Homes"],
  ["sell_or_rent", "Sell or Rent"],
  ["manage_assets", "Manage Assets"],
  ["reinvest_profits", "Reinvest Profits"],
];

const APPROVAL_GATES = new Set([2, 3, 4, 6, 9]);
const NOW = "2026-07-26T20:00:00Z";
const LATER = "2026-07-26T21:00:00Z";

const USERS = {
  owner: {
    id: "user-owner",
    email: "owner@example.com",
    first_name: "Avery",
    last_name: "Owner",
    email_verified: true,
  },
  team_member: {
    id: "user-team",
    email: "analyst@example.com",
    first_name: "Taylor",
    last_name: "Analyst",
    email_verified: true,
  },
  viewer: {
    id: "user-viewer",
    email: "viewer@example.com",
    first_name: "Reese",
    last_name: "Viewer",
    email_verified: true,
  },
};

const DEFAULT_ORGANIZATION = {
  id: "org-one",
  name: "Example Development",
  slug: "example-development",
};

function approvalSummary(state, overrides = {}) {
  if (state === "editing" || state === "not_required") return null;
  const requesterEmail =
    overrides.requested_by_email ?? USERS.owner.email;
  const decided =
    state === "approved" || state === "rejected";
  return {
    id: overrides.id ?? `approval-${state}`,
    status: state,
    approval_state: state,
    requested_by_email: requesterEmail,
    requested_at: overrides.requested_at ?? NOW,
    decided_by_email: decided
      ? (overrides.decided_by_email ?? USERS.owner.email)
      : null,
    decided_at: decided ? (overrides.decided_at ?? LATER) : null,
    comment:
      overrides.comment ??
      (state === "rejected" ? "Revise the diligence record." : ""),
    // The backend intentionally leaves this false while a decision is pending.
    is_self_approval: overrides.is_self_approval ?? false,
    self_approval_confirmed:
      overrides.self_approval_confirmed ?? false,
    stale_at: state === "stale" ? (overrides.stale_at ?? LATER) : null,
    stale_reason:
      overrides.stale_reason ??
      (state === "stale"
        ? "Parcel details changed after the approval submission."
        : ""),
  };
}

function makeStages(currentStage = 1, options = {}) {
  const completed = options.completed ?? false;
  const approvalStates = options.approvalStates ?? {};
  const approvalOverrides = options.approvalOverrides ?? {};

  return STAGES.map(([key, name], index) => {
    const sequence = index + 1;
    const workflowStatus = completed
      ? "completed"
      : sequence < currentStage
        ? "completed"
        : sequence === currentStage
          ? "current"
          : "locked";
    const requiresApproval = APPROVAL_GATES.has(sequence);
    const inferredApprovalState = requiresApproval
      ? workflowStatus === "completed"
        ? "approved"
        : "editing"
      : "not_required";
    const approvalState =
      approvalStates[sequence] ?? inferredApprovalState;

    return {
      id: `stage-${sequence}`,
      sequence,
      key,
      name,
      status: workflowStatus,
      data: {},
      requires_approval: requiresApproval,
      approval_state: approvalState,
      approval: approvalSummary(
        approvalState,
        approvalOverrides[sequence],
      ),
      allowed_actions: [],
      reached_at: workflowStatus === "locked" ? null : NOW,
      completed_at: workflowStatus === "completed" ? LATER : null,
      updated_at: LATER,
    };
  });
}

function makeOpportunity(overrides = {}) {
  const currentStage = overrides.current_stage ?? 1;
  const status = overrides.status ?? "active";
  return {
    id: overrides.id ?? "opportunity-one",
    name: overrides.name ?? "Watson Street Assemblage",
    description:
      overrides.description ?? "Infill development opportunity",
    status,
    current_stage: currentStage,
    parcel: {
      id: `parcel-${overrides.id ?? "one"}`,
      address_line1: "120 Watson Street",
      address_line2: "",
      city: "Rock Hill",
      state: "SC",
      postal_code: "29730",
      county: "York",
      parcel_number: "RH-120-44",
      country: "US",
      lot_size_acres: "2.4000",
      asking_price: "420000.00",
      latitude: "34.924900",
      longitude: "-81.025100",
      zoning_code: "MF-15",
      notes: "Confirm utility capacity during diligence.",
      ...overrides.parcel,
    },
    stages:
      overrides.stages ??
      makeStages(currentStage, {
        completed: status === "completed",
        approvalStates: overrides.approval_states,
        approvalOverrides: overrides.approval_overrides,
      }),
    created_by_email: USERS.owner.email,
    created_at: NOW,
    updated_at: LATER,
  };
}

function allowedActions(state, opportunity, stage) {
  if (
    state.role === "viewer" ||
    opportunity.status !== "active" ||
    stage.status !== "current"
  ) {
    return [];
  }

  if (!stage.requires_approval) return ["edit", "advance"];

  switch (stage.approval_state) {
    case "editing":
    case "rejected":
    case "stale":
      return ["edit", "submit"];
    case "requested":
      return state.role === "owner" ? ["approve", "reject"] : [];
    case "approved":
      return ["edit", "advance"];
    default:
      return [];
  }
}

function serializeOpportunity(state, opportunity) {
  return {
    ...opportunity,
    parcel: { ...opportunity.parcel },
    stages: opportunity.stages.map((stage) => ({
      ...stage,
      approval: stage.approval ? { ...stage.approval } : null,
      allowed_actions: allowedActions(state, opportunity, stage),
    })),
  };
}

function sessionPayload(state) {
  if (!state.authenticated) return { authenticated: false };
  return {
    authenticated: true,
    user: state.user,
    organization: state.organization,
    membership: state.organization
      ? {
          id: "membership-one",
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

function parseBody(request) {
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

async function installApiMock(page, options = {}) {
  const role = options.role ?? "owner";
  const state = {
    authenticated: options.authenticated ?? true,
    user: options.user ?? USERS[role] ?? USERS.owner,
    organization:
      options.organization === undefined
        ? DEFAULT_ORGANIZATION
        : options.organization,
    role,
    opportunities: (options.opportunities ?? []).map((item) =>
      makeOpportunity(item),
    ),
    calls: [],
  };

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();
    const body = parseBody(request);
    state.calls.push({ method, path, body });

    if (path === "/api/auth/csrf/" && method === "GET") {
      return fulfillJson(route, { csrfToken: "step-two-csrf" });
    }
    if (path === "/api/auth/session/" && method === "GET") {
      return fulfillJson(route, sessionPayload(state));
    }
    if (path === "/api/auth/register/" && method === "POST") {
      return fulfillJson(
        route,
        {
          detail: "Account created. Check your email to verify it.",
          email: body.email,
        },
        201,
      );
    }
    if (path === "/api/auth/login/" && method === "POST") {
      state.authenticated = true;
      return fulfillJson(route, sessionPayload(state));
    }
    if (path === "/api/auth/logout/" && method === "POST") {
      state.authenticated = false;
      return fulfillJson(route, { detail: "Logged out." });
    }
    if (
      [
        "/api/auth/verify-email/",
        "/api/auth/resend-verification/",
        "/api/auth/forgot-password/",
        "/api/auth/reset-password/",
      ].includes(path) &&
      method === "POST"
    ) {
      return fulfillJson(route, { detail: "Request completed." });
    }
    if (path === "/api/organizations/" && method === "GET") {
      return state.organization
        ? fulfillJson(route, state.organization)
        : fulfillJson(route, { detail: "No workspace." }, 404);
    }
    if (path === "/api/organizations/" && method === "POST") {
      state.organization = {
        id: "org-created",
        name: body.name,
        slug: "created-workspace",
      };
      state.role = "owner";
      state.user = USERS.owner;
      return fulfillJson(route, state.organization, 201);
    }
    if (path === "/api/opportunities/" && method === "GET") {
      return fulfillJson(
        route,
        state.opportunities.map((item) =>
          serializeOpportunity(state, item),
        ),
      );
    }
    if (path === "/api/opportunities/" && method === "POST") {
      const opportunity = makeOpportunity({
        id: `opportunity-${state.opportunities.length + 1}`,
        name: body.name,
        description: body.description,
        parcel: body.parcel,
      });
      state.opportunities.unshift(opportunity);
      return fulfillJson(
        route,
        serializeOpportunity(state, opportunity),
        201,
      );
    }

    const approvalMatch = path.match(
      /^\/api\/opportunities\/([^/]+)\/stages\/(\d+)\/approval\/(submit|approve|reject)\/$/,
    );
    if (approvalMatch && method === "POST") {
      const [, opportunityId, sequenceValue, action] = approvalMatch;
      const opportunity = state.opportunities.find(
        (item) => item.id === opportunityId,
      );
      const sequence = Number(sequenceValue);
      const stage = opportunity?.stages[sequence - 1];
      if (!opportunity || !stage) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (
        opportunity.current_stage !== sequence ||
        stage.status !== "current"
      ) {
        return fulfillJson(
          route,
          { detail: "Only the current stage may be reviewed." },
          409,
        );
      }
      const permitted = allowedActions(state, opportunity, stage);
      if (!permitted.includes(action)) {
        return fulfillJson(
          route,
          { detail: "This approval action is not allowed." },
          403,
        );
      }

      if (action === "submit") {
        stage.approval_state = "requested";
        stage.approval = {
          id: `approval-${sequence}`,
          status: "requested",
          approval_state: "requested",
          requested_by_email: state.user.email,
          requested_at: LATER,
          decided_by_email: null,
          decided_at: null,
          comment: "",
          // Mirrors the backend before a decision is recorded.
          is_self_approval: false,
          self_approval_confirmed: false,
          stale_at: null,
          stale_reason: "",
        };
      }

      if (action === "approve") {
        const selfApproval =
          stage.approval?.requested_by_email === state.user.email;
        if (selfApproval && body.confirm_self_approval !== true) {
          return fulfillJson(
            route,
            {
              confirm_self_approval: [
                "Confirm that you are approving your own submission.",
              ],
            },
            400,
          );
        }
        stage.approval_state = "approved";
        stage.approval = {
          ...stage.approval,
          status: "approved",
          approval_state: "approved",
          decided_by_email: state.user.email,
          decided_at: LATER,
          comment: body.comment ?? "",
          is_self_approval: selfApproval,
          self_approval_confirmed: selfApproval
            ? body.confirm_self_approval === true
            : false,
        };
      }

      if (action === "reject") {
        if (!String(body.comment || "").trim()) {
          return fulfillJson(
            route,
            { comment: ["A rejection comment is required."] },
            400,
          );
        }
        stage.approval_state = "rejected";
        stage.approval = {
          ...stage.approval,
          status: "rejected",
          approval_state: "rejected",
          decided_by_email: state.user.email,
          decided_at: LATER,
          comment: body.comment.trim(),
          is_self_approval:
            stage.approval?.requested_by_email === state.user.email,
          self_approval_confirmed: false,
        };
      }

      opportunity.updated_at = LATER;
      return fulfillJson(
        route,
        serializeOpportunity(state, opportunity),
      );
    }

    const advanceMatch = path.match(
      /^\/api\/opportunities\/([^/]+)\/advance\/$/,
    );
    if (advanceMatch && method === "POST") {
      const opportunity = state.opportunities.find(
        (item) => item.id === advanceMatch[1],
      );
      if (!opportunity) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      const stage = opportunity.stages[opportunity.current_stage - 1];
      if (
        body.from_stage !== opportunity.current_stage ||
        !allowedActions(state, opportunity, stage).includes("advance")
      ) {
        return fulfillJson(
          route,
          { detail: "Approval is required before advancement." },
          403,
        );
      }
      stage.status = "completed";
      stage.completed_at = LATER;
      if (body.from_stage < 9) {
        opportunity.current_stage += 1;
        const next = opportunity.stages[opportunity.current_stage - 1];
        next.status = "current";
        next.reached_at = LATER;
      } else {
        opportunity.status = "completed";
      }
      opportunity.updated_at = LATER;
      return fulfillJson(
        route,
        serializeOpportunity(state, opportunity),
      );
    }

    const stagesMatch = path.match(
      /^\/api\/opportunities\/([^/]+)\/stages\/$/,
    );
    if (stagesMatch && method === "GET") {
      const opportunity = state.opportunities.find(
        (item) => item.id === stagesMatch[1],
      );
      return opportunity
        ? fulfillJson(
            route,
            serializeOpportunity(state, opportunity).stages,
          )
        : fulfillJson(route, { detail: "Not found." }, 404);
    }

    const detailMatch = path.match(/^\/api\/opportunities\/([^/]+)\/$/);
    if (detailMatch) {
      const opportunity = state.opportunities.find(
        (item) => item.id === detailMatch[1],
      );
      if (!opportunity) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (method === "GET") {
        return fulfillJson(
          route,
          serializeOpportunity(state, opportunity),
        );
      }
      if (method === "PATCH") {
        opportunity.name = body.name ?? opportunity.name;
        opportunity.description =
          body.description ?? opportunity.description;
        opportunity.parcel = {
          ...opportunity.parcel,
          ...(body.parcel ?? {}),
        };
        const current =
          opportunity.stages[opportunity.current_stage - 1];
        if (
          current.requires_approval &&
          ["approved", "requested"].includes(current.approval_state)
        ) {
          current.approval_state = "stale";
          current.approval = {
            ...(current.approval || {}),
            approval_state: "stale",
            stale_at: LATER,
            stale_reason:
              "Parcel details changed after the approval submission.",
          };
        }
        opportunity.updated_at = LATER;
        return fulfillJson(
          route,
          serializeOpportunity(state, opportunity),
        );
      }
      if (method === "DELETE") {
        opportunity.status = "archived";
        return route.fulfill({ status: 204 });
      }
    }

    return fulfillJson(
      route,
      { detail: `Unhandled test route: ${method} ${path}` },
      501,
    );
  });

  return state;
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
  const body = await page.locator("body").innerText();
  expect(body).not.toMatch(
    /\b(?:NaN|undefined|Infinity)\b|\[object Object\]/,
  );
}

async function openOnlyOpportunity(page) {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Open" }).click();
}

async function reloadOnlyOpportunity(page) {
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Open" }).click();
}

async function expectStageAccess(page, currentSequence) {
  for (let sequence = 1; sequence <= STAGES.length; sequence += 1) {
    const stageButton = page.getByRole("button", {
      name: new RegExp(`^${sequence}\\.`),
    });
    if (sequence <= currentSequence) {
      await expect(stageButton).toBeEnabled();
    } else {
      await expect(stageButton).toBeDisabled();
    }
  }
}

function approvalCalls(state, action) {
  return state.calls.filter((call) =>
    call.path.endsWith(`/approval/${action}/`),
  );
}

function advanceCalls(state) {
  return state.calls.filter((call) => call.path.endsWith("/advance/"));
}

test("registration, verification, and password recovery remain available", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    authenticated: false,
    organization: null,
    opportunities: [],
  });

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await expect(page.locator(".auth-stage-line span")).toHaveCount(9);

  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("First name").fill("Avery");
  await page.getByLabel("Last name").fill("Owner");
  await page.getByLabel("Work email").fill(USERS.owner.email);
  await page.locator("#input-password").fill("StrongPassphrase!2026");
  await page
    .getByLabel("Confirm password")
    .fill("StrongPassphrase!2026");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByRole("heading", { name: "Check your email" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Use a different account" }).click();
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByLabel("Work email").fill(USERS.owner.email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(
    page.getByRole("heading", { name: "Check your inbox" }),
  ).toBeVisible();

  await page.goto("/reset-password?token=reset-token");
  await page
    .locator("#input-new-password")
    .fill("AnotherPassphrase!2026");
  await page
    .locator("#input-confirm-new-password")
    .fill("AnotherPassphrase!2026");
  await page.getByRole("button", { name: "Update password" }).click();
  await expect(
    page.getByRole("heading", { name: "Password updated" }),
  ).toBeVisible();

  await page.goto("/verify-email?token=verification-token");
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(
    page.getByRole("heading", { name: "Email verified" }),
  ).toBeVisible();
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("owner onboarding and ungated stage one retain direct advancement", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    authenticated: true,
    organization: null,
    opportunities: [],
  });

  await page.goto("/");
  await page.getByLabel("Company name").fill("Crescent Development");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await page.getByRole("button", { name: "New opportunity" }).click();
  await page.getByLabel("Opportunity name").fill("Watson Street Assemblage");
  await page.getByLabel("Description").fill("Two-parcel infill.");
  await page.getByLabel("Address line 1").fill("120 Watson Street");
  await page.getByLabel("City").fill("Rock Hill");
  await page.getByLabel("State").fill("sc");
  await page.getByLabel("Postal code").fill("29730");
  await page.getByLabel("County").fill("York");
  await page.getByLabel("Parcel number").fill("RH-120-44");
  await page.getByLabel("Zoning code").fill("MF-15");
  await page.getByLabel("Lot size").fill("2.4");
  await page.getByLabel("Asking price").fill("420000");
  await page.getByRole("button", { name: "Create opportunity" }).click();

  await expect(page.locator(".topbar-title")).toHaveText("Find Land");
  await expect(page.getByTestId("approval-panel")).toHaveCount(0);
  await page.getByRole("button", { name: "Edit parcel" }).first().click();
  await page.getByLabel("Asking price").fill("425000");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("$425,000")).toBeVisible();

  await page
    .getByRole("button", { name: "Continue to Analyze with AI" })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText("Analyze with AI");
  await expect(page.getByTestId("approval-status")).toHaveText("Editing");
  await expect(
    page.getByRole("button", { name: /3\. Acquire Land/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(1);
  expect(approvalCalls(state, "submit")).toHaveLength(0);

  const requiredSequences = state.opportunities[0].stages
    .filter((stage) => stage.requires_approval)
    .map((stage) => stage.sequence);
  expect(requiredSequences).toEqual([2, 3, 4, 6, 9]);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("owner self-submits, explicitly confirms approval, then advances separately", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
  });
  await openOnlyOpportunity(page);

  await page
    .getByRole("button", {
      name: "Submit Analyze with AI for approval",
    })
    .click();
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Approval requested",
  );
  await expect(
    page.getByRole("button", { name: /^2\. Analyze with AI/ }),
  ).toHaveAccessibleName(
    "2. Analyze with AI, review status Approval requested",
  );
  await expectStageAccess(page, 2);
  await expect(
    page.getByRole("button", { name: /3\. Acquire Land/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(0);

  await reloadOnlyOpportunity(page);
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Approval requested",
  );
  const approveTrigger = page.getByRole("button", {
    name: "Approve Analyze with AI",
  });
  await expect(approveTrigger).toHaveAccessibleName(
    "Approve Analyze with AI",
  );
  await approveTrigger.click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Analyze with AI",
  });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel(/decision comment/i)).toBeFocused();
  const confirm = dialog.getByRole("button", { name: "Confirm approval" });
  await expect(confirm).toBeDisabled();
  await dialog
    .getByRole("checkbox", {
      name: "I understand I am approving my own submission.",
    })
    .check();
  await dialog
    .getByLabel(/decision comment/i)
    .fill("Reviewed current feasibility inputs.");
  await expect(confirm).toBeEnabled();
  await confirm.click();

  await expect(page.getByTestId("approval-status")).toHaveText("Approved");
  await expect(page.getByText("Reviewed current feasibility inputs.")).toBeVisible();
  await reloadOnlyOpportunity(page);
  await expect(page.getByTestId("approval-status")).toHaveText("Approved");
  await expect(page.getByText("Reviewed current feasibility inputs.")).toBeVisible();
  await expectStageAccess(page, 2);
  await expect(
    page.getByRole("button", { name: /3\. Acquire Land/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(0);
  expect(approvalCalls(state, "approve")[0].body).toMatchObject({
    comment: "Reviewed current feasibility inputs.",
    confirm_self_approval: true,
  });

  await page
    .getByRole("button", {
      name: "Save progress and continue to Acquire Land",
    })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText("Acquire Land");
  expect(advanceCalls(state)).toHaveLength(1);
  expect(advanceCalls(state)[0].body.from_stage).toBe(2);
  await reloadOnlyOpportunity(page);
  await expect(page.locator(".topbar-title")).toHaveText("Acquire Land");
  await expectStageAccess(page, 3);
});

test("team member submits but never receives decision or bypass controls", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "team_member",
    opportunities: [
      { current_stage: 3, approval_states: { 3: "editing" } },
    ],
  });
  await openOnlyOpportunity(page);
  await expect(page.getByText("Team Member", { exact: true })).toBeVisible();

  await page
    .getByRole("button", {
      name: "Submit Acquire Land for approval",
    })
    .click();
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Approval requested",
  );
  await expect(
    page.getByText(
      "This stage is waiting for an Organization Owner to review it.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Approve Acquire Land" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Reject Acquire Land" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: /Save progress and continue/ }),
  ).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Edit parcel" })).toHaveCount(
    0,
  );
  expect(approvalCalls(state, "submit")).toHaveLength(1);
  expect(approvalCalls(state, "approve")).toHaveLength(0);
  expect(approvalCalls(state, "reject")).toHaveLength(0);
  expect(advanceCalls(state)).toHaveLength(0);
});

test("viewer sees requested approval but remains read-only", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [
      {
        current_stage: 3,
        approval_states: { 3: "requested" },
        approval_overrides: {
          3: { requested_by_email: USERS.team_member.email },
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByText("READ-ONLY VIEWER")).toBeVisible();
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Approval requested",
  );
  await expect(page.getByRole("button", { name: "Edit parcel" })).toHaveCount(
    0,
  );
  await expect(
    page.getByRole("button", { name: /Submit .* for approval/ }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: /^(Approve|Reject) / }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: /1\. Find Land/ }).click();
  await expect(page.locator(".topbar-title")).toHaveText("Find Land");
  await expect(
    page.getByRole("button", { name: /4\. Finance Project/ }),
  ).toBeDisabled();
  expect(state.calls.filter((call) => call.method !== "GET")).toHaveLength(0);
});

test("owner rejection requires a comment, never advances, and can be resubmitted", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      {
        current_stage: 4,
        approval_states: { 4: "requested" },
        approval_overrides: {
          4: { requested_by_email: USERS.team_member.email },
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  await page
    .getByRole("button", { name: "Reject Finance Project" })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Reject Finance Project",
  });
  const confirm = dialog.getByRole("button", { name: "Confirm rejection" });
  await expect(confirm).toBeDisabled();
  await dialog
    .getByLabel("Rejection comment")
    .fill("Attach the updated lender term comparison.");
  await expect(confirm).toBeEnabled();
  await confirm.click();

  await expect(page.getByTestId("approval-status")).toHaveText(
    "Changes requested",
  );
  await expect(
    page.getByText("Attach the updated lender term comparison."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /5\. Develop Infrastructure/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(0);

  await reloadOnlyOpportunity(page);
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Changes requested",
  );
  await expect(
    page.getByText("Attach the updated lender term comparison."),
  ).toBeVisible();
  await page
    .getByRole("button", {
      name: "Resubmit Finance Project for approval",
    })
    .click();
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Approval requested",
  );
  expect(approvalCalls(state, "reject")[0].body.comment).toBe(
    "Attach the updated lender term comparison.",
  );
  expect(approvalCalls(state, "submit")).toHaveLength(1);
  expect(advanceCalls(state)).toHaveLength(0);
});

test("material edit after approval makes the stage stale and removes advance", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      {
        current_stage: 6,
        approval_states: { 6: "approved" },
        approval_overrides: {
          6: {
            requested_by_email: USERS.team_member.email,
            decided_by_email: USERS.owner.email,
          },
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("approval-status")).toHaveText("Approved");
  await expect(
    page.getByRole("button", {
      name: "Save progress and continue to Sell or Rent",
    }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Edit parcel" }).click();
  await page.getByLabel("Asking price").fill("430000");
  await page.getByRole("button", { name: "Save changes" }).click();

  await expect(page.getByTestId("approval-status")).toHaveText(
    "Submission stale",
  );
  await expect(
    page.getByText("Parcel details changed after the approval submission."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Save progress and continue to Sell or Rent",
    }),
  ).toHaveCount(0);
  expect(advanceCalls(state)).toHaveLength(0);

  await reloadOnlyOpportunity(page);
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Submission stale",
  );
  await page
    .getByRole("button", {
      name: "Resubmit Build Homes for approval",
    })
    .click();
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Approval requested",
  );
  expect(approvalCalls(state, "submit")).toHaveLength(1);
  expect(advanceCalls(state)).toHaveLength(0);
});

test("stale decision conflicts close the dialog and refresh the current state", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      {
        current_stage: 2,
        approval_states: { 2: "requested" },
        approval_overrides: {
          2: { requested_by_email: USERS.team_member.email },
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  const approveTrigger = page.getByRole("button", {
    name: "Approve Analyze with AI",
  });
  await approveTrigger.click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Analyze with AI",
  });
  await expect(dialog).toBeVisible();
  await expect(page.locator(".workspace")).toHaveAttribute("inert", "");
  const conflictConfirm = dialog.getByRole("button", {
    name: "Confirm approval",
  });
  const closeButton = dialog.getByRole("button", {
    name: "Close review dialog",
  });
  await conflictConfirm.focus();
  await page.keyboard.press("Tab");
  await expect(closeButton).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(conflictConfirm).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(approveTrigger).toBeFocused();
  await expect(page.locator(".workspace")).not.toHaveAttribute("inert", "");
  await approveTrigger.click();
  await expect(dialog).toBeVisible();

  await page.route(
    "**/api/opportunities/opportunity-one/stages/2/approval/approve/",
    async (route) => {
      const stage = state.opportunities[0].stages[1];
      stage.approval_state = "stale";
      stage.approval = {
        ...stage.approval,
        approval_state: "stale",
        stale_at: LATER,
        stale_reason: "Parcel data changed in another session.",
      };
      await fulfillJson(
        route,
        {
          code: "approval_stale",
          detail: "Material data changed. Submit a new approval request.",
        },
        409,
      );
    },
    { times: 1 },
  );

  await dialog.getByRole("button", { name: "Confirm approval" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Submission stale",
  );
  await expect(
    page.getByText("Parcel data changed in another session."),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Resubmit Analyze with AI for approval",
    }),
  ).toBeVisible();
  await expect(
    page.getByText("Material data changed. Submit a new approval request."),
  ).toBeVisible();
});

test("ungated stage five advances directly without an approval request", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 5 }],
  });
  await openOnlyOpportunity(page);

  await expect(page.locator(".topbar-title")).toHaveText(
    "Develop Infrastructure",
  );
  await expect(page.getByTestId("approval-panel")).toHaveCount(0);
  await expect(
    page.getByText("This ungated stage retains direct, explicit advancement."),
  ).toBeVisible();
  await page
    .getByRole("button", {
      name: "Save progress and continue to Build Homes",
    })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText("Build Homes");
  await expect(page.getByTestId("approval-status")).toHaveText("Editing");
  expect(advanceCalls(state)).toHaveLength(1);
  expect(approvalCalls(state, "submit")).toHaveLength(0);
});

test("stage nine requires approval before separate workflow completion", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 9, approval_states: { 9: "editing" } },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByRole("button", { name: "Complete the nine-stage workflow" }),
  ).toHaveCount(0);
  await page
    .getByRole("button", {
      name: "Submit Reinvest Profits for approval",
    })
    .click();
  await page
    .getByRole("button", { name: "Approve Reinvest Profits" })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Reinvest Profits",
  });
  await dialog
    .getByRole("checkbox", {
      name: "I understand I am approving my own submission.",
    })
    .check();
  await dialog.getByRole("button", { name: "Confirm approval" }).click();

  await expect(page.getByTestId("approval-status")).toHaveText("Approved");
  await expect(
    page.getByRole("button", { name: "Complete the nine-stage workflow" }),
  ).toBeVisible();
  expect(state.opportunities[0].status).toBe("active");
  expect(advanceCalls(state)).toHaveLength(0);

  await page
    .getByRole("button", { name: "Complete the nine-stage workflow" })
    .click();
  await expect(
    page.getByText("All nine workflow stages are reached"),
  ).toBeVisible();
  expect(state.opportunities[0].status).toBe("completed");
  expect(advanceCalls(state)[0].body.from_stage).toBe(9);
});

test("approval controls remain usable on mobile and tablet without browser errors", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      {
        current_stage: 2,
        approval_states: { 2: "requested" },
        approval_overrides: {
          2: { requested_by_email: USERS.team_member.email },
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("approval-panel")).toBeVisible();
  await page
    .getByRole("button", { name: "Approve Analyze with AI" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Approve Analyze with AI" }),
  ).toBeVisible();
  let dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewport + 1);

  await page
    .getByRole("button", { name: "Close review dialog" })
    .click();
  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(page.getByTestId("approval-panel")).toBeVisible();
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewport + 1);

  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});
