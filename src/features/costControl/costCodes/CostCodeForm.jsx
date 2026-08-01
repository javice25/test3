import { useEffect, useState } from "react";

import { FormError, FormField } from "../components";

const EMPTY_COST_CODE = {
  parent: "",
  code: "",
  name: "",
  description: "",
  sort_order: 0,
  external_id: "",
};

export default function CostCodeForm({
  initialValue,
  parentChoices = [],
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save cost code",
}) {
  const [values, setValues] = useState(EMPTY_COST_CODE);

  useEffect(() => {
    setValues({ ...EMPTY_COST_CODE, ...(initialValue || {}), parent: initialValue?.parent || "" });
  }, [initialValue]);

  const update = (field) => (event) => setValues((current) => ({ ...current, [field]: event.target.value }));
  const validParents = parentChoices.filter((choice) => choice.id !== initialValue?.id && (choice.is_active || choice.id === initialValue?.parent));

  return (
    <form className="cc-form" onSubmit={(event) => {
      event.preventDefault();
      if (!submitting) onSubmit({
        parent: values.parent || null,
        code: values.code,
        name: values.name,
        description: values.description,
        sort_order: Number(values.sort_order) || 0,
        external_id: values.external_id,
      });
    }} noValidate>
      <FormError error={error} />
      <div className="cc-form-grid">
        <FormField label="Cost-code code" htmlFor="cost-code-code" required error={errors.code}>
          <input id="cost-code-code" name="code" value={values.code} onChange={update("code")} maxLength={64} required autoFocus />
        </FormField>
        <FormField label="Cost-code name" htmlFor="cost-code-name" required error={errors.name}>
          <input id="cost-code-name" name="name" value={values.name} onChange={update("name")} maxLength={255} required />
        </FormField>
        <FormField label="Parent cost code" htmlFor="cost-code-parent" error={errors.parent} hint="Leave blank to create a top-level cost code.">
          <select id="cost-code-parent" name="parent" value={values.parent} onChange={update("parent")}>
            <option value="">No parent (top level)</option>
            {validParents.map((choice) => <option key={choice.id} value={choice.id}>{choice.code} — {choice.name}</option>)}
          </select>
        </FormField>
        <FormField label="Sort order" htmlFor="cost-code-sort-order" error={errors.sort_order}>
          <input id="cost-code-sort-order" name="sort_order" type="number" min="0" step="1" value={values.sort_order} onChange={update("sort_order")} />
        </FormField>
        <FormField label="External ID" htmlFor="cost-code-external-id" error={errors.external_id}>
          <input id="cost-code-external-id" name="external_id" value={values.external_id} onChange={update("external_id")} maxLength={255} />
        </FormField>
        <FormField label="Description" htmlFor="cost-code-description" error={errors.description}>
          <textarea id="cost-code-description" name="description" value={values.description} onChange={update("description")} rows={4} />
        </FormField>
      </div>
      <div className="cc-form-actions">
        {onCancel && <button type="button" className="cc-button cc-button-secondary" onClick={onCancel} disabled={submitting}>Cancel</button>}
        <button type="submit" className="cc-button cc-button-primary" disabled={submitting}>{submitting ? "Saving…" : submitLabel}</button>
      </div>
    </form>
  );
}
