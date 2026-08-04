import { useEffect, useMemo, useState } from "react";

import { FormError, FormField } from "../components/index.js";

function formValue(initialValue) {
  return {
    project_cost_code: initialValue?.project_cost_code
      ? String(initialValue.project_cost_code)
      : "",
    line_number: String(initialValue?.line_number ?? ""),
    description: initialValue?.description || "",
    quantity: String(initialValue?.quantity ?? "1.0000"),
    unit_cost: String(initialValue?.unit_cost ?? "0.0000"),
    notes: initialValue?.notes || "",
  };
}

export default function CommitmentLineForm({
  initialValue,
  assignmentOptions = [],
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save line",
}) {
  const initial = useMemo(() => formValue(initialValue), [initialValue]);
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
        if (!values.project_cost_code) {
          setClientErrors({ project_cost_code: "Select a project cost code." });
          return;
        }
        const lineNumberText = values.line_number.trim();
        if (!/^\d+$/.test(lineNumberText) || Number(lineNumberText) < 1) {
          setClientErrors((current) => ({
            ...current,
            line_number: "Line number must be a positive whole number.",
          }));
          return;
        }
        onSubmit({
          project_cost_code: values.project_cost_code,
          line_number: Number(lineNumberText),
          description: values.description,
          quantity: values.quantity,
          unit_cost: values.unit_cost,
          notes: values.notes,
        });
      }}
      noValidate
    >
      <FormError error={error} />
      <div className="cc-form-grid">
        <FormField
          label="Project cost code"
          htmlFor="commitment-line-pcc"
          required
          error={clientErrors.project_cost_code || errors.project_cost_code}
        >
          <select
            id="commitment-line-pcc"
            name="project_cost_code"
            value={values.project_cost_code}
            onChange={update("project_cost_code")}
            required
          >
            <option value="">Select a project cost code…</option>
            {assignmentOptions.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </FormField>
        <FormField
          label="Line number"
          htmlFor="commitment-line-number"
          required
          error={clientErrors.line_number || errors.line_number}
          hint="Must be unique within this commitment."
        >
          <input
            id="commitment-line-number"
            name="line_number"
            type="text"
            inputMode="numeric"
            pattern="[0-9]+"
            value={values.line_number}
            onChange={update("line_number")}
            required
            autoFocus
          />
        </FormField>
        <FormField label="Description" htmlFor="commitment-line-description" required error={clientErrors.description || errors.description}>
          <input
            id="commitment-line-description"
            name="description"
            value={values.description}
            onChange={update("description")}
            maxLength={500}
            required
          />
        </FormField>
        <FormField label="Quantity" htmlFor="commitment-line-quantity" required error={clientErrors.quantity || errors.quantity}>
          <input
            id="commitment-line-quantity"
            name="quantity"
            type="text"
            inputMode="decimal"
            value={values.quantity}
            onChange={update("quantity")}
            required
          />
        </FormField>
        <FormField label="Unit cost" htmlFor="commitment-line-unit-cost" required error={clientErrors.unit_cost || errors.unit_cost}>
          <input
            id="commitment-line-unit-cost"
            name="unit_cost"
            type="text"
            inputMode="decimal"
            value={values.unit_cost}
            onChange={update("unit_cost")}
            required
          />
        </FormField>
        <FormField label="Notes" htmlFor="commitment-line-notes" error={clientErrors.notes || errors.notes}>
          <textarea
            id="commitment-line-notes"
            name="notes"
            value={values.notes}
            onChange={update("notes")}
            rows={2}
          />
        </FormField>
      </div>
      <div className="cc-form-actions">
        {onCancel && (
          <button type="button" className="cc-button cc-button-secondary" onClick={onCancel} disabled={submitting}>
            Cancel
          </button>
        )}
        <button type="submit" className="cc-button cc-button-primary" disabled={submitting}>
          {submitting ? "Saving…" : submitLabel}
        </button>
      </div>
    </form>
  );
}
