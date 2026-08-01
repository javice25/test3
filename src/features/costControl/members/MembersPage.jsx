import { useCallback, useEffect, useMemo, useState } from "react";
import { MailPlus, RefreshCcw, UserRoundX, UsersRound } from "lucide-react";

import {
  createInvitation,
  deactivateMembership,
  fieldErrors,
  listInvitations,
  listMemberships,
  resendInvitation,
  revokeInvitation,
  updateMembershipRole,
} from "../../../api.js";
import {
  ConfirmationDialog,
  DataState,
  FormError,
  PageHeader,
  StatusBadge,
} from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";

function recordsFrom(payload) {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.results)) return payload.results;
  if (Array.isArray(payload?.data)) return payload.data;
  return [];
}

function memberName(member) {
  const name = [member?.user?.first_name, member?.user?.last_name]
    .filter(Boolean)
    .join(" ");
  return name || member?.user?.email || "Workspace member";
}

function roleLabel(role) {
  return role === "team_member" ? "Team Member" : role === "viewer" ? "Viewer" : "Owner";
}

export default function MembersPage() {
  const { capabilities, notify, refreshSession, session } = useCostControl();
  const canManage = capabilities.canManageMembers;
  const [members, setMembers] = useState([]);
  const [invitations, setInvitations] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState(null);
  const [inviteValues, setInviteValues] = useState({ email: "", role: "team_member" });
  const [inviteErrors, setInviteErrors] = useState({});
  const [inviteError, setInviteError] = useState("");
  const [inviteBusy, setInviteBusy] = useState(false);
  const [pendingAction, setPendingAction] = useState("");
  const [deactivateTarget, setDeactivateTarget] = useState(null);

  const load = useCallback(async () => {
    if (!canManage) {
      setMembers([]);
      setInvitations([]);
      setStatus("ready");
      setError(null);
      return;
    }
    setStatus("loading");
    setError(null);
    try {
      const [memberPayload, invitationPayload] = await Promise.all([
        listMemberships(),
        listInvitations(),
      ]);
      setMembers(recordsFrom(memberPayload));
      setInvitations(recordsFrom(invitationPayload));
      setStatus("ready");
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setError(requestError);
      setStatus("error");
    }
  }, [canManage, refreshSession]);

  useEffect(() => {
    load();
  }, [load]);

  const activeInvitations = useMemo(
    () => invitations.filter((invitation) => ["pending", "expired"].includes(invitation.status)),
    [invitations],
  );

  const invite = async (event) => {
    event.preventDefault();
    if (!canManage || inviteBusy) return;
    setInviteBusy(true);
    setInviteError("");
    setInviteErrors({});
    try {
      await createInvitation({
        email: inviteValues.email.trim(),
        role: inviteValues.role,
      });
      setInviteValues({ email: "", role: "team_member" });
      notify("Invitation sent.");
      await load();
    } catch (requestError) {
      const nextErrors = fieldErrors(requestError);
      setInviteErrors(nextErrors);
      if (!Object.keys(nextErrors).length) setInviteError(requestError.message);
    } finally {
      setInviteBusy(false);
    }
  };

  const changeRole = async (member, role) => {
    if (!canManage || pendingAction) return;
    const action = `role:${member.id}`;
    setPendingAction(action);
    try {
      await updateMembershipRole(member.id, role);
      notify(`${memberName(member)} is now a ${roleLabel(role)}.`);
      await load();
    } catch (requestError) {
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setPendingAction("");
    }
  };

  const deactivate = async () => {
    const member = deactivateTarget;
    if (!member || !canManage || pendingAction) return;
    const action = `deactivate:${member.id}`;
    setPendingAction(action);
    try {
      await deactivateMembership(member.id);
      setDeactivateTarget(null);
      notify(`${memberName(member)} no longer has workspace access.`);
      await load();
    } catch (requestError) {
      setDeactivateTarget(null);
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setPendingAction("");
    }
  };

  const invitationAction = async (invitation, action) => {
    if (!canManage || pendingAction) return;
    const actionKey = `${action}:${invitation.id}`;
    setPendingAction(actionKey);
    try {
      if (action === "resend") await resendInvitation(invitation.id);
      else await revokeInvitation(invitation.id);
      notify(action === "resend" ? "Invitation resent." : "Invitation revoked.");
      await load();
    } catch (requestError) {
      notify({ message: requestError.message, tone: "error" });
    } finally {
      setPendingAction("");
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="ORGANIZATION ACCESS"
        title="Members"
        description={canManage
          ? "Invite teammates and manage access to this organization workspace."
          : "Organization owner access is required to manage this workspace."}
      />

      {!canManage && (
        <DataState
          status="ready"
          isEmpty
          emptyIcon={UsersRound}
          emptyTitle="Owner access required"
          emptyMessage="Only an organization owner can manage workspace members."
        />
      )}

      {canManage && <DataState
        status={status}
        error={error}
        onRetry={load}
        isEmpty={status === "ready" && members.length === 0}
        emptyIcon={UsersRound}
        emptyTitle="No workspace members"
        emptyMessage="No members are available for this organization."
      >
        <section className="cost-control-panel" aria-labelledby="members-title">
          <div className="cost-control-panel-heading">
            <div>
              <p className="cost-control-eyebrow mono">CURRENT ACCESS</p>
              <h2 className="disp" id="members-title">Organization members</h2>
            </div>
          </div>
          <div className="cost-control-table-wrap">
            <table className="cost-control-table" aria-label="Organization members">
              <thead><tr><th>Member</th><th>Email</th><th>Role</th><th>Status</th>{canManage && <th>Actions</th>}</tr></thead>
              <tbody>
                {members.map((member) => {
                  const isOwner = member.role === "owner";
                  const isCurrentUser = String(member.user?.id) === String(session.user?.id);
                  return (
                    <tr key={member.id}>
                      <td><strong>{memberName(member)}</strong>{isCurrentUser && <small className="cc-member-you">You</small>}</td>
                      <td>{member.user?.email || "—"}</td>
                      <td>
                        {canManage && !isOwner && member.is_active !== false ? (
                          <select
                            aria-label={`Role for ${member.user?.email}`}
                            value={member.role}
                            disabled={Boolean(pendingAction)}
                            onChange={(event) => changeRole(member, event.target.value)}
                          >
                            <option value="team_member">Team Member</option>
                            <option value="viewer">Viewer</option>
                          </select>
                        ) : roleLabel(member.role)}
                      </td>
                      <td><StatusBadge active={member.is_active !== false} /></td>
                      {canManage && (
                        <td>
                          {!isOwner && member.is_active !== false && (
                            <button
                              className="text-button cost-control-danger-text"
                              type="button"
                              disabled={Boolean(pendingAction)}
                              onClick={() => setDeactivateTarget(member)}
                            >
                              <UserRoundX size={14} /> Deactivate access
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </DataState>}

      {canManage && status === "ready" && (
        <>
          <section className="cost-control-panel cost-control-editor" aria-labelledby="invite-member-title">
            <div className="cost-control-panel-heading">
              <div>
                <p className="cost-control-eyebrow mono">OWNER ACTION</p>
                <h2 className="disp" id="invite-member-title">Invite a member</h2>
              </div>
            </div>
            <form className="cc-member-invite-form" onSubmit={invite}>
              <label>
                <span>Email address</span>
                <input
                  type="email"
                  autoComplete="email"
                  value={inviteValues.email}
                  onChange={(event) => setInviteValues((current) => ({ ...current, email: event.target.value }))}
                  aria-invalid={Boolean(inviteErrors.email)}
                  required
                />
                {inviteErrors.email && <small className="field-error">{inviteErrors.email}</small>}
              </label>
              <label>
                <span>Workspace role</span>
                <select
                  value={inviteValues.role}
                  onChange={(event) => setInviteValues((current) => ({ ...current, role: event.target.value }))}
                >
                  <option value="team_member">Team Member</option>
                  <option value="viewer">Viewer</option>
                </select>
              </label>
              <button className="primary-button" type="submit" disabled={inviteBusy}>
                <MailPlus size={15} /> {inviteBusy ? "Sending invitation…" : "Send invitation"}
              </button>
            </form>
            <FormError error={inviteError} />
          </section>

          <section className="cost-control-panel" aria-labelledby="pending-invitations-title">
            <div className="cost-control-panel-heading">
              <div>
                <p className="cost-control-eyebrow mono">PENDING ACCESS</p>
                <h2 className="disp" id="pending-invitations-title">Invitations</h2>
              </div>
            </div>
            {activeInvitations.length ? (
              <div className="cost-control-table-wrap">
                <table className="cost-control-table" aria-label="Pending invitations">
                  <thead><tr><th>Email</th><th>Role</th><th>Status</th><th>Expires</th><th>Actions</th></tr></thead>
                  <tbody>
                    {activeInvitations.map((invitation) => (
                      <tr key={invitation.id}>
                        <td>{invitation.email}</td>
                        <td>{invitation.role_label || roleLabel(invitation.role)}</td>
                        <td><StatusBadge status={invitation.status} /></td>
                        <td>{invitation.expires_at ? new Date(invitation.expires_at).toLocaleDateString() : "—"}</td>
                        <td className="cc-member-actions">
                          <button className="text-button" type="button" disabled={Boolean(pendingAction)} onClick={() => invitationAction(invitation, "resend")}>
                            <RefreshCcw size={14} /> Resend
                          </button>
                          <button className="text-button cost-control-danger-text" type="button" disabled={Boolean(pendingAction)} onClick={() => invitationAction(invitation, "revoke")}>
                            Revoke
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="cc-empty-copy">There are no pending invitations.</p>}
          </section>
        </>
      )}

      <ConfirmationDialog
        open={Boolean(deactivateTarget)}
        title="Deactivate member access?"
        message={deactivateTarget ? `${memberName(deactivateTarget)} will no longer be able to sign in. Membership history is retained.` : ""}
        confirmLabel="Deactivate access"
        busy={pendingAction.startsWith("deactivate:")}
        onConfirm={deactivate}
        onCancel={() => !pendingAction && setDeactivateTarget(null)}
      />
    </>
  );
}
