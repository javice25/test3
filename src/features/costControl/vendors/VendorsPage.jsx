import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, Plus, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import {
  createVendor,
  fieldErrors,
  listVendors,
  normalizePagination,
} from "../api/costControlApi.js";
import {
  DataState,
  DataTable,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import { formatCostControlDateTime, humanizeCostControlValue } from "../utils/formatters.js";
import VendorForm from "./VendorForm.jsx";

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

function vendorStatusFilter(value) {
  return ["inactive", "all"].includes(value) ? value : "active";
}

function vendorEmptyCopy(search, status) {
  if (search) {
    return {
      title: "No vendors match this search",
      message: "Try another vendor code, name, email, phone, or city.",
    };
  }
  if (status === "inactive") {
    return {
      title: "No inactive vendors",
      message: "Deactivated vendors will appear here.",
    };
  }
  if (status === "all") {
    return {
      title: "No vendors configured",
      message: "Add the first vendor to start recording project commitments.",
    };
  }
  return {
    title: "No active vendors",
    message: "Add a vendor before creating a project commitment.",
  };
}

export default function VendorsPage() {
  const { capabilities, notify, refreshSession } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const search = searchParams.get("search")?.trim() || "";
  const statusFilter = vendorStatusFilter(searchParams.get("status"));
  const requestedPage = positivePage(searchParams.get("page"));
  const creating = capabilities.canManageVendors && searchParams.get("new") === "1";

  const [searchInput, setSearchInput] = useState(search);
  const [page, setPage] = useState(EMPTY_PAGE);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const requestRef = useRef(0);

  useEffect(() => setSearchInput(search), [search]);

  const loadVendors = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    const filters = {
      search,
      ordering: "vendor_code,id",
      page: requestedPage,
      page_size: 50,
    };
    if (statusFilter === "all") filters.include_inactive = true;
    else filters.is_active = statusFilter === "active";

    try {
      const payload = await listVendors(filters);
      if (requestId !== requestRef.current) return;
      setPage(normalizePagination(payload, requestedPage));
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
    loadVendors();
  }, [loadVendors]);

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

  const submitVendor = async (values) => {
    if (submitting || !capabilities.canManageVendors) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      await createVendor(values);
      notify("Vendor created successfully.");
      closeCreate();
      await loadVendors();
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

  const columns = [
    {
      key: "vendor_code",
      label: "Code",
      render: (vendor) => (
        <Link className="cost-control-record-link mono" to={`/cost-control/vendors/${vendor.id}`}>
          {vendor.vendor_code}
        </Link>
      ),
    },
    { key: "display_name", label: "Vendor" },
    {
      key: "vendor_type",
      label: "Type",
      render: (vendor) => humanizeCostControlValue(vendor.vendor_type),
    },
    { key: "email", label: "Email", render: (vendor) => vendor.email || "—" },
    { key: "phone", label: "Phone", render: (vendor) => vendor.phone || "—" },
    {
      key: "is_active",
      label: "Status",
      render: (vendor) => <StatusBadge active={vendor.is_active} />,
    },
    {
      key: "updated_at",
      label: "Updated",
      render: (vendor) => formatCostControlDateTime(vendor.updated_at),
    },
    {
      key: "actions",
      label: "Actions",
      className: "cost-control-actions-column",
      render: (vendor) => (
        <div className="cost-control-row-actions">
          <Link className="cc-button cc-button-secondary cc-button-small" to={`/cost-control/vendors/${vendor.id}`}>
            <Eye size={14} /> View
          </Link>
        </div>
      ),
    },
  ];
  const empty = vendorEmptyCopy(search, statusFilter);

  return (
    <>
      <PageHeader
        eyebrow="VENDOR CATALOG"
        title="Vendors"
        description="Manage the vendors your projects contract with, and their contacts."
        actions={capabilities.canManageVendors && (
          <button className="primary-button" type="button" onClick={() => updateQuery({ new: 1 })}>
            <Plus size={16} /> Add vendor
          </button>
        )}
      />

      {creating && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="create-vendor-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">NEW RECORD</p>
              <h2 className="disp" id="create-vendor-title">Add a vendor</h2>
            </div>
          </div>
          <VendorForm
            onSubmit={submitVendor}
            onCancel={closeCreate}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Create vendor"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="vendor-list-title">
        <div className="cost-control-panel-heading cost-control-list-heading">
          <div>
            <p className="cost-control-eyebrow mono">ORGANIZATION CATALOG</p>
            <h2 className="disp" id="vendor-list-title">Vendor records</h2>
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
              <span className="sr-only">Search vendors</span>
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="Search vendors"
                maxLength={200}
              />
            </label>
            <button className="cc-button cc-button-secondary" type="submit">Search</button>
            <label>
              <span className="sr-only">Vendor status</span>
              <select
                aria-label="Vendor status"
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
          onRetry={loadVendors}
          isEmpty={status === "ready" && page.results.length === 0}
          emptyTitle={empty.title}
          emptyMessage={empty.message}
        >
          <DataTable
            ariaLabel="Vendors"
            caption="Vendors available in the authenticated workspace"
            columns={columns}
            rows={page.results}
          />
          {page.totalPages > 1 && (
            <nav className="cost-control-pagination" aria-label="Vendor pages">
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
    </>
  );
}
