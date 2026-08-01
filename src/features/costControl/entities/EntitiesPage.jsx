import { useCallback, useEffect, useRef, useState } from "react";
import { Archive, Eye, Pencil, Plus, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import {
  createEntity,
  deactivateEntity,
  fieldErrors,
  listEntities,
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
import { formatCostControlDateTime } from "../utils/formatters.js";
import EntityForm from "./EntityForm.jsx";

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

function entityStatusFilter(value) {
  return ["inactive", "all"].includes(value) ? value : "active";
}

function entityEmptyCopy(search, status) {
  if (search) {
    return {
      title: "No entities match this search",
      message: "Try another code, legal name, display name, or entity type.",
    };
  }
  if (status === "inactive") {
    return {
      title: "No inactive entities",
      message: "Deactivated legal entities will appear here.",
    };
  }
  if (status === "all") {
    return {
      title: "No entities configured",
      message: "Create the first legal ownership record for this workspace.",
    };
  }
  return {
    title: "No active entities",
    message: "Create an entity before configuring a project.",
  };
}

export default function EntitiesPage() {
  const { capabilities, notify, refreshSession } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const search = searchParams.get("search")?.trim() || "";
  const statusFilter = entityStatusFilter(searchParams.get("status"));
  const requestedPage = positivePage(searchParams.get("page"));
  const creating = capabilities.canCreate && searchParams.get("new") === "1";

  const [searchInput, setSearchInput] = useState(search);
  const [page, setPage] = useState(EMPTY_PAGE);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [deactivateTarget, setDeactivateTarget] = useState(null);
  const [deactivating, setDeactivating] = useState(false);
  const requestRef = useRef(0);

  useEffect(() => setSearchInput(search), [search]);

  const loadEntities = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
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

    try {
      const payload = await listEntities(filters);
      if (requestId !== requestRef.current) return;
      const nextPage = normalizePagination(payload, requestedPage);
      setPage(nextPage);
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
  }, [refreshSession, requestedPage, search, statusFilter]);

  useEffect(() => {
    loadEntities();
  }, [loadEntities]);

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

  const submitEntity = async (values) => {
    if (submitting || !capabilities.canCreate) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      await createEntity(values);
      notify("Entity created successfully.");
      closeCreate();
      await loadEntities();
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
      await deactivateEntity(deactivateTarget.id);
      notify("Entity deactivated. Existing related records were not deleted.");
      setDeactivateTarget(null);
      await loadEntities();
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

  const columns = [
    {
      key: "code",
      label: "Code",
      render: (entity) => (
        <Link className="cost-control-record-link mono" to={`/cost-control/entities/${entity.id}`}>
          {entity.code}
        </Link>
      ),
    },
    { key: "legal_name", label: "Legal name" },
    {
      key: "display_name",
      label: "Display name",
      render: (entity) => entity.display_name || "\u2014",
    },
    { key: "entity_type", label: "Entity type" },
    {
      key: "status",
      label: "Status",
      render: (entity) => <StatusBadge status={entity.status} />,
    },
    {
      key: "updated_at",
      label: "Updated",
      render: (entity) => formatCostControlDateTime(entity.updated_at),
    },
    {
      key: "actions",
      label: "Actions",
      className: "cost-control-actions-column",
      render: (entity) => (
        <div className="cost-control-row-actions">
          <Link className="cc-button cc-button-secondary cc-button-small" to={`/cost-control/entities/${entity.id}`}>
            <Eye size={14} /> View
          </Link>
          {capabilities.canEdit && (
            <Link className="cc-button cc-button-secondary cc-button-small" to={`/cost-control/entities/${entity.id}?edit=1`}>
              <Pencil size={14} /> Edit
            </Link>
          )}
          {capabilities.canDeactivate && entity.status !== "inactive" && (
            <button
              className="cc-button cc-button-secondary cc-button-small"
              type="button"
              onClick={() => setDeactivateTarget(entity)}
            >
              <Archive size={14} /> Deactivate
            </button>
          )}
        </div>
      ),
    },
  ];
  const empty = entityEmptyCopy(search, statusFilter);

  return (
    <>
      <PageHeader
        eyebrow="LEGAL OWNERSHIP"
        title="Entities"
        description="Manage the legal entities that own or sponsor projects in this workspace."
        actions={capabilities.canCreate && (
          <button className="primary-button" type="button" onClick={() => updateQuery({ new: 1 })}>
            <Plus size={16} /> Add entity
          </button>
        )}
      />

      {creating && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="create-entity-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">NEW RECORD</p>
              <h2 className="disp" id="create-entity-title">Create an entity</h2>
            </div>
          </div>
          <EntityForm
            onSubmit={submitEntity}
            onCancel={closeCreate}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Create entity"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="entity-list-title">
        <div className="cost-control-panel-heading cost-control-list-heading">
          <div>
            <p className="cost-control-eyebrow mono">ORGANIZATION CATALOG</p>
            <h2 className="disp" id="entity-list-title">Entity records</h2>
            {status === "ready" && <span>{page.count} record{page.count === 1 ? "" : "s"}</span>}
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
              <span className="sr-only">Search entities</span>
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="Search entities"
                maxLength={200}
              />
            </label>
            <button className="cc-button cc-button-secondary" type="submit">Search</button>
            <label>
              <span className="sr-only">Entity status</span>
              <select
                aria-label="Entity status"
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
          status={status}
          error={error}
          onRetry={loadEntities}
          isEmpty={status === "ready" && page.results.length === 0}
          emptyTitle={empty.title}
          emptyMessage={empty.message}
        >
          <DataTable
            ariaLabel="Entities"
            caption="Legal entities available in the authenticated workspace"
            columns={columns}
            rows={page.results}
          />
          {page.totalPages > 1 && (
            <nav className="cost-control-pagination" aria-label="Entity pages">
              <button
                className="cc-button cc-button-secondary"
                type="button"
                disabled={!page.previous || status === "loading"}
                onClick={() => updateQuery({ page: page.page - 1 })}
              >
                Previous
              </button>
              <span>Page {page.page} of {page.totalPages}</span>
              <button
                className="cc-button cc-button-secondary"
                type="button"
                disabled={!page.next || status === "loading"}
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
        title="Deactivate entity?"
        message={deactivateTarget && (
          <>Deactivate <strong>{deactivateTarget.display_name || deactivateTarget.legal_name}</strong>? The entity will be hidden from active lists. Related records are retained, and this API does not provide reactivation.</>
        )}
        confirmLabel="Deactivate entity"
        busy={deactivating}
        onConfirm={confirmDeactivate}
        onCancel={() => !deactivating && setDeactivateTarget(null)}
      />
    </>
  );
}
