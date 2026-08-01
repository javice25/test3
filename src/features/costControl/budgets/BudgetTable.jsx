import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import {
  bulkUpsertBudgetLines,
  updateBudgetLineForecast,
} from "../api/costControlApi.js";
import { FormError } from "../components/index.js";
import { useCostControl } from "../routes/CostControlRoutes.jsx";
import {
  formatCurrencyDecimal,
  formatPercentDecimal,
  sumDecimalStrings,
} from "../utils/decimal.js";
import BudgetReasonDialog from "./BudgetReasonDialog.jsx";
import { VarianceValue } from "./BudgetSummary.jsx";

const MONEY_COLUMNS = [
  ["approved_changes", "Approved changes"],
  ["revised_budget", "Revised budget"],
  ["committed", "Committed"],
  ["incurred", "Incurred"],
  ["paid", "Paid"],
  ["retainage_held", "Retainage"],
];

function validateMoney(value, { required = true, label = "Amount" } = {}) {
  const normalized = String(value ?? "").trim();
  if (!normalized) return required ? `${label} is required.` : "";
  if (normalized.startsWith("-")) return `${label} must be zero or greater.`;
  if (!/^\d+(?:\.\d{0,2})?$/.test(normalized)) {
    return `${label} must be a decimal amount with no more than two decimal places.`;
  }
  const [whole] = normalized.split(".");
  if (whole.replace(/^0+/, "").length > 18) return `${label} is too large.`;
  return "";
}

function canonicalMoney(value) {
  const normalized = String(value ?? "").trim();
  const [rawWhole, rawFraction = ""] = normalized.split(".");
  const whole = rawWhole.replace(/^0+(?=\d)/, "") || "0";
  return `${whole}.${rawFraction.padEnd(2, "0")}`;
}

function firstMessage(value) {
  if (!value) return "";
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return firstMessage(value[0]);
  if (typeof value === "object") {
    for (const nested of Object.values(value)) {
      const message = firstMessage(nested);
      if (message) return message;
    }
  }
  return "";
}

function bulkErrors(error, requestIds) {
  const details = error?.details?.errors || error?.details || {};
  const result = {};
  const lineErrors = Array.isArray(details.lines) ? details.lines : [];
  lineErrors.forEach((entry, index) => {
    if (!entry || !requestIds[index]) return;
    result[requestIds[index]] = {
      original_amount: firstMessage(entry.original_amount),
      forecast_to_complete: firstMessage(entry.forecast_to_complete),
      notes: firstMessage(entry.notes),
      general:
        firstMessage(entry.project_cost_code) ||
        firstMessage(entry.non_field_errors) ||
        firstMessage(entry.detail),
    };
  });
  for (const [key, value] of Object.entries(details)) {
    const match = key.match(/^lines(?:\.(\d+)\.|\[(\d+)\]\.)([^.]+)$/);
    if (!match) continue;
    const assignmentId = requestIds[Number(match[1] ?? match[2])];
    if (!assignmentId) continue;
    result[assignmentId] = {
      ...(result[assignmentId] || {}),
      [match[3]]: firstMessage(value),
    };
  }
  return result;
}

function initialDraftRows(assignments, lineByAssignment) {
  return Object.fromEntries(
    assignments.map((assignment) => {
      const line = lineByAssignment.get(String(assignment.id));
      return [
        String(assignment.id),
        {
          original_amount: String(line?.original_amount ?? "0.00"),
          forecast_to_complete:
            line?.forecast_to_complete === null || line?.forecast_to_complete === undefined
              ? ""
              : String(line.forecast_to_complete),
          notes: String(line?.notes ?? ""),
        },
      ];
    }),
  );
}

function assignmentDescription(assignment, costCode) {
  return (
    assignment.description_override ||
    assignment.project_alias ||
    costCode?.name ||
    "No description"
  );
}

export default function BudgetTable({
  projectId,
  budget,
  assignments,
  phases,
  costCodes,
  lines,
  summary,
  canEditDraft,
  canUpdateForecast,
  onRefresh,
  onDirtyChange,
}) {
  const { notify, refreshSession } = useCostControl();
  const [phaseFilter, setPhaseFilter] = useState("");
  const [draftRows, setDraftRows] = useState({});
  const [dirtyIds, setDirtyIds] = useState(() => new Set());
  const [rowErrors, setRowErrors] = useState({});
  const [saveError, setSaveError] = useState("");
  const [saving, setSaving] = useState(false);
  const [forecast, setForecast] = useState(null);
  const [forecastBusy, setForecastBusy] = useState(false);

  const phaseById = useMemo(
    () => new Map(phases.map((phase) => [String(phase.id), phase])),
    [phases],
  );
  const costCodeById = useMemo(
    () => new Map(costCodes.map((costCode) => [String(costCode.id), costCode])),
    [costCodes],
  );
  const lineByAssignment = useMemo(
    () => new Map(lines.map((line) => [String(line.project_cost_code), line])),
    [lines],
  );
  const summaryByAssignment = useMemo(
    () => new Map((summary?.lines || []).map((row) => [String(row.project_cost_code_id), row])),
    [summary],
  );

  useEffect(() => {
    setDraftRows(initialDraftRows(assignments, lineByAssignment));
    setDirtyIds(new Set());
    setRowErrors({});
    setSaveError("");
  }, [assignments, lineByAssignment]);

  useEffect(() => {
    onDirtyChange?.(dirtyIds.size > 0);
  }, [dirtyIds, onDirtyChange]);

  const orderedAssignments = useMemo(() => {
    return [...assignments].sort((left, right) => {
      const leftPhase = phaseById.get(String(left.phase));
      const rightPhase = phaseById.get(String(right.phase));
      const leftCode = costCodeById.get(String(left.cost_code));
      const rightCode = costCodeById.get(String(right.cost_code));
      return (
        (leftPhase?.sort_order ?? 0) - (rightPhase?.sort_order ?? 0) ||
        String(leftPhase?.code || "").localeCompare(String(rightPhase?.code || "")) ||
        (left.sort_order ?? 0) - (right.sort_order ?? 0) ||
        String(leftCode?.code || "").localeCompare(String(rightCode?.code || ""))
      );
    });
  }, [assignments, costCodeById, phaseById]);

  const visibleAssignments = useMemo(
    () => orderedAssignments.filter(
      (assignment) => !phaseFilter || String(assignment.phase) === phaseFilter,
    ),
    [orderedAssignments, phaseFilter],
  );

  const enteredOriginalTotal = useMemo(() => {
    const validValues = Object.entries(draftRows)
      .filter(([assignmentId]) => lineByAssignment.get(assignmentId)?.is_active !== false)
      .map(([, row]) => row.original_amount)
      .filter((value) => !validateMoney(value));
    return sumDecimalStrings(validValues);
  }, [draftRows, lineByAssignment]);

  const changeDraft = (assignmentId, field, value) => {
    setDraftRows((current) => ({
      ...current,
      [assignmentId]: { ...current[assignmentId], [field]: value },
    }));
    setDirtyIds((current) => new Set(current).add(assignmentId));
    setRowErrors((current) => ({
      ...current,
      [assignmentId]: { ...current[assignmentId], [field]: "", general: "" },
    }));
    setSaveError("");
  };

  const discardDraftRows = () => {
    if (saving) return;
    setDraftRows(initialDraftRows(assignments, lineByAssignment));
    setDirtyIds(new Set());
    setRowErrors({});
    setSaveError("");
  };

  const saveDraftRows = async () => {
    if (saving || !canEditDraft || dirtyIds.size === 0) return;
    const requestIds = orderedAssignments
      .map((assignment) => String(assignment.id))
      .filter((id) => dirtyIds.has(id));
    const nextErrors = {};
    for (const id of requestIds) {
      const row = draftRows[id];
      const originalError = validateMoney(row?.original_amount, { label: "Original budget" });
      const forecastError = validateMoney(row?.forecast_to_complete, {
        required: false,
        label: "Forecast to complete",
      });
      if (originalError || forecastError) {
        nextErrors[id] = {
          original_amount: originalError,
          forecast_to_complete: forecastError,
        };
      }
    }
    if (Object.keys(nextErrors).length) {
      setRowErrors(nextErrors);
      setSaveError("Correct the highlighted budget rows before saving.");
      setPhaseFilter("");
      return;
    }

    const assignmentById = new Map(assignments.map((item) => [String(item.id), item]));
    const payload = requestIds.map((id) => {
      const row = draftRows[id];
      const assignment = assignmentById.get(id);
      return {
        project_cost_code: id,
        original_amount: canonicalMoney(row.original_amount),
        forecast_to_complete: row.forecast_to_complete.trim()
          ? canonicalMoney(row.forecast_to_complete)
          : null,
        notes: row.notes,
        sort_order: Math.max(0, Number.parseInt(assignment?.sort_order, 10) || 0),
      };
    });

    setSaving(true);
    setRowErrors({});
    setSaveError("");
    let activeRequestIds = requestIds;
    try {
      let createdCount = 0;
      let updatedCount = 0;
      for (let offset = 0; offset < payload.length; offset += 500) {
        activeRequestIds = requestIds.slice(offset, offset + 500);
        const result = await bulkUpsertBudgetLines(
          budget.id,
          payload.slice(offset, offset + 500),
        );
        createdCount += result.created_count || 0;
        updatedCount += result.updated_count || 0;
      }
      notify(
        `Budget lines saved. ${createdCount} created and ${updatedCount} updated.`,
      );
      await onRefresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      const parsed = bulkErrors(requestError, activeRequestIds);
      setRowErrors(parsed);
      setPhaseFilter("");
      setSaveError(
        Object.keys(parsed).length
          ? "Some budget rows could not be saved. Your entries have been preserved."
          : requestError.message,
      );
    } finally {
      setSaving(false);
    }
  };

  const openForecast = (assignment, line, code) => {
    setForecast({
      assignmentId: String(assignment.id),
      lineId: line.id,
      code: code?.code || "cost code",
      amount: String(
        line.forecast_to_complete ??
        line.calculations?.effective_forecast_to_complete ??
        "0.00",
      ),
      reason: "",
      useFallback: false,
      amountError: "",
      reasonError: "",
      error: "",
    });
  };

  const submitForecast = async () => {
    if (!forecast || forecastBusy || !canUpdateForecast) return;
    const amountError = forecast.useFallback
      ? ""
      : validateMoney(forecast.amount, { label: "Forecast to complete" });
    const reasonError = forecast.reason.trim() ? "" : "Forecast reason is required.";
    if (amountError || reasonError) {
      setForecast((current) => ({ ...current, amountError, reasonError }));
      return;
    }
    setForecastBusy(true);
    setForecast((current) => ({ ...current, amountError: "", reasonError: "", error: "" }));
    try {
      await updateBudgetLineForecast(forecast.lineId, {
        forecast_to_complete: forecast.useFallback
          ? null
          : canonicalMoney(forecast.amount),
        reason: forecast.reason.trim(),
      });
      notify(`Forecast updated for ${forecast.code}.`);
      setForecast(null);
      await onRefresh();
    } catch (requestError) {
      if (requestError.status === 401 && refreshSession) await refreshSession();
      setForecast((current) => current && ({ ...current, error: requestError.message }));
    } finally {
      setForecastBusy(false);
    }
  };

  if (!assignments.length) {
    return (
      <section className="cost-control-panel" aria-labelledby="living-budget-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">BUDGET LINES</p>
            <h2 className="disp" id="living-budget-title">Living budget</h2>
          </div>
        </div>
        <div className="cost-control-inline-empty">
          <h3>No cost-code assignments</h3>
          <p>Configure project phases and assign organization cost codes before entering a budget.</p>
          <Link className="secondary-button" to={`/cost-control/projects/${projectId}/cost-codes`}>Set up project cost codes</Link>
        </div>
      </section>
    );
  }

  let previousPhase = null;
  return (
    <section className="cost-control-panel budget-table-panel" aria-labelledby="living-budget-title">
      <div className="cost-control-panel-heading budget-table-heading">
        <div>
          <p className="cost-control-eyebrow mono">BUDGET LINES</p>
          <h2 className="disp" id="living-budget-title">Living budget</h2>
          <span>{assignments.length} project cost-code assignment{assignments.length === 1 ? "" : "s"}</span>
        </div>
        <div className="budget-table-actions">
          <label className="budget-phase-filter">
            <span>Phase</span>
            <select value={phaseFilter} onChange={(event) => setPhaseFilter(event.target.value)}>
              <option value="">All phases</option>
              {phases.map((phase) => <option key={phase.id} value={phase.id}>{phase.code} · {phase.name}</option>)}
            </select>
          </label>
          {canEditDraft && (
            <>
              {dirtyIds.size > 0 && (
                <button className="cc-button cc-button-secondary" type="button" onClick={discardDraftRows} disabled={saving}>
                  Discard unsaved lines
                </button>
              )}
              <button className="cc-button cc-button-primary" type="button" onClick={saveDraftRows} disabled={saving || dirtyIds.size === 0}>
                {saving ? "Saving…" : "Save draft lines"}
              </button>
            </>
          )}
        </div>
      </div>

      {canEditDraft && (
        <div className="budget-entry-total" role="status">
          <span>Entered original total</span>
          <strong>{formatCurrencyDecimal(enteredOriginalTotal, budget.currency)}</strong>
          <small>Calculated exactly from the displayed decimal-string inputs. Backend totals remain authoritative after save.</small>
        </div>
      )}
      <FormError error={saveError} />

      <div className="cc-table-wrap budget-table-wrap">
        <table className="cc-table budget-table" aria-label="Living budget">
          <thead>
            <tr>
              <th className="budget-sticky budget-sticky-phase" scope="col">Phase</th>
              <th className="budget-sticky budget-sticky-code" scope="col">Cost code</th>
              <th className="budget-sticky budget-sticky-description" scope="col">Description</th>
              <th scope="col">Original budget</th>
              {MONEY_COLUMNS.map(([, label]) => <th scope="col" key={label}>{label}</th>)}
              <th scope="col">Forecast to complete</th>
              <th scope="col">Projected final cost</th>
              <th scope="col">Variance</th>
              <th scope="col">Uncommitted balance</th>
              <th scope="col">Percent paid</th>
              <th scope="col">Notes</th>
            </tr>
          </thead>
          <tbody>
            {visibleAssignments.map((assignment) => {
              const id = String(assignment.id);
              const phase = phaseById.get(String(assignment.phase));
              const code = costCodeById.get(String(assignment.cost_code));
              const line = lineByAssignment.get(id);
              const metrics = summaryByAssignment.get(id) || line?.calculations || {};
              const row = draftRows[id] || { original_amount: "0.00", forecast_to_complete: "", notes: "" };
              const errors = rowErrors[id] || {};
              const phaseChanged = previousPhase !== String(assignment.phase);
              previousPhase = String(assignment.phase);
              const canCreateLine = assignment.is_active && code?.is_active !== false;
              const rowEditable = canEditDraft && (line?.is_active || (!line && canCreateLine));
              const dirty = dirtyIds.has(id);
              return (
                <tr className={`${dirty ? "budget-row-dirty" : ""} ${line && !line.is_active ? "budget-row-inactive" : ""}`} key={id}>
                  <td className="budget-sticky budget-sticky-phase">
                    {phaseChanged || phaseFilter ? (
                      <><span className="cc-code">{phase?.code || "—"}</span><small>{phase?.name || "Unavailable phase"}</small></>
                    ) : <span aria-hidden="true">↳</span>}
                  </td>
                  <th className="budget-sticky budget-sticky-code" scope="row">
                    <span className="cc-code">{code?.code || "—"}</span>
                    <small>{code?.name || "Unavailable cost code"}</small>
                  </th>
                  <td className="budget-sticky budget-sticky-description">
                    <span>{assignmentDescription(assignment, code)}</span>
                    {assignment.project_alias && assignment.description_override && <small>Alias: {assignment.project_alias}</small>}
                    {dirty && <small className="budget-unsaved-label">Unsaved changes</small>}
                    {line && !line.is_active && <small>Inactive historical line</small>}
                    {!line && !canCreateLine && <small>Inactive assignment · new line unavailable</small>}
                    {errors.general && <small className="cost-control-field-error">{errors.general}</small>}
                  </td>
                  <td className="budget-money-cell budget-input-cell">
                    {rowEditable ? (
                      <>
                        <input
                          type="text"
                          inputMode="decimal"
                          aria-label={`Original budget for ${code?.code || id}`}
                          aria-invalid={Boolean(errors.original_amount)}
                          aria-describedby={errors.original_amount ? `budget-${id}-original-error` : undefined}
                          value={row.original_amount}
                          onChange={(event) => changeDraft(id, "original_amount", event.target.value)}
                          disabled={saving}
                        />
                        {errors.original_amount && <small className="cost-control-field-error" id={`budget-${id}-original-error`}>{errors.original_amount}</small>}
                      </>
                    ) : formatCurrencyDecimal(metrics.original_budget ?? line?.original_amount ?? "0.00", budget.currency)}
                  </td>
                  {MONEY_COLUMNS.map(([metric]) => (
                    <td className="budget-money-cell" key={metric}>{formatCurrencyDecimal(metrics[metric], budget.currency)}</td>
                  ))}
                  <td className="budget-money-cell budget-input-cell">
                    {rowEditable ? (
                      <>
                        <input
                          type="text"
                          inputMode="decimal"
                          aria-label={`Forecast to complete for ${code?.code || id}`}
                          aria-invalid={Boolean(errors.forecast_to_complete)}
                          aria-describedby={errors.forecast_to_complete ? `budget-${id}-forecast-error` : undefined}
                          placeholder="Backend fallback"
                          value={row.forecast_to_complete}
                          onChange={(event) => changeDraft(id, "forecast_to_complete", event.target.value)}
                          disabled={saving}
                        />
                        {errors.forecast_to_complete && <small className="cost-control-field-error" id={`budget-${id}-forecast-error`}>{errors.forecast_to_complete}</small>}
                      </>
                    ) : (
                      <>
                        {formatCurrencyDecimal(metrics.effective_forecast_to_complete, budget.currency)}
                        {budget.status === "active" && canUpdateForecast && line?.is_active && (
                          <button className="cc-link-button" type="button" onClick={() => openForecast(assignment, line, code)}>Update forecast</button>
                        )}
                      </>
                    )}
                  </td>
                  <td className="budget-money-cell">{formatCurrencyDecimal(metrics.projected_final_cost, budget.currency)}</td>
                  <td className="budget-money-cell"><VarianceValue value={metrics.variance_to_budget} currency={budget.currency} /></td>
                  <td className="budget-money-cell">{formatCurrencyDecimal(metrics.uncommitted_balance, budget.currency)}</td>
                  <td className="budget-money-cell">{formatPercentDecimal(metrics.percent_paid)}</td>
                  <td className="budget-notes-cell">
                    {rowEditable ? (
                      <>
                        <textarea
                          aria-label={`Notes for ${code?.code || id}`}
                          aria-invalid={Boolean(errors.notes)}
                          aria-describedby={errors.notes ? `budget-${id}-notes-error` : undefined}
                          value={row.notes}
                          onChange={(event) => changeDraft(id, "notes", event.target.value)}
                          disabled={saving}
                        />
                        {errors.notes && <small className="cost-control-field-error" id={`budget-${id}-notes-error`}>{errors.notes}</small>}
                      </>
                    ) : (line?.notes || "—")}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <BudgetReasonDialog
        open={Boolean(forecast)}
        title="Update forecast"
        description={<>Record the revised forecast for <strong>{forecast?.code}</strong>. The reason is stored in the budget audit trail.</>}
        confirmLabel="Update forecast"
        reasonLabel="Forecast reason"
        reason={forecast?.reason || ""}
        onReasonChange={(reason) => setForecast((current) => current && ({ ...current, reason, reasonError: "", error: "" }))}
        amount={forecast?.amount}
        onAmountChange={(amount) => setForecast((current) => current && ({ ...current, amount, amountError: "", error: "" }))}
        amountError={forecast?.amountError}
        useFallback={Boolean(forecast?.useFallback)}
        onUseFallbackChange={(useFallback) => setForecast((current) => current && ({ ...current, useFallback, amountError: "", error: "" }))}
        reasonError={forecast?.reasonError}
        error={forecast?.error}
        busy={forecastBusy}
        onConfirm={submitForecast}
        onCancel={() => !forecastBusy && setForecast(null)}
      />
    </section>
  );
}
