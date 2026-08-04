import { useEffect, useRef, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  Bell,
  Building2,
  CalendarClock,
  Check,
  CheckCircle2,
  CircleDot,
  ChevronRight,
  Download,
  Eye,
  FileDown,
  FileText,
  Gauge,
  Handshake,
  HardHat,
  Home,
  Landmark,
  ListTodo,
  Loader2,
  LogOut,
  Mail,
  MapPin,
  MessageSquare,
  Pencil,
  Plus,
  RefreshCcw,
  Search,
  Send,
  ShieldCheck,
  Store,
  TrendingUp,
  Upload,
  UserRound,
  X,
} from "lucide-react";
import {
  aiAnalysisAction,
  acceptInvitation,
  api,
  approveStageApproval,
  archiveDocument,
  createComment,
  createAiAnalysis,
  createExport,
  createFinancialScenario,
  createTask,
  downloadDocument,
  downloadExport,
  exportAction,
  fieldErrors,
  financialScenarioAction,
  getAiAnalysis,
  getAiAnalysisUsage,
  getDashboardSummary,
  getDocument,
  getExport,
  getUnreadNotificationCount,
  listAiAnalyses,
  listDocuments,
  listExports,
  listFinancialScenarios,
  listComments,
  listMemberships,
  listNotifications,
  listOpportunitySearch,
  listTasks,
  markAllNotificationsRead,
  markNotificationRead,
  rejectStageApproval,
  replaceDocument,
  submitStageApproval,
  uploadDocument,
  updateComment,
  updateFinancialScenario,
  updateTask,
} from "./api.js";
import AcquisitionStage from "./AcquisitionStage.jsx";
import { CostControlErrorBoundary } from "./features/costControl/components/index.js";
import CostControlRoutes from "./features/costControl/routes/CostControlRoutes.jsx";
import {
  hasAnyProductAccess,
  normalizeProductAccess,
} from "./productAccess.js";
import { IS_STAGING_REVIEW } from "./deploymentEnvironment.js";

const AI_VERIFICATION_NOTICE =
  "Zoning, title, market, legal, and regulatory information has not been independently verified.";
const ACTIVE_AI_STATUSES = new Set(["queued", "running", "validating"]);
const ACTIVE_DOCUMENT_SCAN_STATUSES = new Set(["pending", "scanning"]);
const ACTIVE_EXPORT_STATUSES = new Set(["queued", "running"]);
const DOCUMENT_ACCEPT =
  ".pdf,.docx,.xlsx,.csv,.jpg,.jpeg,.png";
const DOCUMENT_EXTENSIONS = new Set([
  "pdf",
  "docx",
  "xlsx",
  "csv",
  "jpg",
  "jpeg",
  "png",
]);
const DOCUMENT_MAX_BYTES = 25 * 1024 * 1024;
const PRIVATE_REVIEW_BLOCKED_AUTH_ROUTES = new Set([
  "register",
  "forgot",
  "reset",
]);
const PDF_REPORT_TYPES = [
  {
    value: "opportunity_summary",
    label: "Opportunity summary",
    description:
      "Parcel, workflow, approval, and current opportunity information.",
  },
  {
    value: "ai_analysis",
    label: "AI analysis",
    description:
      "Selected validated analysis, assumptions, risks, and verification notice.",
  },
  {
    value: "acquisition_summary",
    label: "Acquisition summary",
    description:
      "Parcel diligence and the saved Site Control & Acquisition decision record.",
  },
  {
    value: "approved_financial_scenario",
    label: "Approved financial scenario",
    description:
      "The selected effective Finance approval and authoritative calculations.",
  },
  {
    value: "project_status",
    label: "Project status",
    description:
      "Current workflow, approvals, tasks, and recorded project progress.",
  },
];

const STAGES = [
  {
    key: "source",
    label: "Source & Screen Land",
    sub: "Sourcing",
    Icon: MapPin,
  },
  {
    key: "feasibility",
    label: "Feasibility & Due Diligence",
    sub: "Feasibility",
    Icon: TrendingUp,
  },
  {
    key: "acquisition",
    label: "Site Control & Acquisition",
    sub: "Site control",
    Icon: Handshake,
  },
  {
    key: "entitlements",
    label: "Entitlements, Design & Approvals",
    sub: "Approvals",
    Icon: FileText,
  },
  {
    key: "finance",
    label: "Capital Stack & Financing",
    sub: "Capital stack",
    Icon: Landmark,
  },
  {
    key: "horizontal",
    label: "Horizontal Development",
    sub: "Infrastructure",
    Icon: HardHat,
  },
  {
    key: "vertical",
    label: "Vertical Construction",
    sub: "Construction",
    Icon: Building2,
  },
  {
    key: "strategy",
    label: "Sell, Lease, or Operate",
    sub: "Strategy",
    Icon: Store,
  },
  {
    key: "exit",
    label: "Exit, Distribute & Reinvest",
    sub: "Realization",
    Icon: RefreshCcw,
  },
];

const PLANNED_STAGE_CONTENT = {
  entitlements_design_approvals: {
    purpose:
      "Coordinate land-use approvals, design, agency review, public process, permits, fees, and conditions before financing and construction commitments.",
    scope: [
      "Rezoning, variances, subdivision, and site-plan approvals",
      "Architecture, civil engineering, and environmental review",
      "Agency submissions, hearings, comments, and revisions",
      "Permits, fees, conditions of approval, and final approvals",
    ],
    unlocks: "Capital Stack & Financing",
  },
  develop_infrastructure: {
    purpose:
      "Manage horizontal site work from clearing and grading through utilities, inspections, draws, change orders, and infrastructure acceptance.",
    scope: [
      "Clearing, grading, roads, drainage, water, sewer, and utilities",
      "Site-work permits, contractors, schedules, budgets, and draws",
      "Inspections, change orders, completion evidence, and acceptance",
    ],
    unlocks: "Vertical Construction",
  },
  build_homes: {
    purpose:
      "Manage vertical construction across any building, home, lot, or unit program through warranty handoff.",
    scope: [
      "Plans, permits, contractors, starts, schedules, and costs",
      "Inspections, draws, and material change orders",
      "Substantial completion, final completion, and warranties",
    ],
    unlocks: "Sell, Lease, or Operate",
  },
  sell_or_rent: {
    purpose:
      "Choose and execute the appropriate sell, lease, or retain-and-operate strategy without forcing every project through two disposition stages.",
    scope: [
      "Inventory, listings, pricing, concessions, buyers, and closings",
      "Tenants, leases, occupancy, rent roll, income, and expenses",
      "Maintenance and operating performance when the asset is retained",
    ],
    unlocks: "Exit, Distribute & Reinvest",
  },
  reinvest_profits: {
    purpose:
      "Reconcile realized project results, settle obligations, approve distributions and reserves, and allocate retained capital.",
    scope: [
      "Revenue, project cost, debt payoff, taxes, and reserves",
      "Sale or refinance proceeds, distributions, and final returns",
      "Lessons learned and connection to the next opportunity",
    ],
    unlocks: "Completion of the development cycle",
  },
};

const ROLE_LABELS = {
  owner: "Organization Owner",
  organization_owner: "Organization Owner",
  admin: "Administrator",
  administrator: "Administrator",
  acquisition_analyst: "Acquisition Analyst",
  finance: "Finance",
  construction: "Construction",
  property_manager: "Property Manager",
  executive_approver: "Executive Approver",
  team_member: "Team Member",
  viewer: "Read-only Viewer",
  read_only_viewer: "Read-only Viewer",
  "read-only_viewer": "Read-only Viewer",
  "read-only viewer": "Read-only Viewer",
};

const EMPTY_PARCEL = {
  name: "",
  description: "",
  addressLine1: "",
  addressLine2: "",
  city: "",
  state: "",
  postalCode: "",
  county: "",
  parcelNumber: "",
  acres: "",
  price: "",
  latitude: "",
  longitude: "",
  zoningCode: "",
  note: "",
};

function cleanRole(value) {
  return String(value || "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "_")
    .replace(/-/g, "_");
}

function roleLabel(role) {
  return ROLE_LABELS[cleanRole(role)] || role || "Team member";
}

function isViewerRole(role) {
  return ["viewer", "read_only_viewer"].includes(cleanRole(role));
}

function isOwnerRole(role) {
  return cleanRole(role) === "owner";
}

function unwrap(payload, key) {
  if (!payload || typeof payload !== "object") return payload;
  return payload[key] ?? payload.data?.[key] ?? payload.data ?? payload;
}

function sessionFrom(payload) {
  const source = unwrap(payload, "session") || {};
  const user = source.user || payload?.user || null;
  const organizations =
    source.organizations || payload?.organizations || user?.organizations || [];
  const organization =
    source.organization ||
    source.current_organization ||
    payload?.organization ||
    payload?.current_organization ||
    organizations[0] ||
    null;
  const membership =
    source.membership || payload?.membership || organization?.membership || {};
  const role =
    membership.role ||
    organization?.role ||
    user?.role ||
    source.role ||
    payload?.role ||
    "";
  const explicitAuthenticated =
    source.authenticated ?? payload?.authenticated ?? payload?.is_authenticated;

  return {
    authenticated:
      explicitAuthenticated === undefined ? Boolean(user) : explicitAuthenticated,
    user,
    organization,
    organizations,
    role,
    productAccess: normalizeProductAccess(payload),
  };
}

function isEmailVerified(user) {
  const value =
    user?.email_verified ??
    user?.is_email_verified ??
    user?.verified ??
    user?.is_verified;
  return value === undefined ? true : Boolean(value);
}

function stageIndex(value, fallback = 0) {
  const candidate =
    value && typeof value === "object"
      ? value.number ??
        value.stage_number ??
        value.sequence ??
        value.position ??
        value.order ??
        value.key ??
        value.name
      : value;
  const asNumber = Number(candidate);
  if (candidate !== "" && Number.isFinite(asNumber)) {
    const oneBased = Math.trunc(asNumber);
    return Math.max(
      0,
      Math.min(STAGES.length - 1, oneBased > 0 ? oneBased - 1 : 0),
    );
  }

  const key = String(candidate || "").trim().toLowerCase();
  const index = STAGES.findIndex(
    (item) => item.key === key || item.label.toLowerCase() === key,
  );
  return index >= 0 ? index : fallback;
}

function finiteValue(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function normalizedApproval(stage) {
  const source = stage?.approval || {};
  const state = String(
    stage?.approval_state ||
      source.state ||
      source.status ||
      (stage?.requires_approval ? "editing" : "not_required"),
  ).toLowerCase();

  return {
    id: source.id ?? null,
    state,
    requesterEmail:
      source.requester_email ??
      source.requested_by_email ??
      source.submitted_by_email ??
      "",
    requestedAt:
      source.requested_at ?? source.submitted_at ?? source.created_at ?? null,
    deciderEmail:
      source.decider_email ??
      source.decided_by_email ??
      source.reviewed_by_email ??
      "",
    decidedAt:
      source.decided_at ?? source.reviewed_at ?? source.updated_at ?? null,
    decisionComment:
      source.decision_comment ?? source.comment ?? source.reason ?? "",
    isSelfApproval: Boolean(source.is_self_approval),
    selfApprovalConfirmed: Boolean(source.self_approval_confirmed),
    directOwnerDecision: Boolean(source.direct_owner_decision),
    materialSnapshot: source.material_snapshot || null,
    staleAt: source.stale_at ?? null,
    staleReason: source.stale_reason ?? "",
  };
}

function normalizeStage(stage, index) {
  const requiresApproval = Boolean(stage?.requires_approval);
  return {
    ...stage,
    sequence: stageIndex(stage, index) + 1,
    requiresApproval,
    approvalState: String(
      stage?.approval_state ||
        stage?.approval?.state ||
        stage?.approval?.status ||
        (requiresApproval ? "editing" : "not_required"),
    ).toLowerCase(),
    approval: normalizedApproval(stage),
    allowedActions: Array.isArray(stage?.allowed_actions)
      ? stage.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
    availability: stage?.availability || "available",
    availabilityMessage: stage?.availability_message || "",
    decisionSnapshot: stage?.decision_snapshot || null,
    earlyAccess: Boolean(stage?.early_access),
  };
}

function stageAt(opportunity, index) {
  return (
    opportunity?.stages?.find((stage) => stage.sequence === index + 1) || null
  );
}

function allows(stage, action) {
  return Boolean(stage?.allowedActions?.includes(action));
}

const APPROVAL_STATE_LABELS = {
  not_required: "Not required",
  editing: "Editing",
  requested: "Approval requested",
  approved: "Approved",
  rejected: "Changes requested",
  stale: "Submission stale",
};

function approvalStateLabel(state) {
  return APPROVAL_STATE_LABELS[state] || "Review status unavailable";
}

function isSelfApprovalForUser(approval, user) {
  return Boolean(
    approval?.isSelfApproval ||
      (approval?.requesterEmail &&
        user?.email &&
        approval.requesterEmail.toLowerCase() === user.email.toLowerCase()),
  );
}

function normalizeOpportunity(payload) {
  const source = unwrap(payload, "opportunity") || {};
  const parcel = source.parcel || {};
  const stageSource = Array.isArray(source.stages)
    ? source.stages
    : Array.isArray(payload?.stages)
      ? payload.stages
      : [];
  const stages = stageSource.map(normalizeStage);
  const unlockedIndexes = stages
    .map((stage, index) => ({
      index: stageIndex(stage, index),
      status: String(stage?.status || "").toLowerCase(),
    }))
    .filter(({ status }) => status === "completed" || status === "current")
    .map(({ index }) => index);
  const current = stageIndex(source.current_stage ?? 1, 0);
  const reached = Math.max(current, ...unlockedIndexes, 0);
  const market = [parcel.city, parcel.state].filter(Boolean).join(", ");

  return {
    id: source.id ?? source.uuid,
    code: source.code ?? source.opportunity_code ?? "",
    name: source.name ?? source.parcel_name ?? "Untitled opportunity",
    description: source.description ?? "",
    status: source.status ?? "active",
    statusLabel:
      source.status_label ??
      String(source.status ?? "active")
        .replace(/_/g, " ")
        .replace(/\b\w/g, (character) => character.toUpperCase()),
    market,
    address: [parcel.address_line1, parcel.address_line2]
      .filter(Boolean)
      .join(", "),
    addressLine1: parcel.address_line1 ?? "",
    addressLine2: parcel.address_line2 ?? "",
    city: parcel.city ?? "",
    state: parcel.state ?? "",
    postalCode: parcel.postal_code ?? "",
    county: parcel.county ?? "",
    parcelNumber: parcel.parcel_number ?? "",
    acres: parcel.lot_size_acres ?? 0,
    price: parcel.asking_price ?? 0,
    latitude: parcel.latitude ?? "",
    longitude: parcel.longitude ?? "",
    zoningCode: parcel.zoning_code ?? "",
    note: parcel.notes ?? "",
    currentStage: Math.max(current, reached),
    reachedStage: Math.max(current, reached),
    cycle: Math.max(1, finiteValue(source.cycle ?? source.flywheel_cycle, 1)),
    strategy:
      source.strategy ??
      source.selected_strategy ??
      source.selected_financial_scenario_strategy ??
      "",
    approvalState:
      source.approval_state ?? source.current_approval_state ?? "",
    targetDate: source.target_date ?? null,
    createdAt: source.created_at ?? source.createdAt ?? null,
    updatedAt: source.updated_at ?? source.updatedAt ?? null,
    owner: source.owner ?? source.created_by ?? null,
    ownerName:
      source.owner_name ??
      source.created_by_name ??
      source.created_by_email ??
      "",
    assignedMembers:
      source.assigned_members ?? source.assignees ?? [],
    stages,
    raw: source,
  };
}

function opportunityList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.opportunities ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source) ? source.map(normalizeOpportunity) : [];
}

function opportunitySearchPage(payload, requestedPage = 1) {
  const results = opportunityList(payload);
  const count = Math.max(0, Math.trunc(finiteValue(payload?.count, results.length)));
  const pageSize = Math.max(
    1,
    Math.trunc(finiteValue(payload?.page_size, results.length || 12)),
  );
  const totalPages = Math.max(
    1,
    Math.trunc(
      finiteValue(payload?.total_pages, Math.ceil(count / pageSize) || 1),
    ),
  );
  const page = Math.max(
    1,
    Math.min(
      totalPages,
      Math.trunc(finiteValue(payload?.page, requestedPage)),
    ),
  );

  return {
    results,
    count,
    page,
    pageSize,
    totalPages,
    next: payload?.next ?? (page < totalPages ? true : null),
    previous: payload?.previous ?? (page > 1 ? true : null),
  };
}

function parcelPayload(values) {
  return {
    name: values.name.trim(),
    description: values.description.trim(),
    parcel: {
      address_line1: values.addressLine1.trim(),
      address_line2: values.addressLine2.trim(),
      city: values.city.trim(),
      state: values.state.trim(),
      postal_code: values.postalCode.trim(),
      county: values.county.trim(),
      parcel_number: values.parcelNumber.trim(),
      lot_size_acres: values.acres === "" ? null : finiteValue(values.acres),
      asking_price: values.price === "" ? null : finiteValue(values.price),
      latitude:
        values.latitude === "" ? null : finiteValue(values.latitude),
      longitude:
        values.longitude === "" ? null : finiteValue(values.longitude),
      zoning_code: values.zoningCode.trim(),
      notes: values.note.trim(),
    },
  };
}

function parcelFormValues(opportunity) {
  if (!opportunity) return { ...EMPTY_PARCEL };
  return {
    name: opportunity.name || "",
    description: opportunity.description || "",
    addressLine1: opportunity.addressLine1 || "",
    addressLine2: opportunity.addressLine2 || "",
    city: opportunity.city || "",
    state: opportunity.state || "",
    postalCode: opportunity.postalCode || "",
    county: opportunity.county || "",
    parcelNumber: opportunity.parcelNumber || "",
    acres: opportunity.acres ?? "",
    price: opportunity.price ?? "",
    latitude: opportunity.latitude ?? "",
    longitude: opportunity.longitude ?? "",
    zoningCode: opportunity.zoningCode || "",
    note: opportunity.note || "",
  };
}

function money(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(number);
}

const FINANCIAL_MONEY_MAX = "10000000000";

const FINANCIAL_COMMON_INPUTS = [
  {
    key: "land_cost",
    label: "Land cost",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
  {
    key: "number_of_units",
    label: "Number of units",
    min: "1",
    max: "100000",
    step: "1",
  },
  {
    key: "hard_cost_per_unit",
    label: "Hard cost per unit",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
  {
    key: "infrastructure_cost",
    label: "Infrastructure cost",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
  {
    key: "soft_cost_percentage",
    label: "Soft-cost percentage",
    hint: "0–100%",
    min: "0",
    max: "100",
    step: "0.0001",
  },
  {
    key: "other_project_costs",
    label: "Other project costs",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
];

const FINANCIAL_RENT_INPUTS = [
  {
    key: "monthly_rent_per_unit",
    label: "Monthly rent per unit",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
  {
    key: "vacancy_rate",
    label: "Vacancy rate",
    hint: "0–100%",
    min: "0",
    max: "100",
    step: "0.0001",
  },
  {
    key: "operating_expense_percentage",
    label: "Operating-expense percentage",
    hint: "0–100%",
    min: "0",
    max: "100",
    step: "0.0001",
  },
  {
    key: "cap_rate",
    label: "Cap rate",
    hint: "Above 0%, up to 50%",
    min: "0.0001",
    max: "50",
    step: "0.0001",
  },
  {
    key: "loan_amount",
    label: "Loan amount",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
  {
    key: "interest_rate",
    label: "Interest rate",
    hint: "0–50%",
    min: "0",
    max: "50",
    step: "0.0001",
  },
  {
    key: "amortization_months",
    label: "Amortization months",
    min: "1",
    max: "600",
    step: "1",
  },
];

const FINANCIAL_SELL_INPUTS = [
  {
    key: "sale_price_per_unit",
    label: "Sale price per unit",
    hint: "USD · $0–$10 billion",
    min: "0",
    max: FINANCIAL_MONEY_MAX,
    step: "0.01",
  },
  {
    key: "selling_cost_percentage",
    label: "Selling-cost percentage",
    hint: "0–100%",
    min: "0",
    max: "100",
    step: "0.0001",
  },
];

const FINANCIAL_RENT_OUTPUTS = [
  ["total_project_cost", "Total project cost", "money"],
  ["gross_annual_rent", "Gross annual rent", "money"],
  ["effective_gross_income", "Effective gross income", "money"],
  ["noi", "NOI", "money"],
  ["stabilized_value", "Stabilized value", "money"],
  ["annual_debt_service", "Annual debt service", "money"],
  ["dscr", "DSCR", "ratio"],
  ["projected_profit", "Projected profit", "money"],
  ["margin", "Margin", "percent"],
  ["return_on_cost", "Return on cost", "percent"],
  ["ltv", "LTV", "percent"],
  ["ltc", "LTC", "percent"],
];

const FINANCIAL_SELL_OUTPUTS = [
  ["total_project_cost", "Total project cost", "money"],
  ["gross_sell_out", "Gross sell-out", "money"],
  ["net_sell_out", "Net sell-out", "money"],
  ["projected_profit", "Projected profit", "money"],
  ["margin", "Margin", "percent"],
  ["return_on_cost", "Return on cost", "percent"],
];

const EMPTY_FINANCIAL_SCENARIO = {
  name: "",
  strategy: "",
  ...Object.fromEntries(
    [
      ...FINANCIAL_COMMON_INPUTS,
      ...FINANCIAL_RENT_INPUTS,
      ...FINANCIAL_SELL_INPUTS,
    ].map(({ key }) => [key, ""]),
  ),
};

function decimalParts(value) {
  if (value === null || value === undefined || value === "") return null;
  const text = String(value).trim();
  const match = text.match(/^(-?)(\d+)(?:\.(\d+))?$/);
  if (!match) return null;
  return {
    negative: match[1] === "-",
    whole: match[2].replace(/^0+(?=\d)/, ""),
    fraction: match[3] || "",
  };
}

function roundedDecimal(value, digits) {
  const parts = decimalParts(value);
  if (!parts) return null;
  const retained = parts.fraction.padEnd(digits + 1, "0");
  const scale = 10n ** BigInt(digits);
  let scaled =
    BigInt(parts.whole) * scale +
    BigInt((retained.slice(0, digits) || "0").padEnd(digits, "0"));
  if (retained[digits] >= "5") scaled += 1n;
  const absolute = scaled.toString().padStart(digits + 1, "0");
  return {
    negative: parts.negative && scaled !== 0n,
    whole: digits === 0 ? absolute : absolute.slice(0, -digits) || "0",
    fraction: digits === 0 ? "" : absolute.slice(-digits),
  };
}

function displayDecimal(
  value,
  { digits = 2, prefix = "", suffix = "", trim = false } = {},
) {
  const rounded = roundedDecimal(value, digits);
  if (!rounded) return "N/A";
  const grouped = rounded.whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const fraction = trim
    ? rounded.fraction.replace(/0+$/, "")
    : rounded.fraction;
  return `${rounded.negative ? "-" : ""}${prefix}${grouped}${
    fraction ? `.${fraction}` : ""
  }${suffix}`;
}

function formatFinancialValue(value, type) {
  if (type === "money") {
    return displayDecimal(value, { digits: 2, prefix: "$" });
  }
  if (type === "percent") {
    return displayDecimal(value, {
      digits: 2,
      suffix: "%",
      trim: true,
    });
  }
  return displayDecimal(value, { digits: 4, trim: true });
}

function financialScenarioStatus(source) {
  return String(source?.approval_state || source?.status || "draft")
    .trim()
    .toLowerCase();
}

function normalizeFinancialScenario(payload) {
  const source = unwrap(payload, "financial_scenario") || {};
  const inputs = source.inputs || {};
  const outputs = source.outputs || source.calculated_outputs || {};
  const values = {};
  for (const { key } of [
    ...FINANCIAL_COMMON_INPUTS,
    ...FINANCIAL_RENT_INPUTS,
    ...FINANCIAL_SELL_INPUTS,
  ]) {
    values[key] = source[key] ?? inputs[key] ?? "";
  }
  const normalizedOutputs = {};
  for (const [key] of [
    ...FINANCIAL_RENT_OUTPUTS,
    ...FINANCIAL_SELL_OUTPUTS,
  ]) {
    normalizedOutputs[key] = source[key] ?? outputs[key] ?? null;
  }

  return {
    id: source.id ?? source.uuid,
    opportunity: source.opportunity ?? source.opportunity_id,
    name: source.name || "Untitled scenario",
    strategy: String(source.strategy || "").toLowerCase(),
    status: financialScenarioStatus(source),
    isSelected: Boolean(source.is_selected ?? source.selected),
    formulaVersion: source.formula_version || "Not recorded",
    version: source.version ?? source.version_number ?? 1,
    lineageId: source.lineage_id ?? source.lineage ?? null,
    authorEmail:
      source.created_by_email ??
      source.author_email ??
      source.created_by?.email ??
      "",
    submittedByEmail:
      source.submitted_by_email ?? source.submitted_by?.email ?? "",
    decidedByEmail:
      source.decided_by_email ?? source.approved_by_email ?? "",
    createdAt: source.created_at ?? null,
    updatedAt: source.updated_at ?? null,
    submittedAt: source.submitted_at ?? null,
    decidedAt: source.decided_at ?? source.approved_at ?? null,
    comment: source.comment ?? source.decision_comment ?? "",
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
    values,
    outputs: normalizedOutputs,
    raw: source,
  };
}

function financialScenarioList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.financial_scenarios ||
      payload?.scenarios ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source.map(normalizeFinancialScenario)
    : [];
}

function normalizeAiAnalysis(payload) {
  const source = unwrap(payload, "analysis") || {};
  const rawJob = source.job || {};
  const status = String(
    source.status || rawJob.status || "queued",
  ).toLowerCase();
  const usage = source.usage && typeof source.usage === "object"
    ? source.usage
    : {};
  const result =
    source.result && typeof source.result === "object"
      ? source.result
      : null;

  return {
    id: source.id ?? source.uuid,
    opportunity: source.opportunity ?? source.opportunity_id,
    version: Math.max(1, finiteValue(source.version, 1)),
    sourceAnalysis:
      source.source_analysis ?? source.source_analysis_id ?? null,
    status,
    statusLabel:
      source.status_label ||
      status.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
        letter.toUpperCase()),
    reviewStatus: String(
      source.review_status || "not_submitted",
    ).toLowerCase(),
    reviewStatusLabel:
      source.review_status_label || "Not submitted for human approval",
    isSelected: Boolean(source.is_selected),
    inputIsCurrent: source.input_is_current === true,
    inputSnapshot:
      source.input_snapshot && typeof source.input_snapshot === "object"
        ? source.input_snapshot
        : {},
    provider: source.provider || "Provider not reported",
    model: source.model || "Model not reported",
    promptVersion: source.prompt_version || "Not reported",
    schemaVersion: source.schema_version || "Not reported",
    result,
    usage,
    estimatedCostUsd:
      source.estimated_cost_usd ??
      usage.estimated_cost_usd ??
      usage.cost_usd ??
      null,
    safeErrorCode: source.safe_error_code || rawJob.safe_error_code || "",
    safeErrorMessage:
      source.safe_error_message ||
      rawJob.safe_error_message ||
      "",
    createdByEmail: source.created_by_email || "",
    reviewedByEmail: source.reviewed_by_email || "",
    job: {
      id: rawJob.id ?? null,
      status: String(rawJob.status || status).toLowerCase(),
      progress: Math.max(
        0,
        Math.min(100, finiteValue(rawJob.progress, status === "completed" ? 100 : 0)),
      ),
      attempts: Math.max(0, finiteValue(rawJob.attempts, 0)),
      createdAt: rawJob.created_at ?? null,
      startedAt: rawJob.started_at ?? null,
      completedAt: rawJob.completed_at ?? null,
      failedAt: rawJob.failed_at ?? null,
      cancelledAt: rawJob.cancelled_at ?? null,
    },
    createdAt: source.created_at ?? null,
    updatedAt: source.updated_at ?? null,
    completedAt:
      source.completed_at ?? rawJob.completed_at ?? null,
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
    idempotentReplay: Boolean(source.idempotent_replay),
  };
}

function aiAnalysisList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.analyses ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source
        .map(normalizeAiAnalysis)
        .sort((left, right) => right.version - left.version)
    : [];
}

function normalizeDocument(payload) {
  const source = unwrap(payload, "document") || {};
  const rawJob =
    source.scan_job && typeof source.scan_job === "object"
      ? source.scan_job
      : {};
  const scanStatus = String(source.scan_status || "pending").toLowerCase();

  return {
    id: source.id ?? source.uuid,
    opportunity: source.opportunity ?? source.opportunity_id,
    stageRecord: source.stage_record ?? source.stage_record_id ?? null,
    documentGroupId:
      source.document_group_id ?? source.document_group ?? source.id,
    version: Math.max(1, finiteValue(source.version, 1)),
    replaces: source.replaces ?? source.replaces_id ?? null,
    filename:
      source.original_filename || source.filename || "Saved document",
    extension: String(source.extension || "").toLowerCase(),
    reportedContentType: source.reported_content_type || "",
    detectedContentType: source.detected_content_type || "",
    sizeBytes: Math.max(0, finiteValue(source.size_bytes, 0)),
    scanStatus,
    scanStatusLabel:
      source.scan_status_label ||
      scanStatus.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
        letter.toUpperCase()),
    safeErrorCode:
      source.safe_error_code || rawJob.safe_error_code || "",
    safeErrorMessage:
      source.safe_error_message ||
      rawJob.safe_error_message ||
      "",
    createdByEmail:
      source.created_by_email ||
      source.uploaded_by_email ||
      "",
    archivedByEmail: source.archived_by_email || "",
    createdAt: source.created_at ?? null,
    updatedAt: source.updated_at ?? null,
    scanCompletedAt:
      source.scan_completed_at ?? source.scanned_at ?? null,
    archivedAt: source.archived_at ?? null,
    isCurrent: source.is_current === true,
    isArchived: Boolean(source.is_archived || source.archived_at),
    scanJob: {
      id: rawJob.id ?? null,
      status: String(rawJob.status || "").toLowerCase(),
      progress: Math.max(
        0,
        Math.min(100, finiteValue(rawJob.progress, scanStatus === "clean" ? 100 : 0)),
      ),
      attempts: Math.max(0, finiteValue(rawJob.attempts, 0)),
    },
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
  };
}

function documentList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.documents ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source
        .map(normalizeDocument)
        .filter((document) => document.id)
        .sort((left, right) => right.version - left.version)
    : [];
}

function normalizeExport(payload) {
  const source = unwrap(payload, "export") || {};
  const rawJob =
    source.job && typeof source.job === "object"
      ? source.job
      : source.generation_job && typeof source.generation_job === "object"
        ? source.generation_job
        : {};
  const expired = source.is_expired === true;
  const status = expired
    ? "expired"
    : String(source.status || rawJob.status || "queued").toLowerCase();
  const type = String(
    source.export_type || source.report_type || "opportunity_csv",
  ).toLowerCase();
  const typeDefinition = PDF_REPORT_TYPES.find((item) => item.value === type);
  const format = String(
    source.file_format ||
      source.format ||
      (type === "opportunity_csv" ? "csv" : "pdf"),
  ).toLowerCase();
  const progress = Math.max(
    0,
    Math.min(
      100,
      finiteValue(
        rawJob.progress ?? source.progress,
        status === "completed" ? 100 : 0,
      ),
    ),
  );

  return {
    id: source.id ?? source.uuid,
    type,
    typeLabel:
      source.export_type_label ||
      source.report_type_label ||
      (type === "opportunity_csv"
        ? "Opportunity CSV"
        : typeDefinition?.label || "Saved report"),
    format,
    status,
    statusLabel:
      source.status_label ||
      (status === "expired"
        ? "Expired"
        : status.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
            letter.toUpperCase(),
          )),
    opportunity: source.opportunity ?? source.opportunity_id ?? null,
    opportunityName:
      source.opportunity_name ||
      source.opportunity_details?.name ||
      "",
    requesterEmail:
      source.requester_email ||
      source.requested_by_email ||
      source.created_by_email ||
      "",
    filename:
      source.filename ||
      source.original_filename ||
      `${type.replaceAll("_", "-")}.${format || "pdf"}`,
    sizeBytes: Math.max(
      0,
      finiteValue(source.size_bytes ?? source.file_size, 0),
    ),
    safeErrorCode:
      source.safe_error_code || rawJob.safe_error_code || "",
    safeErrorMessage:
      source.safe_error_message || rawJob.safe_error_message || "",
    createdAt: source.created_at ?? null,
    updatedAt: source.updated_at ?? null,
    startedAt: source.started_at ?? rawJob.started_at ?? null,
    completedAt: source.completed_at ?? rawJob.completed_at ?? null,
    failedAt: source.failed_at ?? rawJob.failed_at ?? null,
    cancelledAt: source.cancelled_at ?? rawJob.cancelled_at ?? null,
    expiresAt: source.expires_at ?? null,
    viewerApprovedAt:
      source.viewer_approved_at ?? source.approved_at ?? null,
    approvedByEmail:
      source.approved_by_email || source.viewer_approved_by_email || "",
    isViewerApproved: Boolean(
      source.is_approved ||
        source.is_viewer_approved ||
        source.viewer_approved_at ||
        source.approved_at,
    ),
    sourceExport:
      source.source_export ??
      source.source_export_id ??
      source.retry_of ??
      null,
    filterSnapshot:
      source.filter_snapshot && typeof source.filter_snapshot === "object"
        ? source.filter_snapshot
        : source.filters && typeof source.filters === "object"
          ? source.filters
          : {},
    idempotentReplay: source.idempotent_replay === true,
    job: {
      id: rawJob.id ?? source.job_id ?? null,
      status: String(rawJob.status || status).toLowerCase(),
      progress,
      attempts: Math.max(
        0,
        Math.trunc(finiteValue(rawJob.attempts ?? source.attempts, 0)),
      ),
    },
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
  };
}

function exportList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.exports ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source
        .map(normalizeExport)
        .filter((item) => item.id)
        .sort((left, right) => {
          const leftTime = Date.parse(left.createdAt || "") || 0;
          const rightTime = Date.parse(right.createdAt || "") || 0;
          return rightTime - leftTime || String(right.id).localeCompare(String(left.id));
        })
    : [];
}

function groupDocuments(documents) {
  const groups = new Map();
  documents.forEach((document) => {
    const key = document.documentGroupId || document.id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(document);
  });
  return [...groups.entries()]
    .map(([id, versions]) => {
      const sorted = [...versions].sort(
        (left, right) => right.version - left.version,
      );
      const current = sorted.find((document) => document.isCurrent) || null;
      return {
        id,
        versions: sorted,
        current: current || sorted[0],
        hasCurrent: Boolean(current),
        isArchived: Boolean(current?.isArchived),
      };
    })
    .sort((left, right) => {
      const leftTime = Date.parse(left.current?.createdAt || "") || 0;
      const rightTime = Date.parse(right.current?.createdAt || "") || 0;
      return rightTime - leftTime;
    });
}

function documentFileError(file) {
  if (!file) return "Choose a document to upload.";
  const extension = file.name.split(".").pop()?.toLowerCase() || "";
  if (!DOCUMENT_EXTENSIONS.has(extension)) {
    return "Use a PDF, DOCX, XLSX, CSV, JPG, JPEG, or PNG file.";
  }
  if (!file.size) return "The selected file is empty.";
  if (file.size > DOCUMENT_MAX_BYTES) {
    return "The selected file exceeds the 25 MB limit.";
  }
  return "";
}

function fileSize(bytes) {
  const value = Math.max(0, finiteValue(bytes, 0));
  if (value < 1024) return `${value.toLocaleString()} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

const TASK_STATUSES = [
  ["open", "Open"],
  ["in_progress", "In progress"],
  ["blocked", "Blocked"],
  ["completed", "Completed"],
  ["cancelled", "Cancelled"],
];

const TASK_PRIORITIES = [
  ["low", "Low"],
  ["normal", "Normal"],
  ["high", "High"],
  ["urgent", "Urgent"],
];

function normalizeMembership(payload) {
  const source = unwrap(payload, "membership") || {};
  const user = source.user || {};
  const name = [user.first_name, user.last_name].filter(Boolean).join(" ");
  return {
    id: source.id ?? source.uuid,
    userId: user.id ?? user.uuid ?? null,
    email: user.email || source.user_email || "",
    name: name || user.email || "Workspace member",
    role: source.role || "",
    roleLabel: source.role_label || roleLabel(source.role),
    isActive:
      source.is_active !== false &&
      source.active !== false &&
      user.is_active !== false,
  };
}

function membershipList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.memberships ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source.map(normalizeMembership).filter((membership) => membership.id)
    : [];
}

function normalizeTask(payload) {
  const source = unwrap(payload, "task") || {};
  const statusValue = String(source.status || "open").toLowerCase();
  const priorityValue = String(source.priority || "normal").toLowerCase();
  return {
    id: source.id ?? source.uuid,
    opportunity: source.opportunity ?? source.opportunity_id,
    stageRecord: source.stage_record ?? source.stage_record_id ?? null,
    title: source.title || "Untitled task",
    description: source.description || "",
    status: statusValue,
    statusLabel:
      source.status_label ||
      TASK_STATUSES.find(([value]) => value === statusValue)?.[1] ||
      statusValue,
    priority: priorityValue,
    priorityLabel:
      source.priority_label ||
      TASK_PRIORITIES.find(([value]) => value === priorityValue)?.[1] ||
      priorityValue,
    createdBy: source.created_by ?? source.created_by_id ?? null,
    createdByEmail: source.created_by_email || "",
    createdByName:
      source.created_by_name || source.created_by_email || "Workspace member",
    assignee: source.assignee ?? source.assignee_id ?? null,
    assigneeEmail: source.assignee_email || "",
    assigneeName:
      source.assignee_name || source.assignee_email || "Unassigned",
    dueAt: source.due_at ?? null,
    dueAtLocal: source.due_at_local ?? null,
    workspaceTimezone:
      source.workspace_timezone || source.timezone_name || "UTC",
    completedAt: source.completed_at ?? null,
    isOverdue: Boolean(source.is_overdue),
    createdAt: source.created_at ?? null,
    updatedAt: source.updated_at ?? null,
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
  };
}

function taskList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.tasks ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source.map(normalizeTask).filter((task) => task.id)
    : [];
}

function normalizeComment(payload) {
  const source = unwrap(payload, "comment") || {};
  return {
    id: source.id ?? source.uuid,
    opportunity: source.opportunity ?? source.opportunity_id ?? null,
    task: source.task ?? source.task_id ?? null,
    body: source.body || "",
    author: source.author ?? source.author_id ?? null,
    authorEmail: source.author_email || "",
    authorName:
      source.author_name || source.author_email || "Workspace member",
    createdAt: source.created_at ?? null,
    updatedAt: source.updated_at ?? null,
    editedAt: source.edited_at ?? null,
    isEdited: Boolean(source.is_edited),
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
  };
}

function commentList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.comments ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source.map(normalizeComment).filter((comment) => comment.id)
    : [];
}

function normalizeNotification(payload) {
  const source = unwrap(payload, "notification") || {};
  return {
    id: source.id ?? source.uuid,
    type: String(source.notification_type || "").toLowerCase(),
    typeLabel:
      source.notification_type_label ||
      source.type_label ||
      "Workspace update",
    title: source.title || "Workspace update",
    message: source.message || "",
    relatedResourceType: source.related_resource_type || "",
    relatedResourceId: source.related_resource_id || "",
    isRead: Boolean(source.is_read || source.read_at),
    readAt: source.read_at ?? null,
    createdAt: source.created_at ?? null,
    allowedActions: Array.isArray(source.allowed_actions)
      ? source.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
  };
}

function notificationList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.notifications ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source)
    ? source.map(normalizeNotification).filter((item) => item.id)
    : [];
}

function timezoneName(organization, fallback = "UTC") {
  return (
    organization?.timezone_name ||
    organization?.timezone ||
    fallback ||
    "UTC"
  );
}

function datePartsInTimezone(value, timezone) {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  try {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone: timezone || "UTC",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(date);
    return Object.fromEntries(
      parts
        .filter((part) => part.type !== "literal")
        .map((part) => [part.type, part.value]),
    );
  } catch {
    return datePartsInTimezone(date, "UTC");
  }
}

function dueInputValue(value, timezone) {
  if (!value) return "";
  const parts = datePartsInTimezone(value, timezone);
  if (!parts) return "";
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

function dueInputToUtc(value, timezone) {
  const match = String(value || "").match(
    /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/,
  );
  if (!match) return value ? null : "";
  const target = Date.UTC(
    Number(match[1]),
    Number(match[2]) - 1,
    Number(match[3]),
    Number(match[4]),
    Number(match[5]),
  );
  let candidate = target;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const parts = datePartsInTimezone(new Date(candidate), timezone);
    if (!parts) return null;
    const represented = Date.UTC(
      Number(parts.year),
      Number(parts.month) - 1,
      Number(parts.day),
      Number(parts.hour),
      Number(parts.minute),
    );
    candidate += target - represented;
  }
  const roundTrip = dueInputValue(new Date(candidate), timezone);
  return roundTrip === value ? new Date(candidate).toISOString() : null;
}

function formatZonedDateTime(value, timezone) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  try {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: timezone || "UTC",
      dateStyle: "medium",
      timeStyle: "short",
    }).format(date);
  } catch {
    return formatDateTime(value);
  }
}

function aiIdempotencyKey(opportunityId, action) {
  const suffix =
    globalThis.crypto?.randomUUID?.() ||
    `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  return `${opportunityId}:${action}:${suffix}`;
}

function exportIdempotencyKey(scope, action) {
  const suffix =
    globalThis.crypto?.randomUUID?.() ||
    `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  return `${scope}:export:${action}:${suffix}`;
}

function financialScenarioPayload(values, opportunityId) {
  const fields = [
    ...FINANCIAL_COMMON_INPUTS,
    ...(values.strategy === "rent"
      ? FINANCIAL_RENT_INPUTS
      : FINANCIAL_SELL_INPUTS),
  ];
  return {
    opportunity: opportunityId,
    name: values.name.trim(),
    strategy: values.strategy,
    ...Object.fromEntries(fields.map(({ key }) => [key, values[key]])),
  };
}

function formatDate(value) {
  if (!value) return "No saved update";
  const dateOnly = String(value).match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const date = dateOnly
    ? new Date(
        Number(dateOnly[1]),
        Number(dateOnly[2]) - 1,
        Number(dateOnly[3]),
      )
    : new Date(value);
  if (Number.isNaN(date.getTime())) return "Recently updated";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

function formatDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

const OPPORTUNITY_SORT_OPTIONS = [
  ["name", "Opportunity name - A-Z"],
  ["-name", "Opportunity name - Z-A"],
  ["asking_price", "Asking price - Low to high"],
  ["-asking_price", "Asking price - High to low"],
  ["created_at", "Created date - Oldest first"],
  ["-created_at", "Created date - Newest first"],
  ["updated_at", "Updated date - Oldest first"],
  ["-updated_at", "Updated date - Newest first"],
  ["current_stage", "Current stage - Earliest first"],
  ["-current_stage", "Current stage - Latest first"],
  ["target_date", "Target date - Earliest first"],
  ["-target_date", "Target date - Latest first"],
];

const OPPORTUNITY_QUERY_DEFAULTS = Object.freeze({
  q: "",
  stage: "",
  status: "",
  strategy: "",
  state: "",
  county: "",
  owner: "",
  assigned: "",
  approvalState: "",
  createdFrom: "",
  createdTo: "",
  targetFrom: "",
  targetTo: "",
  archiveState: "active",
  ordering: "-updated_at",
  page: 1,
});

const OPPORTUNITY_QUERY_URL_KEYS = {
  approvalState: "approval_state",
  createdFrom: "created_from",
  createdTo: "created_to",
  targetFrom: "target_from",
  targetTo: "target_to",
  archiveState: "archive_state",
};

function safeDateQuery(value) {
  const candidate = String(value || "").trim();
  return /^\d{4}-\d{2}-\d{2}$/.test(candidate) ? candidate : "";
}

function normalizeOpportunityQuery(values = {}) {
  const stage = String(values.stage || "");
  const status = String(values.status || "");
  const strategy = String(values.strategy || "");
  const approvalState = String(values.approvalState || "");
  const archiveState = String(values.archiveState || "active");
  const ordering = String(values.ordering || "-updated_at");
  const state = String(values.state || "")
    .trim()
    .toUpperCase();

  return {
    q: String(values.q || "").trim(),
    stage: /^(?:[1-9])$/.test(stage) ? stage : "",
    status: ["active", "completed"].includes(status) ? status : "",
    strategy: ["rent", "sell"].includes(strategy) ? strategy : "",
    state: /^[A-Z]{2}$/.test(state) ? state : "",
    county: String(values.county || "").trim(),
    owner: String(values.owner || "").trim(),
    assigned: String(values.assigned || "").trim(),
    approvalState: [
      "not_required",
      "editing",
      "requested",
      "approved",
      "rejected",
      "stale",
    ].includes(approvalState)
      ? approvalState
      : "",
    createdFrom: safeDateQuery(values.createdFrom),
    createdTo: safeDateQuery(values.createdTo),
    targetFrom: safeDateQuery(values.targetFrom),
    targetTo: safeDateQuery(values.targetTo),
    archiveState: ["active", "archived", "all"].includes(archiveState)
      ? archiveState
      : "active",
    ordering: OPPORTUNITY_SORT_OPTIONS.some(([value]) => value === ordering)
      ? ordering
      : "-updated_at",
    page: Math.max(1, Math.trunc(finiteValue(values.page, 1))),
  };
}

function opportunityQueryFromUrl(search = window.location.search) {
  const params = new URLSearchParams(search);
  const values = { ...OPPORTUNITY_QUERY_DEFAULTS };

  for (const key of Object.keys(values)) {
    const urlKey = OPPORTUNITY_QUERY_URL_KEYS[key] || key;
    if (params.has(urlKey)) values[key] = params.get(urlKey);
  }

  return normalizeOpportunityQuery(values);
}

function opportunityQueryParameters(values) {
  const normalized = normalizeOpportunityQuery(values);
  const params = {};

  for (const [key, value] of Object.entries(normalized)) {
    const defaultValue = OPPORTUNITY_QUERY_DEFAULTS[key];
    if (value === "" || value === defaultValue) continue;
    params[OPPORTUNITY_QUERY_URL_KEYS[key] || key] = value;
  }

  return params;
}

function opportunityExportFilters(values) {
  const normalized = normalizeOpportunityQuery(values);
  const filters = opportunityQueryParameters(normalized);
  delete filters.page;
  return {
    ...filters,
    archive_state: normalized.archiveState,
    ordering: normalized.ordering,
  };
}

function writeOpportunityQueryUrl(values, mode = "replace") {
  const params = new URLSearchParams(opportunityQueryParameters(values));
  const query = params.toString();
  const path = `${window.location.pathname}${query ? `?${query}` : ""}`;
  window.history[mode === "push" ? "pushState" : "replaceState"]({}, "", path);
}

function decimalCurrency(value) {
  const match = String(value ?? "0")
    .trim()
    .match(/^(-?)(\d+)(?:\.(\d+))?$/);
  if (!match) return "$0.00";
  const integer = match[2].replace(/^0+(?=\d)/, "") || "0";
  const fraction = (match[3] || "").padEnd(2, "0").slice(0, 2);
  const isZero = /^0+$/.test(integer) && /^0+$/.test(fraction);
  const sign = match[1] && !isZero ? "-" : "";
  return `${sign}$${integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${fraction}`;
}

function safeWholeNumber(value) {
  return Math.max(0, Math.trunc(finiteValue(value, 0)));
}

function normalizeDashboard(payload) {
  const source = unwrap(payload, "dashboard") || {};
  const summary = source.summary || {};
  const list = (value) => (Array.isArray(value) ? value : []);

  return {
    summary: {
      totalOpportunities: safeWholeNumber(summary.total_opportunities),
      askingPricePipeline:
        summary.total_asking_price_pipeline ?? "0.00",
      approvedProjectCost: summary.approved_project_cost ?? "0.00",
      approvedProjectedProfit:
        summary.approved_projected_profit ?? "0.00",
      pendingApprovalCount: safeWholeNumber(
        summary.pending_approval_count,
      ),
      overdueTaskCount: safeWholeNumber(summary.overdue_task_count),
      aiAnalysesUsed: safeWholeNumber(summary.ai_analyses_used),
      aiAllowanceRemaining: safeWholeNumber(
        summary.ai_allowance_remaining,
      ),
    },
    opportunitiesByStage: list(source.opportunities_by_stage),
    opportunitiesByStatus: list(source.opportunities_by_status),
    pendingApprovals: list(source.pending_approvals),
    overdueTasks: list(source.overdue_tasks),
    aiUsage: source.ai_usage || {},
    recentActivity: list(source.recent_activity),
  };
}

const EMPTY_DASHBOARD = normalizeDashboard({});

function routeName() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path.endsWith("/register")) return "register";
  if (path.endsWith("/forgot-password")) return "forgot";
  if (path.endsWith("/reset-password")) return "reset";
  if (path.endsWith("/verify-email")) return "verify";
  if (path.endsWith("/accept-invitation")) return "invitation";
  return "login";
}

function invitationTokenFromRoute() {
  if (routeName() !== "invitation") return "";
  const parameters = new URLSearchParams(window.location.search);
  return String(parameters.get("token") || "").trim();
}

function sanitizeInvitationRoute() {
  if (routeName() !== "invitation") return;
  const parameters = new URLSearchParams(window.location.search);
  if (!parameters.has("token")) return;
  parameters.delete("token");
  const search = parameters.toString();
  const sanitizedUrl = `${window.location.pathname}${search ? `?${search}` : ""}${window.location.hash}`;
  window.history.replaceState({ ...(window.history.state || {}) }, "", sanitizedUrl);
}

function clearInvitationRoute(destination) {
  window.history.replaceState({ ...(window.history.state || {}) }, "", destination);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function navigateAuth(route) {
  const path = route === "login" ? "/login" : `/${route}`;
  window.history.pushState({ ...(window.history.state || {}) }, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export default function App() {
  const location = useLocation();
  const [session, setSession] = useState({
    status: "loading",
    authenticated: false,
    user: null,
    organization: null,
    organizations: [],
    role: "",
    productAccess: normalizeProductAccess(null),
  });
  const [pendingVerificationEmail, setPendingVerificationEmail] = useState("");
  const [invitationToken, setInvitationToken] = useState(invitationTokenFromRoute);

  const refreshSession = async () => {
    setSession((current) => ({ ...current, status: "loading" }));
    try {
      const payload = await api("/api/auth/session/");
      const nextSession = { status: "ready", ...sessionFrom(payload) };
      setSession(nextSession);
      return nextSession;
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        setSession({
          status: "ready",
          authenticated: false,
          user: null,
          organization: null,
          organizations: [],
          role: "",
          productAccess: normalizeProductAccess(null),
        });
      } else {
        setSession((current) => ({
          ...current,
          status: "error",
          error: error.message,
        }));
      }
    }
  };

  const logout = async () => {
    await api("/api/auth/logout/", { method: "POST" });
    await refreshSession();
  };

  useEffect(() => {
    sanitizeInvitationRoute();
  }, []);

  useEffect(() => {
    refreshSession();
  }, []);

  if (session.status === "loading") {
    return <FullScreenState title="Opening BuildSight" loading />;
  }

  if (session.status === "error") {
    return (
      <FullScreenState
        title="BuildSight could not start"
        message={session.error}
        actionLabel="Try again"
        onAction={refreshSession}
      />
    );
  }

  if (!session.authenticated) {
    return (
      <AuthGateway
        pendingVerificationEmail={pendingVerificationEmail}
        setPendingVerificationEmail={setPendingVerificationEmail}
        onAuthenticated={refreshSession}
        invitationToken={invitationToken}
      />
    );
  }

  if (!isEmailVerified(session.user)) {
    return (
      <VerificationNotice
        email={session.user?.email}
        onVerified={refreshSession}
        onLogout={logout}
      />
    );
  }


  if (invitationToken) {
    return (
      <InvitationAcceptance
        token={invitationToken}
        user={session.user}
        onLogout={logout}
        onAccepted={async () => {
          const nextSession = await refreshSession();
          const destination =
            nextSession?.productAccess?.defaultPath || "/cost-control";
          setInvitationToken("");
          clearInvitationRoute(destination);
        }}
      />
    );
  }

  if (location.pathname === "/accept-invitation") {
    return <InvitationState kind="invalid" />;
  }

  if (!session.organization) {
    return <OrganizationOnboarding session={session} onComplete={refreshSession} />;
  }

  return <AuthenticatedProducts session={session} onSessionChanged={refreshSession} onLogout={logout} />;
}

function AuthenticatedProducts({ session, onSessionChanged, onLogout }) {
  const access = session.productAccess;
  if (!hasAnyProductAccess(access)) {
    return (
      <FullScreenState
        title="Product access unavailable"
        message="BuildSight could not verify access to a customer product for this workspace. Ask an organization owner or administrator to review the organization configuration."
      />
    );
  }

  const defaultPath = access.defaultPath || (access.canAccessCostControl ? "/cost-control" : "/");
  const legacyApplication = (
    <ProductApp
      session={session}
      onSessionChanged={onSessionChanged}
      onLogout={onLogout}
    />
  );
  const costControlApplication = (
    <CostControlErrorBoundary>
      <CostControlRoutes
        session={session}
        onSessionChanged={onSessionChanged}
        onLogout={onLogout}
      />
    </CostControlErrorBoundary>
  );

  return (
    <Routes>
      <Route
        path="/cost-control/*"
        element={access.canAccessCostControl ? costControlApplication : <Navigate replace to="/" />}
      />
      <Route
        path="/opportunities/*"
        element={access.canAccessLegacyOpportunities ? legacyApplication : <Navigate replace to="/cost-control" />}
      />
      <Route
        path="/"
        element={defaultPath === "/cost-control" ? <Navigate replace to="/cost-control" /> : legacyApplication}
      />
      {['/login', '/register', '/forgot-password', '/reset-password', '/verify-email', '/accept-invitation'].map((path) => (
        <Route key={path} path={path} element={<Navigate replace to={defaultPath} />} />
      ))}
      <Route
        path="*"
        element={access.canAccessLegacyOpportunities && !access.canAccessCostControl
          ? legacyApplication
          : <Navigate replace to={defaultPath} />}
      />
    </Routes>
  );
}

function FullScreenState({
  title,
  message,
  loading = false,
  actionLabel,
  onAction,
}) {
  return (
    <div className="state-screen ui">
      <div className="state-card">
        <span className="brand-mark">
          {loading ? <Loader2 className="spinner" size={20} /> : <Building2 size={20} />}
        </span>
        <h1 className="disp">{title}</h1>
        {message && <p>{message}</p>}
        {onAction && (
          <button className="primary-button" type="button" onClick={onAction}>
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  );
}

function AuthGateway({
  pendingVerificationEmail,
  setPendingVerificationEmail,
  onAuthenticated,
  invitationToken,
}) {
  const [route, setRoute] = useState(routeName);
  const [invitationAuth, setInvitationAuth] = useState("intro");

  useEffect(() => {
    const onPopState = () => setRoute(routeName());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    if (invitationToken && route === "login") setInvitationAuth("login");
  }, [invitationToken, route]);

  const privateReviewRouteBlocked =
    IS_STAGING_REVIEW && PRIVATE_REVIEW_BLOCKED_AUTH_ROUTES.has(route);

  useEffect(() => {
    if (!privateReviewRouteBlocked) return;
    window.history.replaceState(
      { ...(window.history.state || {}) },
      "",
      "/login",
    );
    setRoute("login");
  }, [privateReviewRouteBlocked, route]);

  if (privateReviewRouteBlocked) {
    return (
      <LoginPage
        onComplete={onAuthenticated}
        onVerificationRequired={setPendingVerificationEmail}
      />
    );
  }

  if (pendingVerificationEmail && route !== "verify") {
    return (
      <VerificationNotice
        email={pendingVerificationEmail}
        onVerified={async () => {
          setPendingVerificationEmail("");
          navigateAuth("login");
          await onAuthenticated();
        }}
        onLogout={() => {
          setPendingVerificationEmail("");
          navigateAuth("login");
        }}
      />
    );
  }

  if (route === "register") {
    return (
      <RegisterPage
        onComplete={(email) => setPendingVerificationEmail(email)}
        onLogin={() => navigateAuth("login")}
      />
    );
  }
  if (route === "forgot") {
    return <ForgotPasswordPage onBack={() => navigateAuth("login")} />;
  }
  if (route === "reset") {
    return <ResetPasswordPage onComplete={() => navigateAuth("login")} />;
  }
  if (route === "verify") {
    return (
      <VerifyEmailPage
        onComplete={async () => {
          navigateAuth("login");
          await onAuthenticated();
        }}
        onBack={() => navigateAuth("login")}
      />
    );
  }

  if (invitationToken) {
    if (invitationAuth === "login") {
      return (
        <LoginPage
          onComplete={onAuthenticated}
          onVerificationRequired={setPendingVerificationEmail}
          onRegister={
            IS_STAGING_REVIEW
              ? undefined
              : () => setInvitationAuth("register")
          }
          onForgot={
            IS_STAGING_REVIEW
              ? undefined
              : () => navigateAuth("forgot-password")
          }
        />
      );
    }
    if (!IS_STAGING_REVIEW && invitationAuth === "register") {
      return (
        <RegisterPage
          onComplete={(email) => setPendingVerificationEmail(email)}
          onLogin={() => setInvitationAuth("login")}
        />
      );
    }
    return (
      <InvitationHandoff
        onLogin={() => setInvitationAuth("login")}
        onRegister={
          IS_STAGING_REVIEW
            ? undefined
            : () => setInvitationAuth("register")
        }
      />
    );
  }

  if (route === "invitation") return <InvitationState kind="invalid" />;

  return (
    <LoginPage
      onComplete={onAuthenticated}
      onVerificationRequired={setPendingVerificationEmail}
      onRegister={
        IS_STAGING_REVIEW ? undefined : () => navigateAuth("register")
      }
      onForgot={
        IS_STAGING_REVIEW
          ? undefined
          : () => navigateAuth("forgot-password")
      }
    />
  );
}

function AuthFrame({ eyebrow, title, copy, children, footer }) {
  return (
    <div className="auth-shell ui">
      <section className="auth-story">
        <div className="auth-brand">
          <span className="brand-mark">
            <Building2 size={19} />
          </span>
          <div>
            <div className="brand-name">BuildSight</div>
            <div className="brand-subtitle">PROJECT COST CONTROL</div>
          </div>
        </div>
        <div className="auth-story-content">
          <div className="auth-kicker mono">CONNECTED PROJECT FINANCIALS</div>
          <h1 className="disp">Control project costs with confidence.</h1>
          <p>
            Keep project budgets, cost structures, and team decisions in one
            secure organization workspace.
          </p>
        </div>
        <div className="auth-trust mono">
          <ShieldCheck size={14} /> SECURE ORGANIZATION WORKSPACES
        </div>
      </section>
      <main className="auth-main">
        <div className="auth-panel">
          <div className="auth-eyebrow mono">{eyebrow}</div>
          <h2 className="disp">{title}</h2>
          {copy && <p className="auth-copy">{copy}</p>}
          {children}
          {footer && <div className="auth-footer">{footer}</div>}
        </div>
      </main>
    </div>
  );
}

function InvitationHandoff({ onLogin, onRegister }) {
  return (
    <AuthFrame
      eyebrow="WORKSPACE INVITATION"
      title="Join your BuildSight workspace"
      copy={
        onRegister
          ? "Sign in with the email address that received this invitation, or create an account with that address. Your invitation will be waiting after authentication."
          : "Sign in with the private review account supplied by the BuildSight owner. New account registration is disabled in this staging environment."
      }
    >
      <div className="invitation-handoff-actions">
        <button className="primary-button full-button" type="button" onClick={onLogin}>
          Sign in to accept
        </button>
        {onRegister && (
          <button className="secondary-button full-button" type="button" onClick={onRegister}>
            Create an account
          </button>
        )}
      </div>
    </AuthFrame>
  );
}

const INVITATION_STATES = {
  invalid: {
    title: "Invitation not found",
    copy: "This invitation link is invalid or incomplete. Ask an organization owner to send a new invitation.",
  },
  expired: {
    title: "Invitation expired",
    copy: "This invitation has expired. Ask an organization owner to resend it from the Members page.",
  },
  used: {
    title: "Invitation already used",
    copy: "This invitation has already been accepted and cannot be used again.",
  },
  revoked: {
    title: "Invitation revoked",
    copy: "This invitation was revoked by an organization owner and can no longer be accepted.",
  },
  wrong_email: {
    title: "Use the invited email address",
    copy: "Sign out and use the email address that received this invitation.",
  },
  existing_membership: {
    title: "Workspace access already exists",
    copy: "This account already belongs to a workspace, so it cannot accept this invitation.",
  },
  error: {
    title: "Invitation could not be accepted",
    copy: "BuildSight could not complete this invitation. Check your connection and try again.",
  },
};

function InvitationState({ kind, message, onRetry, onLogout }) {
  const state = INVITATION_STATES[kind] || INVITATION_STATES.error;
  return (
    <AuthFrame eyebrow="WORKSPACE INVITATION" title={state.title} copy={message || state.copy}>
      <div className="invitation-handoff-actions">
        {onRetry && (
          <button className="primary-button full-button" type="button" onClick={onRetry}>
            Try again
          </button>
        )}
        {onLogout && (
          <button className="secondary-button full-button" type="button" onClick={onLogout}>
            Sign out
          </button>
        )}
      </div>
    </AuthFrame>
  );
}

function invitationFailure(error) {
  const message = String(error?.message || "");
  if (error?.status === 404) return "invalid";
  if (/expired/i.test(message)) return "expired";
  if (/already been used|already used/i.test(message)) return "used";
  if (/revoked/i.test(message)) return "revoked";
  if (/email address that received|invited email/i.test(message)) return "wrong_email";
  if (/already belongs to a workspace/i.test(message)) return "existing_membership";
  return "error";
}

function InvitationAcceptance({ token, user, onAccepted, onLogout }) {
  const [status, setStatus] = useState("ready");
  const [failure, setFailure] = useState(null);

  const submit = async () => {
    if (status === "loading") return;
    setStatus("loading");
    setFailure(null);
    try {
      await acceptInvitation(token);
      setStatus("accepted");
      await onAccepted();
    } catch (requestError) {
      setFailure({ kind: invitationFailure(requestError), message: requestError.message });
      setStatus("error");
    }
  };

  if (failure) {
    return (
      <InvitationState
        kind={failure.kind}
        message={failure.message}
        onRetry={failure.kind === "error" ? submit : undefined}
        onLogout={["wrong_email", "existing_membership"].includes(failure.kind) ? onLogout : undefined}
      />
    );
  }

  return (
    <AuthFrame
      eyebrow="WORKSPACE INVITATION"
      title="Accept your invitation"
      copy={`Continue as ${user?.email || "your authenticated account"}. BuildSight will verify that this address matches the invitation before granting access.`}
    >
      <button
        className="primary-button full-button"
        type="button"
        disabled={status === "loading" || status === "accepted"}
        onClick={submit}
      >
        {status === "loading" && <Loader2 className="spinner" size={16} />}
        {status === "loading" ? "Accepting invitation…" : status === "accepted" ? "Invitation accepted" : "Accept invitation"}
      </button>
    </AuthFrame>
  );
}

function LoginPage({
  onComplete,
  onVerificationRequired,
  onRegister,
  onForgot,
}) {
  const [values, setValues] = useState({ email: "", password: "" });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/auth/login/", { method: "POST", body: values });
      await onComplete();
    } catch (requestError) {
      if (requestError.status === 403 && /verif/i.test(requestError.message)) {
        onVerificationRequired(values.email);
        return;
      }
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow={IS_STAGING_REVIEW ? "PRIVATE CLIENT REVIEW" : "WELCOME BACK"}
      title={
        IS_STAGING_REVIEW
          ? "Sign in to the staging review"
          : "Sign in to your workspace"
      }
      copy={
        IS_STAGING_REVIEW
          ? "Use the review account supplied privately by the BuildSight owner. Self-registration and password recovery are disabled for this synthetic-data environment."
          : undefined
      }
      footer={
        onRegister ? (
          <>
            New to BuildSight?{" "}
            <button className="text-button" type="button" onClick={onRegister}>
              Create an account
            </button>
          </>
        ) : undefined
      }
    >
      <form className="auth-form" onSubmit={submit}>
        <TextInput
          label="Work email"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={(value) => setValues({ ...values, email: value })}
          required
        />
        <TextInput
          label="Password"
          type="password"
          autoComplete="current-password"
          value={values.password}
          onChange={(value) => setValues({ ...values, password: value })}
          required
        />
        {onForgot && (
          <button className="forgot-link" type="button" onClick={onForgot}>
            Forgot password?
          </button>
        )}
        <FormError message={error} />
        <SubmitButton submitting={submitting}>Sign in</SubmitButton>
      </form>
    </AuthFrame>
  );
}

function RegisterPage({ onComplete, onLogin }) {
  const [values, setValues] = useState({
    first_name: "",
    last_name: "",
    email: "",
    password: "",
    password_confirm: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setErrors({});
    if (values.password !== values.password_confirm) {
      setErrors({ password_confirm: "Passwords do not match." });
      return;
    }
    setSubmitting(true);
    try {
      await api("/api/auth/register/", {
        method: "POST",
        body: {
          first_name: values.first_name,
          last_name: values.last_name,
          email: values.email,
          password: values.password,
        },
      });
      onComplete(values.email);
    } catch (requestError) {
      setError(requestError.message);
      setErrors(fieldErrors(requestError));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="START YOUR WORKSPACE"
      title="Create your account"
      copy="Use your work email. You will verify it before creating a company workspace."
      footer={
        <>
          Already have an account?{" "}
          <button className="text-button" type="button" onClick={onLogin}>
            Sign in
          </button>
        </>
      }
    >
      <form className="auth-form" onSubmit={submit}>
        <div className="auth-name-grid">
          <TextInput
            label="First name"
            autoComplete="given-name"
            value={values.first_name}
            onChange={(value) => setValues({ ...values, first_name: value })}
            error={errors.first_name}
            required
          />
          <TextInput
            label="Last name"
            autoComplete="family-name"
            value={values.last_name}
            onChange={(value) => setValues({ ...values, last_name: value })}
            error={errors.last_name}
            required
          />
        </div>
        <TextInput
          label="Work email"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={(value) => setValues({ ...values, email: value })}
          error={errors.email}
          required
        />
        <TextInput
          label="Password"
          type="password"
          autoComplete="new-password"
          value={values.password}
          onChange={(value) => setValues({ ...values, password: value })}
          error={errors.password}
          hint="Use at least 12 characters."
          minLength={12}
          required
        />
        <TextInput
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          value={values.password_confirm}
          onChange={(value) =>
            setValues({ ...values, password_confirm: value })
          }
          error={errors.password_confirm}
          minLength={12}
          required
        />
        <FormError message={error} />
        <SubmitButton submitting={submitting}>Create account</SubmitButton>
      </form>
    </AuthFrame>
  );
}

function ForgotPasswordPage({ onBack }) {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/auth/forgot-password/", {
        method: "POST",
        body: { email },
      });
      setSent(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="ACCOUNT RECOVERY"
      title={sent ? "Check your inbox" : "Reset your password"}
      copy={
        sent
          ? "If an account exists for that address, a reset link is on its way."
          : "Enter your work email and we will send a secure reset link."
      }
      footer={
        <button className="text-button with-icon" type="button" onClick={onBack}>
          <ArrowLeft size={14} /> Back to sign in
        </button>
      }
    >
      {!sent && (
        <form className="auth-form" onSubmit={submit}>
          <TextInput
            label="Work email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={setEmail}
            required
          />
          <FormError message={error} />
          <SubmitButton submitting={submitting}>Send reset link</SubmitButton>
        </form>
      )}
      {sent && (
        <div className="auth-success" role="status">
          <Mail size={22} />
          <span>For security, this message is the same for every address.</span>
        </div>
      )}
    </AuthFrame>
  );
}

function ResetPasswordPage({ onComplete }) {
  const token = new URLSearchParams(window.location.search).get("token") || "";
  const [values, setValues] = useState({ password: "", password_confirm: "" });
  const [submitting, setSubmitting] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    if (values.password !== values.password_confirm) {
      setError("Passwords do not match.");
      return;
    }
    if (!token) {
      setError("This reset link is incomplete. Request a new one.");
      return;
    }
    setSubmitting(true);
    try {
      await api("/api/auth/reset-password/", {
        method: "POST",
        body: { token, password: values.password },
      });
      setComplete(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="ACCOUNT RECOVERY"
      title={complete ? "Password updated" : "Choose a new password"}
      copy={
        complete
          ? "Your new password is ready. Sign in to continue."
          : "Use a unique password with at least 12 characters."
      }
    >
      {complete ? (
        <button className="primary-button full-button" type="button" onClick={onComplete}>
          Return to sign in
        </button>
      ) : (
        <form className="auth-form" onSubmit={submit}>
          <TextInput
            label="New password"
            type="password"
            autoComplete="new-password"
            value={values.password}
            onChange={(value) => setValues({ ...values, password: value })}
            minLength={12}
            required
          />
          <TextInput
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            value={values.password_confirm}
            onChange={(value) =>
              setValues({ ...values, password_confirm: value })
            }
            minLength={12}
            required
          />
          <FormError message={error} />
          <SubmitButton submitting={submitting}>Update password</SubmitButton>
        </form>
      )}
    </AuthFrame>
  );
}

function VerifyEmailPage({ onComplete, onBack }) {
  const token = new URLSearchParams(window.location.search).get("token") || "";
  const [status, setStatus] = useState("ready");
  const [error, setError] = useState("");

  const verify = async () => {
    if (!token) {
      setError("This verification link is incomplete. Request a new email.");
      return;
    }
    setStatus("loading");
    setError("");
    try {
      await api("/api/auth/verify-email/", {
        method: "POST",
        body: { token },
      });
      setStatus("complete");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("ready");
    }
  };

  return (
    <AuthFrame
      eyebrow="VERIFY YOUR EMAIL"
      title={status === "complete" ? "Email verified" : "Confirm your address"}
      copy={
        status === "complete"
          ? "Your account is verified and ready."
          : "Confirm this email address before entering a company workspace."
      }
      footer={
        status !== "complete" && (
          <button className="text-button with-icon" type="button" onClick={onBack}>
            <ArrowLeft size={14} /> Back to sign in
          </button>
        )
      }
    >
      <FormError message={error} />
      {status === "complete" ? (
        <button className="primary-button full-button" type="button" onClick={onComplete}>
          Continue to BuildSight
        </button>
      ) : (
        <button
          className="primary-button full-button"
          type="button"
          onClick={verify}
          disabled={status === "loading"}
        >
          {status === "loading" && <Loader2 className="spinner" size={16} />}
          Verify email
        </button>
      )}
    </AuthFrame>
  );
}

function VerificationNotice({ email, onVerified, onLogout }) {
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const resend = async () => {
    setSubmitting(true);
    setError("");
    setMessage("");
    try {
      await api("/api/auth/resend-verification/", {
        method: "POST",
        body: email ? { email } : {},
      });
      setMessage("A new verification email has been sent.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="ONE MORE STEP"
      title="Check your email"
      copy={`We sent a verification link to ${email || "your email address"}. Open it to secure your account.`}
      footer={
        <button className="text-button" type="button" onClick={onLogout}>
          Use a different account
        </button>
      }
    >
      <div className="verification-icon">
        <Mail size={25} />
      </div>
      {message && <div className="success-panel">{message}</div>}
      <FormError message={error} />
      <button
        className="secondary-button full-button"
        type="button"
        onClick={resend}
        disabled={submitting}
      >
        {submitting && <Loader2 className="spinner" size={16} />}
        Resend verification email
      </button>
      <button className="text-button refresh-session" type="button" onClick={onVerified}>
        I have verified my email
      </button>
    </AuthFrame>
  );
}

function OrganizationOnboarding({ session, onComplete }) {
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/organizations/", {
        method: "POST",
        body: {
          name: name.trim(),
          timezone_name:
            Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
        },
      });
      await onComplete();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="onboarding-shell ui">
      <div className="onboarding-card">
        <span className="brand-mark">
          <Building2 size={20} />
        </span>
        <div className="auth-eyebrow mono">ORGANIZATION SETUP</div>
        <h1 className="disp">Create your company workspace</h1>
        <p>
          Projects, budgets, and workspace activity stay inside this secure
          organization. You will begin as the Organization Owner.
        </p>
        <form className="auth-form" onSubmit={submit}>
          <TextInput
            label="Company name"
            value={name}
            onChange={setName}
            placeholder="Example Development Company"
            autoComplete="organization"
            required
          />
          <div className="identity-note">
            <Mail size={15} /> Signed in as {session.user?.email}
          </div>
          <FormError message={error} />
          <SubmitButton submitting={submitting}>
            Create workspace
          </SubmitButton>
        </form>
      </div>
    </div>
  );
}

function TextInput({
  label,
  error,
  hint,
  onChange,
  value,
  type = "text",
  ...inputProps
}) {
  const id = `input-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <label className="text-input" htmlFor={id}>
      <span className="field-label">{label.toUpperCase()}</span>
      <input
        id={id}
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={Boolean(error)}
        aria-describedby={error || hint ? `${id}-help` : undefined}
        {...inputProps}
      />
      {(error || hint) && (
        <span id={`${id}-help`} className={error ? "field-error" : "field-hint"}>
          {error || hint}
        </span>
      )}
    </label>
  );
}

function FormError({ message }) {
  if (!message) return null;
  return (
    <div className="form-error" role="alert">
      <AlertTriangle size={16} />
      <span>{message}</span>
    </div>
  );
}

function SubmitButton({ submitting, children }) {
  return (
    <button
      className="primary-button full-button"
      type="submit"
      disabled={submitting}
    >
      {submitting && <Loader2 className="spinner" size={16} />}
      {children}
    </button>
  );
}

function ProductApp({ session, onSessionChanged, onLogout }) {
  const [view, setView] = useState("list");
  const [opportunities, setOpportunities] = useState([]);
  const [selected, setSelected] = useState(null);
  const [listStatus, setListStatus] = useState("loading");
  const [listError, setListError] = useState("");
  const [pagination, setPagination] = useState(() =>
    opportunitySearchPage({}, 1),
  );
  const [dashboard, setDashboard] = useState(EMPTY_DASHBOARD);
  const [dashboardStatus, setDashboardStatus] = useState("loading");
  const [dashboardError, setDashboardError] = useState("");
  const [memberships, setMemberships] = useState([]);
  const [membershipStatus, setMembershipStatus] = useState("loading");
  const [membershipError, setMembershipError] = useState("");
  const [opportunityQuery, setOpportunityQuery] = useState(() =>
    opportunityQueryFromUrl(),
  );
  const opportunityQueryRef = useRef(opportunityQuery);
  const listRequestRef = useRef(0);
  const dashboardRequestRef = useRef(0);
  const membershipRequestRef = useRef(0);
  const readOnly = isViewerRole(session.role);

  const loadOpportunities = async (values = opportunityQueryRef.current) => {
    const requestId = listRequestRef.current + 1;
    listRequestRef.current = requestId;
    setListStatus("loading");
    setListError("");
    try {
      const payload = await listOpportunitySearch(
        opportunityQueryParameters(values),
      );
      if (requestId !== listRequestRef.current) return;
      const page = opportunitySearchPage(payload, values.page);
      setOpportunities(page.results);
      setPagination(page);
      setListStatus("ready");
    } catch (requestError) {
      if (requestId !== listRequestRef.current) return;
      if (requestError.status === 401) {
        await onSessionChanged();
        return;
      }
      const pageError =
        requestError.details?.page ??
        requestError.details?.errors?.page ??
        requestError.details?.error?.page;
      if (requestError.status === 400 && values.page > 1 && pageError) {
        const firstPage = normalizeOpportunityQuery({
          ...values,
          page: 1,
        });
        opportunityQueryRef.current = firstPage;
        writeOpportunityQueryUrl(firstPage, "replace");
        setOpportunityQuery(firstPage);
        return;
      }
      setListError(requestError.message);
      setListStatus("error");
    }
  };

  const loadDashboard = async () => {
    const requestId = dashboardRequestRef.current + 1;
    dashboardRequestRef.current = requestId;
    setDashboardStatus("loading");
    setDashboardError("");
    try {
      const payload = await getDashboardSummary();
      if (requestId !== dashboardRequestRef.current) return;
      setDashboard(normalizeDashboard(payload));
      setDashboardStatus("ready");
    } catch (requestError) {
      if (requestId !== dashboardRequestRef.current) return;
      if (requestError.status === 401) {
        await onSessionChanged();
        return;
      }
      setDashboardError(requestError.message);
      setDashboardStatus("error");
    }
  };

  const loadMemberships = async () => {
    const requestId = membershipRequestRef.current + 1;
    membershipRequestRef.current = requestId;
    setMembershipStatus("loading");
    setMembershipError("");
    try {
      const payload = await listMemberships();
      if (requestId !== membershipRequestRef.current) return;
      setMemberships(
        membershipList(payload).filter((membership) => membership.isActive),
      );
      setMembershipStatus("ready");
    } catch (requestError) {
      if (requestId !== membershipRequestRef.current) return;
      setMemberships([]);
      setMembershipError(
        requestError.message ||
          "Workspace member filters could not be loaded.",
      );
      setMembershipStatus("error");
    }
  };

  useEffect(() => {
    writeOpportunityQueryUrl(opportunityQueryRef.current, "replace");
    loadDashboard();
    loadMemberships();
  }, []);

  useEffect(() => {
    loadOpportunities(opportunityQuery);
  }, [JSON.stringify(opportunityQuery)]);

  useEffect(() => {
    const restoreQuery = () => {
      const restored = opportunityQueryFromUrl();
      listRequestRef.current += 1;
      opportunityQueryRef.current = restored;
      setOpportunityQuery(restored);
    };
    window.addEventListener("popstate", restoreQuery);
    return () => window.removeEventListener("popstate", restoreQuery);
  }, []);

  const changeOpportunityQuery = (
    changes,
    { resetPage = true, mode = "push" } = {},
  ) => {
    const next = normalizeOpportunityQuery({
      ...opportunityQueryRef.current,
      ...changes,
      page: resetPage
        ? 1
        : (changes.page ?? opportunityQueryRef.current.page),
    });
    const currentKey = JSON.stringify(opportunityQueryRef.current);
    const nextKey = JSON.stringify(next);
    if (currentKey === nextKey) return;
    listRequestRef.current += 1;
    opportunityQueryRef.current = next;
    writeOpportunityQueryUrl(next, mode);
    setOpportunityQuery(next);
  };

  const refreshDashboard = () => {
    loadDashboard();
    loadMemberships();
  };

  const refreshAll = () => {
    refreshDashboard();
    loadOpportunities(opportunityQueryRef.current);
  };

  const openOpportunity = async (opportunity) => {
    setSelected(opportunity);
    setView("opening");
    try {
      const payload = await api(`/api/opportunities/${opportunity.id}/`);
      const detailed = normalizeOpportunity(payload);
      setSelected(detailed);
      setOpportunities((current) =>
        current.map((item) => (item.id === detailed.id ? detailed : item)),
      );
      setView("workspace");
    } catch (requestError) {
      setListError(requestError.message);
      setListStatus("error");
      setView("list");
    }
  };

  const saveOpportunity = (opportunity) => {
    setSelected(opportunity);
    setOpportunities((current) => {
      const exists = current.some((item) => item.id === opportunity.id);
      return exists
        ? current.map((item) =>
            item.id === opportunity.id ? opportunity : item,
          )
        : [opportunity, ...current];
    });
    setView("workspace");
  };

  if (view === "new") {
    return (
      <ParcelEditor
        mode="create"
        onCancel={() => setView("list")}
        onSaved={saveOpportunity}
      />
    );
  }

  if (view === "opening") {
    return <FullScreenState title="Opening opportunity" loading />;
  }

  if (view === "edit" && selected) {
    return (
      <ParcelEditor
        mode="edit"
        opportunity={selected}
        onCancel={() => setView("workspace")}
        onSaved={saveOpportunity}
      />
    );
  }

  if (view === "workspace" && selected) {
    return (
      <OpportunityWorkspace
        key={selected.id}
        opportunity={selected}
        organization={session.organization}
        user={session.user}
        role={session.role}
        readOnly={readOnly || selected.status === "archived"}
        documentUploadsEnabled={session.document_uploads_enabled !== false}
        onBack={() => {
          setView("list");
          refreshAll();
        }}
        onEdit={() => {
          if (selected.status !== "archived") setView("edit");
        }}
        onChanged={saveOpportunity}
      />
    );
  }

  return (
    <OpportunityDashboard
      session={session}
      dashboard={dashboard}
      dashboardStatus={dashboardStatus}
      dashboardError={dashboardError}
      opportunities={opportunities}
      pagination={pagination}
      status={listStatus}
      error={listError}
      query={opportunityQuery}
      memberships={memberships}
      membershipStatus={membershipStatus}
      membershipError={membershipError}
      readOnly={readOnly}
      onDashboardRetry={loadDashboard}
      onMembershipRetry={loadMemberships}
      onRetry={() => loadOpportunities(opportunityQueryRef.current)}
      onRefresh={refreshAll}
      onQueryChange={changeOpportunityQuery}
      onNew={() => setView("new")}
      onOpen={openOpportunity}
      onLogout={onLogout}
    />
  );
}

function OpportunityDashboard({
  session,
  dashboard,
  dashboardStatus,
  dashboardError,
  opportunities,
  pagination,
  status,
  error,
  query,
  memberships,
  membershipStatus,
  membershipError,
  readOnly,
  onDashboardRetry,
  onMembershipRetry,
  onRetry,
  onRefresh,
  onQueryChange,
  onNew,
  onOpen,
  onLogout,
}) {
  const [searchDraft, setSearchDraft] = useState(query.q);
  const [reportsOpen, setReportsOpen] = useState(false);
  const timezone = timezoneName(session.organization);
  const hasQuery = Object.entries(query).some(
    ([key, value]) =>
      !["ordering", "page"].includes(key) &&
      value !== OPPORTUNITY_QUERY_DEFAULTS[key],
  );

  useEffect(() => {
    setSearchDraft(query.q);
  }, [query.q]);

  const submitSearch = (event) => {
    event.preventDefault();
    onQueryChange({ q: searchDraft });
  };

  return (
    <div className="dashboard-shell ui">
      <DashboardHeader session={session} onLogout={onLogout} />
      <main className="dashboard-main">
        <div className="dashboard-heading">
          <div>
            <div className="page-eyebrow mono">DEVELOPMENT PIPELINE</div>
            <h1 className="disp">Saved opportunities</h1>
            <p>
              Open a parcel to review its data and move through the nine-stage
              development workflow.
            </p>
          </div>
          <div className="dashboard-heading-actions">
            <button
              className="secondary-button"
              type="button"
              onClick={() => setReportsOpen(true)}
            >
              <FileDown size={17} /> Reports &amp; exports
            </button>
            {!readOnly && (
              <button className="primary-button" type="button" onClick={onNew}>
                <Plus size={17} /> New opportunity
              </button>
            )}
          </div>
        </div>

        {readOnly && <ReadOnlyBanner />}

        <DashboardOverview
          dashboard={dashboard}
          status={dashboardStatus}
          error={dashboardError}
          timezone={timezone}
          onRetry={onDashboardRetry}
        />

        <section
          className="opportunity-explorer"
          aria-labelledby="opportunity-explorer-title"
        >
          <div className="opportunity-list-heading">
            <div>
              <div className="card-eyebrow mono">OPPORTUNITY EXPLORER</div>
              <h2 id="opportunity-explorer-title" className="disp">
                Search the pipeline
              </h2>
              <p>
                {status === "ready"
                  ? `${pagination.count} ${
                      pagination.count === 1
                        ? "opportunity"
                        : "opportunities"
                    } in this result set.`
                  : status === "loading"
                    ? "Loading the current result set."
                    : "Result count unavailable."}
              </p>
            </div>
            <button
              className="icon-button"
              type="button"
              onClick={onRefresh}
              disabled={status === "loading" || dashboardStatus === "loading"}
              aria-label="Refresh opportunities and dashboard"
            >
              <RefreshCcw
                size={16}
                className={
                  status === "loading" || dashboardStatus === "loading"
                    ? "spinner"
                    : ""
                }
              />
              <span>Refresh</span>
            </button>
          </div>

          <form className="list-toolbar" role="search" onSubmit={submitSearch}>
            <label className="search-control">
              <Search size={16} aria-hidden="true" />
              <span className="sr-only">Search opportunities</span>
              <input
                type="search"
                placeholder="Search name, code, parcel, address, APN, market, or member"
                value={searchDraft}
                onChange={(event) => setSearchDraft(event.target.value)}
              />
            </label>
            <button
              className="secondary-button"
              type="submit"
              disabled={status === "loading" && searchDraft === query.q}
            >
              <Search size={15} /> Search
            </button>
          </form>

          <OpportunityFilters
            query={query}
            memberships={memberships}
            membershipStatus={membershipStatus}
            membershipError={membershipError}
            hasQuery={hasQuery}
            onChange={onQueryChange}
            onMembershipRetry={onMembershipRetry}
          />

          <div className="opportunity-results" aria-live="polite">
            {status === "loading" && (
              <InlineState title="Loading opportunities" loading />
            )}
            {status === "error" && (
              <InlineState
                title="Opportunities could not be loaded"
                message={error}
                actionLabel="Try again"
                onAction={onRetry}
              />
            )}
            {status === "ready" && pagination.count === 0 && !hasQuery && (
              <InlineState
                Icon={MapPin}
                title="No opportunities yet"
                message={
                  readOnly
                    ? "An Organization Owner or Team Member can add the first parcel."
                    : "Create the first parcel to start your development pipeline."
                }
                actionLabel={readOnly ? undefined : "Create opportunity"}
                onAction={readOnly ? undefined : onNew}
              />
            )}
            {status === "ready" && pagination.count === 0 && hasQuery && (
              <InlineState
                Icon={Search}
                title="No matching opportunities"
                message="Clear a filter or try another search term."
              />
            )}
            {status === "ready" && opportunities.length > 0 && (
              <>
                <div className="opportunity-grid">
                  {opportunities.map((opportunity) => (
                    <OpportunityCard
                      key={opportunity.id}
                      opportunity={opportunity}
                      onOpen={() => onOpen(opportunity)}
                    />
                  ))}
                </div>
                <OpportunityPagination
                  pagination={pagination}
                  onPage={(page) =>
                    onQueryChange(
                      { page },
                      { resetPage: false },
                    )
                  }
                />
              </>
            )}
          </div>
        </section>
      </main>
      {reportsOpen && (
        <ReportExportDrawer
          query={query}
          resultCount={status === "ready" ? pagination.count : null}
          canCreate={!readOnly}
          onClose={() => setReportsOpen(false)}
        />
      )}
    </div>
  );
}

function DashboardOverview({ dashboard, status, error, timezone, onRetry }) {
  if (status === "loading") {
    return (
      <section className="dashboard-overview" aria-label="Workspace dashboard">
        <InlineState title="Loading workspace dashboard" loading />
      </section>
    );
  }

  if (status === "error") {
    return (
      <section className="dashboard-overview" aria-label="Workspace dashboard">
        <InlineState
          title="Dashboard could not be loaded"
          message={error}
          actionLabel="Try again"
          onAction={onRetry}
        />
      </section>
    );
  }

  const summary = dashboard.summary;
  const stageCounts = new Map(
    dashboard.opportunitiesByStage.map((item) => [
      safeWholeNumber(item.sequence),
      safeWholeNumber(item.count),
    ]),
  );

  return (
    <section className="dashboard-overview" aria-labelledby="dashboard-title">
      <div className="dashboard-section-heading">
        <div>
          <div className="card-eyebrow mono">WORKSPACE OVERVIEW</div>
          <h2 id="dashboard-title" className="disp">
            Development dashboard
          </h2>
        </div>
        <span className="dashboard-scope mono">
          CURRENT PIPELINE - TENANT PRIVATE
        </span>
      </div>

      <div className="dashboard-summary-grid">
        <DashboardMetric
          testId="dashboard-total-opportunities"
          Icon={MapPin}
          label="Current pipeline"
          value={summary.totalOpportunities}
          qualifier="Non-archived opportunities"
        />
        <DashboardMetric
          testId="dashboard-asking-pipeline"
          Icon={TrendingUp}
          label="Asking-price pipeline"
          value={decimalCurrency(summary.askingPricePipeline)}
          qualifier="Projected - asking prices"
        />
        <DashboardMetric
          testId="dashboard-approved-cost"
          Icon={Landmark}
          label="Project cost"
          value={decimalCurrency(summary.approvedProjectCost)}
          qualifier="Approved scenarios only"
        />
        <DashboardMetric
          testId="dashboard-approved-profit"
          Icon={CheckCircle2}
          label="Projected profit"
          value={decimalCurrency(summary.approvedProjectedProfit)}
          qualifier="Approved scenarios only"
        />
        <DashboardMetric
          testId="dashboard-pending-approvals"
          Icon={ShieldCheck}
          label="Pending approvals"
          value={summary.pendingApprovalCount}
          qualifier="Owner review queue"
        />
        <DashboardMetric
          testId="dashboard-overdue-tasks"
          Icon={CalendarClock}
          label="Overdue tasks"
          value={summary.overdueTaskCount}
          qualifier="Open action items"
          warning={summary.overdueTaskCount > 0}
        />
        <DashboardMetric
          testId="dashboard-ai-usage"
          Icon={Gauge}
          label="AI analyses this month"
          value={summary.aiAnalysesUsed}
          qualifier={`${summary.aiAllowanceRemaining} allowance remaining`}
        />
      </div>

      <div className="dashboard-breakdown-grid">
        <section
          className="dashboard-panel dashboard-stage-panel"
          aria-labelledby="stage-breakdown-title"
        >
          <div className="dashboard-panel-heading">
            <div>
              <span className="mono">WORKFLOW DISTRIBUTION</span>
              <h3 id="stage-breakdown-title">Opportunities by stage</h3>
            </div>
            <strong>{summary.totalOpportunities}</strong>
          </div>
          <ol className="dashboard-stage-list">
            {STAGES.map((stage, index) => {
              const count = stageCounts.get(index + 1) || 0;
              return (
                <li key={stage.key}>
                  <span className="dashboard-stage-number mono">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span>{stage.label}</span>
                  <strong>{count}</strong>
                </li>
              );
            })}
          </ol>
        </section>

        <section
          className="dashboard-panel"
          aria-labelledby="status-breakdown-title"
        >
          <div className="dashboard-panel-heading">
            <div>
              <span className="mono">PIPELINE STATUS</span>
              <h3 id="status-breakdown-title">Opportunities by status</h3>
            </div>
          </div>
          <div className="dashboard-status-list">
            {dashboard.opportunitiesByStatus.length ? (
              dashboard.opportunitiesByStatus.map((item) => (
                <div key={item.status}>
                  <span className={`status-marker status-${item.status}`} />
                  <span>{item.label || item.status}</span>
                  <strong>{safeWholeNumber(item.count)}</strong>
                </div>
              ))
            ) : (
              <p className="dashboard-empty-copy">
                No current pipeline statuses yet.
              </p>
            )}
          </div>

          <DashboardQueue
            title="Pending approvals"
            empty="No stages are waiting for Owner approval."
            total={summary.pendingApprovalCount}
            itemLabel="approvals"
            items={dashboard.pendingApprovals}
            renderItem={(item) => (
              <>
                <strong>{item.opportunity_name || "Saved opportunity"}</strong>
                <span>{item.stage_name || "Workflow stage"}</span>
                <small>
                  Requested by {item.requested_by_email || "a team member"}
                  {item.requested_at
                    ? ` - ${formatZonedDateTime(item.requested_at, timezone)}`
                    : ""}
                </small>
              </>
            )}
          />

          <DashboardQueue
            title="Overdue tasks"
            empty="No tasks are overdue."
            total={summary.overdueTaskCount}
            itemLabel="tasks"
            warning
            items={dashboard.overdueTasks}
            renderItem={(item) => (
              <>
                <strong>{item.title || "Saved task"}</strong>
                <span>{item.opportunity_name || "Saved opportunity"}</span>
                <small>
                  {item.assignee_email || "Unassigned"}
                  {item.due_at
                    ? ` - Due ${formatZonedDateTime(item.due_at, timezone)}`
                    : ""}
                </small>
              </>
            )}
          />
        </section>
      </div>

      <section
        className="dashboard-panel dashboard-activity-panel"
        aria-labelledby="recent-activity-title"
      >
        <div className="dashboard-panel-heading">
          <div>
            <span className="mono">AUDIT TRAIL</span>
            <h3 id="recent-activity-title">Recent opportunity activity</h3>
          </div>
        </div>
        {dashboard.recentActivity.length ? (
          <ol className="dashboard-activity-list">
            {dashboard.recentActivity.map((item) => (
              <li key={item.id}>
                <span className="activity-dot" aria-hidden="true" />
                <div>
                  <strong>
                    {item.description || "Opportunity activity recorded."}
                  </strong>
                  <span>
                    {item.opportunity_name
                      ? `${item.opportunity_name} - `
                      : ""}
                    {item.actor_email || "System"}
                    {item.occurred_at
                      ? ` - ${formatZonedDateTime(item.occurred_at, timezone)}`
                      : ""}
                  </span>
                </div>
                <small className="mono">
                  {String(item.event_type || "opportunity.activity")
                    .replace(/[._]/g, " ")
                    .toUpperCase()}
                </small>
              </li>
            ))}
          </ol>
        ) : (
          <p className="dashboard-empty-copy">
            Recent opportunity activity will appear here.
          </p>
        )}
      </section>
    </section>
  );
}

function DashboardMetric({
  Icon,
  label,
  value,
  qualifier,
  warning = false,
  testId,
}) {
  return (
    <article
      className={`dashboard-metric ${warning ? "warning" : ""}`}
      data-testid={testId}
    >
      <span className="dashboard-metric-icon">
        <Icon size={17} />
      </span>
      <span className="mono">{label.toUpperCase()}</span>
      <strong className="disp">{value}</strong>
      <small>{qualifier}</small>
    </article>
  );
}

function DashboardQueue({
  title,
  empty,
  items,
  total = items.length,
  itemLabel = "items",
  renderItem,
  warning = false,
}) {
  const visibleItems = items.slice(0, 5);
  const authoritativeTotal = Math.max(safeWholeNumber(total), items.length);
  return (
    <section className={`dashboard-queue ${warning ? "warning" : ""}`}>
      <div className="dashboard-queue-heading">
        <h4>{title}</h4>
        <span className="mono">{authoritativeTotal}</span>
      </div>
      {visibleItems.length ? (
        <ol>
          {visibleItems.map((item) => (
            <li key={item.id}>{renderItem(item)}</li>
          ))}
        </ol>
      ) : (
        <p className="dashboard-empty-copy">
          {authoritativeTotal
            ? `${authoritativeTotal} ${itemLabel} are recorded, but their details are not currently available.`
            : empty}
        </p>
      )}
      {authoritativeTotal > visibleItems.length &&
        visibleItems.length > 0 && (
          <p className="dashboard-queue-count mono">
            SHOWING {visibleItems.length} OF {authoritativeTotal}{" "}
            {itemLabel.toUpperCase()}
          </p>
        )}
    </section>
  );
}

function OpportunityFilters({
  query,
  memberships,
  membershipStatus,
  membershipError,
  hasQuery,
  onChange,
  onMembershipRetry,
}) {
  const [stateDraft, setStateDraft] = useState(query.state);
  const update = (key) => (event) => onChange({ [key]: event.target.value });

  useEffect(() => {
    setStateDraft(query.state);
  }, [query.state]);

  const updateStateDraft = (event) => {
    const next = event.target.value
      .toUpperCase()
      .replace(/[^A-Z]/g, "")
      .slice(0, 2);
    setStateDraft(next);
    if (next === "" || next.length === 2) {
      onChange({ state: next });
    }
  };

  return (
    <fieldset className="opportunity-filter-panel">
      <legend>Filter and sort opportunities</legend>
      <div className="opportunity-filter-grid">
        <DashboardFilter label="Workflow stage">
          <select value={query.stage} onChange={update("stage")}>
            <option value="">All stages</option>
            {STAGES.map((stage, index) => (
              <option key={stage.key} value={index + 1}>
                {index + 1}. {stage.label}
              </option>
            ))}
          </select>
        </DashboardFilter>
        <DashboardFilter label="Opportunity status">
          <select value={query.status} onChange={update("status")}>
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
          </select>
        </DashboardFilter>
        <DashboardFilter label="Strategy">
          <select value={query.strategy} onChange={update("strategy")}>
            <option value="">Rent or sell</option>
            <option value="rent">Rent</option>
            <option value="sell">Sell</option>
          </select>
        </DashboardFilter>
        <DashboardFilter label="Archive status">
          <select
            value={query.archiveState}
            onChange={update("archiveState")}
          >
            <option value="active">Current pipeline records</option>
            <option value="archived">Archived records</option>
            <option value="all">Current and archived</option>
          </select>
        </DashboardFilter>
        <DashboardFilter label="State">
          <input
            value={stateDraft}
            maxLength={2}
            placeholder="SC"
            pattern="[A-Za-z]{2}"
            autoCapitalize="characters"
            aria-label="State"
            aria-describedby="opportunity-state-filter-hint"
            onChange={updateStateDraft}
          />
          <small
            id="opportunity-state-filter-hint"
            className="dashboard-filter-hint"
            aria-live="polite"
          >
            {stateDraft.length === 1
              ? "Enter the second letter to apply this filter."
              : "Enter a two-letter US state code."}
          </small>
        </DashboardFilter>
        <DashboardFilter label="County or jurisdiction">
          <input
            value={query.county}
            placeholder="York"
            onChange={update("county")}
          />
        </DashboardFilter>
        <DashboardFilter label="Opportunity owner">
          <select
            value={query.owner}
            disabled={membershipStatus !== "ready"}
            onChange={update("owner")}
          >
            <option value="">All owners</option>
            {memberships.map((membership) => (
              <option key={membership.id} value={membership.id}>
                {membership.name}
              </option>
            ))}
          </select>
        </DashboardFilter>
        <DashboardFilter label="Assigned member">
          <select
            value={query.assigned}
            disabled={membershipStatus !== "ready"}
            onChange={update("assigned")}
          >
            <option value="">Anyone</option>
            {memberships.map((membership) => (
              <option key={membership.id} value={membership.id}>
                {membership.name}
              </option>
            ))}
          </select>
        </DashboardFilter>
        <DashboardFilter label="Approval state">
          <select
            value={query.approvalState}
            onChange={update("approvalState")}
          >
            <option value="">Any approval state</option>
            <option value="not_required">Not required</option>
            <option value="editing">Editing</option>
            <option value="requested">Requested</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="stale">Stale</option>
          </select>
        </DashboardFilter>
        <DashboardFilter label="Created from">
          <input
            type="date"
            value={query.createdFrom}
            onChange={update("createdFrom")}
          />
        </DashboardFilter>
        <DashboardFilter label="Created to">
          <input
            type="date"
            value={query.createdTo}
            onChange={update("createdTo")}
          />
        </DashboardFilter>
        <DashboardFilter label="Target from">
          <input
            type="date"
            value={query.targetFrom}
            onChange={update("targetFrom")}
          />
        </DashboardFilter>
        <DashboardFilter label="Target to">
          <input
            type="date"
            value={query.targetTo}
            onChange={update("targetTo")}
          />
        </DashboardFilter>
        <DashboardFilter label="Sort opportunities" wide>
          <select value={query.ordering} onChange={update("ordering")}>
            {OPPORTUNITY_SORT_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </DashboardFilter>
        {membershipStatus === "loading" && (
          <div className="member-filter-state" role="status">
            <Loader2 className="spinner" size={14} />
            <span>Loading workspace member filters</span>
          </div>
        )}
        {membershipStatus === "error" && (
          <div className="member-filter-state error" role="alert">
            <AlertTriangle size={15} />
            <span>
              {membershipError ||
                "Workspace member filters could not be loaded."}
            </span>
            <button
              className="text-button"
              type="button"
              onClick={onMembershipRetry}
            >
              Retry member filters
            </button>
          </div>
        )}
      </div>
      <div className="opportunity-filter-actions">
        <span className="mono">
          {hasQuery
            ? "FILTERED RESULTS"
            : query.ordering !== OPPORTUNITY_QUERY_DEFAULTS.ordering
              ? "SORTED RESULTS"
              : "CURRENT PIPELINE DEFAULT"}
        </span>
        <button
          className="text-button"
          type="button"
          disabled={!hasQuery && query.ordering === "-updated_at"}
          onClick={() => onChange({ ...OPPORTUNITY_QUERY_DEFAULTS })}
        >
          <X size={14} /> Clear filters
        </button>
      </div>
    </fieldset>
  );
}

function DashboardFilter({ label, children, wide = false }) {
  return (
    <label className={`dashboard-filter ${wide ? "wide" : ""}`}>
      <span className="mono">{label.toUpperCase()}</span>
      {children}
    </label>
  );
}

function OpportunityPagination({ pagination, onPage }) {
  if (pagination.totalPages <= 1) return null;
  return (
    <nav className="opportunity-pagination" aria-label="Opportunity pages">
      <button
        className="secondary-button"
        type="button"
        disabled={!pagination.previous}
        onClick={() => onPage(pagination.page - 1)}
      >
        <ArrowLeft size={14} /> Previous page
      </button>
      <span className="mono" aria-live="polite">
        PAGE {pagination.page} OF {pagination.totalPages} - {pagination.count}{" "}
        RECORDS
      </span>
      <button
        className="secondary-button"
        type="button"
        disabled={!pagination.next}
        onClick={() => onPage(pagination.page + 1)}
      >
        Next page <ChevronRight size={14} />
      </button>
    </nav>
  );
}

function DashboardHeader({ session, onLogout }) {
  return (
    <header className="dashboard-header">
      <div className="dashboard-brand">
        <span className="brand-mark">
          <Building2 size={19} />
        </span>
        <div>
          <div className="brand-name">BuildSight AI</div>
          <div className="brand-subtitle">
            {(session.organization?.name || "ORGANIZATION WORKSPACE").toUpperCase()}
          </div>
        </div>
      </div>
      <div className="account-summary">
        {session.productAccess?.canAccessCostControl && (
          <Link
            className="icon-button light dashboard-cost-control-link"
            to="/cost-control"
          >
            <Landmark size={16} />
            <span className="dashboard-cost-control-label">Cost Control</span>
          </Link>
        )}
        <NotificationCenter
          timezone={timezoneName(session.organization)}
        />
        <div className="account-identity">
          <strong>
            {session.user?.first_name ||
              session.user?.name ||
              session.user?.email}
          </strong>
          <span className="mono">{roleLabel(session.role).toUpperCase()}</span>
        </div>
        <button
          className="icon-button light"
          type="button"
          onClick={onLogout}
          aria-label="Sign out"
        >
          <LogOut size={16} />
          <span className="logout-label" aria-hidden="true">Sign out</span>
        </button>
      </div>
    </header>
  );
}

function NotificationCenter({ timezone = "UTC" }) {
  const [open, setOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const containerRef = useRef(null);
  const triggerRef = useRef(null);
  const panelRef = useRef(null);
  const closeButtonRef = useRef(null);

  const closeNotifications = () => {
    setOpen(false);
    window.requestAnimationFrame(() => triggerRef.current?.focus());
  };

  const loadUnreadCount = async () => {
    try {
      const payload = await getUnreadNotificationCount();
      setUnreadCount(
        Math.max(
          0,
          finiteValue(
            payload?.unread_count ??
              payload?.count ??
              payload?.data?.unread_count,
            0,
          ),
        ),
      );
    } catch {
      // The full notification panel exposes retry feedback when opened.
    }
  };

  const loadNotifications = async () => {
    setStatus("loading");
    setError("");
    try {
      const payload = await listNotifications();
      const saved = notificationList(payload);
      setNotifications(saved);
      setUnreadCount(saved.filter((item) => !item.isRead).length);
      setStatus("ready");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("error");
    }
  };

  useEffect(() => {
    loadUnreadCount();
    const refresh = () => loadUnreadCount();
    const timer = window.setInterval(refresh, 60000);
    window.addEventListener("buildsight:notifications-changed", refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener(
        "buildsight:notifications-changed",
        refresh,
      );
    };
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    loadNotifications();
    window.requestAnimationFrame(() => closeButtonRef.current?.focus());
    const closeFromOutside = (event) => {
      if (!containerRef.current?.contains(event.target)) {
        closeNotifications();
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeNotifications();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [
        ...(panelRef.current?.querySelectorAll(
          'button:not([disabled]), [href]:not([aria-disabled="true"]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ) || []),
      ];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("mousedown", closeFromOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", closeFromOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const markRead = async (notification) => {
    if (
      notification.isRead ||
      pending ||
      !notification.allowedActions.includes("mark_read")
    )
      return;
    setPending(notification.id);
    setError("");
    try {
      const payload = await markNotificationRead(notification.id);
      const updated = normalizeNotification(payload);
      setNotifications((current) =>
        current.map((item) =>
          item.id === updated.id ? updated : item,
        ),
      );
      setUnreadCount((current) => Math.max(0, current - 1));
      window.requestAnimationFrame(() => closeButtonRef.current?.focus());
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const markAllRead = async () => {
    if (!unreadCount || pending) return;
    setPending("all");
    setError("");
    try {
      await markAllNotificationsRead();
      setNotifications((current) =>
        current.map((item) => ({
          ...item,
          isRead: true,
          allowedActions: item.allowedActions.filter(
            (action) => action !== "mark_read",
          ),
        })),
      );
      setUnreadCount(0);
      window.requestAnimationFrame(() => closeButtonRef.current?.focus());
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  return (
    <div className="notification-center" ref={containerRef}>
      <button
        ref={triggerRef}
        className="icon-button notification-trigger"
        type="button"
        onClick={() => {
          if (open) closeNotifications();
          else setOpen(true);
        }}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread` : ""}`}
      >
        <Bell size={16} />
        {unreadCount > 0 && (
          <span className="notification-count mono" aria-hidden="true">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>
      {open && (
        <section
          ref={panelRef}
          className="notification-popover ui"
          role="dialog"
          aria-modal="true"
          aria-label="Notifications"
        >
          <header>
            <div>
              <div className="card-eyebrow mono">WORKSPACE UPDATES</div>
              <h2 className="disp">Notifications</h2>
            </div>
            <div className="notification-header-actions">
              <button
                className="text-button"
                type="button"
                onClick={markAllRead}
                disabled={!unreadCount || Boolean(pending)}
              >
                {pending === "all" && (
                  <Loader2 className="spinner" size={14} />
                )}
                Mark all read
              </button>
              <button
                ref={closeButtonRef}
                className="dialog-close"
                type="button"
                onClick={closeNotifications}
                aria-label="Close notifications"
              >
                <X size={15} />
              </button>
            </div>
          </header>
          <FormError message={error} />
          <div className="notification-list bs-scroll">
            {status === "loading" ? (
              <div className="notification-empty">
                <Loader2 className="spinner" size={18} />
                Loading notifications
              </div>
            ) : status === "error" ? (
              <button
                className="secondary-button"
                type="button"
                onClick={loadNotifications}
              >
                Try again
              </button>
            ) : notifications.length === 0 ? (
              <div className="notification-empty">
                <Bell size={20} />
                <span>No notifications yet.</span>
              </div>
            ) : (
              notifications.map((notification) => (
                <article
                  key={notification.id}
                  className={`notification-item ${
                    notification.isRead ? "read" : "unread"
                  }`}
                >
                  <span className="notification-dot" aria-hidden="true" />
                  <div>
                    <span className="mono">
                      {notification.typeLabel.toUpperCase()}
                    </span>
                    <strong>{notification.title}</strong>
                    {notification.message && (
                      <p>{notification.message}</p>
                    )}
                    <time dateTime={notification.createdAt || undefined}>
                      {formatZonedDateTime(
                        notification.createdAt,
                        timezone,
                      ) || "Time unavailable"}
                    </time>
                  </div>
                  {!notification.isRead &&
                    notification.allowedActions.includes("mark_read") && (
                      <button
                        className="notification-read-button"
                        type="button"
                        onClick={() => markRead(notification)}
                        disabled={Boolean(pending)}
                        aria-label={`Mark ${notification.title} as read`}
                      >
                        {pending === notification.id ? (
                          <Loader2 className="spinner" size={14} />
                        ) : (
                          <Check size={14} />
                        )}
                      </button>
                    )}
                </article>
              ))
            )}
          </div>
        </section>
      )}
    </div>
  );
}

function OpportunityCard({ opportunity, onOpen }) {
  const StageIcon = STAGES[opportunity.currentStage].Icon;
  return (
    <article
      className={`opportunity-card ${
        opportunity.status === "archived" ? "archived" : ""
      }`}
    >
      <div className="opportunity-card-top">
        <span className="parcel-icon">
          <MapPin size={17} />
        </span>
        <span className="opportunity-card-badges">
          {opportunity.code && (
            <span className="opportunity-code mono">{opportunity.code}</span>
          )}
          <span
            className={`stage-pill mono ${
              opportunity.status === "archived" ? "archived" : ""
            }`}
          >
            {opportunity.status === "archived"
              ? "ARCHIVED"
              : `STAGE ${opportunity.currentStage + 1} OF 9`}
          </span>
        </span>
      </div>
      <h2 className="disp">{opportunity.name}</h2>
      <p className="opportunity-location">
        {opportunity.address || opportunity.market || "Location not entered"}
      </p>
      <div className="opportunity-facts">
        <span>
          <strong>{opportunity.acres || "—"}</strong> acres
        </span>
        <span>
          <strong>{opportunity.zoningCode || "—"}</strong> zoning
        </span>
        <span>
          <strong>{money(opportunity.price)}</strong> asking
        </span>
      </div>
      <div className="opportunity-stage">
        <StageIcon size={15} />
        <div>
          <span className="mono">CURRENT STAGE</span>
          <strong>{STAGES[opportunity.currentStage].label}</strong>
        </div>
      </div>
      <div className="opportunity-card-footer">
        <span className="mono">
          {opportunity.targetDate
            ? `TARGET ${formatDate(opportunity.targetDate)}`
            : `UPDATED ${formatDate(opportunity.updatedAt)}`}
        </span>
        <button className="open-button" type="button" onClick={onOpen}>
          Open <ChevronRight size={15} />
        </button>
      </div>
    </article>
  );
}

function InlineState({
  Icon = Building2,
  title,
  message,
  loading,
  actionLabel,
  onAction,
}) {
  return (
    <div className="inline-state">
      <span className="inline-state-icon">
        {loading ? <Loader2 className="spinner" size={21} /> : <Icon size={21} />}
      </span>
      <h2 className="disp">{title}</h2>
      {message && <p>{message}</p>}
      {onAction && (
        <button className="secondary-button" type="button" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

function ReadOnlyBanner({ archived = false }) {
  return (
    <div className="readonly-banner" role="status">
      <Eye size={17} />
      <div>
        <strong>Read-only workspace</strong>
        <span>
          {archived
            ? "Archived opportunities remain available for review but cannot be edited or advanced."
            : "Viewers can review saved opportunities and reached stages but cannot create, edit, or advance records."}
        </span>
      </div>
    </div>
  );
}

function ParcelEditor({ mode, opportunity, onCancel, onSaved }) {
  const [values, setValues] = useState(() => parcelFormValues(opportunity));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});

  const update = (key) => (value) =>
    setValues((current) => ({ ...current, [key]: value }));

  const validate = () => {
    const next = {};
    if (!values.name.trim()) next.name = "Enter an opportunity name.";
    if (!values.addressLine1.trim())
      next.address_line1 = "Enter a parcel street address.";
    if (!values.city.trim()) next.city = "Enter a city.";
    if (!/^[a-z]{2}$/i.test(values.state.trim()))
      next.state = "Enter a two-letter state abbreviation.";
    if (!values.postalCode.trim()) next.postal_code = "Enter a postal code.";
    if (values.acres !== "" && !(finiteValue(values.acres) > 0))
      next.lot_size_acres = "Acres must be above zero.";
    if (finiteValue(values.price) < 0) next.price = "Price cannot be negative.";
    if (
      values.latitude !== "" &&
      (finiteValue(values.latitude) < -90 || finiteValue(values.latitude) > 90)
    )
      next.latitude = "Latitude must be between -90 and 90.";
    if (
      values.longitude !== "" &&
      (finiteValue(values.longitude) < -180 ||
        finiteValue(values.longitude) > 180)
    )
      next.longitude = "Longitude must be between -180 and 180.";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    if (!validate()) return;
    setSubmitting(true);
    try {
      const path =
        mode === "edit"
          ? `/api/opportunities/${opportunity.id}/`
          : "/api/opportunities/";
      const payload = await api(path, {
        method: mode === "edit" ? "PATCH" : "POST",
        body: parcelPayload(values),
      });
      onSaved(normalizeOpportunity(payload));
    } catch (requestError) {
      setError(requestError.message);
      setErrors(fieldErrors(requestError));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="editor-shell ui">
      <header className="editor-header">
        <button className="back-button" type="button" onClick={onCancel}>
          <ArrowLeft size={16} /> Back
        </button>
        <div className="editor-brand">
          <span className="brand-mark">
            <Building2 size={17} />
          </span>
          <span className="disp">BuildSight AI</span>
        </div>
      </header>
      <main className="editor-main">
        <div className="page-eyebrow mono">
          {mode === "edit" ? "EDIT SAVED PARCEL" : "NEW OPPORTUNITY"}
        </div>
        <h1 className="disp">
          {mode === "edit" ? "Update parcel information" : "Enter parcel information"}
        </h1>
        <p className="editor-copy">
          These saved facts anchor the opportunity through all nine workflow
          stages. Financial and AI workflows arrive in later phases.
        </p>
        <form className="parcel-form" onSubmit={submit}>
          <FormSection title="Opportunity identity" eyebrow="01 · OPPORTUNITY">
            <div className="form-grid">
              <TextInput
                label="Opportunity name"
                value={values.name}
                onChange={update("name")}
                error={errors.name}
                placeholder="Watson Street assemblage"
                required
              />
              <label className="text-input">
                <span className="field-label">DESCRIPTION</span>
                <textarea
                  rows="3"
                  value={values.description}
                  onChange={(event) => update("description")(event.target.value)}
                  placeholder="Short internal description of the opportunity"
                />
              </label>
            </div>
          </FormSection>
          <FormSection title="Parcel location" eyebrow="02 · LOCATION">
            <div className="form-grid">
              <div className="full-span">
                <TextInput
                  label="Address line 1"
                  value={values.addressLine1}
                  onChange={update("addressLine1")}
                  error={errors.address_line1}
                  placeholder="Street address"
                  required
                />
              </div>
              <div className="full-span">
                <TextInput
                  label="Address line 2"
                  value={values.addressLine2}
                  onChange={update("addressLine2")}
                  error={errors.address_line2}
                  placeholder="Suite, unit, or additional location detail"
                />
              </div>
              <TextInput
                label="City"
                value={values.city}
                onChange={update("city")}
                error={errors.city}
                placeholder="Rock Hill"
                required
              />
              <TextInput
                label="State"
                value={values.state}
                onChange={(value) => update("state")(value.toUpperCase())}
                error={errors.state}
                placeholder="SC"
                maxLength={2}
                required
              />
              <TextInput
                label="Postal code"
                value={values.postalCode}
                onChange={update("postalCode")}
                error={errors.postal_code}
                placeholder="29730"
                required
              />
              <TextInput
                label="County"
                value={values.county}
                onChange={update("county")}
                error={errors.county}
                placeholder="York County"
              />
            </div>
          </FormSection>
          <FormSection title="Parcel facts" eyebrow="03 · PARCEL">
            <div className="form-grid">
              <TextInput
                label="Parcel number"
                value={values.parcelNumber}
                onChange={update("parcelNumber")}
                error={errors.parcel_number}
                placeholder="Tax map or assessor parcel number"
              />
              <TextInput
                label="Zoning code"
                value={values.zoningCode}
                onChange={update("zoningCode")}
                error={errors.zoning_code}
                placeholder="Current recorded zoning"
              />
              <TextInput
                label="Lot size"
                type="number"
                min="0.01"
                step="0.01"
                value={values.acres}
                onChange={update("acres")}
                error={errors.lot_size_acres}
                hint="Acres"
              />
              <TextInput
                label="Asking price"
                type="number"
                min="0"
                step="1"
                value={values.price}
                onChange={update("price")}
                error={errors.asking_price || errors.price}
                hint="USD"
              />
              <TextInput
                label="Latitude"
                type="number"
                min="-90"
                max="90"
                step="any"
                value={values.latitude}
                onChange={update("latitude")}
                error={errors.latitude}
              />
              <TextInput
                label="Longitude"
                type="number"
                min="-180"
                max="180"
                step="any"
                value={values.longitude}
                onChange={update("longitude")}
                error={errors.longitude}
              />
              <label className="text-input full-span">
                <span className="field-label">PARCEL NOTES</span>
                <textarea
                  rows="4"
                  value={values.note}
                  onChange={(event) => update("note")(event.target.value)}
                  placeholder="Known utility, access, entitlement, or diligence context"
                />
              </label>
            </div>
          </FormSection>
          <FormError message={error} />
          <div className="form-actions">
            <button className="secondary-button" type="button" onClick={onCancel}>
              Cancel
            </button>
            <SubmitButton submitting={submitting}>
              {mode === "edit" ? "Save changes" : "Create opportunity"}
            </SubmitButton>
          </div>
        </form>
      </main>
    </div>
  );
}

function FormSection({ eyebrow, title, children }) {
  return (
    <section className="form-section">
      <div className="card-eyebrow mono">{eyebrow}</div>
      <h2 className="disp">{title}</h2>
      {children}
    </section>
  );
}

function OpportunityWorkspace({
  opportunity,
  organization,
  user,
  role,
  readOnly,
  documentUploadsEnabled,
  onBack,
  onEdit,
  onChanged,
}) {
  const [selectedStage, setSelectedStage] = useState(opportunity.currentStage);
  const [record, setRecord] = useState(opportunity);
  const [pendingAction, setPendingAction] = useState("");
  const [decisionDialog, setDecisionDialog] = useState(null);
  const [documentsOpen, setDocumentsOpen] = useState(false);
  const [collaborationOpen, setCollaborationOpen] = useState(false);
  const [reportsOpen, setReportsOpen] = useState(false);
  const [error, setError] = useState("");
  const mainRef = useRef(null);

  const applyOpportunity = (payload, moveToCurrent = false) => {
    const updated = normalizeOpportunity(payload);
    setRecord(updated);
    if (moveToCurrent) setSelectedStage(updated.currentStage);
    onChanged(updated);
    mainRef.current?.scrollTo({ top: 0, behavior: "smooth" });
    return updated;
  };

  const reconcileConflict = async (requestError) => {
    if (requestError.status !== 409) return;
    try {
      const payload = await api(`/api/opportunities/${record.id}/`);
      applyOpportunity(payload);
    } catch {
      // Preserve the original conflict message when refresh also fails.
    }
  };

  const refreshOpportunity = async () => {
    const payload = await api(`/api/opportunities/${record.id}/`);
    return applyOpportunity(payload);
  };

  const goTo = (index) => {
    if (index > record.reachedStage && !stageAt(record, index)?.earlyAccess) return;
    setSelectedStage(index);
    setError("");
    mainRef.current?.scrollTo({ top: 0, behavior: "smooth" });
  };

  const advance = async () => {
    const selected = stageAt(record, selectedStage);
    if (readOnly || !allows(selected, "advance")) return;
    setPendingAction("advance");
    setError("");
    try {
      const payload = await api(`/api/opportunities/${record.id}/advance/`, {
        method: "POST",
        body: { from_stage: selectedStage + 1 },
      });
      applyOpportunity(payload, true);
    } catch (requestError) {
      setError(requestError.message);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const submitApproval = async () => {
    const selected = stageAt(record, selectedStage);
    if (readOnly || !allows(selected, "submit")) return;
    setPendingAction("submit");
    setError("");
    try {
      const payload = await submitStageApproval(
        record.id,
        selectedStage + 1,
      );
      applyOpportunity(payload);
    } catch (requestError) {
      setError(requestError.message);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const approveApproval = async ({ comment, confirmSelfApproval }) => {
    const selected = stageAt(record, selectedStage);
    if (
      readOnly ||
      !isOwnerRole(role) ||
      !allows(selected, "approve")
    )
      return;
    setPendingAction("approve");
    setError("");
    try {
      const payload = await approveStageApproval(
        record.id,
        selectedStage + 1,
        { comment, confirmSelfApproval },
      );
      applyOpportunity(payload);
      setDecisionDialog(null);
    } catch (requestError) {
      setError(requestError.message);
      if (requestError.status === 409) setDecisionDialog(null);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const rejectApproval = async ({ comment }) => {
    const selected = stageAt(record, selectedStage);
    if (
      readOnly ||
      !isOwnerRole(role) ||
      !allows(selected, "reject")
    )
      return;
    setPendingAction("reject");
    setError("");
    try {
      const payload = await rejectStageApproval(
        record.id,
        selectedStage + 1,
        { comment },
      );
      applyOpportunity(payload);
      setDecisionDialog(null);
    } catch (requestError) {
      setError(requestError.message);
      if (requestError.status === 409) setDecisionDialog(null);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const active = STAGES[selectedStage];
  const selectedStageRecord = stageAt(record, selectedStage);
  const canEditParcel =
    !readOnly &&
    selectedStage === record.currentStage &&
    allows(selectedStageRecord, "edit");

  return (
    <div className="app-shell ui">
      <aside className="sidebar" aria-label="BuildSight workflow">
        <div className="brand">
          <span className="brand-mark">
            <Building2 size={19} />
          </span>
          <div>
            <div className="brand-name">BuildSight AI</div>
            <div className="brand-subtitle">
              {(organization?.name || "ORGANIZATION").toUpperCase()}
            </div>
          </div>
        </div>
        <button className="all-opportunities" type="button" onClick={onBack}>
          <ArrowLeft size={14} /> All opportunities
        </button>
        <div className="pipeline-label mono">NINE-STAGE WORKFLOW</div>
        <nav className="stage-nav bs-scroll" aria-label="Project stages">
          {STAGES.map((stage, index) => {
            const activeStage = index === selectedStage;
            const workflowStage = stageAt(record, index);
            const locked =
              index > record.reachedStage && !workflowStage?.earlyAccess;
            const completed =
              index < record.reachedStage &&
              workflowStage?.availability !== "planned";
            const approvalAccessibility =
              workflowStage?.requiresApproval && !locked
                ? `, review status ${approvalStateLabel(workflowStage.approvalState)}`
                : "";
            const Icon = stage.Icon;
            return (
              <div key={stage.key}>
                <button
                  className={`stage-button ${activeStage ? "active" : ""} ${locked ? "locked" : ""}`}
                  type="button"
                  disabled={locked}
                  onClick={() => goTo(index)}
                  aria-current={activeStage ? "step" : undefined}
                  aria-label={`${index + 1}. ${stage.label}${locked ? ", locked" : ""}${approvalAccessibility}`}
                >
                  <span
                    className={`stage-icon ${activeStage ? "active" : ""} ${completed ? "done" : ""}`}
                  >
                    {completed ? <Check size={15} strokeWidth={3} /> : <Icon size={15} />}
                  </span>
                  <span>
                    <span className="stage-number mono">
                      {String(index + 1).padStart(2, "0")} · {stage.sub.toUpperCase()}
                    </span>
                    <span className="stage-name">
                      {stage.label}
                      {workflowStage?.requiresApproval && !locked && (
                        <span
                          className={`stage-approval-dot approval-${workflowStage.approvalState}`}
                          data-testid={`stage-${index + 1}-approval-status`}
                          title={`Approval: ${approvalStateLabel(workflowStage.approvalState)}`}
                          aria-hidden="true"
                        />
                      )}
                    </span>
                  </span>
                </button>
                {index < STAGES.length - 1 && (
                  <div
                    className={`stage-connector ${index < record.reachedStage ? "reached" : ""}`}
                  />
                )}
              </div>
            );
          })}
        </nav>
        <div className="cycle">
          <span className="cycle-label mono">FLYWHEEL TURN</span>
          <span className="cycle-number disp">
            {String(record.cycle).padStart(2, "0")}
          </span>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div>
            <div className="topbar-eyebrow mono">
              STAGE {selectedStage + 1} OF 9 · {active.sub.toUpperCase()}
            </div>
            <div className="topbar-title">{active.label}</div>
          </div>
          <div className="topbar-actions">
            <NotificationCenter timezone={timezoneName(organization)} />
            <div className="deal-chip" aria-label="Active opportunity">
              <div className="deal-chip-name">{record.name}</div>
              <div className="deal-chip-detail">
                {record.market || "Market not entered"} · {record.acres || "—"} ac ·{" "}
                {record.parcelNumber || "No parcel number"}
              </div>
            </div>
            <button
              className="icon-button opportunity-collaboration-button"
              type="button"
              onClick={() => setCollaborationOpen(true)}
              aria-label="Open opportunity collaboration"
            >
              <ListTodo size={15} />
              <span>Collaboration</span>
            </button>
            <button
              className="icon-button opportunity-documents-button"
              type="button"
              onClick={() => setDocumentsOpen(true)}
              aria-label="Open opportunity documents"
            >
              <FileText size={15} />
              <span>Documents</span>
            </button>
            <button
              className="icon-button opportunity-reports-button"
              type="button"
              onClick={() => setReportsOpen(true)}
              aria-label="Open opportunity reports"
            >
              <FileDown size={15} />
              <span>Reports</span>
            </button>
            {canEditParcel && (
              <button className="icon-button edit-opportunity" type="button" onClick={onEdit}>
                <Pencil size={15} /> <span>Edit parcel</span>
              </button>
            )}
          </div>
        </header>
        {readOnly && <ReadOnlyBanner archived={record.status === "archived"} />}
        <div className="workspace-body">
          <main ref={mainRef} className="stage-canvas bs-scroll">
            {selectedStage === 0 ? (
              <FindStage
                opportunity={record}
                readOnly={readOnly}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
                busy={Boolean(pendingAction)}
                canAdvance={allows(selectedStageRecord, "advance")}
                canEdit={canEditParcel}
                error={error}
                onAdvance={advance}
                onEdit={onEdit}
              />
            ) : selectedStage === 1 ? (
              <AiAnalysisStage
                opportunity={record}
                stageRecord={selectedStageRecord}
                role={role}
                user={user}
                readOnly={readOnly}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
                workflowBusy={pendingAction}
                workflowError={error}
                onAdvance={advance}
                onSubmit={submitApproval}
                onApprove={() => {
                  setError("");
                  setDecisionDialog("approve");
                }}
                onReject={() => {
                  setError("");
                  setDecisionDialog("reject");
                }}
                onWorkflowRefresh={refreshOpportunity}
              />
            ) : selectedStage === 2 ? (
              <AcquisitionStage
                opportunity={record}
                stageRecord={selectedStageRecord}
                role={role}
                user={user}
                readOnly={readOnly}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
                workflowBusy={pendingAction}
                workflowError={error}
                onAdvance={advance}
                onWorkflowRefresh={refreshOpportunity}
                onOpenDocuments={() => setDocumentsOpen(true)}
                onOpenCollaboration={() => setCollaborationOpen(true)}
              />
            ) : selectedStage === 4 ? (
              <FinancialScenarioStage
                opportunity={record}
                stageRecord={selectedStageRecord}
                role={role}
                user={user}
                readOnly={readOnly}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
                workflowBusy={pendingAction}
                workflowError={error}
                onAdvance={advance}
                onWorkflowRefresh={refreshOpportunity}
              />
            ) : (
              <PlannedStage
                stageIndex={selectedStage}
                opportunity={record}
                readOnly={readOnly}
                stageRecord={selectedStageRecord}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
              />
            )}
          </main>
          <WorkspaceRail
            opportunity={record}
            selectedStage={selectedStage}
            stageRecord={selectedStageRecord}
            role={role}
          />
        </div>
      </div>
      {documentsOpen && (
        <DocumentDrawer
          opportunity={record}
          stageRecord={selectedStageRecord}
          readOnly={readOnly}
          uploadsEnabled={documentUploadsEnabled}
          onClose={() => setDocumentsOpen(false)}
        />
      )}
      {collaborationOpen && (
        <CollaborationDrawer
          opportunity={record}
          stageRecord={selectedStageRecord}
          organization={organization}
          user={user}
          readOnly={readOnly}
          onClose={() => setCollaborationOpen(false)}
        />
      )}
      {reportsOpen && (
        <ReportExportDrawer
          opportunity={record}
          canCreate={!isViewerRole(role)}
          onClose={() => setReportsOpen(false)}
        />
      )}
      {decisionDialog && (
        <ApprovalDecisionDialog
          mode={decisionDialog}
          stage={active}
          approval={selectedStageRecord?.approval}
          directOwnerDecision={
            decisionDialog === "approve" &&
            selectedStageRecord?.approvalState !== "requested"
          }
          snapshot={selectedStageRecord?.decisionSnapshot}
          user={user}
          busy={Boolean(pendingAction)}
          error={error}
          onClose={() => {
            if (!pendingAction) setDecisionDialog(null);
          }}
          onConfirm={
            decisionDialog === "approve"
              ? approveApproval
              : rejectApproval
          }
        />
      )}
    </div>
  );
}

function FindStage({
  opportunity,
  readOnly,
  isCurrent,
  workflowComplete,
  busy,
  canAdvance,
  canEdit,
  error,
  onAdvance,
  onEdit,
}) {
  return (
    <div className="stage-page">
      <p className="stage-intro">
        Review the parcel record that anchors sourcing and initial screening.
        Parcel facts are available now; structured sourcing-channel,
        ownership, broker, comparison, rejection, and screening checklists
        remain a partial paid-beta capability.
      </p>
      <div className="parcel-summary">
        <section className="summary-hero">
          <div className="card-eyebrow mono">SAVED PARCEL</div>
          <h1 className="disp">{opportunity.name}</h1>
          <p>{opportunity.address || "No street address entered"}</p>
          <span>
            <MapPin size={14} /> {opportunity.market || "Market not entered"}
          </span>
        </section>
        <section className="summary-grid">
          <SummaryFact label="Gross acres" value={`${opportunity.acres || "—"} ac`} />
          <SummaryFact label="Asking price" value={money(opportunity.price)} />
          <SummaryFact
            label="Parcel number"
            value={opportunity.parcelNumber || "Not entered"}
          />
          <SummaryFact
            label="County"
            value={opportunity.county || "Not entered"}
          />
          <SummaryFact
            label="Zoning code"
            value={opportunity.zoningCode || "Not entered"}
          />
          <SummaryFact
            label="Coordinates"
            value={
              opportunity.latitude !== "" && opportunity.longitude !== ""
                ? `${opportunity.latitude}, ${opportunity.longitude}`
                : "Not entered"
            }
          />
        </section>
        {opportunity.note && (
          <section className="parcel-note">
            <div className="card-eyebrow mono">INITIAL NOTES</div>
            <p>{opportunity.note}</p>
          </section>
        )}
      </div>
      <FormError message={error} />
      {!readOnly &&
        isCurrent &&
        !workflowComplete &&
        (canEdit || canAdvance) && (
        <div className="stage-actions">
          {canEdit && (
            <button className="secondary-button" type="button" onClick={onEdit}>
              <Pencil size={15} /> Edit parcel
            </button>
          )}
          {canAdvance && (
            <button
              className="advance-button"
              type="button"
              onClick={onAdvance}
              disabled={busy}
            >
              {busy && <Loader2 className="spinner" size={16} />}
              Continue to Feasibility & Due Diligence{" "}
              <ChevronRight size={16} />
            </button>
          )}
        </div>
      )}
      {!isCurrent && (
        <div className="completed-stage-notice planned-history-notice">
          <AlertTriangle size={16} />
          Historical lifecycle progress is preserved, but this planned
          workspace is not presented as a completed customer feature.
        </div>
      )}
    </div>
  );
}

function AiAnalysisStage({
  opportunity,
  stageRecord,
  role,
  user,
  readOnly,
  isCurrent,
  workflowComplete,
  workflowBusy,
  workflowError,
  onAdvance,
  onSubmit,
  onApprove,
  onReject,
  onWorkflowRefresh,
}) {
  const [analyses, setAnalyses] = useState([]);
  const [usage, setUsage] = useState(null);
  const [loadState, setLoadState] = useState("loading");
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const [viewedId, setViewedId] = useState(null);
  const activeIds = analyses
    .filter((analysis) => ACTIVE_AI_STATUSES.has(analysis.status))
    .map((analysis) => analysis.id)
    .join(",");
  const latest = analyses[0] || null;
  const selectedValid =
    analyses.find(
      (analysis) =>
        analysis.isSelected &&
        analysis.inputIsCurrent &&
        analysis.status === "completed" &&
        analysis.result,
    ) || null;
  const latestCompleted =
    analyses.find(
      (analysis) => analysis.status === "completed" && analysis.result,
    ) || null;
  const viewed =
    analyses.find((analysis) => analysis.id === viewedId) ||
    selectedValid ||
    latestCompleted ||
    latest;
  const canStart =
    loadState === "ready" &&
    analyses.length === 0 &&
    isCurrent &&
    !workflowComplete &&
    !readOnly &&
    !activeIds &&
    !pending;
  const latestFailedRerun =
    latest &&
    ["failed", "cancelled"].includes(latest.status) &&
    selectedValid &&
    latest.id !== selectedValid.id;

  const mergeAnalysis = (next) => {
    setAnalyses((current) => {
      const without = current.filter((item) => item.id !== next.id);
      return [...without, next].sort(
        (left, right) => right.version - left.version,
      );
    });
  };

  const loadAnalyses = async ({ quiet = false } = {}) => {
    if (!quiet) setLoadState("loading");
    setError("");
    try {
      const payload = await listAiAnalyses(opportunity.id);
      const normalized = aiAnalysisList(payload);
      setAnalyses(normalized);
      setViewedId((current) => {
        if (current && normalized.some((item) => item.id === current)) {
          return current;
        }
        return (
          normalized.find(
            (item) =>
              item.isSelected &&
              item.inputIsCurrent &&
              item.status === "completed" &&
              item.result,
          )?.id ||
          normalized.find(
            (item) => item.status === "completed" && item.result,
          )?.id ||
          normalized[0]?.id ||
          null
        );
      });
      setLoadState("ready");
    } catch (requestError) {
      setError(requestError.message);
      setLoadState("error");
    }
  };

  const loadUsage = async () => {
    try {
      const payload = await getAiAnalysisUsage();
      setUsage(unwrap(payload, "usage") || payload || null);
    } catch {
      setUsage(null);
    }
  };

  useEffect(() => {
    loadAnalyses();
    loadUsage();
  }, [opportunity.id]);

  useEffect(() => {
    if (!activeIds) return undefined;
    let disposed = false;
    let timer = null;
    const poll = async () => {
      try {
        const active = analyses.filter((analysis) =>
          ACTIVE_AI_STATUSES.has(analysis.status),
        );
        const refreshed = await Promise.all(
          active.map((analysis) => getAiAnalysis(analysis.id)),
        );
        if (disposed) return;
        const normalized = refreshed.map(normalizeAiAnalysis);
        normalized.forEach(mergeAnalysis);
        const stillActive = normalized.some((analysis) =>
          ACTIVE_AI_STATUSES.has(analysis.status),
        );
        const reachedTerminal = normalized.some(
          (analysis) => !ACTIVE_AI_STATUSES.has(analysis.status),
        );
        if (reachedTerminal) {
          await loadAnalyses({ quiet: true });
          await loadUsage();
          if (normalized.some((analysis) => analysis.status === "completed")) {
            await onWorkflowRefresh();
          }
        }
        if (!disposed && stillActive) {
          timer = window.setTimeout(poll, 700);
        }
      } catch (requestError) {
        if (!disposed) {
          setError(requestError.message);
          timer = window.setTimeout(poll, 1400);
        }
      }
    };
    timer = window.setTimeout(poll, 700);
    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [activeIds, opportunity.id]);

  const startAnalysis = async () => {
    if (!canStart) return;
    setPending("start");
    setError("");
    try {
      const payload = await createAiAnalysis(
        opportunity.id,
        aiIdempotencyKey(opportunity.id, "start"),
      );
      const created = normalizeAiAnalysis(payload);
      mergeAnalysis(created);
      setViewedId(selectedValid?.id || created.id);
      setLoadState("ready");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const runAction = async (analysis, action) => {
    if (
      readOnly ||
      pending ||
      !analysis?.allowedActions.includes(action)
    )
      return;
    setPending(`${action}:${analysis.id}`);
    setError("");
    try {
      const values =
        action === "retry"
          ? {
              idempotency_key: aiIdempotencyKey(
                opportunity.id,
                `retry-v${analysis.version}`,
              ),
            }
          : {};
      const payload = await aiAnalysisAction(analysis.id, action, values);
      const returned = normalizeAiAnalysis(payload);
      mergeAnalysis(returned);
      if (action === "retry") {
        setViewedId(selectedValid?.id || returned.id);
      }
      await loadAnalyses({ quiet: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  return (
    <div className="stage-page ai-stage" data-testid="ai-analysis-stage">
      <div className="ai-stage-heading">
        <div>
          <div className="card-eyebrow mono">FEASIBILITY TOOL · PAID BETA</div>
          <h1 className="disp">Feasibility & due diligence</h1>
          <p className="stage-intro">
            AI analysis is one decision-support tool inside feasibility.
            BuildSight versions and validates each result, while zoning,
            title, survey, access, utilities, environmental, market, yield,
            cost, and legal findings still require documented human review.
          </p>
        </div>
        {canStart && (
          <button
            className="primary-button"
            type="button"
            onClick={startAnalysis}
            disabled={Boolean(pending)}
          >
            {pending === "start" ? (
              <Loader2 className="spinner" size={16} />
            ) : (
              <TrendingUp size={16} />
            )}
            Start AI analysis
          </button>
        )}
      </div>

      <div className="ai-verification-notice" role="note">
        <ShieldCheck size={18} />
        <div>
          <strong>Independent verification required</strong>
          <p>{AI_VERIFICATION_NOTICE}</p>
        </div>
      </div>
      <div className="financial-reset-notice" role="note">
        <AlertTriangle size={17} />
        <p>
          This is a partial paid-beta workspace. Structured title, survey,
          environmental, utilities, market-evidence, and preliminary-cost
          registers are not yet implemented; use private documents, tasks,
          and comments for those records. AI output does not replace them.
        </p>
      </div>

      {loadState === "loading" && !analyses.length ? (
        <InlineState
          icon={Loader2}
          title="Loading saved analyses"
          copy="Checking this workspace for persisted analysis versions."
          spinning
        />
      ) : loadState === "error" && !analyses.length ? (
        <InlineState
          icon={AlertTriangle}
          title="Analyses could not be loaded"
          copy={error}
          actionLabel="Try again"
          onAction={() => loadAnalyses()}
        />
      ) : (
        <>
          {!analyses.length && (
            <section className="ai-empty-state">
              <TrendingUp size={24} />
              <div>
                <h2 className="disp">No analysis has been run yet</h2>
                <p>
                  Start a versioned analysis from the parcel information saved
                  for {opportunity.name}. No default assumption is guaranteed
                  or authoritative.
                </p>
              </div>
            </section>
          )}

          {latest && (
            <AiRunCard
              analysis={latest}
              preservedAnalysis={latestFailedRerun ? selectedValid : null}
              pending={pending}
              readOnly={readOnly}
              onRetry={() => runAction(latest, "retry")}
              onCancel={() => runAction(latest, "cancel")}
            />
          )}

          {usage && <AiUsageSummary usage={usage} />}

          {analyses.length > 0 && (
            <section
              className="ai-version-history"
              aria-labelledby="ai-version-history-heading"
            >
              <div className="ai-section-heading">
                <div>
                  <div className="card-eyebrow mono">AUDITABLE HISTORY</div>
                  <h2 id="ai-version-history-heading" className="disp">
                    Analysis versions
                  </h2>
                </div>
                <span>{analyses.length} saved</span>
              </div>
              <div className="ai-version-list">
                {analyses.map((analysis) => (
                  <button
                    key={analysis.id}
                    className={`ai-version-button ${
                      viewed?.id === analysis.id ? "active" : ""
                    }`}
                    type="button"
                    onClick={() => setViewedId(analysis.id)}
                    aria-pressed={viewed?.id === analysis.id}
                  >
                    <span>
                      <strong>Version {analysis.version}</strong>
                      <small>
                        {analysis.statusLabel} ·{" "}
                        {formatDateTime(analysis.createdAt) || "Time unavailable"}
                      </small>
                    </span>
                    {analysis.isSelected && analysis.inputIsCurrent && (
                      <span className="ai-selected-badge">SELECTED VALID</span>
                    )}
                    {analysis.isSelected && !analysis.inputIsCurrent && (
                      <span className="ai-selected-badge stale">
                        INPUTS CHANGED
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </section>
          )}

          {viewed?.status === "completed" && viewed.result && (
            <AiAnalysisResult analysis={viewed} />
          )}
        </>
      )}

      <FormError message={error || workflowError} />

      {stageRecord?.requiresApproval && (
        <>
          <div className="ai-approval-separator">
            <ShieldCheck size={17} />
            <span>
              An Organization Owner must approve a selected, valid analysis.
              Approval and advancement are separate actions.
            </span>
          </div>
          <StageApprovalPanel
            stage={STAGES[1]}
            stageRecord={stageRecord}
            role={role}
            user={user}
            isCurrent={isCurrent}
            readOnly={readOnly}
            pendingAction={workflowBusy}
            onSubmit={onSubmit}
            onApprove={onApprove}
            onReject={onReject}
          />
        </>
      )}

      {!readOnly &&
        isCurrent &&
        !workflowComplete &&
        allows(stageRecord, "advance") && (
        <button
          className="advance-button"
          type="button"
          onClick={onAdvance}
          disabled={Boolean(workflowBusy || pending)}
        >
          {workflowBusy === "advance" && (
            <Loader2 className="spinner" size={16} />
          )}
          Continue to Site Control & Acquisition
          <ChevronRight size={16} />
        </button>
      )}
      {!isCurrent && <CompletedStageNotice />}
    </div>
  );
}

function AiRunCard({
  analysis,
  preservedAnalysis,
  pending,
  readOnly,
  onRetry,
  onCancel,
}) {
  const active = ACTIVE_AI_STATUSES.has(analysis.status);
  const failed = analysis.status === "failed";
  const cancelled = analysis.status === "cancelled";
  const canRetry =
    !readOnly && analysis.allowedActions.includes("retry");
  const canCancel =
    !readOnly && analysis.allowedActions.includes("cancel");

  return (
    <section
      className={`ai-run-card ai-run-${analysis.status}`}
      aria-label={`Latest AI analysis version ${analysis.version}`}
    >
      <div className="ai-run-header">
        <div>
          <div className="card-eyebrow mono">LATEST RUN · VERSION {analysis.version}</div>
          <h2 className="disp">{analysis.statusLabel}</h2>
        </div>
        <span className={`ai-run-status ai-run-status-${analysis.status}`}>
          {active && <Loader2 className="spinner" size={14} />}
          {analysis.statusLabel}
        </span>
      </div>

      {active && (
        <div className="ai-job-progress">
          <div>
            <span>Server job progress</span>
            <strong>{analysis.job.progress}%</strong>
          </div>
          <div
            className="ai-progress-track"
            role="progressbar"
            aria-label="AI analysis progress"
            aria-valuemin="0"
            aria-valuemax="100"
            aria-valuenow={analysis.job.progress}
          >
            <span style={{ width: `${analysis.job.progress}%` }} />
          </div>
          <small>
            Attempt {Math.max(1, analysis.job.attempts)} · Safe to leave or
            refresh this page while the worker continues.
          </small>
        </div>
      )}

      {(failed || cancelled) && (
        <div className="ai-safe-error" role={failed ? "alert" : "status"}>
          <AlertTriangle size={17} />
          <div>
            <strong>
              {failed ? "Analysis failed safely" : "Analysis cancelled"}
            </strong>
            <p>
              {analysis.safeErrorMessage ||
                (cancelled
                  ? "The queued analysis was cancelled."
                  : "The analysis could not be completed.")}
            </p>
            {analysis.safeErrorCode && (
              <span className="mono">ERROR CODE: {analysis.safeErrorCode}</span>
            )}
          </div>
        </div>
      )}

      {preservedAnalysis && (
        <div className="ai-preserved-result" role="status">
          <Check size={17} />
          <p>
            The failed rerun did not replace the selected valid analysis.
            Version {preservedAnalysis.version} remains available for review
            and approval.
          </p>
        </div>
      )}

      {(canRetry || canCancel) && (
        <div className="ai-run-actions">
          {canRetry && (
            <button
              className="primary-button"
              type="button"
              onClick={onRetry}
              disabled={Boolean(pending)}
            >
              {pending === `retry:${analysis.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <RefreshCcw size={16} />
              )}
              Retry analysis
            </button>
          )}
          {canCancel && (
            <button
              className="secondary-button"
              type="button"
              onClick={onCancel}
              disabled={Boolean(pending)}
            >
              {pending === `cancel:${analysis.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <X size={16} />
              )}
              Cancel analysis
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function AiUsageSummary({ usage }) {
  const runsUsed =
    usage.runs_used ??
    usage.analysis_count ??
    usage.completed_analyses ??
    usage.requests ??
    0;
  const runLimit = usage.run_limit ?? null;
  const runsRemaining = usage.runs_remaining ?? null;
  const estimatedCost =
    usage.estimated_cost_usd ?? usage.total_estimated_cost_usd ?? null;
  const estimatedCostLimit = usage.estimated_cost_limit_usd ?? null;
  const estimatedCostRemaining =
    usage.estimated_cost_remaining_usd ?? null;
  const period =
    usage.period_label ||
    [formatDate(usage.period_start), formatDate(usage.period_end)]
      .filter(Boolean)
      .join(" – ") ||
    "Current billing period";

  return (
    <section className="ai-usage-card" aria-label="Workspace AI usage">
      <div>
        <span className="mono">WORKSPACE USAGE</span>
        <strong>{period}</strong>
      </div>
      <div>
        <span>Runs used</span>
        <strong>
          {finiteValue(runsUsed, 0).toLocaleString()}
          {runLimit === null
            ? ""
            : ` of ${finiteValue(runLimit, 0).toLocaleString()}`}
        </strong>
      </div>
      <div>
        <span>Runs remaining</span>
        <strong>
          {runsRemaining === null
            ? "Not reported"
            : finiteValue(runsRemaining, 0).toLocaleString()}
        </strong>
      </div>
      <div>
        <span>Estimated cost</span>
        <strong>
          {estimatedCost === null || estimatedCost === ""
            ? "Not reported"
            : `$${finiteValue(estimatedCost, 0).toFixed(4)}${
                estimatedCostLimit === null
                  ? ""
                  : ` of $${finiteValue(estimatedCostLimit, 0).toFixed(4)}`
              }`}
        </strong>
        {estimatedCostRemaining !== null && (
          <small>
            ${finiteValue(estimatedCostRemaining, 0).toFixed(4)} remaining
          </small>
        )}
      </div>
    </section>
  );
}

function AiAnalysisResult({ analysis }) {
  const result = analysis.result || {};
  const usage = analysis.usage || {};
  const fields = [
    ["Executive summary", result.executive_summary],
    ["Estimated yield", result.estimated_yield],
    ["Assumptions", result.assumptions],
    ["Unknown information", result.unknown_information],
    ["Market considerations", result.market_considerations],
    ["Risks", result.risks],
    ["Mitigations", result.mitigations],
    ["Recommended next actions", result.recommended_next_actions],
  ];

  return (
    <article
      className="ai-result"
      aria-labelledby={`ai-result-title-${analysis.id}`}
    >
      <header className="ai-result-header">
        <div>
          <div className="card-eyebrow mono">
            {analysis.isSelected && analysis.inputIsCurrent
              ? "SELECTED ANALYSIS"
              : "HISTORICAL ANALYSIS"}{" "}
            · VERSION {analysis.version}
          </div>
          <h2 id={`ai-result-title-${analysis.id}`} className="disp">
            Validated feasibility analysis
          </h2>
        </div>
        {analysis.isSelected && analysis.inputIsCurrent ? (
          <span className="ai-selected-badge">SELECTED VALID</span>
        ) : analysis.isSelected ? (
          <span className="ai-selected-badge stale">INPUTS CHANGED</span>
        ) : null}
      </header>

      {analysis.isSelected && !analysis.inputIsCurrent && (
        <div className="ai-safe-error" role="alert">
          <AlertTriangle size={17} />
          <div>
            <strong>Parcel inputs changed after this analysis</strong>
            <p>
              This version is retained for history, but it is not current and
              cannot be submitted for approval. Run a new analysis using the
              saved parcel information.
            </p>
          </div>
        </div>
      )}

      <section className="ai-verdict">
        <span className="mono">VERDICT</span>
        <StructuredValue value={result.verdict} />
      </section>

      <div className="ai-result-sections">
        {fields.map(([label, value]) => (
          <section key={label} className="ai-result-section">
            <h3>{label}</h3>
            <StructuredValue value={value} />
          </section>
        ))}
      </div>

      <section className="ai-analysis-metadata">
        <MetadataFact label="Provider" value={analysis.provider} />
        <MetadataFact label="Model" value={analysis.model} />
        <MetadataFact label="Prompt version" value={analysis.promptVersion} />
        <MetadataFact label="Schema version" value={analysis.schemaVersion} />
        <MetadataFact
          label="Review status"
          value={analysis.reviewStatusLabel}
        />
        <MetadataFact
          label="Created by"
          value={analysis.createdByEmail || "User unavailable"}
        />
        {analysis.reviewedByEmail && (
          <MetadataFact
            label="Reviewed by"
            value={analysis.reviewedByEmail}
          />
        )}
        <MetadataFact
          label="Input tokens"
          value={finiteValue(usage.input_tokens, 0).toLocaleString()}
        />
        <MetadataFact
          label="Output tokens"
          value={finiteValue(usage.output_tokens, 0).toLocaleString()}
        />
        <MetadataFact
          label="Estimated cost"
          value={
            analysis.estimatedCostUsd === null ||
            analysis.estimatedCostUsd === ""
              ? "Not reported"
              : `$${finiteValue(analysis.estimatedCostUsd, 0).toFixed(4)}`
          }
        />
        <MetadataFact
          label="Completed"
          value={formatDateTime(analysis.completedAt) || "Time unavailable"}
        />
      </section>

      <div className="ai-assumption-warning" role="note">
        <AlertTriangle size={17} />
        <p>
          AI output and entered assumptions are projections, not authoritative
          facts or professional advice. A human reviewer must validate them
          before approving this stage.
        </p>
      </div>

      <div className="ai-verification-notice compact" role="note">
        <ShieldCheck size={17} />
        <p>
          {result.verification_notice || AI_VERIFICATION_NOTICE}
        </p>
      </div>
    </article>
  );
}

function StructuredValue({ value }) {
  if (value === null || value === undefined || value === "") {
    return <p className="ai-not-reported">Not reported.</p>;
  }
  if (Array.isArray(value)) {
    if (!value.length) return <p className="ai-not-reported">None reported.</p>;
    return (
      <ul className="ai-structured-list">
        {value.map((item, index) => (
          <li key={typeof item === "string" ? item : index}>
            <StructuredValue value={item} />
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === "object") {
    return (
      <dl className="ai-structured-object">
        {Object.entries(value).map(([key, nested]) => (
          <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd>
              <StructuredValue value={nested} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  if (typeof value === "boolean") return <p>{value ? "Yes" : "No"}</p>;
  return <p>{String(value)}</p>;
}

function MetadataFact({ label, value }) {
  return (
    <div>
      <span className="mono">{label.toUpperCase()}</span>
      <strong>{value || "Not reported"}</strong>
    </div>
  );
}

const FINANCIAL_STATUS_LABELS = {
  draft: "Draft",
  submitted: "Submitted for approval",
  approved: "Approved",
  rejected: "Changes requested",
};

function financialStatusLabel(status) {
  return FINANCIAL_STATUS_LABELS[status] || "Status unavailable";
}

function scenarioAllows(scenario, action) {
  return Boolean(scenario?.allowedActions?.includes(action));
}

function FinancialScenarioStage({
  opportunity,
  stageRecord,
  role,
  user,
  readOnly,
  isCurrent,
  workflowComplete,
  workflowBusy,
  workflowError,
  onAdvance,
  onWorkflowRefresh,
}) {
  const [scenarios, setScenarios] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const [editor, setEditor] = useState(null);
  const [editorError, setEditorError] = useState("");
  const [editorFieldErrors, setEditorFieldErrors] = useState({});
  const [comparisonIds, setComparisonIds] = useState([]);
  const [decision, setDecision] = useState(null);
  const mutationLockRef = useRef(false);
  const editorReturnFocusRef = useRef(null);
  const editorFocusPendingRef = useRef(false);
  const owner = isOwnerRole(role);
  const canCreate = isCurrent && !workflowComplete && !readOnly;
  const mutationsDisabled = Boolean(pending || workflowBusy);

  const loadScenarios = async ({
    quiet = false,
    preserveError = false,
  } = {}) => {
    if (!quiet) setStatus("loading");
    if (!preserveError) setError("");
    try {
      const payload = await listFinancialScenarios(opportunity.id);
      setScenarios(financialScenarioList(payload));
      setStatus("ready");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("error");
    }
  };

  useEffect(() => {
    loadScenarios();
  }, [opportunity.id]);

  const refreshAfterMutation = async () => {
    await loadScenarios({ quiet: true });
    try {
      await onWorkflowRefresh();
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const rememberEditorTrigger = () => {
    const element = document.activeElement;
    editorReturnFocusRef.current = {
      element,
      key: element?.dataset?.financialFocus || "",
    };
  };

  const restoreEditorTrigger = () => {
    editorFocusPendingRef.current = true;
  };

  useEffect(() => {
    if (editor || !editorFocusPendingRef.current) return;
    const remembered = editorReturnFocusRef.current;
    const replacement = remembered?.key
      ? [...document.querySelectorAll("[data-financial-focus]")].find(
          (element) =>
            element.dataset.financialFocus === remembered.key,
        )
      : null;
    const target = remembered?.element?.isConnected
      ? remembered.element
      : replacement;
    editorFocusPendingRef.current = false;
    target?.focus();
  }, [editor, scenarios]);

  const openCreate = () => {
    if (mutationsDisabled) return;
    rememberEditorTrigger();
    setEditor({
      mode: "create",
      scenario: null,
      values: { ...EMPTY_FINANCIAL_SCENARIO },
    });
    setEditorError("");
    setEditorFieldErrors({});
  };

  const openEdit = (scenario) => {
    if (
      mutationsDisabled ||
      readOnly ||
      scenario.status === "approved" ||
      !scenarioAllows(scenario, "edit")
    ) {
      return;
    }
    rememberEditorTrigger();
    setEditor({
      mode: "edit",
      scenario,
      values: {
        ...EMPTY_FINANCIAL_SCENARIO,
        ...scenario.values,
        name: scenario.name,
        strategy: scenario.strategy,
      },
    });
    setEditorError("");
    setEditorFieldErrors({});
  };

  const saveScenario = async (values) => {
    if (mutationLockRef.current) return;
    mutationLockRef.current = true;
    setPending("save");
    setEditorError("");
    setEditorFieldErrors({});
    try {
      const payload = financialScenarioPayload(values, opportunity.id);
      if (editor.mode === "create") {
        await createFinancialScenario(payload);
      } else {
        const { opportunity: _opportunity, ...updatePayload } = payload;
        await updateFinancialScenario(editor.scenario.id, updatePayload);
      }
      await refreshAfterMutation();
      setEditor(null);
      restoreEditorTrigger();
    } catch (requestError) {
      setEditorError(requestError.message);
      setEditorFieldErrors(fieldErrors(requestError));
    } finally {
      mutationLockRef.current = false;
      setPending("");
    }
  };

  const runAction = async (scenario, action, values = {}) => {
    if (
      mutationLockRef.current ||
      mutationsDisabled ||
      readOnly ||
      !scenarioAllows(scenario, action)
    ) {
      return null;
    }
    if (["approve", "reject"].includes(action) && !owner) return null;
    mutationLockRef.current = true;
    setPending(`${action}:${scenario.id}`);
    setError("");
    try {
      const payload = await financialScenarioAction(
        scenario.id,
        action,
        values,
      );
      const returned = normalizeFinancialScenario(payload);
      await refreshAfterMutation();
      if (action === "revise" && returned.id) {
        setEditor({
          mode: "edit",
          scenario: returned,
          values: {
            ...EMPTY_FINANCIAL_SCENARIO,
            ...returned.values,
            name: returned.name,
            strategy: returned.strategy,
          },
        });
        setEditorError("");
        setEditorFieldErrors({});
      }
      return returned;
    } catch (requestError) {
      const conflictMessage = requestError.message;
      setError(conflictMessage);
      if (requestError.status === 409) {
        setDecision(null);
        await loadScenarios({ quiet: true, preserveError: true });
        try {
          await onWorkflowRefresh();
        } catch {
          // Keep the original conflict message visible.
        }
        setError(conflictMessage);
      }
      return null;
    } finally {
      mutationLockRef.current = false;
      setPending("");
    }
  };

  const reviseScenario = (scenario) => {
    if (mutationsDisabled) return;
    rememberEditorTrigger();
    runAction(scenario, "revise");
  };

  const decideScenario = async ({
    comment,
    confirmSelfApproval,
  }) => {
    if (!decision) return;
    const completed = await runAction(decision.scenario, decision.mode, {
      comment,
      confirm_self_approval: confirmSelfApproval,
    });
    if (completed) setDecision(null);
  };

  const toggleComparison = (scenarioId) => {
    setComparisonIds((current) =>
      current.includes(scenarioId)
        ? current.filter((id) => id !== scenarioId)
        : [...current, scenarioId],
    );
  };

  const compared = comparisonIds
    .map((id) => scenarios.find((scenario) => scenario.id === id))
    .filter(Boolean);
  const selectedScenario = scenarios.find((scenario) => scenario.isSelected);
  const stageApprovalState = stageRecord?.approvalState || "editing";

  if (editor) {
    return (
      <FinancialScenarioEditor
        key={`${editor.mode}:${editor.scenario?.id || "new"}`}
        mode={editor.mode}
        values={editor.values}
        errors={editorFieldErrors}
        error={editorError}
        busy={pending === "save"}
        onCancel={() => {
          if (!pending) {
            setEditor(null);
            restoreEditorTrigger();
          }
        }}
        onSave={saveScenario}
      />
    );
  }

  return (
    <div className="stage-page financial-stage" data-testid="financial-stage">
      <div className="financial-heading">
        <div>
          <p className="stage-intro">
            Build and compare server-calculated rent and for-sale projections
            for this opportunity. The selected approved scenario controls the
            Capital Stack & Financing decision gate.
          </p>
        </div>
        {canCreate && (
          <button
            className="primary-button"
            type="button"
            onClick={openCreate}
            disabled={mutationsDisabled}
            data-financial-focus="new-scenario"
          >
            <Plus size={16} /> New scenario
          </button>
        )}
      </div>

      <section className="financial-disclaimer" role="note">
        <AlertTriangle size={17} />
        <div>
          <strong>Projected assumptions—not guaranteed results</strong>
          <p>
            Every assumption is user-entered and editable until approval.
            Django calculates and stores all outputs using the scenario’s
            displayed formula version. Paid Beta formula v1 calculates soft
            costs from total hard construction cost only: units × hard cost
            per unit. Rental operating expenses apply to effective gross
            income. Rental projected profit is stabilized value minus total
            project cost; rental margin uses stabilized value, while
            for-sale margin uses net sell-out. Return on cost is projected
            profit divided by total project cost.
          </p>
          <p>
            Inputs are limited to 1–100,000 units, $0–$10 billion per
            monetary field, 0–100% for general percentages, 0–50% interest,
            more than 0% and no more than 50% cap rate, and 1–600
            amortization months. Review every assumption before an Owner
            approves it.
          </p>
        </div>
      </section>

      {!isCurrent &&
        scenarios.some((scenario) =>
          scenarioAllows(scenario, "revise"),
        ) && (
          <section className="financial-reset-notice" role="note">
            <RefreshCcw size={17} />
            <p>
              Revising an approved scenario reopens Capital Stack & Financing,
              marks the prior finance approval stale, and relocks Stages 6–9 until
              a new scenario is selected and approved.
            </p>
          </section>
        )}

      <section
        className={`finance-gate finance-gate-${stageApprovalState}`}
        aria-label="Capital Stack & Financing approval gate"
      >
        <div>
          <span className="mono">FINANCE PROJECT GATE</span>
          <strong>{approvalStateLabel(stageApprovalState)}</strong>
        </div>
        <p>
          {selectedScenario
            ? `${selectedScenario.name} is selected. ${
                selectedScenario.status === "approved"
                  ? "Its approved decision is recorded."
                  : "It remains a projection until Owner approval."
              }`
            : "Select a scenario before submitting it for Owner approval."}
        </p>
      </section>

      <FormError message={error || workflowError} />

      {status === "loading" && (
        <InlineState title="Loading financial scenarios" loading />
      )}
      {status === "error" && (
        <InlineState
          title="Financial scenarios could not be loaded"
          message={error}
          actionLabel="Try again"
          onAction={loadScenarios}
        />
      )}
      {status === "ready" && scenarios.length === 0 && (
        <InlineState
          Icon={Landmark}
          title="No financial scenarios yet"
          message={
            readOnly
              ? "No saved financial projections are available to review."
              : "Create a rent or for-sale scenario without relying on default assumptions."
          }
          actionLabel={canCreate ? "Create scenario" : undefined}
          onAction={canCreate ? openCreate : undefined}
        />
      )}

      {status === "ready" && scenarios.length > 0 && (
        <>
          <div className="scenario-list-heading">
            <div>
              <div className="card-eyebrow mono">SAVED PROJECTIONS</div>
              <h1 className="disp">Financial scenarios</h1>
            </div>
            <span className="scenario-count mono">
              {scenarios.length} SAVED
            </span>
          </div>
          <div className="scenario-grid">
            {scenarios.map((scenario) => (
              <FinancialScenarioCard
                key={scenario.id}
                scenario={scenario}
                owner={owner}
                readOnly={readOnly}
                busy={pending.endsWith(`:${scenario.id}`)}
                mutationsDisabled={mutationsDisabled}
                compared={comparisonIds.includes(scenario.id)}
                onCompare={() => toggleComparison(scenario.id)}
                onEdit={() => openEdit(scenario)}
                onDuplicate={() => runAction(scenario, "duplicate")}
                onRevise={() => reviseScenario(scenario)}
                onSelect={() => runAction(scenario, "select")}
                onSubmit={() => runAction(scenario, "submit")}
                onApprove={() =>
                  setDecision({ mode: "approve", scenario })
                }
                onReject={() =>
                  setDecision({ mode: "reject", scenario })
                }
              />
            ))}
          </div>
        </>
      )}

      {compared.length > 0 && (
        <FinancialComparison
          scenarios={compared}
          onClear={() => setComparisonIds([])}
        />
      )}

      {!readOnly &&
        isCurrent &&
        !workflowComplete &&
        allows(stageRecord, "advance") && (
          <button
            className="advance-button"
            type="button"
            onClick={onAdvance}
            disabled={Boolean(pending || workflowBusy)}
          >
            {workflowBusy === "advance" && (
              <Loader2 className="spinner" size={16} />
            )}
            Continue to Horizontal Development
            <ChevronRight size={16} />
          </button>
        )}
      {!isCurrent && <CompletedStageNotice />}

      {decision && (
        <ApprovalDecisionDialog
          mode={decision.mode}
          stage={{
            label: `${decision.scenario.name} financial scenario`,
          }}
          approval={{
            requesterEmail:
              decision.scenario.submittedByEmail ||
              decision.scenario.authorEmail,
          }}
          directOwnerDecision={
            decision.mode === "approve" &&
            decision.scenario.status !== "submitted"
          }
          snapshot={stageRecord?.decisionSnapshot}
          user={user}
          busy={pending === `${decision.mode}:${decision.scenario.id}`}
          error={error}
          onClose={() => {
            if (!pending) setDecision(null);
          }}
          onConfirm={decideScenario}
        />
      )}
    </div>
  );
}

function FinancialScenarioEditor({
  mode,
  values: initialValues,
  errors,
  error,
  busy,
  onCancel,
  onSave,
}) {
  const [values, setValues] = useState(initialValues);
  const headingRef = useRef(null);
  const update = (key) => (value) =>
    setValues((current) => ({ ...current, [key]: value }));
  const activeInputs =
    values.strategy === "rent"
      ? FINANCIAL_RENT_INPUTS
      : values.strategy === "sell"
        ? FINANCIAL_SELL_INPUTS
        : [];

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const submit = (event) => {
    event.preventDefault();
    onSave(values);
  };

  return (
    <div className="financial-editor">
      <button
        className="back-button"
        type="button"
        onClick={onCancel}
        disabled={busy}
      >
        <ArrowLeft size={15} /> Back to scenarios
      </button>
      <div className="card-eyebrow mono">
        {mode === "create" ? "NEW PROJECTION" : "EDIT PROJECTION"}
      </div>
      <h1 ref={headingRef} className="disp" tabIndex="-1">
        {mode === "create"
          ? "Create a financial scenario"
          : `Edit ${initialValues.name}`}
      </h1>
      <p className="stage-intro">
        Begin with blank assumptions. Saving sends these inputs to Django,
        which performs and stores every authoritative calculation.
      </p>
      <form className="financial-form" onSubmit={submit}>
        <FormSection title="Scenario identity" eyebrow="01 · STRATEGY">
          <div className="form-grid">
            <TextInput
              label="Scenario name"
              value={values.name}
              onChange={update("name")}
              error={errors.name}
              placeholder="Base case rental"
              maxLength="160"
              required
            />
            <label className="text-input" htmlFor="input-strategy">
              <span className="field-label">STRATEGY</span>
              <select
                id="input-strategy"
                value={values.strategy}
                onChange={(event) => update("strategy")(event.target.value)}
                aria-invalid={Boolean(errors.strategy)}
                aria-describedby={
                  errors.strategy ? "input-strategy-help" : undefined
                }
                required
              >
                <option value="">Select rent or for-sale</option>
                <option value="rent">Rent</option>
                <option value="sell">For-sale</option>
              </select>
              {errors.strategy && (
                <span id="input-strategy-help" className="field-error">
                  {errors.strategy}
                </span>
              )}
            </label>
          </div>
        </FormSection>

        <FormSection title="Common assumptions" eyebrow="02 · PROJECT COST">
          <div className="form-grid financial-input-grid">
            {FINANCIAL_COMMON_INPUTS.map((input) => (
              <FinancialInput
                key={input.key}
                input={input}
                value={values[input.key]}
                error={errors[input.key]}
                onChange={update(input.key)}
              />
            ))}
          </div>
        </FormSection>

        {values.strategy && (
          <FormSection
            title={
              values.strategy === "rent"
                ? "Rental assumptions"
                : "For-sale assumptions"
            }
            eyebrow={`03 · ${values.strategy === "rent" ? "OPERATIONS & DEBT" : "DISPOSITION"}`}
          >
            <div className="form-grid financial-input-grid">
              {activeInputs.map((input) => (
                <FinancialInput
                  key={input.key}
                  input={input}
                  value={values[input.key]}
                  error={errors[input.key]}
                  onChange={update(input.key)}
                />
              ))}
            </div>
          </FormSection>
        )}

        <section className="financial-disclaimer compact" role="note">
          <AlertTriangle size={16} />
          <p>
            These are editable projections, not promises, appraisals, lending
            terms, or investment advice. No output is calculated in this
            browser form.
          </p>
        </section>
        <FormError message={error} />
        <div className="form-actions">
          <button
            className="secondary-button"
            type="button"
            onClick={onCancel}
            disabled={busy}
          >
            Cancel
          </button>
          <SubmitButton submitting={busy}>
            Save and calculate on server
          </SubmitButton>
        </div>
      </form>
    </div>
  );
}

function FinancialInput({ input, value, error, onChange }) {
  return (
    <TextInput
      label={input.label}
      type="number"
      value={value}
      onChange={onChange}
      error={error}
      hint={input.hint}
      min={input.min}
      max={input.max}
      step={input.step}
      inputMode="decimal"
      required
    />
  );
}

function FinancialScenarioCard({
  scenario,
  owner,
  readOnly,
  busy,
  mutationsDisabled,
  compared,
  onCompare,
  onEdit,
  onDuplicate,
  onRevise,
  onSelect,
  onSubmit,
  onApprove,
  onReject,
}) {
  const outputs =
    scenario.strategy === "rent"
      ? FINANCIAL_RENT_OUTPUTS
      : FINANCIAL_SELL_OUTPUTS;
  const mutating = !readOnly;
  const requester =
    scenario.submittedByEmail || scenario.authorEmail || "Not recorded";
  const headingId = `scenario-title-${scenario.id}`;

  return (
    <article
      className={`scenario-card scenario-${scenario.status} ${
        scenario.isSelected ? "selected" : ""
      }`}
      data-testid={`scenario-${scenario.id}`}
      aria-labelledby={headingId}
    >
      <div className="scenario-card-header">
        <div>
          <div className="scenario-badges">
            <span className={`scenario-badge status-${scenario.status}`}>
              {scenario.status === "approved" ? "APPROVED" : "PROJECTED"}
            </span>
            {scenario.isSelected && (
              <span className="scenario-badge selected-badge">SELECTED</span>
            )}
          </div>
          <h2 id={headingId} className="disp">
            {scenario.name}
          </h2>
          <p>
            {scenario.strategy === "rent"
              ? "Rental strategy"
              : scenario.strategy === "sell"
                ? "For-sale strategy"
                : "Strategy not recorded"}
            {" · "}Version {scenario.version}
          </p>
        </div>
        <span
          className={`approval-status approval-status-${scenario.status}`}
          role="status"
        >
          {financialStatusLabel(scenario.status)}
        </span>
      </div>

      <div className="scenario-meta">
        <span>
          <strong>Formula</strong> {scenario.formulaVersion}
        </span>
        <span>
          <strong>Author</strong> {scenario.authorEmail || "Not recorded"}
        </span>
        <span>
          <strong>Updated</strong> {formatDate(scenario.updatedAt)}
        </span>
      </div>

      <div className="scenario-output-grid">
        {outputs.map(([key, label, type]) => (
          <div className="scenario-output" key={key}>
            <span className="mono">{label.toUpperCase()}</span>
            <strong>{formatFinancialValue(scenario.outputs[key], type)}</strong>
          </div>
        ))}
      </div>

      <details className="scenario-inputs">
        <summary>Review saved assumptions</summary>
        <div className="scenario-input-grid">
          {[
            ...FINANCIAL_COMMON_INPUTS,
            ...(scenario.strategy === "rent"
              ? FINANCIAL_RENT_INPUTS
              : FINANCIAL_SELL_INPUTS),
          ].map(({ key, label, hint }) => (
            <div key={key}>
              <span>{label}</span>
              <strong>
                {displayDecimal(scenario.values[key], {
                  digits: 4,
                  trim: true,
                  prefix: hint?.startsWith("USD") ? "$" : "",
                  suffix: hint?.includes("%") ? "%" : "",
                })}
              </strong>
            </div>
          ))}
        </div>
      </details>

      {(scenario.submittedAt || scenario.decidedAt || scenario.comment) && (
        <div className="scenario-decision-record">
          {scenario.submittedAt && (
            <span>
              Submitted by {requester} on{" "}
              {formatDateTime(scenario.submittedAt)}
            </span>
          )}
          {scenario.decidedAt && (
            <span>
              Decided by {scenario.decidedByEmail || "Owner"} on{" "}
              {formatDateTime(scenario.decidedAt)}
            </span>
          )}
          {scenario.comment && (
            <p>
              <strong>Decision comment:</strong> {scenario.comment}
            </p>
          )}
        </div>
      )}

      <div className="scenario-card-actions">
        <button
          className={`comparison-toggle ${compared ? "active" : ""}`}
          type="button"
          aria-pressed={compared}
          aria-label={
            compared
              ? `Remove ${scenario.name} from comparison`
              : `Add ${scenario.name} to comparison`
          }
          onClick={onCompare}
        >
          {compared ? <Check size={14} /> : <Plus size={14} />}
          {compared ? "In comparison" : "Compare"}
        </button>
        {mutating && scenarioAllows(scenario, "edit") && (
          <button
            className="secondary-button"
            type="button"
            aria-label={`Edit ${scenario.name}`}
            onClick={onEdit}
            disabled={mutationsDisabled}
            data-financial-focus={`edit-${scenario.id}`}
          >
            <Pencil size={14} /> Edit
          </button>
        )}
        {mutating && scenarioAllows(scenario, "duplicate") && (
          <button
            className="secondary-button"
            type="button"
            aria-label={`Duplicate ${scenario.name}`}
            onClick={onDuplicate}
            disabled={mutationsDisabled}
          >
            Duplicate
          </button>
        )}
        {mutating && scenarioAllows(scenario, "revise") && (
          <button
            className="secondary-button"
            type="button"
            aria-label={`Revise ${scenario.name}`}
            onClick={onRevise}
            disabled={mutationsDisabled}
            data-financial-focus={`revise-${scenario.id}`}
          >
            <RefreshCcw size={14} /> Revise
          </button>
        )}
        {mutating &&
          !scenario.isSelected &&
          scenarioAllows(scenario, "select") && (
          <button
            className="secondary-button"
            type="button"
            aria-label={`Select ${scenario.name}`}
            onClick={onSelect}
            disabled={mutationsDisabled}
          >
            <ShieldCheck size={14} /> Select
          </button>
        )}
        {mutating && scenarioAllows(scenario, "submit") && (
          <button
            className="primary-button"
            type="button"
            aria-label={`Submit ${scenario.name} for approval`}
            onClick={onSubmit}
            disabled={mutationsDisabled}
          >
            <Send size={14} /> Submit for approval
          </button>
        )}
        {mutating && owner && scenarioAllows(scenario, "approve") && (
          <button
            className="primary-button"
            type="button"
            aria-label={`Approve ${scenario.name} scenario`}
            onClick={onApprove}
            disabled={mutationsDisabled}
          >
            <Check size={14} /> Approve scenario
          </button>
        )}
        {mutating && owner && scenarioAllows(scenario, "reject") && (
          <button
            className="secondary-button reject-button"
            type="button"
            aria-label={`Reject ${scenario.name} scenario`}
            onClick={onReject}
            disabled={mutationsDisabled}
          >
            <X size={14} /> Reject scenario
          </button>
        )}
        {busy && <Loader2 className="spinner" size={16} aria-label="Saving" />}
      </div>
    </article>
  );
}

function FinancialComparison({ scenarios, onClear }) {
  const rows = [
    ...FINANCIAL_RENT_OUTPUTS,
    ...FINANCIAL_SELL_OUTPUTS.filter(
      ([key]) =>
        !FINANCIAL_RENT_OUTPUTS.some(([rentKey]) => rentKey === key),
    ),
  ];

  return (
    <section className="scenario-comparison" aria-labelledby="comparison-title">
      <div className="scenario-comparison-heading">
        <div>
          <div className="card-eyebrow mono">SIDE-BY-SIDE PROJECTIONS</div>
          <h2 id="comparison-title" className="disp">
            Scenario comparison
          </h2>
        </div>
        <button className="secondary-button" type="button" onClick={onClear}>
          Clear comparison
        </button>
      </div>
      <div className="comparison-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Metric</th>
              {scenarios.map((scenario) => (
                <th scope="col" key={scenario.id}>
                  {scenario.name}
                  <span>
                    {scenario.strategy === "rent" ? "Rent" : "For-sale"} · v
                    {scenario.version}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([key, label, type]) => (
              <tr key={key}>
                <th scope="row">{label}</th>
                {scenarios.map((scenario) => {
                  const applicable =
                    scenario.strategy === "rent"
                      ? FINANCIAL_RENT_OUTPUTS.some(
                          ([outputKey]) => outputKey === key,
                        )
                      : FINANCIAL_SELL_OUTPUTS.some(
                          ([outputKey]) => outputKey === key,
                        );
                  return (
                    <td key={scenario.id}>
                      {applicable
                        ? formatFinancialValue(
                            scenario.outputs[key],
                            type,
                          )
                        : "N/A"}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function PlannedStage({
  stageIndex: index,
  opportunity,
  stageRecord,
  isCurrent,
  workflowComplete,
}) {
  const stage = STAGES[index];
  const Icon = stage.Icon;
  const content = PLANNED_STAGE_CONTENT[stageRecord?.key] || {
    purpose: "This stage workspace is being designed.",
    scope: [],
    unlocks: STAGES[index + 1]?.label || "Workflow completion",
  };
  return (
    <div className="stage-page planned-stage" data-testid="planned-stage">
      <p className="stage-intro">
        {content.purpose}
      </p>
      <section className="phase-placeholder-card">
        <span className="placeholder-icon">
          <Icon size={25} />
        </span>
        <div className="phase-tag mono">PLANNED · NOT YET AVAILABLE</div>
        <h1 className="disp">{stage.label}</h1>
        <p>
          {stageRecord?.availabilityMessage ||
            `${stage.label} is not yet implemented in the paid beta.`}
        </p>
        <div className="placeholder-context">
          <span className="mono">ACTIVE OPPORTUNITY</span>
          <strong>{opportunity.name}</strong>
          <small>{opportunity.market || "Market not entered"}</small>
        </div>
      </section>
      <section className="planned-stage-scope" aria-label="Planned workspace scope">
        <div className="card-eyebrow mono">PLANNED WORKSPACE SCOPE</div>
        <ul>
          {content.scope.map((item) => (
            <li key={item}>
              <CircleDot size={14} />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </section>
      {isCurrent && !workflowComplete && (
        <div className="acquisition-advance-lock" role="status">
          <ShieldCheck size={18} />
          <span>
            Advancement is blocked until the real {stage.label} workspace and
            its business prerequisites are implemented. Completing this empty
            screen cannot unlock {content.unlocks}.
          </span>
        </div>
      )}
      {!isCurrent && <CompletedStageNotice />}
    </div>
  );
}

function StageApprovalPanel({
  stage,
  stageRecord,
  role,
  user,
  isCurrent,
  readOnly,
  pendingAction,
  onSubmit,
  onApprove,
  onReject,
}) {
  const state = stageRecord.approvalState;
  const approval = stageRecord.approval;
  const owner = isOwnerRole(role);
  const requesterIsCurrentUser = isSelfApprovalForUser(approval, user);
  const canSubmit =
    isCurrent && !readOnly && allows(stageRecord, "submit");
  const canApprove =
    isCurrent && !readOnly && owner && allows(stageRecord, "approve");
  const canReject =
    isCurrent && !readOnly && owner && allows(stageRecord, "reject");
  const directOwnerDecision = canApprove && state !== "requested";
  const statusCopy = {
    editing: owner
      ? "Review the selected, human-verified analysis and make the owner decision directly."
      : "Complete the selected analysis, then request owner approval.",
    requested: owner
      ? "Review the submitted stage, then approve it or return it with a clear comment."
      : "This stage is waiting for an Organization Owner to review it.",
    approved:
      "The approval is recorded. Advancement remains a separate, explicit action.",
    rejected:
      "The reviewer requested changes. Address the feedback, then resubmit this stage.",
    stale:
      "The underlying opportunity changed after approval. Resubmit the current version before advancing.",
  }[state];

  return (
    <section
      className={`approval-panel approval-panel-${state}`}
      data-testid="approval-panel"
      aria-labelledby={`approval-heading-${stageRecord.sequence}`}
    >
      <div className="approval-panel-header">
        <div>
          <div className="approval-kicker mono">
            {directOwnerDecision
              ? "DIRECT OWNER DECISION"
              : "MATERIAL BUSINESS DECISION"}
          </div>
          <h2
            id={`approval-heading-${stageRecord.sequence}`}
            className="disp"
          >
            Stage review
          </h2>
        </div>
        <span
          className={`approval-status approval-status-${state}`}
          data-testid="approval-status"
          role="status"
        >
          {approvalStateLabel(state)}
        </span>
      </div>
      <p className="approval-copy">{statusCopy}</p>

      {approval.materialSnapshot &&
        ["approved", "rejected", "stale"].includes(state) && (
          <DecisionSnapshot snapshot={approval.materialSnapshot} />
        )}

      {(approval.requesterEmail || approval.requestedAt) && (
        <div className="approval-meta-grid">
          <ApprovalMeta
            label="Requested by"
            value={approval.requesterEmail || "Unknown team member"}
          />
          <ApprovalMeta
            label="Requested"
            value={formatDateTime(approval.requestedAt) || "Time unavailable"}
          />
          {approval.deciderEmail && (
            <ApprovalMeta label="Decided by" value={approval.deciderEmail} />
          )}
          {approval.decidedAt && (
            <ApprovalMeta
              label="Decision time"
              value={formatDateTime(approval.decidedAt)}
            />
          )}
        </div>
      )}

      {state === "rejected" && (
        <div className="approval-reason" role="note">
          <AlertTriangle size={16} />
          <div>
            <strong>Reviewer comment</strong>
            <p>{approval.decisionComment || "No comment was recorded."}</p>
          </div>
        </div>
      )}

      {state === "approved" && approval.decisionComment && (
        <div className="approval-reason approval-note" role="note">
          <Check size={16} />
          <div>
            <strong>Approval comment</strong>
            <p>{approval.decisionComment}</p>
          </div>
        </div>
      )}

      {state === "stale" && (
        <div className="approval-reason stale-reason" role="note">
          <RefreshCcw size={16} />
          <div>
            <strong>Why this submission is stale</strong>
            <p>
              {approval.staleReason ||
                "Material opportunity information changed after the decision."}
            </p>
          </div>
        </div>
      )}

      {state === "approved" && requesterIsCurrentUser && (
        <div className="self-approval-record mono">
          {approval.selfApprovalConfirmed
            ? "SELF-APPROVAL CONFIRMATION RECORDED"
            : "SUBMITTED BY CURRENT USER"}
        </div>
      )}

      {(canSubmit || canApprove || canReject) && (
        <div className="approval-actions">
          {canSubmit && (
            <button
              className="primary-button"
              type="button"
              onClick={onSubmit}
              disabled={Boolean(pendingAction)}
            >
              {pendingAction === "submit" ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <Send size={16} />
              )}
              {state === "rejected" || state === "stale"
                ? `Resubmit ${stage.label} for approval`
                : `Submit ${stage.label} for approval`}
            </button>
          )}
          {canApprove && (
            <button
              className="primary-button"
              type="button"
              onClick={onApprove}
              disabled={Boolean(pendingAction)}
            >
              <Check size={16} /> Approve {stage.label}
            </button>
          )}
          {canReject && (
            <button
              className="secondary-button reject-button"
              type="button"
              onClick={onReject}
              disabled={Boolean(pendingAction)}
            >
              <X size={16} /> Reject {stage.label}
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function ApprovalMeta({ label, value }) {
  return (
    <div className="approval-meta">
      <span className="mono">{label.toUpperCase()}</span>
      <strong>{value}</strong>
    </div>
  );
}

function DecisionSnapshot({ snapshot, compact = false }) {
  if (!snapshot) {
    return (
      <div className="decision-snapshot decision-snapshot-empty" role="note">
        <ShieldCheck size={16} />
        <span>
          BuildSight will capture the current immutable decision snapshot when
          you confirm.
        </span>
      </div>
    );
  }
  const parcel = snapshot.parcel || snapshot.opportunity?.parcel || {};
  const analysis = snapshot.ai_analysis || {};
  const scenario = snapshot.financial_scenario || {};
  const facts = [
    ["Opportunity", snapshot.opportunity?.name],
    [
      "Parcel",
      [parcel.address_line1, parcel.city, parcel.state]
        .filter(Boolean)
        .join(", "),
    ],
    [
      "Analysis",
      analysis.id
        ? `Version ${analysis.version || "—"} · ${analysis.model || "configured model"}`
        : "",
    ],
    [
      "Financial scenario",
      scenario.id
        ? `Version ${scenario.version || "—"} · ${scenario.strategy || "strategy"}`
        : "",
    ],
    ["Stage", snapshot.stage?.key?.replaceAll("_", " ")],
  ].filter(([, value]) => value);
  return (
    <div
      className={`decision-snapshot ${compact ? "decision-snapshot-compact" : ""}`}
      role="note"
      aria-label="Decision snapshot"
    >
      <div className="decision-snapshot-heading">
        <ShieldCheck size={16} />
        <strong>Immutable decision snapshot</strong>
      </div>
      <dl>
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function ApprovalDecisionDialog({
  mode,
  stage,
  approval,
  directOwnerDecision = false,
  snapshot = null,
  user,
  busy,
  error,
  onClose,
  onConfirm,
}) {
  const [comment, setComment] = useState("");
  const [selfConfirmed, setSelfConfirmed] = useState(false);
  const commentRef = useRef(null);
  const dialogRef = useRef(null);
  const isApproval = mode === "approve";
  const requiresSelfConfirmation =
    isApproval &&
    (directOwnerDecision || isSelfApprovalForUser(approval, user));
  const invalid =
    busy ||
    (!isApproval && !comment.trim()) ||
    (requiresSelfConfirmation && !selfConfirmed);
  const title = `${isApproval ? "Approve" : "Reject"} ${stage.label}`;

  useEffect(() => {
    const previouslyFocused = document.activeElement;
    const appShell = dialogRef.current?.closest(".app-shell");
    const backgroundElements = appShell
      ? [...appShell.children].filter(
          (element) => !element.contains(dialogRef.current),
        )
      : [];
    const previousBackgroundState = backgroundElements.map((element) => ({
      element,
      inert: element.inert,
      ariaHidden: element.getAttribute("aria-hidden"),
    }));

    backgroundElements.forEach((element) => {
      element.inert = true;
      element.setAttribute("aria-hidden", "true");
    });
    commentRef.current?.focus();

    return () => {
      previousBackgroundState.forEach(({ element, inert, ariaHidden }) => {
        element.inert = inert;
        if (ariaHidden === null) element.removeAttribute("aria-hidden");
        else element.setAttribute("aria-hidden", ariaHidden);
      });
      if (previouslyFocused?.isConnected) previouslyFocused.focus();
    };
  }, []);

  useEffect(() => {
    const closeOnEscape = (event) => {
      if (event.key === "Escape" && !busy) {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;

      const focusable = [
        ...(dialogRef.current?.querySelectorAll(
          'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
        ) || []),
      ];
      if (!focusable.length) {
        event.preventDefault();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [busy, onClose]);

  const submit = (event) => {
    event.preventDefault();
    if (invalid) return;
    onConfirm({
      comment: comment.trim(),
      confirmSelfApproval: requiresSelfConfirmation
        ? selfConfirmed
        : false,
    });
  };

  return (
    <div className="approval-dialog-backdrop">
      <section
        ref={dialogRef}
        className="approval-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="approval-dialog-title"
      >
        <div className="approval-dialog-header">
          <div>
            <div className="approval-kicker mono">
              {isApproval ? "APPROVAL DECISION" : "CHANGES REQUESTED"}
            </div>
            <h2 id="approval-dialog-title" className="disp">
              {title}
            </h2>
          </div>
          <button
            className="dialog-close"
            type="button"
            aria-label="Close review dialog"
            onClick={onClose}
            disabled={busy}
          >
            <X size={18} />
          </button>
        </div>
        <form onSubmit={submit}>
          {isApproval && (
            <DecisionSnapshot
              snapshot={snapshot || approval?.materialSnapshot}
              compact
            />
          )}
          <label className="text-input" htmlFor="approval-comment">
            <span className="field-label">
              {isApproval ? "DECISION COMMENT (OPTIONAL)" : "REJECTION COMMENT"}
            </span>
            <textarea
              ref={commentRef}
              id="approval-comment"
              rows="4"
              maxLength="2000"
              required={!isApproval}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder={
                isApproval
                  ? "Add context for the approval record"
                  : "Explain what must change before resubmission"
              }
            />
          </label>

          {requiresSelfConfirmation && (
            <label className="self-approval-confirmation">
              <input
                type="checkbox"
                checked={selfConfirmed}
                onChange={(event) => setSelfConfirmed(event.target.checked)}
              />
              <span>
                <strong>
                  {directOwnerDecision
                    ? "I reviewed this snapshot and authorize this decision."
                    : "I understand I am approving my own submission."}
                </strong>
                This acknowledgement will be recorded in the audit history.
              </span>
            </label>
          )}

          <FormError message={error} />
          <div className="approval-dialog-actions">
            <button
              className="secondary-button"
              type="button"
              onClick={onClose}
              disabled={busy}
            >
              Cancel
            </button>
            <button
              className={isApproval ? "primary-button" : "primary-button danger-button"}
              type="submit"
              disabled={invalid}
            >
              {busy && <Loader2 className="spinner" size={16} />}
              {isApproval ? "Confirm approval" : "Confirm rejection"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function emptyTaskValues(stageRecord = null) {
  return {
    title: "",
    description: "",
    status: "open",
    priority: "normal",
    assignee: "",
    dueAt: "",
    stageRecord: stageRecord?.id || "",
  };
}

function CollaborationDrawer({
  opportunity,
  stageRecord,
  organization,
  user,
  readOnly,
  onClose,
}) {
  const [tab, setTab] = useState("tasks");
  const [tasks, setTasks] = useState([]);
  const [memberships, setMemberships] = useState([]);
  const [comments, setComments] = useState([]);
  const [loadState, setLoadState] = useState("loading");
  const [commentState, setCommentState] = useState("idle");
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const [taskFilter, setTaskFilter] = useState("open");
  const [taskForm, setTaskForm] = useState(null);
  const [taskValues, setTaskValues] = useState(() =>
    emptyTaskValues(stageRecord),
  );
  const [selectedTask, setSelectedTask] = useState(null);
  const [commentBody, setCommentBody] = useState("");
  const [editingComment, setEditingComment] = useState(null);
  const [editCommentBody, setEditCommentBody] = useState("");
  const closeButtonRef = useRef(null);
  const drawerRef = useRef(null);
  const timezone = timezoneName(organization);
  const currentMembership = memberships.find(
    (membership) => membership.userId === user?.id,
  );

  const mergeTask = (next) => {
    setTasks((current) => {
      const without = current.filter((task) => task.id !== next.id);
      return [next, ...without].sort((left, right) => {
        const leftTime = Date.parse(left.updatedAt || left.createdAt || "") || 0;
        const rightTime =
          Date.parse(right.updatedAt || right.createdAt || "") || 0;
        return rightTime - leftTime;
      });
    });
    setSelectedTask((current) =>
      current?.id === next.id ? next : current,
    );
  };

  const loadCollaboration = async ({ quiet = false } = {}) => {
    if (!quiet) setLoadState("loading");
    setError("");
    try {
      const [taskPayload, membershipPayload] = await Promise.all([
        listTasks({ opportunity: opportunity.id }),
        listMemberships(),
      ]);
      setTasks(taskList(taskPayload));
      setMemberships(membershipList(membershipPayload));
      setLoadState("ready");
    } catch (requestError) {
      setError(requestError.message);
      if (!quiet) setLoadState("error");
    }
  };

  const loadDiscussion = async () => {
    setCommentState("loading");
    setError("");
    try {
      const payload = await listComments(
        selectedTask
          ? { task: selectedTask.id }
          : { opportunity: opportunity.id },
      );
      setComments(commentList(payload));
      setCommentState("ready");
    } catch (requestError) {
      setError(requestError.message);
      setCommentState("error");
    }
  };

  useEffect(() => {
    loadCollaboration();
  }, [opportunity.id]);

  useEffect(() => {
    if (tab === "discussion") loadDiscussion();
  }, [tab, selectedTask?.id, opportunity.id]);

  useEffect(() => {
    const previouslyFocused = document.activeElement;
    closeButtonRef.current?.focus();
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [
        ...drawerRef.current.querySelectorAll(
          'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [href]:not([aria-disabled="true"])',
        ),
      ];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previouslyFocused?.focus?.();
    };
  }, [onClose]);

  const openNewTask = () => {
    setTaskValues(emptyTaskValues(stageRecord));
    setTaskForm("new");
    setError("");
  };

  const openTaskEdit = (task) => {
    setTaskValues({
      title: task.title,
      description: task.description,
      status: task.status,
      priority: task.priority,
      assignee: task.assignee || "",
      dueAt: dueInputValue(task.dueAt, task.workspaceTimezone || timezone),
      stageRecord: task.stageRecord || "",
    });
    setTaskForm(task.id);
    setError("");
  };

  const saveTask = async (event) => {
    event.preventDefault();
    if (readOnly || pending) return;
    const title = taskValues.title.trim();
    if (!title) {
      setError("Enter a task title.");
      return;
    }
    const dueAt = dueInputToUtc(taskValues.dueAt, timezone);
    if (taskValues.dueAt && !dueAt) {
      setError(
        `Choose a valid local due time in ${timezone}.`,
      );
      return;
    }
    const values = {
      title,
      description: taskValues.description.trim(),
      status: taskValues.status,
      priority: taskValues.priority,
      assignee: taskValues.assignee || null,
      due_at: dueAt || null,
      stage_record: taskValues.stageRecord || null,
    };
    setPending(taskForm === "new" ? "create-task" : `edit:${taskForm}`);
    setError("");
    try {
      const payload =
        taskForm === "new"
          ? await createTask({
              ...values,
              opportunity: opportunity.id,
            })
          : await updateTask(taskForm, values);
      mergeTask(normalizeTask(payload));
      setTaskForm(null);
      setTaskValues(emptyTaskValues(stageRecord));
      window.dispatchEvent(
        new Event("buildsight:notifications-changed"),
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const changeTaskStatus = async (task, nextStatus) => {
    if (
      readOnly ||
      pending ||
      !task.allowedActions.includes("edit")
    )
      return;
    setPending(`status:${task.id}`);
    setError("");
    try {
      const payload = await updateTask(task.id, { status: nextStatus });
      mergeTask(normalizeTask(payload));
      window.dispatchEvent(
        new Event("buildsight:notifications-changed"),
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const openTaskDiscussion = (task) => {
    setSelectedTask(task);
    setComments([]);
    setCommentBody("");
    setEditingComment(null);
    setTab("discussion");
  };

  const submitComment = async (event) => {
    event.preventDefault();
    if (readOnly || pending || !commentBody.trim()) return;
    setPending("comment");
    setError("");
    try {
      const payload = await createComment({
        ...(selectedTask
          ? { task: selectedTask.id }
          : { opportunity: opportunity.id }),
        body: commentBody.trim(),
      });
      const created = normalizeComment(payload);
      setComments((current) => [...current, created]);
      setCommentBody("");
      window.dispatchEvent(
        new Event("buildsight:notifications-changed"),
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const saveCommentEdit = async (event) => {
    event.preventDefault();
    if (!editingComment || pending || !editCommentBody.trim()) return;
    setPending(`comment:${editingComment.id}`);
    setError("");
    try {
      const payload = await updateComment(
        editingComment.id,
        editCommentBody.trim(),
      );
      const updated = normalizeComment(payload);
      setComments((current) =>
        current.map((comment) =>
          comment.id === updated.id ? updated : comment,
        ),
      );
      setEditingComment(null);
      setEditCommentBody("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const visibleTasks = tasks.filter((task) => {
    if (taskFilter === "all") return true;
    if (taskFilter === "mine") {
      return Boolean(
        currentMembership && task.assignee === currentMembership.id,
      );
    }
    if (taskFilter === "overdue") return task.isOverdue;
    if (taskFilter === "upcoming") {
      return Boolean(
        task.dueAt &&
          !task.isOverdue &&
          !["completed", "cancelled"].includes(task.status) &&
          Date.parse(task.dueAt) >= Date.now(),
      );
    }
    return !["completed", "cancelled"].includes(task.status);
  });

  return (
    <div
      className="collaboration-drawer-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        ref={drawerRef}
        className="collaboration-drawer ui"
        role="dialog"
        aria-modal="true"
        aria-labelledby="collaboration-drawer-title"
      >
        <header className="collaboration-drawer-header">
          <div>
            <div className="card-eyebrow mono">OPPORTUNITY TEAMWORK</div>
            <h1 id="collaboration-drawer-title" className="disp">
              Collaboration
            </h1>
            <p>
              {opportunity.name} · due times shown in {timezone}
            </p>
          </div>
          <button
            ref={closeButtonRef}
            className="dialog-close"
            type="button"
            onClick={onClose}
            aria-label="Close collaboration"
          >
            <X size={17} />
          </button>
        </header>

        <div className="collaboration-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "tasks"}
            className={tab === "tasks" ? "active" : ""}
            onClick={() => setTab("tasks")}
          >
            <ListTodo size={16} /> Tasks
            <span>{tasks.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "discussion"}
            className={tab === "discussion" ? "active" : ""}
            onClick={() => {
              setSelectedTask(null);
              setTab("discussion");
            }}
          >
            <MessageSquare size={16} /> Discussion
          </button>
        </div>

        <FormError message={error} />

        <div className="collaboration-drawer-content bs-scroll">
          {tab === "tasks" ? (
            <>
              <div className="task-toolbar">
                <div
                  className="task-filter-group"
                  role="group"
                  aria-label="Filter tasks"
                >
                  {[
                    ["open", "Open"],
                    ["mine", "Mine"],
                    ["upcoming", "Upcoming"],
                    ["overdue", "Overdue"],
                    ["all", "All"],
                  ].map(([value, label]) => (
                    <button
                      key={value}
                      type="button"
                      className={taskFilter === value ? "active" : ""}
                      aria-pressed={taskFilter === value}
                      onClick={() => setTaskFilter(value)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {!readOnly && !taskForm && (
                  <button
                    className="primary-button"
                    type="button"
                    onClick={openNewTask}
                  >
                    <Plus size={15} /> New task
                  </button>
                )}
              </div>

              {taskForm && !readOnly && (
                <TaskEditor
                  values={taskValues}
                  setValues={setTaskValues}
                  memberships={memberships}
                  stages={opportunity.stages}
                  timezone={timezone}
                  editing={taskForm !== "new"}
                  pending={Boolean(pending)}
                  onSubmit={saveTask}
                  onCancel={() => {
                    setTaskForm(null);
                    setError("");
                  }}
                />
              )}

              {loadState === "loading" ? (
                <div className="collaboration-empty">
                  <Loader2 className="spinner" size={20} />
                  <span>Loading saved tasks</span>
                </div>
              ) : loadState === "error" ? (
                <div className="collaboration-empty">
                  <AlertTriangle size={20} />
                  <button
                    className="secondary-button"
                    type="button"
                    onClick={() => loadCollaboration()}
                  >
                    Try again
                  </button>
                </div>
              ) : visibleTasks.length === 0 ? (
                <div className="collaboration-empty">
                  <CheckCircle2 size={23} />
                  <div>
                    <strong>No matching tasks</strong>
                    <span>
                      {taskFilter === "open"
                        ? "There are no open tasks for this opportunity."
                        : "Choose another filter or add a task."}
                    </span>
                  </div>
                </div>
              ) : (
                <div className="task-list">
                  {visibleTasks.map((task) => (
                    <TaskCard
                      key={task.id}
                      task={task}
                      opportunity={opportunity}
                      timezone={timezone}
                      readOnly={readOnly}
                      pending={pending}
                      onEdit={openTaskEdit}
                      onStatus={changeTaskStatus}
                      onDiscussion={openTaskDiscussion}
                    />
                  ))}
                </div>
              )}
            </>
          ) : (
            <DiscussionPanel
              opportunity={opportunity}
              selectedTask={selectedTask}
              comments={comments}
              loadState={commentState}
              readOnly={readOnly}
              pending={pending}
              body={commentBody}
              setBody={setCommentBody}
              editingComment={editingComment}
              editBody={editCommentBody}
              setEditBody={setEditCommentBody}
              timezone={timezone}
              onBack={() => {
                setSelectedTask(null);
                setComments([]);
                setEditingComment(null);
              }}
              onRetry={loadDiscussion}
              onSubmit={submitComment}
              onStartEdit={(comment) => {
                setEditingComment(comment);
                setEditCommentBody(comment.body);
              }}
              onCancelEdit={() => {
                setEditingComment(null);
                setEditCommentBody("");
              }}
              onSaveEdit={saveCommentEdit}
            />
          )}
        </div>
      </section>
    </div>
  );
}

function TaskEditor({
  values,
  setValues,
  memberships,
  stages,
  timezone,
  editing,
  pending,
  onSubmit,
  onCancel,
}) {
  const update = (field) => (event) =>
    setValues((current) => ({
      ...current,
      [field]: event.target.value,
    }));

  return (
    <form className="task-editor" onSubmit={onSubmit}>
      <header>
        <div>
          <div className="card-eyebrow mono">
            {editing ? "EDIT SAVED TASK" : "NEW TASK"}
          </div>
          <h2 className="disp">
            {editing ? "Update task" : "Coordinate the next action"}
          </h2>
        </div>
        <button
          className="dialog-close"
          type="button"
          onClick={onCancel}
          aria-label="Close task editor"
          disabled={pending}
        >
          <X size={15} />
        </button>
      </header>
      <label className="text-input full-span">
        <span className="field-label">TASK TITLE</span>
        <input
          value={values.title}
          onChange={update("title")}
          maxLength="200"
          required
          autoFocus
        />
      </label>
      <label className="text-input full-span">
        <span className="field-label">DESCRIPTION</span>
        <textarea
          rows="3"
          value={values.description}
          onChange={update("description")}
          maxLength="5000"
          placeholder="Add the result, context, or dependency the team needs."
        />
      </label>
      <div className="task-editor-grid">
        <label className="text-input">
          <span className="field-label">STATUS</span>
          <select value={values.status} onChange={update("status")}>
            {TASK_STATUSES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-input">
          <span className="field-label">PRIORITY</span>
          <select value={values.priority} onChange={update("priority")}>
            {TASK_PRIORITIES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-input">
          <span className="field-label">ASSIGNEE</span>
          <select value={values.assignee} onChange={update("assignee")}>
            <option value="">Unassigned</option>
            {memberships
              .filter((membership) => membership.isActive)
              .map((membership) => (
              <option key={membership.id} value={membership.id}>
                {membership.name} · {membership.roleLabel}
              </option>
              ))}
          </select>
        </label>
        <label className="text-input">
          <span className="field-label">WORKFLOW STAGE</span>
          <select
            value={values.stageRecord}
            onChange={update("stageRecord")}
          >
            <option value="">Opportunity-wide</option>
            {stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stage.sequence}. {stage.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-input full-span">
          <span className="field-label">
            DUE DATE · {timezone}
          </span>
          <input
            type="datetime-local"
            value={values.dueAt}
            onChange={update("dueAt")}
          />
        </label>
      </div>
      <div className="task-editor-actions">
        <button
          className="secondary-button"
          type="button"
          onClick={onCancel}
          disabled={pending}
        >
          Cancel
        </button>
        <button
          className="primary-button"
          type="submit"
          disabled={pending || !values.title.trim()}
        >
          {pending && <Loader2 className="spinner" size={15} />}
          {editing ? "Save task" : "Create task"}
        </button>
      </div>
    </form>
  );
}

function TaskCard({
  task,
  opportunity,
  timezone,
  readOnly,
  pending,
  onEdit,
  onStatus,
  onDiscussion,
}) {
  const canEdit = !readOnly && task.allowedActions.includes("edit");
  const completed = task.status === "completed";
  const stage = opportunity.stages.find(
    (item) => item.id === task.stageRecord,
  );

  return (
    <article
      className={`task-card priority-${task.priority} ${
        task.isOverdue ? "overdue" : ""
      }`}
      data-testid={`task-${task.id}`}
    >
      <header>
        <span className={`task-status status-${task.status}`}>
          {completed ? <CheckCircle2 size={14} /> : <CircleDot size={14} />}
          {task.statusLabel}
        </span>
        <span className={`task-priority priority-${task.priority}`}>
          {task.priorityLabel}
        </span>
      </header>
      <h2>{task.title}</h2>
      {task.description && <p>{task.description}</p>}
      <dl className="task-meta">
        <div>
          <dt>
            <UserRound size={13} /> Assignee
          </dt>
          <dd>{task.assigneeName}</dd>
        </div>
        <div>
          <dt>
            <ListTodo size={13} /> Scope
          </dt>
          <dd>
            {stage
              ? `Stage ${stage.sequence} · ${stage.name}`
              : "Opportunity-wide"}
          </dd>
        </div>
        <div className={task.isOverdue ? "overdue" : ""}>
          <dt>
            <CalendarClock size={13} /> Due
          </dt>
          <dd>
            {task.dueAt
              ? formatZonedDateTime(
                  task.dueAt,
                  task.workspaceTimezone || timezone,
                )
              : "No due date"}
            {task.isOverdue ? " · Overdue" : ""}
          </dd>
        </div>
      </dl>
      <div className="task-card-actions">
        <button
          className="secondary-button"
          type="button"
          onClick={() => onDiscussion(task)}
          disabled={Boolean(pending)}
        >
          <MessageSquare size={14} /> Discussion
        </button>
        {canEdit && (
          <>
            <button
              className="secondary-button"
              type="button"
              onClick={() => onEdit(task)}
              disabled={Boolean(pending)}
              aria-label={`Edit ${task.title}`}
            >
              <Pencil size={14} /> Edit
            </button>
            <button
              className="primary-button"
              type="button"
              onClick={() =>
                onStatus(task, completed ? "open" : "completed")
              }
              disabled={Boolean(pending)}
            >
              {pending === `status:${task.id}` ? (
                <Loader2 className="spinner" size={14} />
              ) : completed ? (
                <RefreshCcw size={14} />
              ) : (
                <Check size={14} />
              )}
              {completed ? "Reopen" : "Complete"}
            </button>
          </>
        )}
      </div>
    </article>
  );
}

function DiscussionPanel({
  opportunity,
  selectedTask,
  comments,
  loadState,
  readOnly,
  pending,
  body,
  setBody,
  editingComment,
  editBody,
  setEditBody,
  timezone,
  onBack,
  onRetry,
  onSubmit,
  onStartEdit,
  onCancelEdit,
  onSaveEdit,
}) {
  return (
    <section className="discussion-panel" aria-label="Discussion">
      <header className="discussion-header">
        <div>
          <div className="card-eyebrow mono">
            {selectedTask ? "TASK THREAD" : "OPPORTUNITY THREAD"}
          </div>
          <h2 className="disp">
            {selectedTask ? selectedTask.title : opportunity.name}
          </h2>
          <p>
            Plain-text comments are saved to the workspace audit trail.
          </p>
        </div>
        {selectedTask && (
          <button
            className="secondary-button"
            type="button"
            onClick={onBack}
          >
            <ArrowLeft size={14} /> Opportunity discussion
          </button>
        )}
      </header>

      {loadState === "loading" ? (
        <div className="collaboration-empty">
          <Loader2 className="spinner" size={20} />
          <span>Loading saved comments</span>
        </div>
      ) : loadState === "error" ? (
        <div className="collaboration-empty">
          <AlertTriangle size={20} />
          <button
            className="secondary-button"
            type="button"
            onClick={onRetry}
          >
            Try again
          </button>
        </div>
      ) : comments.length === 0 ? (
        <div className="collaboration-empty compact">
          <MessageSquare size={22} />
          <div>
            <strong>No comments yet</strong>
            <span>Start a durable discussion for this record.</span>
          </div>
        </div>
      ) : (
        <div className="comment-list">
          {comments.map((comment) => (
            <article
              className="comment-card"
              key={comment.id}
              data-testid={`comment-${comment.id}`}
            >
              <header>
                <div className="comment-avatar" aria-hidden="true">
                  {(comment.authorName || comment.authorEmail || "?")
                    .charAt(0)
                    .toUpperCase()}
                </div>
                <div>
                  <strong>{comment.authorName}</strong>
                  <span>
                    {formatZonedDateTime(comment.createdAt, timezone) ||
                      "Time unavailable"}
                    {comment.isEdited ? " · Edited" : ""}
                  </span>
                </div>
                {comment.allowedActions.includes("edit") &&
                  editingComment?.id !== comment.id && (
                    <button
                      className="text-button"
                      type="button"
                      onClick={() => onStartEdit(comment)}
                      disabled={Boolean(pending)}
                      aria-label={`Edit comment by ${comment.authorName}`}
                    >
                      <Pencil size={13} /> Edit
                    </button>
                  )}
              </header>
              {editingComment?.id === comment.id ? (
                <form
                  className="comment-edit-form"
                  onSubmit={onSaveEdit}
                >
                  <textarea
                    value={editBody}
                    onChange={(event) => setEditBody(event.target.value)}
                    maxLength="10000"
                    rows="3"
                    aria-label="Edit comment"
                    autoFocus
                  />
                  <div>
                    <button
                      className="text-button"
                      type="button"
                      onClick={onCancelEdit}
                      disabled={Boolean(pending)}
                    >
                      Cancel
                    </button>
                    <button
                      className="primary-button"
                      type="submit"
                      disabled={Boolean(pending || !editBody.trim())}
                    >
                      {pending === `comment:${comment.id}` && (
                        <Loader2 className="spinner" size={14} />
                      )}
                      Save edit
                    </button>
                  </div>
                </form>
              ) : (
                <p>{comment.body}</p>
              )}
            </article>
          ))}
        </div>
      )}

      {!readOnly && (
        <form className="comment-composer" onSubmit={onSubmit}>
          <label>
            <span className="field-label">
              {selectedTask ? "ADD TO TASK THREAD" : "ADD COMMENT"}
            </span>
            <textarea
              rows="3"
              maxLength="10000"
              value={body}
              onChange={(event) => setBody(event.target.value)}
              placeholder="Share an update, decision, question, or @mention."
              aria-label="Comment"
            />
          </label>
          <button
            className="primary-button"
            type="submit"
            disabled={Boolean(pending || !body.trim())}
          >
            {pending === "comment" ? (
              <Loader2 className="spinner" size={15} />
            ) : (
              <Send size={15} />
            )}
            Post comment
          </button>
        </form>
      )}
    </section>
  );
}

function ReportExportDrawer({
  opportunity = null,
  query = OPPORTUNITY_QUERY_DEFAULTS,
  resultCount = null,
  canCreate,
  onClose,
}) {
  const [savedExports, setSavedExports] = useState([]);
  const [loadState, setLoadState] = useState("loading");
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState("");
  const [pollPaused, setPollPaused] = useState(false);
  const [pollCycle, setPollCycle] = useState(0);
  const [pending, setPending] = useState("");
  const [reportType, setReportType] = useState(PDF_REPORT_TYPES[0].value);
  const closeButtonRef = useRef(null);
  const drawerRef = useRef(null);
  const loadRequestRef = useRef(0);
  const onCloseRef = useRef(onClose);
  const requestAttemptKeysRef = useRef(new Map());
  const pollFailuresRef = useRef(new Map());
  const scopeKey = opportunity?.id || "workspace-csv";
  const activeIds = savedExports
    .filter((item) => ACTIVE_EXPORT_STATUSES.has(item.status))
    .map((item) => item.id)
    .sort()
    .join(",");
  const reportDefinition =
    PDF_REPORT_TYPES.find((item) => item.value === reportType) ||
    PDF_REPORT_TYPES[0];
  const csvFilters = opportunity ? null : opportunityExportFilters(query);

  const mergeSavedExport = (next) => {
    setSavedExports((current) => {
      const without = current.filter((item) => item.id !== next.id);
      return [...without, next].sort((left, right) => {
        const leftTime = Date.parse(left.createdAt || "") || 0;
        const rightTime = Date.parse(right.createdAt || "") || 0;
        return rightTime - leftTime ||
          String(right.id).localeCompare(String(left.id));
      });
    });
  };

  const loadSavedExports = async ({
    quiet = false,
    preserveError = false,
  } = {}) => {
    const requestId = loadRequestRef.current + 1;
    loadRequestRef.current = requestId;
    if (!quiet) setLoadState("loading");
    if (!preserveError) setError("");
    try {
      const payload = await listExports(
        opportunity
          ? { opportunity: opportunity.id }
          : { export_type: "opportunity_csv" },
      );
      if (requestId !== loadRequestRef.current) return;
      setSavedExports(exportList(payload));
      setLoadState("ready");
    } catch (requestError) {
      if (requestId !== loadRequestRef.current) return;
      setError(requestError.message);
      if (!quiet) setLoadState("error");
    }
  };

  useEffect(() => {
    setSavedExports([]);
    setReportType(PDF_REPORT_TYPES[0].value);
    setPollError("");
    setPollPaused(false);
    requestAttemptKeysRef.current.clear();
    pollFailuresRef.current.clear();
    loadSavedExports();
    return () => {
      loadRequestRef.current += 1;
    };
  }, [scopeKey]);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const previouslyFocused = document.activeElement;
    closeButtonRef.current?.focus();
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [
        ...(drawerRef.current?.querySelectorAll(
          'button:not([disabled]), select:not([disabled]), [href]:not([aria-disabled="true"]), [tabindex]:not([tabindex="-1"])',
        ) || []),
      ];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previouslyFocused?.focus?.();
    };
  }, []);

  useEffect(() => {
    if (!activeIds) return undefined;
    let disposed = false;
    let timer = null;
    const poll = async () => {
      const active = savedExports.filter((item) =>
        ACTIVE_EXPORT_STATUSES.has(item.status),
      );
      const activeIdSet = new Set(active.map((item) => item.id));
      for (const id of pollFailuresRef.current.keys()) {
        if (!activeIdSet.has(id)) pollFailuresRef.current.delete(id);
      }
      const pollable = active.filter(
        (item) => !pollFailuresRef.current.get(item.id)?.paused,
      );
      if (!pollable.length) {
        setPollPaused(active.length > 0);
        return;
      }

      const settled = await Promise.allSettled(
        pollable.map(async (item) => ({
          id: item.id,
          payload: await getExport(item.id),
        })),
      );
      if (disposed) return;

      const refreshed = [];
      let retryDelay = 800;
      for (let index = 0; index < settled.length; index += 1) {
        const result = settled[index];
        const item = pollable[index];
        if (result.status === "fulfilled") {
          pollFailuresRef.current.delete(item.id);
          refreshed.push(normalizeExport(result.value.payload));
          continue;
        }

        const requestError = result.reason;
        const prior = pollFailuresRef.current.get(item.id);
        const failures = (prior?.failures || 0) + 1;
        const paused =
          [401, 403, 404].includes(Number(requestError?.status)) ||
          failures >= 5;
        pollFailuresRef.current.set(item.id, {
          failures,
          paused,
          message: requestError?.message || "Export status could not be refreshed.",
        });
        if (!paused) {
          retryDelay = Math.max(
            retryDelay,
            Math.min(1600 * 2 ** (failures - 1), 10000),
          );
        }
      }

      refreshed.forEach(mergeSavedExport);
      const failedStates = active
        .map((item) => pollFailuresRef.current.get(item.id))
        .filter(Boolean);
      setPollError(failedStates[0]?.message || "");
      setPollPaused(failedStates.some((state) => state.paused));

      const refreshedStillActive = refreshed.some((item) =>
        ACTIVE_EXPORT_STATUSES.has(item.status),
      );
      const retryableFailures = failedStates.some(
        (state) => !state.paused,
      );
      if (refreshedStillActive || retryableFailures) {
        timer = window.setTimeout(poll, retryDelay);
      } else if (!failedStates.length) {
        await loadSavedExports({ quiet: true, preserveError: true });
      }
    };
    timer = window.setTimeout(poll, 800);
    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [activeIds, scopeKey, pollCycle]);

  const create = async () => {
    if (!canCreate || pending) return;
    const exportType = opportunity ? reportType : "opportunity_csv";
    const requestIdentity = JSON.stringify({
      action: "create",
      scope: scopeKey,
      exportType,
      opportunity: opportunity?.id || null,
      filters: csvFilters || {},
    });
    let idempotencyKey =
      requestAttemptKeysRef.current.get(requestIdentity);
    if (!idempotencyKey) {
      idempotencyKey = exportIdempotencyKey(scopeKey, exportType);
      requestAttemptKeysRef.current.set(
        requestIdentity,
        idempotencyKey,
      );
    }
    setPending("create");
    setError("");
    try {
      const values = {
        export_type: exportType,
        idempotency_key: idempotencyKey,
      };
      if (opportunity) {
        values.opportunity = opportunity.id;
      } else {
        values.filters = csvFilters;
      }
      const payload = await createExport(values);
      const created = normalizeExport(payload);
      if (created.id) mergeSavedExport(created);
      setLoadState("ready");
      requestAttemptKeysRef.current.delete(requestIdentity);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const runAction = async (item, action) => {
    if (pending || !item.allowedActions.includes(action)) return;
    const requestIdentity = JSON.stringify({
      action,
      scope: scopeKey,
      exportId: item.id,
    });
    setPending(`${action}:${item.id}`);
    setError("");
    try {
      let values = {};
      if (action === "retry") {
        let idempotencyKey =
          requestAttemptKeysRef.current.get(requestIdentity);
        if (!idempotencyKey) {
          idempotencyKey = exportIdempotencyKey(
            scopeKey,
            `retry-${item.id}`,
          );
          requestAttemptKeysRef.current.set(
            requestIdentity,
            idempotencyKey,
          );
        }
        values = { idempotency_key: idempotencyKey };
      }
      const payload = await exportAction(item.id, action, values);
      const returned = normalizeExport(payload);
      await loadSavedExports({ quiet: true });
      if (returned.id) mergeSavedExport(returned);
      requestAttemptKeysRef.current.delete(requestIdentity);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const download = async (item) => {
    if (
      pending ||
      item.status !== "completed" ||
      !item.allowedActions.includes("download")
    )
      return;
    setPending(`download:${item.id}`);
    setError("");
    try {
      await downloadExport(item.id, item.filename);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  return (
    <div
      className="report-drawer-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        ref={drawerRef}
        className="report-drawer ui"
        role="dialog"
        aria-modal="true"
        aria-labelledby="report-drawer-title"
      >
        <header className="report-drawer-header">
          <div>
            <div className="card-eyebrow mono">
              {opportunity ? "CLIENT-READY REPORTS" : "FILTERED PIPELINE EXPORT"}
            </div>
            <h1 id="report-drawer-title" className="disp">
              Reports &amp; exports
            </h1>
            <p>
              {opportunity
                ? `${opportunity.name} · private PDF history`
                : "Workspace opportunity CSV history"}
            </p>
          </div>
          <button
            ref={closeButtonRef}
            className="dialog-close"
            type="button"
            onClick={onClose}
            aria-label="Close reports and exports"
          >
            <X size={17} />
          </button>
        </header>

        {canCreate ? (
          <section
            className="report-create-card"
            aria-labelledby="report-create-title"
          >
            <div>
              <div className="card-eyebrow mono">
                {opportunity ? "CREATE PDF" : "CREATE CSV"}
              </div>
              <h2 id="report-create-title">
                {opportunity
                  ? reportDefinition.label
                  : "Current opportunity results"}
              </h2>
              <p>
                {opportunity
                  ? reportDefinition.description
                  : resultCount === null
                    ? "The matching count is still loading. Current search, filters, archive scope, and sort order will be frozen by the server."
                    : `${safeWholeNumber(resultCount)} matching ${
                        safeWholeNumber(resultCount) === 1
                          ? "opportunity"
                          : "opportunities"
                      } across every result page. Current search, filters, archive scope, and sort order will be frozen by the server.`}
              </p>
            </div>
            {opportunity && (
              <label className="report-type-field">
                <span className="field-label">REPORT TYPE</span>
                <select
                  value={reportType}
                  onChange={(event) => {
                    setReportType(event.target.value);
                    setError("");
                  }}
                  disabled={Boolean(pending)}
                  aria-label="Report type"
                >
                  {PDF_REPORT_TYPES.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button
              className="primary-button"
              type="button"
              onClick={create}
              disabled={Boolean(pending)}
              aria-label={
                opportunity
                  ? `Create ${reportDefinition.label} PDF`
                  : "Create opportunity CSV"
              }
            >
              {pending === "create" ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <FileDown size={16} />
              )}
              {opportunity ? "Create PDF" : "Create CSV"}
            </button>
          </section>
        ) : (
          <div className="report-viewer-note" role="note">
            <Eye size={17} />
            <p>
              Viewers can download completed, unexpired exports after an
              Organization Owner approves them. Creation, approval, retry, and
              cancellation remain unavailable.
            </p>
          </div>
        )}

        <div className="report-value-note" role="note">
          <ShieldCheck size={17} />
          <p>
            PDF reports label values as Projected, Approved, or Realized.
            Generated files remain private and require an authorized download.
          </p>
        </div>

        <FormError message={error || pollError} />
        {pollPaused && activeIds && (
          <button
            className="secondary-button report-poll-retry"
            type="button"
            onClick={() => {
              pollFailuresRef.current.clear();
              setPollError("");
              setPollPaused(false);
              setPollCycle((current) => current + 1);
            }}
            disabled={Boolean(pending)}
          >
            <RefreshCcw size={15} />
            Refresh export status
          </button>
        )}

        <div className="report-drawer-content bs-scroll">
          {loadState === "loading" && !savedExports.length ? (
            <InlineState title="Loading saved exports" loading />
          ) : loadState === "error" && !savedExports.length ? (
            <InlineState
              Icon={AlertTriangle}
              title="Exports could not be loaded"
              message={error}
              actionLabel="Try again"
              onAction={() => loadSavedExports()}
            />
          ) : !savedExports.length ? (
            <div className="report-empty-state">
              <FileDown size={25} />
              <div>
                <h2 className="disp">No exports saved yet</h2>
                <p>
                  Created exports and their background-job history will remain
                  available here after refresh or sign-in.
                </p>
              </div>
            </div>
          ) : (
            <div className="report-list">
              {savedExports.map((item) => (
                <ReportExportCard
                  key={item.id}
                  item={item}
                  pending={pending}
                  onAction={runAction}
                  onDownload={download}
                />
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function ReportExportCard({ item, pending, onAction, onDownload }) {
  const active = ACTIVE_EXPORT_STATUSES.has(item.status);
  const canDownload =
    item.status === "completed" &&
    item.allowedActions.includes("download");
  const canApprove =
    item.status === "completed" &&
    item.allowedActions.includes("approve");
  const canRetry = item.allowedActions.includes("retry");
  const canCancel =
    active && item.allowedActions.includes("cancel");
  const timestamp =
    item.completedAt ||
    item.failedAt ||
    item.cancelledAt ||
    item.createdAt;

  return (
    <article
      className={`report-card report-status-${item.status}`}
      aria-label={`${item.typeLabel} export · ${item.statusLabel}`}
      data-testid={`export-${item.id}`}
    >
      <header className="report-card-header">
        <span className="report-file-icon">
          <FileDown size={19} />
        </span>
        <div>
          <span className="mono">
            {item.format.toUpperCase()} · {item.opportunityName || "WORKSPACE"}
          </span>
          <h2>{item.typeLabel}</h2>
          <p>
            Requested by {item.requesterEmail || "a workspace member"}
            {timestamp ? ` · ${formatDateTime(timestamp)}` : ""}
            {item.sourceExport
              ? ` · Retry of ${String(item.sourceExport).slice(0, 8)}`
              : ""}
          </p>
        </div>
        <span className={`report-status-badge status-${item.status}`}>
          {active && <Loader2 className="spinner" size={13} />}
          {item.statusLabel}
        </span>
      </header>

      {active && (
        <div className="report-job-progress" role="status">
          <div>
            <span>Background generation</span>
            <strong>{item.job.progress}%</strong>
          </div>
          <div
            className="report-progress-track"
            role="progressbar"
            aria-label={`${item.typeLabel} generation progress`}
            aria-valuemin="0"
            aria-valuemax="100"
            aria-valuenow={item.job.progress}
          >
            <span style={{ width: `${item.job.progress}%` }} />
          </div>
          <small>
            Attempt {Math.max(1, item.job.attempts)} · safe to close or refresh
            while the worker continues.
          </small>
        </div>
      )}

      {item.idempotentReplay && (
        <div className="report-replay-state" role="status">
          <Check size={17} />
          <p>
            The server reused the existing idempotent export request; no
            duplicate record was created.
          </p>
        </div>
      )}

      {item.status === "completed" && (
        <div className="report-complete-state" role="status">
          <Check size={17} />
          <div>
            <strong>
              Private file ready
              {item.sizeBytes ? ` · ${fileSize(item.sizeBytes)}` : ""}
            </strong>
            <p>
              {item.isViewerApproved
                ? `Approved for Viewer access${
                    item.approvedByEmail
                      ? ` by ${item.approvedByEmail}`
                      : ""
                  }.`
                : "Owner approval is still required before Viewers can access this export."}
              {item.expiresAt
                ? ` Download expires ${formatDateTime(item.expiresAt)}.`
                : ""}
            </p>
          </div>
        </div>
      )}

      {item.status === "failed" && (
        <div className="report-safe-error" role="alert">
          <AlertTriangle size={17} />
          <div>
            <strong>Export failed safely</strong>
            <p>
              {item.safeErrorMessage ||
                "The export could not be completed. No private file was released."}
            </p>
            {item.safeErrorCode && (
              <span className="mono">ERROR CODE: {item.safeErrorCode}</span>
            )}
          </div>
        </div>
      )}

      {item.status === "cancelled" && (
        <div className="report-terminal-state" role="status">
          <X size={17} />
          <p>
            Generation was cancelled safely. No downloadable file was
            published.
          </p>
        </div>
      )}

      {item.status === "expired" && (
        <div className="report-safe-error" role="alert">
          <AlertTriangle size={17} />
          <div>
            <strong>Private download expired</strong>
            <p>
              This saved history remains available, but the file can no longer
              be downloaded. Create or retry an export when permitted.
            </p>
          </div>
        </div>
      )}

      {(canDownload || canApprove || canRetry || canCancel) && (
        <div className="report-card-actions">
          {canDownload && (
            <button
              className="primary-button"
              type="button"
              onClick={() => onDownload(item)}
              disabled={Boolean(pending)}
            >
              {pending === `download:${item.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <Download size={16} />
              )}
              Download {item.format.toUpperCase()}
            </button>
          )}
          {canApprove && (
            <button
              className="secondary-button"
              type="button"
              onClick={() => onAction(item, "approve")}
              disabled={Boolean(pending)}
            >
              {pending === `approve:${item.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <ShieldCheck size={16} />
              )}
              Approve for Viewers
            </button>
          )}
          {canRetry && (
            <button
              className="secondary-button"
              type="button"
              onClick={() => onAction(item, "retry")}
              disabled={Boolean(pending)}
            >
              {pending === `retry:${item.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <RefreshCcw size={16} />
              )}
              Retry export
            </button>
          )}
          {canCancel && (
            <button
              className="secondary-button"
              type="button"
              onClick={() => onAction(item, "cancel")}
              disabled={Boolean(pending)}
            >
              {pending === `cancel:${item.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <X size={16} />
              )}
              Cancel export
            </button>
          )}
        </div>
      )}
    </article>
  );
}

function DocumentDrawer({
  opportunity,
  stageRecord,
  readOnly,
  uploadsEnabled = true,
  onClose,
}) {
  const [documents, setDocuments] = useState([]);
  const [loadState, setLoadState] = useState("loading");
  const [error, setError] = useState("");
  const [pending, setPending] = useState("");
  const [uploadFile, setUploadFile] = useState(null);
  const uploadInputRef = useRef(null);
  const closeButtonRef = useRef(null);
  const drawerRef = useRef(null);
  const groups = groupDocuments(documents);
  const activeIds = documents
    .filter(
      (document) =>
        !document.isArchived &&
        ACTIVE_DOCUMENT_SCAN_STATUSES.has(document.scanStatus),
    )
    .map((document) => document.id)
    .join(",");

  const mergeDocument = (next) => {
    setDocuments((current) => {
      const without = current.filter((document) => document.id !== next.id);
      return [...without, next].sort(
        (left, right) => right.version - left.version,
      );
    });
  };

  const loadSavedDocuments = async ({
    quiet = false,
    preserveError = false,
  } = {}) => {
    if (!quiet) setLoadState("loading");
    if (!preserveError) setError("");
    try {
      const payload = await listDocuments(opportunity.id);
      setDocuments(documentList(payload));
      setLoadState("ready");
    } catch (requestError) {
      setError(requestError.message);
      if (!quiet) setLoadState("error");
    }
  };

  useEffect(() => {
    setDocuments([]);
    setUploadFile(null);
    loadSavedDocuments();
  }, [opportunity.id]);

  useEffect(() => {
    const previouslyFocused = document.activeElement;
    closeButtonRef.current?.focus();
    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = [
        ...drawerRef.current.querySelectorAll(
          'button:not([disabled]), input:not([disabled]), [href]:not([aria-disabled="true"])',
        ),
      ];
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previouslyFocused?.focus?.();
    };
  }, [onClose]);

  useEffect(() => {
    if (!activeIds) return undefined;
    let disposed = false;
    let timer = null;
    const poll = async () => {
      try {
        const active = documents.filter(
          (document) =>
            !document.isArchived &&
            ACTIVE_DOCUMENT_SCAN_STATUSES.has(document.scanStatus),
        );
        const refreshed = await Promise.all(
          active.map((document) => getDocument(document.id)),
        );
        if (disposed) return;
        const normalized = refreshed.map(normalizeDocument);
        normalized.forEach(mergeDocument);
        const stillActive = normalized.some((document) =>
          ACTIVE_DOCUMENT_SCAN_STATUSES.has(document.scanStatus),
        );
        if (!stillActive) {
          await loadSavedDocuments({
            quiet: true,
            preserveError: true,
          });
        } else if (!disposed) {
          timer = window.setTimeout(poll, 800);
        }
      } catch (requestError) {
        if (!disposed) {
          setError(requestError.message);
          timer = window.setTimeout(poll, 1600);
        }
      }
    };
    timer = window.setTimeout(poll, 800);
    return () => {
      disposed = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [activeIds, opportunity.id]);

  const upload = async (event) => {
    event.preventDefault();
    if (readOnly || pending) return;
    const validationError = documentFileError(uploadFile);
    if (validationError) {
      setError(validationError);
      return;
    }
    setPending("upload");
    setError("");
    try {
      const payload = await uploadDocument(
        opportunity.id,
        uploadFile,
        stageRecord?.id || null,
      );
      mergeDocument(normalizeDocument(payload));
      setUploadFile(null);
      if (uploadInputRef.current) uploadInputRef.current.value = "";
      await loadSavedDocuments({ quiet: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const replace = async (current, file, input) => {
    if (
      readOnly ||
      pending ||
      !current.allowedActions.includes("replace")
    )
      return;
    const validationError = documentFileError(file);
    if (validationError) {
      setError(validationError);
      if (input) input.value = "";
      return;
    }
    setPending(`replace:${current.id}`);
    setError("");
    try {
      const payload = await replaceDocument(current.id, file);
      mergeDocument(normalizeDocument(payload));
      await loadSavedDocuments({ quiet: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      if (input) input.value = "";
      setPending("");
    }
  };

  const archive = async (current) => {
    if (
      readOnly ||
      pending ||
      !current.allowedActions.includes("archive")
    )
      return;
    setPending(`archive:${current.id}`);
    setError("");
    try {
      const payload = await archiveDocument(current.id);
      if (payload) mergeDocument(normalizeDocument(payload));
      await loadSavedDocuments({ quiet: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  const download = async (current) => {
    if (
      pending ||
      current.scanStatus !== "clean" ||
      !current.allowedActions.includes("download")
    )
      return;
    setPending(`download:${current.id}`);
    setError("");
    try {
      await downloadDocument(current.id, current.filename);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setPending("");
    }
  };

  return (
    <div
      className="document-drawer-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        ref={drawerRef}
        className="document-drawer ui"
        role="dialog"
        aria-modal="true"
        aria-labelledby="document-drawer-title"
      >
        <header className="document-drawer-header">
          <div>
            <div className="card-eyebrow mono">PRIVATE OPPORTUNITY FILES</div>
            <h1 id="document-drawer-title" className="disp">
              Documents
            </h1>
            <p>
              {opportunity.name} · saved versions and malware-scan status
            </p>
          </div>
          <button
            ref={closeButtonRef}
            className="dialog-close"
            type="button"
            onClick={onClose}
            aria-label="Close documents"
          >
            <X size={17} />
          </button>
        </header>

        {!readOnly && !uploadsEnabled && (
          <div className="document-scan-note" role="note">
            <ShieldCheck size={17} />
            <p>
              Document uploads are not available yet in this workspace.
              Everything else here still works.
            </p>
          </div>
        )}

        {!readOnly && uploadsEnabled && (
          <form className="document-upload-card" onSubmit={upload}>
            <div>
              <div className="card-eyebrow mono">ADD DOCUMENT</div>
              <strong>Upload to private storage and scan</strong>
              <p>
                PDF, DOCX, XLSX, CSV, JPG, JPEG, or PNG · maximum 25 MB
              </p>
            </div>
            <label className="document-file-picker">
              <Upload size={17} />
              <span>
                {uploadFile ? uploadFile.name : "Choose document"}
              </span>
              <input
                ref={uploadInputRef}
                type="file"
                accept={DOCUMENT_ACCEPT}
                aria-label="Choose document to upload"
                onChange={(event) => {
                  setUploadFile(event.target.files?.[0] || null);
                  setError("");
                }}
              />
            </label>
            <button
              className="primary-button"
              type="submit"
              disabled={Boolean(pending || !uploadFile)}
            >
              {pending === "upload" ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <ShieldCheck size={16} />
              )}
              Upload and scan
            </button>
          </form>
        )}

        <div className="document-scan-note" role="note">
          <ShieldCheck size={17} />
          <p>
            Files remain unavailable for download until the server records a
            clean scan. Closing this panel or refreshing the browser does not
            stop queued scanning.
          </p>
        </div>

        <FormError message={error} />

        <div className="document-drawer-content bs-scroll">
          {loadState === "loading" && !documents.length ? (
            <InlineState
              icon={Loader2}
              title="Loading saved documents"
              copy="Checking private opportunity storage."
              spinning
            />
          ) : loadState === "error" && !documents.length ? (
            <InlineState
              icon={AlertTriangle}
              title="Documents could not be loaded"
              copy={error}
              actionLabel="Try again"
              onAction={() => loadSavedDocuments()}
            />
          ) : !groups.length ? (
            <div className="document-empty-state">
              <FileText size={25} />
              <div>
                <h2 className="disp">No documents saved yet</h2>
                <p>
                  Uploaded files and every replacement version will appear
                  here after the server accepts them.
                </p>
              </div>
            </div>
          ) : (
            <div className="document-groups">
              {groups.map((group) => (
                <DocumentGroupCard
                  key={group.id}
                  group={group}
                  readOnly={readOnly}
                  pending={pending}
                  onReplace={replace}
                  onArchive={archive}
                  onDownload={download}
                />
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function DocumentGroupCard({
  group,
  readOnly,
  pending,
  onReplace,
  onArchive,
  onDownload,
}) {
  const [confirmArchive, setConfirmArchive] = useState(false);
  const current = group.current;
  const canDownload =
    current.scanStatus === "clean" &&
    current.allowedActions.includes("download");
  const canReplace =
    !readOnly &&
    group.hasCurrent &&
    !current.isArchived &&
    current.allowedActions.includes("replace");
  const canArchive =
    !readOnly &&
    group.hasCurrent &&
    !current.isArchived &&
    current.allowedActions.includes("archive");

  return (
    <article
      className={`document-group-card ${
        current.isArchived ? "archived" : ""
      }`}
      aria-label={`${current.filename} document`}
    >
      <header className="document-card-header">
        <div className="document-file-icon">
          <FileText size={19} />
        </div>
        <div className="document-card-title">
          <span className="mono">
            {!group.hasCurrent
              ? "HISTORICAL"
              : current.isArchived
                ? "ARCHIVED"
                : "CURRENT"}{" "}
            · VERSION {current.version}
          </span>
          <h2>{current.filename}</h2>
          <p>
            {fileSize(current.sizeBytes)} · uploaded{" "}
            {formatDateTime(current.createdAt) || "at an unknown time"}
            {current.createdByEmail
              ? ` by ${current.createdByEmail}`
              : ""}
          </p>
        </div>
        <span
          className={`document-scan-badge scan-${current.scanStatus}`}
        >
          {ACTIVE_DOCUMENT_SCAN_STATUSES.has(current.scanStatus) && (
            <Loader2 className="spinner" size={13} />
          )}
          {current.scanStatusLabel}
        </span>
      </header>

      {!group.hasCurrent ? (
        <div className="document-scan-state archived" role="status">
          <Archive size={17} />
          <p>
            No current version is available for this lineage. Saved history
            remains visible, but replacement and archive actions are blocked.
          </p>
        </div>
      ) : (
        <DocumentScanState document={current} />
      )}

      {(canDownload || canReplace || canArchive) && (
        <div className="document-card-actions">
          {canDownload && (
            <button
              className="primary-button"
              type="button"
              onClick={() => onDownload(current)}
              disabled={Boolean(pending)}
            >
              {pending === `download:${current.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <Download size={16} />
              )}
              Download clean file
            </button>
          )}
          {canReplace && (
            <label
              className={`secondary-button document-replace-button ${
                pending ? "disabled" : ""
              }`}
            >
              {pending === `replace:${current.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <Upload size={16} />
              )}
              Replace
              <input
                type="file"
                accept={DOCUMENT_ACCEPT}
                aria-label={`Replace ${current.filename}`}
                disabled={Boolean(pending)}
                onChange={(event) =>
                  onReplace(
                    current,
                    event.target.files?.[0] || null,
                    event.currentTarget,
                  )
                }
              />
            </label>
          )}
          {canArchive && (
            <button
              className="secondary-button document-archive-button"
              type="button"
              onClick={() => setConfirmArchive(true)}
              disabled={Boolean(pending)}
            >
              {pending === `archive:${current.id}` ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <Archive size={16} />
              )}
              Archive
            </button>
          )}
        </div>
      )}

      {confirmArchive && canArchive && (
        <div className="document-archive-confirmation" role="alert">
          <AlertTriangle size={17} />
          <div>
            <strong>Archive this document lineage?</strong>
            <p>
              Upload and replacement will stop for this lineage. Every
              immutable version remains in history.
            </p>
            <div>
              <button
                className="secondary-button"
                type="button"
                onClick={() => setConfirmArchive(false)}
                disabled={Boolean(pending)}
              >
                Keep document
              </button>
              <button
                className="primary-button danger-button"
                type="button"
                onClick={() => {
                  setConfirmArchive(false);
                  onArchive(current);
                }}
                disabled={Boolean(pending)}
              >
                Confirm archive
              </button>
            </div>
          </div>
        </div>
      )}

      {group.versions.length > 1 && (
        <details className="document-version-history">
          <summary>
            Version history <span>{group.versions.length} saved</span>
          </summary>
          <ol>
            {group.versions.map((version) => (
              <li
                key={version.id}
                className={
                  version.id === current.id ? "current-version" : ""
                }
              >
                <div>
                  <strong>
                    Version {version.version} · {version.filename}
                  </strong>
                  <span>
                    {fileSize(version.sizeBytes)} ·{" "}
                    {formatDateTime(version.createdAt) || "Time unavailable"}
                  </span>
                </div>
                <div className="document-version-actions">
                  <span
                    className={`document-version-state scan-${version.scanStatus}`}
                  >
                    {version.id === current.id
                      ? "Current"
                      : "Historical"}{" "}
                    · {version.scanStatusLabel}
                  </span>
                  {version.id !== current.id &&
                    version.scanStatus === "clean" &&
                    version.allowedActions.includes("download") && (
                    <button
                      className="document-version-download"
                      type="button"
                      onClick={() => onDownload(version)}
                      disabled={Boolean(pending)}
                      aria-label={`Download clean version ${version.version} of ${version.filename}`}
                    >
                      {pending === `download:${version.id}` ? (
                        <Loader2 className="spinner" size={14} />
                      ) : (
                        <Download size={14} />
                      )}
                      Download
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </details>
      )}
    </article>
  );
}

function DocumentScanState({ document }) {
  if (document.isArchived) {
    return (
      <div className="document-scan-state archived" role="status">
        <Archive size={17} />
        <p>
          This document lineage is archived. Its immutable version history
          remains visible, and clean versions remain available through
          protected download.
        </p>
      </div>
    );
  }
  if (ACTIVE_DOCUMENT_SCAN_STATUSES.has(document.scanStatus)) {
    return (
      <div className="document-scan-state active" role="status">
        <Loader2 className="spinner" size={17} />
        <div>
          <strong>
            {document.scanStatus === "pending"
              ? "Scan queued"
              : "Scanning in the background"}
          </strong>
          <p>
            Download is blocked until a clean result is saved. It is safe to
            close or refresh this page.
          </p>
        </div>
      </div>
    );
  }
  if (document.scanStatus === "clean") {
    return (
      <div className="document-scan-state clean" role="status">
        <Check size={17} />
        <p>
          The configured server scanner recorded this version as clean.
        </p>
      </div>
    );
  }
  if (document.scanStatus === "infected") {
    return (
      <div className="document-scan-state blocked" role="alert">
        <AlertTriangle size={17} />
        <div>
          <strong>Malware detected · download blocked</strong>
          <p>
            {document.safeErrorMessage ||
              "Replace this version with a safe file or archive it."}
          </p>
          {document.safeErrorCode && (
            <span className="mono">
              ERROR CODE: {document.safeErrorCode}
            </span>
          )}
        </div>
      </div>
    );
  }
  if (document.scanStatus === "failed") {
    return (
      <div className="document-scan-state blocked" role="alert">
        <AlertTriangle size={17} />
        <div>
          <strong>Scan failed safely · download blocked</strong>
          <p>
            {document.safeErrorMessage ||
              "The scan could not be completed. Replace or archive this version."}
          </p>
          {document.safeErrorCode && (
            <span className="mono">
              ERROR CODE: {document.safeErrorCode}
            </span>
          )}
        </div>
      </div>
    );
  }
  return (
    <div className="document-scan-state blocked" role="alert">
      <AlertTriangle size={17} />
      <p>
        Scan status is unavailable. Download remains blocked until the server
        records a clean result.
      </p>
    </div>
  );
}

function CompletedStageNotice() {
  return (
    <div className="workflow-end">
      <Check size={18} />
      <span>
        This stage is complete. You can review it, while progress continues
        from the current stage.
      </span>
    </div>
  );
}

function SummaryFact({ label, value }) {
  return (
    <div className="summary-fact">
      <span className="mono">{label.toUpperCase()}</span>
      <strong>{value}</strong>
    </div>
  );
}

function WorkspaceRail({ opportunity, selectedStage, stageRecord, role }) {
  const progress = ((opportunity.reachedStage + 1) / STAGES.length) * 100;
  return (
    <aside className="right-rail bs-scroll" aria-label="Opportunity summary">
      <div className="rail-label mono">WORKFLOW PROGRESS</div>
      <div className="progress-card">
        <div className="progress-value disp">
          {opportunity.reachedStage + 1}
          <span>/9</span>
        </div>
        <div className="progress-track">
          <span style={{ width: `${progress}%` }} />
        </div>
        <p>
          {STAGES[opportunity.reachedStage].label} is the furthest reached
          stage.
        </p>
      </div>

      <div className="rail-label mono rail-space">CURRENT VIEW</div>
      <div className="rail-stage-card">
        {(() => {
          const Icon = STAGES[selectedStage].Icon;
          return <Icon size={17} />;
        })()}
        <div>
          <strong>{STAGES[selectedStage].label}</strong>
          <span className="mono">STAGE {selectedStage + 1}</span>
        </div>
      </div>

      <div className="rail-label mono rail-space">YOUR ACCESS</div>
      <div className="access-card">
        {isViewerRole(role) ? <Eye size={16} /> : <ShieldCheck size={16} />}
        <div>
          <strong>{roleLabel(role)}</strong>
          <span>
            {isViewerRole(role)
              ? "View opportunities and reached stages"
              : "Actions follow your organization role"}
          </span>
        </div>
      </div>

      {stageRecord?.requiresApproval && (
        <>
          <div className="rail-label mono rail-space">REVIEW STATUS</div>
          <div className="rail-review-card">
            <span
              className={`rail-review-dot approval-${stageRecord.approvalState}`}
            />
            <div>
              <strong>
                {approvalStateLabel(stageRecord.approvalState)}
              </strong>
              <span>
                {stageRecord.approvalState === "approved"
                  ? "Ready for separate advancement"
                  : "Human approval required for this stage"}
              </span>
            </div>
          </div>
        </>
      )}

      <div className="phase-one-note">
        <FileText size={16} />
        <p>
          Paid Beta analysis, financial scenarios, and private scanned
          documents persist on the server. Tasks, comments, and in-app
          notifications keep the opportunity team coordinated. Billing
          remains outside this step.
        </p>
      </div>
    </aside>
  );
}
