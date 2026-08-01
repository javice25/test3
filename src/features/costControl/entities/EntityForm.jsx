import { useEffect, useState } from "react";

import { FormError, FormField } from "../components";

const EMPTY_ENTITY = {
  code: "",
  legal_name: "",
  display_name: "",
  entity_type: "",
  external_id: "",
  notes: "",
};

export default function EntityForm({
  initialValue,
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save entity",
}) {
  const [values, setValues] = useState(EMPTY_ENTITY);

  useEffect(() => {
    setValues({
      ...EMPTY_ENTITY,
      ...(initialValue || {}),
    });
  }, [initialValue]);

  const update = (field) => (event) => {
    setValues((current) => ({ ...current, [field]: event.target.value }));
  };

  return (
    <form
      className="cc-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (!submitting) onSubmit(values);
      }}
      noValidate
    >
      <FormError error={error} />
      <div className="cc-form-grid">
        <FormField label="Entity code" htmlFor="entity-code" required error={errors.code}>
          <input
            id="entity-code"
            name="code"
            value={values.code}
            onChange={update("code")}
            maxLength={64}
            required
            autoFocus
          />
        </FormField>
        <FormField label="Entity type" htmlFor="entity-type" required error={errors.entity_type} hint="For example: LLC, corporation, partnership, or trust.">
          <input
            id="entity-type"
            name="entity_type"
            value={values.entity_type}
            onChange={update("entity_type")}
            maxLength={100}
            required
          />
        </FormField>
        <FormField label="Legal name" htmlFor="entity-legal-name" required error={errors.legal_name}>
          <input
            id="entity-legal-name"
            name="legal_name"
            value={values.legal_name}
            onChange={update("legal_name")}
            maxLength={255}
            required
          />
        </FormField>
        <FormField label="Display name" htmlFor="entity-display-name" error={errors.display_name}>
          <input
            id="entity-display-name"
            name="display_name"
            value={values.display_name}
            onChange={update("display_name")}
            maxLength={255}
          />
        </FormField>
        <FormField label="External ID" htmlFor="entity-external-id" error={errors.external_id}>
          <input
            id="entity-external-id"
            name="external_id"
            value={values.external_id}
            onChange={update("external_id")}
            maxLength={255}
          />
        </FormField>
        <FormField label="Notes" htmlFor="entity-notes" error={errors.notes}>
          <textarea
            id="entity-notes"
            name="notes"
            value={values.notes}
            onChange={update("notes")}
            rows={4}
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
