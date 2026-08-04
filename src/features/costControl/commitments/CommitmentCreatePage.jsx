import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";

import {
  createCommitment,
  fieldErrors,
  getProject,
  listAllVendors,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  DataState,
  PageHeader,
} from "../components/index.js";
import ProjectSectionNav from "../components/ProjectSectionNav.jsx";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import CommitmentForm from "./CommitmentForm.jsx";

function errorTitle(error) {
  if (error?.status === 403) return "Commitment creation denied";
  if (error?.status === 404) return "Project not found";
  return "Project could not be loaded";
}

export default function CommitmentCreatePage() {
  const { projectId } = useParams();
  const navigate = useNavigate();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [project, setProject] = useState(null);
  const [vendors, setVendors] = useState([]);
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
      const [projectRecord, vendorRecords] = await Promise.all([
        getProject(projectId),
        listAllVendors({ is_active: true, ordering: "vendor_code,id" }),
      ]);
      if (requestId !== requestRef.current) return;
      setProject(projectRecord);
      setVendors(vendorRecords);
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
    if (submitting || !capabilities.canManageCommitmentDraft) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      const commitment = await createCommitment(projectId, values);
      notify("Draft commitment created.");
      navigate(`/cost-control/projects/${projectId}/commitments/${commitment.id}`);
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
        <PageHeader eyebrow="NEW COMMITMENT" title="Loading project" />
        <DataState status="loading" />
      </>
    );
  }

  if (status === "error" || !project) {
    return (
      <>
        <PageHeader eyebrow="NEW COMMITMENT" title={errorTitle(error)} />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={load} />
      </>
    );
  }

  return (
    <>
      <PageHeader
        eyebrow={`PROJECT ${project.code}`}
        title="Create commitment"
        description="Create a draft vendor commitment for the current project. No lines are created automatically."
        actions={(
          <Link
            className="secondary-button"
            to={`/cost-control/projects/${project.id}/commitments`}
          >
            <ArrowLeft size={15} aria-hidden="true" /> Commitments
          </Link>
        )}
      />

      <ProjectSectionNav projectId={project.id} projectName={project.name} />

      {!capabilities.canManageCommitmentDraft ? (
        <ApiErrorState
          title="Commitment creation unavailable"
          error="Your workspace role can review commitments but cannot create them."
        />
      ) : vendors.length === 0 ? (
        <div className="cost-control-data-state" role="alert">
          <h2 className="disp">No active vendors available</h2>
          <p>
            Add an active vendor before creating a commitment.{" "}
            <Link to="/cost-control/vendors?new=1">Add a vendor</Link>.
          </p>
        </div>
      ) : (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="create-commitment-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">DRAFT COMMITMENT</p>
              <h2 className="disp" id="create-commitment-title">Commitment information</h2>
            </div>
          </div>
          <CommitmentForm
            project={project}
            vendors={vendors}
            onSubmit={submit}
            onCancel={() => navigate(`/cost-control/projects/${project.id}/commitments`)}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Save draft commitment"
          />
        </section>
      )}
    </>
  );
}
