import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Archive, ArrowLeft, Pencil, Plus, RotateCcw, Star } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  createVendorContact,
  deactivateVendor,
  deactivateVendorContact,
  fieldErrors,
  getVendor,
  listAllVendorContacts,
  makeVendorContactPrimary,
  reactivateVendor,
  updateVendor,
  updateVendorContact,
} from "../api/costControlApi.js";
import {
  ApiErrorState,
  ConfirmationDialog,
  DataState,
  DataTable,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import { formatCostControlDateTime, humanizeCostControlValue } from "../utils/formatters.js";
import VendorContactForm from "./VendorContactForm.jsx";
import VendorForm from "./VendorForm.jsx";

function errorTitle(error) {
  if (error?.status === 404) return "Vendor not found";
  if (error?.status === 403) return "Vendor access denied";
  return "Vendor could not be loaded";
}

function contactEditValue(contact) {
  return {
    first_name: contact.first_name || "",
    last_name: contact.last_name || "",
    title: contact.title || "",
    email: contact.email || "",
    phone: contact.phone || "",
  };
}

export default function VendorDetailPage() {
  const { vendorId } = useParams();
  const { capabilities, notify, refreshSession } = useCostControl();
  const [searchParams, setSearchParams] = useSearchParams();
  const editing = capabilities.canManageVendors && searchParams.get("edit") === "1";
  const [vendor, setVendor] = useState(null);
  const [contacts, setContacts] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [formErrors, setFormErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [statusChangeOpen, setStatusChangeOpen] = useState(false);
  const [statusChangeBusy, setStatusChangeBusy] = useState(false);

  const [addingContact, setAddingContact] = useState(false);
  const [editingContactId, setEditingContactId] = useState(null);
  const [contactSubmitting, setContactSubmitting] = useState(false);
  const [contactFormErrors, setContactFormErrors] = useState({});
  const [contactFormError, setContactFormError] = useState("");
  const [deactivateContactTarget, setDeactivateContactTarget] = useState(null);
  const [deactivatingContact, setDeactivatingContact] = useState(false);

  const requestRef = useRef(0);

  const load = useCallback(async () => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    setStatus("loading");
    setError(null);
    try {
      const [vendorRecord, contactRecords] = await Promise.all([
        getVendor(vendorId),
        listAllVendorContacts(vendorId, {
          include_inactive: true,
          ordering: "-is_primary,last_name,first_name,id",
        }),
      ]);
      if (requestId !== requestRef.current) return;
      setVendor(vendorRecord);
      setContacts(contactRecords);
      setStatus("ready");
    } catch (requestError) {
      if (requestId !== requestRef.current) return;
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      setError(requestError);
      setStatus("error");
    }
  }, [refreshSession, vendorId]);

  useEffect(() => {
    load();
  }, [load]);

  const refreshContacts = useCallback(async () => {
    const records = await listAllVendorContacts(vendorId, {
      include_inactive: true,
      ordering: "-is_primary,last_name,first_name,id",
    });
    setContacts(records);
  }, [vendorId]);

  const closeEdit = () => {
    setFormErrors({});
    setFormError("");
    const next = new URLSearchParams(searchParams);
    next.delete("edit");
    setSearchParams(next, { replace: true });
  };

  const openEdit = () => {
    const next = new URLSearchParams(searchParams);
    next.set("edit", "1");
    setSearchParams(next);
  };

  const submitVendor = async (values) => {
    if (submitting || !capabilities.canManageVendors) return;
    setSubmitting(true);
    setFormErrors({});
    setFormError("");
    try {
      const updated = await updateVendor(vendorId, values);
      setVendor(updated);
      notify("Vendor changes saved.");
      closeEdit();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      const nextErrors = fieldErrors(requestError);
      setFormErrors(nextErrors);
      if (Object.keys(nextErrors).length === 0) setFormError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const confirmStatusChange = async () => {
    if (statusChangeBusy || !capabilities.canManageVendorStatus) return;
    setStatusChangeBusy(true);
    try {
      const updated = vendor.is_active
        ? await deactivateVendor(vendorId)
        : await reactivateVendor(vendorId);
      setVendor(updated);
      setStatusChangeOpen(false);
      notify(updated.is_active ? "Vendor reactivated." : "Vendor deactivated. Related records were retained.");
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setStatusChangeBusy(false);
    }
  };

  const editingContact = useMemo(
    () => contacts.find((contact) => contact.id === editingContactId) || null,
    [contacts, editingContactId],
  );

  const closeContactForm = () => {
    setAddingContact(false);
    setEditingContactId(null);
    setContactFormErrors({});
    setContactFormError("");
  };

  const submitNewContact = async (values) => {
    if (contactSubmitting || !capabilities.canManageVendors) return;
    setContactSubmitting(true);
    setContactFormErrors({});
    setContactFormError("");
    try {
      await createVendorContact(vendorId, values);
      notify("Vendor contact added.");
      closeContactForm();
      await refreshContacts();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      const nextErrors = fieldErrors(requestError);
      setContactFormErrors(nextErrors);
      if (Object.keys(nextErrors).length === 0) setContactFormError(requestError.message);
    } finally {
      setContactSubmitting(false);
    }
  };

  const submitEditContact = async (values) => {
    if (contactSubmitting || !capabilities.canManageVendors || !editingContact) return;
    setContactSubmitting(true);
    setContactFormErrors({});
    setContactFormError("");
    try {
      await updateVendorContact(editingContact.id, values);
      notify("Vendor contact updated.");
      closeContactForm();
      await refreshContacts();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      const nextErrors = fieldErrors(requestError);
      setContactFormErrors(nextErrors);
      if (Object.keys(nextErrors).length === 0) setContactFormError(requestError.message);
    } finally {
      setContactSubmitting(false);
    }
  };

  const confirmDeactivateContact = async () => {
    if (!deactivateContactTarget || deactivatingContact || !capabilities.canManageVendors) return;
    setDeactivatingContact(true);
    try {
      await deactivateVendorContact(deactivateContactTarget.id);
      notify("Vendor contact deactivated.");
      setDeactivateContactTarget(null);
      await refreshContacts();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setDeactivatingContact(false);
    }
  };

  const makePrimary = async (contact) => {
    if (!capabilities.canManageVendors) return;
    try {
      await makeVendorContactPrimary(contact.id);
      notify(`${contact.first_name} ${contact.last_name} is now the primary contact.`);
      await refreshContacts();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) {
        await refreshSession();
        return;
      }
      notify({ message: requestError.message, tone: "error" });
    }
  };

  if (status === "loading") {
    return (
      <>
        <PageHeader
          eyebrow="VENDOR DETAILS"
          title="Loading vendor"
          actions={<Link className="secondary-button" to="/cost-control/vendors"><ArrowLeft size={15} /> Vendors</Link>}
        />
        <LoadingState title="Loading vendor" message="Retrieving the vendor record and contacts." />
      </>
    );
  }

  if (status === "error" || !vendor) {
    return (
      <>
        <PageHeader
          eyebrow="VENDOR DETAILS"
          title={errorTitle(error)}
          actions={<Link className="secondary-button" to="/cost-control/vendors"><ArrowLeft size={15} /> Vendors</Link>}
        />
        <ApiErrorState title={errorTitle(error)} error={error} onRetry={load} />
      </>
    );
  }

  const contactColumns = [
    {
      key: "name",
      label: "Name",
      render: (contact) => (
        <span>
          {contact.first_name} {contact.last_name}
          {contact.is_primary && (
            <span className="cc-primary-contact-tag" title="Primary contact">
              <Star size={12} aria-hidden="true" /> Primary
            </span>
          )}
        </span>
      ),
    },
    { key: "title", label: "Title", render: (contact) => contact.title || "—" },
    { key: "email", label: "Email", render: (contact) => contact.email || "—" },
    { key: "phone", label: "Phone", render: (contact) => contact.phone || "—" },
    {
      key: "is_active",
      label: "Status",
      render: (contact) => <StatusBadge active={contact.is_active} />,
    },
    {
      key: "actions",
      label: "Actions",
      className: "cost-control-actions-column",
      render: (contact) => (
        <div className="cost-control-row-actions">
          {capabilities.canManageVendors && contact.is_active && (
            <button
              className="cc-button cc-button-secondary cc-button-small"
              type="button"
              onClick={() => { closeContactForm(); setEditingContactId(contact.id); }}
            >
              <Pencil size={14} /> Edit
            </button>
          )}
          {capabilities.canManageVendors && contact.is_active && !contact.is_primary && (
            <button
              className="cc-button cc-button-secondary cc-button-small"
              type="button"
              onClick={() => makePrimary(contact)}
            >
              <Star size={14} /> Make primary
            </button>
          )}
          {capabilities.canManageVendors && contact.is_active && (
            <button
              className="cc-button cc-button-secondary cc-button-small"
              type="button"
              onClick={() => setDeactivateContactTarget(contact)}
            >
              <Archive size={14} /> Deactivate
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        eyebrow={`VENDOR ${vendor.vendor_code}`}
        title={vendor.display_name || vendor.legal_name}
        description={vendor.legal_name}
        actions={(
          <>
            <Link className="secondary-button" to="/cost-control/vendors">
              <ArrowLeft size={15} /> Vendors
            </Link>
            {capabilities.canManageVendors && !editing && (
              <button className="primary-button" type="button" onClick={openEdit}>
                <Pencil size={15} /> Edit vendor
              </button>
            )}
            {capabilities.canManageVendorStatus && (
              <button className="secondary-button" type="button" onClick={() => setStatusChangeOpen(true)}>
                {vendor.is_active ? <Archive size={15} /> : <RotateCcw size={15} />}
                {vendor.is_active ? "Deactivate" : "Reactivate"}
              </button>
            )}
          </>
        )}
      />

      {editing && (
        <section className="cost-control-panel cost-control-editor" aria-labelledby="edit-vendor-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">EDIT RECORD</p>
              <h2 className="disp" id="edit-vendor-title">Vendor information</h2>
            </div>
          </div>
          <VendorForm
            initialValue={vendor}
            onSubmit={submitVendor}
            onCancel={closeEdit}
            submitting={submitting}
            errors={formErrors}
            error={formError}
            submitLabel="Save changes"
          />
        </section>
      )}

      <section className="cost-control-panel" aria-labelledby="vendor-overview-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">OVERVIEW</p>
            <h2 className="disp" id="vendor-overview-title">Vendor record</h2>
          </div>
          <StatusBadge active={vendor.is_active} />
        </div>
        <dl className="cost-control-detail-grid">
          <div><dt>Vendor code</dt><dd className="mono">{vendor.vendor_code}</dd></div>
          <div><dt>Legal name</dt><dd>{vendor.legal_name}</dd></div>
          <div><dt>Display name</dt><dd>{vendor.display_name || "—"}</dd></div>
          <div><dt>Vendor type</dt><dd>{humanizeCostControlValue(vendor.vendor_type)}</dd></div>
          <div><dt>Tax ID (last 4)</dt><dd className="mono">{vendor.tax_id_last_four || "—"}</dd></div>
          <div><dt>Email</dt><dd>{vendor.email || "—"}</dd></div>
          <div><dt>Phone</dt><dd>{vendor.phone || "—"}</dd></div>
          <div><dt>Website</dt><dd>{vendor.website || "—"}</dd></div>
          <div>
            <dt>Address</dt>
            <dd>
              {[vendor.address_line_1, vendor.address_line_2].filter(Boolean).join(", ") || "—"}
              {vendor.city || vendor.state_or_region || vendor.postal_code ? (
                <><br />{[vendor.city, vendor.state_or_region, vendor.postal_code].filter(Boolean).join(", ")}</>
              ) : null}
              {vendor.country ? <><br />{vendor.country}</> : null}
            </dd>
          </div>
          <div><dt>Status</dt><dd><StatusBadge active={vendor.is_active} /></dd></div>
          <div><dt>Created</dt><dd>{formatCostControlDateTime(vendor.created_at)}</dd></div>
          <div><dt>Last updated</dt><dd>{formatCostControlDateTime(vendor.updated_at)}</dd></div>
        </dl>
        <div className="cost-control-detail-notes">
          <h3>Notes</h3>
          <p>{vendor.notes || "No notes have been added for this vendor."}</p>
        </div>
      </section>

      <section className="cost-control-panel" aria-labelledby="vendor-contacts-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">CONTACTS</p>
            <h2 className="disp" id="vendor-contacts-title">Vendor contacts</h2>
            <span>{contacts.length} contact{contacts.length === 1 ? "" : "s"}</span>
          </div>
          {capabilities.canManageVendors && !addingContact && !editingContactId && (
            <button
              className="secondary-button"
              type="button"
              onClick={() => setAddingContact(true)}
            >
              <Plus size={15} /> Add contact
            </button>
          )}
        </div>

        {addingContact && (
          <VendorContactForm
            onSubmit={submitNewContact}
            onCancel={closeContactForm}
            submitting={contactSubmitting}
            errors={contactFormErrors}
            error={contactFormError}
            submitLabel="Add contact"
          />
        )}

        {editingContact && (
          <VendorContactForm
            initialValue={contactEditValue(editingContact)}
            onSubmit={submitEditContact}
            onCancel={closeContactForm}
            submitting={contactSubmitting}
            errors={contactFormErrors}
            error={contactFormError}
            submitLabel="Save contact"
            allowPrimaryToggle={false}
          />
        )}

        <DataState
          status="ready"
          isEmpty={contacts.length === 0}
          emptyTitle="No contacts yet"
          emptyMessage={capabilities.canManageVendors
            ? "Add a contact so this vendor can be reached about active commitments."
            : "No contacts are available for this vendor."
          }
        >
          <DataTable
            ariaLabel="Vendor contacts"
            caption={`Contacts for ${vendor.display_name || vendor.legal_name}`}
            columns={contactColumns}
            rows={contacts}
          />
        </DataState>
      </section>

      <ConfirmationDialog
        open={statusChangeOpen}
        title={vendor.is_active ? "Deactivate vendor?" : "Reactivate vendor?"}
        message={vendor.is_active ? (
          <>Deactivate <strong>{vendor.display_name || vendor.legal_name}</strong>? It will be hidden from active vendor lists and cannot be selected for new commitments. Existing commitments are retained.</>
        ) : (
          <>Reactivate <strong>{vendor.display_name || vendor.legal_name}</strong>? It will become available for new commitments again.</>
        )}
        confirmLabel={vendor.is_active ? "Deactivate vendor" : "Reactivate vendor"}
        busy={statusChangeBusy}
        onConfirm={confirmStatusChange}
        onCancel={() => !statusChangeBusy && setStatusChangeOpen(false)}
      />

      <ConfirmationDialog
        open={Boolean(deactivateContactTarget)}
        title="Deactivate contact?"
        message={deactivateContactTarget && (
          <>Deactivate <strong>{deactivateContactTarget.first_name} {deactivateContactTarget.last_name}</strong>? The contact record is retained but hidden from active lists.</>
        )}
        confirmLabel="Deactivate contact"
        busy={deactivatingContact}
        onConfirm={confirmDeactivateContact}
        onCancel={() => !deactivatingContact && setDeactivateContactTarget(null)}
      />
    </>
  );
}
