import { useEffect, useState } from "react";

import { FormError, FormField } from "../components/index.js";

const VENDOR_TYPES = [
  ["general_contractor", "General Contractor"],
  ["subcontractor", "Subcontractor"],
  ["supplier", "Supplier"],
  ["consultant", "Consultant"],
  ["architect_engineer", "Architect / Engineer"],
  ["professional_services", "Professional Services"],
  ["utility", "Utility"],
  ["government_agency", "Government Agency"],
  ["other", "Other"],
];

const EMPTY_VENDOR = {
  vendor_code: "",
  legal_name: "",
  display_name: "",
  vendor_type: "other",
  tax_id_last_four: "",
  email: "",
  phone: "",
  website: "",
  address_line_1: "",
  address_line_2: "",
  city: "",
  state_or_region: "",
  postal_code: "",
  country: "US",
  notes: "",
};

export default function VendorForm({
  initialValue,
  onSubmit,
  onCancel,
  submitting = false,
  errors = {},
  error = "",
  submitLabel = "Save vendor",
}) {
  const [values, setValues] = useState(EMPTY_VENDOR);

  useEffect(() => {
    setValues({ ...EMPTY_VENDOR, ...(initialValue || {}) });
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
        <FormField label="Vendor code" htmlFor="vendor-code" required error={errors.vendor_code}>
          <input
            id="vendor-code"
            name="vendor_code"
            value={values.vendor_code}
            onChange={update("vendor_code")}
            maxLength={64}
            required
            autoFocus
          />
        </FormField>
        <FormField label="Vendor type" htmlFor="vendor-type" required error={errors.vendor_type}>
          <select
            id="vendor-type"
            name="vendor_type"
            value={values.vendor_type}
            onChange={update("vendor_type")}
            required
          >
            {VENDOR_TYPES.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </FormField>
        <FormField label="Legal name" htmlFor="vendor-legal-name" required error={errors.legal_name}>
          <input
            id="vendor-legal-name"
            name="legal_name"
            value={values.legal_name}
            onChange={update("legal_name")}
            maxLength={255}
            required
          />
        </FormField>
        <FormField label="Display name" htmlFor="vendor-display-name" error={errors.display_name} hint="Defaults to the legal name when left blank.">
          <input
            id="vendor-display-name"
            name="display_name"
            value={values.display_name}
            onChange={update("display_name")}
            maxLength={255}
          />
        </FormField>
        <FormField label="Tax ID, last four digits" htmlFor="vendor-tax-id" error={errors.tax_id_last_four}>
          <input
            id="vendor-tax-id"
            name="tax_id_last_four"
            value={values.tax_id_last_four}
            onChange={update("tax_id_last_four")}
            maxLength={4}
            inputMode="numeric"
            pattern="[0-9]{4}"
          />
        </FormField>
        <FormField label="Email" htmlFor="vendor-email" error={errors.email}>
          <input
            id="vendor-email"
            name="email"
            type="email"
            value={values.email}
            onChange={update("email")}
            maxLength={254}
          />
        </FormField>
        <FormField label="Phone" htmlFor="vendor-phone" error={errors.phone}>
          <input
            id="vendor-phone"
            name="phone"
            value={values.phone}
            onChange={update("phone")}
            maxLength={50}
          />
        </FormField>
        <FormField label="Website" htmlFor="vendor-website" error={errors.website}>
          <input
            id="vendor-website"
            name="website"
            type="url"
            value={values.website}
            onChange={update("website")}
            maxLength={500}
          />
        </FormField>
        <FormField label="Address line 1" htmlFor="vendor-address-1" error={errors.address_line_1}>
          <input
            id="vendor-address-1"
            name="address_line_1"
            value={values.address_line_1}
            onChange={update("address_line_1")}
            maxLength={255}
          />
        </FormField>
        <FormField label="Address line 2" htmlFor="vendor-address-2" error={errors.address_line_2}>
          <input
            id="vendor-address-2"
            name="address_line_2"
            value={values.address_line_2}
            onChange={update("address_line_2")}
            maxLength={255}
          />
        </FormField>
        <FormField label="City" htmlFor="vendor-city" error={errors.city}>
          <input
            id="vendor-city"
            name="city"
            value={values.city}
            onChange={update("city")}
            maxLength={100}
          />
        </FormField>
        <FormField label="State / region" htmlFor="vendor-state" error={errors.state_or_region}>
          <input
            id="vendor-state"
            name="state_or_region"
            value={values.state_or_region}
            onChange={update("state_or_region")}
            maxLength={100}
          />
        </FormField>
        <FormField label="Postal code" htmlFor="vendor-postal-code" error={errors.postal_code}>
          <input
            id="vendor-postal-code"
            name="postal_code"
            value={values.postal_code}
            onChange={update("postal_code")}
            maxLength={32}
          />
        </FormField>
        <FormField label="Country" htmlFor="vendor-country" required error={errors.country} hint="Two-letter country code.">
          <input
            id="vendor-country"
            name="country"
            value={values.country}
            onChange={update("country")}
            maxLength={2}
            required
          />
        </FormField>
        <FormField label="Notes" htmlFor="vendor-notes" error={errors.notes}>
          <textarea
            id="vendor-notes"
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
