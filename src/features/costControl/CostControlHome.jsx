import { useCallback, useEffect, useState } from "react";
import {
  Building2,
  FolderKanban,
  Landmark,
  Layers3,
  ListChecks,
  ListTree,
  Plus,
  Truck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { getCostControlSummary } from "./api/costControlApi.js";
import {
  DataState,
  PageHeader,
  useCostControlContext as useCostControl,
} from "./components/index.js";

const EMPTY_COUNTS = {
  entities: 0,
  projects: 0,
  activePhases: 0,
  activeCostCodes: 0,
  projectCostCodeAssignments: 0,
  activeVendors: 0,
};

const SETUP_STEPS = [
  "Create a legal entity.",
  "Create a project.",
  "Create phases.",
  "Create or select cost codes.",
  "Assign cost codes to the project.",
  "Add vendors and record project commitments.",
];

function SummaryMetric({ Icon, label, value, qualifier }) {
  return (
    <article className="cost-control-summary-card">
      <span className="cost-control-summary-icon"><Icon size={19} /></span>
      <div>
        <span className="cost-control-summary-label mono">{label.toUpperCase()}</span>
        <strong>{value}</strong>
        <small>{qualifier}</small>
      </div>
    </article>
  );
}

export default function CostControlHome() {
  const { capabilities, refreshSession } = useCostControl();
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [counts, setCounts] = useState(EMPTY_COUNTS);

  const loadSummary = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const summary = await getCostControlSummary();
      setCounts({ ...EMPTY_COUNTS, ...summary });
      setStatus("ready");
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      setError(requestError);
      setStatus("error");
    }
  }, [refreshSession]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const noRecords = Object.values(counts).every((value) => Number(value) === 0);

  return (
    <>
      <PageHeader
        eyebrow="FOUNDATION SUMMARY"
        title="Cost control overview"
        description="Configure the organization, project, phase, and cost-code structure that future cost workflows will use."
        actions={
          <>
            {capabilities.canCreate && (
              <Link className="primary-button" to="/cost-control/entities?new=1">
                <Plus size={16} /> Add entity
              </Link>
            )}
            {capabilities.canCreate && (
              <Link className="secondary-button" to="/cost-control/projects?new=1">
                <Plus size={16} /> Add project
              </Link>
            )}
            <Link className="secondary-button" to="/cost-control/cost-codes">
              <ListTree size={16} /> Manage cost codes
            </Link>
          </>
        }
      />

      <DataState status={status} error={error} onRetry={loadSummary}>
        <section className="cost-control-summary" aria-label="Cost-control record counts">
          <SummaryMetric Icon={Landmark} label="Entities" value={counts.entities} qualifier="Legal ownership records" />
          <SummaryMetric Icon={FolderKanban} label="Projects" value={counts.projects} qualifier="Configured projects" />
          <SummaryMetric Icon={Layers3} label="Phases" value={counts.activePhases} qualifier="Active project phases" />
          <SummaryMetric Icon={ListTree} label="Cost codes" value={counts.activeCostCodes} qualifier="Active catalog codes" />
          <SummaryMetric Icon={ListChecks} label="Project assignments" value={counts.projectCostCodeAssignments} qualifier="Project, phase, and code links" />
          <SummaryMetric Icon={Truck} label="Vendors" value={counts.activeVendors} qualifier="Active vendor records" />
        </section>

        {noRecords && (
          <section className="cost-control-setup" aria-labelledby="cost-control-setup-title">
            <div className="cost-control-setup-heading">
              <span><Building2 size={20} /></span>
              <div>
                <p className="cost-control-eyebrow mono">RECOMMENDED SETUP ORDER</p>
                <h2 className="disp" id="cost-control-setup-title">Build the cost-control foundation</h2>
              </div>
            </div>
            <p>There are no cost-control records in this workspace yet. Set up the structure in this order:</p>
            <ol>
              {SETUP_STEPS.map((step) => <li key={step}>{step}</li>)}
            </ol>
          </section>
        )}
      </DataState>
    </>
  );
}
