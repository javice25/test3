import {
  AlertTriangle,
  Building2,
  Loader2,
  SearchX,
} from "lucide-react";

function messageFrom(error) {
  if (!error) return "The requested information could not be loaded.";
  if (typeof error === "string") return error;
  return error.message || "The requested information could not be loaded.";
}

function StateCard({ Icon, title, message, loading = false, error = false, onRetry, compact = false }) {
  return (
    <div
      className={`cost-control-data-state ${compact ? "compact" : ""}`}
      role={error ? "alert" : loading ? "status" : undefined}
      aria-live={error ? "assertive" : loading ? "polite" : undefined}
    >
      <span className="cost-control-state-icon">
        {loading ? <Loader2 className="spinner" size={22} /> : <Icon size={22} />}
      </span>
      <h2 className="disp">{title}</h2>
      {message && <p>{message}</p>}
      {onRetry && (
        <button className="secondary-button" type="button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function DataState({
  status = "ready",
  error,
  isEmpty = false,
  emptyTitle = "No records yet",
  emptyMessage,
  children,
  onRetry,
  emptyIcon: EmptyIcon = Building2,
  compact = false,
}) {
  if (status === "loading" || status === "idle") {
    return (
      <StateCard
        Icon={Loader2}
        title="Loading records"
        message="Retrieving the latest cost-control information."
        loading
        compact={compact}
      />
    );
  }

  if (status === "error" || error) {
    return (
      <StateCard
        Icon={AlertTriangle}
        title="Cost-control data could not be loaded"
        message={messageFrom(error)}
        error
        onRetry={onRetry}
        compact={compact}
      />
    );
  }

  if (isEmpty) {
    return (
      <StateCard
        Icon={EmptyIcon}
        title={emptyTitle}
        message={emptyMessage}
        compact={compact}
      />
    );
  }

  return children;
}

export function LoadingState({ title = "Loading records", message, compact = false }) {
  return <StateCard Icon={Loader2} title={title} message={message} loading compact={compact} />;
}

export function ApiErrorState({ title = "Data could not be loaded", error, onRetry, compact = false }) {
  return (
    <StateCard
      Icon={AlertTriangle}
      title={title}
      message={messageFrom(error)}
      error
      onRetry={onRetry}
      compact={compact}
    />
  );
}

export function EmptyState({ title = "No records yet", message, onAction, actionLabel, compact = false }) {
  return (
    <div className={`cost-control-data-state ${compact ? "compact" : ""}`}>
      <span className="cost-control-state-icon"><SearchX size={22} /></span>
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
