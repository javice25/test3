import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import {
  costControlFieldErrors,
  createCostCode,
  deactivateCostCode,
  getCostCodeHierarchy,
  listAllCostCodes,
  updateCostCode,
} from "../api/costControlApi.js";
import {
  ConfirmationDialog,
  DataState,
  FormError,
  PageHeader,
  StatusBadge,
} from "../components";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import CostCodeForm from "./CostCodeForm.jsx";

function flattenHierarchy(nodes, depth = 0, result = []) {
  for (const node of nodes || []) {
    result.push({ ...node, depth });
    flattenHierarchy(node.children, depth + 1, result);
  }
  return result;
}

function matches(code, search, status) {
  if (status === "active" && !code.is_active) return false;
  if (status === "inactive" && code.is_active) return false;
  const term = search.trim().toLowerCase();
  return !term || [code.code, code.name, code.description, code.external_id]
    .some((value) => String(value || "").toLowerCase().includes(term));
}

export default function CostCodesPage() {
  const { capabilities, notify, refreshSession } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const openedFromQuery = useRef(false);
  const [records, setRecords] = useState([]);
  const [hierarchy, setHierarchy] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("active");
  const [editor, setEditor] = useState(null);
  const [formError, setFormError] = useState("");
  const [formErrors, setFormErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [deactivateTarget, setDeactivateTarget] = useState(null);

  const load = useCallback(async () => {
    setStatus("loading");
    setError("");
    try {
      const [catalog, tree] = await Promise.all([
        listAllCostCodes({ include_inactive: true, ordering: "sort_order,code" }),
        getCostCodeHierarchy({ include_inactive: true, ordering: "sort_order,code" }),
      ]);
      setRecords(catalog);
      setHierarchy(tree?.results || []);
      setStatus("ready");
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setError(requestError.message);
      setStatus("error");
    }
  }, [refreshSession]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!openedFromQuery.current && searchParams.get("new") === "1" && capabilities.canCreate) {
      openedFromQuery.current = true;
      setEditor({});
      setSearchParams({}, { replace: true });
    }
  }, [capabilities.canCreate, searchParams, setSearchParams]);

  const flat = useMemo(() => flattenHierarchy(hierarchy), [hierarchy]);
  const visible = useMemo(() => flat.filter((code) => matches(code, search, statusFilter)), [flat, search, statusFilter]);
  const byId = useMemo(() => new Map(records.map((record) => [record.id, record])), [records]);

  const openEditor = (record = {}) => {
    setFormError("");
    setFormErrors({});
    setEditor(record);
  };

  const save = async (values) => {
    if (submitting) return;
    setSubmitting(true);
    setFormError("");
    setFormErrors({});
    try {
      if (editor?.id) await updateCostCode(editor.id, values);
      else await createCostCode(values);
      notify(editor?.id ? "Cost code updated." : "Cost code created.");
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
      await deactivateCostCode(deactivateTarget.id);
      setDeactivateTarget(null);
      notify("Cost code deactivated.");
      await load();
    } catch (requestError) {
      if (requestError.status === 401) refreshSession();
      setError(requestError.message);
      setDeactivateTarget(null);
    } finally {
      setSubmitting(false);
    }
  };

  const hasFilters = Boolean(search.trim()) || statusFilter !== "all";

  return (
    <div className="cc-page">
      <PageHeader
        eyebrow="Organization catalog"
        title="Cost codes"
        description="Maintain the reusable cost-code hierarchy for the current workspace. The backend remains authoritative for cycle prevention."
        actions={capabilities.canCreate ? <button type="button" className="cc-button cc-button-primary" onClick={() => openEditor({})}>Add cost code</button> : null}
      />
      <FormError error={status === "error" ? "" : error} />

      {editor && capabilities.canEdit && (
        <section className="cc-editor" aria-labelledby="cost-code-editor-title">
          <h2 id="cost-code-editor-title">{editor.id ? "Edit cost code" : editor.parent ? "Add child cost code" : "Add cost code"}</h2>
          <CostCodeForm
            initialValue={editor}
            parentChoices={records}
            onSubmit={save}
            onCancel={() => setEditor(null)}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel={editor.id ? "Update cost code" : "Create cost code"}
          />
        </section>
      )}

      <section className="cc-panel" aria-labelledby="cost-code-list-title">
        <div className="cc-panel-heading">
          <div><h2 id="cost-code-list-title">Organization catalog</h2><p>{records.length} cost codes across all statuses</p></div>
          <div className="cc-toolbar" role="search">
            <label><span>Search cost codes</span><input type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Code or name" /></label>
            <label><span>Status</span><select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="active">Active</option><option value="inactive">Inactive</option><option value="all">All</option></select></label>
          </div>
        </div>
        <DataState
          status={status}
          error={status === "error" ? error : null}
          onRetry={load}
          isEmpty={visible.length === 0}
          emptyTitle={hasFilters ? "No cost codes match" : "No cost codes yet"}
          emptyMessage={hasFilters ? "Adjust the search or status filter." : "Create a top-level code, then add child codes as your catalog develops."}
        >
          <div className="cc-table-wrap">
            <table className="cc-table cc-hierarchy-table">
              <thead><tr><th>Code</th><th>Name</th><th>Parent</th><th>Depth</th><th>Order</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>
                {visible.map((costCode) => (
                  <tr key={costCode.id}>
                    <td className="cc-code"><span className="cc-hierarchy-indent" style={{ "--cc-depth": costCode.depth }} aria-hidden="true" />{costCode.code}</td>
                    <td><strong>{costCode.name}</strong>{costCode.description && <small>{costCode.description}</small>}</td>
                    <td>{costCode.parent ? `${byId.get(costCode.parent)?.code || "Unknown"} — ${byId.get(costCode.parent)?.name || "Parent"}` : "Top level"}</td>
                    <td>{costCode.depth}</td>
                    <td>{costCode.sort_order}</td>
                    <td><StatusBadge value={costCode.is_active ? "active" : "inactive"} /></td>
                    <td><div className="cc-row-actions">{capabilities.canCreate && costCode.is_active && <button type="button" className="cc-link-button" onClick={() => openEditor({ parent: costCode.id })}>Add child</button>}{capabilities.canEdit && <button type="button" className="cc-link-button" onClick={() => openEditor(costCode)}>Edit</button>}{capabilities.canDeactivate && costCode.is_active && <button type="button" className="cc-link-button cc-danger" onClick={() => setDeactivateTarget(costCode)}>Deactivate</button>}</div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DataState>
      </section>

      <ConfirmationDialog
        open={Boolean(deactivateTarget)}
        title="Deactivate cost code?"
        message={deactivateTarget ? `${deactivateTarget.code} — ${deactivateTarget.name} will remain in historical assignments but cannot be selected as an active catalog item.` : ""}
        confirmLabel="Deactivate cost code"
        onConfirm={confirmDeactivate}
        onCancel={() => setDeactivateTarget(null)}
        busy={submitting}
      />
    </div>
  );
}
