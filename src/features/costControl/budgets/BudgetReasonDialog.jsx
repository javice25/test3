import { useEffect, useId, useRef } from "react";
import { AlertTriangle, Loader2, X } from "lucide-react";

import { FormError, FormField } from "../components/index.js";

export default function BudgetReasonDialog({
  open,
  title,
  description,
  confirmLabel,
  reasonLabel,
  reason,
  onReasonChange,
  amount,
  onAmountChange,
  useFallback = false,
  onUseFallbackChange,
  amountError,
  reasonError,
  error,
  busy = false,
  onConfirm,
  onCancel,
}) {
  const titleId = useId();
  const descriptionId = useId();
  const dialogRef = useRef(null);
  const cancelRef = useRef(null);
  const onCancelRef = useRef(onCancel);
  const busyRef = useRef(busy);

  useEffect(() => {
    onCancelRef.current = onCancel;
    busyRef.current = busy;
  }, [busy, onCancel]);

  useEffect(() => {
    if (!open) return undefined;
    const previousFocus = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    cancelRef.current?.focus();

    const onKeyDown = (event) => {
      if (event.key === "Escape" && !busyRef.current) onCancelRef.current?.();
      if (event.key !== "Tab") return;
      const focusable = [
        ...(dialogRef.current?.querySelectorAll(
          'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
        ) || []),
      ];
      if (!focusable.length) return;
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

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, [open]);

  if (!open) return null;

  return (
    <div className="cost-control-dialog-backdrop">
      <section
        ref={dialogRef}
        className="cost-control-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
      >
        <div className="cost-control-dialog-heading">
          <span className="cost-control-dialog-icon"><AlertTriangle size={20} /></span>
          <div>
            <p className="cost-control-eyebrow mono">CONFIRM ACTION</p>
            <h2 className="disp" id={titleId}>{title}</h2>
          </div>
          <button className="dialog-close" type="button" onClick={onCancel} disabled={busy} aria-label="Close confirmation">
            <X size={18} />
          </button>
        </div>
        <div className="cost-control-dialog-message" id={descriptionId}>{description}</div>
        <div className="budget-reason-fields">
          {amount !== undefined && (
            <>
              <FormField label="Forecast to complete" htmlFor="budget-forecast-amount" required={!useFallback} error={amountError}>
                <input
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={amount}
                  onChange={(event) => onAmountChange(event.target.value)}
                  disabled={busy || useFallback}
                />
              </FormField>
              {onUseFallbackChange && (
                <label className="budget-fallback-control">
                  <input
                    type="checkbox"
                    checked={Boolean(useFallback)}
                    onChange={(event) => onUseFallbackChange(event.target.checked)}
                    disabled={busy}
                  />
                  <span>Use the backend-calculated forecast fallback</span>
                </label>
              )}
            </>
          )}
          <FormField label={reasonLabel} htmlFor="budget-action-reason" required error={reasonError}>
            <textarea
              value={reason}
              maxLength={2000}
              onChange={(event) => onReasonChange(event.target.value)}
              disabled={busy}
            />
          </FormField>
          <FormError error={error} />
        </div>
        <div className="cost-control-dialog-actions">
          <button ref={cancelRef} className="secondary-button" type="button" onClick={onCancel} disabled={busy}>Cancel</button>
          <button className="primary-button cost-control-danger-button" type="button" onClick={onConfirm} disabled={busy}>
            {busy && <Loader2 className="spinner" size={16} />}
            {confirmLabel}
          </button>
        </div>
      </section>
    </div>
  );
}
