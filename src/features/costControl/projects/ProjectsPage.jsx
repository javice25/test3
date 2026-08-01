import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Archive, Eye, Landmark, Pencil, Plus, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import {
  createProject,
  deactivateProject,
  fieldErrors,
  listAllEntities,
  listProjects,
  normalizePagination,
} from "../api/costControlApi.js";
import {
  ConfirmationDialog,
  DataState,
  DataTable,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import {
  formatCostControlDate,
  formatEntityName,
} from "../utils/formatters.js";
import ProjectForm from "./ProjectForm.jsx";

const EMPTY_PAGE = {
  results: [],
  count: 0,
  page: 1,
  pageSize: 50,
  totalPages: 1,
  next: null,
  previous: null,
};

function positivePage(value) {
  const parsed = Number.parseInt(value, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 1;
}

function projectStatusFilter(value) {
  return ["inactive", "all"].includes(value) ? value : "active";
}

function projectEmptyCopy(search, status, entityId) {
  if (search || entityId) {
    return {
      title: "No projects match these filters",
      message: "Try another search, entity, or project status.",
    };
  }
  if (status === "inactive") {
    return {
      title: "No inactive projects",
      message: "Deactivated projects will appear here.",
    };
  }
  return {
    title: status === "all" ? "No projects configured" : "No active projects",
    message: "Create a legal entity first, then add the workspace's first project.",
  };
}

export default function ProjectsPage() {
  const { capabilities, notify, refreshSession, session } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const search = searchParams.get("search")?.trim() || "";
  const statusFilter = projectStatusFilter(searchParams.get("status"));
  const requestedPage = positivePage(searchParams.get("page"));
  const requestedEntity = searchParams.get("entity") || "";
  const creating = capabilities.canCreate && searchParams.get("new") === "1";

  const [searchInput, setSearchInput] = useState(search);
  const [entities, setEntities] = useState([]);
  const [entitiesStatus, setEntitiesStatus] = useState("loading");
  const [entitiesError, setEntitiesError] = useState(null);
  const [page, setPage] = useState(EMPTY_PAGE);
  const [status, setStatus] = useState("idle");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [deactivateTarget, setDeactivateTarget] = useState(null);
  const [deactivating, setDeactivating] = useState(false);
  const projectRequestRef = useRef(0);
  const entityRequestRef = useRef(0);

  useEffect(() => setSearchInput(search), [search]);

  const entityMap = useMemo(
    () => new Map(entities.map((entity) => [String(entity.id), entity])),
    [entities],
  );
  const selectedEntity = entityMap.has(String(requestedEntity))
    ? String(requestedEntity)
    : "";

  const loadEntityOptions = useCallback(async () => {
    const requestId = entityRequestRef.current + 1;
    entityRequestRef.current = requestId;
    setEntitiesStatus("loading");
    setEntitiesError(null);
    try {
      const records = await listAllEntities({
        include_inactive: true,
        ordering: "code,id",
      });
      if (requestId !== entityRequestRef.current) return;
      setEntities(records);
      setEntitiesStatus("ready");
    } catch (requestError) {
      if (requestId !== entityRequestRef.current) return;
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      setEntitiesError(requestError);
      setEntitiesStatus("error");
    }
  }, [refreshSession]);

  useEffect(() => {
    loadEntityOptions();
  }, [loadEntityOptions]);

  const loadProjects = useCallback(async () => {
    if (entitiesStatus !== "ready") return;
    const requestId = projectRequestRef.current + 1;
    projectRequestRef.current = requestId;
    setStatus("loading");
    setError(null);
    const filters = {
      search,
      ordering: "code,id",
      page: requestedPage,
      page_size: 50,
    };
    if (statusFilter === "all") filters.include_inactive = true;
    else filters.status = statusFilter;
    // A URL-provided entity is never sent until it matches a tenant-scoped API option.
    if (selectedEntity) filters.entity = selectedEntity;

    try {
      const payload = await listProjects(filters);
      if (requestId !== projectRequestRef.current) return;
      const nextPage = normalizePagination(payload, requestedPage);
      setPage(nextPage);
      setStatus("ready");
    } catch (requestError) {
      if (requestId !== projectRequestRef.current) return;
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      setError(requestError);
      setStatus("error");
    }
  }, [entitiesStatus, refreshSession, requestedPage, search, selectedEntity, statusFilter]);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const updateQuery = (updates, { replace = false } = {}) => {
    const next = new URLSearchParams(searchParams);
    for (const [key, value] of Object.entries(updates)) {
      if (value === undefined || value === null || value === "" || value === false) {
        next.delete(key);
      } else {
        next.set(key, String(value));
      }
    }
    setSearchParams(next, { replace });
  };

  const closeCreate = () => {
    setFormErrors({});
    setFormError("");
    updateQuery({ new: null }, { replace: true });
  };

  const submitProject = async (values) => {
    if (submitting || !capabilities.canCreate) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      await createProject(values);
      notify("Project created successfully.");
      closeCreate();
      await loadProjects();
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
    if (!deactivateTarget || deactivating || !capabilities.canDeactivate) return;
    setDeactivating(true);
    try {
      await deactivateProject(deactivateTarget.id);
      setDeactivateTarget(null);
      notify("Project deactivated. Its phases and assignments were retained.");
      await loadProjects();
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

  const combinedStatus = entitiesStatus === "loading"
    ? "loading"
    : entitiesStatus === "error"
      ? "error"
      : status;
  const combinedError = entitiesError || error;
  const retry = entitiesStatus === "error" ? loadEntityOptions : loadProjects;
  const empty = projectEmptyCopy(search, statusFilter, selectedEntity);
  const columns = [
    {
      key: "code",
      label: "Code",
      render: (project) => (
        <Link className="cost-control-record-link mono" to={`/cost-control/projects/${project.id}`}>
          {project.code}
        </Link>
      ),
    },
    { key: "name", label: "Project name" },
    {
      key: "entity",
      label: "Entity",
      render: (project) => {
        const entity = entityMap.get(String(project.entity));
        return entity ? (
          <Link to={`/cost-control/entities/${entity.id}`}>{formatEntityName(entity)}</Link>
        ) : "Entity unavailable";
      },
    },
    {
      key: "project_type",
      label: "Type",
      render: (project) => project.project_type || "\u2014",
    },
    {
      key: "dates",
      label: "Schedule",
      render: (project) => (
        <span className="cost-control-date-range">
          {formatCostControlDate(project.start_date)} \u2192 {formatCostControlDate(project.target_completion_date)}
        </span>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (project) => <StatusBadge status={project.status} />,
    },
    {
      key: "actions",
      label: "Actions",
      className: "cost-control-actions-column",
      render: (project) => (
        <div className="cost-control-row-actions">
          <Link className="cc-button cc-button-secondary cc-button-small" to={`/cost-control/projects/${project.id}`}>
            <Eye size={14} /> View
          </Link>
          {capabilities.canEdit && (
            <Link className="cc-button cc-button-secondary cc-button-small" to={`/cost-control/projects/${project.id}?edit=1`}>
              <Pencil size={14} /> Edit
            </Link>
          )}
          {capabilities.canDeactivate && project.status !== "inactive" && (
            <button
              className="cc-button cc-button-secondary cc-button-small"
              type="button"
              onClick={() => setDeactivateTarget(project)}
            >
              <Archive size={14} /> Deactivate
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        eyebrow="PROJECT FOUNDATION"
        title="Projects"
        description="Configure cost-control projects and their legal entity relationships."
        actions={capabilities.canCreate && (
          <button className="primary-button" type="button" onClick={() => updateQuery({ new: 1 })}>
            <Plus size={16} /> Add project
          </button>
        )}
      />

      {creating && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="create-project-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">NEW RECORD</p>
              <h2 className="disp" id="create-project-title">Create a project</h2>
            </div>
          </div>
          {entitiesStatus === "loading" ? (
            <DataState status="loading" compact />
          ) : entitiesStatus === "error" ? (
            <DataState status="error" error={entitiesError} onRetry={loadEntityOptions} compact />
          ) : entities.length === 0 ? (
            <div className="cost-control-inline-empty">
              <Landmark size={18} />
              <div>
                <strong>Create an entity first</strong>
                <p>A project must reference an entity returned by this workspace's entity API.</p>
                <Link className="cc-button cc-button-secondary" to="/cost-control/entities?new=1">Add entity</Link>
              </div>
            </div>
          ) : (
            <ProjectForm
              entities={entities}
              defaultTimezone={session.organization?.timezone_name || "UTC"}
              onSubmit={submitProject}
              onCancel={closeCreate}
              submitting={submitting}
              errors={formErrors}
              error={formError}
              submitLabel="Create project"
            />
          )}
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="project-list-title">
        <div className="cost-control-panel-heading cost-control-list-heading">
          <div>
            <p className="cost-control-eyebrow mono">WORKSPACE PROJECTS</p>
            <h2 className="disp" id="project-list-title">Project records</h2>
            {combinedStatus === "ready" && <span>{page.count} record{page.count === 1 ? "" : "s"}</span>}
          </div>
          <form
            className="cost-control-list-toolbar"
            role="search"
            onSubmit={(event) => {
              event.preventDefault();
              updateQuery({ search: searchInput.trim(), page: null });
            }}
          >
            <label className="cost-control-search-field">
              <span className="sr-only">Search projects</span>
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="Search projects"
                maxLength={200}
              />
            </label>
            <button className="cc-button cc-button-secondary" type="submit">Search</button>
            <label>
              <span className="sr-only">Filter by entity</span>
              <select
                aria-label="Filter projects by entity"
                value={selectedEntity}
                disabled={entitiesStatus !== "ready"}
                onChange={(event) => updateQuery({ entity: event.target.value, page: null })}
              >
                <option value="">All entities</option>
                {entities.map((entity) => (
                  <option key={entity.id} value={entity.id}>
                    {entity.code} \u2014 {formatEntityName(entity)}{entity.status === "inactive" ? " (inactive)" : ""}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span className="sr-only">Project status</span>
              <select
                aria-label="Project status"
                value={statusFilter}
                onChange={(event) => updateQuery({ status: event.target.value, page: null })}
              >
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
                <option value="all">All statuses</option>
              </select>
            </label>
          </form>
        </div>

        <DataState
          status={combinedStatus}
          error={combinedError}
          onRetry={retry}
          isEmpty={combinedStatus === "ready" && page.results.length === 0}
          emptyTitle={empty.title}
          emptyMessage={empty.message}
        >
          <DataTable
            ariaLabel="Projects"
            caption="Projects available in the authenticated workspace"
            columns={columns}
            rows={page.results}
          />
          {page.totalPages > 1 && (
            <nav className="cost-control-pagination" aria-label="Project pages">
              <button
                className="cc-button cc-button-secondary"
                type="button"
                disabled={!page.previous || combinedStatus === "loading"}
                onClick={() => updateQuery({ page: page.page - 1 })}
              >
                Previous
              </button>
              <span>Page {page.page} of {page.totalPages}</span>
              <button
                className="cc-button cc-button-secondary"
                type="button"
                disabled={!page.next || combinedStatus === "loading"}
                onClick={() => updateQuery({ page: page.page + 1 })}
              >
                Next
              </button>
            </nav>
          )}
        </DataState>
      </section>

      <ConfirmationDialog
        open={Boolean(deactivateTarget)}
        title="Deactivate project?"
        message={deactivateTarget && (
          <>Deactivate <strong>{deactivateTarget.name}</strong>? It will be hidden from active lists. Its phases and cost-code assignments remain stored, and reactivation is not available through this API.</>
        )}
        confirmLabel="Deactivate project"
        busy={deactivating}
        onConfirm={confirmDeactivate}
        onCancel={() => !deactivating && setDeactivateTarget(null)}
      />
    </>
  );
}
