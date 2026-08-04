import { useEffect, useMemo, useState } from "react";

import { FormError, FormField } from "../components/index.js";

const COMMITMENT_TYPES = [
  ["prime_contract", "Prime Contract"],
  ["subcontract", "Subcontract"],
  ["purchase_order", "Purchase Order"],
  ["professional_services", "Professional Services"],
  ["consultant_agreement", "Consultant Agreement"],
  ["utility_agreement", "Utility Agreement"],
  ["other", "Other"],
];

function formValue(project, initialValue) {
  return {
    vendor: initialValue?.vendor ? String(initialValue.vendor) : "",
    commitment_number: initialValue?.commitment_number || "",
    title: initialValue?.title || "",
    commitment_type: initialValue?.commitment_type || "prime_contract",
    description: initialValue?.description || "",
    executed_date: initialValue?.executed_date || "",
    start_date: initialValue?.start_date || "",
    completion_date: initialValue?.completion_date || "",
    currency: project?.currency || initialValue?.currency || "",
    retention_percent: String(initialValue?.retention_percent ?? "0.00"),
    payment_terms: initialValue?.payment_terms || "",
    external_reference: initialValue?.external_reference || "",
    notes: initialValue?.notes || "",
  };
}

export default function CommitmentForm({
  initialValue,
  project,
  vendors = [],
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save commitment",
}) {
  const initial = useMemo(
    () => formValue(project, initialValue),
    [initialValue, project],
  );
  const [values, setValues] = useState(initial);
  const [clientErrors, setClientErrors] = useState({});

  useEffect(() => {
    setValues(initial);
    setClientErrors({});
  }, [initial]);

  const update = (field) => (event) => {
    setValues((current) => ({ ...current, [field]: event.target.value }));
    setClientErrors((current) => ({ ...current, [field]: "" }));
  };

  return (
    <form
      className="cc-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (submitting) return;
        if (!values.vendor) {
          setClientErrors({ vendor: "Select a vendor." });
          return;
        }
        onSubmit({
          vendor: values.vendor,
          commitment_number: values.commitment_number,
          title: values.title,
          commitment_type: values.commitment_type,
          description: values.description,
          executed_date: values.executed_date || null,
          start_date: values.start_date || null,
          completion_date: values.completion_date || null,
          currency: project?.currency || values.currency,
          retention_percent: values.retention_percent,
          payment_terms: values.payment_terms,
          external_reference: values.external_reference,
          notes: values.notes,
        });
      }}
      noValidate
    >
      <FormError error={error} />
      <p className="cc-form-context">
        Project: <strong>{project?.name || project?.code || "Current project"}</strong>
      </p>
      <div className="cc-form-grid">
        <FormField
          label="Vendor"
          htmlFor="commitment-vendor"
          required
          error={clientErrors.vendor || errors.vendor}
        >
          <select
            id="commitment-vendor"
            name="vendor"
            value={values.vendor}
            onChange={update("vendor")}
            required
          >
            <option value="">Select a vendor…</option>
            {vendors.map((vendor) => (
              <option key={vendor.id} value={vendor.id}>
                {vendor.vendor_code} · {vendor.display_name}
              </option>
            ))}
          </select>
        </FormField>
        <FormField
          label="Commitment number"
          htmlFor="commitment-number"
          required
          error={clientErrors.commitment_number || errors.commitment_number}
          hint="Must be unique within this project."
        >
          <input
            id="commitment-number"
            name="commitment_number"
            value={values.commitment_number}
            onChange={update("commitment_number")}
            maxLength={64}
            required
            autoFocus
          />
        </FormField>
        <FormField label="Title" htmlFor="commitment-title" required error={clientErrors.title || errors.title}>
          <input
            id="commitment-title"
            name="title"
            value={values.title}
            onChange={update("title")}
            maxLength={255}
            required
          />
        </FormField>
        <FormField label="Commitment type" htmlFor="commitment-type" required error={clientErrors.commitment_type || errors.commitment_type}>
          <select
            id="commitment-type"
            name="commitment_type"
            value={values.commitment_type}
            onChange={update("commitment_type")}
            required
          >
            {COMMITMENT_TYPES.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </FormField>
        <FormField
          label="Currency"
          htmlFor="commitment-currency"
          required
          error={clientErrors.currency || errors.currency}
          hint="Commitment currency is fixed to the selected project's currency."
        >
          <input
            id="commitment-currency"
            name="currency"
            value={project?.currency || values.currency}
            readOnly
            required
          />
        </FormField>
        <FormField
          label="Retention percent"
          htmlFor="commitment-retention"
          required
          error={clientErrors.retention_percent || errors.retention_percent}
        >
          <input
            id="commitment-retention"
            name="retention_percent"
            type="text"
            inputMode="decimal"
            value={values.retention_percent}
            onChange={update("retention_percent")}
            required
          />
        </FormField>
        <FormField label="Executed date" htmlFor="commitment-executed-date" error={clientErrors.executed_date || errors.executed_date}>
          <input
            id="commitment-executed-date"
            name="executed_date"
            type="date"
            value={values.executed_date}
            onChange={update("executed_date")}
          />
        </FormField>
        <FormField label="Start date" htmlFor="commitment-start-date" error={clientErrors.start_date || errors.start_date}>
          <input
            id="commitment-start-date"
            name="start_date"
            type="date"
            value={values.start_date}
            onChange={update("start_date")}
          />
        </FormField>
        <FormField label="Completion date" htmlFor="commitment-completion-date" error={clientErrors.completion_date || errors.completion_date}>
          <input
            id="commitment-completion-date"
            name="completion_date"
            type="date"
            value={values.completion_date}
            onChange={update("completion_date")}
          />
        </FormField>
        <FormField label="Payment terms" htmlFor="commitment-payment-terms" error={clientErrors.payment_terms || errors.payment_terms}>
          <input
            id="commitment-payment-terms"
            name="payment_terms"
            value={values.payment_terms}
            onChange={update("payment_terms")}
            maxLength={255}
          />
        </FormField>
        <FormField label="External reference" htmlFor="commitment-external-reference" error={clientErrors.external_reference || errors.external_reference}>
          <input
            id="commitment-external-reference"
            name="external_reference"
            value={values.external_reference}
            onChange={update("external_reference")}
            maxLength={255}
          />
        </FormField>
        <FormField label="Description" htmlFor="commitment-description" error={clientErrors.description || errors.description}>
          <textarea
            id="commitment-description"
            name="description"
            value={values.description}
            onChange={update("description")}
            rows={3}
          />
        </FormField>
        <FormField label="Notes" htmlFor="commitment-notes" error={clientErrors.notes || errors.notes}>
          <textarea
            id="commitment-notes"
            name="notes"
            value={values.notes}
            onChange={update("notes")}
            rows={3}
          />
        </FormField>
      </div>
      <div className="cc-form-actions">
        {onCancel && (
          <button
            type="button"
            className="cc-button cc-button-secondary"
            onClick={onCancel}
            disabled={submitting}
          >
            Cancel
          </button>
        )}
        <button
          type="submit"
          className="cc-button cc-button-primary"
          disabled={submitting || !project}
        >
          {submitting ? "Saving…" : submitLabel}
        </button>
      </div>
    </form>
  );
}
