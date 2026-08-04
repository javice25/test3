import { useEffect, useState } from "react";

import { FormError, FormField } from "../components/index.js";

const EMPTY_CONTACT = {
  first_name: "",
  last_name: "",
  title: "",
  email: "",
  phone: "",
  is_primary: false,
};

export default function VendorContactForm({
  initialValue,
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save contact",
  allowPrimaryToggle = true,
}) {
  const [values, setValues] = useState(EMPTY_CONTACT);

  useEffect(() => {
    setValues({ ...EMPTY_CONTACT, ...(initialValue || {}) });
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
        <FormField label="First name" htmlFor="contact-first-name" required error={errors.first_name}>
          <input
            id="contact-first-name"
            name="first_name"
            value={values.first_name}
            onChange={update("first_name")}
            maxLength={150}
            required
            autoFocus
          />
        </FormField>
        <FormField label="Last name" htmlFor="contact-last-name" required error={errors.last_name}>
          <input
            id="contact-last-name"
            name="last_name"
            value={values.last_name}
            onChange={update("last_name")}
            maxLength={150}
            required
          />
        </FormField>
        <FormField label="Title" htmlFor="contact-title" error={errors.title}>
          <input
            id="contact-title"
            name="title"
            value={values.title}
            onChange={update("title")}
            maxLength={150}
          />
        </FormField>
        <FormField label="Email" htmlFor="contact-email" error={errors.email}>
          <input
            id="contact-email"
            name="email"
            type="email"
            value={values.email}
            onChange={update("email")}
            maxLength={254}
          />
        </FormField>
        <FormField label="Phone" htmlFor="contact-phone" error={errors.phone}>
          <input
            id="contact-phone"
            name="phone"
            value={values.phone}
            onChange={update("phone")}
            maxLength={50}
          />
        </FormField>
        {allowPrimaryToggle && (
          <FormField label="Primary contact" htmlFor="contact-is-primary" error={errors.is_primary}>
            <label className="cc-checkbox-field">
              <input
                id="contact-is-primary"
                name="is_primary"
                type="checkbox"
                checked={Boolean(values.is_primary)}
                onChange={(event) =>
                  setValues((current) => ({ ...current, is_primary: event.target.checked }))
                }
              />
              <span>Make this the vendor's primary contact</span>
            </label>
          </FormField>
        )}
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
