import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Archive, ArrowLeft, LockKeyhole, Pencil, Plus, ShieldOff, Signature } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import {
  createCommitmentLine,
  deactivateCommitmentLine,
  executeCommitment,
  fieldErrors,
  getCommitment,
  getCommitmentHistory,
  getCommitmentSummary,
  getProject,
  getVendor,
  listAllCommitmentLines,
  listAllCostCodes,
  listAllPhases,
  listAllProjectCostCodes,
  listAllVendors,
  updateCommitmentLine,
  updateDraftCommitment,
  voidCommitment,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  ConfirmationDialog,
  DataState,
  DataTable,
  FormError,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import ProjectSectionNav from "../components/ProjectSectionNav.jsx";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import BudgetReasonDialog from "../budgets/BudgetReasonDialog.jsx";
import { formatCurrencyDecimal } from "../utils/decimal.js";
import {
  formatCostControlDate,
  formatCostControlDateTime,
  formatProjectCostCodeName,
  humanizeCostControlValue,
} from "../utils/formatters.js";
import CommitmentForm from "./CommitmentForm.jsx";
import CommitmentLineForm from "./CommitmentLineForm.jsx";

function errorTitle(error) {
  if (error?.status === 403) return "Commitment access denied";
  if (error?.status === 404) return "Commitment not found";
  return "Commitment could not be loaded";
}

function routeMismatchError() {
  const error = new Error("This commitment does not belong to the selected project.");
  error.status = 404;
  return error;
}

function SummaryMetric({ label, value, currency }) {
  return (
    <article className="cost-control-summary-card">
      <div>
        <span className="cost-control-summary-label mono">{label.toUpperCase()}</span>
        <strong>{formatCurrencyDecimal(value, currency)}</strong>
      </div>
    </article>
  );
}

export default function CommitmentDetailPage() {
  const { projectId, commitmentId } = useParams();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [commitment, setCommitment] = useState(null);
  const [vendor, setVendor] = useState(null);
  const [vendors, setVendors] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [phases, setPhases] = useState([]);
  const [costCodes, setCostCodes] = useState([]);
  const [lines, setLines] = useState([]);
  const [summary, setSummary] = useState(null);
  const [history, setHistory] = useState({ results: [], count: 0 });
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);

  const [editing, setEditing] = useState(false);
  const [metadataBusy, setMetadataBusy] = useState(false);
  const [metadataErrors, setMetadataErrors] = useState({});
  const [metadataError, setMetadataError] = useState("");

  const [executeOpen, setExecuteOpen] = useState(false);
  const [executeBusy, setExecuteBusy] = useState(false);
  const [voidOpen, setVoidOpen] = useState(false);
  const [voidReason, setVoidReason] = useState("");
  const [voidReasonError, setVoidReasonError] = useState("");
  const [voidError, setVoidError] = useState("");
  const [voidBusy, setVoidBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const [addingLine, setAddingLine] = useState(false);
  const [editingLineId, setEditingLineId] = useState(null);
  const [lineSubmitting, setLineSubmitting] = useState(false);
  const [lineFormErrors, setLineFormErrors] = useState({});
  const [lineFormError, setLineFormError] = useState("");
  const [deactivateLineTarget, setDeactivateLineTarget] = useState(null);
  const [deactivatingLine, setDeactivatingLine] = useState(false);

  const requestRef = useRef(0);

  const load = useCallback(async (options = {}) => {
    const background = options?.background === true;
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    if (!background) setStatus("loading");
    setError(null);
    try {
      const [
        projectRecord,
        commitmentRecord,
        assignmentRecords,
        phaseRecords,
        costCodeRecords,
        lineRecords,
        summaryRecord,
        historyRecord,
        vendorRecords,
      ] = await Promise.all([
        getProject(projectId),
        getCommitment(commitmentId),
        listAllProjectCostCodes(projectId, {
          include_inactive: true,
          ordering: "phase__sort_order,sort_order,cost_code__code,id",
        }),
        listAllPhases(projectId, { include_inactive: true, ordering: "sort_order,code,id" }),
        listAllCostCodes({ include_inactive: true, ordering: "sort_order,code,id" }),
        listAllCommitmentLines(commitmentId, {
          include_inactive: true,
          ordering: "line_number,id",
        }),
        getCommitmentSummary(commitmentId),
        getCommitmentHistory(commitmentId, { page_size: 25 }),
        listAllVendors({ include_inactive: true, ordering: "vendor_code,id" }),
      ]);
      if (requestId !== requestRef.current) return;
      if (String(commitmentRecord.project) !== String(projectRecord.id)) {
        throw routeMismatchError();
      }
      const vendorRecord = vendorRecords.find(
        (candidate) => String(candidate.id) === String(commitmentRecord.vendor),
      ) || (await getVendor(commitmentRecord.vendor));
      if (requestId !== requestRef.current) return;
      setProject(projectRecord);
      setCommitment(commitmentRecord);
      setVendor(vendorRecord);
      setVendors(vendorRecords.filter((candidate) => candidate.is_active || candidate.id === vendorRecord?.id));
      setAssignments(assignmentRecords);
      setPhases(phaseRecords);
      setCostCodes(costCodeRecords);
      setLines(lineRecords);
      setSummary(summaryRecord);
      setHistory({
        results: Array.isArray(historyRecord) ? historyRecord : historyRecord.results || [],
        count: Array.isArray(historyRecord) ? historyRecord.length : historyRecord.count ?? 0,
      });
      setActionError("");
      setStatus("ready");
    } catch (requestError) {
      if (requestId !== requestRef.current) return;
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setError(requestError);
      setStatus("error");
    }
  }, [commitmentId, projectId, refreshSession]);

  useEffect(() => {
    load();
    return () => {
      requestRef.current += 1;
    };
  }, [load]);

  const refresh = useCallback(() => load({ background: true }), [load]);

  const phaseById = useMemo(
    () => new Map(phases.map((phase) => [String(phase.id), phase])),
    [phases],
  );
  const costCodeById = useMemo(
    () => new Map(costCodes.map((costCode) => [String(costCode.id), costCode])),
    [costCodes],
  );
  const assignmentById = useMemo(
    () => new Map(assignments.map((assignment) => [String(assignment.id), assignment])),
    [assignments],
  );

  const assignmentLabel = useCallback((assignmentId) => {
    const assignment = assignmentById.get(String(assignmentId));
    if (!assignment) return "Unknown assignment";
    const costCode = costCodeById.get(String(assignment.cost_code));
    const phase = phaseById.get(String(assignment.phase));
    const label = formatProjectCostCodeName(assignment, costCode);
    return phase ? `${phase.name} · ${label}` : label;
  }, [assignmentById, costCodeById, phaseById]);

  const activeAssignmentOptions = useMemo(
    () => assignments
      .filter((assignment) => assignment.is_active)
      .map((assignment) => ({
        value: assignment.id,
        label: assignmentLabel(assignment.id),
      })),
    [assignments, assignmentLabel],
  );

  const saveMetadata = async (values) => {
    if (metadataBusy || !capabilities.canManageCommitmentDraft || commitment?.status !== "draft") return;
    setMetadataBusy(true);
    setMetadataErrors({});
    setMetadataError("");
    try {
      const updated = await updateDraftCommitment(commitment.id, values);
      setCommitment(updated);
      if (String(updated.vendor) !== String(vendor?.id)) {
        setVendor(await getVendor(updated.vendor));
      }
      setEditing(false);
      notify("Draft commitment saved.");
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      const nextErrors = fieldErrors(requestError);
      setMetadataErrors(nextErrors);
      if (!Object.keys(nextErrors).length) setMetadataError(requestError.message);
    } finally {
      setMetadataBusy(false);
    }
  };

  const confirmExecute = async () => {
    if (executeBusy || !capabilities.canManageCommitmentLifecycle || commitment?.status !== "draft") return;
    setExecuteBusy(true);
    setActionError("");
    try {
      await executeCommitment(commitment.id);
      setExecuteOpen(false);
      notify("Commitment executed.");
      await refresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setExecuteOpen(false);
      setActionError(requestError.message);
    } finally {
      setExecuteBusy(false);
    }
  };

  const confirmVoid = async () => {
    if (voidBusy || !capabilities.canManageCommitmentLifecycle || commitment?.status !== "executed") return;
    if (!voidReason.trim()) {
      setVoidReasonError("Void reason is required.");
      return;
    }
    setVoidBusy(true);
    setVoidReasonError("");
    setVoidError("");
    try {
      await voidCommitment(commitment.id, voidReason.trim());
      setVoidOpen(false);
      setVoidReason("");
      notify("Commitment voided.");
      await refresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setVoidError(requestError.message);
    } finally {
      setVoidBusy(false);
    }
  };

  const editingLine = useMemo(
    () => lines.find((line) => line.id === editingLineId) || null,
    [lines, editingLineId],
  );

  const closeLineForm = () => {
    setAddingLine(false);
    setEditingLineId(null);
    setLineFormErrors({});
    setLineFormError("");
  };

  const submitNewLine = async (values) => {
    if (lineSubmitting || !capabilities.canManageCommitmentDraft) return;
    setLineSubmitting(true);
    setLineFormErrors({});
    setLineFormError("");
    try {
      await createCommitmentLine(commitment.id, values);
      notify("Commitment line added.");
      closeLineForm();
      await refresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      const nextErrors = fieldErrors(requestError);
      setLineFormErrors(nextErrors);
      if (!Object.keys(nextErrors).length) setLineFormError(requestError.message);
    } finally {
      setLineSubmitting(false);
    }
  };

  const submitEditLine = async (values) => {
    if (lineSubmitting || !capabilities.canManageCommitmentDraft || !editingLine) return;
    setLineSubmitting(true);
    setLineFormErrors({});
    setLineFormError("");
    try {
      await updateCommitmentLine(editingLine.id, values);
      notify("Commitment line updated.");
      closeLineForm();
      await refresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      const nextErrors = fieldErrors(requestError);
      setLineFormErrors(nextErrors);
      if (!Object.keys(nextErrors).length) setLineFormError(requestError.message);
    } finally {
      setLineSubmitting(false);
    }
  };

  const confirmDeactivateLine = async () => {
    if (!deactivateLineTarget || deactivatingLine || !capabilities.canManageCommitmentDraft) return;
    setDeactivatingLine(true);
    try {
      await deactivateCommitmentLine(deactivateLineTarget.id);
      notify("Commitment line deactivated.");
      setDeactivateLineTarget(null);
      await refresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setDeactivatingLine(false);
    }
  };

  if (status === "loading") {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT COMMITMENT"
          title="Loading commitment"
          actions={<Link className="secondary-button" to={`/cost-control/projects/${projectId}/commitments`}><ArrowLeft size={15} /> Commitments</Link>}
        />
        <LoadingState title="Loading commitment" message="Retrieving commitment lines and authoritative calculations." />
      </>
    );
  }

  if (status === "error" || !project || !commitment) {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT COMMITMENT"
          title={errorTitle(error)}
          actions={<Link className="secondary-button" to={`/cost-control/projects/${projectId}/commitments`}><ArrowLeft size={15} /> Commitments</Link>}
        />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={load} />
      </>
    );
  }

  const isDraft = commitment.status === "draft";
  const isExecuted = commitment.status === "executed";
  const isVoid = commitment.status === "void";
  const canEditMetadata = isDraft && capabilities.canManageCommitmentDraft;
  const canEditLines = isDraft && capabilities.canManageCommitmentDraft;

  const lineColumns = [
    { key: "line_number", label: "Line", render: (line) => <span className="mono">{line.line_number}</span> },
    { key: "project_cost_code", label: "Cost code", render: (line) => assignmentLabel(line.project_cost_code) },
    { key: "description", label: "Description" },
    { key: "quantity", label: "Quantity", render: (line) => <span className="mono">{line.quantity}</span> },
    { key: "unit_cost", label: "Unit cost", render: (line) => <span className="mono">{formatCurrencyDecimal(line.unit_cost, commitment.currency)}</span> },
    { key: "amount", label: "Amount", render: (line) => <span className="mono">{formatCurrencyDecimal(line.amount, commitment.currency)}</span> },
    { key: "is_active", label: "Status", render: (line) => <StatusBadge active={line.is_active} /> },
    ...(canEditLines
      ? [{
          key: "actions",
          label: "Actions",
          className: "cost-control-actions-column",
          render: (line) => (
            <div className="cost-control-row-actions">
              {line.is_active && (
                <>
                  <button
                    className="cc-button cc-button-secondary cc-button-small"
                    type="button"
                    onClick={() => { closeLineForm(); setEditingLineId(line.id); }}
                  >
                    <Pencil size={14} /> Edit
                  </button>
                  <button
                    className="cc-button cc-button-secondary cc-button-small"
                    type="button"
                    onClick={() => setDeactivateLineTarget(line)}
                  >
                    <Archive size={14} /> Deactivate
                  </button>
                </>
              )}
            </div>
          ),
        }]
      : []),
  ];

  const historyColumns = [
    { key: "occurred_at", label: "When", render: (event) => formatCostControlDateTime(event.occurred_at) },
    { key: "event_type", label: "Event", render: (event) => humanizeCostControlValue(event.event_type) },
    { key: "description", label: "Description" },
    { key: "actor_email", label: "By", render: (event) => event.actor_email || "System" },
  ];

  return (
    <>
      <PageHeader
        eyebrow={`${project.code} · ${commitment.commitment_number}`}
        title={commitment.title}
        description="Vendor commitment with backend-calculated line totals and lifecycle controls."
        actions={(
          <>
            <Link className="secondary-button" to={`/cost-control/projects/${project.id}/commitments`}>
              <ArrowLeft size={15} /> Commitments
            </Link>
            {canEditMetadata && !editing && (
              <button className="secondary-button" type="button" onClick={() => setEditing(true)}>
                <Pencil size={15} /> Edit details
              </button>
            )}
            {isDraft && capabilities.canManageCommitmentLifecycle && (
              <button className="primary-button" type="button" onClick={() => setExecuteOpen(true)}>
                <Signature size={15} /> Execute commitment
              </button>
            )}
            {isExecuted && capabilities.canManageCommitmentLifecycle && (
              <button className="secondary-button" type="button" onClick={() => { setVoidOpen(true); setVoidReason(""); setVoidError(""); setVoidReasonError(""); }}>
                <ShieldOff size={15} /> Void commitment
              </button>
            )}
          </>
        )}
      />

      <ProjectSectionNav projectId={project.id} projectName={project.name} />
      <FormError error={actionError} />

      {(isExecuted || isVoid) && (
        <div className="budget-lifecycle-banner" role="note">
          <LockKeyhole size={18} aria-hidden="true" />
          <div>
            <strong>{isVoid ? "Void commitment · read-only" : "Executed commitment · locked"}</strong>
            <span>
              {isVoid
                ? "This commitment has been voided. Historical values are preserved and no further changes are accepted."
                : "Commitment details and lines are locked. Only voiding this commitment is available going forward."
              }
            </span>
          </div>
        </div>
      )}

      {editing && canEditMetadata && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="edit-commitment-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">DRAFT METADATA</p>
              <h2 className="disp" id="edit-commitment-title">Edit commitment details</h2>
            </div>
          </div>
          <CommitmentForm
            initialValue={commitment}
            project={project}
            vendors={vendors}
            onSubmit={saveMetadata}
            onCancel={() => { setEditing(false); setMetadataErrors({}); setMetadataError(""); }}
            submitting={metadataBusy}
            errors={metadataErrors}
            error={metadataError}
            submitLabel="Save commitment details"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="commitment-information-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">COMMITMENT</p>
            <h2 className="disp" id="commitment-information-title">Commitment information</h2>
          </div>
          <StatusBadge status={commitment.status} />
        </div>
        <dl className="cost-control-detail-grid">
          <div><dt>Commitment number</dt><dd className="mono">{commitment.commitment_number}</dd></div>
          <div><dt>Vendor</dt><dd>{vendor ? (<Link to={`/cost-control/vendors/${vendor.id}`}>{vendor.vendor_code} · {vendor.display_name}</Link>) : "—"}</dd></div>
          <div><dt>Type</dt><dd>{humanizeCostControlValue(commitment.commitment_type)}</dd></div>
          <div><dt>Status</dt><dd><StatusBadge status={commitment.status} /></dd></div>
          <div><dt>Currency</dt><dd className="mono">{commitment.currency}</dd></div>
          <div><dt>Retention</dt><dd>{commitment.retention_percent}%</dd></div>
          <div><dt>Executed date</dt><dd>{formatCostControlDate(commitment.executed_date)}</dd></div>
          <div><dt>Start date</dt><dd>{formatCostControlDate(commitment.start_date)}</dd></div>
          <div><dt>Completion date</dt><dd>{formatCostControlDate(commitment.completion_date)}</dd></div>
          <div><dt>Payment terms</dt><dd>{commitment.payment_terms || "—"}</dd></div>
          <div><dt>External reference</dt><dd>{commitment.external_reference || "—"}</dd></div>
          <div><dt>Original amount</dt><dd className="mono">{formatCurrencyDecimal(commitment.original_amount, commitment.currency)}</dd></div>
          <div><dt>Current amount</dt><dd className="mono">{formatCurrencyDecimal(commitment.current_amount, commitment.currency)}</dd></div>
          <div><dt>Executed by</dt><dd>{formatCostControlDateTime(commitment.executed_at)}</dd></div>
          {isVoid && (
            <>
              <div><dt>Voided at</dt><dd>{formatCostControlDateTime(commitment.voided_at)}</dd></div>
              <div><dt>Void reason</dt><dd>{commitment.void_reason}</dd></div>
            </>
          )}
        </dl>
        <div className="cost-control-detail-notes">
          <h3>Description</h3>
          <p>{commitment.description || "No description has been added."}</p>
          <h3>Notes</h3>
          <p>{commitment.notes || "No notes have been added."}</p>
        </div>
      </section>

      {summary && (
        <section className="cost-control-summary" aria-label="Commitment financial summary">
          <SummaryMetric label="Original amount" value={summary.original_amount} currency={summary.currency} />
          <SummaryMetric label="Current amount" value={summary.current_amount} currency={summary.currency} />
          <SummaryMetric label="Active line total" value={summary.active_line_total} currency={summary.currency} />
          <SummaryMetric label="Committed amount" value={summary.committed_amount} currency={summary.currency} />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="commitment-lines-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">COST-CODE LINES</p>
            <h2 className="disp" id="commitment-lines-title">Commitment lines</h2>
            <span>{lines.filter((line) => line.is_active).length} active line{lines.filter((line) => line.is_active).length === 1 ? "" : "s"}</span>
          </div>
          {canEditLines && !addingLine && !editingLineId && (
            <button className="secondary-button" type="button" onClick={() => setAddingLine(true)}>
              <Plus size={15} /> Add line
            </button>
          )}
        </div>

        {addingLine && (
          <CommitmentLineForm
            assignmentOptions={activeAssignmentOptions}
            onSubmit={submitNewLine}
            onCancel={closeLineForm}
            submitting={lineSubmitting}
            errors={lineFormErrors}
            error={lineFormError}
            submitLabel="Add line"
          />
        )}

        {editingLine && (
          <CommitmentLineForm
            initialValue={editingLine}
            assignmentOptions={activeAssignmentOptions}
            onSubmit={submitEditLine}
            onCancel={closeLineForm}
            submitting={lineSubmitting}
            errors={lineFormErrors}
            error={lineFormError}
            submitLabel="Save line"
          />
        )}

        <DataState
          status="ready"
          isEmpty={lines.length === 0}
          emptyTitle="No commitment lines yet"
          emptyMessage={canEditLines
            ? "Add a cost-code line before executing this commitment."
            : "No lines are available for this commitment."
          }
        >
          <DataTable
            ariaLabel="Commitment lines"
            caption={`Lines for ${commitment.commitment_number}`}
            columns={lineColumns}
            rows={lines}
          />
        </DataState>
      </section>

      <section className="cost-control-panel" aria-labelledby="commitment-history-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">AUDIT HISTORY</p>
            <h2 className="disp" id="commitment-history-title">Commitment history</h2>
            <span>{history.count} recorded event{history.count === 1 ? "" : "s"}</span>
          </div>
        </div>
        <DataState
          status="ready"
          isEmpty={history.results.length === 0}
          emptyTitle="No history yet"
          emptyMessage="Lifecycle and line changes will be recorded here as they happen."
        >
          <DataTable
            ariaLabel="Commitment history"
            caption={`Audit events for ${commitment.commitment_number}`}
            columns={historyColumns}
            rows={history.results}
          />
        </DataState>
      </section>

      <ConfirmationDialog
        open={executeOpen}
        title="Execute commitment?"
        message={(
          <div className="budget-confirmation-copy">
            <p>Execute <strong>{commitment.commitment_number}</strong>?</p>
            <ul>
              <li>The original amount locks to the current active line total.</li>
              <li>At least one active commitment line is required.</li>
              <li>Details and lines become immutable except for voiding.</li>
            </ul>
          </div>
        )}
        confirmLabel="Execute commitment"
        busy={executeBusy}
        onConfirm={confirmExecute}
        onCancel={() => !executeBusy && setExecuteOpen(false)}
      />

      <BudgetReasonDialog
        open={voidOpen}
        title="Void commitment?"
        description={<>Void <strong>{commitment.commitment_number}</strong>? The commitment becomes read-only. Historical values remain available and permanent deletion is not exposed.</>}
        confirmLabel="Void commitment"
        reasonLabel="Void reason"
        reason={voidReason}
        onReasonChange={(value) => { setVoidReason(value); setVoidReasonError(""); setVoidError(""); }}
        reasonError={voidReasonError}
        error={voidError}
        busy={voidBusy}
        onConfirm={confirmVoid}
        onCancel={() => {
          if (voidBusy) return;
          setVoidOpen(false);
          setVoidReason("");
          setVoidReasonError("");
          setVoidError("");
        }}
      />

      <ConfirmationDialog
        open={Boolean(deactivateLineTarget)}
        title="Deactivate line?"
        message={deactivateLineTarget && (
          <>Deactivate line <strong>{deactivateLineTarget.line_number}</strong>? Its amount will no longer count toward the draft commitment total.</>
        )}
        confirmLabel="Deactivate line"
        busy={deactivatingLine}
        onConfirm={confirmDeactivateLine}
        onCancel={() => !deactivatingLine && setDeactivateLineTarget(null)}
      />
    </>
  );
}
