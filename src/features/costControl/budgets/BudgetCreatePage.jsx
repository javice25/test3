import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  createBudget,
  fieldErrors,
  getProject,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  DataState,
  PageHeader,
} from "../components/index.js";
import ProjectSectionNav from "../components/ProjectSectionNav.jsx";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import BudgetForm from "./BudgetForm.jsx";

function errorTitle(error) {
  if (error?.status === 403) return "Budget creation denied";
  if (error?.status === 404) return "Project not found";
  return "Project could not be loaded";
}

export default function BudgetCreatePage() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const requestRef = useRef(0);

  const load = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    try {
      const projectRecord = await getProject(projectId);
      if (requestId !== requestRef.current) return;
      setProject(projectRecord);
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

  const submit = async (values) => {
    if (submitting || !capabilities.canCreateBudget) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      const budget = await createBudget({
        project: projectId,
        name: values.name,
        version_number: values.version_number,
        currency: values.currency,
        notes: values.notes,
      });
      notify("Draft budget created.");
      navigate(`/cost-control/projects/${projectId}/budgets/${budget.id}`);
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      const nextErrors = fieldErrors(requestError);
      setFormErrors(nextErrors);
      if (nextErrors.project) {
        setFormError(nextErrors.project);
      } else if (Object.keys(nextErrors).length === 0) {
        setFormError(requestError.message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (status === "loading") {
    return (
      <>
        <PageHeader eyebrow="NEW PROJECT BUDGET" title="Loading project" />
        <DataState status="loading" />
      </>
    );
  }

  if (status === "error" || !project) {
    return (
      <>
        <PageHeader eyebrow="NEW PROJECT BUDGET" title={errorTitle(error)} />
        <ApiErrorState
          title={errorTitle(error)}
          error={error}
          onRetry={load}
        />
      </>
    );
  }

  return (
    <>
      <PageHeader
        eyebrow={`PROJECT ${project.code}`}
        title="Create budget"
        description="Create a draft budget for the current project. No budget lines are created automatically."
        actions={(
          <Link
            className="secondary-button"
            to={`/cost-control/projects/${project.id}/budgets`}
          >
            <ArrowLeft size={15} aria-hidden="true" /> Budgets
          </Link>
        )}
      />

      <ProjectSectionNav projectId={project.id} projectName={project.name} />

      {!capabilities.canCreateBudget ? (
        <ApiErrorState
          title="Budget creation unavailable"
          error="Your workspace role can review budgets but cannot create them."
        />
      ) : (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="create-budget-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">DRAFT BUDGET</p>
              <h2 className="disp" id="create-budget-title">Budget information</h2>
            </div>
          </div>
          <BudgetForm
            project={project}
            onSubmit={submit}
            onCancel={() => navigate(`/cost-control/projects/${project.id}/budgets`)}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Save draft budget"
          />
        </section>
      )}
    </>
  );
}
