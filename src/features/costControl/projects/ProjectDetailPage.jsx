import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Archive, ArrowLeft, Landmark, Pencil } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  deactivateProject,
  fieldErrors,
  getProject,
  listAllEntities,
  updateProject,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  ConfirmationDialog,
  LoadingState,
  PageHeader,
  SectionNav,
  StatusBadge,
} from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import {
  formatCostControlDate,
  formatCostControlDateTime,
  formatEntityName,
} from "../utils/formatters.js";
import ProjectForm from "./ProjectForm.jsx";

const FUTURE_SECTIONS = [
  "Budget",
  "Commitments",
  "Change Orders",
  "Invoices",
  "Documents",
  "Draws",
];

function editValue(project) {
  return {
    entity: project.entity || "",
    code: project.code || "",
    name: project.name || "",
    description: project.description || "",
    project_type: project.project_type || "",
    currency: project.currency || "",
    timezone: project.timezone || "",
    start_date: project.start_date || "",
    target_completion_date: project.target_completion_date || "",
    external_id: project.external_id || "",
  };
}

function errorTitle(error) {
  if (error?.status === 404) return "Project not found";
  if (error?.status === 403) return "Project access denied";
  return "Project could not be loaded";
}

export default function ProjectDetailPage() {
  const { projectId } = useParams();
  const { capabilities, notify, refreshSession, session } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const editing = capabilities.canEdit && searchParams.get("edit") === "1";
  const [project, setProject] = useState(null);
  const [entities, setEntities] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [deactivating, setDeactivating] = useState(false);
  const requestRef = useRef(0);

  const loadProject = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    try {
      const [projectPayload, entityRecords] = await Promise.all([
        getProject(projectId),
        listAllEntities({ include_inactive: true, ordering: "code,id" }),
      ]);
      if (requestId !== requestRef.current) return;
      setProject(projectPayload);
      setEntities(entityRecords);
      setStatus("ready");
    } catch (requestError) {
      if (requestId !== requestRef.current) return;
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      setError(requestError);
      setStatus("error");
    }
  }, [projectId, refreshSession]);

  useEffect(() => {
    loadProject();
  }, [loadProject]);

  const entityMap = useMemo(
    () => new Map(entities.map((entity) => [String(entity.id), entity])),
    [entities],
  );
  const entity = project ? entityMap.get(String(project.entity)) : null;
  const initialValue = useMemo(
    () => (project ? editValue(project) : undefined),
    [project],
  );

  const closeEdit = () => {
    setFormErrors({});
    setFormError("");
    const next = new URLSearchParams(searchParams);
    next.delete("edit");
    setSearchParams(next, { replace: true });
  };

  const openEdit = () => {
    const next = new URLSearchParams(searchParams);
    next.set("edit", "1");
    setSearchParams(next);
  };

  const submitProject = async (values) => {
    if (submitting || !capabilities.canEdit) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      const updated = await updateProject(projectId, values);
      setProject(updated);
      notify("Project changes saved.");
      closeEdit();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      const nextErrors = fieldErrors(requestError);
      setFormErrors(nextErrors);
      if (Object.keys(nextErrors).length === 0) setFormError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const confirmDeactivate = async () => {
    if (deactivating || !capabilities.canDeactivate) return;
    setDeactivating(true);
    try {
      const updated = await deactivateProject(projectId);
      setProject(updated);
      setConfirming(false);
      notify("Project deactivated. Its phases and assignments were retained.");
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setDeactivating(false);
    }
  };

  if (status === "loading") {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT OVERVIEW"
          title="Loading project"
          actions={<Link className="secondary-button" to="/cost-control/projects"><ArrowLeft size={15} /> Projects</Link>}
        />
        <LoadingState title="Loading project" message="Retrieving project and entity information." />
      </>
    );
  }

  if (status === "error" || !project) {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT OVERVIEW"
          title={errorTitle(error)}
          actions={<Link className="secondary-button" to="/cost-control/projects"><ArrowLeft size={15} /> Projects</Link>}
        />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={loadProject} />
      </>
    );
  }

  const navigation = [
    { to: `/cost-control/projects/${project.id}`, label: "Overview", end: true },
    { to: `/cost-control/projects/${project.id}/phases`, label: "Phases" },
    { to: `/cost-control/projects/${project.id}/cost-codes`, label: "Cost Codes" },
  ];

  return (
    <>
      <PageHeader
        eyebrow={`PROJECT ${project.code}`}
        title={project.name}
        description="Cost-control project foundation and configuration."
        actions={
          <>
            <Link className="secondary-button" to="/cost-control/projects">
              <ArrowLeft size={15} /> Projects
            </Link>
            {capabilities.canEdit && !editing && (
              <button className="primary-button" type="button" onClick={openEdit}>
                <Pencil size={15} /> Edit project
              </button>
            )}
            {capabilities.canDeactivate && project.status !== "inactive" && (
              <button className="secondary-button" type="button" onClick={() => setConfirming(true)}>
                <Archive size={15} /> Deactivate
              </button>
            )}
          </>
        }
      />

      <SectionNav label={`${project.name} sections`} items={navigation} />

      {editing && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="edit-project-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">EDIT RECORD</p>
              <h2 className="disp" id="edit-project-title">Project information</h2>
            </div>
          </div>
          <ProjectForm
            initialValue={initialValue}
            entities={entities}
            defaultTimezone={session.organization?.timezone_name || "UTC"}
            onSubmit={submitProject}
            onCancel={closeEdit}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Save changes"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="project-overview-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">OVERVIEW</p>
            <h2 className="disp" id="project-overview-title">Project information</h2>
          </div>
          <StatusBadge status={project.status} />
        </div>
        <dl className="cost-control-detail-grid">
          <div><dt>Project code</dt><dd className="mono">{project.code}</dd></div>
          <div><dt>Project name</dt><dd>{project.name}</dd></div>
          <div>
            <dt>Legal entity</dt>
            <dd>
              {entity ? (
                <Link to={`/cost-control/entities/${entity.id}`}>
                  <Landmark size={14} /> {formatEntityName(entity)}
                </Link>
              ) : "Entity unavailable"}
            </dd>
          </div>
          <div><dt>Project type</dt><dd>{project.project_type || "\u2014"}</dd></div>
          <div><dt>Status</dt><dd><StatusBadge status={project.status} /></dd></div>
          <div><dt>Currency</dt><dd className="mono">{project.currency}</dd></div>
          <div><dt>Timezone</dt><dd>{project.timezone}</dd></div>
          <div><dt>Start date</dt><dd>{formatCostControlDate(project.start_date)}</dd></div>
          <div><dt>Target completion</dt><dd>{formatCostControlDate(project.target_completion_date)}</dd></div>
          <div><dt>External ID</dt><dd>{project.external_id || "\u2014"}</dd></div>
          <div><dt>Created</dt><dd>{formatCostControlDateTime(project.created_at)}</dd></div>
          <div><dt>Last updated</dt><dd>{formatCostControlDateTime(project.updated_at)}</dd></div>
        </dl>
        <div className="cost-control-detail-notes">
          <h3>Description</h3>
          <p>{project.description || "No project description has been added."}</p>
        </div>
      </section>

      <section className="cost-control-panel cost-control-future" aria-labelledby="future-workflows-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">LATER PHASES</p>
            <h2 className="disp" id="future-workflows-title">Future project workflows</h2>
          </div>
        </div>
        <p className="cost-control-page-description cost-control-muted">
          These areas are intentionally unavailable in the foundation release. They contain no financial data and do not trigger API requests.
        </p>
        <div className="cost-control-summary cost-control-future-grid">
          {FUTURE_SECTIONS.map((label) => (
            <article className="cost-control-summary-card cost-control-future-card" key={label}>
              <strong>{label}</strong>
              <span>Planned for a later phase \u00b7 Not available</span>
            </article>
          ))}
        </div>
      </section>

      <ConfirmationDialog
        open={confirming}
        title="Deactivate project?"
        message={<>Deactivate <strong>{project.name}</strong>? It will be hidden from active lists. Its phases and assignments remain intact, and reactivation is not available through this API.</>}
        confirmLabel="Deactivate project"
        busy={deactivating}
        onConfirm={confirmDeactivate}
        onCancel={() => !deactivating && setConfirming(false)}
      />
    </>
  );
}
