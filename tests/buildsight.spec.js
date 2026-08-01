import { expect, test } from "@playwright/test";

const STAGES = [
  ["find_land", "Source & Screen Land"],
  ["analyze_with_ai", "Feasibility & Due Diligence"],
  ["acquire_land", "Site Control & Acquisition"],
  ["entitlements_design_approvals", "Entitlements, Design & Approvals"],
  ["finance_project", "Capital Stack & Financing"],
  ["develop_infrastructure", "Horizontal Development"],
  ["build_homes", "Vertical Construction"],
  ["sell_or_rent", "Sell, Lease, or Operate"],
  ["reinvest_profits", "Exit, Distribute & Reinvest"],
];

const APPROVAL_GATES = new Set([2, 5]);
const PLANNED_STAGES = new Set([4, 6, 7, 8, 9]);
const NOW = "2026-07-26T20:00:00Z";
const LATER = "2026-07-26T21:00:00Z";
const AI_NOTICE =
  "Zoning, title, market, legal, and regulatory information has not been independently verified.";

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
  timezone_name: "America/New_York",
};

const MEMBERSHIPS = [
  {
    id: "membership-owner",
    user: { ...USERS.owner, is_active: true },
    role: "owner",
    role_label: "Owner",
    is_active: true,
    created_at: NOW,
    updated_at: LATER,
  },
  {
    id: "membership-team",
    user: { ...USERS.team_member, is_active: true },
    role: "team_member",
    role_label: "Team Member",
    is_active: true,
    created_at: NOW,
    updated_at: LATER,
  },
  {
    id: "membership-viewer",
    user: { ...USERS.viewer, is_active: true },
    role: "viewer",
    role_label: "Viewer",
    is_active: true,
    created_at: NOW,
    updated_at: LATER,
  },
];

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
      availability: PLANNED_STAGES.has(sequence) ? "planned" : "available",
      availability_message: PLANNED_STAGES.has(sequence)
        ? `${name} is planned and is not yet available in the paid beta.`
        : "",
      early_access: false,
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
    code:
      overrides.code ??
      `BS-${String(overrides.id ?? "one")
        .replace(/[^a-z0-9]/gi, "")
        .slice(-8)
        .toUpperCase()}`,
    name: overrides.name ?? "Watson Street Assemblage",
    description:
      overrides.description ?? "Infill development opportunity",
    status,
    current_stage: currentStage,
    target_date: overrides.target_date ?? "2027-06-30",
    owner: overrides.owner ?? "membership-owner",
    owner_details:
      overrides.owner_details ??
      MEMBERSHIPS.find(
        (membership) =>
          membership.id === (overrides.owner ?? "membership-owner"),
      ) ??
      MEMBERSHIPS[0],
    assigned_members: overrides.assigned_members ?? [],
    assigned_member_details: overrides.assigned_member_details ?? [],
    selected_strategy: overrides.selected_strategy ?? "",
    approval_state:
      overrides.approval_state ??
      overrides.approval_states?.[currentStage] ??
      (APPROVAL_GATES.has(currentStage) ? "editing" : "not_required"),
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
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
  };
}

const ACQUISITION_CHECKLIST = [
  ["title_report", "Title report"],
  ["survey", "Survey"],
  ["zoning_verification", "Zoning verification"],
  ["environmental_review", "Environmental review"],
  ["utilities", "Utilities"],
  ["legal_physical_access", "Legal and physical access"],
  ["appraisal", "Appraisal"],
  ["financing", "Financing"],
  ["purchase_agreement_review", "Purchase agreement review"],
  ["closing_documents", "Closing documents"],
];

const ACQUISITION_GATES = [
  ["offer", "Approve offer"],
  ["purchase_agreement", "Approve executed purchase agreement"],
  ["closing", "Approve closing"],
  ["termination", "Terminate acquisition"],
];

function makeAcquisition(overrides = {}) {
  const opportunityId = overrides.opportunity_id ?? "opportunity-one";
  const checklistOverrides = Object.fromEntries(
    (overrides.checklist ?? []).map((item) => [item.item_type, item]),
  );
  const gateOverrides = overrides.gates ?? {};
  return {
    id: overrides.id ?? `acquisition-${opportunityId}`,
    opportunity_id: opportunityId,
    stage_record_id: overrides.stage_record_id ?? "stage-3",
    status: overrides.status ?? "evaluating",
    status_label:
      overrides.status_label ??
      String(overrides.status ?? "evaluating")
        .replaceAll("_", " ")
        .replace(/\b\w/g, (character) => character.toUpperCase()),
    initial_offer_amount: overrides.initial_offer_amount ?? null,
    accepted_purchase_price: overrides.accepted_purchase_price ?? null,
    earnest_money_deposit: overrides.earnest_money_deposit ?? null,
    option_extension_fees: overrides.option_extension_fees ?? null,
    financing_contingency: overrides.financing_contingency ?? false,
    inspection_contingency: overrides.inspection_contingency ?? false,
    entitlement_contingency: overrides.entitlement_contingency ?? false,
    notes: overrides.notes ?? "",
    special_terms: overrides.special_terms ?? "",
    loi_date: overrides.loi_date ?? null,
    contract_execution_date: overrides.contract_execution_date ?? null,
    earnest_money_due_date: overrides.earnest_money_due_date ?? null,
    due_diligence_deadline: overrides.due_diligence_deadline ?? null,
    financing_deadline: overrides.financing_deadline ?? null,
    entitlement_deadline: overrides.entitlement_deadline ?? null,
    scheduled_closing_date: overrides.scheduled_closing_date ?? null,
    actual_closing_date: overrides.actual_closing_date ?? null,
    internal_owner: MEMBERSHIPS[0],
    contacts: (overrides.contacts ?? []).map((contact, index) => ({
      id: contact.id ?? `acquisition-contact-${index + 1}`,
      role_label: contact.role
        .replaceAll("_", " ")
        .replace(/\b\w/g, (character) => character.toUpperCase()),
      name: "",
      company: "",
      email: "",
      phone: "",
      notes: "",
      updated_by_email: USERS.owner.email,
      created_at: NOW,
      updated_at: LATER,
      ...contact,
    })),
    checklist: ACQUISITION_CHECKLIST.map(([itemType, label], index) => ({
      id: `acquisition-checklist-${index + 1}`,
      item_type: itemType,
      item_type_label: label,
      status: "not_started",
      status_label: "Not started",
      notes: "",
      completed_by_email: null,
      completed_at: null,
      updated_at: LATER,
      ...(checklistOverrides[itemType] ?? {}),
    })),
    gateApprovals: Object.fromEntries(
      ACQUISITION_GATES.map(([gate]) => [
        gate,
        gateOverrides[gate] ?? null,
      ]),
    ),
    preclosing_finance_policy: {
      enabled: false,
      approved_by_email: null,
      approved_at: null,
      ...(overrides.preclosing_finance_policy ?? {}),
    },
    created_by_email: USERS.owner.email,
    updated_by_email: USERS.owner.email,
    created_at: NOW,
    updated_at: LATER,
  };
}

const RENT_INPUTS = {
  land_cost: "500000.00",
  number_of_units: 20,
  hard_cost_per_unit: "200000.00",
  infrastructure_cost: "500000.00",
  soft_cost_percentage: "10.0000",
  other_project_costs: "100000.00",
  monthly_rent_per_unit: "2500.00",
  vacancy_rate: "5.0000",
  operating_expense_percentage: "30.0000",
  cap_rate: "5.0000",
  loan_amount: "4000000.00",
  interest_rate: "6.0000",
  amortization_months: 360,
};

const RENT_OUTPUTS = {
  total_project_cost: "5500000.00",
  gross_annual_rent: "600000.00",
  effective_gross_income: "570000.00",
  noi: "399000.00",
  stabilized_value: "7980000.00",
  annual_debt_service: "287784.25",
  dscr: "1.3865",
  projected_profit: "2480000.00",
  margin: "31.0777",
  return_on_cost: "45.0909",
  ltv: "50.1253",
  ltc: "72.7273",
  gross_sell_out: null,
  net_sell_out: null,
};

const SELL_INPUTS = {
  land_cost: "500000.00",
  number_of_units: 20,
  hard_cost_per_unit: "180000.00",
  infrastructure_cost: "400000.00",
  soft_cost_percentage: "10.0000",
  other_project_costs: "100000.00",
  sale_price_per_unit: "350000.00",
  selling_cost_percentage: "5.0000",
};

const SELL_OUTPUTS = {
  total_project_cost: "4960000.00",
  gross_annual_rent: null,
  effective_gross_income: null,
  noi: null,
  stabilized_value: null,
  annual_debt_service: null,
  dscr: null,
  gross_sell_out: "7000000.00",
  net_sell_out: "6650000.00",
  projected_profit: "1690000.00",
  margin: "25.4135",
  return_on_cost: "34.0726",
  ltv: null,
  ltc: null,
};

function makeFinancialScenario(overrides = {}) {
  const strategy = overrides.strategy ?? "rent";
  const inputs = strategy === "rent" ? RENT_INPUTS : SELL_INPUTS;
  const outputs = strategy === "rent" ? RENT_OUTPUTS : SELL_OUTPUTS;
  const status = overrides.status ?? "draft";
  return {
    id: overrides.id ?? `scenario-${strategy}`,
    opportunity: overrides.opportunity ?? "opportunity-one",
    name:
      overrides.name ??
      (strategy === "rent" ? "Rental base case" : "For-sale base case"),
    strategy,
    lineage_id: overrides.lineage_id ?? `lineage-${strategy}`,
    version: overrides.version ?? 1,
    revised_from: overrides.revised_from ?? null,
    status,
    status_label:
      status === "submitted"
        ? "Submitted for approval"
        : status[0].toUpperCase() + status.slice(1),
    is_selected: overrides.is_selected ?? false,
    formula_version: overrides.formula_version ?? "paid-beta-v1",
    calculation_hash: `hash-${overrides.id ?? strategy}`,
    ...inputs,
    ...outputs,
    ...overrides.inputs,
    ...overrides.outputs,
    created_by_email:
      overrides.created_by_email ?? USERS.team_member.email,
    updated_by_email:
      overrides.updated_by_email ?? USERS.team_member.email,
    submitted_by_email:
      overrides.submitted_by_email ??
      (status === "submitted" || status === "approved"
        ? USERS.team_member.email
        : null),
    decided_by_email:
      overrides.decided_by_email ??
      (status === "approved" || status === "rejected"
        ? USERS.owner.email
        : null),
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
    submitted_at:
      overrides.submitted_at ??
      (status === "submitted" || status === "approved" ? LATER : null),
    decided_at:
      overrides.decided_at ??
      (status === "approved" || status === "rejected" ? LATER : null),
    decision_comment:
      overrides.decision_comment ??
      (status === "rejected" ? "Revise the financing assumptions." : ""),
    allowed_actions: [],
  };
}

function preclosingFinanceAllowed(state, opportunity) {
  const acquisition = state.acquisitions.find(
    (item) => item.opportunity_id === opportunity.id,
  );
  return Boolean(
    [3, 4].includes(opportunity.current_stage) &&
      acquisition?.preclosing_finance_policy?.enabled,
  );
}

function financialAllowedActions(state, scenario) {
  const opportunity = state.opportunities.find(
    (item) => item.id === scenario.opportunity,
  );
  if (
    state.role === "viewer" ||
    !opportunity ||
    !["active", "completed"].includes(opportunity.status)
  ) {
    return [];
  }
  if (
    scenario.status === "approved" &&
    scenario.is_selected &&
    opportunity.current_stage >= 5 &&
    (opportunity.status === "completed" ||
      opportunity.current_stage > 5)
  ) {
    return ["revise"];
  }
  if (opportunity.status !== "active") return [];
  if (
    opportunity.current_stage !== 5 &&
    !preclosingFinanceAllowed(state, opportunity)
  ) {
    return [];
  }
  if (scenario.status === "submitted") {
    return state.role === "owner" ? ["approve", "reject"] : [];
  }
  if (scenario.status === "approved") {
    return ["duplicate", "revise"];
  }
  return [
    "edit",
    "duplicate",
    ...(scenario.is_selected ? [] : ["select"]),
    ...(scenario.is_selected
      ? [state.role === "owner" ? "approve" : "submit"]
      : []),
  ];
}

function serializeFinancialScenario(state, scenario) {
  return {
    ...scenario,
    allowed_actions: financialAllowedActions(state, scenario),
  };
}

function makeAiResult(overrides = {}) {
  return {
    verdict: "proceed_with_conditions",
    executive_summary:
      "The parcel may support a small infill project after utility and zoning confirmation.",
    estimated_yield: {
      minimum_units: 12,
      maximum_units: 18,
      basis: "Conceptual density using entered acreage only.",
    },
    assumptions: [
      "The entered parcel boundary and acreage are accurate.",
      "Public utility capacity has not been confirmed.",
    ],
    unknown_information: [
      "Current title exceptions",
      "Final municipal interpretation",
    ],
    market_considerations: [
      "Comparable new supply should be confirmed by a qualified analyst.",
    ],
    risks: [
      {
        risk: "Utility capacity may constrain yield.",
        severity: "high",
        basis: "No utility will-serve letter was supplied.",
      },
      {
        risk: "Entitlement timing may change.",
        severity: "medium",
        basis: "Municipal review timing is unknown.",
      },
    ],
    mitigations: [
      "Obtain written utility capacity confirmation.",
      "Schedule a pre-application meeting.",
    ],
    recommended_next_actions: [
      "Commission a boundary and topographic survey.",
      "Have counsel review title and zoning.",
    ],
    verification_notice: AI_NOTICE,
    ...overrides,
  };
}

function makeAiAnalysis(overrides = {}) {
  const status = overrides.status ?? "completed";
  const version = overrides.version ?? 1;
  const active = ["queued", "running", "validating"].includes(status);
  const jobStatus =
    overrides.job?.status ??
    (status === "validating"
      ? "running"
      : status === "completed"
        ? "completed"
        : status);
  const progress =
    overrides.job?.progress ??
    (status === "queued"
      ? 0
      : status === "running"
        ? 45
        : status === "validating"
          ? 85
          : status === "completed"
            ? 100
            : 60);
  return {
    id: overrides.id ?? `analysis-v${version}`,
    opportunity: overrides.opportunity ?? "opportunity-one",
    version,
    source_analysis: overrides.source_analysis ?? null,
    status,
    status_label:
      overrides.status_label ??
      status.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
        letter.toUpperCase()),
    review_status: overrides.review_status ?? "not_submitted",
    review_status_label:
      overrides.review_status_label ?? "Not submitted for human approval",
    is_selected:
      overrides.is_selected ?? (status === "completed" && version === 1),
    input_is_current: overrides.input_is_current ?? true,
    input_snapshot: overrides.input_snapshot ?? {
      parcel_number: "RH-120-44",
      lot_size_acres: "2.4000",
      zoning_code: "MF-15",
    },
    provider: overrides.provider ?? "deterministic_fake",
    model: overrides.model ?? "deterministic-fake-v1",
    prompt_version: overrides.prompt_version ?? "paid-beta-ai-v1",
    schema_version: overrides.schema_version ?? "paid-beta-ai-v1",
    result:
      overrides.result === undefined
        ? status === "completed"
          ? makeAiResult()
          : null
        : overrides.result,
    usage: overrides.usage ?? {
      input_tokens: status === "completed" ? 820 : 0,
      output_tokens: status === "completed" ? 610 : 0,
      total_tokens: status === "completed" ? 1430 : 0,
    },
    estimated_cost_usd:
      overrides.estimated_cost_usd ??
      (status === "completed" ? "0.0187" : null),
    safe_error_code:
      overrides.safe_error_code ??
      (status === "failed" ? "provider_temporarily_unavailable" : ""),
    safe_error_message:
      overrides.safe_error_message ??
      (status === "failed"
        ? "The analysis provider was temporarily unavailable."
        : ""),
    created_by_email:
      overrides.created_by_email ?? USERS.team_member.email,
    reviewed_by_email: overrides.reviewed_by_email ?? null,
    job: {
      id: overrides.job?.id ?? `job-analysis-v${version}`,
      status: jobStatus,
      progress,
      attempts: overrides.job?.attempts ?? (active ? 1 : 1),
      created_at: overrides.job?.created_at ?? NOW,
      started_at:
        overrides.job?.started_at ??
        (status === "queued" ? null : NOW),
      completed_at:
        overrides.job?.completed_at ??
        (status === "completed" ? LATER : null),
      failed_at:
        overrides.job?.failed_at ??
        (status === "failed" ? LATER : null),
      cancelled_at:
        overrides.job?.cancelled_at ??
        (status === "cancelled" ? LATER : null),
    },
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
    completed_at:
      overrides.completed_at ?? (status === "completed" ? LATER : null),
    allowed_actions: overrides.allowed_actions ?? [],
  };
}

function aiAllowedActions(state, analysis) {
  const opportunity = state.opportunities.find(
    (item) => item.id === analysis.opportunity,
  );
  if (
    state.role === "viewer" ||
    !opportunity ||
    opportunity.status !== "active" ||
    opportunity.current_stage !== 2
  ) {
    return [];
  }
  if (["queued", "running", "validating"].includes(analysis.status)) {
    return ["cancel"];
  }
  if (["completed", "failed", "cancelled"].includes(analysis.status)) {
    return ["retry"];
  }
  return [];
}

function serializeAiAnalysis(state, analysis) {
  return {
    ...analysis,
    job: { ...analysis.job },
    allowed_actions: aiAllowedActions(state, analysis),
  };
}

function makeDocument(overrides = {}) {
  const version = overrides.version ?? 1;
  const groupId =
    overrides.document_group_id ?? "document-group-one";
  const scanStatus = overrides.scan_status ?? "clean";
  const filename =
    overrides.original_filename ??
    (version === 1 ? "Site plan.pdf" : `Site plan v${version}.pdf`);
  const extension =
    overrides.extension ??
    filename.split(".").pop()?.toLowerCase() ??
    "";
  const active = ["pending", "scanning"].includes(scanStatus);
  const archived =
    overrides.is_archived ??
    Boolean(overrides.archived_at);
  return {
    id: overrides.id ?? `${groupId}-v${version}`,
    opportunity: overrides.opportunity ?? "opportunity-one",
    stage_record: overrides.stage_record ?? "stage-1",
    document_group_id: groupId,
    version,
    replaces: overrides.replaces ?? null,
    is_current: overrides.is_current ?? true,
    original_filename: filename,
    extension,
    reported_content_type:
      overrides.reported_content_type ?? "application/pdf",
    detected_content_type:
      overrides.detected_content_type ?? "application/pdf",
    size_bytes: overrides.size_bytes ?? 18432,
    sha256: overrides.sha256 ?? `hash-${groupId}-${version}`,
    scan_status: scanStatus,
    scan_status_label:
      overrides.scan_status_label ??
      scanStatus[0].toUpperCase() + scanStatus.slice(1),
    scan_job: {
      id: overrides.scan_job?.id ?? `job-${groupId}-v${version}`,
      status:
        overrides.scan_job?.status ??
        (scanStatus === "pending"
          ? "queued"
          : scanStatus === "scanning"
            ? "running"
            : scanStatus === "clean"
              ? "completed"
              : "failed"),
      status_label:
        overrides.scan_job?.status_label ??
        (active ? "Running" : "Completed"),
      attempts: overrides.scan_job?.attempts ?? 1,
      progress:
        overrides.scan_job?.progress ??
        (scanStatus === "pending"
          ? 0
          : scanStatus === "scanning"
            ? 55
            : 100),
      safe_error_code: overrides.scan_job?.safe_error_code ?? "",
      safe_error_message:
        overrides.scan_job?.safe_error_message ?? "",
      created_at: overrides.scan_job?.created_at ?? NOW,
      started_at:
        overrides.scan_job?.started_at ??
        (scanStatus === "pending" ? null : NOW),
      completed_at:
        overrides.scan_job?.completed_at ??
        (active ? null : LATER),
      failed_at:
        overrides.scan_job?.failed_at ??
        (["infected", "failed"].includes(scanStatus) ? LATER : null),
    },
    scanner_provider: overrides.scanner_provider ?? "deterministic_fake",
    scanner_version: overrides.scanner_version ?? "paid-beta-v1",
    safe_error_code:
      overrides.safe_error_code ??
      (scanStatus === "infected"
        ? "document_infected"
        : scanStatus === "failed"
          ? "document_scan_failed"
          : ""),
    safe_error_message:
      overrides.safe_error_message ??
      (scanStatus === "infected"
        ? "The scanner detected unsafe content."
        : scanStatus === "failed"
          ? "The document scan could not be completed."
          : ""),
    created_by_email:
      overrides.created_by_email ?? USERS.team_member.email,
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
    scan_started_at:
      overrides.scan_started_at ??
      (scanStatus === "pending" ? null : NOW),
    scan_completed_at:
      overrides.scan_completed_at ??
      (active ? null : LATER),
    released_at:
      overrides.released_at ??
      (scanStatus === "clean" ? LATER : null),
    archived_at:
      overrides.archived_at ?? (archived ? LATER : null),
    is_archived: archived,
    is_quarantined:
      overrides.is_quarantined ?? scanStatus === "infected",
    allowed_actions: overrides.allowed_actions ?? [],
  };
}

function documentAllowedActions(state, document) {
  const clean = document.scan_status === "clean";
  if (state.role === "viewer") return clean ? ["download"] : [];
  if (!document.is_current || document.is_archived) {
    return clean ? ["download"] : [];
  }
  return [
    ...(clean ? ["download"] : []),
    "replace",
    "archive",
  ];
}

function serializeDocument(state, document) {
  return {
    ...document,
    scan_job: { ...document.scan_job },
    allowed_actions: documentAllowedActions(state, document),
  };
}

function makeExport(overrides = {}) {
  const type = overrides.export_type ?? "opportunity_csv";
  const format =
    overrides.file_format ?? (type === "opportunity_csv" ? "csv" : "pdf");
  const status = overrides.status ?? "completed";
  const active = ["queued", "running"].includes(status);
  const approved =
    overrides.is_approved ??
    Boolean(overrides.approved_at);
  const expired =
    overrides.is_expired ??
    status === "expired";
  const typeLabel =
    overrides.export_type_label ??
    (type === "opportunity_csv"
      ? "Opportunity CSV"
      : type
          .replaceAll("_", " ")
          .replace(/\b\w/g, (letter) => letter.toUpperCase()));
  return {
    id: overrides.id ?? `export-${type}`,
    export_type: type,
    export_type_label: typeLabel,
    file_format: format,
    status,
    status_label:
      overrides.status_label ??
      status.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
        letter.toUpperCase()),
    requester_email:
      overrides.requester_email ?? USERS.owner.email,
    opportunity:
      overrides.opportunity === undefined
        ? type === "opportunity_csv"
          ? null
          : "opportunity-one"
        : overrides.opportunity,
    opportunity_name:
      overrides.opportunity_name ??
      (type === "opportunity_csv" ? "" : "Watson Street Assemblage"),
    filename:
      overrides.filename ??
      `${type.replaceAll("_", "-")}.${format}`,
    size_bytes:
      overrides.size_bytes ??
      (status === "completed" && !expired ? 24576 : 0),
    filter_snapshot: overrides.filter_snapshot ?? {},
    safe_error_code:
      overrides.safe_error_code ??
      (status === "failed" ? "export_generation_failed" : ""),
    safe_error_message:
      overrides.safe_error_message ??
      (status === "failed"
        ? "The report generator was temporarily unavailable."
        : ""),
    idempotency_key:
      overrides.idempotency_key ?? `idempotency-${type}`,
    source_export: overrides.source_export ?? null,
    is_approved: approved,
    approved_at:
      overrides.approved_at ?? (approved ? LATER : null),
    approved_by_email:
      overrides.approved_by_email ??
      (approved ? USERS.owner.email : ""),
    is_expired: expired,
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
    started_at:
      overrides.started_at ??
      (status === "queued" ? null : NOW),
    completed_at:
      overrides.completed_at ??
      (status === "completed" ? LATER : null),
    failed_at:
      overrides.failed_at ??
      (status === "failed" ? LATER : null),
    cancelled_at:
      overrides.cancelled_at ??
      (status === "cancelled" ? LATER : null),
    expires_at:
      overrides.expires_at ??
      (status === "completed" && !expired
        ? "2026-08-26T21:00:00Z"
        : null),
    job: {
      id: overrides.job?.id ?? `job-${overrides.id ?? type}`,
      status:
        overrides.job?.status ??
        (status === "expired" ? "completed" : status),
      progress:
        overrides.job?.progress ??
        (status === "queued"
          ? 0
          : status === "running"
            ? 55
            : status === "completed" || status === "expired"
              ? 100
              : 60),
      attempts: overrides.job?.attempts ?? 1,
      safe_error_code:
        overrides.job?.safe_error_code ??
        overrides.safe_error_code ??
        "",
      safe_error_message:
        overrides.job?.safe_error_message ??
        overrides.safe_error_message ??
        "",
      started_at:
        overrides.job?.started_at ??
        (status === "queued" ? null : NOW),
      completed_at:
        overrides.job?.completed_at ??
        (status === "completed" || status === "expired" ? LATER : null),
    },
    allowed_actions: overrides.allowed_actions ?? [],
  };
}

function exportAllowedActions(state, savedExport) {
  if (
    savedExport.status === "completed" &&
    !savedExport.is_expired
  ) {
    if (state.role === "viewer") {
      return savedExport.is_approved ? ["download"] : [];
    }
    return [
      "download",
      ...(state.role === "owner" && !savedExport.is_approved
        ? ["approve"]
        : []),
    ];
  }
  if (state.role === "viewer") return [];
  if (["queued", "running"].includes(savedExport.status)) {
    return ["cancel"];
  }
  if (
    ["failed", "cancelled", "expired"].includes(savedExport.status) ||
    savedExport.is_expired
  ) {
    return ["retry"];
  }
  return [];
}

function serializeExport(state, savedExport, extra = {}) {
  return {
    ...savedExport,
    job: { ...savedExport.job },
    allowed_actions: exportAllowedActions(state, savedExport),
    ...extra,
  };
}

function makeTask(overrides = {}) {
  const status = overrides.status ?? "open";
  const priority = overrides.priority ?? "normal";
  const dueAt =
    overrides.due_at === undefined
      ? "2026-08-15T16:00:00Z"
      : overrides.due_at;
  return {
    id: overrides.id ?? "task-one",
    opportunity: overrides.opportunity ?? "opportunity-one",
    stage_record: overrides.stage_record ?? "stage-1",
    title: overrides.title ?? "Confirm utility capacity",
    description:
      overrides.description ?? "Request a written utility will-serve letter.",
    status,
    status_label:
      overrides.status_label ??
      status.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
        letter.toUpperCase()),
    priority,
    priority_label:
      overrides.priority_label ??
      priority[0].toUpperCase() + priority.slice(1),
    created_by: overrides.created_by ?? USERS.owner.id,
    created_by_email:
      overrides.created_by_email ?? USERS.owner.email,
    created_by_name: overrides.created_by_name ?? "Avery Owner",
    assignee: overrides.assignee ?? "membership-team",
    assignee_email:
      overrides.assignee_email ?? USERS.team_member.email,
    assignee_name: overrides.assignee_name ?? "Taylor Analyst",
    due_at: dueAt,
    due_at_local: overrides.due_at_local ?? dueAt,
    workspace_timezone:
      overrides.workspace_timezone ?? "America/New_York",
    completed_at:
      overrides.completed_at ??
      (status === "completed" ? LATER : null),
    is_overdue: overrides.is_overdue ?? false,
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
    allowed_actions: overrides.allowed_actions ?? [],
  };
}

function taskAllowedActions(state) {
  return state.role === "viewer" ? [] : ["edit"];
}

function serializeTask(state, task) {
  const assignee = state.memberships.find(
    (membership) => membership.id === task.assignee,
  );
  const name = assignee
    ? [assignee.user.first_name, assignee.user.last_name]
        .filter(Boolean)
        .join(" ")
    : "";
  return {
    ...task,
    assignee_email: assignee?.user.email || "",
    assignee_name: name || assignee?.user.email || "Unassigned",
    allowed_actions: taskAllowedActions(state, task),
  };
}

function makeComment(overrides = {}) {
  const author = overrides.author ?? USERS.owner.id;
  const authorUser =
    Object.values(USERS).find((user) => user.id === author) ?? USERS.owner;
  return {
    id: overrides.id ?? "comment-one",
    opportunity:
      overrides.task || overrides.task_id
        ? null
        : (overrides.opportunity ?? "opportunity-one"),
    task: overrides.task ?? overrides.task_id ?? null,
    body: overrides.body ?? "Utility request sent to the provider.",
    author,
    author_email: overrides.author_email ?? authorUser.email,
    author_name:
      overrides.author_name ??
      [authorUser.first_name, authorUser.last_name].join(" "),
    created_at: overrides.created_at ?? NOW,
    updated_at: overrides.updated_at ?? LATER,
    edited_at: overrides.edited_at ?? null,
    is_edited: overrides.is_edited ?? false,
    allowed_actions: overrides.allowed_actions ?? [],
  };
}

function serializeComment(state, comment) {
  return {
    ...comment,
    allowed_actions:
      state.role !== "viewer" && comment.author === state.user.id
        ? ["edit"]
        : [],
  };
}

function makeNotification(overrides = {}) {
  const isRead = overrides.is_read ?? false;
  const type = overrides.notification_type ?? "task_assignment";
  return {
    id: overrides.id ?? "notification-one",
    notification_type: type,
    notification_type_label:
      overrides.notification_type_label ??
      type.replaceAll("_", " ").replace(/\b\w/g, (letter) =>
        letter.toUpperCase()),
    title: overrides.title ?? "Task assigned",
    message:
      overrides.message ?? "Confirm utility capacity was assigned to you.",
    related_resource_type:
      overrides.related_resource_type ?? "task",
    related_resource_id:
      overrides.related_resource_id ?? "task-one",
    is_read: isRead,
    read_at: overrides.read_at ?? (isRead ? LATER : null),
    created_at: overrides.created_at ?? NOW,
    allowed_actions: isRead ? [] : ["mark_read"],
  };
}

function dashboardPayload(state) {
  if (state.dashboard) return state.dashboard;
  const active = state.opportunities.filter(
    (opportunity) => opportunity.status !== "archived",
  );
  const statuses = ["active", "completed"].map((status) => ({
    status,
    label: status === "active" ? "Active" : "Completed",
    count: active.filter((opportunity) => opportunity.status === status).length,
  }));
  const pendingApprovals = active.flatMap((opportunity) =>
    opportunity.stages
      .filter(
        (stage) =>
          stage.sequence === opportunity.current_stage &&
          stage.approval_state === "requested",
      )
      .map((stage) => ({
        id: stage.approval?.id ?? `${opportunity.id}-approval`,
        opportunity_id: opportunity.id,
        opportunity_name: opportunity.name,
        stage_name: stage.name,
        requested_by_email:
          stage.approval?.requested_by_email ?? USERS.owner.email,
        requested_at: stage.approval?.requested_at ?? NOW,
      })),
  );
  const overdueTasks = state.tasks
    .filter(
      (task) =>
        task.is_overdue && !["completed", "cancelled"].includes(task.status),
    )
    .map((task) => {
      const opportunity = state.opportunities.find(
        (item) => item.id === task.opportunity,
      );
      return {
        id: task.id,
        title: task.title,
        opportunity_id: task.opportunity,
        opportunity_name: opportunity?.name ?? "Saved opportunity",
        assignee_email: task.assignee_email,
        due_at: task.due_at,
        priority: task.priority,
      };
    });
  const askingPrice = active.reduce(
    (total, opportunity) =>
      total + Number(opportunity.parcel.asking_price || 0),
    0,
  );

  return {
    summary: {
      total_opportunities: active.length,
      total_asking_price_pipeline: askingPrice.toFixed(2),
      approved_project_cost: "0.00",
      approved_projected_profit: "0.00",
      pending_approval_count: pendingApprovals.length,
      overdue_task_count: overdueTasks.length,
      ai_analyses_used: state.aiUsage.runs_used,
      ai_allowance_remaining: state.aiUsage.runs_remaining,
    },
    opportunities_by_stage: STAGES.map(([key, name], index) => ({
      sequence: index + 1,
      key,
      name,
      count: active.filter(
        (opportunity) => opportunity.current_stage === index + 1,
      ).length,
    })),
    opportunities_by_status: statuses,
    pending_approvals: pendingApprovals,
    overdue_tasks: overdueTasks,
    ai_usage: state.aiUsage,
    recent_activity: [],
  };
}

function opportunitySearchPayload(state, url) {
  const params = url.searchParams;
  const archiveState = params.get("archive_state") || "active";
  const term = (params.get("q") || "").trim().toLowerCase();
  const memberText = (membership) =>
    [
      membership?.user?.first_name,
      membership?.user?.last_name,
      membership?.user?.email,
    ]
      .filter(Boolean)
      .join(" ");
  const assignedIds = (opportunity) => [
    ...(opportunity.assigned_members || []),
    ...state.tasks
      .filter((task) => task.opportunity === opportunity.id)
      .map((task) => task.assignee)
      .filter(Boolean),
  ];
  const approvalState = (opportunity) => {
    const current = opportunity.stages.find(
      (stage) => stage.sequence === opportunity.current_stage,
    );
    return opportunity.approval_state || current?.approval_state || "";
  };
  const inRange = (value, from, to) =>
    (!from || (value && value.slice(0, 10) >= from)) &&
    (!to || (value && value.slice(0, 10) <= to));

  let matching = state.opportunities.filter((opportunity) => {
    const assigned = assignedIds(opportunity);
    const searchableMembers = state.memberships
      .filter(
        (membership) =>
          membership.id === opportunity.owner ||
          assigned.includes(membership.id),
      )
      .map(memberText);
    const searchable = [
      opportunity.name,
      opportunity.code,
      opportunity.parcel.address_line1,
      opportunity.parcel.address_line2,
      opportunity.parcel.parcel_number,
      opportunity.parcel.city,
      opportunity.parcel.county,
      ...searchableMembers,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    const stage = params.get("stage");
    const status = params.get("status");
    const strategy = params.get("strategy");
    const stateFilter = params.get("state");
    const county = params.get("county");
    const owner = params.get("owner");
    const assignedMember = params.get("assigned");
    const approval = params.get("approval_state");

    return (
      (archiveState === "all" ||
        (archiveState === "archived"
          ? opportunity.status === "archived"
          : opportunity.status !== "archived")) &&
      (!term || searchable.includes(term)) &&
      (!stage || opportunity.current_stage === Number(stage)) &&
      (!status || opportunity.status === status) &&
      (!strategy || opportunity.selected_strategy === strategy) &&
      (!stateFilter ||
        opportunity.parcel.state.toLowerCase() ===
          stateFilter.toLowerCase()) &&
      (!county ||
        opportunity.parcel.county
          .toLowerCase()
          .includes(county.toLowerCase())) &&
      (!owner || opportunity.owner === owner) &&
      (!assignedMember || assigned.includes(assignedMember)) &&
      (!approval || approvalState(opportunity) === approval) &&
      inRange(
        opportunity.created_at,
        params.get("created_from"),
        params.get("created_to"),
      ) &&
      inRange(
        opportunity.target_date,
        params.get("target_from"),
        params.get("target_to"),
      )
    );
  });

  const requestedOrdering = params.get("ordering") || "-updated_at";
  const descending = requestedOrdering.startsWith("-");
  const ordering = requestedOrdering.replace(/^-/, "");
  const valueFor = (opportunity) => {
    if (ordering === "asking_price") {
      return Number(opportunity.parcel.asking_price || 0);
    }
    if (ordering === "current_stage") return opportunity.current_stage;
    if (ordering === "target_date") return opportunity.target_date || "";
    return opportunity[ordering] || "";
  };
  matching = [...matching].sort((left, right) => {
    const leftValue = valueFor(left);
    const rightValue = valueFor(right);
    let comparison;
    if (typeof leftValue === "number" && typeof rightValue === "number") {
      comparison = leftValue - rightValue;
    } else {
      comparison = String(leftValue).localeCompare(String(rightValue));
    }
    if (comparison === 0) {
      comparison = left.id.localeCompare(right.id);
    }
    return descending ? -comparison : comparison;
  });

  const pageSize = Math.max(1, state.opportunityPageSize);
  const totalPages = Math.max(1, Math.ceil(matching.length / pageSize));
  const page = Math.min(
    totalPages,
    Math.max(1, Number.parseInt(params.get("page") || "1", 10) || 1),
  );
  const start = (page - 1) * pageSize;
  const results = matching.slice(start, start + pageSize).map((opportunity) => {
    const { stages: _stages, ...summary } = serializeOpportunity(
      state,
      opportunity,
    );
    return summary;
  });

  return {
    count: matching.length,
    page,
    page_size: pageSize,
    total_pages: totalPages,
    next: page < totalPages ? page + 1 : null,
    previous: page > 1 ? page - 1 : null,
    results,
  };
}

function allowedActions(state, opportunity, stage) {
  if (
    state.role === "viewer" ||
    opportunity.status !== "active"
  ) {
    return [];
  }
  if (
    stage.sequence === 5 &&
    opportunity.current_stage !== 5 &&
    preclosingFinanceAllowed(state, opportunity)
  ) {
    return ["edit"];
  }
  if (stage.status !== "current") return [];
  if (stage.availability === "planned") return [];

  if (stage.sequence === 3) {
    const acquisition = state.acquisitions.find(
      (item) => item.opportunity_id === opportunity.id,
    );
    if (!acquisition) return ["edit"];
    const actions = ["acquired", "terminated"].includes(acquisition.status)
      ? []
      : ["edit"];
    if (acquisition.status === "acquired") {
      actions.push("advance");
    }
    return actions;
  }

  if (!stage.requires_approval) return ["edit", "advance"];

  if (
    stage.sequence === 2 &&
    ["editing", "rejected", "stale"].includes(stage.approval_state) &&
    !state.aiAnalyses.some(
      (analysis) =>
        analysis.opportunity === opportunity.id &&
        analysis.status === "completed" &&
        analysis.is_selected &&
        analysis.input_is_current === true &&
        analysis.result,
    )
  ) {
    return ["edit"];
  }

  switch (stage.approval_state) {
    case "editing":
    case "rejected":
      return ["edit", state.role === "owner" ? "approve" : "submit"];
    case "stale":
      if (stage.approval?.status === "requested") {
        return state.role === "team_member" ? ["edit", "submit"] : ["edit"];
      }
      return ["edit", state.role === "owner" ? "approve" : "submit"];
    case "requested":
      return state.role === "owner" ? ["approve", "reject"] : [];
    case "approved":
      return ["edit", "advance"];
    default:
      return [];
  }
}

function acquisitionGateState(approval) {
  if (!approval) return "editing";
  return approval.stale_at ? "stale" : approval.status;
}

function serializeAcquisition(state, acquisition) {
  const opportunity = state.opportunities.find(
    (item) => item.id === acquisition.opportunity_id,
  );
  const stage = opportunity?.stages[2];
  const mutable =
    state.role !== "viewer" &&
    opportunity?.status === "active" &&
    opportunity?.current_stage === 3 &&
    stage?.status === "current" &&
    !["acquired", "terminated"].includes(acquisition.status);
  const allowedActions = mutable
    ? ["edit", "update_contacts", "update_checklist"]
    : [];
  if (
    state.role !== "viewer" &&
    (acquisition.status === "acquired" ||
      (acquisition.preclosing_finance_policy.enabled &&
        acquisition.status !== "terminated"))
  ) {
    allowedActions.push("advance");
  }
  if (state.role === "owner") {
    allowedActions.push("manage_preclosing_finance_policy");
  }
  const stageTasks = state.tasks.filter(
    (task) =>
      task.opportunity === acquisition.opportunity_id &&
      task.stage_record === acquisition.stage_record_id,
  );
  const criticalDeadlines = [
    ["earnest_money_due_date", "Earnest money due"],
    ["due_diligence_deadline", "Due diligence"],
    ["financing_deadline", "Financing"],
    ["entitlement_deadline", "Entitlement"],
    ["scheduled_closing_date", "Scheduled closing"],
  ]
    .filter(([field]) => acquisition[field])
    .map(([field, label]) => ({
      field,
      label,
      date: acquisition[field],
      is_overdue:
        acquisition[field] < "2026-07-29" &&
        !["acquired", "terminated"].includes(acquisition.status),
    }));
  return {
    ...acquisition,
    contacts: acquisition.contacts.map((contact) => ({ ...contact })),
    checklist: acquisition.checklist.map((item) => ({ ...item })),
    gates: ACQUISITION_GATES.map(([gate, label]) => {
      const approval = acquisition.gateApprovals[gate];
      const gateState = acquisitionGateState(approval);
      let actions = [];
      if (mutable) {
        if (["editing", "rejected", "stale"].includes(gateState)) {
          actions = [state.role === "owner" ? "approve" : "submit"];
        } else if (gateState === "requested" && state.role === "owner") {
          actions = ["approve", "reject"];
        }
      }
      return {
        gate,
        label,
        state: gateState,
        allowed_actions: actions,
        approval: approval ? { ...approval } : null,
      };
    }),
    connected_records: {
      documents: state.documents.filter(
        (document) =>
          document.opportunity === acquisition.opportunity_id &&
          document.stage_record === acquisition.stage_record_id &&
          document.is_current &&
          !document.is_archived,
      ).length,
      tasks: stageTasks.length,
      open_tasks: stageTasks.filter(
        (task) => !["completed", "cancelled"].includes(task.status),
      ).length,
      comments: state.comments.filter(
        (comment) =>
          comment.opportunity === acquisition.opportunity_id ||
          stageTasks.some((task) => task.id === comment.task),
      ).length,
    },
    critical_deadlines: criticalDeadlines,
    recent_activity: [
      {
        id: `activity-${acquisition.id}`,
        event_type: "acquisition.created",
        description: "Site Control & Acquisition workspace created.",
        actor_email: USERS.owner.email,
        occurred_at: NOW,
      },
    ],
    allowed_actions: allowedActions,
  };
}

function serializeOpportunity(state, opportunity) {
  return {
    ...opportunity,
    parcel: { ...opportunity.parcel },
    stages: opportunity.stages.map((stage) => {
      const earlyAccess =
        stage.sequence === 5 &&
        opportunity.current_stage !== 5 &&
        preclosingFinanceAllowed(state, opportunity);
      return {
        ...stage,
        approval: stage.approval ? { ...stage.approval } : null,
        allowed_actions: allowedActions(state, opportunity, stage),
        early_access: earlyAccess,
      };
    }),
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
    product_access: {
      mode: "LEGACY_OPPORTUNITIES",
      can_access_cost_control: false,
      can_access_legacy_opportunities: true,
      default_path: "/",
    },
  };
}

function parseBody(request) {
  try {
    return request.postDataJSON();
  } catch {
    return {};
  }
}

function multipartField(request, name) {
  const raw = request.postData() || "";
  const match = raw.match(
    new RegExp(`name="${name}"\\r\\n\\r\\n([^\\r\\n]+)`),
  );
  return match?.[1] ?? "";
}

function multipartFilename(request) {
  const raw = request.postData() || "";
  return raw.match(/name="file"; filename="([^"]+)"/)?.[1] ?? "";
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
    acquisitions: (options.acquisitions ?? []).map((item) =>
      makeAcquisition(item),
    ),
    financialScenarios: (options.financialScenarios ?? []).map((item) =>
      makeFinancialScenario(item),
    ),
    aiAnalyses: (options.aiAnalyses ?? []).map((item) =>
      makeAiAnalysis(item),
    ),
    documents: (options.documents ?? []).map((item) =>
      makeDocument(item),
    ),
    exports: (options.exports ?? []).map((item) =>
      makeExport(item),
    ),
    memberships: (options.memberships ?? MEMBERSHIPS).map(
      (membership) => ({
        ...membership,
        user: { ...membership.user },
      }),
    ),
    tasks: (options.tasks ?? []).map((item) => makeTask(item)),
    comments: (options.comments ?? []).map((item) =>
      makeComment(item),
    ),
    notifications: (options.notifications ?? []).map((item) =>
      makeNotification(item),
    ),
    dashboard: options.dashboard ?? null,
    dashboardErrorStatus: options.dashboardErrorStatus ?? 0,
    membershipErrorStatus: options.membershipErrorStatus ?? 0,
    opportunitySearchErrorStatus:
      options.opportunitySearchErrorStatus ?? 0,
    opportunitySearchDelays: {
      ...(options.opportunitySearchDelays ?? {}),
    },
    rejectOpportunityPageOnce:
      options.rejectOpportunityPageOnce ?? false,
    opportunityPageSize: options.opportunityPageSize ?? 12,
    aiUsage: {
      period_start: "2026-07-01",
      period_end: "2026-07-31",
      runs_used: 3,
      run_limit: 20,
      runs_remaining: 17,
      estimated_cost_usd: "0.0561",
      estimated_cost_limit_usd: "10.0000",
      estimated_cost_remaining_usd: "9.9439",
      ...options.aiUsage,
    },
    aiPollPlans: Object.fromEntries(
      Object.entries(options.aiPollPlans ?? {}).map(([id, values]) => [
        id,
        [...values],
      ]),
    ),
    nextAiCreate: options.nextAiCreate ?? null,
    nextAiRetry: options.nextAiRetry ?? null,
    documentPollPlans: Object.fromEntries(
      Object.entries(options.documentPollPlans ?? {}).map(
        ([id, values]) => [id, [...values]],
      ),
    ),
    nextDocumentUpload: options.nextDocumentUpload ?? null,
    nextDocumentReplace: options.nextDocumentReplace ?? null,
    exportPollPlans: Object.fromEntries(
      Object.entries(options.exportPollPlans ?? {}).map(
        ([id, values]) => [id, [...values]],
      ),
    ),
    nextExportCreate: options.nextExportCreate ?? null,
    nextExportRetry: options.nextExportRetry ?? null,
    abortNextExportCreateAfterCommit:
      options.abortNextExportCreateAfterCommit ?? false,
    abortNextExportRetryAfterCommit:
      options.abortNextExportRetryAfterCommit ?? false,
    exportListErrorStatus: options.exportListErrorStatus ?? 0,
    exportCreateErrorStatus: options.exportCreateErrorStatus ?? 0,
    exportDownloadErrorStatus:
      options.exportDownloadErrorStatus ?? 0,
    calls: [],
  };

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();
    const body = parseBody(request);
    state.calls.push({
      method,
      path,
      query: Object.fromEntries(url.searchParams.entries()),
      body,
      multipartFilename: multipartFilename(request),
      multipartOpportunity: multipartField(request, "opportunity"),
      multipartStageRecord: multipartField(request, "stage_record"),
    });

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
        timezone_name: body.timezone_name || "UTC",
      };
      state.role = "owner";
      state.user = USERS.owner;
      return fulfillJson(route, state.organization, 201);
    }
    if (path === "/api/dashboard/" && method === "GET") {
      if (state.dashboardErrorStatus) {
        return fulfillJson(
          route,
          { detail: "The workspace dashboard is temporarily unavailable." },
          state.dashboardErrorStatus,
        );
      }
      return fulfillJson(route, dashboardPayload(state));
    }
    if (path === "/api/memberships/" && method === "GET") {
      if (state.membershipErrorStatus) {
        return fulfillJson(
          route,
          { detail: "Workspace member filters could not be loaded." },
          state.membershipErrorStatus,
        );
      }
      return fulfillJson(route, state.memberships);
    }
    if (path === "/api/opportunities/search/" && method === "GET") {
      const searchDelay =
        state.opportunitySearchDelays[url.searchParams.get("q") || ""] ?? 0;
      if (searchDelay > 0) {
        await new Promise((resolve) => setTimeout(resolve, searchDelay));
      }
      if (state.opportunitySearchErrorStatus) {
        return fulfillJson(
          route,
          { detail: "Opportunity search could not be completed." },
          state.opportunitySearchErrorStatus,
        );
      }
      if (
        state.rejectOpportunityPageOnce &&
        Number(url.searchParams.get("page") || 1) > 1
      ) {
        state.rejectOpportunityPageOnce = false;
        return fulfillJson(
          route,
          { page: ["Choose an available positive page number."] },
          400,
        );
      }
      return fulfillJson(route, opportunitySearchPayload(state, url));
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

    if (path === "/api/acquisitions/" && method === "GET") {
      const opportunityId = url.searchParams.get("opportunity");
      return fulfillJson(
        route,
        state.acquisitions
          .filter(
            (acquisition) =>
              !opportunityId ||
              acquisition.opportunity_id === opportunityId,
          )
          .map((acquisition) =>
            serializeAcquisition(state, acquisition),
          ),
      );
    }

    if (path === "/api/acquisitions/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      const opportunity = state.opportunities.find(
        (item) => item.id === body.opportunity,
      );
      if (!opportunity || opportunity.current_stage !== 3) {
        return fulfillJson(
          route,
          { detail: "Site Control & Acquisition must be the current stage." },
          400,
        );
      }
      const existing = state.acquisitions.find(
        (item) => item.opportunity_id === opportunity.id,
      );
      if (existing) {
        return fulfillJson(
          route,
          serializeAcquisition(state, existing),
        );
      }
      const created = makeAcquisition({
        id: `acquisition-${state.acquisitions.length + 1}`,
        opportunity_id: opportunity.id,
        stage_record_id: opportunity.stages[2].id,
      });
      state.acquisitions.push(created);
      return fulfillJson(
        route,
        serializeAcquisition(state, created),
        201,
      );
    }

    const acquisitionContactMatch = path.match(
      /^\/api\/acquisitions\/([^/]+)\/contacts\/([a-z_]+)\/$/,
    );
    if (acquisitionContactMatch && method === "PATCH") {
      const [, acquisitionId, contactRole] = acquisitionContactMatch;
      const acquisition = state.acquisitions.find(
        (item) => item.id === acquisitionId,
      );
      if (!acquisition) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      let contact = acquisition.contacts.find(
        (item) => item.role === contactRole,
      );
      const created = !contact;
      if (!contact) {
        contact = {
          id: `acquisition-contact-${acquisition.contacts.length + 1}`,
          role: contactRole,
          role_label:
            {
              listing_broker: "Listing broker",
              buyer_broker: "Buyer broker",
              title_escrow: "Title or escrow company",
            }[contactRole] ??
            contactRole.replaceAll("_", " ").replace(/\b\w/g, (value) =>
              value.toUpperCase(),
            ),
          name: "",
          company: "",
          email: "",
          phone: "",
          notes: "",
          updated_by_email: state.user.email,
          created_at: NOW,
          updated_at: LATER,
        };
        acquisition.contacts.push(contact);
      }
      Object.assign(contact, body, {
        updated_by_email: state.user.email,
        updated_at: LATER,
      });
      return fulfillJson(
        route,
        serializeAcquisition(state, acquisition),
        created ? 201 : 200,
      );
    }

    const acquisitionChecklistMatch = path.match(
      /^\/api\/acquisitions\/([^/]+)\/checklist\/([a-z_]+)\/$/,
    );
    if (acquisitionChecklistMatch && method === "PATCH") {
      const [, acquisitionId, itemType] = acquisitionChecklistMatch;
      const acquisition = state.acquisitions.find(
        (item) => item.id === acquisitionId,
      );
      const item = acquisition?.checklist.find(
        (candidate) => candidate.item_type === itemType,
      );
      if (!acquisition || !item) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      item.status = body.status;
      item.status_label =
        {
          not_started: "Not started",
          in_progress: "In progress",
          complete: "Complete",
          waived: "Waived",
        }[body.status] ?? String(body.status).replaceAll("_", " ");
      item.notes = body.notes ?? item.notes;
      if (["complete", "waived"].includes(item.status)) {
        item.completed_by_email = state.user.email;
        item.completed_at = LATER;
      } else {
        item.completed_by_email = null;
        item.completed_at = null;
      }
      return fulfillJson(
        route,
        serializeAcquisition(state, acquisition),
      );
    }

    const acquisitionGateMatch = path.match(
      /^\/api\/acquisitions\/([^/]+)\/gates\/([a-z_]+)\/(submit|approve|reject)\/$/,
    );
    if (acquisitionGateMatch && method === "POST") {
      const [, acquisitionId, gate, gateAction] =
        acquisitionGateMatch;
      const acquisition = state.acquisitions.find(
        (item) => item.id === acquisitionId,
      );
      if (!acquisition || !ACQUISITION_GATES.some(([key]) => key === gate)) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      const prior = acquisition.gateApprovals[gate];
      const directOwnerDecision =
        gateAction === "approve" &&
        state.role === "owner" &&
        (!prior || prior.status !== "requested");
      if (gateAction === "submit" || directOwnerDecision) {
        if (gateAction === "submit" && state.role === "owner") {
          return fulfillJson(
            route,
            { detail: "Organization Owners make acquisition decisions directly." },
            409,
          );
        }
        if (
          gate === "termination" &&
          !String(body.comment || "").trim()
        ) {
          return fulfillJson(
            route,
            { comment: ["A termination reason is required."] },
            400,
          );
        }
        if (directOwnerDecision && body.confirm_self_approval !== true) {
          return fulfillJson(
            route,
            {
              confirm_self_approval: [
                "Confirm that you reviewed the displayed acquisition snapshot.",
              ],
            },
            400,
          );
        }
        acquisition.gateApprovals[gate] = {
          id: `${acquisition.id}-${gate}-approval`,
          gate,
          gate_label:
            ACQUISITION_GATES.find(([key]) => key === gate)?.[1],
          attempt: (prior?.attempt ?? 0) + 1,
          status: directOwnerDecision ? "approved" : "requested",
          approval_state: directOwnerDecision ? "approved" : "requested",
          requested_by_email: state.user.email,
          requested_at: LATER,
          request_comment: String(body.comment || "").trim(),
          decided_by_email: directOwnerDecision ? state.user.email : null,
          decided_at: directOwnerDecision ? LATER : null,
          comment: directOwnerDecision
            ? String(body.comment || "").trim()
            : "",
          is_self_approval: directOwnerDecision,
          self_approval_confirmed: directOwnerDecision,
          direct_owner_decision: directOwnerDecision,
          material_snapshot: { gate, acquisition_status: acquisition.status },
          stale_at: null,
          stale_reason: "",
        };
        if (directOwnerDecision && gate === "termination") {
          acquisition.status = "terminated";
          acquisition.status_label = "Terminated";
        }
      } else {
        if (!prior || prior.status !== "requested") {
          return fulfillJson(
            route,
            { detail: "There is no pending acquisition decision." },
            409,
          );
        }
        if (state.role !== "owner") {
          return fulfillJson(
            route,
            { detail: "Only an owner can decide acquisition gates." },
            403,
          );
        }
        if (
          gateAction === "approve" &&
          prior.requested_by_email === state.user.email &&
          body.confirm_self_approval !== true
        ) {
          return fulfillJson(
            route,
            {
              confirm_self_approval: [
                "Confirm that you are approving your own request.",
              ],
            },
            400,
          );
        }
        if (
          gateAction === "reject" &&
          !String(body.comment || "").trim()
        ) {
          return fulfillJson(
            route,
            { comment: ["A rejection comment is required."] },
            400,
          );
        }
        prior.status =
          gateAction === "approve" ? "approved" : "rejected";
        prior.approval_state = prior.status;
        prior.decided_by_email = state.user.email;
        prior.decided_at = LATER;
        prior.comment = String(body.comment || "").trim();
        prior.is_self_approval =
          prior.requested_by_email === state.user.email;
        prior.self_approval_confirmed =
          gateAction === "approve" && prior.is_self_approval;
        if (gateAction === "approve" && gate === "termination") {
          acquisition.status = "terminated";
          acquisition.status_label = "Terminated";
        }
      }
      acquisition.updated_at = LATER;
      return fulfillJson(
        route,
        serializeAcquisition(state, acquisition),
      );
    }

    const acquisitionPolicyMatch = path.match(
      /^\/api\/acquisitions\/([^/]+)\/preclosing-finance-policy\/$/,
    );
    if (acquisitionPolicyMatch && method === "POST") {
      const acquisition = state.acquisitions.find(
        (item) => item.id === acquisitionPolicyMatch[1],
      );
      if (!acquisition) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (state.role !== "owner") {
        return fulfillJson(
          route,
          { detail: "Only an owner can approve this policy." },
          403,
        );
      }
      acquisition.preclosing_finance_policy = {
        enabled: Boolean(body.enabled),
        approved_by_email: body.enabled ? state.user.email : null,
        approved_at: body.enabled ? LATER : null,
      };
      return fulfillJson(
        route,
        serializeAcquisition(state, acquisition),
      );
    }

    const acquisitionDetailMatch = path.match(
      /^\/api\/acquisitions\/([^/]+)\/$/,
    );
    if (acquisitionDetailMatch) {
      const acquisition = state.acquisitions.find(
        (item) => item.id === acquisitionDetailMatch[1],
      );
      if (!acquisition) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (method === "GET") {
        return fulfillJson(
          route,
          serializeAcquisition(state, acquisition),
        );
      }
      if (method === "PATCH") {
        if (state.role === "viewer") {
          return fulfillJson(
            route,
            { detail: "Viewer accounts have read-only access." },
            403,
          );
        }
        Object.assign(acquisition, body, {
          status_label: String(body.status ?? acquisition.status)
            .replaceAll("_", " ")
            .replace(/\b\w/g, (character) => character.toUpperCase()),
          updated_by_email: state.user.email,
          updated_at: LATER,
        });
        const materialChanged = Object.keys(body).some(
          (field) => !["status", "actual_closing_date"].includes(field),
        );
        if (materialChanged) {
          Object.values(acquisition.gateApprovals).forEach((approval) => {
            if (
              approval &&
              ["requested", "approved"].includes(approval.status)
            ) {
              approval.stale_at = LATER;
              approval.stale_reason =
                "Material acquisition details changed.";
            }
          });
        }
        return fulfillJson(
          route,
          serializeAcquisition(state, acquisition),
        );
      }
    }

    if (path === "/api/tasks/" && method === "GET") {
      const opportunityId = url.searchParams.get("opportunity");
      const stageRecordId = url.searchParams.get("stage_record");
      const status = url.searchParams.get("status");
      const priority = url.searchParams.get("priority");
      const assignee = url.searchParams.get("assignee");
      const overdue = url.searchParams.get("overdue");
      const due = url.searchParams.get("due");
      const now = Date.now();
      const matching = state.tasks
        .filter(
          (task) =>
            (!opportunityId || task.opportunity === opportunityId) &&
            (!stageRecordId || task.stage_record === stageRecordId) &&
            (!status || task.status === status) &&
            (!priority || task.priority === priority) &&
            (!assignee || task.assignee === assignee) &&
            (overdue === null ||
              task.is_overdue === (overdue === "true")) &&
            (due !== "upcoming" ||
              Boolean(
                task.due_at &&
                  !task.is_overdue &&
                  !["completed", "cancelled"].includes(task.status) &&
                  Date.parse(task.due_at) >= now,
              )),
        )
        .sort((left, right) =>
          right.updated_at.localeCompare(left.updated_at),
        );
      return fulfillJson(
        route,
        matching.map((task) => serializeTask(state, task)),
      );
    }

    if (path === "/api/tasks/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      const opportunity = state.opportunities.find(
        (item) => item.id === body.opportunity,
      );
      const assignee = body.assignee
        ? state.memberships.find(
            (membership) =>
              membership.id === body.assignee &&
              membership.is_active !== false,
          )
        : null;
      if (!opportunity) {
        return fulfillJson(
          route,
          { opportunity: ["Select a valid opportunity."] },
          400,
        );
      }
      if (body.assignee && !assignee) {
        return fulfillJson(
          route,
          { assignee: ["Select an active workspace member."] },
          400,
        );
      }
      const created = makeTask({
        id: `task-${state.tasks.length + 1}`,
        ...body,
        stage_record: body.stage_record || null,
        assignee: body.assignee || null,
        due_at: body.due_at || null,
        created_by: state.user.id,
        created_by_email: state.user.email,
        created_by_name: [
          state.user.first_name,
          state.user.last_name,
        ]
          .filter(Boolean)
          .join(" "),
        is_overdue: Boolean(
          body.due_at &&
            Date.parse(body.due_at) < Date.now() &&
            !["completed", "cancelled"].includes(body.status || "open"),
        ),
        created_at: LATER,
        updated_at: LATER,
      });
      state.tasks.push(created);
      return fulfillJson(route, serializeTask(state, created), 201);
    }

    const taskDetailMatch = path.match(/^\/api\/tasks\/([^/]+)\/$/);
    if (taskDetailMatch) {
      const task = state.tasks.find(
        (item) => item.id === taskDetailMatch[1],
      );
      if (!task) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (method === "GET") {
        return fulfillJson(route, serializeTask(state, task));
      }
      if (method === "DELETE") {
        return fulfillJson(
          route,
          {
            detail:
              "Tasks are permanent workspace records and cannot be deleted.",
            code: "task_delete_not_allowed",
          },
          409,
        );
      }
      if (method === "PATCH" || method === "PUT") {
        if (state.role === "viewer") {
          return fulfillJson(
            route,
            { detail: "Viewer accounts have read-only access." },
            403,
          );
        }
        if (body.assignee) {
          const assignee = state.memberships.find(
            (membership) =>
              membership.id === body.assignee &&
              membership.is_active !== false,
          );
          if (!assignee) {
            return fulfillJson(
              route,
              { assignee: ["Select an active workspace member."] },
              400,
            );
          }
        }
        Object.assign(task, body, {
          stage_record:
            body.stage_record === undefined
              ? task.stage_record
              : body.stage_record || null,
          assignee:
            body.assignee === undefined
              ? task.assignee
              : body.assignee || null,
          due_at:
            body.due_at === undefined
              ? task.due_at
              : body.due_at || null,
          status_label: (body.status || task.status)
            .replaceAll("_", " ")
            .replace(/\b\w/g, (letter) => letter.toUpperCase()),
          priority_label: (body.priority || task.priority)
            .replaceAll("_", " ")
            .replace(/\b\w/g, (letter) => letter.toUpperCase()),
          completed_at:
            (body.status || task.status) === "completed"
              ? LATER
              : null,
          updated_at: LATER,
        });
        task.is_overdue = Boolean(
          task.due_at &&
            Date.parse(task.due_at) < Date.now() &&
            !["completed", "cancelled"].includes(task.status),
        );
        return fulfillJson(route, serializeTask(state, task));
      }
    }

    if (path === "/api/comments/" && method === "GET") {
      const opportunityId = url.searchParams.get("opportunity");
      const taskId = url.searchParams.get("task");
      return fulfillJson(
        route,
        state.comments
          .filter(
            (comment) =>
              (!opportunityId ||
                comment.opportunity === opportunityId) &&
              (!taskId || comment.task === taskId),
          )
          .sort((left, right) =>
            left.created_at.localeCompare(right.created_at),
          )
          .map((comment) => serializeComment(state, comment)),
      );
    }

    if (path === "/api/comments/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      if (
        Boolean(body.opportunity) === Boolean(body.task) ||
        !String(body.body || "").trim()
      ) {
        return fulfillJson(
          route,
          {
            detail:
              "Choose exactly one opportunity or task and enter a comment.",
          },
          400,
        );
      }
      const created = makeComment({
        id: `comment-${state.comments.length + 1}`,
        opportunity: body.opportunity || null,
        task: body.task || null,
        body: String(body.body).trim(),
        author: state.user.id,
        author_email: state.user.email,
        author_name: [
          state.user.first_name,
          state.user.last_name,
        ]
          .filter(Boolean)
          .join(" "),
        created_at: LATER,
        updated_at: LATER,
      });
      state.comments.push(created);
      return fulfillJson(
        route,
        serializeComment(state, created),
        201,
      );
    }

    const commentDetailMatch = path.match(
      /^\/api\/comments\/([^/]+)\/$/,
    );
    if (commentDetailMatch) {
      const comment = state.comments.find(
        (item) => item.id === commentDetailMatch[1],
      );
      if (!comment) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (method === "GET") {
        return fulfillJson(route, serializeComment(state, comment));
      }
      if (method === "DELETE") {
        return fulfillJson(
          route,
          {
            detail:
              "Comments are permanent workspace records and cannot be deleted.",
            code: "comment_delete_not_allowed",
          },
          409,
        );
      }
      if (method === "PATCH") {
        if (
          state.role === "viewer" ||
          comment.author !== state.user.id
        ) {
          return fulfillJson(
            route,
            { detail: "Only the comment author may edit it." },
            403,
          );
        }
        comment.body = String(body.body || "").trim();
        comment.updated_at = LATER;
        comment.edited_at = LATER;
        comment.is_edited = true;
        return fulfillJson(route, serializeComment(state, comment));
      }
    }

    if (
      path === "/api/notifications/unread-count/" &&
      method === "GET"
    ) {
      return fulfillJson(route, {
        unread_count: state.notifications.filter(
          (notification) => !notification.is_read,
        ).length,
      });
    }

    if (
      path === "/api/notifications/mark-all-read/" &&
      method === "POST"
    ) {
      let markedRead = 0;
      state.notifications.forEach((notification) => {
        if (!notification.is_read) {
          notification.is_read = true;
          notification.read_at = LATER;
          notification.allowed_actions = [];
          markedRead += 1;
        }
      });
      return fulfillJson(route, { marked_read: markedRead });
    }

    const notificationReadMatch = path.match(
      /^\/api\/notifications\/([^/]+)\/read\/$/,
    );
    if (notificationReadMatch && method === "POST") {
      const notification = state.notifications.find(
        (item) => item.id === notificationReadMatch[1],
      );
      if (!notification) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      notification.is_read = true;
      notification.read_at = LATER;
      notification.allowed_actions = [];
      return fulfillJson(route, notification);
    }

    if (path === "/api/notifications/" && method === "GET") {
      const unread = url.searchParams.get("unread");
      return fulfillJson(
        route,
        state.notifications
          .filter(
            (notification) =>
              unread === null ||
              notification.is_read !== (unread === "true"),
          )
          .sort((left, right) =>
            right.created_at.localeCompare(left.created_at),
          ),
      );
    }

    const notificationDetailMatch = path.match(
      /^\/api\/notifications\/([^/]+)\/$/,
    );
    if (notificationDetailMatch && method === "GET") {
      const notification = state.notifications.find(
        (item) => item.id === notificationDetailMatch[1],
      );
      return notification
        ? fulfillJson(route, notification)
        : fulfillJson(route, { detail: "Not found." }, 404);
    }

    if (path === "/api/exports/" && method === "GET") {
      if (state.exportListErrorStatus) {
        return fulfillJson(
          route,
          { detail: "Saved exports could not be loaded." },
          state.exportListErrorStatus,
        );
      }
      const opportunityId = url.searchParams.get("opportunity");
      const exportType = url.searchParams.get("export_type");
      const matching = state.exports
        .filter(
          (savedExport) =>
            (!opportunityId ||
              savedExport.opportunity === opportunityId) &&
            (!exportType ||
              savedExport.export_type === exportType) &&
            (state.role !== "viewer" ||
              (savedExport.status === "completed" &&
                savedExport.is_approved &&
                !savedExport.is_expired)),
        )
        .sort((left, right) =>
          right.created_at.localeCompare(left.created_at),
        )
        .map((savedExport) => serializeExport(state, savedExport));
      return fulfillJson(route, matching);
    }

    if (path === "/api/exports/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts cannot create exports." },
          403,
        );
      }
      if (state.exportCreateErrorStatus) {
        return fulfillJson(
          route,
          { detail: "The export request could not be created." },
          state.exportCreateErrorStatus,
        );
      }
      const duplicate = state.exports.find(
        (savedExport) =>
          savedExport.idempotency_key === body.idempotency_key,
      );
      if (duplicate) {
        return fulfillJson(
          route,
          serializeExport(state, duplicate, {
            idempotent_replay: true,
          }),
        );
      }
      const type = body.export_type;
      const pdfTypes = new Set([
        "opportunity_summary",
        "ai_analysis",
        "acquisition_summary",
        "approved_financial_scenario",
        "project_status",
      ]);
      if (
        type !== "opportunity_csv" &&
        !pdfTypes.has(type)
      ) {
        return fulfillJson(
          route,
          { export_type: ["Select a supported export type."] },
          400,
        );
      }
      const opportunity = body.opportunity
        ? state.opportunities.find(
            (item) => item.id === body.opportunity,
          )
        : null;
      if (type !== "opportunity_csv" && !opportunity) {
        return fulfillJson(
          route,
          { opportunity: ["Select a valid opportunity."] },
          400,
        );
      }
      const created = makeExport({
        id: `export-${state.exports.length + 1}`,
        export_type: type,
        opportunity: opportunity?.id ?? null,
        opportunity_name: opportunity?.name ?? "",
        requester_email: state.user.email,
        status: "queued",
        completed_at: null,
        expires_at: null,
        size_bytes: 0,
        filter_snapshot:
          body.filters && typeof body.filters === "object"
            ? body.filters
            : {},
        idempotency_key: body.idempotency_key,
        is_approved: false,
        approved_at: null,
        ...(state.nextExportCreate || {}),
      });
      state.nextExportCreate = null;
      state.exports.push(created);
      if (state.abortNextExportCreateAfterCommit) {
        state.abortNextExportCreateAfterCommit = false;
        return route.abort("failed");
      }
      return fulfillJson(
        route,
        serializeExport(state, created, {
          idempotent_replay: false,
        }),
        201,
      );
    }

    const exportActionMatch = path.match(
      /^\/api\/exports\/([^/]+)\/(approve|retry|cancel|download)\/$/,
    );
    if (exportActionMatch) {
      const [, exportId, action] = exportActionMatch;
      const index = state.exports.findIndex(
        (item) => item.id === exportId,
      );
      if (index < 0) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      const savedExport = state.exports[index];

      if (action === "download" && method === "GET") {
        if (state.exportDownloadErrorStatus) {
          return fulfillJson(
            route,
            { detail: "The private export is temporarily unavailable." },
            state.exportDownloadErrorStatus,
          );
        }
        if (
          !exportAllowedActions(state, savedExport).includes(
            "download",
          )
        ) {
          return fulfillJson(
            route,
            {
              detail:
                "This export is not available for authorized download.",
            },
            403,
          );
        }
        return route.fulfill({
          status: 200,
          headers: {
            "Content-Type":
              savedExport.file_format === "csv"
                ? "text/csv"
                : "application/pdf",
            "Content-Disposition": `attachment; filename="${savedExport.filename}"`,
          },
          body:
            savedExport.file_format === "csv"
              ? "opportunity_code,opportunity_name\nBS-ONE,Watson Street Assemblage\n"
              : "%PDF-1.7\nBuildSight report fixture\n%%EOF",
        });
      }

      if (method !== "POST") {
        return fulfillJson(
          route,
          { detail: "Method not allowed." },
          405,
        );
      }
      if (
        !exportAllowedActions(state, savedExport).includes(action)
      ) {
        return fulfillJson(
          route,
          { detail: "This export action is not allowed." },
          403,
        );
      }

      if (action === "approve") {
        savedExport.is_approved = true;
        savedExport.approved_at = LATER;
        savedExport.approved_by_email = state.user.email;
        savedExport.updated_at = LATER;
        return fulfillJson(
          route,
          serializeExport(state, savedExport),
        );
      }

      if (action === "cancel") {
        state.exports[index] = makeExport({
          ...savedExport,
          status: "cancelled",
          status_label: "Cancelled",
          cancelled_at: LATER,
          completed_at: null,
          size_bytes: 0,
          is_approved: false,
          approved_at: null,
          job: {
            ...savedExport.job,
            status: "cancelled",
            progress: savedExport.job.progress,
          },
        });
        return fulfillJson(
          route,
          serializeExport(state, state.exports[index]),
        );
      }

      const duplicateRetry = state.exports.find(
        (item) => item.idempotency_key === body.idempotency_key,
      );
      if (duplicateRetry) {
        return fulfillJson(
          route,
          serializeExport(state, duplicateRetry, {
            idempotent_replay: true,
          }),
        );
      }
      const retried = makeExport({
        id: `export-${state.exports.length + 1}`,
        export_type: savedExport.export_type,
        opportunity: savedExport.opportunity,
        opportunity_name: savedExport.opportunity_name,
        requester_email: state.user.email,
        status: "queued",
        completed_at: null,
        expires_at: null,
        size_bytes: 0,
        source_export: savedExport.id,
        filter_snapshot: { ...savedExport.filter_snapshot },
        idempotency_key: body.idempotency_key,
        is_approved: false,
        approved_at: null,
        ...(state.nextExportRetry || {}),
      });
      state.nextExportRetry = null;
      state.exports.push(retried);
      if (state.abortNextExportRetryAfterCommit) {
        state.abortNextExportRetryAfterCommit = false;
        return route.abort("failed");
      }
      return fulfillJson(
        route,
        serializeExport(state, retried, {
          idempotent_replay: false,
        }),
        201,
      );
    }

    const exportDetailMatch = path.match(
      /^\/api\/exports\/([^/]+)\/$/,
    );
    if (exportDetailMatch && method === "GET") {
      const index = state.exports.findIndex(
        (item) => item.id === exportDetailMatch[1],
      );
      if (index < 0) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      const plan = state.exportPollPlans[state.exports[index].id];
      if (plan?.length) {
        const transition = plan.shift();
        if (transition.error_status) {
          return fulfillJson(
            route,
            {
              detail:
                transition.detail ||
                "The export status could not be refreshed.",
            },
            transition.error_status,
          );
        }
        const prior = state.exports[index];
        state.exports[index] = makeExport({
          ...prior,
          ...transition,
          id: prior.id,
          export_type: prior.export_type,
          opportunity: prior.opportunity,
          opportunity_name: prior.opportunity_name,
          filter_snapshot: { ...prior.filter_snapshot },
          idempotency_key: prior.idempotency_key,
          job: {
            ...prior.job,
            ...(transition.job || {}),
          },
        });
      }
      const savedExport = state.exports[index];
      if (
        state.role === "viewer" &&
        (!savedExport.is_approved ||
          savedExport.status !== "completed" ||
          savedExport.is_expired)
      ) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      return fulfillJson(
        route,
        serializeExport(state, savedExport),
      );
    }

    if (path === "/api/documents/" && method === "GET") {
      const opportunityId = url.searchParams.get("opportunity");
      return fulfillJson(
        route,
        state.documents
          .filter(
            (document) =>
              !opportunityId ||
              document.opportunity === opportunityId,
          )
          .sort((left, right) => {
            if (left.document_group_id === right.document_group_id) {
              return right.version - left.version;
            }
            return right.created_at.localeCompare(left.created_at);
          })
          .map((document) => serializeDocument(state, document)),
      );
    }

    if (path === "/api/documents/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      const opportunityId = multipartField(request, "opportunity");
      const opportunity = state.opportunities.find(
        (item) => item.id === opportunityId,
      );
      const filename = multipartFilename(request);
      if (!opportunity || !filename) {
        return fulfillJson(
          route,
          { detail: "A valid opportunity and file are required." },
          400,
        );
      }
      const groupId = `document-group-${
        new Set(
          state.documents.map(
            (document) => document.document_group_id,
          ),
        ).size + 1
      }`;
      const created = makeDocument({
        id: `${groupId}-v1`,
        opportunity: opportunityId,
        stage_record:
          multipartField(request, "stage_record") || null,
        document_group_id: groupId,
        version: 1,
        original_filename: filename,
        scan_status: "pending",
        is_current: true,
        is_archived: false,
        ...(state.nextDocumentUpload || {}),
      });
      state.nextDocumentUpload = null;
      state.documents.push(created);
      return fulfillJson(
        route,
        serializeDocument(state, created),
        201,
      );
    }

    const documentActionMatch = path.match(
      /^\/api\/documents\/([^/]+)\/(replace|archive|download)\/$/,
    );
    if (documentActionMatch) {
      const [, documentId, action] = documentActionMatch;
      const source = state.documents.find(
        (document) => document.id === documentId,
      );
      if (!source) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }

      if (action === "download" && method === "GET") {
        if (
          !documentAllowedActions(state, source).includes("download") ||
          source.scan_status !== "clean"
        ) {
          return fulfillJson(
            route,
            {
              detail: "Only a clean document can be downloaded.",
              code: "document_not_clean",
            },
            409,
          );
        }
        return route.fulfill({
          status: 200,
          headers: {
            "Content-Type":
              source.detected_content_type ||
              "application/octet-stream",
            "Content-Disposition": `attachment; filename="${source.original_filename}"`,
          },
          body: `Private contents for ${source.original_filename}`,
        });
      }

      if (
        action === "replace" &&
        method === "POST"
      ) {
        if (
          !documentAllowedActions(state, source).includes("replace")
        ) {
          return fulfillJson(
            route,
            { detail: "This document cannot be replaced." },
            403,
          );
        }
        const filename = multipartFilename(request);
        if (!filename) {
          return fulfillJson(
            route,
            { detail: "Choose a replacement file." },
            400,
          );
        }
        source.is_current = false;
        const nextVersion =
          Math.max(
            ...state.documents
              .filter(
                (document) =>
                  document.document_group_id ===
                  source.document_group_id,
              )
              .map((document) => document.version),
          ) + 1;
        const replacement = makeDocument({
          id: `${source.document_group_id}-v${nextVersion}`,
          opportunity: source.opportunity,
          stage_record: source.stage_record,
          document_group_id: source.document_group_id,
          version: nextVersion,
          replaces: source.id,
          is_current: true,
          is_archived: false,
          original_filename: filename,
          scan_status: "pending",
          ...(state.nextDocumentReplace || {}),
        });
        state.nextDocumentReplace = null;
        state.documents.push(replacement);
        return fulfillJson(
          route,
          serializeDocument(state, replacement),
          201,
        );
      }

      if (action === "archive" && method === "POST") {
        if (
          !documentAllowedActions(state, source).includes("archive")
        ) {
          return fulfillJson(
            route,
            { detail: "This document cannot be archived." },
            403,
          );
        }
        state.documents.forEach((document) => {
          if (
            document.document_group_id === source.document_group_id
          ) {
            document.is_archived = true;
            document.archived_at = LATER;
          }
        });
        return fulfillJson(
          route,
          serializeDocument(state, source),
        );
      }
    }

    const documentDetailMatch = path.match(
      /^\/api\/documents\/([^/]+)\/$/,
    );
    if (documentDetailMatch && method === "GET") {
      const index = state.documents.findIndex(
        (document) => document.id === documentDetailMatch[1],
      );
      if (index < 0) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      const plan = state.documentPollPlans[state.documents[index].id];
      if (plan?.length) {
        const transition = plan.shift();
        const prior = state.documents[index];
        state.documents[index] = makeDocument({
          ...prior,
          ...transition,
          id: prior.id,
          opportunity: prior.opportunity,
          stage_record: prior.stage_record,
          document_group_id: prior.document_group_id,
          version: prior.version,
          scan_job: {
            ...prior.scan_job,
            ...(transition.scan_job || {}),
          },
        });
      }
      return fulfillJson(
        route,
        serializeDocument(state, state.documents[index]),
      );
    }

    if (path === "/api/ai-analyses/usage/" && method === "GET") {
      return fulfillJson(route, state.aiUsage);
    }

    if (path === "/api/ai-analyses/" && method === "GET") {
      const opportunityId = url.searchParams.get("opportunity");
      return fulfillJson(
        route,
        state.aiAnalyses
          .filter(
            (analysis) =>
              !opportunityId ||
              analysis.opportunity === opportunityId,
          )
          .sort((left, right) => right.version - left.version)
          .map((analysis) => serializeAiAnalysis(state, analysis)),
      );
    }

    if (path === "/api/ai-analyses/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewer accounts have read-only access." },
          403,
        );
      }
      const opportunity = state.opportunities.find(
        (item) => item.id === body.opportunity,
      );
      if (
        !opportunity ||
        opportunity.status !== "active" ||
        opportunity.current_stage !== 2
      ) {
        return fulfillJson(
          route,
          { detail: "Feasibility & Due Diligence must be the current stage." },
          409,
        );
      }
      const nextVersion =
        Math.max(
          0,
          ...state.aiAnalyses
            .filter((item) => item.opportunity === body.opportunity)
            .map((item) => item.version),
        ) + 1;
      const created = makeAiAnalysis({
        id: `analysis-v${nextVersion}`,
        opportunity: body.opportunity,
        version: nextVersion,
        status: "queued",
        is_selected: false,
        ...(state.nextAiCreate || {}),
      });
      state.nextAiCreate = null;
      state.aiAnalyses.push(created);
      return fulfillJson(
        route,
        {
          ...serializeAiAnalysis(state, created),
          idempotent_replay: false,
        },
        201,
      );
    }

    const aiActionMatch = path.match(
      /^\/api\/ai-analyses\/([^/]+)\/(retry|cancel)\/$/,
    );
    if (aiActionMatch && method === "POST") {
      const [, analysisId, action] = aiActionMatch;
      const analysis = state.aiAnalyses.find(
        (item) => item.id === analysisId,
      );
      if (!analysis) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (!aiAllowedActions(state, analysis).includes(action)) {
        return fulfillJson(
          route,
          { detail: "This analysis action is not allowed." },
          403,
        );
      }

      if (action === "cancel") {
        const index = state.aiAnalyses.indexOf(analysis);
        state.aiAnalyses[index] = makeAiAnalysis({
          ...analysis,
          status: "cancelled",
          status_label: "Cancelled",
          is_selected: false,
          result: null,
          safe_error_code: "",
          safe_error_message: "",
          job: {
            ...analysis.job,
            status: "cancelled",
            cancelled_at: LATER,
          },
        });
        return fulfillJson(
          route,
          serializeAiAnalysis(state, state.aiAnalyses[index]),
        );
      }

      const nextVersion =
        Math.max(
          ...state.aiAnalyses
            .filter((item) => item.opportunity === analysis.opportunity)
            .map((item) => item.version),
        ) + 1;
      const retried = makeAiAnalysis({
        id: `analysis-v${nextVersion}`,
        opportunity: analysis.opportunity,
        version: nextVersion,
        source_analysis: analysis.id,
        status: "queued",
        is_selected: false,
        ...(state.nextAiRetry || {}),
      });
      state.nextAiRetry = null;
      state.aiAnalyses.push(retried);
      return fulfillJson(
        route,
        {
          ...serializeAiAnalysis(state, retried),
          idempotent_replay: false,
        },
        201,
      );
    }

    const aiDetailMatch = path.match(
      /^\/api\/ai-analyses\/([^/]+)\/$/,
    );
    if (aiDetailMatch && method === "GET") {
      const index = state.aiAnalyses.findIndex(
        (item) => item.id === aiDetailMatch[1],
      );
      if (index < 0) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      const plan = state.aiPollPlans[state.aiAnalyses[index].id];
      if (plan?.length) {
        const transition = plan.shift();
        const prior = state.aiAnalyses[index];
        const updated = makeAiAnalysis({
          ...prior,
          ...transition,
          id: prior.id,
          opportunity: prior.opportunity,
          version: prior.version,
          job: {
            ...prior.job,
            ...(transition.job || {}),
          },
        });
        if (updated.status === "completed") {
          state.aiAnalyses.forEach((item) => {
            if (item.opportunity === updated.opportunity) {
              item.is_selected = item.id === updated.id;
            }
          });
          updated.is_selected = true;
        }
        state.aiAnalyses[index] = updated;
      }
      return fulfillJson(
        route,
        serializeAiAnalysis(state, state.aiAnalyses[index]),
      );
    }

    if (path === "/api/financial-scenarios/" && method === "GET") {
      const opportunityId = url.searchParams.get("opportunity");
      const matching = state.financialScenarios.filter(
        (scenario) =>
          !opportunityId || scenario.opportunity === opportunityId,
      );
      return fulfillJson(
        route,
        matching.map((scenario) =>
          serializeFinancialScenario(state, scenario),
        ),
      );
    }

    if (path === "/api/financial-scenarios/" && method === "POST") {
      if (state.role === "viewer") {
        return fulfillJson(
          route,
          { detail: "Viewers cannot create financial scenarios." },
          403,
        );
      }
      const opportunity = state.opportunities.find(
        (item) => item.id === body.opportunity,
      );
      if (!opportunity || opportunity.current_stage !== 5) {
        return fulfillJson(
          route,
          { detail: "Capital Stack & Financing must be the current stage." },
          409,
        );
      }
      const scenario = makeFinancialScenario({
        id: `scenario-${state.financialScenarios.length + 1}`,
        opportunity: body.opportunity,
        name: body.name,
        strategy: body.strategy,
        created_by_email: state.user.email,
        updated_by_email: state.user.email,
        inputs: body,
      });
      state.financialScenarios.push(scenario);
      return fulfillJson(
        route,
        serializeFinancialScenario(state, scenario),
        201,
      );
    }

    const financialDetailMatch = path.match(
      /^\/api\/financial-scenarios\/([^/]+)\/$/,
    );
    if (financialDetailMatch) {
      const scenario = state.financialScenarios.find(
        (item) => item.id === financialDetailMatch[1],
      );
      if (!scenario) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (method === "GET") {
        return fulfillJson(
          route,
          serializeFinancialScenario(state, scenario),
        );
      }
      if (method === "PATCH") {
        if (
          !financialAllowedActions(state, scenario).includes("edit")
        ) {
          return fulfillJson(
            route,
            { detail: "This scenario cannot be edited." },
            409,
          );
        }
        const outputs =
          body.strategy === "rent" ? RENT_OUTPUTS : SELL_OUTPUTS;
        Object.assign(scenario, body, outputs, {
          updated_by_email: state.user.email,
          updated_at: LATER,
        });
        return fulfillJson(
          route,
          serializeFinancialScenario(state, scenario),
        );
      }
    }

    const financialActionMatch = path.match(
      /^\/api\/financial-scenarios\/([^/]+)\/(duplicate|revise|select|submit|approve|reject)\/$/,
    );
    if (financialActionMatch && method === "POST") {
      const [, scenarioId, action] = financialActionMatch;
      if (options.financialActionDelayMs) {
        await new Promise((resolve) =>
          setTimeout(resolve, options.financialActionDelayMs),
        );
      }
      const scenario = state.financialScenarios.find(
        (item) => item.id === scenarioId,
      );
      if (!scenario) {
        return fulfillJson(route, { detail: "Not found." }, 404);
      }
      if (!financialAllowedActions(state, scenario).includes(action)) {
        return fulfillJson(
          route,
          { detail: "This scenario action is not allowed." },
          403,
        );
      }
      const opportunity = state.opportunities.find(
        (item) => item.id === scenario.opportunity,
      );
      const financeStage = opportunity?.stages[4];

      if (action === "duplicate" || action === "revise") {
        const reopensCompletedFinance =
          action === "revise" &&
          (opportunity.status === "completed" ||
            opportunity.current_stage > 5);
        if (reopensCompletedFinance) {
          opportunity.current_stage = 5;
          opportunity.status = "active";
          opportunity.stages.forEach((stage, index) => {
            if (index < 4) {
              stage.status = "completed";
            } else if (index === 4) {
              stage.status = "current";
              stage.completed_at = null;
              stage.approval_state = "stale";
              stage.approval = {
                ...(stage.approval || approvalSummary("approved")),
                status: "stale",
                approval_state: "stale",
                stale_at: LATER,
                stale_reason:
                  "An approved financial scenario was revised after Capital Stack & Financing was completed.",
              };
            } else {
              stage.status = "locked";
              stage.reached_at = null;
              stage.completed_at = null;
            }
          });
          state.financialScenarios
            .filter(
              (item) => item.opportunity === scenario.opportunity,
            )
            .forEach((item) => {
              item.is_selected = false;
            });
        }
        const created = {
          ...scenario,
          id: `scenario-${state.financialScenarios.length + 1}`,
          name:
            body.name ??
            (action === "duplicate"
              ? `${scenario.name} copy`
              : scenario.name),
          lineage_id:
            action === "revise"
              ? scenario.lineage_id
              : `lineage-${state.financialScenarios.length + 1}`,
          version: action === "revise" ? scenario.version + 1 : 1,
          revised_from: action === "revise" ? scenario.id : null,
          status: "draft",
          status_label: "Draft",
          is_selected: false,
          created_by_email: state.user.email,
          updated_by_email: state.user.email,
          submitted_by_email: null,
          decided_by_email: null,
          submitted_at: null,
          decided_at: null,
          decision_comment: "",
          created_at: LATER,
          updated_at: LATER,
          allowed_actions: [],
        };
        state.financialScenarios.push(created);
        return fulfillJson(
          route,
          serializeFinancialScenario(state, created),
          201,
        );
      }

      if (action === "select") {
        state.financialScenarios
          .filter((item) => item.opportunity === scenario.opportunity)
          .forEach((item) => {
            item.is_selected = item.id === scenario.id;
          });
        if (
          financeStage &&
          ["approved", "requested"].includes(
            financeStage.approval_state,
          )
        ) {
          financeStage.approval_state = "stale";
          financeStage.approval = {
            ...(financeStage.approval || {}),
            approval_state: "stale",
            stale_at: LATER,
            stale_reason: "The selected financial scenario changed.",
          };
        }
      }

      if (action === "submit") {
        scenario.status = "submitted";
        scenario.status_label = "Submitted for approval";
        scenario.submitted_by_email = state.user.email;
        scenario.submitted_at = LATER;
        if (financeStage) {
          financeStage.approval_state = "requested";
          financeStage.approval = approvalSummary("requested", {
            id: `approval-finance-${scenario.id}`,
            requested_by_email: state.user.email,
          });
        }
      }

      if (action === "approve") {
        const directOwnerDecision =
          state.role === "owner" &&
          ["draft", "rejected"].includes(scenario.status);
        const selfApproval =
          directOwnerDecision ||
          scenario.submitted_by_email === state.user.email;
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
        scenario.status = "approved";
        scenario.status_label = "Approved";
        scenario.decided_by_email = state.user.email;
        scenario.decided_at = LATER;
        scenario.decision_comment = body.comment ?? "";
        if (directOwnerDecision) {
          scenario.submitted_by_email = state.user.email;
          scenario.submitted_at = LATER;
        }
        if (financeStage) {
          financeStage.approval_state = "approved";
          financeStage.approval = approvalSummary("approved", {
            id: `approval-finance-${scenario.id}`,
            requested_by_email: scenario.submitted_by_email,
            decided_by_email: state.user.email,
            comment: scenario.decision_comment,
            is_self_approval: selfApproval,
            self_approval_confirmed:
              selfApproval && body.confirm_self_approval === true,
            direct_owner_decision: directOwnerDecision,
            material_snapshot: {
              financial_scenario: {
                id: scenario.id,
                calculation_hash: scenario.calculation_hash,
              },
            },
          });
        }
      }

      if (action === "reject") {
        if (!String(body.comment || "").trim()) {
          return fulfillJson(
            route,
            { comment: ["A rejection comment is required."] },
            400,
          );
        }
        scenario.status = "rejected";
        scenario.status_label = "Changes requested";
        scenario.decided_by_email = state.user.email;
        scenario.decided_at = LATER;
        scenario.decision_comment = body.comment.trim();
        if (financeStage) {
          financeStage.approval_state = "rejected";
          financeStage.approval = approvalSummary("rejected", {
            requested_by_email: scenario.submitted_by_email,
            decided_by_email: state.user.email,
            comment: scenario.decision_comment,
          });
        }
      }

      scenario.updated_at = LATER;
      return fulfillJson(
        route,
        serializeFinancialScenario(state, scenario),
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
        const directOwnerDecision =
          state.role === "owner" &&
          ["editing", "rejected", "stale"].includes(stage.approval_state);
        const selfApproval =
          directOwnerDecision ||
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
          id: stage.approval?.id ?? `approval-${sequence}`,
          status: "approved",
          approval_state: "approved",
          requested_by_email:
            stage.approval?.requested_by_email ?? state.user.email,
          requested_at: stage.approval?.requested_at ?? LATER,
          decided_by_email: state.user.email,
          decided_at: LATER,
          comment: body.comment ?? "",
          is_self_approval: selfApproval,
          self_approval_confirmed: selfApproval
            ? body.confirm_self_approval === true
            : false,
          direct_owner_decision: directOwnerDecision,
          material_snapshot: {
            stage: { sequence, key: stage.key, data: stage.data },
          },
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

async function openDocuments(page) {
  await page
    .getByRole("button", { name: "Open opportunity documents" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Documents" }),
  ).toBeVisible();
}

async function openDashboardExports(page) {
  await page
    .getByRole("button", { name: "Reports & exports" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Reports & exports" }),
  ).toBeVisible();
}

async function openOpportunityReports(page) {
  await page
    .getByRole("button", { name: "Open opportunity reports" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Reports & exports" }),
  ).toBeVisible();
}

async function openCollaboration(page) {
  await page
    .getByRole("button", { name: "Open opportunity collaboration" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Collaboration" }),
  ).toBeVisible();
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

function financialCalls(state, action = "") {
  return state.calls.filter(
    (call) =>
      call.path.startsWith("/api/financial-scenarios/") &&
      (!action || call.path.endsWith(`/${action}/`)),
  );
}

function aiCalls(state, action = "") {
  return state.calls.filter(
    (call) =>
      call.path.startsWith("/api/ai-analyses/") &&
      !call.path.endsWith("/usage/") &&
      (!action || call.path.endsWith(`/${action}/`)),
  );
}

function documentCalls(state, action = "") {
  return state.calls.filter(
    (call) =>
      call.path.startsWith("/api/documents/") &&
      (!action || call.path.endsWith(`/${action}/`)),
  );
}

function exportCalls(state, action = "") {
  return state.calls.filter(
    (call) =>
      call.path.startsWith("/api/exports/") &&
      (!action || call.path.includes(`/${action}/`)),
  );
}

async function fillCommonFinancialInputs(page, values = RENT_INPUTS) {
  await page.getByLabel("Land cost").fill(values.land_cost);
  await page
    .getByLabel("Number of units")
    .fill(String(values.number_of_units));
  await page
    .getByLabel("Hard cost per unit")
    .fill(values.hard_cost_per_unit);
  await page
    .getByLabel("Infrastructure cost")
    .fill(values.infrastructure_cost);
  await page
    .getByLabel("Soft-cost percentage")
    .fill(values.soft_cost_percentage);
  await page
    .getByLabel("Other project costs")
    .fill(values.other_project_costs);
}

async function fillRentFinancialInputs(page) {
  await fillCommonFinancialInputs(page, RENT_INPUTS);
  await page
    .getByLabel("Monthly rent per unit")
    .fill(RENT_INPUTS.monthly_rent_per_unit);
  await page.getByLabel("Vacancy rate").fill(RENT_INPUTS.vacancy_rate);
  await page
    .getByLabel("Operating-expense percentage")
    .fill(RENT_INPUTS.operating_expense_percentage);
  await page.getByLabel("Cap rate").fill(RENT_INPUTS.cap_rate);
  await page.getByLabel("Loan amount").fill(RENT_INPUTS.loan_amount);
  await page
    .getByLabel("Interest rate")
    .fill(RENT_INPUTS.interest_rate);
  await page
    .getByLabel("Amortization months")
    .fill(String(RENT_INPUTS.amortization_months));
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
  await expect(
    page.getByRole("heading", { name: "Control project costs with confidence." }),
  ).toBeVisible();
  await expect(page.getByText("CONNECTED PROJECT FINANCIALS")).toBeVisible();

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

test("organization dashboard renders server totals, workflow groups, queues, and activity", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      { id: "dashboard-one", name: "Central Avenue", current_stage: 2 },
      { id: "dashboard-two", name: "Lakeview Homes", current_stage: 6 },
    ],
    dashboard: {
      summary: {
        total_opportunities: 2,
        total_asking_price_pipeline: "12345678901234567890.12",
        approved_project_cost: "5500000.00",
        approved_projected_profit: "-125000.50",
        pending_approval_count: 7,
        overdue_task_count: 1,
        ai_analyses_used: 7,
        ai_allowance_remaining: 13,
      },
      opportunities_by_stage: [
        {
          sequence: 2,
          key: "analyze_with_ai",
          name: "Feasibility & Due Diligence",
          count: 1,
        },
        {
          sequence: 6,
          key: "build_homes",
          name: "Vertical Construction",
          count: 1,
        },
      ],
      opportunities_by_status: [
        { status: "active", label: "Active", count: 2 },
        { status: "completed", label: "Completed", count: 0 },
      ],
      pending_approvals: [
        {
          id: "dashboard-approval",
          opportunity_id: "dashboard-one",
          opportunity_name: "Central Avenue",
          stage_name: "Feasibility & Due Diligence",
          requested_by_email: USERS.team_member.email,
          requested_at: NOW,
        },
      ],
      overdue_tasks: [
        {
          id: "dashboard-task",
          title: "Confirm lender term sheet",
          opportunity_id: "dashboard-two",
          opportunity_name: "Lakeview Homes",
          assignee_email: USERS.team_member.email,
          due_at: NOW,
          priority: "urgent",
        },
      ],
      ai_usage: {
        runs_used: 7,
        run_limit: 20,
        runs_remaining: 13,
      },
      recent_activity: [
        {
          id: "dashboard-activity",
          event_type: "opportunity.updated",
          description: "Parcel assumptions were updated.",
          opportunity_id: "dashboard-one",
          opportunity_name: "Central Avenue",
          actor_email: USERS.owner.email,
          occurred_at: LATER,
        },
      ],
    },
  });

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Development dashboard" }),
  ).toBeVisible();
  await expect(page.getByTestId("dashboard-total-opportunities")).toContainText(
    "2",
  );
  await expect(page.getByTestId("dashboard-asking-pipeline")).toContainText(
    "$12,345,678,901,234,567,890.12",
  );
  const askingPipelineValue = page
    .getByTestId("dashboard-asking-pipeline")
    .locator("strong");
  expect(
    await askingPipelineValue.evaluate(
      (element) => element.scrollWidth <= element.clientWidth + 1,
    ),
  ).toBe(true);
  await expect(page.getByTestId("dashboard-approved-cost")).toContainText(
    "$5,500,000.00",
  );
  await expect(page.getByTestId("dashboard-approved-cost")).toContainText(
    "Approved scenarios only",
  );
  await expect(page.getByTestId("dashboard-approved-profit")).toContainText(
    "-$125,000.50",
  );
  await expect(page.getByTestId("dashboard-total-opportunities")).toContainText(
    "CURRENT PIPELINE",
  );
  await expect(page.getByTestId("dashboard-total-opportunities")).toContainText(
    "Non-archived opportunities",
  );
  await expect(page.getByText("CURRENT PIPELINE - TENANT PRIVATE")).toBeVisible();
  await expect(page.getByText("Confirm lender term sheet")).toBeVisible();
  const pendingQueue = page.locator(".dashboard-queue").filter({
    has: page.getByRole("heading", { name: "Pending approvals" }),
  });
  await expect(pendingQueue.getByText("7", { exact: true })).toBeVisible();
  await expect(pendingQueue).toContainText("SHOWING 1 OF 7 APPROVALS");
  await expect(page.getByText("Parcel assumptions were updated.")).toBeVisible();
  await expect(
    page.getByText(/Central Avenue - owner@example.com/i),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Opportunities by stage" }),
  ).toBeVisible();
  await expect(page.locator(".dashboard-stage-list li")).toHaveCount(9);
  await expectNoBrokenValues(page);
  expect(await page.locator("body").innerText()).not.toMatch(
    /\u00c2|\u00e2\u20ac/,
  );
  expect(browserErrors).toEqual([]);
});

test("search filters sorting and date ranges persist in the URL and restore on history navigation", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunityPageSize: 1,
    opportunities: [
      {
        id: "river-search",
        code: "BS-RIVER",
        name: "River District",
        current_stage: 4,
        selected_strategy: "rent",
        approval_state: "requested",
        owner: "membership-owner",
        assigned_members: ["membership-team"],
        created_at: "2026-07-15T12:00:00Z",
        target_date: "2027-03-15",
        parcel: { state: "SC", county: "York" },
      },
      {
        id: "other-search",
        name: "Coastal Lots",
        current_stage: 1,
        selected_strategy: "sell",
        parcel: { state: "NC", county: "Brunswick" },
      },
    ],
  });

  await page.goto("/?page=2&ordering=name");
  const searchbox = page.getByRole("searchbox", {
    name: "Search opportunities",
  });
  await searchbox.fill("River");
  await searchbox.press("Enter");
  await expect(page).toHaveURL(/q=River/);
  await expect(page).not.toHaveURL(/page=2/);

  await page.getByLabel("Workflow stage").selectOption("4");
  await page.getByLabel("Opportunity status").selectOption("active");
  await page.getByLabel("Strategy").selectOption("rent");
  await page.getByLabel("Archive status").selectOption("all");
  await page.getByRole("textbox", { name: /^state$/i }).fill("sc");
  await page.getByLabel("County or jurisdiction").fill("York");
  await page.getByLabel("Opportunity owner").selectOption("membership-owner");
  await page.getByLabel("Assigned member").selectOption("membership-team");
  await page
    .getByRole("combobox", { name: /^approval state$/i })
    .selectOption("requested");
  await page.getByLabel("Created from").fill("2026-07-01");
  await page.getByLabel("Created to").fill("2026-07-31");
  await page.getByLabel("Target from").fill("2027-01-01");
  await page.getByLabel("Target to").fill("2027-12-31");
  await page
    .getByLabel("Sort opportunities")
    .selectOption("-asking_price");

  await expect(page.getByText("River District")).toBeVisible();
  await expect
    .poll(() => {
      const calls = state.calls.filter(
        (call) => call.path === "/api/opportunities/search/",
      );
      return calls.at(-1)?.query;
    })
    .toMatchObject({
      q: "River",
      stage: "4",
      status: "active",
      strategy: "rent",
      archive_state: "all",
      state: "SC",
      county: "York",
      owner: "membership-owner",
      assigned: "membership-team",
      approval_state: "requested",
      created_from: "2026-07-01",
      created_to: "2026-07-31",
      target_from: "2027-01-01",
      target_to: "2027-12-31",
      ordering: "-asking_price",
    });

  await page.reload();
  await expect(searchbox).toHaveValue("River");
  await expect(page.getByLabel("Workflow stage")).toHaveValue("4");
  await expect(page.getByLabel("Target to")).toHaveValue("2027-12-31");
  await expect(page.getByText("River District")).toBeVisible();

  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(searchbox).toHaveValue("");
  await page.goBack();
  await expect(searchbox).toHaveValue("River");
  await expect(
    page.getByRole("combobox", { name: /^approval state$/i }),
  ).toHaveValue("requested");
  await expect(page.getByText("River District")).toBeVisible();
  await page.goForward();
  await expect(searchbox).toHaveValue("");
  await expect(page).not.toHaveURL(/q=River/);
});

test("not-required approvals restore from the URL and State waits for two valid letters", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      {
        id: "state-filter",
        name: "State Filter Parcel",
        approval_state: "not_required",
        parcel: { state: "SC" },
      },
    ],
  });

  await page.goto("/?approval_state=not_required");
  const approvalFilter = page.getByRole("combobox", {
    name: /^approval state$/i,
  });
  await expect(approvalFilter).toHaveValue("not_required");
  await expect(page.getByText("State Filter Parcel")).toBeVisible();
  const searchCallCount = () =>
    state.calls.filter(
      (call) => call.path === "/api/opportunities/search/",
    ).length;
  const initialCalls = searchCallCount();

  const stateFilter = page.getByRole("textbox", { name: /^state$/i });
  await stateFilter.fill("s");
  await expect(stateFilter).toHaveValue("S");
  await expect(
    page.getByText("Enter the second letter to apply this filter."),
  ).toBeVisible();
  expect(new URL(page.url()).searchParams.has("state")).toBe(false);
  await page.waitForTimeout(100);
  expect(searchCallCount()).toBe(initialCalls);

  await stateFilter.fill("sc");
  await expect(stateFilter).toHaveValue("SC");
  await expect(page).toHaveURL(/state=SC/);
  await expect
    .poll(() => {
      const calls = state.calls.filter(
        (call) => call.path === "/api/opportunities/search/",
      );
      return calls.at(-1)?.query;
    })
    .toMatchObject({
      approval_state: "not_required",
      state: "SC",
    });

  await stateFilter.fill("");
  await expect
    .poll(() => new URL(page.url()).searchParams.has("state"))
    .toBe(false);
  await expect(approvalFilter).toHaveValue("not_required");
});

test("date-only target dates remain on the intended US calendar day", async ({
  browser,
}) => {
  const context = await browser.newContext({
    baseURL: "http://127.0.0.1:5174",
    timezoneId: "America/Los_Angeles",
  });
  const page = await context.newPage();
  const browserErrors = watchBrowserErrors(page);
  try {
    await installApiMock(page, {
      opportunities: [
        {
          id: "calendar-target",
          name: "Calendar Target Parcel",
          target_date: "2027-03-15",
        },
      ],
    });

    await page.goto("/");
    await expect(page.getByText(/TARGET Mar 15, 2027/i)).toBeVisible();
    await expect(page.getByText(/TARGET Mar 14, 2027/i)).toHaveCount(0);
    expect(browserErrors).toEqual([]);
  } finally {
    await context.close();
  }
});

test("member filters recover safely and invalid saved pages reset to the first page", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    membershipErrorStatus: 503,
    rejectOpportunityPageOnce: true,
    opportunities: [{ id: "recovered-page", name: "Recovered Page Parcel" }],
  });

  await page.goto("/?page=9");
  await expect(page).not.toHaveURL(/page=9/);
  await expect(page.getByText("Recovered Page Parcel")).toBeVisible();
  await expect(
    page.getByText("Workspace member filters could not be loaded."),
  ).toBeVisible();
  await expect(page.getByLabel("Opportunity owner")).toBeDisabled();

  state.membershipErrorStatus = 0;
  await page
    .getByRole("button", { name: "Retry member filters" })
    .click();
  await expect(page.getByLabel("Opportunity owner")).toBeEnabled();
  await expect(
    page.getByLabel("Opportunity owner").getByRole("option", {
      name: "Avery Owner",
    }),
  ).toHaveCount(1);
  await expectNoBrokenValues(page);
  expect(
    browserErrors.filter(
      (message) =>
        !message.includes("400 (Bad Request)") &&
        !message.includes("503 (Service Unavailable)"),
    ),
  ).toEqual([]);
});

test("server pagination preserves deterministic unique opportunity pages across refresh", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunityPageSize: 2,
    opportunities: ["Alpha", "Bravo", "Charlie", "Delta", "Echo"].map(
      (name, index) => ({
        id: `paged-${index + 1}`,
        code: `BS-P${index + 1}`,
        name,
      }),
    ),
  });

  await page.goto("/?ordering=name");
  await expect(page.getByText("SORTED RESULTS")).toBeVisible();
  const cardNames = () =>
    page.locator(".opportunity-card h2").allTextContents();
  await expect(page.locator(".opportunity-card")).toHaveCount(2);
  const firstPage = await cardNames();
  expect(firstPage).toEqual(["Alpha", "Bravo"]);

  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.locator(".opportunity-card")).toHaveCount(2);
  const secondPage = await cardNames();
  expect(secondPage).toEqual(["Charlie", "Delta"]);
  expect(secondPage.filter((name) => firstPage.includes(name))).toEqual([]);

  await page.reload();
  await expect(page.locator(".opportunity-card h2")).toHaveText([
    "Charlie",
    "Delta",
  ]);
  await page.getByRole("button", { name: "Previous page" }).click();
  await expect(page.locator(".opportunity-card h2")).toHaveText([
    "Alpha",
    "Bravo",
  ]);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("superseded search responses cannot replace newer URL results", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      { id: "slow-result", name: "Slow Result Parcel" },
      { id: "fast-result", name: "Fast Result Parcel" },
    ],
    opportunitySearchDelays: { Slow: 300 },
  });

  await page.goto("/");
  const searchbox = page.getByRole("searchbox", {
    name: "Search opportunities",
  });
  await searchbox.fill("Slow");
  await searchbox.press("Enter");
  await searchbox.fill("Fast");
  await searchbox.press("Enter");

  await expect(page).toHaveURL(/q=Fast/);
  await expect(page.getByText("Fast Result Parcel")).toBeVisible();
  await page.waitForTimeout(400);
  await expect(page.getByText("Fast Result Parcel")).toBeVisible();
  await expect(page.getByText("Slow Result Parcel")).toHaveCount(0);
  expect(browserErrors).toEqual([]);
});

test("viewer can inspect dashboard and explicitly selected archived opportunities remain read-only", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    role: "viewer",
    opportunities: [
      { id: "active-viewer", name: "Active Viewer Parcel" },
      {
        id: "archived-viewer",
        name: "Archived Viewer Parcel",
        status: "archived",
      },
    ],
  });

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Development dashboard" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New opportunity" }),
  ).toHaveCount(0);
  await expect(page.getByText("Active Viewer Parcel")).toBeVisible();
  await expect(page.getByText("Archived Viewer Parcel")).toHaveCount(0);

  await page.getByLabel("Archive status").selectOption("archived");
  await expect(page.getByText("Archived Viewer Parcel")).toBeVisible();
  await page.getByRole("button", { name: "Open" }).click();
  await expect(
    page.getByText(
      "Archived opportunities remain available for review but cannot be edited or advanced.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Edit parcel" })).toHaveCount(0);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("dashboard and opportunity search failures remain isolated and safely retryable", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ name: "Error State Parcel" }],
    dashboardErrorStatus: 503,
    opportunitySearchErrorStatus: 503,
  });

  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Dashboard could not be loaded" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: "Opportunities could not be loaded",
    }),
  ).toBeVisible();
  await expect(
    page.getByText("The workspace dashboard is temporarily unavailable."),
  ).toBeVisible();
  await expect(
    page.getByText("Opportunity search could not be completed."),
  ).toBeVisible();
  await expect(page.getByText("Result count unavailable.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(2);
  state.dashboardErrorStatus = 0;
  state.opportunitySearchErrorStatus = 0;
  await page.locator(".dashboard-overview").getByRole("button", {
    name: "Try again",
  }).click();
  await page.locator(".opportunity-results").getByRole("button", {
    name: "Try again",
  }).click();
  await expect(
    page.getByRole("heading", { name: "Development dashboard" }),
  ).toBeVisible();
  await expect(page.getByText("Error State Parcel")).toBeVisible();
  await expect(page.getByText("1 opportunity in this result set.")).toBeVisible();
  await expectNoBrokenValues(page);
  expect(
    browserErrors.filter(
      (message) => !message.includes("503 (Service Unavailable)"),
    ),
  ).toEqual([]);
});

test("dashboard search and filters remain keyboard accessible without mobile or tablet overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      {
        id: "keyboard-mobile",
        name: "Keyboard Mobile Parcel",
        current_stage: 3,
      },
    ],
  });

  await page.goto("/");
  const searchbox = page.getByRole("searchbox", {
    name: "Search opportunities",
  });
  await searchbox.focus();
  const focusOutline = await searchbox.evaluate((element) => {
    const control = element.closest(".search-control");
    const style = window.getComputedStyle(control);
    return {
      style: style.outlineStyle,
      width: style.outlineWidth,
    };
  });
  expect(focusOutline.style).not.toBe("none");
  expect(focusOutline.width).not.toBe("0px");
  await searchbox.fill("Keyboard");
  await searchbox.press("Enter");
  await expect(page).toHaveURL(/q=Keyboard/);
  await expect(page.getByText("Keyboard Mobile Parcel")).toBeVisible();

  await searchbox.focus();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("button", { name: "Search", exact: true }),
  ).toBeFocused();
  await page.getByLabel("Workflow stage").focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/stage=1/);

  let dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );

  await page.setViewportSize({ width: 768, height: 1024 });
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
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

  await expect(page.locator(".topbar-title")).toHaveText(
    "Source & Screen Land",
  );
  await expect(page.getByTestId("approval-panel")).toHaveCount(0);
  await page.getByRole("button", { name: "Edit parcel" }).first().click();
  await page.getByLabel("Asking price").fill("425000");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("$425,000")).toBeVisible();

  await page
    .getByRole("button", { name: "Continue to Feasibility & Due Diligence" })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText(
    "Feasibility & Due Diligence",
  );
  await expect(page.getByTestId("approval-status")).toHaveText("Editing");
  await expect(
    page.getByRole("button", { name: /3\. Site Control & Acquisition/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(1);
  expect(approvalCalls(state, "submit")).toHaveLength(0);

  const requiredSequences = state.opportunities[0].stages
    .filter((stage) => stage.requires_approval)
    .map((stage) => stage.sequence);
  expect(requiredSequences).toEqual([2, 5]);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("owner directly confirms a material decision, then advances separately", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiAnalyses: [
      { id: "approval-ready-analysis", is_selected: true },
    ],
  });
  await openOnlyOpportunity(page);

  const approveTrigger = page.getByRole("button", {
    name: "Approve Feasibility & Due Diligence",
  });
  await expect(approveTrigger).toHaveAccessibleName(
    "Approve Feasibility & Due Diligence",
  );
  await approveTrigger.click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Feasibility & Due Diligence",
  });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByLabel(/decision comment/i)).toBeFocused();
  const confirm = dialog.getByRole("button", { name: "Confirm approval" });
  await expect(confirm).toBeDisabled();
  await dialog
    .getByRole("checkbox", {
      name: "I reviewed this snapshot and authorize this decision.",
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
    page.getByRole("button", { name: /3\. Site Control & Acquisition/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(0);
  expect(approvalCalls(state, "approve")[0].body).toMatchObject({
    comment: "Reviewed current feasibility inputs.",
    confirm_self_approval: true,
  });

  await page
    .getByRole("button", {
      name: "Continue to Site Control & Acquisition",
    })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText(
    "Site Control & Acquisition",
  );
  expect(advanceCalls(state)).toHaveLength(1);
  expect(advanceCalls(state)[0].body.from_stage).toBe(2);
  await reloadOnlyOpportunity(page);
  await expect(page.locator(".topbar-title")).toHaveText(
    "Site Control & Acquisition",
  );
  await expectStageAccess(page, 3);
});

test("team member creates the acquisition workspace, edits an offer, and requests owner review", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "team_member",
    opportunities: [{ current_stage: 3 }],
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByRole("heading", { name: "Acquisition command center" }),
  ).toBeVisible();
  await page.getByLabel("ACQUISITION STATUS").selectOption("loi_drafted");
  await page.getByLabel("INITIAL OFFER AMOUNT").fill("1375000");
  await page.getByLabel("Financing contingency").check();
  await page.getByRole("button", { name: "Save acquisition" }).click();

  const offerGate = page.locator(".acquisition-gate").filter({
    has: page.getByRole("heading", { name: "Approve offer" }),
  });
  await offerGate
    .getByRole("button", { name: "Request decision" })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Request: Approve offer",
  });
  await dialog
    .getByLabel("DECISION NOTE (OPTIONAL)")
    .fill("Offer follows the approved acquisition range.");
  await dialog
    .getByRole("button", { name: "Submit for owner decision" })
    .click();

  await expect(offerGate.getByText("Approval requested")).toBeVisible();
  await expect(
    offerGate.getByRole("button", { name: "Approve" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", {
      name: "Continue to Entitlements, Design & Approvals",
    }),
  ).toHaveCount(0);
  expect(
    state.calls.filter((call) =>
      call.path.endsWith("/gates/offer/submit/"),
    ),
  ).toHaveLength(1);
  expect(
    state.calls.find((call) => call.path === "/api/acquisitions/")?.method,
  ).toBe("GET");
  expect(
    state.calls.filter(
      (call) =>
        call.path === "/api/acquisitions/" && call.method === "POST",
    ),
  ).toHaveLength(1);
});

test("viewer can inspect a requested acquisition gate but every Stage 3 control is read-only", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [{ current_stage: 3 }],
    acquisitions: [
      {
        opportunity_id: "opportunity-one",
        initial_offer_amount: "1375000.00",
        gates: {
          offer: {
            id: "offer-review",
            gate: "offer",
            attempt: 1,
            status: "requested",
            approval_state: "requested",
            requested_by_email: USERS.team_member.email,
            requested_at: NOW,
            request_comment: "Ready for owner review.",
            comment: "",
          },
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByText("READ-ONLY VIEWER")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Acquisition command center" }),
  ).toBeVisible();
  await expect(page.getByLabel("INITIAL OFFER AMOUNT")).toBeDisabled();
  const offerGate = page.locator(".acquisition-gate").filter({
    has: page.getByRole("heading", { name: "Approve offer" }),
  });
  await expect(offerGate.getByText("Approval requested")).toBeVisible();
  await expect(
    offerGate.getByRole("button", { name: /Request|Approve|Return/ }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Save acquisition" }),
  ).toHaveCount(0);
  expect(state.calls.filter((call) => call.method !== "GET")).toHaveLength(0);
});

test("owner tracks deadlines and contacts, approves an offer, and explicitly unlocks pre-closing finance", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 3 }],
    acquisitions: [
      {
        opportunity_id: "opportunity-one",
        status: "loi_drafted",
        initial_offer_amount: "1375000.00",
        due_diligence_deadline: "2026-07-20",
      },
    ],
    documents: [
      {
        id: "acquisition-document",
        opportunity: "opportunity-one",
        stage_record: "stage-3",
        original_filename: "title-report.pdf",
      },
    ],
    tasks: [
      {
        id: "acquisition-task",
        opportunity: "opportunity-one",
        stage_record: "stage-3",
        title: "Resolve title exception",
      },
    ],
    comments: [
      {
        id: "acquisition-comment",
        task: "acquisition-task",
        body: "Counsel is reviewing.",
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByText("Acquisition deadline overdue")).toBeVisible();
  await expect(page.getByText("Stage 3 acquisition documents")).toBeVisible();
  await expect(page.getByText("Open acquisition tasks")).toBeVisible();
  const seller = page.locator(".acquisition-contact-card").filter({
    has: page.getByRole("heading", { name: "Seller" }),
  });
  await seller.getByLabel("CONTACT NAME").fill("Jordan Seller");
  await seller.getByLabel("COMPANY").fill("Canyon Holdings");
  await seller.getByRole("button", { name: "Save seller" }).click();
  await expect
    .poll(
      () =>
        state.acquisitions[0].contacts.find(
          (contact) => contact.role === "seller",
        )?.company,
    )
    .toBe("Canyon Holdings");

  await page
    .getByRole("combobox", { name: "Title report status" })
    .selectOption("complete");
  await expect(page.getByText(`Complete by ${USERS.owner.email}`)).toBeVisible();

  const offerGate = page.locator(".acquisition-gate").filter({
    has: page.getByRole("heading", { name: "Approve offer" }),
  });
  await offerGate.getByRole("button", { name: "Approve" }).click();
  const approvalDialog = page.getByRole("dialog", {
    name: "Approve: Approve offer",
  });
  await approvalDialog.getByRole("checkbox").check();
  await approvalDialog
    .getByRole("button", { name: "Record approval" })
    .click();
  await expect(offerGate.getByText("Approved", { exact: true })).toBeVisible();

  await expect(
    page.getByRole("button", {
      name: "Continue to Entitlements, Design & Approvals",
    }),
  ).toHaveCount(0);
  await page
    .getByRole("button", {
      name: "Allow early financing work",
    })
    .click();
  const financeNavigation = page.getByRole("button", {
    name: /^5\. Capital Stack & Financing/,
  });
  await expect(financeNavigation).toBeEnabled();
  await financeNavigation.click();
  await expect(page.locator(".topbar-title")).toHaveText(
    "Capital Stack & Financing",
  );
  expect(advanceCalls(state)).toHaveLength(0);
});

test("material edit after approval makes the stage stale and removes advance", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      {
        current_stage: 2,
        approval_states: { 2: "approved" },
        approval_overrides: {
          2: {
            requested_by_email: USERS.team_member.email,
            decided_by_email: USERS.owner.email,
          },
        },
      },
    ],
    aiAnalyses: [{ id: "approved-analysis", is_selected: true }],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("approval-status")).toHaveText("Approved");
  await expect(
    page.getByRole("button", {
      name: "Continue to Site Control & Acquisition",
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
      name: "Continue to Site Control & Acquisition",
    }),
  ).toHaveCount(0);
  expect(advanceCalls(state)).toHaveLength(0);

  await reloadOnlyOpportunity(page);
  await expect(page.getByTestId("approval-status")).toHaveText(
    "Submission stale",
  );
  await expect(
    page.getByRole("button", {
      name: "Approve Feasibility & Due Diligence",
    }),
  ).toBeVisible();
  expect(approvalCalls(state, "submit")).toHaveLength(0);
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
    aiAnalyses: [
      { id: "stale-ready-analysis", is_selected: true },
    ],
  });
  await openOnlyOpportunity(page);

  const approveTrigger = page.getByRole("button", {
    name: "Approve Feasibility & Due Diligence",
  });
  await approveTrigger.click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Feasibility & Due Diligence",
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
    page.getByRole("button", { name: /Approve Feasibility/ }),
  ).toHaveCount(0);
  await expect(
    page.getByText("Material data changed. Submit a new approval request."),
  ).toBeVisible();
});

test("unfinished lifecycle stages are honest planned workspaces with no advancement", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 4 }],
  });
  await openOnlyOpportunity(page);

  await expect(page.locator(".topbar-title")).toHaveText(
    "Entitlements, Design & Approvals",
  );
  await expect(page.getByTestId("approval-panel")).toHaveCount(0);
  await expect(page.getByText(/PLANNED.*NOT YET AVAILABLE/)).toBeVisible();
  await expect(
    page.getByText(
      /Completing this empty screen cannot unlock Capital Stack & Financing/,
    ),
  ).toBeVisible();
  expect(advanceCalls(state)).toHaveLength(0);
  expect(approvalCalls(state, "submit")).toHaveLength(0);
});

test("stage nine remains planned and cannot falsely complete the workflow", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 9 },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("planned-stage")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Exit, Distribute & Reinvest" }),
  ).toBeVisible();
  await expect(page.getByTestId("approval-panel")).toHaveCount(0);
  expect(state.opportunities[0].status).toBe("active");
  expect(advanceCalls(state)).toHaveLength(0);
});

test("AI analysis starts, polls persisted states, and renders every validated result field", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiPollPlans: {
      "analysis-v1": [
        {
          status: "running",
          status_label: "Running",
          job: { status: "running", progress: 48, attempts: 1 },
        },
        {
          status: "validating",
          status_label: "Validating",
          job: { status: "running", progress: 88, attempts: 1 },
        },
        {
          status: "completed",
          status_label: "Completed",
          is_selected: true,
          result: makeAiResult(),
          usage: {
            input_tokens: 820,
            output_tokens: 610,
            total_tokens: 1430,
          },
          estimated_cost_usd: "0.0187",
          job: {
            status: "completed",
            progress: 100,
            attempts: 1,
            completed_at: LATER,
          },
          completed_at: LATER,
        },
      ],
    },
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("ai-analysis-stage")).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Approve Feasibility & Due Diligence",
    }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Start AI analysis" }).click();

  await expect(
    page.getByLabel("Latest AI analysis version 1"),
  ).toContainText("Queued");
  await expect(
    page.getByRole("progressbar", { name: "AI analysis progress" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: "Validated feasibility analysis",
    }),
  ).toBeVisible({ timeout: 6000 });

  await expect(page.getByText("proceed_with_conditions")).toBeVisible();
  for (const heading of [
    "Executive summary",
    "Estimated yield",
    "Assumptions",
    "Unknown information",
    "Market considerations",
    "Risks",
    "Mitigations",
    "Recommended next actions",
  ]) {
    await expect(
      page.getByRole("heading", { name: heading }),
    ).toBeVisible();
  }
  await expect(
    page.getByText("Utility capacity may constrain yield."),
  ).toBeVisible();
  await expect(
    page.getByText("Obtain written utility capacity confirmation."),
  ).toBeVisible();
  await expect(page.getByText(AI_NOTICE).first()).toBeVisible();
  await expect(page.getByText("deterministic_fake")).toBeVisible();
  await expect(page.getByText("deterministic-fake-v1")).toBeVisible();
  await expect(page.getByText("paid-beta-ai-v1").first()).toBeVisible();
  await expect(page.getByText("$0.0187")).toBeVisible();
  const usage = page.getByRole("region", { name: "Workspace AI usage" });
  await expect(usage).toContainText("3 of 20");
  await expect(usage).toContainText("17");
  await expect(usage).toContainText("$0.0561 of $10.0000");
  await expect(usage).toContainText("$9.9439 remaining");
  await expect(
    page.getByRole("button", {
      name: "Approve Feasibility & Due Diligence",
    }),
  ).toBeVisible();

  expect(
    aiCalls(state).filter(
      (call) =>
        call.method === "POST" &&
        call.path === "/api/ai-analyses/",
    ),
  ).toHaveLength(1);
  expect(
    aiCalls(state).filter(
      (call) =>
        call.method === "GET" &&
        call.path === "/api/ai-analyses/analysis-v1/",
    ).length,
  ).toBeGreaterThanOrEqual(3);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("failed AI retry preserves the prior selected valid analysis", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiAnalyses: [
      {
        id: "analysis-v1",
        version: 1,
        status: "completed",
        is_selected: true,
      },
      {
        id: "analysis-v2",
        version: 2,
        status: "failed",
        is_selected: false,
        source_analysis: "analysis-v1",
      },
    ],
    aiPollPlans: {
      "analysis-v3": [
        {
          status: "failed",
          status_label: "Failed",
          is_selected: false,
          result: null,
          safe_error_code: "provider_temporarily_unavailable",
          safe_error_message:
            "The analysis provider was temporarily unavailable.",
          job: {
            status: "failed",
            progress: 25,
            attempts: 1,
            failed_at: LATER,
          },
        },
      ],
    },
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByText(
      "The failed rerun did not replace the selected valid analysis.",
    ),
  ).toBeVisible();
  await expect(
    page.getByText(
      "The parcel may support a small infill project after utility and zoning confirmation.",
    ),
  ).toBeVisible();

  await page.getByRole("button", { name: "Retry analysis" }).click();
  await expect(
    page.getByLabel("Latest AI analysis version 3"),
  ).toContainText("Failed", { timeout: 4000 });
  await expect(
    page.getByText(
      "Version 1 remains available for review and approval.",
    ),
  ).toBeVisible();
  await expect(
    page.getByText(
      "The parcel may support a small infill project after utility and zoning confirmation.",
    ),
  ).toBeVisible();
  expect(
    state.aiAnalyses.find((analysis) => analysis.id === "analysis-v1")
      .is_selected,
  ).toBe(true);
  expect(aiCalls(state, "retry")).toHaveLength(1);
});

test("changed parcel inputs keep the selected analysis historical and block approval", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiAnalyses: [
      {
        id: "analysis-v1",
        version: 1,
        status: "completed",
        is_selected: true,
        input_is_current: false,
      },
      {
        id: "analysis-v2",
        version: 2,
        status: "failed",
        is_selected: false,
        source_analysis: "analysis-v1",
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByText("INPUTS CHANGED").first()).toBeVisible();
  await expect(
    page.getByRole("alert").filter({
      hasText: "Parcel inputs changed after this analysis",
    }),
  ).toContainText("cannot be submitted for approval");
  await expect(page.getByText(/HISTORICAL ANALYSIS/)).toBeVisible();
  await expect(
    page.getByText(
      "The failed rerun did not replace the selected valid analysis.",
    ),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", {
      name: "Approve Feasibility & Due Diligence",
    }),
  ).toHaveCount(0);
  expect(browserErrors).toEqual([]);
});

test("Team Members can start and cancel AI work but cannot approve it", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "team_member",
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByRole("button", { name: "Start AI analysis" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Start AI analysis" }).click();
  await expect(
    page.getByRole("button", { name: "Cancel analysis" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Cancel analysis" }).click();
  await expect(
    page.getByLabel("Latest AI analysis version 1"),
  ).toContainText("Cancelled");
  await expect(
    page.getByRole("button", { name: "Approve Feasibility & Due Diligence" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Reject Feasibility & Due Diligence" }),
  ).toHaveCount(0);
  expect(aiCalls(state, "cancel")).toHaveLength(1);
});

test("Viewers can inspect AI history and results but cannot mutate them", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiAnalyses: [
      {
        id: "viewer-valid",
        version: 1,
        status: "completed",
        is_selected: true,
      },
      {
        id: "viewer-failed",
        version: 2,
        status: "failed",
        is_selected: false,
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByRole("heading", {
      name: "Validated feasibility analysis",
    }),
  ).toBeVisible();
  await expect(page.getByText(AI_NOTICE).first()).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Start AI analysis" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Retry analysis" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Cancel analysis" }),
  ).toHaveCount(0);
  expect(
    state.calls.filter((call) => call.method !== "GET"),
  ).toHaveLength(0);
});

test("running AI work survives a browser refresh and resumes polling", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiAnalyses: [
      {
        id: "persistent-analysis",
        version: 1,
        status: "running",
        is_selected: false,
        job: { status: "running", progress: 36, attempts: 1 },
      },
    ],
    aiPollPlans: {
      "persistent-analysis": [
        {
          status: "running",
          job: { status: "running", progress: 52, attempts: 1 },
        },
        {
          status: "validating",
          job: { status: "running", progress: 89, attempts: 1 },
        },
        {
          status: "completed",
          is_selected: true,
          result: makeAiResult(),
          job: {
            status: "completed",
            progress: 100,
            completed_at: LATER,
          },
          completed_at: LATER,
        },
      ],
    },
  });
  await openOnlyOpportunity(page);
  await expect(
    page.getByLabel("Latest AI analysis version 1"),
  ).toContainText("Running");

  await reloadOnlyOpportunity(page);
  await expect(page.getByTestId("ai-analysis-stage")).toBeVisible();
  await expect(
    page.getByRole("heading", {
      name: "Validated feasibility analysis",
    }),
  ).toBeVisible({ timeout: 5000 });
  expect(
    aiCalls(state).filter(
      (call) =>
        call.method === "POST" &&
        call.path === "/api/ai-analyses/",
    ),
  ).toHaveLength(0);
  expect(
    aiCalls(state).filter(
      (call) =>
        call.method === "GET" &&
        call.path === "/api/ai-analyses/",
    ).length,
  ).toBeGreaterThanOrEqual(2);
});

test("AI analysis controls and structured results fit mobile and tablet layouts", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      { current_stage: 2, approval_states: { 2: "editing" } },
    ],
    aiAnalyses: [
      {
        id: "responsive-analysis",
        status: "completed",
        is_selected: true,
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByRole("heading", {
      name: "Validated feasibility analysis",
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Approve Feasibility & Due Diligence",
    }),
  ).toBeVisible();
  let dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );

  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(page.getByText("Utility capacity may constrain yield.")).toBeVisible();
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("supported document upload becomes clean, downloads privately, and survives refresh and logout", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 1 }],
    documentPollPlans: {
      "document-group-1-v1": [
        {
          scan_status: "scanning",
          scan_status_label: "Scanning",
          scan_job: {
            status: "running",
            status_label: "Running",
            progress: 55,
          },
        },
        {
          scan_status: "clean",
          scan_status_label: "Clean",
          scan_job: {
            status: "completed",
            status_label: "Completed",
            progress: 100,
            completed_at: LATER,
          },
          scan_completed_at: LATER,
          released_at: LATER,
        },
      ],
    },
  });
  await openOnlyOpportunity(page);
  await openDocuments(page);

  await page.getByLabel("Choose document to upload").setInputFiles({
    name: "Feasibility packet.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("%PDF-1.7\nBuildSight test document"),
  });
  await page.getByRole("button", { name: "Upload and scan" }).click();

  await expect(
    page.getByRole("heading", { name: "Feasibility packet.pdf" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Download clean file" }),
  ).toBeVisible({ timeout: 6000 });
  await expect(
    page.getByText(
      "The configured server scanner recorded this version as clean.",
    ),
  ).toBeVisible();

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page
      .getByRole("button", { name: "Download clean file" })
      .click(),
  ]);
  expect(download.suggestedFilename()).toBe("Feasibility packet.pdf");

  const uploadCall = documentCalls(state).find(
    (call) =>
      call.method === "POST" && call.path === "/api/documents/",
  );
  expect(uploadCall?.multipartFilename).toBe("Feasibility packet.pdf");
  expect(uploadCall?.multipartOpportunity).toBe("opportunity-one");
  expect(uploadCall?.multipartStageRecord).toBe("stage-1");
  expect(documentCalls(state, "download")).toHaveLength(1);

  await page.getByRole("button", { name: "Close documents" }).click();
  await reloadOnlyOpportunity(page);
  await openDocuments(page);
  await expect(
    page.getByRole("heading", { name: "Feasibility packet.pdf" }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Close documents" }).click();
  await page
    .getByRole("button", { name: "All opportunities" })
    .click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to your workspace" }),
  ).toBeVisible();
  await page.getByLabel("Work email").fill(USERS.owner.email);
  await page.getByLabel("Password").fill("local-test-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Open" }).click();
  await openDocuments(page);
  await expect(
    page.getByRole("heading", { name: "Feasibility packet.pdf" }),
  ).toBeVisible();
  expect(state.documents).toHaveLength(1);
  expect(browserErrors).toEqual([]);
});

test("pending, scanning, infected, and failed documents remain blocked from download", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [{ current_stage: 3 }],
    documents: [
      {
        id: "pending-document",
        document_group_id: "pending-group",
        original_filename: "Pending title.pdf",
        scan_status: "pending",
      },
      {
        id: "scanning-document",
        document_group_id: "scanning-group",
        original_filename: "Scanning survey.pdf",
        scan_status: "scanning",
      },
      {
        id: "infected-document",
        document_group_id: "infected-group",
        original_filename: "Unsafe attachment.pdf",
        scan_status: "infected",
      },
      {
        id: "failed-document",
        document_group_id: "failed-group",
        original_filename: "Unverified workbook.xlsx",
        extension: "xlsx",
        scan_status: "failed",
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openDocuments(page);

  await expect(page.getByText("Scan queued")).toBeVisible();
  await expect(
    page.getByText("Scanning in the background"),
  ).toBeVisible();
  await expect(
    page.getByText("Malware detected · download blocked"),
  ).toBeVisible();
  await expect(
    page.getByText("Scan failed safely · download blocked"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Download clean file" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Archive" }),
  ).toHaveCount(4);
  expect(browserErrors).toEqual([]);
});

test("document replacement creates immutable history and archive needs confirmation", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 4 }],
    documents: [
      {
        id: "diligence-group-v1",
        document_group_id: "diligence-group",
        original_filename: "Diligence packet.pdf",
        scan_status: "clean",
      },
    ],
    nextDocumentReplace: {
      scan_status: "clean",
      scan_status_label: "Clean",
      reported_content_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      detected_content_type:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    },
  });
  await openOnlyOpportunity(page);
  await openDocuments(page);

  await page.getByLabel("Replace Diligence packet.pdf").setInputFiles({
    name: "Diligence packet revised.docx",
    mimeType:
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: Buffer.from("PK\u0003\u0004BuildSight DOCX fixture"),
  });
  await expect(
    page.getByRole("heading", {
      name: "Diligence packet revised.docx",
    }),
  ).toBeVisible();
  await expect(
    page.locator(".document-card-title > span"),
  ).toHaveText("CURRENT · VERSION 2");
  await page.getByText("Version history").click();
  await expect(page.getByText("2 saved")).toBeVisible();
  await expect(
    page.getByText("Version 1 · Diligence packet.pdf"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Download clean version 1 of Diligence packet.pdf",
    }),
  ).toBeVisible();

  const replaceCall = documentCalls(state, "replace")[0];
  expect(replaceCall?.multipartFilename).toBe(
    "Diligence packet revised.docx",
  );
  expect(replaceCall?.multipartOpportunity).toBe("");
  expect(replaceCall?.multipartStageRecord).toBe("");
  expect(state.documents).toHaveLength(2);
  expect(state.documents.find((item) => item.version === 1)?.is_current)
    .toBe(false);

  await page.getByRole("button", { name: "Archive" }).click();
  await expect(
    page.getByText("Archive this document lineage?"),
  ).toBeVisible();
  expect(documentCalls(state, "archive")).toHaveLength(0);
  await page.getByRole("button", { name: "Confirm archive" }).click();
  await expect(
    page.getByText(
      "This document lineage is archived. Its immutable version history remains visible, and clean versions remain available through protected download.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Replace" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Archive" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Download clean file" }),
  ).toBeVisible();
  expect(documentCalls(state, "archive")).toHaveLength(1);
  expect(
    state.documents
      .filter((item) => item.document_group_id === "diligence-group")
      .every((item) => item.is_archived),
  ).toBe(true);
  expect(browserErrors).toEqual([]);
});

test("Viewer document access is read-only and clean-only", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [{ current_stage: 2 }],
    documents: [
      {
        id: "viewer-clean",
        document_group_id: "viewer-clean-group",
        original_filename: "Approved survey.png",
        extension: "png",
        scan_status: "clean",
      },
      {
        id: "viewer-infected",
        document_group_id: "viewer-infected-group",
        original_filename: "Blocked image.jpg",
        extension: "jpg",
        scan_status: "infected",
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openDocuments(page);

  await expect(
    page.getByLabel("Choose document to upload"),
  ).toHaveCount(0);
  await expect(
    page.getByLabel("Replace Approved survey.png"),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Archive" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Download clean file" }),
  ).toHaveCount(1);
  await expect(
    page.getByText("Malware detected · download blocked"),
  ).toBeVisible();
  expect(
    documentCalls(state).filter((call) => call.method !== "GET"),
  ).toHaveLength(0);
  expect(browserErrors).toEqual([]);
});

test("document controls remain usable on mobile and tablet without overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [{ current_stage: 5 }],
    documents: [
      {
        id: "responsive-current",
        document_group_id: "responsive-group",
        version: 2,
        replaces: "responsive-history",
        is_current: true,
        original_filename: "Current construction schedule.xlsx",
        extension: "xlsx",
        scan_status: "clean",
      },
      {
        id: "responsive-history",
        document_group_id: "responsive-group",
        version: 1,
        is_current: false,
        is_archived: false,
        original_filename: "Original construction schedule.xlsx",
        extension: "xlsx",
        scan_status: "clean",
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openDocuments(page);

  await expect(
    page.getByRole("button", { name: "Download clean file" }),
  ).toBeVisible();
  let dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );

  await page.getByText("Version history").click();
  await expect(
    page.getByText("Original construction schedule.xlsx"),
  ).toBeVisible();
  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(
    page.getByRole("button", {
      name: "Download clean version 1 of Original construction schedule.xlsx",
    }),
  ).toBeVisible();
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("rent scenario starts blank and displays only server-calculated results", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "editing" } },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("financial-stage")).toBeVisible();
  await expect(page.getByTestId("approval-panel")).toHaveCount(0);
  await expect(
    page.getByText("Projected assumptions—not guaranteed results"),
  ).toBeVisible();
  const formulaNote = page
    .getByRole("note")
    .filter({ hasText: "Paid Beta formula v1" });
  await expect(formulaNote).toContainText(
    "soft costs from total hard construction cost only: units × hard cost per unit",
  );
  await expect(formulaNote).toContainText(
    "Rental operating expenses apply to effective gross income",
  );
  await expect(formulaNote).toContainText(
    "Rental projected profit is stabilized value minus total project cost",
  );
  await expect(formulaNote).toContainText(
    "rental margin uses stabilized value, while for-sale margin uses net sell-out",
  );
  await expect(formulaNote).toContainText(
    "Return on cost is projected profit divided by total project cost",
  );
  await page.getByRole("button", { name: "New scenario" }).click();

  await expect(
    page.getByRole("heading", { name: "Create a financial scenario" }),
  ).toBeFocused();
  await expect(page.getByLabel("Scenario name")).toHaveValue("");
  await expect(page.getByLabel("Strategy")).toHaveValue("");
  await expect(page.getByLabel("Land cost")).toHaveValue("");
  await page.getByLabel("Scenario name").fill("Rental base case");
  await page.getByLabel("Strategy").selectOption("rent");
  await expect(page.getByLabel("Monthly rent per unit")).toHaveValue("");
  await expect(page.getByLabel("Number of units")).toHaveAttribute(
    "min",
    "1",
  );
  await expect(page.getByLabel("Number of units")).toHaveAttribute(
    "max",
    "100000",
  );
  await expect(page.getByLabel("Land cost")).toHaveAttribute("min", "0");
  await expect(page.getByLabel("Land cost")).toHaveAttribute(
    "max",
    "10000000000",
  );
  await expect(page.getByLabel("Monthly rent per unit")).toHaveAttribute(
    "max",
    "10000000000",
  );
  await expect(page.getByLabel("Vacancy rate")).toHaveAttribute(
    "min",
    "0",
  );
  await expect(page.getByLabel("Vacancy rate")).toHaveAttribute(
    "max",
    "100",
  );
  await expect(page.getByLabel("Interest rate")).toHaveAttribute("min", "0");
  await expect(page.getByLabel("Interest rate")).toHaveAttribute(
    "max",
    "50",
  );
  await expect(page.getByLabel("Cap rate")).toHaveAttribute("min", "0.0001");
  await expect(page.getByLabel("Cap rate")).toHaveAttribute("max", "50");
  await expect(page.getByLabel("Amortization months")).toHaveAttribute(
    "min",
    "1",
  );
  await expect(page.getByLabel("Amortization months")).toHaveAttribute(
    "max",
    "600",
  );
  await fillRentFinancialInputs(page);
  await page
    .getByRole("button", { name: "Save and calculate on server" })
    .click();

  const card = page.getByTestId("scenario-scenario-1");
  await expect(card).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New scenario" }),
  ).toBeFocused();
  await expect(card.getByText("$5,500,000.00")).toBeVisible();
  await expect(card.getByText("$399,000.00")).toBeVisible();
  await expect(card.getByText("1.3865")).toBeVisible();
  await expect(card.getByText("31.08%")).toBeVisible();
  const createCall = financialCalls(state).find(
    (call) =>
      call.method === "POST" &&
      call.path === "/api/financial-scenarios/",
  );
  expect(createCall.body).toMatchObject({
    opportunity: "opportunity-one",
    name: "Rental base case",
    strategy: "rent",
    land_cost: RENT_INPUTS.land_cost,
    number_of_units: String(RENT_INPUTS.number_of_units),
    amortization_months: String(RENT_INPUTS.amortization_months),
  });
  expect(createCall.body).not.toHaveProperty("sale_price_per_unit");

  await card
    .getByRole("button", { name: "Edit Rental base case" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Edit Rental base case" }),
  ).toBeFocused();
  await page.getByLabel("Scenario name").fill("Rental revised case");
  await page.getByLabel("Land cost").fill("510000.00");
  await page
    .getByRole("button", { name: "Save and calculate on server" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Rental revised case" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Edit Rental revised case" }),
  ).toBeFocused();
  const updateCall = financialCalls(state).find(
    (call) => call.method === "PATCH",
  );
  expect(updateCall.body).toMatchObject({
    name: "Rental revised case",
    land_cost: "510000.00",
  });
  expect(updateCall.body).not.toHaveProperty("opportunity");

  await card
    .getByRole("button", { name: "Duplicate Rental revised case" })
    .click();
  const duplicatedCard = page.getByTestId("scenario-scenario-2");
  await expect(duplicatedCard).toBeVisible();
  await expect(
    duplicatedCard.getByRole("heading", {
      name: "Rental revised case copy",
    }),
  ).toBeVisible();
  await expect(duplicatedCard.getByText("Version 1")).toBeVisible();
  await expect(
    duplicatedCard.locator(".scenario-badge", { hasText: "PROJECTED" }),
  ).toBeVisible();
  await expect(
    duplicatedCard.locator(".scenario-badge", { hasText: "SELECTED" }),
  ).toHaveCount(0);
  expect(financialCalls(state, "duplicate")).toHaveLength(1);
  expect(state.financialScenarios[0].lineage_id).not.toBe(
    state.financialScenarios[1].lineage_id,
  );
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("for-sale scenario collects only applicable assumptions and renders server outputs", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "editing" } },
    ],
  });
  await openOnlyOpportunity(page);
  await page.getByRole("button", { name: "New scenario" }).click();
  await page.getByLabel("Scenario name").fill("For-sale base case");
  await page.getByLabel("Strategy").selectOption("sell");
  await expect(page.getByLabel("Sale price per unit")).toHaveValue("");
  await expect(page.getByLabel("Sale price per unit")).toHaveAttribute(
    "max",
    "10000000000",
  );
  await expect(page.getByLabel("Monthly rent per unit")).toHaveCount(0);
  await fillCommonFinancialInputs(page, SELL_INPUTS);
  await page
    .getByLabel("Sale price per unit")
    .fill(SELL_INPUTS.sale_price_per_unit);
  await page
    .getByLabel("Selling-cost percentage")
    .fill(SELL_INPUTS.selling_cost_percentage);
  await page
    .getByRole("button", { name: "Save and calculate on server" })
    .click();

  const card = page.getByTestId("scenario-scenario-1");
  await expect(card.getByText("$7,000,000.00")).toBeVisible();
  await expect(card.getByText("$6,650,000.00")).toBeVisible();
  await expect(card.getByText("$1,690,000.00")).toBeVisible();
  const createCall = financialCalls(state).find(
    (call) =>
      call.method === "POST" &&
      call.path === "/api/financial-scenarios/",
  );
  expect(createCall.body).toMatchObject({
    strategy: "sell",
    sale_price_per_unit: SELL_INPUTS.sale_price_per_unit,
    selling_cost_percentage: SELL_INPUTS.selling_cost_percentage,
  });
  expect(createCall.body).not.toHaveProperty("monthly_rent_per_unit");
  await expectNoBrokenValues(page);
});

test("rent and for-sale scenarios retain distinct projected selected and approved labels in comparison", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "approved" } },
    ],
    financialScenarios: [
      { id: "rent-projection", strategy: "rent", status: "draft" },
      {
        id: "sell-approved",
        strategy: "sell",
        status: "approved",
        is_selected: true,
      },
    ],
  });
  await openOnlyOpportunity(page);

  const rentCard = page.getByTestId("scenario-rent-projection");
  const sellCard = page.getByTestId("scenario-sell-approved");
  await expect(
    page.getByRole("article", { name: "Rental base case" }),
  ).toBeVisible();
  await expect(
    page.getByRole("article", { name: "For-sale base case" }),
  ).toBeVisible();
  await expect(
    rentCard.locator(".scenario-badge", { hasText: "PROJECTED" }),
  ).toBeVisible();
  await expect(
    sellCard.locator(".scenario-badge", { hasText: "APPROVED" }),
  ).toBeVisible();
  await expect(
    sellCard.locator(".scenario-badge", { hasText: "SELECTED" }),
  ).toBeVisible();
  await expect(rentCard.getByText("$7,980,000.00")).toBeVisible();
  await expect(sellCard.getByText("$6,650,000.00")).toBeVisible();

  await rentCard
    .getByRole("button", {
      name: "Add Rental base case to comparison",
    })
    .click();
  await sellCard
    .getByRole("button", {
      name: "Add For-sale base case to comparison",
    })
    .click();
  const comparison = page.getByRole("region", {
    name: "Scenario comparison",
  });
  await expect(comparison).toBeVisible();
  await expect(comparison.getByRole("row", { name: /DSCR/ })).toContainText(
    "1.3865",
  );
  await expect(comparison.getByRole("row", { name: /DSCR/ })).toContainText(
    "N/A",
  );
  await expect(
    comparison.getByRole("row", { name: /Net sell-out/ }),
  ).toContainText("$6,650,000.00");
  await page
    .getByRole("button", {
      name: "Continue to Horizontal Development",
    })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText(
    "Horizontal Development",
  );
  expect(advanceCalls(state)).toHaveLength(1);
  expect(advanceCalls(state)[0].body.from_stage).toBe(5);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("selecting a zero-debt projection stales finance approval and renders DSCR as N/A", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "approved" } },
    ],
    financialScenarios: [
      {
        id: "approved-sale",
        strategy: "sell",
        status: "approved",
        is_selected: true,
      },
      {
        id: "zero-debt-rent",
        strategy: "rent",
        status: "draft",
        is_selected: false,
        inputs: { loan_amount: "0.00" },
        outputs: {
          annual_debt_service: "0.00",
          dscr: null,
          ltv: "0.0000",
          ltc: "0.0000",
        },
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(
    page.getByRole("button", {
      name: "Continue to Horizontal Development",
    }),
  ).toBeVisible();
  const zeroDebtCard = page.getByTestId("scenario-zero-debt-rent");
  await expect(
    zeroDebtCard.locator(".scenario-output", { hasText: "DSCR" }),
  ).toContainText("N/A");
  await zeroDebtCard
    .getByRole("button", { name: "Select Rental base case" })
    .click();

  await expect(
    zeroDebtCard.locator(".scenario-badge", { hasText: "SELECTED" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Capital Stack & Financing approval gate" }),
  ).toContainText("Submission stale");
  await expect(
    page.getByRole("button", {
      name: "Continue to Horizontal Development",
    }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: /6\. Horizontal Development/ }),
  ).toBeDisabled();
  expect(advanceCalls(state)).toHaveLength(0);
  await expectNoBrokenValues(page);
});

test("owner rejects then directly approves and revises without editing an approved scenario", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "requested" } },
    ],
    financialScenarios: [
      {
        id: "finance-review",
        status: "submitted",
        is_selected: true,
        submitted_by_email: USERS.team_member.email,
      },
    ],
  });
  await openOnlyOpportunity(page);

  const card = page.getByTestId("scenario-finance-review");
  await expect(card.getByText("Submitted for approval")).toBeVisible();
  await card
    .getByRole("button", {
      name: "Reject Rental base case scenario",
    })
    .click();
  let dialog = page.getByRole("dialog", {
    name: "Reject Rental base case financial scenario",
  });
  const rejectConfirm = dialog.getByRole("button", {
    name: "Confirm rejection",
  });
  await expect(rejectConfirm).toBeDisabled();
  await dialog
    .getByLabel("Rejection comment")
    .fill("Use the revised lender assumptions.");
  await rejectConfirm.click();

  await expect(card.getByText("Changes requested")).toBeVisible();
  await expect(
    card.getByText("Use the revised lender assumptions."),
  ).toBeVisible();
  await card
    .getByRole("button", {
      name: "Approve Rental base case scenario",
    })
    .click();
  dialog = page.getByRole("dialog", {
    name: "Approve Rental base case financial scenario",
  });
  const approveConfirm = dialog.getByRole("button", {
    name: "Confirm approval",
  });
  await expect(approveConfirm).toBeDisabled();
  await dialog
    .getByRole("checkbox", {
      name: "I reviewed this snapshot and authorize this decision.",
    })
    .check();
  await dialog
    .getByLabel(/decision comment/i)
    .fill("Approved as the selected finance case.");
  await approveConfirm.click();

  await expect(card.getByText("Approved", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Continue to Horizontal Development",
    }),
  ).toBeVisible();
  await expect(
    card.getByRole("button", { name: "Edit Rental base case" }),
  ).toHaveCount(0);
  await card
    .getByRole("button", { name: "Revise Rental base case" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Edit Rental base case" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Back to scenarios" }).click();
  await expect(page.locator(".scenario-card")).toHaveCount(2);
  await expect(page.getByText("Version 2")).toBeVisible();

  expect(financialCalls(state, "reject")).toHaveLength(1);
  expect(financialCalls(state, "submit")).toHaveLength(0);
  expect(financialCalls(state, "approve")[0].body).toMatchObject({
    comment: "Approved as the selected finance case.",
    confirm_self_approval: true,
  });
  expect(financialCalls(state, "revise")).toHaveLength(1);
  expect(
    financialCalls(state).filter((call) => call.method === "PATCH"),
  ).toHaveLength(0);
});

test("revising an approved scenario after financing completion reopens Stage 5 and relocks downstream stages", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [
      {
        current_stage: 8,
        approval_states: { 5: "approved" },
      },
    ],
    financialScenarios: [
      {
        id: "completed-finance",
        status: "approved",
        is_selected: true,
        submitted_by_email: USERS.owner.email,
        created_by_email: USERS.owner.email,
      },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.locator(".topbar-title")).toHaveText(
    "Sell, Lease, or Operate",
  );
  await page
    .getByRole("button", { name: /^5\. Capital Stack & Financing/ })
    .click();
  await expect(
    page.getByText(
      "Revising an approved scenario reopens Capital Stack & Financing, marks the prior finance approval stale, and relocks Stages 6–9 until a new scenario is selected and approved.",
    ),
  ).toBeVisible();

  const approvedCard = page.getByTestId("scenario-completed-finance");
  await approvedCard
    .getByRole("button", { name: "Revise Rental base case" })
    .click();

  await expect(
    page.getByRole("heading", { name: "Edit Rental base case" }),
  ).toBeVisible();
  expect(state.opportunities[0].current_stage).toBe(5);
  expect(state.opportunities[0].stages[4]).toMatchObject({
    status: "current",
    approval_state: "stale",
  });
  for (const stage of state.opportunities[0].stages.slice(5)) {
    expect(stage.status).toBe("locked");
  }
  expect(state.financialScenarios[0]).toMatchObject({
    id: "completed-finance",
    status: "approved",
    is_selected: false,
  });
  expect(state.financialScenarios[1]).toMatchObject({
    version: 2,
    revised_from: "completed-finance",
    status: "draft",
    is_selected: false,
  });
  await expect(
    page.getByRole("button", { name: /^6\. Horizontal Development/ }),
  ).toBeDisabled();

  await page.getByLabel("Land cost").fill("525000.00");
  await page
    .getByRole("button", { name: "Save and calculate on server" })
    .click();

  const revisedCard = page.getByTestId("scenario-scenario-2");
  await expect(revisedCard.getByText("Version 2")).toBeVisible();
  await expect(
    page.locator(".scenario-badge.selected-badge"),
  ).toHaveCount(0);
  await expect(
    page.getByRole("region", { name: "Capital Stack & Financing approval gate" }),
  ).toContainText("Submission stale");
  await expect(
    page.getByRole("button", {
      name: "Continue to Horizontal Development",
    }),
  ).toHaveCount(0);

  await revisedCard
    .getByRole("button", { name: "Select Rental base case" })
    .click();
  await revisedCard
    .getByRole("button", {
      name: "Approve Rental base case scenario",
    })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Rental base case financial scenario",
  });
  await dialog
    .getByRole("checkbox", {
      name: "I reviewed this snapshot and authorize this decision.",
    })
    .check();
  await dialog.getByRole("button", { name: "Confirm approval" }).click();

  await expect(
    page.getByRole("button", {
      name: "Continue to Horizontal Development",
    }),
  ).toBeVisible();
  await page
    .getByRole("button", {
      name: "Continue to Horizontal Development",
    })
    .click();
  await expect(page.locator(".topbar-title")).toHaveText(
    "Horizontal Development",
  );
  expect(state.financialScenarios).toHaveLength(2);
  expect(financialCalls(state, "revise")).toHaveLength(1);
  expect(advanceCalls(state).at(-1)?.body.from_stage).toBe(5);
  expect(browserErrors).toEqual([]);
});

test("financial decision conflict closes the dialog refreshes state and preserves the message", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "requested" } },
    ],
    financialScenarios: [
      {
        id: "conflict-review",
        status: "submitted",
        is_selected: true,
        submitted_by_email: USERS.team_member.email,
      },
    ],
  });
  await openOnlyOpportunity(page);
  const card = page.getByTestId("scenario-conflict-review");
  await card
    .getByRole("button", {
      name: "Approve Rental base case scenario",
    })
    .click();
  const dialog = page.getByRole("dialog", {
    name: "Approve Rental base case financial scenario",
  });
  await expect(dialog).toBeVisible();

  await page.route(
    "**/api/financial-scenarios/conflict-review/approve/",
    async (route) => {
      const scenario = state.financialScenarios[0];
      scenario.status = "approved";
      scenario.status_label = "Approved";
      scenario.decided_by_email = USERS.owner.email;
      scenario.decided_at = LATER;
      const stage = state.opportunities[0].stages[4];
      stage.approval_state = "approved";
      stage.approval = approvalSummary("approved", {
        requested_by_email: USERS.team_member.email,
        decided_by_email: USERS.owner.email,
      });
      await fulfillJson(
        route,
        {
          detail:
            "This scenario was already decided in another session. Review the refreshed state.",
        },
        409,
      );
    },
    { times: 1 },
  );

  await dialog
    .getByRole("button", { name: "Confirm approval" })
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(card.getByText("Approved", { exact: true })).toBeVisible();
  await expect(
    page.getByText(
      "This scenario was already decided in another session. Review the refreshed state.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Continue to Horizontal Development",
    }),
  ).toBeVisible();
});

test("team member can select and submit a scenario but cannot decide it", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "team_member",
    financialActionDelayMs: 400,
    opportunities: [
      { current_stage: 5, approval_states: { 5: "editing" } },
    ],
    financialScenarios: [
      { id: "team-scenario", status: "draft", is_selected: false },
    ],
  });
  await openOnlyOpportunity(page);

  const card = page.getByTestId("scenario-team-scenario");
  const selectButton = card.getByRole("button", {
    name: "Select Rental base case",
  });
  await selectButton.click();
  await expect(
    card.getByRole("button", { name: "Edit Rental base case" }),
  ).toBeDisabled();
  await expect(
    card.getByRole("button", { name: "Duplicate Rental base case" }),
  ).toBeDisabled();
  await expect(page.getByRole("button", { name: "New scenario" })).toBeDisabled();
  await expect(
    card.getByRole("button", {
      name: "Add Rental base case to comparison",
    }),
  ).toBeEnabled();
  await selectButton.click({ force: true });
  await expect(
    card.locator(".scenario-badge", { hasText: "SELECTED" }),
  ).toBeVisible();
  expect(financialCalls(state, "select")).toHaveLength(1);
  await card
    .getByRole("button", {
      name: "Submit Rental base case for approval",
    })
    .click();
  await expect(card.getByText("Submitted for approval")).toBeVisible();
  await expect(
    card.getByRole("button", {
      name: "Approve Rental base case scenario",
    }),
  ).toHaveCount(0);
  await expect(
    card.getByRole("button", {
      name: "Reject Rental base case scenario",
    }),
  ).toHaveCount(0);
  expect(financialCalls(state, "select")).toHaveLength(1);
  expect(financialCalls(state, "submit")).toHaveLength(1);
  expect(financialCalls(state, "approve")).toHaveLength(0);
});

test("viewer can compare financial scenarios but all scenario mutations remain hidden", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [
      { current_stage: 5, approval_states: { 5: "approved" } },
    ],
    financialScenarios: [
      {
        id: "viewer-rent",
        status: "approved",
        is_selected: true,
      },
      { id: "viewer-sell", strategy: "sell", status: "draft" },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByRole("button", { name: "New scenario" })).toHaveCount(
    0,
  );
  await expect(
    page.locator(".scenario-card-actions button:not(.comparison-toggle)"),
  ).toHaveCount(0);
  await page
    .getByTestId("scenario-viewer-rent")
    .getByRole("button", {
      name: "Add Rental base case to comparison",
    })
    .click();
  await page
    .getByTestId("scenario-viewer-sell")
    .getByRole("button", {
      name: "Add For-sale base case to comparison",
    })
    .click();
  await expect(
    page.getByRole("heading", { name: "Scenario comparison" }),
  ).toBeVisible();
  expect(state.calls.filter((call) => call.method !== "GET")).toHaveLength(0);
});

test("financial scenario controls remain usable on mobile without horizontal overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [
      { current_stage: 5, approval_states: { 5: "editing" } },
    ],
    financialScenarios: [
      { id: "mobile-rent", status: "draft", is_selected: true },
    ],
  });
  await openOnlyOpportunity(page);

  await expect(page.getByTestId("scenario-mobile-rent")).toBeVisible();
  await page
    .getByTestId("scenario-mobile-rent")
    .getByRole("button", {
      name: "Add Rental base case to comparison",
    })
    .click();
  await expect(
    page.getByRole("heading", { name: "Scenario comparison" }),
  ).toBeVisible();
  let dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );

  await page.setViewportSize({ width: 768, height: 1024 });
  await expect(page.getByTestId("scenario-mobile-rent")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Scenario comparison" }),
  ).toBeVisible();
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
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
    .getByRole("button", { name: "Approve Feasibility & Due Diligence" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Approve Feasibility & Due Diligence" }),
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

test("owner creates, edits, completes, reopens, and reloads a persistent task", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 3 }],
  });
  await openOnlyOpportunity(page);
  await openCollaboration(page);

  await expect(
    page.getByText("There are no open tasks for this opportunity."),
  ).toBeVisible();
  await page.getByRole("button", { name: "New task" }).click();
  await page.getByLabel("Task title").fill("Coordinate boundary survey");
  await page
    .getByLabel("Description")
    .fill("Confirm the legal description before acquisition approval.");
  await page.getByLabel("Priority").selectOption("high");
  await page.getByLabel("Assignee").selectOption("membership-team");
  await page.getByLabel("Workflow stage").selectOption("stage-3");
  await page
    .getByRole("dialog", { name: "Collaboration" })
    .getByLabel(/^DUE DATE ·/i)
    .fill("2026-08-15T09:30");
  await page.getByRole("button", { name: "Create task" }).click();

  let card = page.getByTestId("task-task-1");
  await expect(card).toBeVisible();
  await expect(card.getByText("Coordinate boundary survey")).toBeVisible();
  await expect(card.getByText("Taylor Analyst")).toBeVisible();
  await expect(card.getByText("Stage 3 · Site Control & Acquisition")).toBeVisible();
  expect(state.tasks[0]).toMatchObject({
    opportunity: "opportunity-one",
    stage_record: "stage-3",
    assignee: "membership-team",
    priority: "high",
    due_at: "2026-08-15T13:30:00.000Z",
  });

  await card
    .getByRole("button", { name: "Edit Coordinate boundary survey" })
    .click();
  await page
    .getByLabel("Task title")
    .fill("Coordinate final boundary survey");
  await page
    .getByRole("combobox", { name: "STATUS", exact: true })
    .selectOption("in_progress");
  await page
    .getByRole("combobox", { name: "PRIORITY", exact: true })
    .selectOption("urgent");
  await page.getByRole("button", { name: "Save task" }).click();

  card = page.getByTestId("task-task-1");
  await expect(card.getByText("Coordinate final boundary survey")).toBeVisible();
  await expect(card.getByText("In Progress")).toBeVisible();
  await expect(card.getByText("Urgent")).toBeVisible();
  await card.getByRole("button", { name: "Complete" }).click();
  await expect(card).toHaveCount(0);

  await page
    .getByRole("group", { name: "Filter tasks" })
    .getByRole("button", { name: "All" })
    .click();
  card = page.getByTestId("task-task-1");
  await expect(card.getByText("Completed")).toBeVisible();
  await card.getByRole("button", { name: "Reopen" }).click();
  await expect(card.getByText("Open", { exact: true })).toBeVisible();

  await page
    .getByRole("button", { name: "Close collaboration" })
    .click();
  await reloadOnlyOpportunity(page);
  await openCollaboration(page);
  card = page.getByTestId("task-task-1");
  await expect(card.getByText("Coordinate final boundary survey")).toBeVisible();
  await expect(card.getByText("Open", { exact: true })).toBeVisible();
  expect(
    state.calls.filter(
      (call) =>
        call.method === "POST" && call.path === "/api/tasks/",
    ),
  ).toHaveLength(1);
  expect(
    state.calls.filter(
      (call) =>
        call.method === "PATCH" &&
        call.path === "/api/tasks/task-1/",
    ),
  ).toHaveLength(3);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("task filters distinguish upcoming, overdue, completed, and assigned work", async ({
  page,
}) => {
  await installApiMock(page, {
    role: "team_member",
    opportunities: [{ current_stage: 5 }],
    tasks: [
      {
        id: "future-task",
        title: "Upcoming utility meeting",
        assignee: "membership-team",
        due_at: "2035-08-15T16:00:00Z",
        is_overdue: false,
      },
      {
        id: "late-task",
        title: "Overdue title commitment",
        assignee: "membership-owner",
        due_at: "2020-08-15T16:00:00Z",
        is_overdue: true,
      },
      {
        id: "finished-task",
        title: "Completed survey order",
        status: "completed",
        due_at: "2026-07-20T16:00:00Z",
        is_overdue: false,
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openCollaboration(page);

  const filters = page.getByRole("group", { name: "Filter tasks" });
  await filters.getByRole("button", { name: "Upcoming" }).click();
  await expect(page.getByTestId("task-future-task")).toBeVisible();
  await expect(page.getByTestId("task-late-task")).toHaveCount(0);
  await expect(page.getByTestId("task-finished-task")).toHaveCount(0);

  await filters.getByRole("button", { name: "Overdue" }).click();
  await expect(page.getByTestId("task-late-task")).toBeVisible();
  await expect(page.getByText("Overdue", { exact: true })).toBeVisible();
  await expect(page.getByTestId("task-future-task")).toHaveCount(0);

  await filters.getByRole("button", { name: "Mine" }).click();
  await expect(page.getByTestId("task-future-task")).toBeVisible();
  await expect(page.getByTestId("task-late-task")).toHaveCount(0);

  await filters.getByRole("button", { name: "All" }).click();
  await expect(page.locator(".task-card")).toHaveCount(3);
  await expect(page.getByTestId("task-finished-task")).toContainText(
    "Completed",
  );
});

test("opportunity and task discussions persist and only authors can edit comments", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 3 }],
    tasks: [
      {
        id: "discussion-task",
        title: "Resolve title exception",
      },
    ],
    comments: [
      {
        id: "owner-comment",
        body: "Owner diligence note.",
        author: USERS.owner.id,
      },
      {
        id: "team-comment",
        body: "Analyst diligence note.",
        author: USERS.team_member.id,
      },
      {
        id: "task-comment",
        task: "discussion-task",
        body: "The title company is reviewing the exception.",
        author: USERS.team_member.id,
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openCollaboration(page);

  await page.getByRole("tab", { name: /Discussion/ }).click();
  await expect(page.getByText("Owner diligence note.")).toBeVisible();
  await expect(page.getByText("Analyst diligence note.")).toBeVisible();
  await expect(
    page.getByText("The title company is reviewing the exception."),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", {
      name: "Edit comment by Avery Owner",
    }),
  ).toHaveCount(1);
  await expect(
    page.getByRole("button", {
      name: "Edit comment by Taylor Analyst",
    }),
  ).toHaveCount(0);

  await page
    .getByRole("button", { name: "Edit comment by Avery Owner" })
    .click();
  await page
    .getByLabel("Edit comment")
    .fill("Owner diligence note updated.");
  await page.getByRole("button", { name: "Save edit" }).click();
  await expect(page.getByText("Owner diligence note updated.")).toBeVisible();
  await expect(page.getByText("Edited", { exact: false })).toBeVisible();

  await page
    .getByRole("textbox", { name: "Comment", exact: true })
    .fill("Acquisition review is scheduled.");
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(
    page.getByText("Acquisition review is scheduled."),
  ).toBeVisible();

  await page.getByRole("tab", { name: /Tasks/ }).click();
  await page
    .getByTestId("task-discussion-task")
    .getByRole("button", { name: "Discussion" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Resolve title exception" }),
  ).toBeVisible();
  await expect(
    page.getByText("The title company is reviewing the exception."),
  ).toBeVisible();
  await expect(page.getByText("Owner diligence note updated.")).toHaveCount(0);
  await page
    .getByRole("textbox", { name: "Comment", exact: true })
    .fill("Exception cleared for closing.");
  await page.getByRole("button", { name: "Post comment" }).click();
  await expect(page.getByText("Exception cleared for closing.")).toBeVisible();

  expect(
    state.calls.filter(
      (call) =>
        call.method === "PATCH" &&
        call.path === "/api/comments/owner-comment/",
    ),
  ).toHaveLength(1);
  expect(
    state.calls.filter(
      (call) =>
        call.method === "POST" && call.path === "/api/comments/",
    ),
  ).toHaveLength(2);
  expect(state.comments).toEqual(
    expect.arrayContaining([
      expect.objectContaining({
        id: "owner-comment",
        body: "Owner diligence note updated.",
        is_edited: true,
      }),
      expect.objectContaining({
        task: "discussion-task",
        body: "Exception cleared for closing.",
      }),
    ]),
  );
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("Viewer collaboration is read-only while personal notifications can be marked read", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [{ current_stage: 3 }],
    tasks: [
      {
        id: "viewer-task",
        title: "Review utility report",
        assignee: "membership-viewer",
      },
    ],
    comments: [
      {
        id: "viewer-thread-comment",
        task: "viewer-task",
        body: "The utility report is ready for review.",
        author: USERS.team_member.id,
      },
    ],
    notifications: [
      {
        id: "viewer-notification",
        title: "Review assigned",
        message: "A utility report needs your review.",
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openCollaboration(page);

  const card = page.getByTestId("task-viewer-task");
  await expect(card).toBeVisible();
  await expect(page.getByRole("button", { name: "New task" })).toHaveCount(0);
  await expect(
    card.getByRole("button", { name: "Edit Review utility report" }),
  ).toHaveCount(0);
  await expect(card.getByRole("button", { name: "Complete" })).toHaveCount(0);
  await card.getByRole("button", { name: "Discussion" }).click();
  await expect(
    page.getByText("The utility report is ready for review."),
  ).toBeVisible();
  await expect(
    page.getByRole("textbox", { name: "Comment", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Post comment" }),
  ).toHaveCount(0);

  await page
    .getByRole("button", { name: "Close collaboration" })
    .click();
  const notificationTrigger = page.getByRole("button", {
    name: "Notifications, 1 unread",
  });
  await expect(notificationTrigger).toBeVisible();
  await notificationTrigger.click();
  await page
    .getByRole("button", { name: "Mark Review assigned as read" })
    .click();
  await expect(
    page.getByRole("button", {
      name: "Notifications",
      exact: true,
    }),
  ).toBeVisible();

  const nonReadMutations = state.calls.filter(
    (call) =>
      call.method !== "GET" &&
      call.path !==
        "/api/notifications/viewer-notification/read/",
  );
  expect(nonReadMutations).toHaveLength(0);
});

test("notification unread state survives refresh and mark-all-read clears the badge", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 2 }],
    notifications: [
      {
        id: "notification-assignment",
        title: "Task assigned",
        message: "A due-diligence task was assigned to you.",
      },
      {
        id: "notification-mention",
        notification_type: "comment_mention",
        title: "Mentioned in discussion",
        message: "A teammate mentioned you in an opportunity comment.",
      },
      {
        id: "notification-read",
        title: "Analysis complete",
        notification_type: "ai_completion",
        is_read: true,
      },
    ],
  });
  await openOnlyOpportunity(page);

  let trigger = page.getByRole("button", {
    name: "Notifications, 2 unread",
  });
  await expect(trigger).toBeVisible();
  await trigger.focus();
  await page.keyboard.press("Enter");
  const panel = page.getByRole("dialog", { name: "Notifications" });
  const closeNotifications = panel.getByRole("button", {
    name: "Close notifications",
  });
  await expect(closeNotifications).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(
    panel.getByRole("button", { name: "Mark all read" }),
  ).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(
    panel.getByRole("button", {
      name: "Mark Mentioned in discussion as read",
    }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(
    panel.getByRole("button", { name: "Mark all read" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(closeNotifications).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(closeNotifications).toBeFocused();
  await expect(panel.getByText("Task assigned", { exact: true })).toBeVisible();
  await expect(
    panel.getByText("Mentioned in discussion", { exact: true }),
  ).toBeVisible();
  await panel
    .getByRole("button", { name: "Mark Task assigned as read" })
    .click();
  await expect(closeNotifications).toBeFocused();
  trigger = page.getByRole("button", {
    name: "Notifications, 1 unread",
  });
  await expect(trigger).toBeVisible();
  await panel.getByRole("button", { name: "Mark all read" }).click();
  await expect(closeNotifications).toBeFocused();
  await expect(
    page.getByRole("button", {
      name: "Notifications",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    panel.getByRole("button", { name: /Mark .* as read/ }),
  ).toHaveCount(0);

  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", {
      name: "Notifications",
      exact: true,
    }),
  ).toBeFocused();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Saved opportunities" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Notifications",
      exact: true,
    }),
  ).toBeVisible();
  expect(state.notifications.every((notification) => notification.is_read)).toBe(
    true,
  );
  expect(
    state.calls.filter(
      (call) =>
        call.path ===
        "/api/notifications/notification-assignment/read/",
    ),
  ).toHaveLength(1);
  expect(
    state.calls.filter(
      (call) =>
        call.path === "/api/notifications/mark-all-read/",
    ),
  ).toHaveLength(1);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("collaboration drawer and notifications fit mobile and tablet layouts", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [{ current_stage: 6 }],
    tasks: [
      {
        id: "mobile-collaboration-task",
        title: "Confirm construction draw inspection schedule",
        description:
          "Coordinate the lender, inspector, superintendent, and finance team before the next draw.",
        priority: "urgent",
        due_at: "2035-08-15T16:00:00Z",
      },
    ],
    notifications: [
      {
        id: "mobile-notification",
        title: "Construction task assigned",
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openCollaboration(page);
  await expect(
    page.getByTestId("task-mobile-collaboration-task"),
  ).toBeVisible();

  let dimensions = await page.evaluate(() => {
    const drawer = document.querySelector(".collaboration-drawer");
    const bounds = drawer?.getBoundingClientRect();
    return {
      viewport: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      left: bounds?.left ?? -1,
      right: bounds?.right ?? window.innerWidth + 1,
    };
  });
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  expect(dimensions.left).toBeGreaterThanOrEqual(0);
  expect(dimensions.right).toBeLessThanOrEqual(dimensions.viewport + 1);

  await page
    .getByRole("button", { name: "Close collaboration" })
    .click();
  await page
    .getByRole("button", { name: "Notifications, 1 unread" })
    .click();
  await expect(
    page.getByRole("dialog", { name: "Notifications" }),
  ).toBeVisible();
  dimensions = await page.evaluate(() => {
    const panel = document.querySelector(".notification-popover");
    const bounds = panel?.getBoundingClientRect();
    return {
      viewport: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      left: bounds?.left ?? -1,
      right: bounds?.right ?? window.innerWidth + 1,
    };
  });
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  expect(dimensions.left).toBeGreaterThanOrEqual(0);
  expect(dimensions.right).toBeLessThanOrEqual(dimensions.viewport + 1);

  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 768, height: 1024 });
  await openCollaboration(page);
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("filtered opportunity CSV freezes the committed URL query, polls, approves, downloads, and persists", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [
      {
        id: "river-export",
        name: "River Export Parcel",
        current_stage: 4,
        selected_strategy: "rent",
        approval_state: "requested",
        owner: "membership-owner",
        assigned_members: ["membership-team"],
        created_at: "2026-07-15T12:00:00Z",
        target_date: "2027-03-15",
        parcel: { state: "SC", county: "York" },
      },
    ],
    exportPollPlans: {
      "export-1": [
        {
          status: "running",
          status_label: "Running",
          job: { status: "running", progress: 48, attempts: 1 },
        },
        {
          status: "completed",
          status_label: "Completed",
          size_bytes: 4096,
          completed_at: LATER,
          expires_at: "2026-08-26T21:00:00Z",
          job: { status: "completed", progress: 100, attempts: 1 },
        },
      ],
    },
  });

  await page.goto(
    "/?q=River&stage=4&status=active&strategy=rent&state=SC&county=York&owner=membership-owner&assigned=membership-team&approval_state=requested&created_from=2026-07-01&created_to=2026-07-31&target_from=2027-01-01&target_to=2027-12-31&archive_state=all&ordering=-asking_price&page=2",
  );
  await expect(page.getByText("River Export Parcel")).toBeVisible();
  await openDashboardExports(page);
  await expect(
    page.getByText(/1 matching opportunity across every result page/i),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Create opportunity CSV" })
    .click();

  await expect
    .poll(
      () =>
        exportCalls(state).some(
          (call) =>
            call.method === "POST" && call.path === "/api/exports/",
        ),
    )
    .toBe(true);
  const createdCall = exportCalls(state).find(
    (call) =>
      call.method === "POST" && call.path === "/api/exports/",
  );
  expect(createdCall?.body.export_type).toBe("opportunity_csv");
  expect(createdCall?.body.opportunity).toBeUndefined();
  expect(createdCall?.body.filters).toEqual({
    q: "River",
    stage: "4",
    status: "active",
    strategy: "rent",
    state: "SC",
    county: "York",
    owner: "membership-owner",
    assigned: "membership-team",
    approval_state: "requested",
    created_from: "2026-07-01",
    created_to: "2026-07-31",
    target_from: "2027-01-01",
    target_to: "2027-12-31",
    archive_state: "all",
    ordering: "-asking_price",
  });
  expect(createdCall?.body.filters.page).toBeUndefined();

  const card = page.getByTestId("export-export-1");
  await expect(
    card.getByRole("button", { name: "Download CSV" }),
  ).toBeVisible({ timeout: 6000 });
  await expect(card).toContainText("Owner approval is still required");
  await card
    .getByRole("button", { name: "Approve for Viewers" })
    .click();
  await expect(card).toContainText("Approved for Viewer access");

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    card.getByRole("button", { name: "Download CSV" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("opportunity-csv.csv");
  expect(exportCalls(state, "approve")).toHaveLength(1);
  expect(exportCalls(state, "download")).toHaveLength(1);

  await page
    .getByRole("button", { name: "Close reports and exports" })
    .click();
  await page.reload();
  await openDashboardExports(page);
  await expect(page.getByTestId("export-export-1")).toContainText(
    "Approved for Viewer access",
  );
  expect(
    exportCalls(state).filter(
      (call) =>
        call.method === "POST" && call.path === "/api/exports/",
    ),
  ).toHaveLength(1);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("all five opportunity PDF report types use the saved opportunity scope", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 6 }],
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);

  const reportTypes = [
    ["opportunity_summary", "Opportunity summary"],
    ["ai_analysis", "AI analysis"],
    ["acquisition_summary", "Acquisition summary"],
    ["approved_financial_scenario", "Approved financial scenario"],
    ["project_status", "Project status"],
  ];
  for (const [value, label] of reportTypes) {
    state.nextExportCreate = {
      status: "completed",
      status_label: "Completed",
      completed_at: LATER,
      expires_at: "2026-08-26T21:00:00Z",
      size_bytes: 8192,
      job: { status: "completed", progress: 100, attempts: 1 },
    };
    await page.getByLabel("Report type").selectOption(value);
    await page
      .getByRole("button", { name: `Create ${label} PDF` })
      .click();
    await expect
      .poll(
        () =>
          exportCalls(state).filter(
            (call) =>
              call.method === "POST" &&
              call.path === "/api/exports/",
          ).length,
      )
      .toBe(reportTypes.findIndex((item) => item[0] === value) + 1);
  }

  const createBodies = exportCalls(state)
    .filter(
      (call) =>
        call.method === "POST" && call.path === "/api/exports/",
    )
    .map((call) => call.body);
  expect(createBodies.map((body) => body.export_type)).toEqual(
    reportTypes.map(([value]) => value),
  );
  expect(createBodies.every((body) => body.opportunity === "opportunity-one"))
    .toBe(true);
  expect(createBodies.every((body) => body.filters === undefined)).toBe(true);
  await expect(
    page.getByRole("button", { name: "Approve for Viewers" }),
  ).toHaveCount(5);
});

test("a lost create response reuses the same idempotency key and export", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ name: "Duplicate-safe Parcel" }],
    abortNextExportCreateAfterCommit: true,
  });
  await page.goto("/");
  await openDashboardExports(page);
  await page
    .getByRole("button", { name: "Create opportunity CSV" })
    .click();
  await expect(
    page.getByText(
      "BuildSight could not reach the server. Check your connection and try again.",
    ),
  ).toBeVisible();
  expect(state.exports).toHaveLength(1);

  await page
    .getByRole("button", { name: "Create opportunity CSV" })
    .click();
  await expect(
    page.getByText(
      "The server reused the existing idempotent export request; no duplicate record was created.",
    ),
  ).toBeVisible();
  await expect(
    page.getByTestId("export-export-1"),
  ).toHaveCount(1);
  expect(state.exports).toHaveLength(1);
  const creates = exportCalls(state).filter(
      (call) =>
        call.method === "POST" && call.path === "/api/exports/",
    );
  expect(creates).toHaveLength(2);
  expect(creates[0].body.idempotency_key).toBe(
    creates[1].body.idempotency_key,
  );
});

test("a lost retry response reuses the same key and linked retry", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ name: "Duplicate-safe Retry Parcel" }],
    exports: [
      {
        id: "retry-source-export",
        export_type: "opportunity_csv",
        status: "failed",
      },
    ],
    abortNextExportRetryAfterCommit: true,
  });
  await page.goto("/");
  await openDashboardExports(page);
  const source = page.getByTestId("export-retry-source-export");
  await source.getByRole("button", { name: "Retry" }).click();
  await expect(
    page.getByText(
      "BuildSight could not reach the server. Check your connection and try again.",
    ),
  ).toBeVisible();
  expect(state.exports).toHaveLength(2);

  await source.getByRole("button", { name: "Retry" }).click();
  await expect(
    page.getByText(
      "The server reused the existing idempotent export request; no duplicate record was created.",
    ),
  ).toBeVisible();
  expect(state.exports).toHaveLength(2);
  const retries = exportCalls(state).filter(
    (call) =>
      call.method === "POST" &&
      call.path === "/api/exports/retry-source-export/retry/",
  );
  expect(retries).toHaveLength(2);
  expect(retries[0].body.idempotency_key).toBe(
    retries[1].body.idempotency_key,
  );
});

test("Viewer receives only approved unexpired exports and can only download them", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    role: "viewer",
    opportunities: [{ current_stage: 4 }],
    exports: [
      {
        id: "viewer-approved-report",
        export_type: "approved_financial_scenario",
        opportunity: "opportunity-one",
        opportunity_name: "Watson Street Assemblage",
        status: "completed",
        is_approved: true,
        approved_at: LATER,
        filename: "approved-financial-scenario.pdf",
      },
      {
        id: "viewer-unapproved-report",
        export_type: "project_status",
        opportunity: "opportunity-one",
        status: "completed",
        is_approved: false,
        approved_at: null,
      },
      {
        id: "viewer-expired-report",
        export_type: "opportunity_summary",
        opportunity: "opportunity-one",
        status: "expired",
        is_approved: true,
        is_expired: true,
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);

  await expect(
    page.getByTestId("export-viewer-approved-report"),
  ).toBeVisible();
  await expect(
    page.getByTestId("export-viewer-unapproved-report"),
  ).toHaveCount(0);
  await expect(
    page.getByTestId("export-viewer-expired-report"),
  ).toHaveCount(0);
  await expect(page.getByLabel("Report type")).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: /Create .* PDF/ }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Approve for Viewers" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Retry export" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Cancel export" }),
  ).toHaveCount(0);

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download PDF" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe(
    "approved-financial-scenario.pdf",
  );
  expect(
    state.calls.filter((call) => call.method !== "GET"),
  ).toHaveLength(0);
  expect(browserErrors).toEqual([]);
});

test("Team Member can create and download but cannot approve completed exports", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    role: "team_member",
    opportunities: [{ current_stage: 3 }],
    exports: [
      {
        id: "team-report",
        export_type: "acquisition_summary",
        opportunity: "opportunity-one",
        status: "completed",
        is_approved: false,
        approved_at: null,
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);
  await expect(page.getByLabel("Report type")).toBeVisible();
  await expect(
    page.getByRole("button", {
      name: "Create Opportunity summary PDF",
    }),
  ).toBeVisible();
  await expect(
    page.getByTestId("export-team-report").getByRole("button", {
      name: "Download PDF",
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Approve for Viewers" }),
  ).toHaveCount(0);
  expect(exportCalls(state, "approve")).toHaveLength(0);
});

test("failed, cancelled, expired, and running export controls preserve history safely", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 7 }],
    exports: [
      {
        id: "failed-report",
        export_type: "project_status",
        opportunity: "opportunity-one",
        status: "failed",
        safe_error_code: "pdf_renderer_unavailable",
        safe_error_message: "The PDF renderer is temporarily unavailable.",
      },
      {
        id: "cancelled-report",
        export_type: "opportunity_summary",
        opportunity: "opportunity-one",
        status: "cancelled",
      },
      {
        id: "expired-report",
        export_type: "ai_analysis",
        opportunity: "opportunity-one",
        status: "expired",
        is_expired: true,
        is_approved: true,
      },
      {
        id: "running-report",
        export_type: "acquisition_summary",
        opportunity: "opportunity-one",
        status: "running",
        job: { status: "running", progress: 62, attempts: 2 },
      },
    ],
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);

  const failed = page.getByTestId("export-failed-report");
  await expect(failed).toContainText("The PDF renderer is temporarily unavailable.");
  await expect(failed).toContainText("pdf_renderer_unavailable");
  await expect(page.getByTestId("export-cancelled-report")).toContainText(
    "Generation was cancelled safely",
  );
  await expect(page.getByTestId("export-expired-report")).toContainText(
    "Private download expired",
  );
  await expect(
    page
      .getByTestId("export-running-report")
      .getByRole("progressbar", {
        name: "Acquisition Summary generation progress",
      }),
  ).toHaveAttribute("aria-valuenow", "62");

  state.nextExportRetry = {
    status: "completed",
    status_label: "Completed",
    completed_at: LATER,
    expires_at: "2026-08-26T21:00:00Z",
    size_bytes: 12345,
    job: { status: "completed", progress: 100, attempts: 1 },
  };
  await failed.getByRole("button", { name: "Retry export" }).click();
  await expect(page.getByTestId("export-export-5")).toContainText(
    "Private file ready",
  );
  await expect(page.getByTestId("export-export-5")).toContainText(
    "Retry of failed-r",
  );
  await page
    .getByTestId("export-running-report")
    .getByRole("button", { name: "Cancel export" })
    .click();
  await expect(page.getByTestId("export-running-report")).toContainText(
    "Generation was cancelled safely",
  );
  await expect(
    page.getByTestId("export-expired-report").getByRole("button", {
      name: /Download/,
    }),
  ).toHaveCount(0);
  expect(exportCalls(state, "retry")).toHaveLength(1);
  expect(exportCalls(state, "cancel")).toHaveLength(1);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});

test("running export survives refresh and resumes polling without a duplicate creation", async ({
  page,
}) => {
  const state = await installApiMock(page, {
    opportunities: [{ current_stage: 5 }],
    exports: [
      {
        id: "persistent-report",
        export_type: "project_status",
        opportunity: "opportunity-one",
        status: "running",
        job: { status: "running", progress: 35, attempts: 1 },
      },
    ],
    exportPollPlans: {
      "persistent-report": [
        {
          status: "running",
          job: { status: "running", progress: 70, attempts: 1 },
        },
        {
          status: "completed",
          completed_at: LATER,
          expires_at: "2026-08-26T21:00:00Z",
          size_bytes: 5000,
          job: { status: "completed", progress: 100, attempts: 1 },
        },
      ],
    },
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);
  await expect(page.getByTestId("export-persistent-report")).toContainText(
    "Running",
  );
  await page.reload();
  await page.getByRole("button", { name: "Open" }).click();
  await openOpportunityReports(page);
  await expect(
    page
      .getByTestId("export-persistent-report")
      .getByRole("button", { name: "Download PDF" }),
  ).toBeVisible({ timeout: 6000 });
  expect(
    exportCalls(state).filter(
      (call) =>
        call.method === "POST" && call.path === "/api/exports/",
    ),
  ).toHaveLength(0);
});

test("export polling pauses on a terminal read error and recovers on request", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [{ current_stage: 5 }],
    exports: [
      {
        id: "poll-recovery-report",
        export_type: "project_status",
        opportunity: "opportunity-one",
        status: "running",
        job: { status: "running", progress: 45, attempts: 1 },
      },
    ],
    exportPollPlans: {
      "poll-recovery-report": [
        {
          error_status: 404,
          detail: "The export status is no longer available.",
        },
        {
          status: "completed",
          completed_at: LATER,
          expires_at: "2026-08-26T21:00:00Z",
          size_bytes: 6400,
          job: { status: "completed", progress: 100, attempts: 1 },
        },
      ],
    },
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);

  await expect(
    page.getByText("The export status is no longer available."),
  ).toBeVisible({ timeout: 5000 });
  const refresh = page.getByRole("button", {
    name: "Refresh export status",
  });
  await expect(refresh).toBeVisible();
  await refresh.click();

  await expect(
    page
      .getByTestId("export-poll-recovery-report")
      .getByRole("button", { name: "Download PDF" }),
  ).toBeVisible({ timeout: 5000 });
  await expect(
    page.getByText("The export status is no longer available."),
  ).toHaveCount(0);
  expect(
    browserErrors.filter(
      (message) => !message.includes("404 (Not Found)"),
    ),
  ).toEqual([]);
});

test("one failed export poll does not pause another active export", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [{ current_stage: 5 }],
    exports: [
      {
        id: "poll-isolated-failure",
        export_type: "project_status",
        opportunity: "opportunity-one",
        status: "running",
        job: { status: "running", progress: 25, attempts: 1 },
      },
      {
        id: "poll-isolated-success",
        export_type: "opportunity_summary",
        opportunity: "opportunity-one",
        status: "running",
        job: { status: "running", progress: 60, attempts: 1 },
      },
    ],
    exportPollPlans: {
      "poll-isolated-failure": [
        {
          error_status: 404,
          detail: "One export status is no longer available.",
        },
      ],
      "poll-isolated-success": [
        {
          status: "completed",
          completed_at: LATER,
          expires_at: "2026-08-26T21:00:00Z",
          size_bytes: 7200,
          job: { status: "completed", progress: 100, attempts: 1 },
        },
      ],
    },
  });
  await openOnlyOpportunity(page);
  await openOpportunityReports(page);

  await expect(
    page.getByText("One export status is no longer available."),
  ).toBeVisible({ timeout: 5000 });
  await expect(
    page
      .getByTestId("export-poll-isolated-success")
      .getByRole("button", { name: "Download PDF" }),
  ).toBeVisible({ timeout: 5000 });
  await expect(
    page
      .getByTestId("export-poll-isolated-failure")
      .getByText("Running"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Refresh export status" }),
  ).toBeVisible();
  expect(
    browserErrors.filter(
      (message) => !message.includes("404 (Not Found)"),
    ),
  ).toEqual([]);
});

test("export list, creation, and private-download failures remain safely retryable", async ({
  page,
}) => {
  const browserErrors = watchBrowserErrors(page);
  const state = await installApiMock(page, {
    opportunities: [{ name: "Export Recovery Parcel" }],
    exportListErrorStatus: 503,
  });
  await page.goto("/");
  await openDashboardExports(page);
  await expect(
    page.getByRole("heading", { name: "Exports could not be loaded" }),
  ).toBeVisible();

  state.exportListErrorStatus = 0;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(
    page.getByRole("heading", { name: "No exports saved yet" }),
  ).toBeVisible();

  state.exportCreateErrorStatus = 503;
  await page
    .getByRole("button", { name: "Create opportunity CSV" })
    .click();
  await expect(
    page.getByText("The export request could not be created."),
  ).toBeVisible();
  state.exportCreateErrorStatus = 0;
  state.nextExportCreate = {
    status: "completed",
    completed_at: LATER,
    expires_at: "2026-08-26T21:00:00Z",
    size_bytes: 900,
  };
  await page
    .getByRole("button", { name: "Create opportunity CSV" })
    .click();
  await expect(
    page.getByRole("button", { name: "Download CSV" }),
  ).toBeVisible();

  state.exportDownloadErrorStatus = 503;
  await page.getByRole("button", { name: "Download CSV" }).click();
  await expect(
    page.getByText("The private export is temporarily unavailable."),
  ).toBeVisible();
  expect(
    browserErrors.filter(
      (message) => !message.includes("503 (Service Unavailable)"),
    ),
  ).toEqual([]);
});

test("reports and exports remain focus-safe and responsive on mobile and tablet", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const browserErrors = watchBrowserErrors(page);
  await installApiMock(page, {
    opportunities: [{ current_stage: 4 }],
  });
  await page.goto("/");
  const dashboardTrigger = page.getByRole("button", {
    name: "Reports & exports",
  });
  await dashboardTrigger.focus();
  await page.keyboard.press("Enter");
  const close = page.getByRole("button", {
    name: "Close reports and exports",
  });
  await expect(close).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(
    page.getByRole("button", { name: "Create opportunity CSV" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(close).toBeFocused();

  let dimensions = await page.evaluate(() => {
    const drawer = document.querySelector(".report-drawer");
    const bounds = drawer?.getBoundingClientRect();
    return {
      viewport: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      left: bounds?.left ?? -1,
      right: bounds?.right ?? window.innerWidth + 1,
    };
  });
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  expect(dimensions.left).toBeGreaterThanOrEqual(0);
  expect(dimensions.right).toBeLessThanOrEqual(dimensions.viewport + 1);
  await page.keyboard.press("Escape");
  await expect(dashboardTrigger).toBeFocused();

  await page.getByRole("button", { name: "Open" }).click();
  dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  await openOpportunityReports(page);
  await expect(close).toBeFocused();
  await expect(page.getByLabel("Report type")).toBeVisible();

  await page.setViewportSize({ width: 768, height: 1024 });
  dimensions = await page.evaluate(() => {
    const drawer = document.querySelector(".report-drawer");
    const bounds = drawer?.getBoundingClientRect();
    return {
      viewport: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      left: bounds?.left ?? -1,
      right: bounds?.right ?? window.innerWidth + 1,
    };
  });
  expect(dimensions.documentWidth).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  );
  expect(dimensions.left).toBeGreaterThanOrEqual(0);
  expect(dimensions.right).toBeLessThanOrEqual(dimensions.viewport + 1);
  await expectNoBrokenValues(page);
  expect(browserErrors).toEqual([]);
});
