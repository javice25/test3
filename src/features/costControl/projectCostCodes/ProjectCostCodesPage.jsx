import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  costControlFieldErrors,
  createProjectCostCode,
  deactivateProjectCostCode,
  getProject,
  listAllCostCodes,
  listAllPhases,
  listAllProjectCostCodes,
  updateProjectCostCode,
} from "../api/costControlApi.js";
import {
  ConfirmationDialog,
  DataState,
  FormError,
  PageHeader,
  StatusBadge,
} from "../components";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import ProjectCostCodeForm from "./ProjectCostCodeForm.jsx";

export default function ProjectCostCodesPage() {
  const { projectId } = useParams();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [phases, setPhases] = useState([]);
  const [costCodes, setCostCodes] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [phaseFilter, setPhaseFilter] = useState("");
  const [search, setSearch] = useState("");
  const [editor, setEditor] = useState(null);
  const [formError, setFormError] = useState("");
  const [formErrors, setFormErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [deactivateTarget, setDeactivateTarget] = useState(null);

  const load = useCallback(async () => {
    setStatus("loading");
    setError("");
    try {
      const assignmentFilters = { include_inactive: true, ordering: "phase__sort_order,sort_order,cost_code__code" };
      if (phaseFilter) assignmentFilters.phase = phaseFilter;
      const [projectRecord, projectPhases, catalog, configured] = await Promise.all([
        getProject(projectId),
        listAllPhases(projectId, { include_inactive: true, ordering: "sort_order,code" }),
        listAllCostCodes({ include_inactive: true, ordering: "sort_order,code" }),
        listAllProjectCostCodes(projectId, assignmentFilters),
      ]);
      setProject(projectRecord);
      setPhases(projectPhases);
      setCostCodes(catalog);
      setAssignments(configured);
      setStatus("ready");
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setError(requestError.message);
      setStatus("error");
    }
  }, [phaseFilter, projectId, refreshSession]);

  useEffect(() => { load(); }, [load]);

  const phaseById = useMemo(() => new Map(phases.map((phase) => [phase.id, phase])), [phases]);
  const codeById = useMemo(() => new Map(costCodes.map((code) => [code.id, code])), [costCodes]);
  const visible = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return assignments;
    return assignments.filter((assignment) => {
      const phase = phaseById.get(assignment.phase);
      const code = codeById.get(assignment.cost_code);
      return [assignment.project_alias, assignment.description_override, phase?.code, phase?.name, code?.code, code?.name]
        .some((value) => String(value || "").toLowerCase().includes(term));
    });
  }, [assignments, codeById, phaseById, search]);

  const formPhases = useMemo(() => phases.filter((phase) => phase.status === "active" || phase.id === editor?.phase), [editor, phases]);
  const formCostCodes = useMemo(() => costCodes.filter((code) => code.is_active || code.id === editor?.cost_code), [costCodes, editor]);

  const openEditor = (assignment = {}) => {
    setFormError("");
    setFormErrors({});
    setEditor(assignment);
  };

  const save = async (values) => {
    if (submitting) return;
    setSubmitting(true);
    setFormError("");
    setFormErrors({});
    try {
      await (editor?.id
        ? updateProjectCostCode(editor.id, values)
        : createProjectCostCode(values));
      notify(editor?.id ? "Project cost-code assignment updated." : "Cost code assigned to project.");
      setEditor(null);
      await load();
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
      await deactivateProjectCostCode(deactivateTarget.id);
      setDeactivateTarget(null);
      notify("Project cost-code assignment deactivated.");
      await load();
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setError(requestError.message);
      setDeactivateTarget(null);
    } finally {
      setSubmitting(false);
    }
  };

  const noSetupChoices = !phases.some((phase) => phase.status === "active") || !costCodes.some((code) => code.is_active);
  const hasFilters = Boolean(search.trim()) || Boolean(phaseFilter);

  return (
    <div className="cc-page">
      <PageHeader
        eyebrow="Project setup"
        title={project ? `${project.name} cost codes` : "Project cost codes"}
        description="Configure which organization cost codes apply to each project phase. This foundation stores relationships only—no budget amounts are entered here."
        actions={capabilities.canCreate ? <button type="button" className="cc-button cc-button-primary" onClick={() => openEditor({})} disabled={noSetupChoices}>Assign cost code</button> : null}
      />
      <nav className="cc-project-tabs" aria-label="Project sections">
        <Link to={`/cost-control/projects/${projectId}`}>Overview</Link>
        <Link to={`/cost-control/projects/${projectId}/phases`}>Phases</Link>
        <Link to={`/cost-control/projects/${projectId}/cost-codes`} aria-current="page">Cost Codes</Link>
      </nav>
      <FormError error={status === "error" ? "" : error} />

      {noSetupChoices && status === "ready" && (
        <div className="cc-guidance" role="note">
          <strong>Complete project setup first.</strong>
          <span>Create an active project phase and an active organization cost code before adding an assignment.</span>
          <div><Link to={`/cost-control/projects/${projectId}/phases`}>Manage phases</Link><Link to="/cost-control/cost-codes">Manage cost codes</Link></div>
        </div>
      )}

      {editor && capabilities.canEdit && (
        <section className="cc-editor" aria-labelledby="assignment-editor-title">
          <h2 id="assignment-editor-title">{editor.id ? "Edit project cost code" : "Assign a cost code"}</h2>
          <ProjectCostCodeForm
            projectId={projectId}
            projectName={project?.name}
            initialValue={editor}
            phases={formPhases}
            costCodes={formCostCodes}
            onSubmit={save}
            onCancel={() => setEditor(null)}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel={editor.id ? "Update assignment" : "Create assignment"}
          />
        </section>
      )}

      <section className="cc-panel" aria-labelledby="assignment-list-title">
        <div className="cc-panel-heading">
          <div><h2 id="assignment-list-title">Configured cost codes</h2><p>{assignments.length} assignment{assignments.length === 1 ? "" : "s"}</p></div>
          <div className="cc-toolbar" role="search">
            <label><span>Search assignments</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Code, alias, or phase" /></label>
            <label><span>Phase</span><select value={phaseFilter} onChange={(event) => setPhaseFilter(event.target.value)}><option value="">All phases</option>{phases.map((phase) => <option key={phase.id} value={phase.id}>{phase.code} — {phase.name}</option>)}</select></label>
          </div>
        </div>
        <DataState
          status={status}
          error={status === "error" ? error : null}
          onRetry={load}
          isEmpty={visible.length === 0}
          emptyTitle={hasFilters ? "No assignments match" : "No project cost codes yet"}
          emptyMessage={hasFilters ? "Adjust the search or phase filter." : "Assign an organization cost code to a project phase to begin configuration."}
        >
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead><tr><th>Phase</th><th>Cost code</th><th>Project alias</th><th>Description override</th><th>Order</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {visible.map((assignment) => {
                  const phase = phaseById.get(assignment.phase);
                  const costCode = codeById.get(assignment.cost_code);
                  return (
                    <tr key={assignment.id}>
                      <td>{phase ? <><span className="cc-code">{phase.code}</span><small>{phase.name}</small></> : "Unavailable phase"}</td>
                      <td>{costCode ? <><span className="cc-code">{costCode.code}</span><small>{costCode.name}</small></> : "Unavailable cost code"}</td>
                      <td>{assignment.project_alias || "—"}</td>
                      <td>{assignment.description_override || "—"}</td>
                      <td>{assignment.sort_order}</td>
                      <td><StatusBadge value={assignment.is_active ? "active" : "inactive"} /></td>
                      <td><div className="cc-row-actions">{capabilities.canEdit && <button type="button" className="cc-link-button" onClick={() => openEditor(assignment)}>Edit</button>}{capabilities.canDeactivate && assignment.is_active && <button type="button" className="cc-link-button cc-danger" onClick={() => setDeactivateTarget(assignment)}>Deactivate</button>}</div></td>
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
        title="Deactivate assignment?"
        message="This relationship will become inactive. The project, phase, and organization cost code will be retained."
        confirmLabel="Deactivate assignment"
        onConfirm={confirmDeactivate}
        onCancel={() => setDeactivateTarget(null)}
        busy={submitting}
      />
    </div>
  );
}
