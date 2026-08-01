import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  costControlFieldErrors,
  createPhase,
  deactivatePhase,
  getProject,
  listAllPhases,
  reorderPhases,
  updatePhase,
} from "../api/costControlApi.js";
import {
  ConfirmationDialog,
  DataState,
  FormError,
  PageHeader,
  StatusBadge,
} from "../components";
import { formatCostControlDate } from "../utils/formatters.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import PhaseForm from "./PhaseForm.jsx";

function phaseMatches(phase, search, status) {
  const active = phase.status === "active";
  if (status === "active" && !active) return false;
  if (status === "inactive" && active) return false;
  const term = search.trim().toLowerCase();
  return !term || [phase.code, phase.name, phase.description]
    .some((value) => String(value || "").toLowerCase().includes(term));
}

export default function ProjectPhasesPage() {
  const { projectId } = useParams();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [phases, setPhases] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [editor, setEditor] = useState(null);
  const [formError, setFormError] = useState("");
  const [formErrors, setFormErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [deactivateTarget, setDeactivateTarget] = useState(null);
  const [reordering, setReordering] = useState(false);

  const load = useCallback(async () => {
    setStatus("loading");
    setError("");
    try {
      const [projectRecord, records] = await Promise.all([
        getProject(projectId),
        listAllPhases(projectId, { include_inactive: true, ordering: "sort_order,code" }),
      ]);
      setProject(projectRecord);
      setPhases(records);
      setStatus("ready");
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setError(requestError.message);
      setStatus("error");
    }
  }, [projectId, refreshSession]);

  useEffect(() => { load(); }, [load]);

  const visiblePhases = useMemo(
    () => phases.filter((phase) => phaseMatches(phase, search, statusFilter)),
    [phases, search, statusFilter],
  );

  const openEditor = (phase = {}) => {
    setFormError("");
    setFormErrors({});
    setEditor(phase);
  };

  const save = async (values) => {
    if (submitting) return;
    setSubmitting(true);
    setFormError("");
    setFormErrors({});
    try {
      const saved = editor?.id
        ? await updatePhase(editor.id, values)
        : await createPhase(values);
      setPhases((current) => {
        const next = editor?.id
          ? current.map((phase) => phase.id === saved.id ? saved : phase)
          : [...current, saved];
        return next.sort((left, right) => left.sort_order - right.sort_order || left.code.localeCompare(right.code));
      });
      setEditor(null);
      notify(editor?.id ? "Phase updated." : "Phase created.");
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setFormError(requestError.message);
      setFormErrors(costControlFieldErrors(requestError));
    } finally {
      setSubmitting(false);
    }
  };

  const confirmDeactivate = async () => {
    if (!deactivateTarget || submitting) return;
    setSubmitting(true);
    try {
      const saved = await deactivatePhase(deactivateTarget.id);
      setPhases((current) => current.map((phase) => phase.id === saved.id ? saved : phase));
      setDeactivateTarget(null);
      notify("Phase deactivated.");
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setError(requestError.message);
      setDeactivateTarget(null);
    } finally {
      setSubmitting(false);
    }
  };

  const move = async (phaseId, direction) => {
    if (reordering) return;
    const index = phases.findIndex((phase) => phase.id === phaseId);
    const targetIndex = index + direction;
    if (index < 0 || targetIndex < 0 || targetIndex >= phases.length) return;
    const previous = phases;
    const next = [...phases];
    [next[index], next[targetIndex]] = [next[targetIndex], next[index]];
    setPhases(next);
    setReordering(true);
    setError("");
    try {
      const reordered = await reorderPhases(projectId, next.map((phase) => phase.id));
      setPhases(reordered);
      notify("Phase order updated.");
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setPhases(previous);
      setError(`${requestError.message} The previous phase order was restored.`);
    } finally {
      setReordering(false);
    }
  };

  const hasFilters = Boolean(search.trim()) || statusFilter !== "all";

  return (
    <div className="cc-page">
      <PageHeader
        eyebrow="Project setup"
        title={project ? `${project.name} phases` : "Project phases"}
        description="Configurable cost-control phases for this project. These are separate from the legacy development StageRecord workflow."
        actions={capabilities.canCreate ? (
          <button className="cc-button cc-button-primary" type="button" onClick={() => openEditor({})}>Add phase</button>
        ) : null}
      />
      <nav className="cc-project-tabs" aria-label="Project sections">
        <Link to={`/cost-control/projects/${projectId}`}>Overview</Link>
        <Link to={`/cost-control/projects/${projectId}/phases`} aria-current="page">Phases</Link>
        <Link to={`/cost-control/projects/${projectId}/cost-codes`}>Cost Codes</Link>
      </nav>
      <FormError error={status === "error" ? "" : error} />

      {editor && capabilities.canEdit && (
        <section className="cc-editor" aria-labelledby="phase-editor-title">
          <h2 id="phase-editor-title">{editor.id ? "Edit phase" : "Add phase"}</h2>
          <PhaseForm
            projectId={projectId}
            projectName={project?.name}
            initialValue={editor}
            onSubmit={save}
            onCancel={() => setEditor(null)}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel={editor.id ? "Update phase" : "Create phase"}
          />
        </section>
      )}

      <section className="cc-panel" aria-labelledby="phase-list-title">
        <div className="cc-panel-heading">
          <div><h2 id="phase-list-title">Project phases</h2><p>{phases.length} configured</p></div>
          <div className="cc-toolbar" role="search">
            <label><span>Search phases</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Code or name" /></label>
            <label><span>Status</span><select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All</option><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
          </div>
        </div>
        <DataState
          status={status}
          error={status === "error" ? error : null}
          onRetry={load}
          isEmpty={visiblePhases.length === 0}
          emptyTitle={hasFilters ? "No phases match" : "No project phases yet"}
          emptyMessage={hasFilters ? "Adjust the search or status filter." : "Create the first configurable cost-control phase for this project."}
        >
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead><tr><th>Order</th><th>Code</th><th>Name</th><th>Dates</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {visiblePhases.map((phase) => {
                  const absoluteIndex = phases.findIndex((item) => item.id === phase.id);
                  return (
                    <tr key={phase.id}>
                      <td><span className="cc-order-value">{phase.sort_order}</span>{capabilities.canReorder && <span className="cc-order-actions"><button type="button" onClick={() => move(phase.id, -1)} disabled={reordering || absoluteIndex === 0} aria-label={`Move ${phase.name} up`}>↑</button><button type="button" onClick={() => move(phase.id, 1)} disabled={reordering || absoluteIndex === phases.length - 1} aria-label={`Move ${phase.name} down`}>↓</button></span>}</td>
                      <td className="cc-code">{phase.code}</td>
                      <td><strong>{phase.name}</strong>{phase.description && <small>{phase.description}</small>}</td>
                      <td>{formatCostControlDate(phase.start_date)} – {formatCostControlDate(phase.target_end_date)}{phase.actual_end_date && <small>Actual: {formatCostControlDate(phase.actual_end_date)}</small>}</td>
                      <td><StatusBadge value={phase.status} /></td>
                      <td><div className="cc-row-actions">{capabilities.canEdit && <button type="button" className="cc-link-button" onClick={() => openEditor(phase)}>Edit</button>}{capabilities.canDeactivate && phase.status === "active" && <button type="button" className="cc-link-button cc-danger" onClick={() => setDeactivateTarget(phase)}>Deactivate</button>}</div></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </DataState>
      </section>
      <ConfirmationDialog
        open={Boolean(deactivateTarget)}
        title="Deactivate phase?"
        message={deactivateTarget ? `${deactivateTarget.code} — ${deactivateTarget.name} will no longer be active. Existing records are retained.` : ""}
        confirmLabel="Deactivate phase"
        onConfirm={confirmDeactivate}
        onCancel={() => setDeactivateTarget(null)}
        busy={submitting}
      />
    </div>
  );
}
