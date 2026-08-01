import { formatCurrencyDecimal, formatPercentDecimal } from "../utils/decimal.js";

const SUMMARY_METRICS = [
  ["original_budget", "Original budget"],
  ["approved_changes", "Approved changes"],
  ["revised_budget", "Revised budget"],
  ["committed", "Committed"],
  ["incurred", "Incurred"],
  ["paid", "Paid"],
  ["retainage_held", "Retainage held"],
  ["effective_forecast_to_complete", "Forecast to complete"],
  ["projected_final_cost", "Projected final cost"],
  ["variance_to_budget", "Variance"],
  ["uncommitted_balance", "Uncommitted balance"],
  ["percent_paid", "Percent paid"],
];

const ROLLUP_METRICS = SUMMARY_METRICS.filter(
  ([key]) => key !== "percent_paid",
);

function decimalDirection(value) {
  const normalized = String(value ?? "").trim();
  if (!normalized || /^[-+]?0*(?:\.0*)?$/.test(normalized)) return 0;
  return normalized.startsWith("-") ? -1 : 1;
}

export function VarianceValue({ value, currency }) {
  const direction = decimalDirection(value);
  const label =
    direction > 0
      ? "Under budget"
      : direction < 0
        ? "Over budget"
        : "On budget";
  const className =
    direction > 0
      ? "budget-variance-under"
      : direction < 0
        ? "budget-variance-over"
        : "budget-variance-even";

  return (
    <span className={`budget-variance ${className}`}>
      <strong>{formatCurrencyDecimal(value, currency)}</strong>
      <small>{label}</small>
    </span>
  );
}

function MetricValue({ metric, value, currency }) {
  if (metric === "percent_paid") return formatPercentDecimal(value);
  if (metric === "variance_to_budget") {
    return <VarianceValue value={value} currency={currency} />;
  }
  return formatCurrencyDecimal(value, currency);
}

function RollupTable({ ariaLabel, title, description, rows, labelFor, currency }) {
  if (!rows?.length) return null;

  return (
    <section className="cost-control-panel budget-rollup" aria-labelledby={`${ariaLabel.replaceAll(" ", "-").toLowerCase()}-title`}>
      <div className="cost-control-panel-heading">
        <div>
          <p className="cost-control-eyebrow mono">ROLLUP</p>
          <h2 className="disp" id={`${ariaLabel.replaceAll(" ", "-").toLowerCase()}-title`}>{title}</h2>
          <span>{description}</span>
        </div>
      </div>
      <div className="cc-table-wrap budget-rollup-table-wrap">
        <table className="cc-table budget-rollup-table" aria-label={ariaLabel}>
          <thead>
            <tr>
              <th scope="col">{title === "Phase totals" ? "Phase" : "Division / top-level code"}</th>
              {ROLLUP_METRICS.map(([, label]) => <th scope="col" key={label}>{label}</th>)}
              <th scope="col">Percent paid</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.phase_id || row.cost_code_id}>
                <th scope="row">{labelFor(row)}</th>
                {ROLLUP_METRICS.map(([metric]) => (
                  <td className="budget-money-cell" key={metric}>
                    <MetricValue metric={metric} value={row[metric]} currency={currency} />
                  </td>
                ))}
                <td className="budget-money-cell">{formatPercentDecimal(row.percent_paid)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function BudgetSummary({ summary, currency }) {
  if (!summary?.totals) return null;
  const resolvedCurrency = summary.currency || currency;

  return (
    <>
      <section className="cost-control-panel budget-summary-panel" aria-labelledby="budget-summary-title">
        <div className="cost-control-panel-heading">
          <div>
            <p className="cost-control-eyebrow mono">PROJECT TOTAL</p>
            <h2 className="disp" id="budget-summary-title">Budget summary</h2>
            <span>Calculated by the BuildSight budget service.</span>
          </div>
        </div>
        <dl className="budget-summary-grid">
          {SUMMARY_METRICS.map(([metric, label]) => (
            <div className={metric === "variance_to_budget" ? "budget-summary-variance" : ""} key={metric}>
              <dt>{label}</dt>
              <dd>
                <MetricValue
                  metric={metric}
                  value={summary.totals[metric]}
                  currency={resolvedCurrency}
                />
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <RollupTable
        ariaLabel="Phase totals"
        title="Phase totals"
        description="Backend-calculated totals grouped by project phase."
        rows={summary.phases}
        labelFor={(row) => `${row.phase_code} · ${row.phase_name}`}
        currency={resolvedCurrency}
      />
      <RollupTable
        ariaLabel="Division totals"
        title="Division totals"
        description="Backend-calculated totals by top-level cost code; flat catalogs are supported."
        rows={summary.divisions}
        labelFor={(row) => `${row.cost_code_code} · ${row.cost_code_name}`}
        currency={resolvedCurrency}
      />
    </>
  );
}
