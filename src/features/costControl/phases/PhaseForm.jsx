import { useEffect, useState } from "react";

import { FormError, FormField } from "../components";

const EMPTY_PHASE = {
  code: "",
  name: "",
  description: "",
  sort_order: 0,
  start_date: "",
  target_end_date: "",
  actual_end_date: "",
};

function payload(values, projectId) {
  return {
    project: projectId,
    code: values.code,
    name: values.name,
    description: values.description,
    sort_order: Number(values.sort_order) || 0,
    start_date: values.start_date || null,
    target_end_date: values.target_end_date || null,
    actual_end_date: values.actual_end_date || null,
  };
}

export default function PhaseForm({
  projectId,
  projectName,
  initialValue,
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save phase",
}) {
  const [values, setValues] = useState(EMPTY_PHASE);

  useEffect(() => {
    setValues({ ...EMPTY_PHASE, ...(initialValue || {}) });
  }, [initialValue]);

  const update = (field) => (event) => setValues((current) => ({ ...current, [field]: event.target.value }));

  return (
    <form className="cc-form" onSubmit={(event) => { event.preventDefault(); if (!submitting) onSubmit(payload(values, projectId)); }} noValidate>
      <FormError error={error} />
      <p className="cc-form-context">Project: <strong>{projectName || projectId}</strong></p>
      <div className="cc-form-grid">
        <FormField label="Phase code" htmlFor="phase-code" required error={errors.code}>
          <input id="phase-code" name="code" value={values.code} onChange={update("code")} maxLength={64} required autoFocus />
        </FormField>
        <FormField label="Phase name" htmlFor="phase-name" required error={errors.name}>
          <input id="phase-name" name="name" value={values.name} onChange={update("name")} maxLength={255} required />
        </FormField>
        <FormField label="Sort order" htmlFor="phase-sort-order" error={errors.sort_order}>
          <input id="phase-sort-order" name="sort_order" type="number" min="0" step="1" value={values.sort_order} onChange={update("sort_order")} />
        </FormField>
        <FormField label="Start date" htmlFor="phase-start-date" error={errors.start_date}>
          <input id="phase-start-date" name="start_date" type="date" value={values.start_date || ""} onChange={update("start_date")} />
        </FormField>
        <FormField label="Target end date" htmlFor="phase-target-end" error={errors.target_end_date}>
          <input id="phase-target-end" name="target_end_date" type="date" value={values.target_end_date || ""} onChange={update("target_end_date")} />
        </FormField>
        <FormField label="Actual end date" htmlFor="phase-actual-end" error={errors.actual_end_date}>
          <input id="phase-actual-end" name="actual_end_date" type="date" value={values.actual_end_date || ""} onChange={update("actual_end_date")} />
        </FormField>
        <FormField label="Description" htmlFor="phase-description" error={errors.description}>
          <textarea id="phase-description" name="description" value={values.description} onChange={update("description")} rows={4} />
        </FormField>
      </div>
      <div className="cc-form-actions">
        {onCancel && <button type="button" className="cc-button cc-button-secondary" onClick={onCancel} disabled={submitting}>Cancel</button>}
        <button type="submit" className="cc-button cc-button-primary" disabled={submitting}>{submitting ? "Saving…" : submitLabel}</button>
      </div>
    </form>
  );
}
