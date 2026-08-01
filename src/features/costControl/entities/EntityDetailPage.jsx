import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Archive, ArrowLeft, FolderKanban, Pencil } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  deactivateEntity,
  fieldErrors,
  getEntity,
  updateEntity,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  ConfirmationDialog,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import { formatCostControlDateTime } from "../utils/formatters.js";
import EntityForm from "./EntityForm.jsx";

function editValue(entity) {
  return {
    code: entity.code || "",
    legal_name: entity.legal_name || "",
    display_name: entity.display_name || "",
    entity_type: entity.entity_type || "",
    external_id: entity.external_id || "",
    notes: entity.notes || "",
  };
}

function errorTitle(error) {
  if (error?.status === 404) return "Entity not found";
  if (error?.status === 403) return "Entity access denied";
  return "Entity could not be loaded";
}

export default function EntityDetailPage() {
  const { entityId } = useParams();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const editing = capabilities.canEdit && searchParams.get("edit") === "1";
  const [entity, setEntity] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [deactivating, setDeactivating] = useState(false);
  const requestRef = useRef(0);

  const loadEntity = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    try {
      const payload = await getEntity(entityId);
      if (requestId !== requestRef.current) return;
      setEntity(payload);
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
  }, [entityId, refreshSession]);

  useEffect(() => {
    loadEntity();
  }, [loadEntity]);

  const initialValue = useMemo(
    () => (entity ? editValue(entity) : undefined),
    [entity],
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

  const submitEntity = async (values) => {
    if (submitting || !capabilities.canEdit) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      const updated = await updateEntity(entityId, values);
      setEntity(updated);
      notify("Entity changes saved.");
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
      const updated = await deactivateEntity(entityId);
      setEntity(updated);
      setConfirming(false);
      notify("Entity deactivated. Related projects and records were retained.");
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
          eyebrow="ENTITY DETAILS"
          title="Loading entity"
          actions={<Link className="secondary-button" to="/cost-control/entities"><ArrowLeft size={15} /> Entities</Link>}
        />
        <LoadingState title="Loading entity" message="Retrieving the legal entity record." />
      </>
    );
  }

  if (status === "error" || !entity) {
    return (
      <>
        <PageHeader
          eyebrow="ENTITY DETAILS"
          title={errorTitle(error)}
          actions={<Link className="secondary-button" to="/cost-control/entities"><ArrowLeft size={15} /> Entities</Link>}
        />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={loadEntity} />
      </>
    );
  }

  return (
    <>
      <PageHeader
        eyebrow={`ENTITY ${entity.code}`}
        title={entity.display_name || entity.legal_name}
        description={entity.legal_name}
        actions={
          <>
            <Link className="secondary-button" to="/cost-control/entities">
              <ArrowLeft size={15} /> Entities
            </Link>
            <Link className="secondary-button" to={`/cost-control/projects?entity=${encodeURIComponent(entity.id)}`}>
              <FolderKanban size={15} /> View projects
            </Link>
            {capabilities.canEdit && !editing && (
              <button className="primary-button" type="button" onClick={openEdit}>
                <Pencil size={15} /> Edit entity
              </button>
            )}
            {capabilities.canDeactivate && entity.status !== "inactive" && (
              <button className="secondary-button" type="button" onClick={() => setConfirming(true)}>
                <Archive size={15} /> Deactivate
              </button>
            )}
          </>
        }
      />

      {editing && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="edit-entity-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">EDIT RECORD</p>
              <h2 className="disp" id="edit-entity-title">Entity information</h2>
            </div>
          </div>
          <EntityForm
            initialValue={initialValue}
            onSubmit={submitEntity}
            onCancel={closeEdit}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Save changes"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="entity-overview-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">OVERVIEW</p>
            <h2 className="disp" id="entity-overview-title">Legal entity record</h2>
          </div>
          <StatusBadge status={entity.status} />
        </div>
        <dl className="cost-control-detail-grid">
          <div><dt>Entity code</dt><dd className="mono">{entity.code}</dd></div>
          <div><dt>Legal name</dt><dd>{entity.legal_name}</dd></div>
          <div><dt>Display name</dt><dd>{entity.display_name || "\u2014"}</dd></div>
          <div><dt>Entity type</dt><dd>{entity.entity_type}</dd></div>
          <div><dt>External ID</dt><dd>{entity.external_id || "\u2014"}</dd></div>
          <div><dt>Status</dt><dd><StatusBadge status={entity.status} /></dd></div>
          <div><dt>Created</dt><dd>{formatCostControlDateTime(entity.created_at)}</dd></div>
          <div><dt>Last updated</dt><dd>{formatCostControlDateTime(entity.updated_at)}</dd></div>
        </dl>
        <div className="cost-control-detail-notes">
          <h3>Notes</h3>
          <p>{entity.notes || "No notes have been added for this entity."}</p>
        </div>
      </section>

      <ConfirmationDialog
        open={confirming}
        title="Deactivate entity?"
        message={<>Deactivate <strong>{entity.display_name || entity.legal_name}</strong>? It will be hidden from active lists. Related records remain intact, and reactivation is not available through this API.</>}
        confirmLabel="Deactivate entity"
        busy={deactivating}
        onConfirm={confirmDeactivate}
        onCancel={() => !deactivating && setConfirming(false)}
      />
    </>
  );
}
