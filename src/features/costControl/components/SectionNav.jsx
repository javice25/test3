import { NavLink } from "react-router-dom";

export function SectionNav({ label, items }) {
  return (
    <nav className="cost-control-section-nav" aria-label={label}>
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) => (isActive ? "active" : undefined)}
        >
          {item.label}
        </NavLink>
      ))}
    </nav>
  );
}
