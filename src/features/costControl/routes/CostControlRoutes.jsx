import { Link, Route, Routes } from "react-router-dom";
import CostControlHome from "../CostControlHome.jsx";
import BudgetCreatePage from "../budgets/BudgetCreatePage.jsx";
import BudgetDetailPage from "../budgets/BudgetDetailPage.jsx";
import BudgetsPage from "../budgets/BudgetsPage.jsx";
import CommitmentCreatePage from "../commitments/CommitmentCreatePage.jsx";
import CommitmentDetailPage from "../commitments/CommitmentDetailPage.jsx";
import CommitmentsPage from "../commitments/CommitmentsPage.jsx";
import { CostControlLayout, DataState, PageHeader } from "../components/index.js";
import CostCodesPage from "../costCodes/CostCodesPage.jsx";
import MembersPage from "../members/MembersPage.jsx";
import EntitiesPage from "../entities/EntitiesPage.jsx";
import EntityDetailPage from "../entities/EntityDetailPage.jsx";
import ProjectCostCodesPage from "../projectCostCodes/ProjectCostCodesPage.jsx";
import ProjectDetailPage from "../projects/ProjectDetailPage.jsx";
import ProjectsPage from "../projects/ProjectsPage.jsx";
import ProjectPhasesPage from "../phases/ProjectPhasesPage.jsx";
import VendorDetailPage from "../vendors/VendorDetailPage.jsx";
import VendorsPage from "../vendors/VendorsPage.jsx";
import "../cost-control.css";

export { useCostControlContext as useCostControl } from "../components/CostControlContext.jsx";

function CostControlNotFound() {
  return (
    <>
      <PageHeader
        eyebrow="COST CONTROL"
        title="Cost-control page not found"
        description="This address does not match an available cost-control workspace."
        actions={<Link className="secondary-button" to="/cost-control">Return to overview</Link>}
      />
      <DataState
        status="ready"
        isEmpty
        emptyTitle="Nothing is available at this address"
        emptyMessage="Use the cost-control navigation to continue."
      />
    </>
  );
}

export default function CostControlRoutes({
  session,
  onSessionChanged,
  onLogout,
}) {
  return (
    <Routes>
      <Route
        element={
          <CostControlLayout
            session={session}
            onSessionChanged={onSessionChanged}
            onLogout={onLogout}
          />
        }
      >
        <Route index element={<CostControlHome />} />
        <Route path="entities" element={<EntitiesPage />} />
        <Route path="entities/:entityId" element={<EntityDetailPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:projectId" element={<ProjectDetailPage />} />
        <Route path="projects/:projectId/phases" element={<ProjectPhasesPage />} />
        <Route path="projects/:projectId/cost-codes" element={<ProjectCostCodesPage />} />
        <Route path="projects/:projectId/budgets" element={<BudgetsPage />} />
        <Route path="projects/:projectId/budgets/new" element={<BudgetCreatePage />} />
        <Route path="projects/:projectId/budgets/:budgetId" element={<BudgetDetailPage />} />
        <Route path="projects/:projectId/commitments" element={<CommitmentsPage />} />
        <Route path="projects/:projectId/commitments/new" element={<CommitmentCreatePage />} />
        <Route path="projects/:projectId/commitments/:commitmentId" element={<CommitmentDetailPage />} />
        <Route path="cost-codes" element={<CostCodesPage />} />
        <Route path="vendors" element={<VendorsPage />} />
        <Route path="vendors/:vendorId" element={<VendorDetailPage />} />
        <Route path="members" element={<MembersPage />} />
        <Route path="*" element={<CostControlNotFound />} />
      </Route>
    </Routes>
  );
}
