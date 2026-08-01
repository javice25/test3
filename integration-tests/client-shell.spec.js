import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { costControlCapabilities } from "../src/features/costControl/utils/capabilities.js";

const PROJECT_CODE = "INT-CS-PROJECT";
const BUDGET_NAME = "INT Client Shell Draft Budget";
const ASSIGNED_COST_CODE = "INT-CS-1000";
const FOREIGN_ENTITY_ID = "9d8c6518-1795-4e19-96b6-34c65d54d020";
const PRIMARY_ORG_SLUG = "int-client-shell-cost-control";
const LEGACY_ORG_SLUG = "int-client-shell-legacy";

const primaryOpaqueIds = {
  project: null,
  budget: null,
};

function integrationConfig() {
  const raw = process.env.BUILDSIGHT_INTEGRATION_SEED_JSON;
  if (!raw) {
    throw new Error(
      "BUILDSIGHT_INTEGRATION_SEED_JSON is required for real-stack tests.",
    );
  }
  const parsed = JSON.parse(raw);
  for (const name of [
    "owner",
    "viewer",
    "foreign_owner",
    "legacy_owner",
    "invitee",
    "legacy_invitee",
  ]) {
    if (!parsed[name]?.email) {
      throw new Error(`Missing integration identity: ${name}.`);
    }
  }
  return parsed;
}

const identities = integrationConfig();

async function login(page, identity) {
  await page.goto("/login");
  await page.getByLabel("Work email").fill(identity.email);
  await page.getByLabel("Password").fill(identity.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login(?:[/?#]|$)/);
}

async function logout(page) {
  await page.getByRole("button", { name: /sign out/i }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
}

async function openSeedBudget(page) {
  await page.getByRole("link", { name: "Projects", exact: true }).click();
  await page.getByRole("link", { name: PROJECT_CODE, exact: true }).click();
  await page.getByRole("link", { name: "Budgets", exact: true }).click();
  await page.getByRole("link", { name: BUDGET_NAME, exact: true }).click();
  await expect(page.getByRole("heading", { name: BUDGET_NAME })).toBeVisible();
}

async function browserJson(page, url, options = {}) {
  return page.evaluate(
    async ({ requestUrl, requestOptions }) => {
      const method = String(requestOptions.method || "GET").toUpperCase();
      const headers = {
        Accept: "application/json",
        ...(requestOptions.headers || {}),
      };
      if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
        const csrfCookie = document.cookie
          .split(";")
          .map((part) => part.trim())
          .find((part) => part.startsWith("csrftoken="));
        const csrfToken = csrfCookie
          ? decodeURIComponent(csrfCookie.slice("csrftoken=".length))
          : "";
        headers["Content-Type"] = "application/json";
        headers["X-CSRFToken"] = csrfToken;
      }
      const response = await fetch(requestUrl, {
        method,
        headers,
        credentials: "include",
        body:
          requestOptions.body === undefined
            ? undefined
            : JSON.stringify(requestOptions.body),
      });
      const contentType = response.headers.get("content-type") || "";
      const payload = contentType.includes("application/json")
        ? await response.json()
        : await response.text();
      return { status: response.status, payload };
    },
    { requestUrl: url, requestOptions: options },
  );
}

function rows(payload) {
  if (Array.isArray(payload)) return payload;
  return Array.isArray(payload?.results) ? payload.results : [];
}

function djangoPython() {
  if (process.env.BUILDSIGHT_INTEGRATION_PYTHON) {
    return process.env.BUILDSIGHT_INTEGRATION_PYTHON;
  }
  const windowsPython = path.resolve(".venv", "Scripts", "python.exe");
  if (existsSync(windowsPython)) return windowsPython;
  return path.resolve(".venv", "bin", "python");
}

function verifyPostgreSqlDecimal() {
  return execFileSync(
    djangoPython(),
    [
      path.resolve("backend", "manage.py"),
      "seed_client_shell_integration",
      "--verify-owner-budget-amount",
      "250000.00",
    ],
    {
      cwd: process.cwd(),
      env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
      encoding: "utf8",
      windowsHide: true,
    },
  ).trim();
}

test.describe.serial("BuildSight client shell against real Django and PostgreSQL", () => {
  test("owner edits a draft line, persists an exact Decimal, and remains tenant/product scoped", async ({
    page,
  }, testInfo) => {
    await login(page, identities.owner);
    await expect(page).toHaveURL(/\/cost-control(?:[/?#]|$)/);
    await expect(
      page.getByRole("link", { name: "Back to opportunities" }),
    ).toHaveCount(0);

    const session = await browserJson(page, "/api/auth/session/");
    expect(session.status).toBe(200);
    expect(session.payload).toMatchObject({
      authenticated: true,
      organization: { slug: PRIMARY_ORG_SLUG },
      membership: { role: "owner" },
      product_access: {
        mode: "COST_CONTROL",
        can_access_cost_control: true,
        can_access_legacy_opportunities: false,
        default_path: "/cost-control",
      },
    });
    const frontendCapabilities = costControlCapabilities(session.payload);
    expect(frontendCapabilities.canEditDraftBudgetLines).toBe(true);

    const projects = await browserJson(
      page,
      `/api/cost-control/projects/?search=${encodeURIComponent(PROJECT_CODE)}`,
    );
    expect(projects.status).toBe(200);
    const project = rows(projects.payload).find(
      (record) => record.code === PROJECT_CODE,
    );
    expect(project).toBeTruthy();
    primaryOpaqueIds.project = project.id;

    const budgets = await browserJson(
      page,
      `/api/cost-control/budgets/?project=${encodeURIComponent(project.id)}`,
    );
    expect(budgets.status).toBe(200);
    const budget = rows(budgets.payload).find(
      (record) => record.name === BUDGET_NAME,
    );
    expect(budget).toBeTruthy();
    expect(budget.status).toBe("draft");
    primaryOpaqueIds.budget = budget.id;

    const [assignments, costCodes, preexistingLines] = await Promise.all([
      browserJson(
        page,
        `/api/cost-control/project-cost-codes/?project=${encodeURIComponent(project.id)}&include_inactive=true`,
      ),
      browserJson(
        page,
        `/api/cost-control/cost-codes/?include_inactive=true&search=${encodeURIComponent(ASSIGNED_COST_CODE)}`,
      ),
      browserJson(
        page,
        `/api/cost-control/budget-lines/?budget=${encodeURIComponent(budget.id)}&include_inactive=true`,
      ),
    ]);
    expect(assignments.status).toBe(200);
    expect(costCodes.status).toBe(200);
    expect(preexistingLines.status).toBe(200);
    const assignedCostCode = rows(costCodes.payload).find(
      (record) => record.code === ASSIGNED_COST_CODE,
    );
    expect(assignedCostCode).toBeTruthy();
    expect(assignedCostCode.is_active).toBe(true);
    const assignment = rows(assignments.payload).find(
      (record) => String(record.cost_code) === String(assignedCostCode.id),
    );
    expect(assignment).toBeTruthy();
    expect(assignment.is_active).toBe(true);
    const preexistingLine = rows(preexistingLines.payload).find(
      (record) =>
        String(record.project_cost_code) === String(assignment.id),
    );
    expect(preexistingLine).toBeUndefined();

    await openSeedBudget(page);
    const originalInput = page.getByLabel(
      `Original budget for ${ASSIGNED_COST_CODE}`,
    );
    const notesInput = page.getByLabel(`Notes for ${ASSIGNED_COST_CODE}`);
    await expect(originalInput).toBeEditable();
    await expect(notesInput).toBeEditable();
    await originalInput.scrollIntoViewIfNeeded();
    const inputPresentation = await originalInput.evaluate((element) => {
      const style = window.getComputedStyle(element);
      const rect = element.getBoundingClientRect();
      const center = document.elementFromPoint(
        rect.left + rect.width / 2,
        rect.top + rect.height / 2,
      );
      return {
        disabled: element.disabled,
        read_only: element.readOnly,
        display: style.display,
        visibility: style.visibility,
        opacity: style.opacity,
        pointer_events: style.pointerEvents,
        width: rect.width,
        height: rect.height,
        receives_pointer_at_center:
          center === element || element.contains(center),
      };
    });
    expect(inputPresentation).toMatchObject({
      disabled: false,
      read_only: false,
      visibility: "visible",
      pointer_events: "auto",
      receives_pointer_at_center: true,
    });
    expect(inputPresentation.display).not.toBe("none");
    expect(Number(inputPresentation.opacity)).toBeGreaterThan(0);
    expect(inputPresentation.width).toBeGreaterThan(0);
    expect(inputPresentation.height).toBeGreaterThan(0);
    await originalInput.fill("250000.00");
    await notesInput.fill("Real-stack owner draft entry");
    await expect(page.getByText("Unsaved changes", { exact: true })).toBeVisible();

    const saveResponsePromise = page.waitForResponse((response) =>
      response.url().includes("/api/cost-control/budgets/") &&
      response.url().endsWith("/lines/bulk-upsert/") &&
      response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Save draft lines" }).click();
    const saveResponse = await saveResponsePromise;
    expect(saveResponse.status()).toBe(200);
    const requestPayload = saveResponse.request().postDataJSON();
    const saveResponsePayload = await saveResponse.json();
    expect(requestPayload.lines[0].original_amount).toBe("250000.00");
    await expect(page.getByText("Unsaved changes", { exact: true })).toHaveCount(0);

    await page.reload();
    await expect(
      page.getByLabel(`Original budget for ${ASSIGNED_COST_CODE}`),
    ).toHaveValue("250000.00");

    const summary = await browserJson(
      page,
      `/api/cost-control/budgets/${encodeURIComponent(budget.id)}/summary/`,
    );
    expect(summary.status).toBe(200);
    expect(summary.payload.totals.original_budget).toBe("250000.00");
    await expect(
      page.getByRole("definition").filter({ hasText: "$250,000.00" }).first(),
    ).toBeVisible();
    await testInfo.attach("owner-budget-reloaded.png", {
      body: await page.screenshot({ fullPage: true }),
      contentType: "image/png",
    });

    const decimalEvidence = verifyPostgreSqlDecimal();
    const parsedDecimalEvidence = JSON.parse(decimalEvidence);
    expect(parsedDecimalEvidence).toMatchObject({
      database_vendor: "postgresql",
      django_python_type: "Decimal",
      original_amount: "250000.00",
      verified: true,
    });

    await page.getByRole("link", { name: "Members", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Members" })).toBeVisible();
    await expect(
      page.getByRole("table", { name: "Pending invitations" }),
    ).toContainText(identities.invitee.email);

    const legacyDenied = await browserJson(page, "/api/opportunities/");
    expect(legacyDenied.status).toBe(403);
    expect(JSON.stringify(legacyDenied.payload)).toContain("product_access_denied");
    await page.goto("/opportunities");
    await expect(page).toHaveURL(/\/cost-control(?:[/?#]|$)/);
    await expect(
      page.getByRole("heading", { name: "Cost control overview" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Saved opportunities" }),
    ).toHaveCount(0);
    const legacyUiRedirectPath = new URL(page.url()).pathname;

    const foreignOpaqueId = await browserJson(
      page,
      `/api/cost-control/entities/${FOREIGN_ENTITY_ID}/`,
    );
    expect(foreignOpaqueId.status).toBe(404);

    await testInfo.attach("owner-real-stack-evidence.json", {
      body: JSON.stringify(
        {
          bulk_request: requestPayload,
          bulk_response: saveResponsePayload,
          decimal: parsedDecimalEvidence,
          session: {
            organization_slug: session.payload.organization.slug,
            membership_role: session.payload.membership.role,
            product_access: session.payload.product_access,
          },
          baseline: {
            budget_status: budget.status,
            assignment_is_active: assignment.is_active,
            cost_code_is_active: assignedCostCode.is_active,
            preexisting_budget_line: null,
          },
          frontend: {
            can_edit_draft_budget_lines:
              frontendCapabilities.canEditDraftBudgetLines,
            original_input_editable: true,
            original_input_presentation: inputPresentation,
          },
          summary_after_reload: {
            original_budget: summary.payload.totals.original_budget,
          },
          legacy_route_denial: legacyDenied,
          legacy_ui_redirect_path: legacyUiRedirectPath,
          foreign_opaque_id_status: foreignOpaqueId.status,
        },
        null,
        2,
      ),
      contentType: "application/json",
    });
    await logout(page);
    await page.goto("/cost-control");
    await expect(
      page.getByRole("heading", { name: "Sign in to your workspace" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Cost control overview" }),
    ).toHaveCount(0);
    const unauthenticatedApi = await browserJson(
      page,
      "/api/cost-control/entities/",
    );
    expect(unauthenticatedApi.status).toBe(403);
    await testInfo.attach("unauthenticated-cost-control-denial.json", {
      body: JSON.stringify(
        {
          denied_ui_path: new URL(page.url()).pathname,
          sign_in_rendered: true,
          api_status: unauthenticatedApi.status,
        },
        null,
        2,
      ),
      contentType: "application/json",
    });
  });

  test("viewer can read the saved draft but cannot edit or save lines", async ({
    page,
  }, testInfo) => {
    await login(page, identities.viewer);
    await expect(page).toHaveURL(/\/cost-control(?:[/?#]|$)/);
    await openSeedBudget(page);

    await expect(
      page.getByText("Read-only cost control", { exact: false }),
    ).toBeVisible();
    await expect(
      page.getByLabel(`Original budget for ${ASSIGNED_COST_CODE}`),
    ).toHaveCount(0);
    await expect(page.getByLabel(`Notes for ${ASSIGNED_COST_CODE}`)).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Save draft lines" }),
    ).toHaveCount(0);
    await expect(page.getByRole("table", { name: "Living budget" })).toContainText(
      "$250,000.00",
    );

    await testInfo.attach("viewer-read-only-budget.png", {
      body: await page.screenshot({ fullPage: true }),
      contentType: "image/png",
    });
    await logout(page);
  });

  test("a different cost-control organization receives 404 for primary opaque IDs", async ({
    page,
  }, testInfo) => {
    await login(page, identities.foreign_owner);
    await expect(page).toHaveURL(/\/cost-control(?:[/?#]|$)/);
    expect(primaryOpaqueIds.project).toBeTruthy();
    expect(primaryOpaqueIds.budget).toBeTruthy();

    const foreignProject = await browserJson(
      page,
      `/api/cost-control/projects/${encodeURIComponent(primaryOpaqueIds.project)}/`,
    );
    const foreignBudget = await browserJson(
      page,
      `/api/cost-control/budgets/${encodeURIComponent(primaryOpaqueIds.budget)}/`,
    );
    expect(foreignProject.status).toBe(404);
    expect(foreignBudget.status).toBe(404);

    await testInfo.attach("foreign-organization-opaque-id-evidence.json", {
      body: JSON.stringify(
        {
          primary_project_status: foreignProject.status,
          primary_budget_status: foreignBudget.status,
        },
        null,
        2,
      ),
      contentType: "application/json",
    });
    await logout(page);
  });

  test("invitation acceptance joins the intended cost-control organization", async ({
    page,
  }, testInfo) => {
    try {
      await page.goto(
        `/accept-invitation?token=${encodeURIComponent(identities.invitee.token)}`,
      );
    } catch {
      throw new Error(
        "Invitation navigation failed before the token could be sanitized.",
      );
    }
    const invitationRoute = await page.evaluate(
      () => `${window.location.pathname}${window.location.search}`,
    );
    if (invitationRoute !== "/accept-invitation") {
      throw new Error("Invitation route did not sanitize its process-only token.");
    }
    await expect(
      page.getByRole("heading", { name: "Join your BuildSight workspace" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Sign in to accept" }).click();
    await page.getByLabel("Work email").fill(identities.invitee.email);
    await page.getByLabel("Password").fill(identities.invitee.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(
      page.getByRole("heading", { name: "Accept your invitation" }),
    ).toBeVisible();
    const acceptanceResponsePromise = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/invitations/accept/") &&
        response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Accept invitation" }).click();
    const acceptanceResponse = await acceptanceResponsePromise;
    expect(acceptanceResponse.status()).toBe(200);
    await expect(page).toHaveURL(/\/cost-control(?:[/?#]|$)/);
    await expect(
      page.getByRole("heading", { name: "Cost control overview" }),
    ).toBeVisible();

    const session = await browserJson(page, "/api/auth/session/");
    expect(session.status).toBe(200);
    expect(session.payload.organization.slug).toBe(PRIMARY_ORG_SLUG);
    expect(session.payload.product_access).toMatchObject({
      mode: "COST_CONTROL",
      can_access_cost_control: true,
      can_access_legacy_opportunities: false,
      default_path: "/cost-control",
    });

    await testInfo.attach("invitation-organization-evidence.json", {
      body: JSON.stringify(
        {
          acceptance_status: acceptanceResponse.status(),
          organization_slug: session.payload.organization.slug,
          role: session.payload.membership.role,
          product_access: session.payload.product_access,
        },
        null,
        2,
      ),
      contentType: "application/json",
    });
    await logout(page);
  });

  test("legacy-only organization cannot enter cost control or see another organization's invite", async ({
    page,
  }, testInfo) => {
    await login(page, identities.legacy_owner);
    await expect(page).not.toHaveURL(/\/cost-control(?:[/?#]|$)/);

    const legacySession = await browserJson(page, "/api/auth/session/");
    expect(legacySession.status).toBe(200);
    expect(legacySession.payload).toMatchObject({
      organization: { slug: LEGACY_ORG_SLUG },
      product_access: {
        mode: "LEGACY_OPPORTUNITIES",
        can_access_cost_control: false,
        can_access_legacy_opportunities: true,
        default_path: "/",
      },
    });
    await expect(
      page.getByRole("heading", { name: "Saved opportunities" }),
    ).toBeVisible();
    const legacyOpportunities = await browserJson(page, "/api/opportunities/");
    expect(legacyOpportunities.status).toBe(200);

    const costControlDenied = await browserJson(
      page,
      "/api/cost-control/entities/",
    );
    expect(costControlDenied.status).toBe(403);
    expect(JSON.stringify(costControlDenied.payload)).toContain(
      "product_access_denied",
    );

    const invitations = await browserJson(page, "/api/invitations/");
    expect(invitations.status).toBe(200);
    const invitationRows = rows(invitations.payload);
    expect(invitationRows.map((item) => item.email)).toContain(
      identities.legacy_invitee.email,
    );
    expect(invitationRows.map((item) => item.email)).not.toContain(
      identities.invitee.email,
    );

    await page.goto("/cost-control");
    await expect(page).not.toHaveURL(/\/cost-control(?:[/?#]|$)/);

    await testInfo.attach("legacy-product-boundary-evidence.json", {
      body: JSON.stringify(
        {
          organization_slug: LEGACY_ORG_SLUG,
          session_product_access: legacySession.payload.product_access,
          opportunities_api_status: legacyOpportunities.status,
          cost_control_denial: costControlDenied,
          visible_invitation_emails: invitationRows.map((item) => item.email),
        },
        null,
        2,
      ),
      contentType: "application/json",
    });
    await logout(page);
  });
});
