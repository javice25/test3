import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, Plus } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  getProject,
  listAllCommitments,
  listAllVendors,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  DataState,
  DataTable,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import ProjectSectionNav from "../components/ProjectSectionNav.jsx";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import { formatCurrencyDecimal } from "../utils/decimal.js";
import { formatCostControlDate } from "../utils/formatters.js";

function errorTitle(error) {
  if (error?.status === 403) return "Commitment access denied";
  if (error?.status === 404) return "Project not found";
  return "Project commitments could not be loaded";
}

function commitmentStatusFilter(value) {
  return ["draft", "executed", "void"].includes(value) ? value : "all";
}

export default function CommitmentsPage() {
  const { projectId } = useParams();
  const { capabilities, refreshSession } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const statusFilter = commitmentStatusFilter(searchParams.get("status"));
  const [project, setProject] = useState(null);
  const [commitments, setCommitments] = useState([]);
  const [vendorsById, setVendorsById] = useState(new Map());
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const requestRef = useRef(0);

  const load = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    try {
      const filters = { ordering: "commitment_number,id" };
      if (statusFilter !== "all") filters.status = statusFilter;
      const [projectRecord, commitmentRecords, vendorRecords] = await Promise.all([
        getProject(projectId),
        listAllCommitments(projectId, filters),
        listAllVendors({ include_inactive: true }),
      ]);
      if (requestId !== requestRef.current) return;
      setProject(projectRecord);
      setCommitments(commitmentRecords);
      setVendorsById(new Map(vendorRecords.map((vendor) => [String(vendor.id), vendor])));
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
  }, [projectId, refreshSession, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const updateStatus = (value) => {
    const next = new URLSearchParams(searchParams);
    if (value === "all") next.delete("status");
    else next.set("status", value);
    setSearchParams(next);
  };

  if (status === "loading") {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT COMMITMENTS"
          title="Loading commitments"
          description="Retrieving project vendor commitments."
        />
        <DataState status="loading" />
      </>
    );
  }

  if (status === "error" || !project) {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT COMMITMENTS"
          title={errorTitle(error)}
          actions={(
            <Link className="secondary-button" to="/cost-control/projects">
              Projects
            </Link>
          )}
        />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={load} />
      </>
    );
  }

  const columns = [
    {
      key: "commitment_number",
      label: "Number",
      render: (commitment) => (
        <Link
          className="cost-control-record-link mono"
          to={`/cost-control/projects/${project.id}/commitments/${commitment.id}`}
        >
          {commitment.commitment_number}
        </Link>
      ),
    },
    { key: "title", label: "Title" },
    {
      key: "vendor",
      label: "Vendor",
      render: (commitment) => {
        const vendor = vendorsById.get(String(commitment.vendor));
        return vendor ? `${vendor.vendor_code} · ${vendor.display_name}` : "—";
      },
    },
    {
      key: "status",
      label: "Status",
      render: (commitment) => <StatusBadge status={commitment.status} />,
    },
    {
      key: "current_amount",
      label: "Current amount",
      render: (commitment) => (
        <span className="mono">{formatCurrencyDecimal(commitment.current_amount, commitment.currency)}</span>
      ),
    },
    {
      key: "executed_date",
      label: "Executed",
      render: (commitment) => formatCostControlDate(commitment.executed_date),
    },
    {
      key: "actions",
      label: "Actions",
      className: "cost-control-actions-column",
      render: (commitment) => (
        <div className="cost-control-row-actions">
          <Link
            className="cc-button cc-button-secondary cc-button-small"
            to={`/cost-control/projects/${project.id}/commitments/${commitment.id}`}
          >
            <Eye size={14} aria-hidden="true" /> Open
          </Link>
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        eyebrow={`PROJECT ${project.code}`}
        title={`${project.name} commitments`}
        description="Create and manage vendor commitments and their cost-code lines."
        actions={capabilities.canManageCommitmentDraft && (
          <Link
            className="primary-button"
            to={`/cost-control/projects/${project.id}/commitments/new`}
          >
            <Plus size={16} aria-hidden="true" /> Create commitment
          </Link>
        )}
      />

      <ProjectSectionNav projectId={project.id} projectName={project.name} />

      <section className="cost-control-panel" aria-labelledby="project-commitment-list-title">
        <div className="cost-control-panel-heading cost-control-list-heading">
          <div>
            <p className="cost-control-eyebrow mono">VENDOR COMMITMENTS</p>
            <h2 className="disp" id="project-commitment-list-title">Project commitments</h2>
            <span>{commitments.length} commitment{commitments.length === 1 ? "" : "s"}</span>
          </div>
          <label>
            <span className="sr-only">Commitment status</span>
            <select
              aria-label="Commitment status"
              value={statusFilter}
              onChange={(event) => updateStatus(event.target.value)}
            >
              <option value="all">All statuses</option>
              <option value="draft">Draft</option>
              <option value="executed">Executed</option>
              <option value="void">Void</option>
            </select>
          </label>
        </div>
        <DataState
          status="ready"
          isEmpty={commitments.length === 0}
          emptyTitle="No commitments yet"
          emptyMessage={capabilities.canManageCommitmentDraft
            ? "Create a draft commitment once a vendor is ready to be contracted for this project."
            : "No commitments are available for this project."
          }
        >
          <DataTable
            ariaLabel="Project commitments"
            caption={`Commitments for ${project.name}`}
            columns={columns}
            rows={commitments}
          />
        </DataState>
      </section>
    </>
  );
}
