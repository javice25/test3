import { useCallback, useEffect, useRef, useState } from "react";
import { Archive, ArrowLeft, LockKeyhole, Pencil, Rocket } from "lucide-react";
import { Link, useBeforeUnload, useBlocker, useParams } from "react-router-dom";

import {
  activateBudget,
  archiveBudget,
  fieldErrors,
  getBudget,
  getBudgetSummary,
  getProject,
  listAllBudgetLines,
  listAllCostCodes,
  listAllPhases,
  listAllProjectCostCodes,
  updateDraftBudget,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  ConfirmationDialog,
  FormError,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import ProjectSectionNav from "../components/ProjectSectionNav.jsx";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import {
  formatCostControlDateTime,
} from "../utils/formatters.js";
import BudgetForm from "./BudgetForm.jsx";
import BudgetReasonDialog from "./BudgetReasonDialog.jsx";
import BudgetSummary from "./BudgetSummary.jsx";
import BudgetTable from "./BudgetTable.jsx";

function errorTitle(error) {
  if (error?.status === 403) return "Budget access denied";
  if (error?.status === 404) return "Budget not found";
  return "Budget could not be loaded";
}

function routeMismatchError() {
  const error = new Error("This budget does not belong to the selected project.");
  error.status = 404;
  return error;
}

export default function BudgetDetailPage() {
  const { projectId, budgetId } = useParams();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [budget, setBudget] = useState(null);
  const [assignments, setAssignments] = useState([]);
  const [phases, setPhases] = useState([]);
  const [costCodes, setCostCodes] = useState([]);
  const [lines, setLines] = useState([]);
  const [summary, setSummary] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [editing, setEditing] = useState(false);
  const [metadataBusy, setMetadataBusy] = useState(false);
  const [metadataErrors, setMetadataErrors] = useState({});
  const [metadataError, setMetadataError] = useState("");
  const [actionError, setActionError] = useState("");
  const [lineEditsDirty, setLineEditsDirty] = useState(false);
  const [activationOpen, setActivationOpen] = useState(false);
  const [activationBusy, setActivationBusy] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [archiveReason, setArchiveReason] = useState("");
  const [archiveReasonError, setArchiveReasonError] = useState("");
  const [archiveError, setArchiveError] = useState("");
  const [archiveBusy, setArchiveBusy] = useState(false);
  const requestRef = useRef(0);
  const hasUnsavedChanges = lineEditsDirty;
  const navigationBlocker = useBlocker(
    useCallback(
      ({ currentLocation, nextLocation }) =>
        hasUnsavedChanges &&
        `${currentLocation.pathname}${currentLocation.search}` !==
          `${nextLocation.pathname}${nextLocation.search}`,
      [hasUnsavedChanges],
    ),
  );

  useBeforeUnload(
    useCallback((event) => {
      if (!hasUnsavedChanges) return;
      event.preventDefault();
      event.returnValue = "";
    }, [hasUnsavedChanges]),
    { capture: true },
  );

  const load = useCallback(async (options = {}) => {
    const background = options?.background === true;
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    if (!background) setStatus("loading");
    setError(null);
    try {
      const [
        projectRecord,
        budgetRecord,
        assignmentRecords,
        phaseRecords,
        costCodeRecords,
        lineRecords,
        summaryRecord,
      ] = await Promise.all([
        getProject(projectId),
        getBudget(budgetId),
        listAllProjectCostCodes(projectId, {
          include_inactive: true,
          ordering: "phase__sort_order,sort_order,cost_code__code,id",
        }),
        listAllPhases(projectId, {
          include_inactive: true,
          ordering: "sort_order,code,id",
        }),
        listAllCostCodes({ include_inactive: true, ordering: "sort_order,code,id" }),
        listAllBudgetLines(budgetId, {
          include_inactive: true,
          ordering: "project_cost_code__phase__sort_order,sort_order,project_cost_code__cost_code__code,id",
        }),
        getBudgetSummary(budgetId),
      ]);
      if (requestId !== requestRef.current) return;
      if (String(budgetRecord.project) !== String(projectRecord.id)) {
        throw routeMismatchError();
      }
      setProject(projectRecord);
      setBudget(budgetRecord);
      setAssignments(assignmentRecords);
      setPhases(phaseRecords);
      setCostCodes(costCodeRecords);
      setLines(lineRecords);
      setSummary(summaryRecord);
      setActionError("");
      setStatus("ready");
    } catch (requestError) {
      if (requestId !== requestRef.current) return;
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setError(requestError);
      setStatus("error");
    }
  }, [budgetId, projectId, refreshSession]);

  useEffect(() => {
    load();
    return () => {
      requestRef.current += 1;
    };
  }, [load]);

  const refreshBudget = useCallback(
    () => load({ background: true }),
    [load],
  );

  const saveMetadata = async (values) => {
    if (metadataBusy || !capabilities.canEditDraftBudget || budget?.status !== "draft") return;
    setMetadataBusy(true);
    setMetadataErrors({});
    setMetadataError("");
    try {
      const updated = await updateDraftBudget(budget.id, values);
      setBudget(updated);
      setEditing(false);
      notify("Draft budget details saved.");
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      const nextErrors = fieldErrors(requestError);
      setMetadataErrors(nextErrors);
      if (!Object.keys(nextErrors).length) setMetadataError(requestError.message);
    } finally {
      setMetadataBusy(false);
    }
  };

  const confirmActivation = async () => {
    if (
      activationBusy ||
      !capabilities.canActivateBudget ||
      budget?.status !== "draft" ||
      editing ||
      lineEditsDirty
    ) {
      if (editing || lineEditsDirty) {
        setActionError("Save or discard all draft changes before activating this budget.");
      }
      return;
    }
    setActivationBusy(true);
    setActionError("");
    try {
      await activateBudget(budget.id);
      setActivationOpen(false);
      notify("Budget activated.");
      await refreshBudget();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setActivationOpen(false);
      setActionError(requestError.message);
    } finally {
      setActivationBusy(false);
    }
  };

  const confirmArchive = async () => {
    if (archiveBusy || !capabilities.canArchiveBudget || budget?.status !== "active") return;
    if (!archiveReason.trim()) {
      setArchiveReasonError("Archive reason is required.");
      return;
    }
    setArchiveBusy(true);
    setArchiveReasonError("");
    setArchiveError("");
    try {
      await archiveBudget(budget.id, archiveReason.trim());
      setArchiveOpen(false);
      setArchiveReason("");
      notify("Budget archived.");
      await refreshBudget();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setArchiveError(requestError.message);
    } finally {
      setArchiveBusy(false);
    }
  };

  if (status === "loading") {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT BUDGET"
          title="Loading budget"
          actions={<Link className="secondary-button" to={`/cost-control/projects/${projectId}/budgets`}><ArrowLeft size={15} /> Budgets</Link>}
        />
        <LoadingState title="Loading budget" message="Retrieving budget lines and authoritative calculations." />
      </>
    );
  }

  if (status === "error" || !project || !budget) {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT BUDGET"
          title={errorTitle(error)}
          actions={<Link className="secondary-button" to={`/cost-control/projects/${projectId}/budgets`}><ArrowLeft size={15} /> Budgets</Link>}
        />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={load} />
      </>
    );
  }

  const isDraft = budget.status === "draft";
  const isActive = budget.status === "active";
  const isArchived = budget.status === "archived";
  const canEditMetadata = isDraft && capabilities.canEditDraftBudget;
  const canEditLines = isDraft && capabilities.canEditDraftBudgetLines;
  const canForecast = isActive && capabilities.canUpdateBudgetForecast;

  return (
    <>
      <PageHeader
        eyebrow={`${project.code} · BUDGET V${budget.version_number}`}
        title={budget.name}
        description="Living project budget with backend-calculated totals and lifecycle controls."
        actions={(
          <>
            <Link className="secondary-button" to={`/cost-control/projects/${project.id}/budgets`}>
              <ArrowLeft size={15} /> Budgets
            </Link>
            {canEditMetadata && !editing && (
              <button className="secondary-button" type="button" onClick={() => setEditing(true)}>
                <Pencil size={15} /> Edit details
              </button>
            )}
            {isDraft && capabilities.canActivateBudget && (
              <button
                className="primary-button"
                type="button"
                onClick={() => setActivationOpen(true)}
                disabled={editing || lineEditsDirty}
                title={editing || lineEditsDirty ? "Save or discard draft changes before activation." : undefined}
              >
                <Rocket size={15} /> Activate budget
              </button>
            )}
            {isActive && capabilities.canArchiveBudget && (
              <button className="secondary-button" type="button" onClick={() => { setArchiveOpen(true); setArchiveReason(""); setArchiveError(""); setArchiveReasonError(""); }}>
                <Archive size={15} /> Archive budget
              </button>
            )}
          </>
        )}
      />

      <ProjectSectionNav projectId={project.id} projectName={project.name} />
      <FormError error={actionError} />

      {isDraft && (editing || lineEditsDirty) && (
        <div className="cc-guidance" role="note">
          <strong>Draft changes must be resolved before activation.</strong>
          <span>Save the open budget form and all changed budget rows, or cancel/discard them, before locking original amounts.</span>
        </div>
      )}

      {(isActive || isArchived) && (
        <div className="budget-lifecycle-banner" role="note">
          <LockKeyhole size={18} aria-hidden="true" />
          <div>
            <strong>{isArchived ? "Archived budget · read-only" : "Active budget · original amounts locked"}</strong>
            <span>
              {isArchived
                ? "Historical values are preserved. Budget details, original amounts, and forecasts can no longer be changed."
                : "The original budget is locked. Authorized workspace members may record forecast changes with an audit reason."
              }
            </span>
          </div>
        </div>
      )}

      {editing && canEditMetadata && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="edit-budget-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">DRAFT METADATA</p>
              <h2 className="disp" id="edit-budget-title">Edit budget details</h2>
            </div>
          </div>
          <BudgetForm
            initialValue={budget}
            project={project}
            onSubmit={saveMetadata}
            onCancel={() => { setEditing(false); setMetadataErrors({}); setMetadataError(""); }}
            submitting={metadataBusy}
            errors={metadataErrors}
            error={metadataError}
            submitLabel="Save budget details"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="budget-information-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">BUDGET VERSION</p>
            <h2 className="disp" id="budget-information-title">Budget information</h2>
          </div>
          <StatusBadge status={budget.status} />
        </div>
        <dl className="cost-control-detail-grid budget-detail-grid">
          <div><dt>Name</dt><dd>{budget.name}</dd></div>
          <div><dt>Version</dt><dd className="mono">v{budget.version_number}</dd></div>
          <div><dt>Status</dt><dd><StatusBadge status={budget.status} /></dd></div>
          <div><dt>Currency</dt><dd className="mono">{budget.currency}</dd></div>
          <div><dt>Created</dt><dd>{formatCostControlDateTime(budget.created_at)}</dd></div>
          <div><dt>Activated</dt><dd>{formatCostControlDateTime(budget.activated_at)}</dd></div>
          <div><dt>Archived</dt><dd>{formatCostControlDateTime(budget.archived_at)}</dd></div>
          <div><dt>Budget lines</dt><dd>{lines.filter((line) => line.is_active).length}</dd></div>
        </dl>
        <div className="cost-control-detail-notes">
          <h3>Notes</h3>
          <p>{budget.notes || "No budget notes have been added."}</p>
        </div>
      </section>

      <BudgetSummary summary={summary} currency={budget.currency} />

      <BudgetTable
        projectId={project.id}
        budget={budget}
        assignments={assignments}
        phases={phases}
        costCodes={costCodes}
        lines={lines}
        summary={summary}
        canEditDraft={canEditLines}
        canUpdateForecast={canForecast}
        onRefresh={refreshBudget}
        onDirtyChange={setLineEditsDirty}
      />

      <ConfirmationDialog
        open={activationOpen}
        title="Activate budget?"
        message={(
          <div className="budget-confirmation-copy">
            <p>Activate <strong>{budget.name}</strong>?</p>
            <ul>
              <li>Original amounts become locked.</li>
              <li>At least one active budget line is required.</li>
              <li>Only one active budget may exist for this project.</li>
              <li>Activation cannot be undone through the current customer workflow.</li>
            </ul>
          </div>
        )}
        confirmLabel="Activate budget"
        busy={activationBusy}
        onConfirm={confirmActivation}
        onCancel={() => !activationBusy && setActivationOpen(false)}
      />

      <BudgetReasonDialog
        open={archiveOpen}
        title="Archive budget?"
        description={<>Archive <strong>{budget.name}</strong>? The budget becomes read-only. Historical values remain available and permanent deletion is not exposed.</>}
        confirmLabel="Archive budget"
        reasonLabel="Archive reason"
        reason={archiveReason}
        onReasonChange={(value) => { setArchiveReason(value); setArchiveReasonError(""); setArchiveError(""); }}
        reasonError={archiveReasonError}
        error={archiveError}
        busy={archiveBusy}
        onConfirm={confirmArchive}
        onCancel={() => {
          if (archiveBusy) return;
          setArchiveOpen(false);
          setArchiveReason("");
          setArchiveReasonError("");
          setArchiveError("");
        }}
      />

      <ConfirmationDialog
        open={navigationBlocker.state === "blocked"}
        title="Discard unsaved budget changes?"
        message="This draft has unsaved changes. Leaving now will discard the values you entered."
        confirmLabel="Discard and leave"
        onConfirm={() => navigationBlocker.proceed?.()}
        onCancel={() => navigationBlocker.reset?.()}
      />
    </>
  );
}
