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

const DEFAULT_USER = {
  id: "user-owner",
  email: "owner@example.com",
  first_name: "Avery",
  last_name: "Owner",
  email_verified: true,
};

const DEFAULT_ORGANIZATION = {
  id: "org-one",
  name: "Example Development",
  slug: "example-development",
};

function makeStages(currentStage = 1, completed = false) {
  return STAGES.map(([key, name], index) => {
    const sequence = index + 1;
    const status = completed
      ? "completed"
      : sequence < currentStage
        ? "completed"
        : sequence === currentStage
          ? "current"
          : "locked";
    return {
      id: `stage-${sequence}`,
      sequence,
      key,
      name,
      status,
      data: {},
      reached_at: status === "locked" ? null : "2026-07-26T20:00:00Z",
      completed_at:
        status === "completed" ? "2026-07-26T20:05:00Z" : null,
      updated_at: "2026-07-26T20:05:00Z",
    };
  });
}

function makeOpportunity(overrides = {}) {
  const currentStage = overrides.current_stage ?? 1;
  const status = overrides.status ?? "active";
  return {
    id: overrides.id ?? "opportunity-one",
    name: overrides.name ?? "Watson Street Assemblage",
    description: overrides.description ?? "Infill development opportunity",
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
      makeStages(currentStage, status === "completed"),
    created_by_email: DEFAULT_USER.email,
    created_at: "2026-07-26T20:00:00Z",
    updated_at: "2026-07-26T20:05:00Z",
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
  const state = {
    authenticated: options.authenticated ?? true,
    user: options.user ?? DEFAULT_USER,
    organization:
      options.organization === undefined
        ? DEFAULT_ORGANIZATION
        : options.organization,
    role: options.role ?? "owner",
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
      return fulfillJson(route, { csrfToken: "phase-one-csrf" });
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
      return fulfillJson(route, state.organization, 201);
    }
    if (path === "/api/opportunities/" && method === "GET") {
      return fulfillJson(route, state.opportunities);
    }
    if (path === "/api/opportunities/" && method === "POST") {
      const opportunity = makeOpportunity({
        id: `opportunity-${state.opportunities.length + 1}`,
        name: body.name,
        description: body.description,
        parcel: body.parcel,
      });
      state.opportunities.unshift(opportunity);
      return fulfillJson(route, opportunity, 201);
    }

    const stagesMatch = path.match(
      /^\/api\/opportunities\/([^/]+)\/stages\/$/,
    );
    if (stagesMatch && method === "GET") {
      const opportunity = state.opportunities.find(
        (item) => item.id === stagesMatch[1],
      );
      return opportunity
        ? fulfillJson(route, opportunity.stages)
        : fulfillJson(route, { detail: "Not found." }, 404);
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
      if (body.from_stage !== opportunity.current_stage) {
        return fulfillJson(
          route,
          { from_stage: ["Only the current stage can advance."] },
          400,
        );
      }
      opportunity.stages[body.from_stage - 1].status = "completed";
      opportunity.stages[body.from_stage - 1].completed_at =
        "2026-07-26T21:00:00Z";
      if (body.from_stage < 9) {
        opportunity.current_stage += 1;
        opportunity.stages[opportunity.current_stage - 1].status = "current";
        opportunity.stages[opportunity.current_stage - 1].reached_at =
          "2026-07-26T21:00:00Z";
      } else {
        opportunity.status = "completed";
      }
      opportunity.updated_at = "2026-07-26T21:00:00Z";
      return fulfillJson(route, opportunity);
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
        return fulfillJson(route, opportunity);
      }
      if (method === "PATCH") {
        opportunity.name = body.name ?? opportunity.name;
        opportunity.description =
          body.description ?? opportunity.description;
        opportunity.parcel = {
          ...opportunity.parcel,
          ...(body.parcel ?? {}),
        };
        opportunity.updated_at = "2026-07-26T21:05:00Z";
        return fulfillJson(route, opportunity);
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
  expect(body).not.toMatch(/\b(?:NaN|undefined|Infinity)\b|\[object Object\]/);
}

test("registration, email verification, and password recovery screens work", async ({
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
  await page.getByLabel("Work email").fill("owner@example.com");
  await page.locator("#input-password").fill("StrongPassphrase!2026");
  await page
    .getByLabel("Confirm password")
    .fill("StrongPassphrase!2026");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByRole("heading", { name: "Check your email" }),
  ).toBeVisible();
  await expect(page.getByText("owner@example.com")).toBeVisible();

  await page.getByRole("button", { name: "Use a different account" }).click();
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByLabel("Work email").fill("owner@example.com");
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
  await page.getByRole("button", { name: "Return to sign in" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();

  await page.goto("/verify-email?token=verification-token");
  await page.getByRole("button", { name: "Verify email" }).click();
  await expect(
    page.getByRole("heading", { name: "Email verified" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Continue to BuildSight" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();

  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("owner onboards, creates and edits a parcel, and persists stage progress", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    authenticated: true,
    organization: null,
    opportunities: [],
  });

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Create your company workspace" }),
  ).toBeVisible();
  await page.getByLabel("Company name").fill("Crescent Development");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "New opportunity" }).click();
  await page.getByLabel("Opportunity name").fill("Watson Street Assemblage");
  await page
    .getByLabel("Description")
    .fill("Two-parcel infill development opportunity.");
  await page.getByLabel("Address line 1").fill("120 Watson Street");
  await page.getByLabel("City").fill("Rock Hill");
  await page.getByLabel("State").fill("sc");
  await expect(page.getByLabel("State")).toHaveValue("SC");
  await page.getByLabel("Postal code").fill("29730");
  await page.getByLabel("County").fill("York");
  await page.getByLabel("Parcel number").fill("RH-120-44");
  await page.getByLabel("Zoning code").fill("MF-15");
  await page.getByLabel("Lot size").fill("2.4");
  await page.getByLabel("Asking price").fill("420000");
  await page.getByLabel("Latitude").fill("34.9249");
  await page.getByLabel("Longitude").fill("-81.0251");
  await page
    .getByLabel("Parcel notes")
    .fill("Confirm utility capacity during diligence.");
  await page.getByRole("button", { name: "Create opportunity" }).click();

  await expect(page.locator(".topbar-title")).toHaveText("Find Land");
  await expect(page.getByText("120 Watson Street")).toBeVisible();
  await expect(page.getByText("$420,000")).toBeVisible();
  for (const [index, [, name]] of STAGES.entries()) {
    const button = page.getByRole("button", {
      name: new RegExp(`${index + 1}\\. ${name}`),
    });
    await expect(button).toBeVisible();
    if (index > 0) await expect(button).toBeDisabled();
  }

  await page.getByRole("button", { name: "Edit parcel" }).first().click();
  await page.getByLabel("Asking price").fill("425000");
  await page
    .getByLabel("Parcel notes")
    .fill("Updated diligence note for the saved parcel.");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("$425,000")).toBeVisible();
  expect(state.opportunities[0].parcel.asking_price).toBe(425000);

  await page
    .getByRole("button", { name: "Continue to Analyze with AI" })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText("Analyze with AI");
  await expect(
    page.getByRole("button", { name: /1\. Find Land/ }),
  ).toBeEnabled();
  await expect(
    page.getByRole("button", { name: /3\. Acquire Land/ }),
  ).toBeDisabled();

  await page.getByRole("button", { name: /1\. Find Land/ }).click();
  await expect(page.locator(".topbar-title")).toHaveText("Find Land");
  await page.getByRole("button", { name: "All opportunities" }).click();
  await expect(page.getByText("STAGE 2 OF 9")).toBeVisible();

  await page.reload();
  await expect(page.getByText("STAGE 2 OF 9")).toBeVisible();
  expect(state.opportunities[0].current_stage).toBe(2);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("viewer is read-only and can reopen reached stages but not future stages", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    authenticated: true,
    role: "viewer",
    opportunities: [{ current_stage: 3 }],
  });

  await page.goto("/");
  await expect(page.getByText("READ-ONLY VIEWER")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New opportunity" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.getByText("Read-only workspace").first()).toBeVisible();

  for (let index = 0; index < STAGES.length; index += 1) {
    const button = page.getByRole("button", {
      name: new RegExp(`${index + 1}\\. ${STAGES[index][1]}`),
    });
    if (index <= 2) {
      await expect(button).toBeEnabled();
    } else {
      await expect(button).toBeDisabled();
    }
  }

  await page.getByRole("button", { name: /1\. Find Land/ }).click();
  await expect(page.locator(".topbar-title")).toHaveText("Find Land");
  await page.getByRole("button", { name: /3\. Acquire Land/ }).click();
  await expect(page.locator(".topbar-title")).toHaveText("Acquire Land");
  await expect(page.getByRole("button", { name: "Edit parcel" })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: /Save progress and continue/ }),
  ).toHaveCount(0);

  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("owner can complete stage nine without reopening an invalid transition", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    authenticated: true,
    opportunities: [{ current_stage: 9 }],
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.locator(".topbar-title")).toHaveText("Reinvest Profits");
  await page
    .getByRole("button", { name: "Complete the nine-stage workflow" })
    .click();
  await expect(
    page.getByText("All nine workflow stages are reached"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Complete the nine-stage workflow" }),
  ).toHaveCount(0);
  expect(state.opportunities[0].status).toBe("completed");
  expect(
    state.calls.some(
      (call) =>
        call.path.endsWith("/advance/") && call.body.from_stage === 9,
    ),
  ).toBe(true);
});

test("mobile and tablet workspace layouts keep controls in view", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    authenticated: true,
    opportunities: [{ current_stage: 2 }],
  });

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.locator(".topbar-title")).toHaveText("Analyze with AI");
  await expect(
    page.getByRole("button", { name: /1\. Find Land/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /2\. Analyze with AI/ }),
  ).toBeVisible();
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(dimensions.viewport + 1);

  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(page.locator(".topbar-title")).toHaveText("Analyze with AI");
  const tabletDimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(tabletDimensions.documentWidth).toBeLessThanOrEqual(
    tabletDimensions.viewport + 1,
  );

  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});
