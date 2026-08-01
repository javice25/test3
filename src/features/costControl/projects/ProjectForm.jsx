import { useEffect, useMemo, useState } from "react";

import { FormError, FormField } from "../components";

const PROJECT_TYPES = [
  "Multifamily",
  "Single-family",
  "Commercial",
  "Industrial",
  "Mixed-use",
  "Hospitality",
  "Land development",
];

function emptyProject(timezone) {
  return {
    entity: "",
    code: "",
    name: "",
    description: "",
    project_type: "",
    currency: "USD",
    timezone: timezone || "UTC",
    start_date: "",
    target_completion_date: "",
    external_id: "",
  };
}

function payload(values) {
  return {
    ...values,
    start_date: values.start_date || null,
    target_completion_date: values.target_completion_date || null,
  };
}

export default function ProjectForm({
  initialValue,
  entities = [],
  defaultTimezone = "UTC",
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save project",
}) {
  const initial = useMemo(() => emptyProject(defaultTimezone), [defaultTimezone]);
  const [values, setValues] = useState(initial);

  useEffect(() => {
    setValues({ ...initial, ...(initialValue || {}) });
  }, [initial, initialValue]);

  const update = (field) => (event) => {
    setValues((current) => ({ ...current, [field]: event.target.value }));
  };

  return (
    <form
      className="cc-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (!submitting) onSubmit(payload(values));
      }}
      noValidate
    >
      <FormError error={error} />
      <div className="cc-form-grid">
        <FormField label="Legal entity" htmlFor="project-entity" required error={errors.entity} hint="Only entities in your current workspace are available.">
          <select id="project-entity" name="entity" value={values.entity} onChange={update("entity")} required>
            <option value="">Select an entity</option>
            {entities.map((entity) => (
              <option key={entity.id} value={entity.id}>
                {entity.code} — {entity.display_name || entity.legal_name}
              </option>
            ))}
          </select>
        </FormField>
        <FormField label="Project code" htmlFor="project-code" required error={errors.code}>
          <input id="project-code" name="code" value={values.code} onChange={update("code")} maxLength={64} required />
        </FormField>
        <FormField label="Project name" htmlFor="project-name" required error={errors.name}>
          <input id="project-name" name="name" value={values.name} onChange={update("name")} maxLength={255} required />
        </FormField>
        <FormField label="Project type" htmlFor="project-type" error={errors.project_type} hint="Use a category that fits your business; this field is not restricted to the suggestions.">
          <input id="project-type" name="project_type" value={values.project_type} onChange={update("project_type")} list="project-type-suggestions" maxLength={100} />
          <datalist id="project-type-suggestions">
            {PROJECT_TYPES.map((type) => <option key={type} value={type} />)}
          </datalist>
        </FormField>
        <FormField label="Currency" htmlFor="project-currency" required error={errors.currency} hint="Three-letter ISO code, such as USD.">
          <input id="project-currency" name="currency" value={values.currency} onChange={update("currency")} maxLength={3} required />
        </FormField>
        <FormField label="Timezone" htmlFor="project-timezone" required error={errors.timezone} hint="IANA timezone, such as America/Los_Angeles.">
          <input id="project-timezone" name="timezone" value={values.timezone} onChange={update("timezone")} maxLength={64} required />
        </FormField>
        <FormField label="Start date" htmlFor="project-start-date" error={errors.start_date}>
          <input id="project-start-date" name="start_date" type="date" value={values.start_date || ""} onChange={update("start_date")} />
        </FormField>
        <FormField label="Target completion" htmlFor="project-target-date" error={errors.target_completion_date}>
          <input id="project-target-date" name="target_completion_date" type="date" value={values.target_completion_date || ""} onChange={update("target_completion_date")} />
        </FormField>
        <FormField label="External ID" htmlFor="project-external-id" error={errors.external_id}>
          <input id="project-external-id" name="external_id" value={values.external_id} onChange={update("external_id")} maxLength={255} />
        </FormField>
        <FormField label="Description" htmlFor="project-description" error={errors.description}>
          <textarea id="project-description" name="description" value={values.description} onChange={update("description")} rows={4} />
        </FormField>
      </div>
      <div className="cc-form-actions">
        {onCancel && <button type="button" className="cc-button cc-button-secondary" onClick={onCancel} disabled={submitting}>Cancel</button>}
        <button type="submit" className="cc-button cc-button-primary" disabled={submitting || entities.length === 0}>
          {submitting ? "Saving…" : submitLabel}
        </button>
      </div>
    </form>
  );
}
