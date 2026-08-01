export function PageHeader({ title, eyebrow, description, actions }) {
  return (
    <header className="cost-control-page-header">
      <div className="cost-control-page-heading">
        {eyebrow && <p className="cost-control-eyebrow mono">{eyebrow}</p>}
        <h1 className="disp">{title}</h1>
        {description && <p className="cost-control-page-description">{description}</p>}
      </div>
      {actions && <div className="cost-control-page-actions">{actions}</div>}
    </header>
  );
}
