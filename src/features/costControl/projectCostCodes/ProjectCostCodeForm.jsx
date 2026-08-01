import { useEffect, useState } from "react";

import { FormError, FormField } from "../components";

const EMPTY_ASSIGNMENT = {
  phase: "",
  cost_code: "",
  project_alias: "",
  description_override: "",
  sort_order: 0,
};

export default function ProjectCostCodeForm({
  projectId,
  projectName,
  initialValue,
  phases = [],
  costCodes = [],
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save assignment",
}) {
  const [values, setValues] = useState(EMPTY_ASSIGNMENT);
  useEffect(() => setValues({ ...EMPTY_ASSIGNMENT, ...(initialValue || {}) }), [initialValue]);
  const update = (field) => (event) => setValues((current) => ({ ...current, [field]: event.target.value }));

  return (
    <form className="cc-form" onSubmit={(event) => {
      event.preventDefault();
      if (!submitting) onSubmit({
        project: projectId,
        phase: values.phase,
        cost_code: values.cost_code,
        project_alias: values.project_alias,
        description_override: values.description_override,
        sort_order: Number(values.sort_order) || 0,
      });
    }} noValidate>
      <FormError error={error} />
      <p className="cc-form-context">Project: <strong>{projectName || projectId}</strong></p>
      <div className="cc-form-grid">
        <FormField label="Project phase" htmlFor="assignment-phase" required error={errors.phase} hint="Only active cost-control phases in this project are shown.">
          <select id="assignment-phase" name="phase" value={values.phase} onChange={update("phase")} required>
            <option value="">Select a phase</option>
            {phases.map((phase) => <option key={phase.id} value={phase.id}>{phase.code} — {phase.name}</option>)}
          </select>
        </FormField>
        <FormField label="Organization cost code" htmlFor="assignment-cost-code" required error={errors.cost_code}>
          <select id="assignment-cost-code" name="cost_code" value={values.cost_code} onChange={update("cost_code")} required>
            <option value="">Select a cost code</option>
            {costCodes.map((costCode) => <option key={costCode.id} value={costCode.id}>{costCode.code} — {costCode.name}</option>)}
          </select>
        </FormField>
        <FormField label="Project alias" htmlFor="assignment-alias" error={errors.project_alias}>
          <input id="assignment-alias" name="project_alias" value={values.project_alias} onChange={update("project_alias")} maxLength={255} />
        </FormField>
        <FormField label="Sort order" htmlFor="assignment-sort-order" error={errors.sort_order}>
          <input id="assignment-sort-order" name="sort_order" type="number" min="0" step="1" value={values.sort_order} onChange={update("sort_order")} />
        </FormField>
        <FormField label="Description override" htmlFor="assignment-description" error={errors.description_override} hint="Optional project-specific wording. The organization catalog remains unchanged.">
          <textarea id="assignment-description" name="description_override" value={values.description_override} onChange={update("description_override")} rows={4} />
        </FormField>
      </div>
      <div className="cc-form-actions">
        {onCancel && <button type="button" className="cc-button cc-button-secondary" onClick={onCancel} disabled={submitting}>Cancel</button>}
        <button type="submit" className="cc-button cc-button-primary" disabled={submitting || phases.length === 0 || costCodes.length === 0}>{submitting ? "Saving…" : submitLabel}</button>
      </div>
    </form>
  );
}
