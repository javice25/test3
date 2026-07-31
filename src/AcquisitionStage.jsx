import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronRight,
  CircleDot,
  FileText,
  Handshake,
  ListTodo,
  Loader2,
  MessageSquare,
  Send,
  ShieldCheck,
  X,
} from "lucide-react";

import {
  acquisitionGateAction,
  createAcquisition,
  fieldErrors,
  listAcquisitions,
  setAcquisitionPreclosingPolicy,
  updateAcquisition,
  updateAcquisitionChecklist,
  updateAcquisitionContact,
} from "./api.js";

const STATUSES = [
  ["evaluating", "Evaluating"],
  ["loi_drafted", "LOI drafted"],
  ["offer_submitted", "Offer submitted"],
  ["negotiating", "Negotiating"],
  ["under_contract", "Under contract"],
  ["due_diligence", "Due diligence"],
  ["closing_scheduled", "Closing scheduled"],
  ["acquired", "Acquired"],
  ["terminated", "Terminated"],
];

const MONEY_FIELDS = [
  ["initial_offer_amount", "Initial offer amount"],
  ["accepted_purchase_price", "Accepted purchase price"],
  ["earnest_money_deposit", "Earnest-money deposit"],
  ["option_extension_fees", "Option or extension fees"],
];

const DATE_FIELDS = [
  ["loi_date", "LOI date"],
  ["contract_execution_date", "Contract execution date"],
  ["earnest_money_due_date", "Earnest-money due date"],
  ["due_diligence_deadline", "Due-diligence deadline"],
  ["financing_deadline", "Financing deadline"],
  ["entitlement_deadline", "Entitlement deadline"],
  ["scheduled_closing_date", "Scheduled closing date"],
  ["actual_closing_date", "Actual closing date"],
];

const CONTACT_ROLES = [
  ["seller", "Seller"],
  ["listing_broker", "Listing broker"],
  ["buyer_broker", "Buyer broker"],
  ["title_escrow", "Title or escrow company"],
  ["attorney", "Attorney"],
  ["lender", "Lender"],
];

const CHECKLIST_STATUSES = [
  ["not_started", "Not started"],
  ["in_progress", "In progress"],
  ["complete", "Complete"],
  ["waived", "Waived"],
];

const GATE_COPY = {
  offer: {
    title: "Approve offer",
    copy: "Authorizes the current offer amount and contingencies before submission.",
  },
  purchase_agreement: {
    title: "Approve executed purchase agreement",
    copy: "Records owner review of price, deposits, contingencies, and contract deadlines.",
  },
  closing: {
    title: "Approve closing",
    copy: "Requires an approved agreement, a closing date, and every diligence item completed or waived.",
  },
  termination: {
    title: "Terminate acquisition",
    copy: "Records the business reason and owner decision to end this transaction.",
  },
};

const STATE_LABELS = {
  editing: "Editing",
  requested: "Approval requested",
  approved: "Approved",
  rejected: "Changes requested",
  stale: "Submission stale",
};

function ownerRole(role) {
  return ["owner", "organization_owner"].includes(
    String(role || "").trim().toLowerCase(),
  );
}

function formatDate(value) {
  if (!value) return "Not recorded";
  const parsed = new Date(`${String(value).slice(0, 10)}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(parsed);
}

function formatDateTime(value) {
  if (!value) return "";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return String(value);
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(parsed);
}

function formValues(acquisition) {
  const values = {
    status: acquisition?.status || "evaluating",
    financing_contingency: Boolean(acquisition?.financing_contingency),
    inspection_contingency: Boolean(acquisition?.inspection_contingency),
    entitlement_contingency: Boolean(acquisition?.entitlement_contingency),
    notes: acquisition?.notes || "",
    special_terms: acquisition?.special_terms || "",
  };
  MONEY_FIELDS.forEach(([field]) => {
    values[field] = acquisition?.[field] ?? "";
  });
  DATE_FIELDS.forEach(([field]) => {
    values[field] = acquisition?.[field] ?? "";
  });
  return values;
}

function ErrorMessage({ message }) {
  return message ? (
    <div className="form-error" role="alert">
      <AlertTriangle size={16} />
      <span>{message}</span>
    </div>
  ) : null;
}

function FieldMessage({ message }) {
  return message ? <small className="field-error">{message}</small> : null;
}

export default function AcquisitionStage({
  opportunity,
  role,
  user,
  readOnly,
  isCurrent,
  workflowComplete,
  workflowBusy,
  workflowError,
  onAdvance,
  onWorkflowRefresh,
  onOpenDocuments,
  onOpenCollaboration,
}) {
  const [acquisition, setAcquisition] = useState(null);
  const [values, setValues] = useState(() => formValues(null));
  const [contactDrafts, setContactDrafts] = useState({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});
  const [gateDialog, setGateDialog] = useState(null);

  const canCreate = isCurrent && !readOnly && !workflowComplete;
  const editable = Boolean(
    acquisition?.allowed_actions?.includes("edit") &&
      isCurrent &&
      !readOnly,
  );
  const owner = ownerRole(role);

  const applyAcquisition = (payload) => {
    setAcquisition(payload);
    setValues(formValues(payload));
    setContactDrafts(
      Object.fromEntries(
        CONTACT_ROLES.map(([contactRole]) => {
          const existing = payload?.contacts?.find(
            (contact) => contact.role === contactRole,
          );
          return [
            contactRole,
            {
              name: existing?.name || "",
              company: existing?.company || "",
              email: existing?.email || "",
              phone: existing?.phone || "",
              notes: existing?.notes || "",
            },
          ];
        }),
      ),
    );
    return payload;
  };

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError("");
      try {
        const response = await listAcquisitions(opportunity.id);
        const existing = Array.isArray(response)
          ? response[0]
          : response?.results?.[0];
        const payload =
          existing ||
          (canCreate ? await createAcquisition(opportunity.id) : null);
        if (cancelled) return;
        if (payload) {
          applyAcquisition(payload);
          if (!existing) await onWorkflowRefresh();
        } else {
          setAcquisition(null);
        }
      } catch (requestError) {
        if (!cancelled) setError(requestError.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    return () => {
      cancelled = true;
    };
    // The acquisition identity changes only with its opportunity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opportunity.id]);

  const updateValue = (field) => (event) => {
    const next =
      event.target.type === "checkbox"
        ? event.target.checked
        : event.target.value;
    setValues((current) => ({ ...current, [field]: next }));
    setErrors((current) => ({ ...current, [field]: "" }));
  };

  const saveWorkspace = async (event) => {
    event.preventDefault();
    if (!editable || !acquisition) return;
    setBusy("workspace");
    setError("");
    setErrors({});
    const payload = {
      ...values,
      ...Object.fromEntries(
        MONEY_FIELDS.map(([field]) => [
          field,
          values[field] === "" ? null : values[field],
        ]),
      ),
      ...Object.fromEntries(
        DATE_FIELDS.map(([field]) => [field, values[field] || null]),
      ),
    };
    try {
      applyAcquisition(await updateAcquisition(acquisition.id, payload));
      await onWorkflowRefresh();
    } catch (requestError) {
      setError(requestError.message);
      setErrors(fieldErrors(requestError));
    } finally {
      setBusy("");
    }
  };

  const updateContactDraft = (contactRole, field, value) => {
    setContactDrafts((current) => ({
      ...current,
      [contactRole]: {
        ...(current[contactRole] || {}),
        [field]: value,
      },
    }));
  };

  const saveContact = async (contactRole) => {
    if (!editable || !acquisition) return;
    setBusy(`contact:${contactRole}`);
    setError("");
    try {
      applyAcquisition(
        await updateAcquisitionContact(
          acquisition.id,
          contactRole,
          contactDrafts[contactRole] || {},
        ),
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy("");
    }
  };

  const updateChecklist = async (item, nextStatus, nextNotes = item.notes) => {
    if (!editable || !acquisition) return;
    setBusy(`checklist:${item.item_type}`);
    setError("");
    try {
      applyAcquisition(
        await updateAcquisitionChecklist(
          acquisition.id,
          item.item_type,
          { status: nextStatus, notes: nextNotes || "" },
        ),
      );
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy("");
    }
  };

  const updateChecklistNote = (itemType, note) => {
    setAcquisition((current) => ({
      ...current,
      checklist: current.checklist.map((item) =>
        item.item_type === itemType ? { ...item, notes: note } : item,
      ),
    }));
  };

  const saveChecklistNote = (itemType) => {
    const item = acquisition?.checklist?.find(
      (candidate) => candidate.item_type === itemType,
    );
    if (item) updateChecklist(item, item.status, item.notes);
  };

  const performGateAction = async ({
    comment = "",
    confirmSelfApproval = false,
  }) => {
    if (!gateDialog || !acquisition) return;
    const { gate, mode } = gateDialog;
    setBusy(`gate:${gate}:${mode}`);
    setError("");
    try {
      applyAcquisition(
        await acquisitionGateAction(acquisition.id, gate, mode, {
          comment,
          confirm_self_approval: confirmSelfApproval,
        }),
      );
      setGateDialog(null);
      await onWorkflowRefresh();
    } catch (requestError) {
      setError(requestError.message);
      if (requestError.status === 409) setGateDialog(null);
    } finally {
      setBusy("");
    }
  };

  const togglePreclosingPolicy = async () => {
    if (!owner || !acquisition) return;
    setBusy("policy");
    setError("");
    try {
      applyAcquisition(
        await setAcquisitionPreclosingPolicy(
          acquisition.id,
          !acquisition.preclosing_finance_policy?.enabled,
        ),
      );
      await onWorkflowRefresh();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy("");
    }
  };

  if (loading) {
    return (
      <div className="stage-page acquisition-page">
        <div className="loading-block" role="status">
          <Loader2 className="spinner" size={20} />
          Loading acquisition workspace
        </div>
      </div>
    );
  }

  if (!acquisition) {
    return (
      <div className="stage-page acquisition-page">
        <section className="acquisition-empty">
          <Handshake size={30} />
          <div className="card-eyebrow mono">STAGE 3 · LAND CONTROL</div>
          <h1 className="disp">No acquisition record was created</h1>
          <p>
            This historical stage contains no deal terms, diligence decisions,
            or closing record. BuildSight will not infer them.
          </p>
          <ErrorMessage message={error} />
        </section>
      </div>
    );
  }

  const connected = acquisition.connected_records || {};
  const canAdvance = acquisition.allowed_actions?.includes("advance");
  const terminal = ["acquired", "terminated"].includes(acquisition.status);

  return (
    <div className="stage-page acquisition-page">
      <section className="acquisition-hero">
        <div>
          <div className="card-eyebrow mono">STAGE 3 · LAND CONTROL</div>
          <h1 className="disp">Acquisition command center</h1>
          <p>
            Track commercial terms, contract deadlines, diligence evidence,
            decision gates, and the final close or termination in one
            organization-owned record.
          </p>
        </div>
        <div className="acquisition-status-card">
          <span className="mono">TRANSACTION STATUS</span>
          <strong>{acquisition.status_label}</strong>
          <small>
            Updated {formatDateTime(acquisition.updated_at) || "recently"}
          </small>
        </div>
      </section>

      {acquisition.critical_deadlines?.some(
        (deadline) => deadline.is_overdue,
      ) && (
        <div className="acquisition-deadline-alert" role="alert">
          <AlertTriangle size={18} />
          <div>
            <strong>Acquisition deadline overdue</strong>
            <span>
              {acquisition.critical_deadlines
                .filter((deadline) => deadline.is_overdue)
                .map(
                  (deadline) =>
                    `${deadline.label} (${formatDate(deadline.date)})`,
                )
                .join(" · ")}
            </span>
          </div>
        </div>
      )}

      <form className="acquisition-workspace-form" onSubmit={saveWorkspace}>
        <section className="acquisition-section">
          <SectionHeading
            eyebrow="TRANSACTION CONTROL"
            title="Status and deal terms"
            aside={
              editable ? (
                <button
                  className="primary-button"
                  type="submit"
                  disabled={Boolean(busy)}
                >
                  {busy === "workspace" && (
                    <Loader2 className="spinner" size={16} />
                  )}
                  Save acquisition
                </button>
              ) : null
            }
          />
          <div className="acquisition-form-grid">
            <label className="text-input acquisition-status-input">
              <span className="field-label">ACQUISITION STATUS</span>
              <select
                value={values.status}
                onChange={updateValue("status")}
                disabled={!editable}
              >
                {STATUSES.map(([value, label]) => (
                  <option
                    key={value}
                    value={value}
                    disabled={value === "terminated"}
                  >
                    {label}
                  </option>
                ))}
              </select>
              <small>
                The offer, agreement, closing, and termination gates enforce
                controlled status changes.
              </small>
              <FieldMessage message={errors.status} />
            </label>
            {MONEY_FIELDS.map(([field, label]) => (
              <label className="text-input" key={field}>
                <span className="field-label">{label.toUpperCase()}</span>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={values[field]}
                  onChange={updateValue(field)}
                  disabled={!editable}
                  placeholder="0.00"
                />
                <FieldMessage message={errors[field]} />
              </label>
            ))}
          </div>
          <div className="acquisition-contingencies">
            {[
              ["financing_contingency", "Financing contingency"],
              ["inspection_contingency", "Inspection contingency"],
              ["entitlement_contingency", "Entitlement contingency"],
            ].map(([field, label]) => (
              <label className="acquisition-check" key={field}>
                <input
                  type="checkbox"
                  checked={values[field]}
                  onChange={updateValue(field)}
                  disabled={!editable}
                />
                <span>
                  <strong>{label}</strong>
                  <small>Included in approval snapshots.</small>
                </span>
              </label>
            ))}
          </div>
          <div className="acquisition-notes-grid">
            <label className="text-input">
              <span className="field-label">NOTES</span>
              <textarea
                rows="4"
                value={values.notes}
                onChange={updateValue("notes")}
                disabled={!editable}
                placeholder="Negotiation context, open questions, and follow-up"
              />
              <FieldMessage message={errors.notes} />
            </label>
            <label className="text-input">
              <span className="field-label">SPECIAL TERMS</span>
              <textarea
                rows="4"
                value={values.special_terms}
                onChange={updateValue("special_terms")}
                disabled={!editable}
                placeholder="Options, extensions, seller obligations, and non-standard provisions"
              />
              <FieldMessage message={errors.special_terms} />
            </label>
          </div>
        </section>

        <section className="acquisition-section">
          <SectionHeading
            eyebrow="TIME-CRITICAL"
            title="Critical dates"
            aside="Overdue active deadlines are surfaced automatically."
          />
          <div className="acquisition-date-grid">
            {DATE_FIELDS.map(([field, label]) => {
              const deadline = acquisition.critical_deadlines?.find(
                (item) => item.field === field,
              );
              return (
                <label
                  className={`text-input ${deadline?.is_overdue ? "date-overdue" : ""}`}
                  key={field}
                >
                  <span className="field-label">
                    {label.toUpperCase()}
                    {deadline?.is_overdue && (
                      <em className="mono">OVERDUE</em>
                    )}
                  </span>
                  <input
                    type="date"
                    value={values[field]}
                    onChange={updateValue(field)}
                    disabled={!editable}
                  />
                  <FieldMessage message={errors[field]} />
                </label>
              );
            })}
          </div>
        </section>
      </form>

      <section className="acquisition-section">
        <SectionHeading
          eyebrow="DEAL TEAM"
          title="Transaction contacts"
          aside={
            <span>
              Internal owner:{" "}
              <strong>
                {acquisition.internal_owner?.user?.email ||
                  opportunity.ownerName ||
                  "Not assigned"}
              </strong>
            </span>
          }
        />
        <div className="acquisition-contact-grid">
          {CONTACT_ROLES.map(([contactRole, label]) => {
            const draft = contactDrafts[contactRole] || {};
            return (
              <article className="acquisition-contact-card" key={contactRole}>
                <h3>{label}</h3>
                {[
                  ["name", "Contact name", "text"],
                  ["company", "Company", "text"],
                  ["email", "Email", "email"],
                  ["phone", "Phone", "text"],
                ].map(([field, fieldLabel, type]) => (
                  <label className="text-input compact-input" key={field}>
                    <span className="field-label">
                      {fieldLabel.toUpperCase()}
                    </span>
                    <input
                      type={type}
                      value={draft[field] || ""}
                      onChange={(event) =>
                        updateContactDraft(
                          contactRole,
                          field,
                          event.target.value,
                        )
                      }
                      disabled={!editable}
                    />
                  </label>
                ))}
                <label className="text-input compact-input">
                  <span className="field-label">CONTACT NOTES</span>
                  <textarea
                    rows="2"
                    value={draft.notes || ""}
                    onChange={(event) =>
                      updateContactDraft(
                        contactRole,
                        "notes",
                        event.target.value,
                      )
                    }
                    disabled={!editable}
                  />
                </label>
                {editable && (
                  <button
                    className="secondary-button"
                    type="button"
                    onClick={() => saveContact(contactRole)}
                    disabled={Boolean(busy)}
                  >
                    {busy === `contact:${contactRole}` && (
                      <Loader2 className="spinner" size={14} />
                    )}
                    Save {label.toLowerCase()}
                  </button>
                )}
              </article>
            );
          })}
        </div>
      </section>

      <section className="acquisition-section">
        <SectionHeading
          eyebrow="DUE DILIGENCE"
          title="Closing-readiness checklist"
          aside={`${
            acquisition.checklist?.filter((item) =>
              ["complete", "waived"].includes(item.status),
            ).length
          } of ${acquisition.checklist?.length || 0} resolved`}
        />
        <div className="acquisition-checklist">
          {acquisition.checklist?.map((item) => (
            <article
              className={`acquisition-checklist-item checklist-${item.status}`}
              key={item.item_type}
            >
              <span className="checklist-state-icon">
                {item.status === "complete" ? (
                  <Check size={16} />
                ) : item.status === "waived" ? (
                  <X size={16} />
                ) : (
                  <CircleDot size={16} />
                )}
              </span>
              <div>
                <strong>{item.item_type_label}</strong>
                {item.completed_by_email && (
                  <small>
                    {item.status_label} by {item.completed_by_email}
                  </small>
                )}
              </div>
              <select
                aria-label={`${item.item_type_label} status`}
                value={item.status}
                onChange={(event) =>
                  updateChecklist(item, event.target.value)
                }
                disabled={!editable || Boolean(busy)}
              >
                {CHECKLIST_STATUSES.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <input
                aria-label={`${item.item_type_label} notes`}
                type="text"
                value={item.notes || ""}
                onChange={(event) =>
                  updateChecklistNote(item.item_type, event.target.value)
                }
                onBlur={() => saveChecklistNote(item.item_type)}
                disabled={!editable}
                placeholder="Evidence, exception, or waiver rationale"
              />
              {busy === `checklist:${item.item_type}` && (
                <Loader2 className="spinner" size={14} />
              )}
            </article>
          ))}
        </div>
      </section>

      <section className="acquisition-section acquisition-gates-section">
        <SectionHeading
          eyebrow="OWNER DECISIONS"
          title="Acquisition gates"
          aside="Material edits make affected pending or approved gates stale."
        />
        <div className="acquisition-gate-grid">
          {acquisition.gates?.map((gate) => {
            const copy = GATE_COPY[gate.gate];
            return (
              <article
                className={`acquisition-gate gate-${gate.state}`}
                key={gate.gate}
              >
                <div className="acquisition-gate-heading">
                  <span
                    className={`approval-status approval-status-${gate.state}`}
                  >
                    {STATE_LABELS[gate.state] || gate.state}
                  </span>
                  <ShieldCheck size={20} />
                </div>
                <h3>{copy?.title || gate.label}</h3>
                <p>{copy?.copy}</p>
                {gate.approval && (
                  <div className="acquisition-gate-meta">
                    <span>
                      Requested by {gate.approval.requested_by_email}
                    </span>
                    {gate.approval.decided_by_email && (
                      <span>
                        Decided by {gate.approval.decided_by_email}
                      </span>
                    )}
                    {gate.approval.request_comment && (
                      <span>Request: {gate.approval.request_comment}</span>
                    )}
                    {gate.approval.comment && (
                      <span>Decision: {gate.approval.comment}</span>
                    )}
                    {gate.approval.stale_reason && (
                      <span>{gate.approval.stale_reason}</span>
                    )}
                  </div>
                )}
                <div className="acquisition-gate-actions">
                  {gate.allowed_actions?.includes("submit") && (
                    <button
                      className={
                        gate.gate === "termination"
                          ? "secondary-button reject-button"
                          : "primary-button"
                      }
                      type="button"
                      onClick={() =>
                        setGateDialog({
                          gate: gate.gate,
                          mode: "submit",
                          approval: gate.approval,
                        })
                      }
                      disabled={Boolean(busy)}
                    >
                      <Send size={15} /> Request decision
                    </button>
                  )}
                  {gate.allowed_actions?.includes("approve") && (
                    <button
                      className="primary-button"
                      type="button"
                      onClick={() =>
                        setGateDialog({
                          gate: gate.gate,
                          mode: "approve",
                          approval: gate.approval,
                        })
                      }
                      disabled={Boolean(busy)}
                    >
                      <Check size={15} /> Approve
                    </button>
                  )}
                  {gate.allowed_actions?.includes("reject") && (
                    <button
                      className="secondary-button reject-button"
                      type="button"
                      onClick={() =>
                        setGateDialog({
                          gate: gate.gate,
                          mode: "reject",
                          approval: gate.approval,
                        })
                      }
                      disabled={Boolean(busy)}
                    >
                      <X size={15} /> Return
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section className="acquisition-section acquisition-connected-section">
        <div>
          <div className="card-eyebrow mono">PRIVATE WORKSPACE RECORDS</div>
          <h2 className="disp">Documents, tasks, comments, and history</h2>
          <p>
            Records opened here remain tenant-private and are linked to this
            opportunity’s Site Control & Acquisition stage.
          </p>
        </div>
        <div className="acquisition-record-counts">
          <button type="button" onClick={onOpenDocuments}>
            <FileText size={18} />
            <strong>{connected.documents || 0}</strong>
            <span>Stage 3 acquisition documents</span>
          </button>
          <button type="button" onClick={onOpenCollaboration}>
            <ListTodo size={18} />
            <strong>{connected.open_tasks || 0}</strong>
            <span>Open acquisition tasks</span>
          </button>
          <button type="button" onClick={onOpenCollaboration}>
            <MessageSquare size={18} />
            <strong>{connected.comments || 0}</strong>
            <span>Connected comments</span>
          </button>
        </div>
        <div className="acquisition-activity">
          <h3>Recent acquisition history</h3>
          {acquisition.recent_activity?.length ? (
            acquisition.recent_activity.map((event) => (
              <div className="acquisition-activity-row" key={event.id}>
                <CircleDot size={13} />
                <div>
                  <strong>{event.description}</strong>
                  <small>
                    {event.actor_email || "BuildSight system"} ·{" "}
                    {formatDateTime(event.occurred_at)}
                  </small>
                </div>
              </div>
            ))
          ) : (
            <p>No acquisition activity has been recorded yet.</p>
          )}
        </div>
      </section>

      <section className="acquisition-section preclosing-policy-card">
        <div>
          <div className="card-eyebrow mono">FINANCE ADVANCEMENT POLICY</div>
          <h2 className="disp">Pre-closing financing work</h2>
          <p>
            This owner policy allows financing work to overlap acquisition.
            It does not mark the property acquired or skip Entitlements,
            Design & Approvals.
          </p>
          {acquisition.preclosing_finance_policy?.enabled && (
            <div className="policy-approval-record">
              <CheckCircle2 size={17} />
              <span>
                Approved by{" "}
                {acquisition.preclosing_finance_policy.approved_by_email} on{" "}
                {formatDateTime(
                  acquisition.preclosing_finance_policy.approved_at,
                )}
              </span>
            </div>
          )}
        </div>
        {owner &&
          isCurrent &&
          !readOnly &&
          acquisition.status !== "terminated" && (
            <button
              className={
                acquisition.preclosing_finance_policy?.enabled
                  ? "secondary-button reject-button"
                  : "primary-button"
              }
              type="button"
              onClick={togglePreclosingPolicy}
              disabled={Boolean(busy)}
            >
              {busy === "policy" && (
                <Loader2 className="spinner" size={15} />
              )}
              {acquisition.preclosing_finance_policy?.enabled
                ? "Revoke early-finance policy"
                : "Allow early financing work"}
            </button>
          )}
      </section>

      <ErrorMessage message={error || workflowError} />

      {!readOnly &&
        isCurrent &&
        !workflowComplete &&
        canAdvance && (
          <button
            className="advance-button"
            type="button"
            onClick={onAdvance}
            disabled={Boolean(workflowBusy || busy)}
          >
            {workflowBusy === "advance" && (
              <Loader2 className="spinner" size={16} />
            )}
            Continue to Entitlements, Design & Approvals
            <ChevronRight size={16} />
          </button>
        )}
      {!canAdvance && isCurrent && !terminal && (
        <div className="acquisition-advance-lock">
          <ShieldCheck size={18} />
          <span>
            Entitlements, Design & Approvals unlocks only after the property is
            marked acquired. Early-finance policy does not advance the stage.
          </span>
        </div>
      )}
      {!isCurrent && (
        <div className="completed-stage-notice">
          <Check size={16} />
          This stage is historical and read-only.
        </div>
      )}

      {gateDialog && (
        <GateDialog
          gate={gateDialog.gate}
          mode={gateDialog.mode}
          approval={gateDialog.approval}
          snapshot={gateDialog.approval?.material_snapshot || {
            stage: { key: "site_control_acquisition" },
            acquisition: {
              status: acquisition.status,
              initial_offer_amount: acquisition.initial_offer_amount,
              accepted_purchase_price: acquisition.accepted_purchase_price,
              scheduled_closing_date: acquisition.scheduled_closing_date,
              actual_closing_date: acquisition.actual_closing_date,
            },
          }}
          user={user}
          busy={busy.startsWith("gate:")}
          error={error}
          onClose={() => {
            if (!busy) setGateDialog(null);
          }}
          onConfirm={performGateAction}
        />
      )}
    </div>
  );
}

function SectionHeading({ eyebrow, title, aside }) {
  return (
    <div className="acquisition-section-heading">
      <div>
        <div className="card-eyebrow mono">{eyebrow}</div>
        <h2 className="disp">{title}</h2>
      </div>
      {aside &&
        (typeof aside === "string" ? (
          <span className="section-support-copy">{aside}</span>
        ) : (
          <span className="section-support-copy">{aside}</span>
        ))}
    </div>
  );
}

function GateDialog({
  gate,
  mode,
  approval,
  snapshot,
  user,
  busy,
  error,
  onClose,
  onConfirm,
}) {
  const [comment, setComment] = useState("");
  const [selfConfirmed, setSelfConfirmed] = useState(false);
  const copy = GATE_COPY[gate] || { title: "Acquisition decision" };
  const isSubmit = mode === "submit";
  const isApproval = mode === "approve";
  const isRejection = mode === "reject";
  const isTermination = gate === "termination";
  const selfApproval =
    isApproval &&
    approval?.requested_by_email &&
    user?.email &&
    approval.requested_by_email.toLowerCase() === user.email.toLowerCase();
  const directOwnerDecision = isApproval && !approval?.requested_by_email;
  const requiresAcknowledgement =
    isApproval && (selfApproval || directOwnerDecision);
  const commentRequired = isRejection || (isSubmit && isTermination);
  const invalid =
    busy ||
    (commentRequired && !comment.trim()) ||
    (requiresAcknowledgement && !selfConfirmed);
  const actionLabel = isSubmit
    ? isTermination
      ? "Request termination"
      : "Submit for owner decision"
    : isApproval
      ? "Record approval"
      : "Return with changes";

  return (
    <div className="approval-dialog-backdrop">
      <section
        className="approval-dialog acquisition-gate-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="acquisition-gate-dialog-title"
      >
        <button
          className="dialog-close"
          type="button"
          aria-label="Close acquisition decision"
          onClick={onClose}
          disabled={busy}
        >
          <X size={18} />
        </button>
        <div className="approval-kicker mono">ACQUISITION CONTROL</div>
        <h2 id="acquisition-gate-dialog-title" className="disp">
          {isSubmit
            ? `Request: ${copy.title}`
            : `${isApproval ? "Approve" : "Return"}: ${copy.title}`}
        </h2>
        <p>{copy.copy}</p>
        <div className="decision-snapshot decision-snapshot-compact" role="note">
          <div className="decision-snapshot-heading">
            <ShieldCheck size={16} />
            <strong>Immutable decision snapshot</strong>
          </div>
          <dl>
            <div>
              <dt>Status</dt>
              <dd>
                {snapshot?.acquisition?.status ||
                  snapshot?.status ||
                  "Current acquisition record"}
              </dd>
            </div>
            {(snapshot?.acquisition?.initial_offer_amount ||
              snapshot?.initial_offer_amount) && (
              <div>
                <dt>Offer</dt>
                <dd>
                  {snapshot?.acquisition?.initial_offer_amount ||
                    snapshot?.initial_offer_amount}
                </dd>
              </div>
            )}
            {(snapshot?.acquisition?.accepted_purchase_price ||
              snapshot?.accepted_purchase_price) && (
              <div>
                <dt>Accepted price</dt>
                <dd>
                  {snapshot?.acquisition?.accepted_purchase_price ||
                    snapshot?.accepted_purchase_price}
                </dd>
              </div>
            )}
          </dl>
        </div>
        <label className="text-input">
          <span className="field-label">
            {isTermination
              ? "TERMINATION REASON"
              : isRejection
                ? "REVIEW COMMENT"
                : "DECISION NOTE (OPTIONAL)"}
          </span>
          <textarea
            rows="4"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder={
              commentRequired
                ? "Record the business reason for this decision"
                : "Add context for the permanent audit record"
            }
          />
        </label>
        {requiresAcknowledgement && (
          <label className="self-approval-confirmation">
            <input
              type="checkbox"
              checked={selfConfirmed}
              onChange={(event) => setSelfConfirmed(event.target.checked)}
            />
            <span>
              {directOwnerDecision
                ? "I reviewed this acquisition snapshot and authorize this material decision."
                : "I confirm that I am approving my own request."}{" "}
              This acknowledgement will be recorded in the audit history.
            </span>
          </label>
        )}
        <ErrorMessage message={error} />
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
            className={
              isRejection || (isSubmit && isTermination)
                ? "primary-button danger-button"
                : "primary-button"
            }
            type="button"
            disabled={invalid}
            onClick={() =>
              onConfirm({
                comment: comment.trim(),
                confirmSelfApproval: selfConfirmed,
              })
            }
          >
            {busy && <Loader2 className="spinner" size={15} />}
            {actionLabel}
          </button>
        </div>
      </section>
    </div>
  );
}
