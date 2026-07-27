import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  Building2,
  Check,
  ChevronRight,
  Eye,
  FileText,
  Gauge,
  Handshake,
  HardHat,
  Home,
  Landmark,
  Loader2,
  LogOut,
  Mail,
  MapPin,
  Pencil,
  Plus,
  RefreshCcw,
  Search,
  Send,
  ShieldCheck,
  Store,
  TrendingUp,
  X,
} from "lucide-react";
import {
  api,
  approveStageApproval,
  fieldErrors,
  rejectStageApproval,
  submitStageApproval,
} from "./api.js";

const STAGES = [
  { key: "find", label: "Find Land", sub: "Sourcing", Icon: MapPin },
  {
    key: "analyze",
    label: "Analyze with AI",
    sub: "Feasibility",
    Icon: TrendingUp,
  },
  { key: "acquire", label: "Acquire Land", sub: "Close", Icon: Handshake },
  {
    key: "finance",
    label: "Finance Project",
    sub: "Capital stack",
    Icon: Landmark,
  },
  {
    key: "infra",
    label: "Develop Infrastructure",
    sub: "Site work",
    Icon: HardHat,
  },
  { key: "build", label: "Build Homes", sub: "Vertical", Icon: Home },
  {
    key: "sell",
    label: "Sell or Rent",
    sub: "Disposition",
    Icon: Store,
  },
  {
    key: "manage",
    label: "Manage Assets",
    sub: "Operations",
    Icon: Gauge,
  },
  {
    key: "reinvest",
    label: "Reinvest Profits",
    sub: "Compound",
    Icon: RefreshCcw,
  },
];

const ROLE_LABELS = {
  owner: "Organization Owner",
  organization_owner: "Organization Owner",
  admin: "Administrator",
  administrator: "Administrator",
  acquisition_analyst: "Acquisition Analyst",
  finance: "Finance",
  construction: "Construction",
  property_manager: "Property Manager",
  executive_approver: "Executive Approver",
  team_member: "Team Member",
  viewer: "Read-only Viewer",
  read_only_viewer: "Read-only Viewer",
  "read-only_viewer": "Read-only Viewer",
  "read-only viewer": "Read-only Viewer",
};

const EMPTY_PARCEL = {
  name: "",
  description: "",
  addressLine1: "",
  addressLine2: "",
  city: "",
  state: "",
  postalCode: "",
  county: "",
  parcelNumber: "",
  acres: "",
  price: "",
  latitude: "",
  longitude: "",
  zoningCode: "",
  note: "",
};

function cleanRole(value) {
  return String(value || "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "_")
    .replace(/-/g, "_");
}

function roleLabel(role) {
  return ROLE_LABELS[cleanRole(role)] || role || "Team member";
}

function isViewerRole(role) {
  return ["viewer", "read_only_viewer"].includes(cleanRole(role));
}

function isOwnerRole(role) {
  return cleanRole(role) === "owner";
}

function unwrap(payload, key) {
  if (!payload || typeof payload !== "object") return payload;
  return payload[key] ?? payload.data?.[key] ?? payload.data ?? payload;
}

function sessionFrom(payload) {
  const source = unwrap(payload, "session") || {};
  const user = source.user || payload?.user || null;
  const organizations =
    source.organizations || payload?.organizations || user?.organizations || [];
  const organization =
    source.organization ||
    source.current_organization ||
    payload?.organization ||
    payload?.current_organization ||
    organizations[0] ||
    null;
  const membership =
    source.membership || payload?.membership || organization?.membership || {};
  const role =
    membership.role ||
    organization?.role ||
    user?.role ||
    source.role ||
    payload?.role ||
    "";
  const explicitAuthenticated =
    source.authenticated ?? payload?.authenticated ?? payload?.is_authenticated;

  return {
    authenticated:
      explicitAuthenticated === undefined ? Boolean(user) : explicitAuthenticated,
    user,
    organization,
    organizations,
    role,
  };
}

function isEmailVerified(user) {
  const value =
    user?.email_verified ??
    user?.is_email_verified ??
    user?.verified ??
    user?.is_verified;
  return value === undefined ? true : Boolean(value);
}

function stageIndex(value, fallback = 0) {
  const candidate =
    value && typeof value === "object"
      ? value.number ??
        value.stage_number ??
        value.sequence ??
        value.position ??
        value.order ??
        value.key ??
        value.name
      : value;
  const asNumber = Number(candidate);
  if (candidate !== "" && Number.isFinite(asNumber)) {
    const oneBased = Math.trunc(asNumber);
    return Math.max(
      0,
      Math.min(STAGES.length - 1, oneBased > 0 ? oneBased - 1 : 0),
    );
  }

  const key = String(candidate || "").trim().toLowerCase();
  const index = STAGES.findIndex(
    (item) => item.key === key || item.label.toLowerCase() === key,
  );
  return index >= 0 ? index : fallback;
}

function finiteValue(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function normalizedApproval(stage) {
  const source = stage?.approval || {};
  const state = String(
    stage?.approval_state ||
      source.state ||
      source.status ||
      (stage?.requires_approval ? "editing" : "not_required"),
  ).toLowerCase();

  return {
    id: source.id ?? null,
    state,
    requesterEmail:
      source.requester_email ??
      source.requested_by_email ??
      source.submitted_by_email ??
      "",
    requestedAt:
      source.requested_at ?? source.submitted_at ?? source.created_at ?? null,
    deciderEmail:
      source.decider_email ??
      source.decided_by_email ??
      source.reviewed_by_email ??
      "",
    decidedAt:
      source.decided_at ?? source.reviewed_at ?? source.updated_at ?? null,
    decisionComment:
      source.decision_comment ?? source.comment ?? source.reason ?? "",
    isSelfApproval: Boolean(source.is_self_approval),
    selfApprovalConfirmed: Boolean(source.self_approval_confirmed),
    staleAt: source.stale_at ?? null,
    staleReason: source.stale_reason ?? "",
  };
}

function normalizeStage(stage, index) {
  const requiresApproval = Boolean(stage?.requires_approval);
  return {
    ...stage,
    sequence: stageIndex(stage, index) + 1,
    requiresApproval,
    approvalState: String(
      stage?.approval_state ||
        stage?.approval?.state ||
        stage?.approval?.status ||
        (requiresApproval ? "editing" : "not_required"),
    ).toLowerCase(),
    approval: normalizedApproval(stage),
    allowedActions: Array.isArray(stage?.allowed_actions)
      ? stage.allowed_actions.map((action) => String(action).toLowerCase())
      : [],
  };
}

function stageAt(opportunity, index) {
  return (
    opportunity?.stages?.find((stage) => stage.sequence === index + 1) || null
  );
}

function allows(stage, action) {
  return Boolean(stage?.allowedActions?.includes(action));
}

const APPROVAL_STATE_LABELS = {
  not_required: "Not required",
  editing: "Editing",
  requested: "Approval requested",
  approved: "Approved",
  rejected: "Changes requested",
  stale: "Submission stale",
};

function approvalStateLabel(state) {
  return APPROVAL_STATE_LABELS[state] || "Review status unavailable";
}

function isSelfApprovalForUser(approval, user) {
  return Boolean(
    approval?.isSelfApproval ||
      (approval?.requesterEmail &&
        user?.email &&
        approval.requesterEmail.toLowerCase() === user.email.toLowerCase()),
  );
}

function normalizeOpportunity(payload) {
  const source = unwrap(payload, "opportunity") || {};
  const parcel = source.parcel || {};
  const stageSource = Array.isArray(source.stages)
    ? source.stages
    : Array.isArray(payload?.stages)
      ? payload.stages
      : [];
  const stages = stageSource.map(normalizeStage);
  const unlockedIndexes = stages
    .map((stage, index) => ({
      index: stageIndex(stage, index),
      status: String(stage?.status || "").toLowerCase(),
    }))
    .filter(({ status }) => status === "completed" || status === "current")
    .map(({ index }) => index);
  const current = stageIndex(source.current_stage ?? 1, 0);
  const reached = Math.max(current, ...unlockedIndexes, 0);
  const market = [parcel.city, parcel.state].filter(Boolean).join(", ");

  return {
    id: source.id ?? source.uuid,
    name: source.name ?? source.parcel_name ?? "Untitled opportunity",
    description: source.description ?? "",
    status: source.status ?? "active",
    market,
    address: [parcel.address_line1, parcel.address_line2]
      .filter(Boolean)
      .join(", "),
    addressLine1: parcel.address_line1 ?? "",
    addressLine2: parcel.address_line2 ?? "",
    city: parcel.city ?? "",
    state: parcel.state ?? "",
    postalCode: parcel.postal_code ?? "",
    county: parcel.county ?? "",
    parcelNumber: parcel.parcel_number ?? "",
    acres: parcel.lot_size_acres ?? 0,
    price: parcel.asking_price ?? 0,
    latitude: parcel.latitude ?? "",
    longitude: parcel.longitude ?? "",
    zoningCode: parcel.zoning_code ?? "",
    note: parcel.notes ?? "",
    currentStage: Math.max(current, reached),
    reachedStage: Math.max(current, reached),
    cycle: Math.max(1, finiteValue(source.cycle ?? source.flywheel_cycle, 1)),
    updatedAt: source.updated_at ?? source.updatedAt ?? null,
    stages,
    raw: source,
  };
}

function opportunityList(payload) {
  const source = Array.isArray(payload)
    ? payload
    : payload?.results ||
      payload?.opportunities ||
      payload?.data?.results ||
      payload?.data ||
      [];
  return Array.isArray(source) ? source.map(normalizeOpportunity) : [];
}

function parcelPayload(values) {
  return {
    name: values.name.trim(),
    description: values.description.trim(),
    parcel: {
      address_line1: values.addressLine1.trim(),
      address_line2: values.addressLine2.trim(),
      city: values.city.trim(),
      state: values.state.trim(),
      postal_code: values.postalCode.trim(),
      county: values.county.trim(),
      parcel_number: values.parcelNumber.trim(),
      lot_size_acres: values.acres === "" ? null : finiteValue(values.acres),
      asking_price: values.price === "" ? null : finiteValue(values.price),
      latitude:
        values.latitude === "" ? null : finiteValue(values.latitude),
      longitude:
        values.longitude === "" ? null : finiteValue(values.longitude),
      zoning_code: values.zoningCode.trim(),
      notes: values.note.trim(),
    },
  };
}

function parcelFormValues(opportunity) {
  if (!opportunity) return { ...EMPTY_PARCEL };
  return {
    name: opportunity.name || "",
    description: opportunity.description || "",
    addressLine1: opportunity.addressLine1 || "",
    addressLine2: opportunity.addressLine2 || "",
    city: opportunity.city || "",
    state: opportunity.state || "",
    postalCode: opportunity.postalCode || "",
    county: opportunity.county || "",
    parcelNumber: opportunity.parcelNumber || "",
    acres: opportunity.acres ?? "",
    price: opportunity.price ?? "",
    latitude: opportunity.latitude ?? "",
    longitude: opportunity.longitude ?? "",
    zoningCode: opportunity.zoningCode || "",
    note: opportunity.note || "",
  };
}

function money(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(number);
}

function formatDate(value) {
  if (!value) return "No saved update";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Recently updated";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

function formatDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function routeName() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  if (path.endsWith("/register")) return "register";
  if (path.endsWith("/forgot-password")) return "forgot";
  if (path.endsWith("/reset-password")) return "reset";
  if (path.endsWith("/verify-email")) return "verify";
  return "login";
}

function navigateAuth(route) {
  const path = route === "login" ? "/login" : `/${route}`;
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export default function App() {
  const [session, setSession] = useState({
    status: "loading",
    authenticated: false,
    user: null,
    organization: null,
    organizations: [],
    role: "",
  });
  const [pendingVerificationEmail, setPendingVerificationEmail] = useState("");

  const refreshSession = async () => {
    setSession((current) => ({ ...current, status: "loading" }));
    try {
      const payload = await api("/api/auth/session/");
      setSession({ status: "ready", ...sessionFrom(payload) });
    } catch (error) {
      if (error.status === 401 || error.status === 403) {
        setSession({
          status: "ready",
          authenticated: false,
          user: null,
          organization: null,
          organizations: [],
          role: "",
        });
      } else {
        setSession((current) => ({
          ...current,
          status: "error",
          error: error.message,
        }));
      }
    }
  };

  useEffect(() => {
    refreshSession();
  }, []);

  if (session.status === "loading") {
    return <FullScreenState title="Opening BuildSight" loading />;
  }

  if (session.status === "error") {
    return (
      <FullScreenState
        title="BuildSight could not start"
        message={session.error}
        actionLabel="Try again"
        onAction={refreshSession}
      />
    );
  }

  if (!session.authenticated) {
    return (
      <AuthGateway
        pendingVerificationEmail={pendingVerificationEmail}
        setPendingVerificationEmail={setPendingVerificationEmail}
        onAuthenticated={refreshSession}
      />
    );
  }

  if (!isEmailVerified(session.user)) {
    return (
      <VerificationNotice
        email={session.user?.email}
        onVerified={refreshSession}
        onLogout={async () => {
          await api("/api/auth/logout/", { method: "POST" });
          await refreshSession();
        }}
      />
    );
  }

  if (!session.organization) {
    return <OrganizationOnboarding session={session} onComplete={refreshSession} />;
  }

  return (
    <ProductApp
      session={session}
      onSessionChanged={refreshSession}
      onLogout={async () => {
        await api("/api/auth/logout/", { method: "POST" });
        await refreshSession();
      }}
    />
  );
}

function FullScreenState({
  title,
  message,
  loading = false,
  actionLabel,
  onAction,
}) {
  return (
    <div className="state-screen ui">
      <div className="state-card">
        <span className="brand-mark">
          {loading ? <Loader2 className="spinner" size={20} /> : <Building2 size={20} />}
        </span>
        <h1 className="disp">{title}</h1>
        {message && <p>{message}</p>}
        {onAction && (
          <button className="primary-button" type="button" onClick={onAction}>
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  );
}

function AuthGateway({
  pendingVerificationEmail,
  setPendingVerificationEmail,
  onAuthenticated,
}) {
  const [route, setRoute] = useState(routeName);

  useEffect(() => {
    const onPopState = () => setRoute(routeName());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  if (pendingVerificationEmail && route !== "verify") {
    return (
      <VerificationNotice
        email={pendingVerificationEmail}
        onVerified={async () => {
          setPendingVerificationEmail("");
          navigateAuth("login");
          await onAuthenticated();
        }}
        onLogout={() => {
          setPendingVerificationEmail("");
          navigateAuth("login");
        }}
      />
    );
  }

  if (route === "register") {
    return (
      <RegisterPage
        onComplete={(email) => setPendingVerificationEmail(email)}
        onLogin={() => navigateAuth("login")}
      />
    );
  }
  if (route === "forgot") {
    return <ForgotPasswordPage onBack={() => navigateAuth("login")} />;
  }
  if (route === "reset") {
    return <ResetPasswordPage onComplete={() => navigateAuth("login")} />;
  }
  if (route === "verify") {
    return (
      <VerifyEmailPage
        onComplete={async () => {
          navigateAuth("login");
          await onAuthenticated();
        }}
        onBack={() => navigateAuth("login")}
      />
    );
  }

  return (
    <LoginPage
      onComplete={onAuthenticated}
      onVerificationRequired={setPendingVerificationEmail}
      onRegister={() => navigateAuth("register")}
      onForgot={() => navigateAuth("forgot-password")}
    />
  );
}

function AuthFrame({ eyebrow, title, copy, children, footer }) {
  return (
    <div className="auth-shell ui">
      <section className="auth-story">
        <div className="auth-brand">
          <span className="brand-mark">
            <Building2 size={19} />
          </span>
          <div>
            <div className="brand-name">BuildSight AI</div>
            <div className="brand-subtitle">DEVELOPMENT OPERATING SYSTEM</div>
          </div>
        </div>
        <div className="auth-story-content">
          <div className="auth-kicker mono">THE DEVELOPMENT FLYWHEEL</div>
          <h1 className="disp">One workspace from parcel to portfolio.</h1>
          <p>
            Keep every opportunity, decision, and stage visible to the team
            responsible for moving it forward.
          </p>
          <div className="auth-stage-line" aria-label="Nine-stage workflow">
            {STAGES.map((stage, index) => (
              <span key={stage.key} title={stage.label}>
                {index + 1}
              </span>
            ))}
          </div>
        </div>
        <div className="auth-trust mono">
          <ShieldCheck size={14} /> SECURE ORGANIZATION WORKSPACES
        </div>
      </section>
      <main className="auth-main">
        <div className="auth-panel">
          <div className="auth-eyebrow mono">{eyebrow}</div>
          <h2 className="disp">{title}</h2>
          {copy && <p className="auth-copy">{copy}</p>}
          {children}
          {footer && <div className="auth-footer">{footer}</div>}
        </div>
      </main>
    </div>
  );
}

function LoginPage({
  onComplete,
  onVerificationRequired,
  onRegister,
  onForgot,
}) {
  const [values, setValues] = useState({ email: "", password: "" });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/auth/login/", { method: "POST", body: values });
      await onComplete();
    } catch (requestError) {
      if (requestError.status === 403 && /verif/i.test(requestError.message)) {
        onVerificationRequired(values.email);
        return;
      }
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="WELCOME BACK"
      title="Sign in to your workspace"
      footer={
        <>
          New to BuildSight?{" "}
          <button className="text-button" type="button" onClick={onRegister}>
            Create an account
          </button>
        </>
      }
    >
      <form className="auth-form" onSubmit={submit}>
        <TextInput
          label="Work email"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={(value) => setValues({ ...values, email: value })}
          required
        />
        <TextInput
          label="Password"
          type="password"
          autoComplete="current-password"
          value={values.password}
          onChange={(value) => setValues({ ...values, password: value })}
          required
        />
        <button className="forgot-link" type="button" onClick={onForgot}>
          Forgot password?
        </button>
        <FormError message={error} />
        <SubmitButton submitting={submitting}>Sign in</SubmitButton>
      </form>
    </AuthFrame>
  );
}

function RegisterPage({ onComplete, onLogin }) {
  const [values, setValues] = useState({
    first_name: "",
    last_name: "",
    email: "",
    password: "",
    password_confirm: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    setErrors({});
    if (values.password !== values.password_confirm) {
      setErrors({ password_confirm: "Passwords do not match." });
      return;
    }
    setSubmitting(true);
    try {
      await api("/api/auth/register/", {
        method: "POST",
        body: {
          first_name: values.first_name,
          last_name: values.last_name,
          email: values.email,
          password: values.password,
        },
      });
      onComplete(values.email);
    } catch (requestError) {
      setError(requestError.message);
      setErrors(fieldErrors(requestError));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="START YOUR WORKSPACE"
      title="Create your account"
      copy="Use your work email. You will verify it before creating a company workspace."
      footer={
        <>
          Already have an account?{" "}
          <button className="text-button" type="button" onClick={onLogin}>
            Sign in
          </button>
        </>
      }
    >
      <form className="auth-form" onSubmit={submit}>
        <div className="auth-name-grid">
          <TextInput
            label="First name"
            autoComplete="given-name"
            value={values.first_name}
            onChange={(value) => setValues({ ...values, first_name: value })}
            error={errors.first_name}
            required
          />
          <TextInput
            label="Last name"
            autoComplete="family-name"
            value={values.last_name}
            onChange={(value) => setValues({ ...values, last_name: value })}
            error={errors.last_name}
            required
          />
        </div>
        <TextInput
          label="Work email"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={(value) => setValues({ ...values, email: value })}
          error={errors.email}
          required
        />
        <TextInput
          label="Password"
          type="password"
          autoComplete="new-password"
          value={values.password}
          onChange={(value) => setValues({ ...values, password: value })}
          error={errors.password}
          hint="Use at least 12 characters."
          minLength={12}
          required
        />
        <TextInput
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          value={values.password_confirm}
          onChange={(value) =>
            setValues({ ...values, password_confirm: value })
          }
          error={errors.password_confirm}
          minLength={12}
          required
        />
        <FormError message={error} />
        <SubmitButton submitting={submitting}>Create account</SubmitButton>
      </form>
    </AuthFrame>
  );
}

function ForgotPasswordPage({ onBack }) {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/auth/forgot-password/", {
        method: "POST",
        body: { email },
      });
      setSent(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="ACCOUNT RECOVERY"
      title={sent ? "Check your inbox" : "Reset your password"}
      copy={
        sent
          ? "If an account exists for that address, a reset link is on its way."
          : "Enter your work email and we will send a secure reset link."
      }
      footer={
        <button className="text-button with-icon" type="button" onClick={onBack}>
          <ArrowLeft size={14} /> Back to sign in
        </button>
      }
    >
      {!sent && (
        <form className="auth-form" onSubmit={submit}>
          <TextInput
            label="Work email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={setEmail}
            required
          />
          <FormError message={error} />
          <SubmitButton submitting={submitting}>Send reset link</SubmitButton>
        </form>
      )}
      {sent && (
        <div className="auth-success" role="status">
          <Mail size={22} />
          <span>For security, this message is the same for every address.</span>
        </div>
      )}
    </AuthFrame>
  );
}

function ResetPasswordPage({ onComplete }) {
  const token = new URLSearchParams(window.location.search).get("token") || "";
  const [values, setValues] = useState({ password: "", password_confirm: "" });
  const [submitting, setSubmitting] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    if (values.password !== values.password_confirm) {
      setError("Passwords do not match.");
      return;
    }
    if (!token) {
      setError("This reset link is incomplete. Request a new one.");
      return;
    }
    setSubmitting(true);
    try {
      await api("/api/auth/reset-password/", {
        method: "POST",
        body: { token, password: values.password },
      });
      setComplete(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="ACCOUNT RECOVERY"
      title={complete ? "Password updated" : "Choose a new password"}
      copy={
        complete
          ? "Your new password is ready. Sign in to continue."
          : "Use a unique password with at least 12 characters."
      }
    >
      {complete ? (
        <button className="primary-button full-button" type="button" onClick={onComplete}>
          Return to sign in
        </button>
      ) : (
        <form className="auth-form" onSubmit={submit}>
          <TextInput
            label="New password"
            type="password"
            autoComplete="new-password"
            value={values.password}
            onChange={(value) => setValues({ ...values, password: value })}
            minLength={12}
            required
          />
          <TextInput
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            value={values.password_confirm}
            onChange={(value) =>
              setValues({ ...values, password_confirm: value })
            }
            minLength={12}
            required
          />
          <FormError message={error} />
          <SubmitButton submitting={submitting}>Update password</SubmitButton>
        </form>
      )}
    </AuthFrame>
  );
}

function VerifyEmailPage({ onComplete, onBack }) {
  const token = new URLSearchParams(window.location.search).get("token") || "";
  const [status, setStatus] = useState("ready");
  const [error, setError] = useState("");

  const verify = async () => {
    if (!token) {
      setError("This verification link is incomplete. Request a new email.");
      return;
    }
    setStatus("loading");
    setError("");
    try {
      await api("/api/auth/verify-email/", {
        method: "POST",
        body: { token },
      });
      setStatus("complete");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("ready");
    }
  };

  return (
    <AuthFrame
      eyebrow="VERIFY YOUR EMAIL"
      title={status === "complete" ? "Email verified" : "Confirm your address"}
      copy={
        status === "complete"
          ? "Your account is verified and ready."
          : "Confirm this email address before entering a company workspace."
      }
      footer={
        status !== "complete" && (
          <button className="text-button with-icon" type="button" onClick={onBack}>
            <ArrowLeft size={14} /> Back to sign in
          </button>
        )
      }
    >
      <FormError message={error} />
      {status === "complete" ? (
        <button className="primary-button full-button" type="button" onClick={onComplete}>
          Continue to BuildSight
        </button>
      ) : (
        <button
          className="primary-button full-button"
          type="button"
          onClick={verify}
          disabled={status === "loading"}
        >
          {status === "loading" && <Loader2 className="spinner" size={16} />}
          Verify email
        </button>
      )}
    </AuthFrame>
  );
}

function VerificationNotice({ email, onVerified, onLogout }) {
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const resend = async () => {
    setSubmitting(true);
    setError("");
    setMessage("");
    try {
      await api("/api/auth/resend-verification/", {
        method: "POST",
        body: email ? { email } : {},
      });
      setMessage("A new verification email has been sent.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthFrame
      eyebrow="ONE MORE STEP"
      title="Check your email"
      copy={`We sent a verification link to ${email || "your email address"}. Open it to secure your account.`}
      footer={
        <button className="text-button" type="button" onClick={onLogout}>
          Use a different account
        </button>
      }
    >
      <div className="verification-icon">
        <Mail size={25} />
      </div>
      {message && <div className="success-panel">{message}</div>}
      <FormError message={error} />
      <button
        className="secondary-button full-button"
        type="button"
        onClick={resend}
        disabled={submitting}
      >
        {submitting && <Loader2 className="spinner" size={16} />}
        Resend verification email
      </button>
      <button className="text-button refresh-session" type="button" onClick={onVerified}>
        I have verified my email
      </button>
    </AuthFrame>
  );
}

function OrganizationOnboarding({ session, onComplete }) {
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event) => {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      await api("/api/organizations/", {
        method: "POST",
        body: { name: name.trim() },
      });
      await onComplete();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="onboarding-shell ui">
      <div className="onboarding-card">
        <span className="brand-mark">
          <Building2 size={20} />
        </span>
        <div className="auth-eyebrow mono">ORGANIZATION SETUP</div>
        <h1 className="disp">Create your company workspace</h1>
        <p>
          Opportunities and workflow activity stay inside this secure
          organization. You will begin as the Organization Owner.
        </p>
        <form className="auth-form" onSubmit={submit}>
          <TextInput
            label="Company name"
            value={name}
            onChange={setName}
            placeholder="Example Development Company"
            autoComplete="organization"
            required
          />
          <div className="identity-note">
            <Mail size={15} /> Signed in as {session.user?.email}
          </div>
          <FormError message={error} />
          <SubmitButton submitting={submitting}>
            Create workspace
          </SubmitButton>
        </form>
      </div>
    </div>
  );
}

function TextInput({
  label,
  error,
  hint,
  onChange,
  value,
  type = "text",
  ...inputProps
}) {
  const id = `input-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <label className="text-input" htmlFor={id}>
      <span className="field-label">{label.toUpperCase()}</span>
      <input
        id={id}
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={Boolean(error)}
        aria-describedby={error || hint ? `${id}-help` : undefined}
        {...inputProps}
      />
      {(error || hint) && (
        <span id={`${id}-help`} className={error ? "field-error" : "field-hint"}>
          {error || hint}
        </span>
      )}
    </label>
  );
}

function FormError({ message }) {
  if (!message) return null;
  return (
    <div className="form-error" role="alert">
      <AlertTriangle size={16} />
      <span>{message}</span>
    </div>
  );
}

function SubmitButton({ submitting, children }) {
  return (
    <button
      className="primary-button full-button"
      type="submit"
      disabled={submitting}
    >
      {submitting && <Loader2 className="spinner" size={16} />}
      {children}
    </button>
  );
}

function ProductApp({ session, onSessionChanged, onLogout }) {
  const [view, setView] = useState("list");
  const [opportunities, setOpportunities] = useState([]);
  const [selected, setSelected] = useState(null);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const readOnly = isViewerRole(session.role);

  const loadOpportunities = async () => {
    setStatus("loading");
    setError("");
    try {
      const payload = await api("/api/opportunities/");
      setOpportunities(opportunityList(payload));
      setStatus("ready");
    } catch (requestError) {
      if (requestError.status === 401) {
        await onSessionChanged();
        return;
      }
      setError(requestError.message);
      setStatus("error");
    }
  };

  useEffect(() => {
    loadOpportunities();
  }, []);

  const openOpportunity = async (opportunity) => {
    setSelected(opportunity);
    setView("opening");
    try {
      const payload = await api(`/api/opportunities/${opportunity.id}/`);
      const detailed = normalizeOpportunity(payload);
      setSelected(detailed);
      setOpportunities((current) =>
        current.map((item) => (item.id === detailed.id ? detailed : item)),
      );
      setView("workspace");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("error");
      setView("list");
    }
  };

  const saveOpportunity = (opportunity) => {
    setSelected(opportunity);
    setOpportunities((current) => {
      const exists = current.some((item) => item.id === opportunity.id);
      return exists
        ? current.map((item) =>
            item.id === opportunity.id ? opportunity : item,
          )
        : [opportunity, ...current];
    });
    setView("workspace");
  };

  if (view === "new") {
    return (
      <ParcelEditor
        mode="create"
        onCancel={() => setView("list")}
        onSaved={saveOpportunity}
      />
    );
  }

  if (view === "opening") {
    return <FullScreenState title="Opening opportunity" loading />;
  }

  if (view === "edit" && selected) {
    return (
      <ParcelEditor
        mode="edit"
        opportunity={selected}
        onCancel={() => setView("workspace")}
        onSaved={saveOpportunity}
      />
    );
  }

  if (view === "workspace" && selected) {
    return (
      <OpportunityWorkspace
        key={selected.id}
        opportunity={selected}
        organization={session.organization}
        user={session.user}
        role={session.role}
        readOnly={readOnly}
        onBack={() => setView("list")}
        onEdit={() => setView("edit")}
        onChanged={saveOpportunity}
      />
    );
  }

  return (
    <OpportunityDashboard
      session={session}
      opportunities={opportunities}
      status={status}
      error={error}
      readOnly={readOnly}
      onRetry={loadOpportunities}
      onRefresh={loadOpportunities}
      onNew={() => setView("new")}
      onOpen={openOpportunity}
      onLogout={onLogout}
    />
  );
}

function OpportunityDashboard({
  session,
  opportunities,
  status,
  error,
  readOnly,
  onRetry,
  onRefresh,
  onNew,
  onOpen,
  onLogout,
}) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return opportunities;
    return opportunities.filter((item) =>
      [
        item.name,
        item.market,
        item.address,
        item.parcelNumber,
        item.county,
        item.zoningCode,
      ]
        .join(" ")
        .toLowerCase()
        .includes(term),
    );
  }, [opportunities, query]);

  return (
    <div className="dashboard-shell ui">
      <DashboardHeader session={session} onLogout={onLogout} />
      <main className="dashboard-main">
        <div className="dashboard-heading">
          <div>
            <div className="page-eyebrow mono">DEVELOPMENT PIPELINE</div>
            <h1 className="disp">Saved opportunities</h1>
            <p>
              Open a parcel to review its data and move through the nine-stage
              development workflow.
            </p>
          </div>
          {!readOnly && (
            <button className="primary-button" type="button" onClick={onNew}>
              <Plus size={17} /> New opportunity
            </button>
          )}
        </div>

        {readOnly && <ReadOnlyBanner />}

        <div className="list-toolbar">
          <label className="search-control">
            <Search size={16} aria-hidden="true" />
            <span className="sr-only">Search opportunities</span>
            <input
              type="search"
              placeholder="Search name, address, market, or parcel number"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <button
            className="icon-button"
            type="button"
            onClick={onRefresh}
            disabled={status === "loading"}
            aria-label="Refresh opportunities"
          >
            <RefreshCcw
              size={16}
              className={status === "loading" ? "spinner" : ""}
            />
          </button>
        </div>

        {status === "loading" && (
          <InlineState title="Loading opportunities" loading />
        )}
        {status === "error" && (
          <InlineState
            title="Opportunities could not be loaded"
            message={error}
            actionLabel="Try again"
            onAction={onRetry}
          />
        )}
        {status === "ready" && opportunities.length === 0 && (
          <InlineState
            Icon={MapPin}
            title="No opportunities yet"
            message={
              readOnly
                ? "An Organization Owner or Acquisition Analyst can add the first parcel."
                : "Create the first parcel to start your development pipeline."
            }
            actionLabel={readOnly ? undefined : "Create opportunity"}
            onAction={readOnly ? undefined : onNew}
          />
        )}
        {status === "ready" &&
          opportunities.length > 0 &&
          filtered.length === 0 && (
            <InlineState
              Icon={Search}
              title="No matching opportunities"
              message="Try a different name, address, market, or parcel number."
            />
          )}
        {status === "ready" && filtered.length > 0 && (
          <div className="opportunity-grid">
            {filtered.map((opportunity) => (
              <OpportunityCard
                key={opportunity.id}
                opportunity={opportunity}
                onOpen={() => onOpen(opportunity)}
              />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

function DashboardHeader({ session, onLogout }) {
  return (
    <header className="dashboard-header">
      <div className="dashboard-brand">
        <span className="brand-mark">
          <Building2 size={19} />
        </span>
        <div>
          <div className="brand-name">BuildSight AI</div>
          <div className="brand-subtitle">
            {(session.organization?.name || "ORGANIZATION WORKSPACE").toUpperCase()}
          </div>
        </div>
      </div>
      <div className="account-summary">
        <div>
          <strong>
            {session.user?.first_name ||
              session.user?.name ||
              session.user?.email}
          </strong>
          <span className="mono">{roleLabel(session.role).toUpperCase()}</span>
        </div>
        <button className="icon-button light" type="button" onClick={onLogout}>
          <LogOut size={16} />
          <span className="logout-label">Sign out</span>
        </button>
      </div>
    </header>
  );
}

function OpportunityCard({ opportunity, onOpen }) {
  const StageIcon = STAGES[opportunity.currentStage].Icon;
  return (
    <article className="opportunity-card">
      <div className="opportunity-card-top">
        <span className="parcel-icon">
          <MapPin size={17} />
        </span>
        <span className="stage-pill mono">
          STAGE {opportunity.currentStage + 1} OF 9
        </span>
      </div>
      <h2 className="disp">{opportunity.name}</h2>
      <p className="opportunity-location">
        {opportunity.address || opportunity.market || "Location not entered"}
      </p>
      <div className="opportunity-facts">
        <span>
          <strong>{opportunity.acres || "—"}</strong> acres
        </span>
        <span>
          <strong>{opportunity.zoningCode || "—"}</strong> zoning
        </span>
        <span>
          <strong>{money(opportunity.price)}</strong> asking
        </span>
      </div>
      <div className="opportunity-stage">
        <StageIcon size={15} />
        <div>
          <span className="mono">CURRENT STAGE</span>
          <strong>{STAGES[opportunity.currentStage].label}</strong>
        </div>
      </div>
      <div className="opportunity-card-footer">
        <span className="mono">UPDATED {formatDate(opportunity.updatedAt)}</span>
        <button className="open-button" type="button" onClick={onOpen}>
          Open <ChevronRight size={15} />
        </button>
      </div>
    </article>
  );
}

function InlineState({
  Icon = Building2,
  title,
  message,
  loading,
  actionLabel,
  onAction,
}) {
  return (
    <div className="inline-state">
      <span className="inline-state-icon">
        {loading ? <Loader2 className="spinner" size={21} /> : <Icon size={21} />}
      </span>
      <h2 className="disp">{title}</h2>
      {message && <p>{message}</p>}
      {onAction && (
        <button className="secondary-button" type="button" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

function ReadOnlyBanner() {
  return (
    <div className="readonly-banner" role="status">
      <Eye size={17} />
      <div>
        <strong>Read-only workspace</strong>
        <span>
          Viewers can review saved opportunities and reached stages but cannot
          create, edit, or advance records.
        </span>
      </div>
    </div>
  );
}

function ParcelEditor({ mode, opportunity, onCancel, onSaved }) {
  const [values, setValues] = useState(() => parcelFormValues(opportunity));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState({});

  const update = (key) => (value) =>
    setValues((current) => ({ ...current, [key]: value }));

  const validate = () => {
    const next = {};
    if (!values.name.trim()) next.name = "Enter an opportunity name.";
    if (!values.addressLine1.trim())
      next.address_line1 = "Enter a parcel street address.";
    if (!values.city.trim()) next.city = "Enter a city.";
    if (!/^[a-z]{2}$/i.test(values.state.trim()))
      next.state = "Enter a two-letter state abbreviation.";
    if (!values.postalCode.trim()) next.postal_code = "Enter a postal code.";
    if (values.acres !== "" && !(finiteValue(values.acres) > 0))
      next.lot_size_acres = "Acres must be above zero.";
    if (finiteValue(values.price) < 0) next.price = "Price cannot be negative.";
    if (
      values.latitude !== "" &&
      (finiteValue(values.latitude) < -90 || finiteValue(values.latitude) > 90)
    )
      next.latitude = "Latitude must be between -90 and 90.";
    if (
      values.longitude !== "" &&
      (finiteValue(values.longitude) < -180 ||
        finiteValue(values.longitude) > 180)
    )
      next.longitude = "Longitude must be between -180 and 180.";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = async (event) => {
    event.preventDefault();
    setError("");
    if (!validate()) return;
    setSubmitting(true);
    try {
      const path =
        mode === "edit"
          ? `/api/opportunities/${opportunity.id}/`
          : "/api/opportunities/";
      const payload = await api(path, {
        method: mode === "edit" ? "PATCH" : "POST",
        body: parcelPayload(values),
      });
      onSaved(normalizeOpportunity(payload));
    } catch (requestError) {
      setError(requestError.message);
      setErrors(fieldErrors(requestError));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="editor-shell ui">
      <header className="editor-header">
        <button className="back-button" type="button" onClick={onCancel}>
          <ArrowLeft size={16} /> Back
        </button>
        <div className="editor-brand">
          <span className="brand-mark">
            <Building2 size={17} />
          </span>
          <span className="disp">BuildSight AI</span>
        </div>
      </header>
      <main className="editor-main">
        <div className="page-eyebrow mono">
          {mode === "edit" ? "EDIT SAVED PARCEL" : "NEW OPPORTUNITY"}
        </div>
        <h1 className="disp">
          {mode === "edit" ? "Update parcel information" : "Enter parcel information"}
        </h1>
        <p className="editor-copy">
          These saved facts anchor the opportunity through all nine workflow
          stages. Financial and AI workflows arrive in later phases.
        </p>
        <form className="parcel-form" onSubmit={submit}>
          <FormSection title="Opportunity identity" eyebrow="01 · OPPORTUNITY">
            <div className="form-grid">
              <TextInput
                label="Opportunity name"
                value={values.name}
                onChange={update("name")}
                error={errors.name}
                placeholder="Watson Street assemblage"
                required
              />
              <label className="text-input">
                <span className="field-label">DESCRIPTION</span>
                <textarea
                  rows="3"
                  value={values.description}
                  onChange={(event) => update("description")(event.target.value)}
                  placeholder="Short internal description of the opportunity"
                />
              </label>
            </div>
          </FormSection>
          <FormSection title="Parcel location" eyebrow="02 · LOCATION">
            <div className="form-grid">
              <div className="full-span">
                <TextInput
                  label="Address line 1"
                  value={values.addressLine1}
                  onChange={update("addressLine1")}
                  error={errors.address_line1}
                  placeholder="Street address"
                  required
                />
              </div>
              <div className="full-span">
                <TextInput
                  label="Address line 2"
                  value={values.addressLine2}
                  onChange={update("addressLine2")}
                  error={errors.address_line2}
                  placeholder="Suite, unit, or additional location detail"
                />
              </div>
              <TextInput
                label="City"
                value={values.city}
                onChange={update("city")}
                error={errors.city}
                placeholder="Rock Hill"
                required
              />
              <TextInput
                label="State"
                value={values.state}
                onChange={(value) => update("state")(value.toUpperCase())}
                error={errors.state}
                placeholder="SC"
                maxLength={2}
                required
              />
              <TextInput
                label="Postal code"
                value={values.postalCode}
                onChange={update("postalCode")}
                error={errors.postal_code}
                placeholder="29730"
                required
              />
              <TextInput
                label="County"
                value={values.county}
                onChange={update("county")}
                error={errors.county}
                placeholder="York County"
              />
            </div>
          </FormSection>
          <FormSection title="Parcel facts" eyebrow="03 · PARCEL">
            <div className="form-grid">
              <TextInput
                label="Parcel number"
                value={values.parcelNumber}
                onChange={update("parcelNumber")}
                error={errors.parcel_number}
                placeholder="Tax map or assessor parcel number"
              />
              <TextInput
                label="Zoning code"
                value={values.zoningCode}
                onChange={update("zoningCode")}
                error={errors.zoning_code}
                placeholder="Current recorded zoning"
              />
              <TextInput
                label="Lot size"
                type="number"
                min="0.01"
                step="0.01"
                value={values.acres}
                onChange={update("acres")}
                error={errors.lot_size_acres}
                hint="Acres"
              />
              <TextInput
                label="Asking price"
                type="number"
                min="0"
                step="1"
                value={values.price}
                onChange={update("price")}
                error={errors.asking_price || errors.price}
                hint="USD"
              />
              <TextInput
                label="Latitude"
                type="number"
                min="-90"
                max="90"
                step="any"
                value={values.latitude}
                onChange={update("latitude")}
                error={errors.latitude}
              />
              <TextInput
                label="Longitude"
                type="number"
                min="-180"
                max="180"
                step="any"
                value={values.longitude}
                onChange={update("longitude")}
                error={errors.longitude}
              />
              <label className="text-input full-span">
                <span className="field-label">PARCEL NOTES</span>
                <textarea
                  rows="4"
                  value={values.note}
                  onChange={(event) => update("note")(event.target.value)}
                  placeholder="Known utility, access, entitlement, or diligence context"
                />
              </label>
            </div>
          </FormSection>
          <FormError message={error} />
          <div className="form-actions">
            <button className="secondary-button" type="button" onClick={onCancel}>
              Cancel
            </button>
            <SubmitButton submitting={submitting}>
              {mode === "edit" ? "Save changes" : "Create opportunity"}
            </SubmitButton>
          </div>
        </form>
      </main>
    </div>
  );
}

function FormSection({ eyebrow, title, children }) {
  return (
    <section className="form-section">
      <div className="card-eyebrow mono">{eyebrow}</div>
      <h2 className="disp">{title}</h2>
      {children}
    </section>
  );
}

function OpportunityWorkspace({
  opportunity,
  organization,
  user,
  role,
  readOnly,
  onBack,
  onEdit,
  onChanged,
}) {
  const [selectedStage, setSelectedStage] = useState(opportunity.currentStage);
  const [record, setRecord] = useState(opportunity);
  const [pendingAction, setPendingAction] = useState("");
  const [decisionDialog, setDecisionDialog] = useState(null);
  const [error, setError] = useState("");
  const mainRef = useRef(null);

  const applyOpportunity = (payload, moveToCurrent = false) => {
    const updated = normalizeOpportunity(payload);
    setRecord(updated);
    if (moveToCurrent) setSelectedStage(updated.currentStage);
    onChanged(updated);
    mainRef.current?.scrollTo({ top: 0, behavior: "smooth" });
    return updated;
  };

  const reconcileConflict = async (requestError) => {
    if (requestError.status !== 409) return;
    try {
      const payload = await api(`/api/opportunities/${record.id}/`);
      applyOpportunity(payload);
    } catch {
      // Preserve the original conflict message when refresh also fails.
    }
  };

  const goTo = (index) => {
    if (index > record.reachedStage) return;
    setSelectedStage(index);
    setError("");
    mainRef.current?.scrollTo({ top: 0, behavior: "smooth" });
  };

  const advance = async () => {
    const selected = stageAt(record, selectedStage);
    if (readOnly || !allows(selected, "advance")) return;
    setPendingAction("advance");
    setError("");
    try {
      const payload = await api(`/api/opportunities/${record.id}/advance/`, {
        method: "POST",
        body: { from_stage: selectedStage + 1 },
      });
      applyOpportunity(payload, true);
    } catch (requestError) {
      setError(requestError.message);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const submitApproval = async () => {
    const selected = stageAt(record, selectedStage);
    if (readOnly || !allows(selected, "submit")) return;
    setPendingAction("submit");
    setError("");
    try {
      const payload = await submitStageApproval(
        record.id,
        selectedStage + 1,
      );
      applyOpportunity(payload);
    } catch (requestError) {
      setError(requestError.message);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const approveApproval = async ({ comment, confirmSelfApproval }) => {
    const selected = stageAt(record, selectedStage);
    if (
      readOnly ||
      !isOwnerRole(role) ||
      !allows(selected, "approve")
    )
      return;
    setPendingAction("approve");
    setError("");
    try {
      const payload = await approveStageApproval(
        record.id,
        selectedStage + 1,
        { comment, confirmSelfApproval },
      );
      applyOpportunity(payload);
      setDecisionDialog(null);
    } catch (requestError) {
      setError(requestError.message);
      if (requestError.status === 409) setDecisionDialog(null);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const rejectApproval = async ({ comment }) => {
    const selected = stageAt(record, selectedStage);
    if (
      readOnly ||
      !isOwnerRole(role) ||
      !allows(selected, "reject")
    )
      return;
    setPendingAction("reject");
    setError("");
    try {
      const payload = await rejectStageApproval(
        record.id,
        selectedStage + 1,
        { comment },
      );
      applyOpportunity(payload);
      setDecisionDialog(null);
    } catch (requestError) {
      setError(requestError.message);
      if (requestError.status === 409) setDecisionDialog(null);
      await reconcileConflict(requestError);
    } finally {
      setPendingAction("");
    }
  };

  const active = STAGES[selectedStage];
  const selectedStageRecord = stageAt(record, selectedStage);
  const canEditParcel =
    !readOnly &&
    selectedStage === record.currentStage &&
    allows(selectedStageRecord, "edit");

  return (
    <div className="app-shell ui">
      <aside className="sidebar" aria-label="BuildSight workflow">
        <div className="brand">
          <span className="brand-mark">
            <Building2 size={19} />
          </span>
          <div>
            <div className="brand-name">BuildSight AI</div>
            <div className="brand-subtitle">
              {(organization?.name || "ORGANIZATION").toUpperCase()}
            </div>
          </div>
        </div>
        <button className="all-opportunities" type="button" onClick={onBack}>
          <ArrowLeft size={14} /> All opportunities
        </button>
        <div className="pipeline-label mono">NINE-STAGE WORKFLOW</div>
        <nav className="stage-nav bs-scroll" aria-label="Project stages">
          {STAGES.map((stage, index) => {
            const activeStage = index === selectedStage;
            const locked = index > record.reachedStage;
            const completed = index < record.reachedStage;
            const workflowStage = stageAt(record, index);
            const approvalAccessibility =
              workflowStage?.requiresApproval && !locked
                ? `, review status ${approvalStateLabel(workflowStage.approvalState)}`
                : "";
            const Icon = stage.Icon;
            return (
              <div key={stage.key}>
                <button
                  className={`stage-button ${activeStage ? "active" : ""} ${locked ? "locked" : ""}`}
                  type="button"
                  disabled={locked}
                  onClick={() => goTo(index)}
                  aria-current={activeStage ? "step" : undefined}
                  aria-label={`${index + 1}. ${stage.label}${locked ? ", locked" : ""}${approvalAccessibility}`}
                >
                  <span
                    className={`stage-icon ${activeStage ? "active" : ""} ${completed ? "done" : ""}`}
                  >
                    {completed ? <Check size={15} strokeWidth={3} /> : <Icon size={15} />}
                  </span>
                  <span>
                    <span className="stage-number mono">
                      {String(index + 1).padStart(2, "0")} · {stage.sub.toUpperCase()}
                    </span>
                    <span className="stage-name">
                      {stage.label}
                      {workflowStage?.requiresApproval && !locked && (
                        <span
                          className={`stage-approval-dot approval-${workflowStage.approvalState}`}
                          data-testid={`stage-${index + 1}-approval-status`}
                          title={`Approval: ${approvalStateLabel(workflowStage.approvalState)}`}
                          aria-hidden="true"
                        />
                      )}
                    </span>
                  </span>
                </button>
                {index < STAGES.length - 1 && (
                  <div
                    className={`stage-connector ${index < record.reachedStage ? "reached" : ""}`}
                  />
                )}
              </div>
            );
          })}
        </nav>
        <div className="cycle">
          <span className="cycle-label mono">FLYWHEEL TURN</span>
          <span className="cycle-number disp">
            {String(record.cycle).padStart(2, "0")}
          </span>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div>
            <div className="topbar-eyebrow mono">
              STAGE {selectedStage + 1} OF 9 · {active.sub.toUpperCase()}
            </div>
            <div className="topbar-title">{active.label}</div>
          </div>
          <div className="topbar-actions">
            <div className="deal-chip" aria-label="Active opportunity">
              <div className="deal-chip-name">{record.name}</div>
              <div className="deal-chip-detail">
                {record.market || "Market not entered"} · {record.acres || "—"} ac ·{" "}
                {record.parcelNumber || "No parcel number"}
              </div>
            </div>
            {canEditParcel && (
              <button className="icon-button edit-opportunity" type="button" onClick={onEdit}>
                <Pencil size={15} /> <span>Edit parcel</span>
              </button>
            )}
          </div>
        </header>
        {readOnly && <ReadOnlyBanner />}
        <div className="workspace-body">
          <main ref={mainRef} className="stage-canvas bs-scroll">
            {selectedStage === 0 ? (
              <FindStage
                opportunity={record}
                readOnly={readOnly}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
                busy={Boolean(pendingAction)}
                canAdvance={allows(selectedStageRecord, "advance")}
                canEdit={canEditParcel}
                error={error}
                onAdvance={advance}
                onEdit={onEdit}
              />
            ) : (
              <PhasePlaceholder
                stageIndex={selectedStage}
                opportunity={record}
                readOnly={readOnly}
                role={role}
                user={user}
                stageRecord={selectedStageRecord}
                isCurrent={selectedStage === record.currentStage}
                workflowComplete={record.status === "completed"}
                pendingAction={pendingAction}
                error={error}
                onAdvance={advance}
                onSubmit={submitApproval}
                onApprove={() => {
                  setError("");
                  setDecisionDialog("approve");
                }}
                onReject={() => {
                  setError("");
                  setDecisionDialog("reject");
                }}
              />
            )}
          </main>
          <WorkspaceRail
            opportunity={record}
            selectedStage={selectedStage}
            stageRecord={selectedStageRecord}
            role={role}
          />
        </div>
      </div>
      {decisionDialog && (
        <ApprovalDecisionDialog
          mode={decisionDialog}
          stage={active}
          approval={selectedStageRecord?.approval}
          user={user}
          busy={Boolean(pendingAction)}
          error={error}
          onClose={() => {
            if (!pendingAction) setDecisionDialog(null);
          }}
          onConfirm={
            decisionDialog === "approve"
              ? approveApproval
              : rejectApproval
          }
        />
      )}
    </div>
  );
}

function FindStage({
  opportunity,
  readOnly,
  isCurrent,
  workflowComplete,
  busy,
  canAdvance,
  canEdit,
  error,
  onAdvance,
  onEdit,
}) {
  return (
    <div className="stage-page">
      <p className="stage-intro">
        Review the parcel record that anchors this opportunity. Phase 1 saves
        this information securely and carries the opportunity’s stage progress
        across sessions.
      </p>
      <div className="parcel-summary">
        <section className="summary-hero">
          <div className="card-eyebrow mono">SAVED PARCEL</div>
          <h1 className="disp">{opportunity.name}</h1>
          <p>{opportunity.address || "No street address entered"}</p>
          <span>
            <MapPin size={14} /> {opportunity.market || "Market not entered"}
          </span>
        </section>
        <section className="summary-grid">
          <SummaryFact label="Gross acres" value={`${opportunity.acres || "—"} ac`} />
          <SummaryFact label="Asking price" value={money(opportunity.price)} />
          <SummaryFact
            label="Parcel number"
            value={opportunity.parcelNumber || "Not entered"}
          />
          <SummaryFact
            label="County"
            value={opportunity.county || "Not entered"}
          />
          <SummaryFact
            label="Zoning code"
            value={opportunity.zoningCode || "Not entered"}
          />
          <SummaryFact
            label="Coordinates"
            value={
              opportunity.latitude !== "" && opportunity.longitude !== ""
                ? `${opportunity.latitude}, ${opportunity.longitude}`
                : "Not entered"
            }
          />
        </section>
        {opportunity.note && (
          <section className="parcel-note">
            <div className="card-eyebrow mono">INITIAL NOTES</div>
            <p>{opportunity.note}</p>
          </section>
        )}
      </div>
      <FormError message={error} />
      {!readOnly &&
        isCurrent &&
        !workflowComplete &&
        (canEdit || canAdvance) && (
        <div className="stage-actions">
          {canEdit && (
            <button className="secondary-button" type="button" onClick={onEdit}>
              <Pencil size={15} /> Edit parcel
            </button>
          )}
          {canAdvance && (
            <button
              className="advance-button"
              type="button"
              onClick={onAdvance}
              disabled={busy}
            >
              {busy && <Loader2 className="spinner" size={16} />}
              Continue to Analyze with AI <ChevronRight size={16} />
            </button>
          )}
        </div>
      )}
      {!isCurrent && <CompletedStageNotice />}
    </div>
  );
}

function PhasePlaceholder({
  stageIndex: index,
  opportunity,
  readOnly,
  role,
  user,
  stageRecord,
  isCurrent,
  workflowComplete,
  pendingAction,
  error,
  onAdvance,
  onSubmit,
  onApprove,
  onReject,
}) {
  const stage = STAGES[index];
  const Icon = stage.Icon;
  const next = STAGES[index + 1];
  return (
    <div className="stage-page">
      <p className="stage-intro">
        This opportunity has reached {stage.label}. Its stage status is saved
        and can be reopened by every authorized team member.
      </p>
      <section className="phase-placeholder-card">
        <span className="placeholder-icon">
          <Icon size={25} />
        </span>
        <div className="phase-tag mono">STEP 2 WORKFLOW CONTROL</div>
        <h1 className="disp">{stage.label}</h1>
        <p>
          {stageRecord?.requiresApproval
            ? `Detailed ${stage.label.toLowerCase()} tools are intentionally outside this step. BuildSight records the required human approval before this stage can advance.`
            : `Detailed ${stage.label.toLowerCase()} tools are intentionally outside this step. This ungated stage retains direct, explicit advancement.`}
        </p>
        <div className="placeholder-context">
          <span className="mono">ACTIVE OPPORTUNITY</span>
          <strong>{opportunity.name}</strong>
          <small>{opportunity.market || "Market not entered"}</small>
        </div>
      </section>
      {stageRecord?.requiresApproval && (
        <StageApprovalPanel
          stage={stage}
          stageRecord={stageRecord}
          role={role}
          user={user}
          isCurrent={isCurrent}
          readOnly={readOnly}
          pendingAction={pendingAction}
          onSubmit={onSubmit}
          onApprove={onApprove}
          onReject={onReject}
        />
      )}
      <FormError message={error} />
      {!readOnly &&
        isCurrent &&
        !workflowComplete &&
        allows(stageRecord, "advance") && (
        <button
          className="advance-button"
          type="button"
          onClick={onAdvance}
          disabled={Boolean(pendingAction)}
        >
          {pendingAction === "advance" && (
            <Loader2 className="spinner" size={16} />
          )}
          {next
            ? `Save progress and continue to ${next.label}`
            : "Complete the nine-stage workflow"}
          <ChevronRight size={16} />
        </button>
      )}
      {!isCurrent && <CompletedStageNotice />}
      {!next && workflowComplete && (
        <div className="workflow-end">
          <Check size={18} />
          <span>
            All nine workflow stages are reached. Reinvestment actions arrive
            in a later implementation phase.
          </span>
        </div>
      )}
    </div>
  );
}

function StageApprovalPanel({
  stage,
  stageRecord,
  role,
  user,
  isCurrent,
  readOnly,
  pendingAction,
  onSubmit,
  onApprove,
  onReject,
}) {
  const state = stageRecord.approvalState;
  const approval = stageRecord.approval;
  const owner = isOwnerRole(role);
  const requesterIsCurrentUser = isSelfApprovalForUser(approval, user);
  const canSubmit =
    isCurrent && !readOnly && allows(stageRecord, "submit");
  const canApprove =
    isCurrent && !readOnly && owner && allows(stageRecord, "approve");
  const canReject =
    isCurrent && !readOnly && owner && allows(stageRecord, "reject");
  const statusCopy = {
    editing:
      "This stage is being prepared. Submit it when the current information is ready for review.",
    requested: owner
      ? "Review the submitted stage, then approve it or return it with a clear comment."
      : "This stage is waiting for an Organization Owner to review it.",
    approved:
      "The approval is recorded. Advancement remains a separate, explicit action.",
    rejected:
      "The reviewer requested changes. Address the feedback, then resubmit this stage.",
    stale:
      "The underlying opportunity changed after approval. Resubmit the current version before advancing.",
  }[state];

  return (
    <section
      className={`approval-panel approval-panel-${state}`}
      data-testid="approval-panel"
      aria-labelledby={`approval-heading-${stageRecord.sequence}`}
    >
      <div className="approval-panel-header">
        <div>
          <div className="approval-kicker mono">REQUIRED HUMAN APPROVAL</div>
          <h2
            id={`approval-heading-${stageRecord.sequence}`}
            className="disp"
          >
            Stage review
          </h2>
        </div>
        <span
          className={`approval-status approval-status-${state}`}
          data-testid="approval-status"
          role="status"
        >
          {approvalStateLabel(state)}
        </span>
      </div>
      <p className="approval-copy">{statusCopy}</p>

      {(approval.requesterEmail || approval.requestedAt) && (
        <div className="approval-meta-grid">
          <ApprovalMeta
            label="Requested by"
            value={approval.requesterEmail || "Unknown team member"}
          />
          <ApprovalMeta
            label="Requested"
            value={formatDateTime(approval.requestedAt) || "Time unavailable"}
          />
          {approval.deciderEmail && (
            <ApprovalMeta label="Decided by" value={approval.deciderEmail} />
          )}
          {approval.decidedAt && (
            <ApprovalMeta
              label="Decision time"
              value={formatDateTime(approval.decidedAt)}
            />
          )}
        </div>
      )}

      {state === "rejected" && (
        <div className="approval-reason" role="note">
          <AlertTriangle size={16} />
          <div>
            <strong>Reviewer comment</strong>
            <p>{approval.decisionComment || "No comment was recorded."}</p>
          </div>
        </div>
      )}

      {state === "approved" && approval.decisionComment && (
        <div className="approval-reason approval-note" role="note">
          <Check size={16} />
          <div>
            <strong>Approval comment</strong>
            <p>{approval.decisionComment}</p>
          </div>
        </div>
      )}

      {state === "stale" && (
        <div className="approval-reason stale-reason" role="note">
          <RefreshCcw size={16} />
          <div>
            <strong>Why this submission is stale</strong>
            <p>
              {approval.staleReason ||
                "Material opportunity information changed after the decision."}
            </p>
          </div>
        </div>
      )}

      {state === "approved" && requesterIsCurrentUser && (
        <div className="self-approval-record mono">
          {approval.selfApprovalConfirmed
            ? "SELF-APPROVAL CONFIRMATION RECORDED"
            : "SUBMITTED BY CURRENT USER"}
        </div>
      )}

      {(canSubmit || canApprove || canReject) && (
        <div className="approval-actions">
          {canSubmit && (
            <button
              className="primary-button"
              type="button"
              onClick={onSubmit}
              disabled={Boolean(pendingAction)}
            >
              {pendingAction === "submit" ? (
                <Loader2 className="spinner" size={16} />
              ) : (
                <Send size={16} />
              )}
              {state === "rejected" || state === "stale"
                ? `Resubmit ${stage.label} for approval`
                : `Submit ${stage.label} for approval`}
            </button>
          )}
          {canApprove && (
            <button
              className="primary-button"
              type="button"
              onClick={onApprove}
              disabled={Boolean(pendingAction)}
            >
              <Check size={16} /> Approve {stage.label}
            </button>
          )}
          {canReject && (
            <button
              className="secondary-button reject-button"
              type="button"
              onClick={onReject}
              disabled={Boolean(pendingAction)}
            >
              <X size={16} /> Reject {stage.label}
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function ApprovalMeta({ label, value }) {
  return (
    <div className="approval-meta">
      <span className="mono">{label.toUpperCase()}</span>
      <strong>{value}</strong>
    </div>
  );
}

function ApprovalDecisionDialog({
  mode,
  stage,
  approval,
  user,
  busy,
  error,
  onClose,
  onConfirm,
}) {
  const [comment, setComment] = useState("");
  const [selfConfirmed, setSelfConfirmed] = useState(false);
  const commentRef = useRef(null);
  const dialogRef = useRef(null);
  const isApproval = mode === "approve";
  const requiresSelfConfirmation =
    isApproval && isSelfApprovalForUser(approval, user);
  const invalid =
    busy ||
    (!isApproval && !comment.trim()) ||
    (requiresSelfConfirmation && !selfConfirmed);
  const title = `${isApproval ? "Approve" : "Reject"} ${stage.label}`;

  useEffect(() => {
    const previouslyFocused = document.activeElement;
    const appShell = dialogRef.current?.closest(".app-shell");
    const backgroundElements = appShell
      ? [...appShell.children].filter(
          (element) => !element.contains(dialogRef.current),
        )
      : [];
    const previousBackgroundState = backgroundElements.map((element) => ({
      element,
      inert: element.inert,
      ariaHidden: element.getAttribute("aria-hidden"),
    }));

    backgroundElements.forEach((element) => {
      element.inert = true;
      element.setAttribute("aria-hidden", "true");
    });
    commentRef.current?.focus();

    return () => {
      previousBackgroundState.forEach(({ element, inert, ariaHidden }) => {
        element.inert = inert;
        if (ariaHidden === null) element.removeAttribute("aria-hidden");
        else element.setAttribute("aria-hidden", ariaHidden);
      });
      if (previouslyFocused?.isConnected) previouslyFocused.focus();
    };
  }, []);

  useEffect(() => {
    const closeOnEscape = (event) => {
      if (event.key === "Escape" && !busy) {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;

      const focusable = [
        ...(dialogRef.current?.querySelectorAll(
          'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
        ) || []),
      ];
      if (!focusable.length) {
        event.preventDefault();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [busy, onClose]);

  const submit = (event) => {
    event.preventDefault();
    if (invalid) return;
    onConfirm({
      comment: comment.trim(),
      confirmSelfApproval: requiresSelfConfirmation
        ? selfConfirmed
        : false,
    });
  };

  return (
    <div className="approval-dialog-backdrop">
      <section
        ref={dialogRef}
        className="approval-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="approval-dialog-title"
      >
        <div className="approval-dialog-header">
          <div>
            <div className="approval-kicker mono">
              {isApproval ? "APPROVAL DECISION" : "CHANGES REQUESTED"}
            </div>
            <h2 id="approval-dialog-title" className="disp">
              {title}
            </h2>
          </div>
          <button
            className="dialog-close"
            type="button"
            aria-label="Close review dialog"
            onClick={onClose}
            disabled={busy}
          >
            <X size={18} />
          </button>
        </div>
        <form onSubmit={submit}>
          <label className="text-input" htmlFor="approval-comment">
            <span className="field-label">
              {isApproval ? "DECISION COMMENT (OPTIONAL)" : "REJECTION COMMENT"}
            </span>
            <textarea
              ref={commentRef}
              id="approval-comment"
              rows="4"
              maxLength="2000"
              required={!isApproval}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              placeholder={
                isApproval
                  ? "Add context for the approval record"
                  : "Explain what must change before resubmission"
              }
            />
          </label>

          {requiresSelfConfirmation && (
            <label className="self-approval-confirmation">
              <input
                type="checkbox"
                checked={selfConfirmed}
                onChange={(event) => setSelfConfirmed(event.target.checked)}
              />
              <span>
                <strong>
                  I understand I am approving my own submission.
                </strong>
                This confirmation will be recorded in the audit history.
              </span>
            </label>
          )}

          <FormError message={error} />
          <div className="approval-dialog-actions">
            <button
              className="secondary-button"
              type="button"
              onClick={onClose}
              disabled={busy}
            >
              Cancel
            </button>
            <button
              className={isApproval ? "primary-button" : "primary-button danger-button"}
              type="submit"
              disabled={invalid}
            >
              {busy && <Loader2 className="spinner" size={16} />}
              {isApproval ? "Confirm approval" : "Confirm rejection"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function CompletedStageNotice() {
  return (
    <div className="workflow-end">
      <Check size={18} />
      <span>
        This stage is complete. You can review it, while progress continues
        from the current stage.
      </span>
    </div>
  );
}

function SummaryFact({ label, value }) {
  return (
    <div className="summary-fact">
      <span className="mono">{label.toUpperCase()}</span>
      <strong>{value}</strong>
    </div>
  );
}

function WorkspaceRail({ opportunity, selectedStage, stageRecord, role }) {
  const progress = ((opportunity.reachedStage + 1) / STAGES.length) * 100;
  return (
    <aside className="right-rail bs-scroll" aria-label="Opportunity summary">
      <div className="rail-label mono">WORKFLOW PROGRESS</div>
      <div className="progress-card">
        <div className="progress-value disp">
          {opportunity.reachedStage + 1}
          <span>/9</span>
        </div>
        <div className="progress-track">
          <span style={{ width: `${progress}%` }} />
        </div>
        <p>
          {STAGES[opportunity.reachedStage].label} is the furthest reached
          stage.
        </p>
      </div>

      <div className="rail-label mono rail-space">CURRENT VIEW</div>
      <div className="rail-stage-card">
        {(() => {
          const Icon = STAGES[selectedStage].Icon;
          return <Icon size={17} />;
        })()}
        <div>
          <strong>{STAGES[selectedStage].label}</strong>
          <span className="mono">STAGE {selectedStage + 1}</span>
        </div>
      </div>

      <div className="rail-label mono rail-space">YOUR ACCESS</div>
      <div className="access-card">
        {isViewerRole(role) ? <Eye size={16} /> : <ShieldCheck size={16} />}
        <div>
          <strong>{roleLabel(role)}</strong>
          <span>
            {isViewerRole(role)
              ? "View opportunities and reached stages"
              : "Actions follow your organization role"}
          </span>
        </div>
      </div>

      {stageRecord?.requiresApproval && (
        <>
          <div className="rail-label mono rail-space">REVIEW STATUS</div>
          <div className="rail-review-card">
            <span
              className={`rail-review-dot approval-${stageRecord.approvalState}`}
            />
            <div>
              <strong>
                {approvalStateLabel(stageRecord.approvalState)}
              </strong>
              <span>
                {stageRecord.approvalState === "approved"
                  ? "Ready for separate advancement"
                  : "Human approval required for this stage"}
              </span>
            </div>
          </div>
        </>
      )}

      <div className="phase-one-note">
        <FileText size={16} />
        <p>
          Step 2 adds explicit approvals to required workflow stages. AI,
          billing, documents, and collaboration remain intentionally inactive.
        </p>
      </div>
    </aside>
  );
}
