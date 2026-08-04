import { SectionNav } from "./SectionNav.jsx";

export function projectSectionItems(projectId) {
  const base = `/cost-control/projects/${projectId}`;
  return [
    { to: base, label: "Overview", end: true },
    { to: `${base}/phases`, label: "Phases" },
    { to: `${base}/cost-codes`, label: "Cost Codes" },
    { to: `${base}/budgets`, label: "Budgets" },
    { to: `${base}/commitments`, label: "Commitments" },
  ];
}

export function ProjectSectionNav({ projectId, projectName }) {
  return (
    <SectionNav
      label={`${projectName || "Project"} sections`}
      items={projectSectionItems(projectId)}
    />
  );
}

export default ProjectSectionNav;
