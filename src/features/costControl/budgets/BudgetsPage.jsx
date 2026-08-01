import { useCallback, useEffect, useRef, useState } from "react";
import { Eye, Plus } from "lucide-react";
import { Link, useParams } from "react-router-dom";

import {
  getProject,
  listAllProjectBudgets,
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
import {
  formatCostControlDate,
} from "../utils/formatters.js";

function errorTitle(error) {
  if (error?.status === 403) return "Budget access denied";
  if (error?.status === 404) return "Project not found";
  return "Project budgets could not be loaded";
}

export default function BudgetsPage() {
  const { projectId } = useParams();
  const { capabilities, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [budgets, setBudgets] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const requestRef = useRef(0);

  const load = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    try {
      const [projectRecord, budgetRecords] = await Promise.all([
        getProject(projectId),
        listAllProjectBudgets(projectId, {
          ordering: "-version_number,id",
        }),
      ]);
      if (requestId !== requestRef.current) return;
      setProject(projectRecord);
      setBudgets(budgetRecords);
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
    load();
  }, [load]);

  if (status === "loading") {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT BUDGETS"
          title="Loading budgets"
          description="Retrieving project budget versions."
        />
        <DataState status="loading" />
      </>
    );
  }

  if (status === "error" || !project) {
    return (
      <>
        <PageHeader
          eyebrow="PROJECT BUDGETS"
          title={errorTitle(error)}
          actions={(
            <Link className="secondary-button" to="/cost-control/projects">
              Projects
            </Link>
          )}
        />
        <ApiErrorState
          title={errorTitle(error)}
          error={error}
          onRetry={load}
        />
      </>
    );
  }

  const columns = [
    {
      key: "name",
      label: "Budget name",
      render: (budget) => (
        <Link
          className="cost-control-record-link"
          to={`/cost-control/projects/${project.id}/budgets/${budget.id}`}
        >
          {budget.name}
        </Link>
      ),
    },
    {
      key: "version_number",
      label: "Version",
      render: (budget) => <span className="mono">v{budget.version_number}</span>,
    },
    {
      key: "status",
      label: "Status",
      render: (budget) => <StatusBadge status={budget.status} />,
    },
    {
      key: "currency",
      label: "Currency",
      render: (budget) => <span className="mono">{budget.currency}</span>,
    },
    {
      key: "created_at",
      label: "Created",
      render: (budget) => formatCostControlDate(budget.created_at),
    },
    {
      key: "activated_at",
      label: "Activated",
      render: (budget) => formatCostControlDate(budget.activated_at),
    },
    {
      key: "archived_at",
      label: "Archived",
      render: (budget) => formatCostControlDate(budget.archived_at),
    },
    {
      key: "actions",
      label: "Actions",
      className: "cost-control-actions-column",
      render: (budget) => (
        <div className="cost-control-row-actions">
          <Link
            className="cc-button cc-button-secondary cc-button-small"
            to={`/cost-control/projects/${project.id}/budgets/${budget.id}`}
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
        title={`${project.name} budgets`}
        description="Create, review, and manage living project-budget versions."
        actions={capabilities.canCreateBudget && (
          <Link
            className="primary-button"
            to={`/cost-control/projects/${project.id}/budgets/new`}
          >
            <Plus size={16} aria-hidden="true" /> Create budget
          </Link>
        )}
      />

      <ProjectSectionNav projectId={project.id} projectName={project.name} />

      <section className="cost-control-panel" aria-labelledby="project-budget-list-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">BUDGET VERSIONS</p>
            <h2 className="disp" id="project-budget-list-title">Project budgets</h2>
            <span>{budgets.length} budget{budgets.length === 1 ? "" : "s"}</span>
          </div>
        </div>
        <DataState
          status="ready"
          isEmpty={budgets.length === 0}
          emptyTitle="No budgets yet"
          emptyMessage={capabilities.canCreateBudget
            ? "Create a draft budget when this project is ready for budget entry."
            : "No budget versions are available for this project."
          }
        >
          <DataTable
            ariaLabel="Project budgets"
            caption={`Budget versions for ${project.name}`}
            columns={columns}
            rows={budgets}
          />
        </DataState>
      </section>
    </>
  );
}
