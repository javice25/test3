import { useEffect, useMemo, useState } from "react";

import { FormError, FormField } from "../components/index.js";

function formValue(project, initialValue) {
  return {
    name: initialValue?.name || "",
    version_number: String(initialValue?.version_number ?? 1),
    currency: project?.currency || initialValue?.currency || "",
    notes: initialValue?.notes || "",
  };
}

export default function BudgetForm({
  initialValue,
  project,
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save budget",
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
        const version = values.version_number.trim();
        if (!/^\d+$/.test(version) || BigInt(version) < 1n || BigInt(version) > 2147483647n) {
          setClientErrors({
            version_number: "Version number must be a positive whole number.",
          });
          return;
        }
        onSubmit({
          name: values.name,
          version_number: Number(version),
          currency: project?.currency || values.currency,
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
          label="Budget name"
          htmlFor="budget-name"
          required
          error={clientErrors.name || errors.name}
        >
          <input
            id="budget-name"
            name="name"
            value={values.name}
            onChange={update("name")}
            maxLength={255}
            required
            autoFocus
          />
        </FormField>
        <FormField
          label="Version number"
          htmlFor="budget-version-number"
          required
          error={clientErrors.version_number || errors.version_number}
          hint="Use a positive whole number that is unique for this project."
        >
          <input
            id="budget-version-number"
            name="version_number"
            type="text"
            inputMode="numeric"
            pattern="[0-9]+"
            value={values.version_number}
            onChange={update("version_number")}
            required
          />
        </FormField>
        <FormField
          label="Currency"
          htmlFor="budget-currency"
          required
          error={clientErrors.currency || errors.currency}
          hint="Budget currency is fixed to the selected project's currency."
        >
          <input
            id="budget-currency"
            name="currency"
            value={project?.currency || values.currency}
            readOnly
            required
          />
        </FormField>
        <FormField
          label="Notes"
          htmlFor="budget-notes"
          error={clientErrors.notes || errors.notes}
        >
          <textarea
            id="budget-notes"
            name="notes"
            value={values.notes}
            onChange={update("notes")}
            rows={4}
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
