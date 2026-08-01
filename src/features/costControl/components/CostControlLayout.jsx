import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Building2,
  FolderKanban,
  Landmark,
  LayoutDashboard,
  ListTree,
  LogOut,
} from "lucide-react";
import { Link, NavLink, Outlet } from "react-router-dom";
import {
  costControlCapabilities,
  normalizeCostControlRole,
} from "../utils/capabilities.js";
import { DataState } from "./DataState.jsx";
import { Flash } from "./Flash.jsx";
import { PageHeader } from "./PageHeader.jsx";
import { ReadOnlyBanner } from "./ReadOnlyBanner.jsx";

const ROLE_LABELS = {
  owner: "Organization Owner",
  team_member: "Team Member",
  viewer: "Read-only Viewer",
};

const NAVIGATION = [
  { to: "/cost-control", label: "Overview", Icon: LayoutDashboard, end: true },
  { to: "/cost-control/entities", label: "Entities", Icon: Landmark },
  { to: "/cost-control/projects", label: "Projects", Icon: FolderKanban },
  { to: "/cost-control/cost-codes", label: "Cost codes", Icon: ListTree },
];

export function CostControlLayout({
  session,
  onSessionChanged,
  onLogout,
}) {
  const [flash, setFlash] = useState(null);
  const role = normalizeCostControlRole(session);
  const capabilities = useMemo(() => {
    const resolved = costControlCapabilities(session);
    return {
      ...resolved,
      role,
      blocked: !resolved.knownRole,
    };
  }, [role, session]);

  const notify = useCallback((messageOrOptions, tone = "success") => {
    const options =
      messageOrOptions && typeof messageOrOptions === "object"
        ? messageOrOptions
        : { message: messageOrOptions, tone };
    const message = String(options.message || "").trim();
    if (!message) return;
    setFlash({
      id: Date.now(),
      message,
      tone: options.tone || options.type || tone,
    });
  }, []);

  useEffect(() => {
    if (!flash || flash.tone === "error") return undefined;
    const timer = window.setTimeout(() => setFlash(null), 6000);
    return () => window.clearTimeout(timer);
  }, [flash]);

  const context = useMemo(
    () => ({
      session,
      capabilities,
      notify,
      refreshSession: onSessionChanged,
    }),
    [capabilities, notify, onSessionChanged, session],
  );
  const displayName =
    session.user?.first_name || session.user?.name || session.user?.email;

  return (
    <div className="cost-control-shell ui">
      <header className="cost-control-app-header">
        <Link className="cost-control-brand" to="/" aria-label="BuildSight opportunities">
          <span className="brand-mark"><Building2 size={19} /></span>
          <span>
            <strong className="brand-name">BuildSight AI</strong>
            <small className="brand-subtitle">
              {(session.organization?.name || "ORGANIZATION WORKSPACE").toUpperCase()}
            </small>
          </span>
        </Link>
        <div className="cost-control-product-name">
          <Landmark size={17} aria-hidden="true" />
          <span>Cost Control</span>
        </div>
        <div className="cost-control-account">
          <div className="cost-control-account-identity">
            <strong>{displayName}</strong>
            <span className="mono">
              {(ROLE_LABELS[role] || "MEMBERSHIP UNAVAILABLE").toUpperCase()}
            </span>
          </div>
          <button className="icon-button light" type="button" onClick={onLogout}>
            <LogOut size={16} />
            <span className="cost-control-signout-label">Sign out</span>
          </button>
        </div>
      </header>

      <div className="cost-control-navigation-row">
        <Link className="cost-control-back-link" to="/">
          <ArrowLeft size={15} /> Back to opportunities
        </Link>
        {!capabilities.blocked && (
          <nav className="cost-control-primary-nav" aria-label="Cost control">
            {NAVIGATION.map(({ to, label, Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) => (isActive ? "active" : undefined)}
              >
                <Icon size={15} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </nav>
        )}
      </div>

      <main className="cost-control-main">
        {flash && (
          <Flash
            message={flash.message}
            tone={flash.tone}
            onDismiss={() => setFlash(null)}
          />
        )}
        {capabilities.blocked ? (
          <>
            <PageHeader
              eyebrow="WORKSPACE MEMBERSHIP"
              title="Cost control access unavailable"
              description="Your authenticated session does not include a recognized role for this workspace. Ask an organization owner to review your membership."
            />
            <DataState
              status="ready"
              isEmpty
              emptyTitle="A workspace membership is required"
              emptyMessage="Cost-control records remain protected until BuildSight can verify an Owner, Team Member, or Viewer role."
            />
          </>
        ) : (
          <>
            {capabilities.readOnly && <ReadOnlyBanner />}
            <Outlet context={context} />
          </>
        )}
      </main>
    </div>
  );
}
