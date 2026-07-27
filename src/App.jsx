import { useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  Building2,
  Check,
  ChevronRight,
  FileText,
  Gauge,
  Handshake,
  HardHat,
  Home,
  Landmark,
  Loader2,
  MapPin,
  RefreshCcw,
  ShieldCheck,
  Sparkles,
  Store,
  TrendingUp,
  Wand2,
} from "lucide-react";

const C = {
  pine: "#14312A",
  pine2: "#1C4034",
  pine3: "#0F2620",
  bone: "#F4EFE4",
  card: "#FBF8F1",
  brass: "#B0894E",
  brassLt: "#CBA76A",
  ink: "#23211C",
  taupe: "#7C7A6E",
  sage: "#5B7A5E",
  clay: "#B0553E",
  line: "#DED7C6",
};

const STAGES = [
  {
    key: "find",
    label: "Find Land",
    sub: "Sourcing",
    Icon: MapPin,
    entity: "SmithLink Development",
    assistant: "Land Acquisition Analyst",
  },
  {
    key: "analyze",
    label: "Analyze with AI",
    sub: "Feasibility",
    Icon: Sparkles,
    entity: "BuildSight AI",
    assistant: "Zoning Specialist",
  },
  {
    key: "acquire",
    label: "Acquire Land",
    sub: "Close",
    Icon: Handshake,
    entity: "SmithLink Development",
    assistant: "Compliance Officer",
  },
  {
    key: "finance",
    label: "Finance Project",
    sub: "Capital stack",
    Icon: Landmark,
    entity: "SmithLink Capital",
    assistant: "Investor Relations Manager",
  },
  {
    key: "infra",
    label: "Develop Infrastructure",
    sub: "Site work",
    Icon: HardHat,
    entity: "SmithLink Development",
    assistant: "Civil Engineering Assistant",
  },
  {
    key: "build",
    label: "Build Homes",
    sub: "Vertical",
    Icon: Home,
    entity: "Cannon Mills Homes",
    assistant: "Construction Superintendent",
  },
  {
    key: "sell",
    label: "Sell or Rent",
    sub: "Disposition",
    Icon: Store,
    entity: "SmithLink Development",
    assistant: "Marketing Manager",
  },
  {
    key: "manage",
    label: "Manage Assets",
    sub: "Operations",
    Icon: Gauge,
    entity: "SmithLink Property Mgmt",
    assistant: "Property Manager",
  },
  {
    key: "reinvest",
    label: "Reinvest Profits",
    sub: "Compound",
    Icon: RefreshCcw,
    entity: "SmithLink Holdings",
    assistant: "Executive Assistant",
  },
];

const PRESETS = [
  {
    name: "Watson St. Assemblage",
    market: "Rock Hill, SC",
    acres: 2.4,
    price: 310000,
    units: 14,
    product: "Build-to-Rent Townhomes",
    rent: 1875,
    arv: 289000,
    infra: 420000,
    note: "Two contiguous parcels, sewer at street.",
  },
  {
    name: "Saunders St. Infill",
    market: "Chester, SC",
    acres: 0.8,
    price: 78000,
    units: 4,
    product: "For-Sale Cottages",
    rent: 1550,
    arv: 245000,
    infra: 140000,
    note: "New construction, corner lot, R-2.",
  },
  {
    name: "America St. Subdivision",
    market: "Rock Hill, SC",
    acres: 5.1,
    price: 540000,
    units: 26,
    product: "Build-to-Rent Community",
    rent: 1950,
    arv: 305000,
    infra: 980000,
    note: "Requires minor subdivision and variance.",
  },
];

const EMPTY_CUSTOM_DEAL = {
  name: "New parcel",
  market: "Rock Hill, SC",
  acres: 1.5,
  price: 200000,
  units: 8,
  product: "Build-to-Rent Townhomes",
  rent: 1800,
  arv: 275000,
  infra: 300000,
  note: "Initial desktop review.",
};

const finiteNumber = (value, fallback = 0) => {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
};

const money = (number) => {
  if (
    number === null ||
    number === undefined ||
    !Number.isFinite(Number(number))
  ) {
    return "—";
  }
  if (Math.abs(number) >= 1_000_000) {
    return `${number < 0 ? "-" : ""}$${(Math.abs(number) / 1_000_000).toFixed(2)}M`;
  }
  return `${number < 0 ? "-" : ""}$${Math.round(Math.abs(number)).toLocaleString()}`;
};

const pct = (number) =>
  Number.isFinite(Number(number)) ? `${(number * 100).toFixed(1)}%` : "—";

function proforma(deal) {
  const hard = deal.units * deal.costPerUnit;
  const soft = 0.15 * (hard + deal.infra);
  const totalCost = deal.price + hard + deal.infra + soft;

  const capRate = 0.065;
  const rate = 0.0725;
  const ltv = 0.65;
  const annualRent = deal.units * deal.rent * 12;
  const opEx = annualRent * 0.35;
  const noi = annualRent - opEx;
  const stabilizedValue = noi / capRate;
  const sellRevenue = deal.units * deal.arv;
  const exitValue = deal.strategy === "rent" ? stabilizedValue : sellRevenue;
  const profit = exitValue - totalCost;
  const margin = exitValue ? profit / exitValue : 0;
  const roi = totalCost ? profit / totalCost : 0;

  const loan = stabilizedValue * ltv;
  const monthlyRate = rate / 12;
  const payments = 360;
  const debtService =
    loan *
    (monthlyRate / (1 - Math.pow(1 + monthlyRate, -payments))) *
    12;
  const dscr = debtService ? noi / debtService : 0;

  return {
    hard,
    soft,
    totalCost,
    annualRent,
    noi,
    stabilizedValue,
    sellRevenue,
    exitValue,
    profit,
    margin,
    roi,
    dscr,
    loan,
    equity: totalCost * 0.3,
    senior: totalCost * 0.6,
    oz: totalCost * 0.1,
  };
}

function createMockAnalysis(deal) {
  const density = deal.units / deal.acres;
  const isRockHill = deal.market.toLowerCase().includes("rock hill");
  const needsCare = density > 8 || deal.note.toLowerCase().includes("variance");

  return {
    verdict: needsCare ? "Proceed with caution" : "Proceed",
    confidence: needsCare ? 78 : 86,
    headline: needsCare
      ? `${deal.name} has a workable path, but density and entitlement assumptions should be confirmed before pricing the land as fully approved.`
      : `${deal.name} appears aligned with the proposed product and merits controlled predevelopment diligence.`,
    zoning: isRockHill
      ? `Rock Hill staff should confirm the base district, frontage, parking, and whether the parcel qualifies for administrative subdivision review. Schedule a pre-application meeting before the due-diligence clock starts and verify utility capacity in writing.`
      : `Confirm Chester's current zoning map, dimensional standards, and any design review that applies to this infill site. The concept appears plausible, but the city should validate setbacks, access, and utility service before closing.`,
    yield: `The target of ${deal.units} units equals ${density.toFixed(1)} units per gross acre. Allowing for access, stormwater, open space, and utility easements, underwrite a planning range of ${Math.max(1, Math.floor(deal.units * 0.85))}–${deal.units} units until a civil test fit is complete.`,
    market:
      deal.strategy === "rent"
        ? `The ${deal.market} submarket supports demand for attainable new rental product, but the ${money(deal.rent)} target should be tested against current concessions and competing deliveries. Phase lease-up assumptions and obtain fresh property-manager comps before financing.`
        : `New, attainable for-sale housing should have a buyer pool in ${deal.market}. Validate the ${money(deal.arv)} target with three recent closed new-construction comparables and include an absorption cushion in the schedule.`,
    risks: [
      {
        risk: "Entitlement path is not yet documented",
        mitigation:
          "Obtain a written zoning verification and complete a staff pre-application meeting during due diligence.",
      },
      {
        risk: "Civil constraints could reduce the unit yield",
        mitigation:
          "Commission boundary, topographic, utility, and concept-plan work before the inspection period expires.",
      },
      {
        risk:
          deal.strategy === "rent"
            ? "Achieved rent or lease-up may trail underwriting"
            : "Sale prices or absorption may soften",
        mitigation:
          deal.strategy === "rent"
            ? "Refresh rent comps, survey concessions, and stress-test a six-month slower stabilization."
            : "Refresh closed-sale comps and carry additional interest and marketing reserve.",
      },
    ],
    next: `Request a pre-application meeting and order a civil yield study while negotiating a due-diligence contingency of at least 60 days.`,
  };
}

export default function App() {
  const [stage, setStage] = useState(0);
  const [reached, setReached] = useState(0);
  const [cycle, setCycle] = useState(1);
  const [deal, setDeal] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const mainRef = useRef(null);

  const pf = useMemo(() => (deal ? proforma(deal) : null), [deal]);
  const active = STAGES[stage];

  const scrollToTop = () => {
    if (mainRef.current) {
      mainRef.current.scrollTop = 0;
    }
  };

  const goTo = (index) => {
    if (index <= reached) {
      setStage(index);
      scrollToTop();
    }
  };

  const advance = () => {
    const next = Math.min(stage + 1, STAGES.length - 1);
    setReached((current) => Math.max(current, next));
    setStage(next);
    scrollToTop();
  };

  const startDeal = (source) => {
    const product = String(source.product || "Build-to-Rent Townhomes");
    const rentStrategy = product.includes("Rent");
    setDeal({
      ...source,
      name: String(source.name || "").trim() || "Unnamed parcel",
      market: String(source.market || "").trim() || "Unknown market",
      product,
      note: String(source.note || ""),
      acres: Math.max(0.1, finiteNumber(source.acres, 0.1)),
      price: Math.max(0, finiteNumber(source.price)),
      units: Math.max(1, Math.round(finiteNumber(source.units, 1))),
      rent: Math.max(0, finiteNumber(source.rent)),
      arv: Math.max(0, finiteNumber(source.arv)),
      infra: Math.max(0, finiteNumber(source.infra)),
      costPerUnit: rentStrategy ? 168000 : 152000,
      strategy: rentStrategy ? "rent" : "sell",
    });
    setAnalysis(null);
    setError(null);
    setReached(1);
    setStage(1);
    scrollToTop();
  };

  const reinvest = () => {
    setCycle((current) => current + 1);
    setDeal(null);
    setAnalysis(null);
    setError(null);
    setReached(0);
    setStage(0);
    scrollToTop();
  };

  const runAnalysis = async () => {
    if (!deal) return;

    setLoading(true);
    setError(null);
    setAnalysis(null);

    try {
      await new Promise((resolve) => window.setTimeout(resolve, 900));
      setAnalysis(createMockAnalysis(deal));
      setReached((current) => Math.max(current, 2));
    } catch {
      setError("The demo analysis could not be completed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-shell ui">
      <aside className="sidebar" aria-label="BuildSight workflow">
        <div className="brand">
          <span className="brand-mark">
            <Building2 size={19} strokeWidth={2.2} />
          </span>
          <div>
            <div className="brand-name">BuildSight AI</div>
            <div className="brand-subtitle">SMITHLINK HOLDINGS OS</div>
          </div>
        </div>

        <div className="pipeline-label mono">CORE BUSINESS ENGINE</div>

        <nav className="stage-nav bs-scroll" aria-label="Project stages">
          {STAGES.map((item, index) => {
            const done = index < reached && index !== stage;
            const isActive = index === stage;
            const locked = index > reached;
            const StageIcon = item.Icon;

            return (
              <div key={item.key}>
                <button
                  className={`stage-button ${isActive ? "active" : ""} ${locked ? "locked" : ""}`}
                  type="button"
                  disabled={locked}
                  onClick={() => goTo(index)}
                  aria-current={isActive ? "step" : undefined}
                  aria-label={`${index + 1}. ${item.label}${locked ? ", locked" : ""}`}
                >
                  <span
                    className={`stage-icon ${isActive ? "active" : ""} ${done ? "done" : ""}`}
                  >
                    {done ? (
                      <Check size={15} strokeWidth={3} />
                    ) : (
                      <StageIcon size={15} strokeWidth={2.2} />
                    )}
                  </span>
                  <span>
                    <span className="stage-number mono">
                      {String(index + 1).padStart(2, "0")} ·{" "}
                      {item.sub.toUpperCase()}
                    </span>
                    <span className="stage-name">{item.label}</span>
                  </span>
                </button>
                {index < STAGES.length - 1 && (
                  <div
                    className={`stage-connector ${index < reached ? "reached" : ""} ${index === stage ? "pulsing" : ""}`}
                  />
                )}
              </div>
            );
          })}
          <div className="loop-indicator mono">
            <RefreshCcw size={12} />
            REINVEST → ACQUIRE MORE LAND
          </div>
        </nav>

        <div className="cycle">
          <span className="cycle-label mono">FLYWHEEL TURN</span>
          <span className="cycle-number disp">
            {String(cycle).padStart(2, "0")}
          </span>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div>
            <div className="topbar-eyebrow mono">
              {active.entity.toUpperCase()}
            </div>
            <div className="topbar-title">{active.label}</div>
          </div>
          {deal && (
            <div className="deal-chip" aria-label="Active deal">
              <div className="deal-chip-name">{deal.name}</div>
              <div className="deal-chip-detail">
                {deal.market} · {deal.acres} ac · {deal.units} units
              </div>
            </div>
          )}
        </header>

        <div className="workspace-body">
          <main ref={mainRef} className="stage-canvas bs-scroll">
            <Stage
              stageKey={active.key}
              deal={deal}
              setDeal={setDeal}
              pf={pf}
              analysis={analysis}
              loading={loading}
              error={error}
              runAnalysis={runAnalysis}
              startDeal={startDeal}
              advance={advance}
              reinvest={reinvest}
              cycle={cycle}
            />
          </main>

          <RightRail active={active} deal={deal} pf={pf} />
        </div>
      </div>
    </div>
  );
}

function RightRail({ active, deal, pf }) {
  return (
    <aside className="right-rail bs-scroll" aria-label="Project summary">
      <div className="rail-label mono">ACTIVE AI ASSISTANT</div>
      <div className="assistant-card">
        <div className="assistant-card-row">
          <span className="assistant-icon">
            <Wand2 size={16} />
          </span>
          <div>
            <div className="assistant-title">{active.assistant}</div>
            <div className="assistant-status mono">
              ON TASK · {active.sub.toUpperCase()}
            </div>
          </div>
        </div>
      </div>

      <div className="rail-label mono" style={{ marginTop: 22 }}>
        LIVE PRO FORMA
      </div>
      {pf ? (
        <div className="metrics">
          <Metric label="Total project cost" value={money(pf.totalCost)} />
          <Metric
            label={
              deal.strategy === "rent" ? "Stabilized value" : "Gross sell-out"
            }
            value={money(pf.exitValue)}
          />
          <Metric
            label="Projected profit"
            value={money(pf.profit)}
            accent={pf.profit >= 0 ? C.sage : C.clay}
          />
          <Metric label="Margin on value" value={pct(pf.margin)} />
          <Metric
            label="Return on cost"
            value={pct(pf.roi)}
            accent={C.brass}
          />
          {deal.strategy === "rent" && (
            <Metric
              label="Stabilized DSCR"
              value={`${pf.dscr.toFixed(2)}×`}
              accent={pf.dscr >= 1.25 ? C.sage : C.clay}
            />
          )}
        </div>
      ) : (
        <div className="empty-rail mono">
          Select or enter a parcel to begin. Numbers populate here and flow
          through every stage.
        </div>
      )}

      <div className="rail-note mono">
        Every completed project feeds performance data back into BuildSight AI,
        improving the next recommendation.
      </div>
    </aside>
  );
}

function Metric({ label, value, accent }) {
  return (
    <div className="metric">
      <span className="metric-label">{label}</span>
      <span className="metric-value mono" style={{ color: accent || C.ink }}>
        {value}
      </span>
    </div>
  );
}

function AdvanceButton({ onClick, children }) {
  return (
    <button className="advance-button" type="button" onClick={onClick}>
      {children}
      <ChevronRight size={16} />
    </button>
  );
}

function Card({ title, eyebrow, children, className = "", style }) {
  return (
    <section className={`card rise ${className}`} style={style}>
      {eyebrow && <div className="card-eyebrow">{eyebrow}</div>}
      {title && <h3 className="card-title">{title}</h3>}
      {children}
    </section>
  );
}

function Field({
  label,
  value,
  onChange,
  prefix,
  suffix,
  options,
  type = "text",
  min,
  step,
}) {
  const inputId = `field-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;

  const accessibleLabel = `${label}${prefix ? ` ${prefix}` : ""}${suffix ? ` ${suffix}` : ""}`;

  return (
    <label htmlFor={inputId}>
      <span className="field-label">{label.toUpperCase()}</span>
      <span className="field-control">
        {prefix && <span className="field-affix">{prefix}</span>}
        {options ? (
          <select
            id={inputId}
            aria-label={accessibleLabel}
            value={value}
            onChange={(event) => onChange(event.target.value)}
          >
            {options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        ) : (
          <input
            id={inputId}
            type={type}
            min={min}
            step={step}
            aria-label={accessibleLabel}
            value={value}
            onChange={(event) => onChange(event.target.value)}
          />
        )}
        {suffix && <span className="field-affix">{suffix}</span>}
      </span>
    </label>
  );
}

function Stage(props) {
  switch (props.stageKey) {
    case "find":
      return <FindLand {...props} />;
    case "analyze":
      return <Analyze {...props} />;
    case "acquire":
      return <Acquire {...props} />;
    case "finance":
      return <Finance {...props} />;
    case "infra":
      return <Infrastructure {...props} />;
    case "build":
      return <Build {...props} />;
    case "sell":
      return <SellOrRent {...props} />;
    case "manage":
      return <Manage {...props} />;
    case "reinvest":
      return <Reinvest {...props} />;
    default:
      return null;
  }
}

function FindLand({ startDeal }) {
  const [custom, setCustom] = useState(EMPTY_CUSTOM_DEAL);
  const updateCustom = (key) => (value) => {
    setCustom((current) => ({ ...current, [key]: value }));
  };

  return (
    <div className="stage-page">
      <p className="stage-intro">
        SmithLink Development sources and entitles land. Pick a live opportunity
        from the pipeline to run it end-to-end, or enter your own parcel.
        BuildSight AI carries the deal through all nine stages.
      </p>

      <div className="section-label">SOURCED OPPORTUNITIES</div>
      <div className="preset-grid">
        {PRESETS.map((preset) => (
          <button
            className="preset-card rise"
            type="button"
            key={preset.name}
            onClick={() => startDeal(preset)}
          >
            <span className="preset-name">{preset.name}</span>
            <span className="preset-detail">
              {preset.market} · {preset.acres} ac · {preset.product}
            </span>
            <span className="preset-note">{preset.note}</span>
            <span className="preset-footer">
              <span>
                <span className="preset-price disp">
                  {money(preset.price)}
                </span>
                <span className="preset-units mono">
                  {preset.units} UNITS
                </span>
              </span>
              <span className="inline-action">
                Run deal <ChevronRight size={14} />
              </span>
            </span>
          </button>
        ))}
      </div>

      <Card eyebrow="CUSTOM OPPORTUNITY" title="Enter another parcel">
        <div className="form-grid">
          <Field
            label="Parcel name"
            value={custom.name}
            onChange={updateCustom("name")}
          />
          <Field
            label="Market"
            value={custom.market}
            onChange={updateCustom("market")}
          />
          <Field
            label="Site size"
            type="number"
            min="0.1"
            step="0.1"
            value={custom.acres}
            onChange={updateCustom("acres")}
            suffix="ac"
          />
          <Field
            label="Asking price"
            type="number"
            min="0"
            step="1000"
            value={custom.price}
            onChange={updateCustom("price")}
            prefix="$"
          />
          <Field
            label="Target units"
            type="number"
            min="1"
            step="1"
            value={custom.units}
            onChange={updateCustom("units")}
          />
          <Field
            label="Product"
            value={custom.product}
            onChange={updateCustom("product")}
            options={[
              {
                value: "Build-to-Rent Townhomes",
                label: "Build-to-Rent Townhomes",
              },
              {
                value: "Build-to-Rent Community",
                label: "Build-to-Rent Community",
              },
              { value: "For-Sale Cottages", label: "For-Sale Cottages" },
            ]}
          />
          <Field
            label="Monthly rent"
            type="number"
            min="0"
            step="25"
            value={custom.rent}
            onChange={updateCustom("rent")}
            prefix="$"
          />
          <Field
            label="Finished value per unit"
            type="number"
            min="0"
            step="1000"
            value={custom.arv}
            onChange={updateCustom("arv")}
            prefix="$"
          />
          <Field
            label="Infrastructure budget"
            type="number"
            min="0"
            step="1000"
            value={custom.infra}
            onChange={updateCustom("infra")}
            prefix="$"
          />
          <Field
            label="Parcel note"
            value={custom.note}
            onChange={updateCustom("note")}
          />
        </div>
        <button
          className="primary-button"
          style={{ marginTop: 18 }}
          type="button"
          onClick={() => startDeal(custom)}
        >
          Analyze this parcel
          <ChevronRight size={16} />
        </button>
      </Card>

      <p className="rail-note" style={{ maxWidth: 610 }}>
        These opportunities reflect the active South Carolina pipeline shown in
        the recovered source. In production, the Land Acquisition Analyst could
        surface off-market parcels from approved GIS, tax, and comparable-sale
        data sources.
      </p>
    </div>
  );
}

function Analyze({
  deal,
  analysis,
  loading,
  error,
  runAnalysis,
  advance,
}) {
  if (!deal) {
    return <Empty message="Choose a parcel before running feasibility." />;
  }

  const verdictColor = (verdict) => {
    if (verdict === "Proceed") return C.sage;
    if (verdict === "Pass") return C.clay;
    return C.brassLt;
  };

  return (
    <div className="stage-page">
      <p className="stage-intro">
        BuildSight AI reads zoning posture, developable yield, market support,
        and risk—a feasibility study in seconds instead of weeks.
      </p>

      {!analysis && !loading && (
        <>
          <button
            className="primary-button rise"
            type="button"
            onClick={runAnalysis}
          >
            <Sparkles size={17} />
            Generate feasibility study
          </button>
          <div className="mock-note">
            <ShieldCheck size={14} />
            Local demo response · no API key or external request
          </div>
        </>
      )}

      {loading && (
        <div className="loading-panel rise" role="status" aria-live="polite">
          <Loader2 className="spinner" size={22} />
          <span>Zoning Specialist analyzing {deal.name}…</span>
        </div>
      )}

      {error && (
        <div className="error-panel rise" role="alert">
          {error}
          <button className="retry-button" type="button" onClick={runAnalysis}>
            Retry
          </button>
        </div>
      )}

      {analysis && (
        <div className="analysis-results">
          <section className="verdict-card rise">
            <div className="verdict-header">
              <div>
                <div className="verdict-label mono">BUILDSIGHT VERDICT</div>
                <div
                  className="verdict-title disp"
                  style={{ color: verdictColor(analysis.verdict) }}
                >
                  {analysis.verdict}
                </div>
              </div>
              <div>
                <div className="confidence disp">
                  {analysis.confidence}
                  <span>%</span>
                </div>
                <div className="confidence-label mono">CONFIDENCE</div>
              </div>
            </div>
            <p className="verdict-headline">{analysis.headline}</p>
          </section>

          <div className="read-grid">
            <ReadCard
              icon={<ShieldCheck size={15} />}
              title="Zoning & entitlement"
              body={analysis.zoning}
            />
            <ReadCard
              icon={<Building2 size={15} />}
              title="Developable yield"
              body={analysis.yield}
            />
          </div>

          <ReadCard
            icon={<TrendingUp size={15} />}
            title="Market read"
            body={analysis.market}
          />

          <Card
            eyebrow="RISK REGISTER"
            title="Key risks & mitigations"
            style={{ padding: "18px 20px" }}
          >
            <div className="risk-list">
              {(analysis.risks || []).map((item) => (
                <div className="risk-item" key={item.risk}>
                  <AlertTriangle size={15} />
                  <div>
                    <div className="risk-title">{item.risk}</div>
                    <div className="risk-mitigation">
                      Mitigation — {item.mitigation}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <div className="recommendation">
            <FileText size={16} />
            <span>
              <strong>Recommended next action —</strong> {analysis.next}
            </span>
          </div>

          <AdvanceButton onClick={advance}>
            Package for acquisition
          </AdvanceButton>
        </div>
      )}
    </div>
  );
}

function ReadCard({ icon, title, body }) {
  return (
    <section className="read-card rise">
      <div className="read-card-header mono">
        {icon}
        {title.toUpperCase()}
      </div>
      <p className="read-card-body">{body}</p>
    </section>
  );
}

function Acquire({ deal, pf, advance }) {
  if (!deal || !pf) {
    return <Empty message="Choose and analyze a parcel first." />;
  }

  const offer = Math.round(deal.price * 0.93);
  const earnestMoney = Math.round(offer * 0.02);

  return (
    <div className="stage-page" style={{ maxWidth: 720 }}>
      <p className="stage-intro">
        With a favorable read, Development assembles the acquisition
        package—the investor-ready output that moves a parcel from sourced to
        under control.
      </p>

      <Card
        eyebrow="LETTER OF INTENT · DRAFT"
        title={deal.name}
        style={{ marginTop: 8 }}
      >
        <Row
          label="Recommended offer"
          value={money(offer)}
          note="7% below ask, subject to seller response"
        />
        <Row label="Earnest money deposit" value={money(earnestMoney)} />
        <Row label="Due diligence" value="60 days" />
        <Row label="Closing period" value="30 days after diligence" />
        <Row
          label="Basis per target unit"
          value={money(offer / deal.units)}
          last
        />
      </Card>

      <div className="mini-grid">
        <Mini
          label="All-in basis / unit"
          value={money(pf.totalCost / deal.units)}
        />
        <Mini
          label="Land as % of cost"
          value={pct(deal.price / pf.totalCost)}
        />
        <Mini label="Target units" value={deal.units.toLocaleString()} />
      </div>

      <AdvanceButton onClick={advance}>
        Route to SmithLink Capital
      </AdvanceButton>
    </div>
  );
}

function Finance({ deal, setDeal, pf, advance }) {
  if (!deal || !pf) {
    return <Empty message="Choose a parcel before building the capital stack." />;
  }

  const updateNumber = (key) => (value) => {
    setDeal({ ...deal, [key]: Math.max(0, finiteNumber(value)) });
  };
  const stack = [
    {
      label: "LP / owner equity (30%)",
      amount: pf.equity,
      color: C.brass,
      width: "30%",
    },
    {
      label: "Senior construction debt (60%)",
      amount: pf.senior,
      color: C.pine,
      width: "60%",
    },
    {
      label: "Opportunity Zone / gap (10%)",
      amount: pf.oz,
      color: C.sage,
      width: "10%",
    },
  ];

  return (
    <div className="stage-page">
      <p className="stage-intro">
        SmithLink Capital assembles the financing package straight from project
        data. Adjust the drivers—the full pro forma, DSCR, and stack recompute
        immediately.
      </p>

      <Card eyebrow="UNDERWRITING DRIVERS" title="Tune the project">
        <div className="form-grid">
          <Field
            label="Exit strategy"
            value={deal.strategy}
            onChange={(value) => setDeal({ ...deal, strategy: value })}
            options={[
              { value: "rent", label: "Hold & rent (BTR)" },
              { value: "sell", label: "Sell (for-sale)" },
            ]}
          />
          <Field
            label="Hard cost per unit"
            type="number"
            min="0"
            step="1000"
            value={deal.costPerUnit}
            onChange={updateNumber("costPerUnit")}
            prefix="$"
          />
          <Field
            label="Infrastructure"
            type="number"
            min="0"
            step="1000"
            value={deal.infra}
            onChange={updateNumber("infra")}
            prefix="$"
          />
          {deal.strategy === "rent" ? (
            <Field
              label="Monthly rent per unit"
              type="number"
              min="0"
              step="25"
              value={deal.rent}
              onChange={updateNumber("rent")}
              prefix="$"
            />
          ) : (
            <Field
              label="Sale price per unit"
              type="number"
              min="0"
              step="1000"
              value={deal.arv}
              onChange={updateNumber("arv")}
              prefix="$"
            />
          )}
        </div>
      </Card>

      <div className="mini-grid">
        <Mini label="Total project cost" value={money(pf.totalCost)} />
        <Mini
          label={deal.strategy === "rent" ? "Stabilized value" : "Sell-out"}
          value={money(pf.exitValue)}
        />
        <Mini
          label={deal.strategy === "rent" ? "DSCR" : "Profit margin"}
          value={
            deal.strategy === "rent" ? pf.dscr.toFixed(2) : pct(pf.margin)
          }
          accent={
            deal.strategy === "rent"
              ? pf.dscr >= 1.25
                ? C.sage
                : C.clay
              : pf.margin >= 0
                ? C.sage
                : C.clay
          }
        />
      </div>

      <Card
        eyebrow="CAPITAL STACK"
        title={money(pf.totalCost)}
        style={{ marginTop: 14 }}
      >
        <div
          className="stack-bar"
          aria-label="30 percent equity, 60 percent debt, 10 percent gap capital"
        >
          {stack.map((item) => (
            <span
              className="stack-segment"
              key={item.label}
              style={{ width: item.width, background: item.color }}
            />
          ))}
        </div>
        <div className="stack-list">
          {stack.map((item) => (
            <div className="stack-item" key={item.label}>
              <span className="stack-key">
                <span
                  className="stack-dot"
                  style={{ background: item.color }}
                />
                {item.label}
              </span>
              <strong className="mono">{money(item.amount)}</strong>
            </div>
          ))}
        </div>
      </Card>

      <AdvanceButton onClick={advance}>Fund & break ground</AdvanceButton>
    </div>
  );
}

function Infrastructure({ deal, advance }) {
  if (!deal) {
    return <Empty message="Choose a parcel before planning site work." />;
  }

  const scope = [
    ["Survey & staking", "Complete"],
    ["Grading & earthwork", "In progress"],
    ["Storm & sanitary sewer", "In progress"],
    ["Water & utility taps", "Scheduled"],
    ["Road base & curb", "Scheduled"],
    ["Erosion control / NPDES", "Permitted"],
  ];
  const statusColor = (status) => {
    if (status === "Complete") return C.sage;
    if (status === "In progress") return C.brass;
    if (status === "Permitted") return C.pine;
    return C.taupe;
  };

  return (
    <div className="stage-page" style={{ maxWidth: 720 }}>
      <p className="stage-intro">
        The Civil Engineering Assistant coordinates horizontal
        development—turning raw acreage into buildable, served lots before
        Cannon Mills goes vertical.
      </p>

      <Card
        eyebrow="SITE WORK · HORIZONTAL"
        title={`${deal.acres} acres → ${deal.units} lots`}
        style={{ marginTop: 8 }}
      >
        <div className="scope-list">
          {scope.map(([task, status]) => (
            <div className="scope-item" key={task}>
              <span className="scope-task">
                <span
                  className="status-dot"
                  style={{ background: statusColor(status) }}
                />
                {task}
              </span>
              <span className="status-label mono">
                {status.toUpperCase()}
              </span>
            </div>
          ))}
        </div>
      </Card>

      <div className="mini-grid">
        <Mini
          label="Infrastructure budget"
          value={money(deal.infra)}
        />
        <Mini
          label="Cost per lot"
          value={money(deal.infra / deal.units)}
        />
        <Mini label="Target lots" value={deal.units.toLocaleString()} />
      </div>

      <AdvanceButton onClick={advance}>
        Release lots to Cannon Mills
      </AdvanceButton>
    </div>
  );
}

function Build({ deal, pf, advance }) {
  if (!deal || !pf) {
    return <Empty message="Choose a parcel before planning construction." />;
  }

  const phases = [
    ["Foundations", "Weeks 1–3"],
    ["Framing & dry-in", "Weeks 3–8"],
    ["MEP rough", "Weeks 6–10"],
    ["Finishes", "Weeks 10–16"],
    ["CO & punch", "Weeks 16–18"],
  ];

  return (
    <div className="stage-page" style={{ maxWidth: 720 }}>
      <p className="stage-intro">
        Cannon Mills Homes builds standardized, repeatable product. The
        Construction Superintendent and Cost Estimator drive schedule and
        takeoffs to shorten build time without sacrificing quality.
      </p>

      <Card
        eyebrow="VERTICAL CONSTRUCTION"
        title={`${deal.units} ${deal.product}`}
      >
        <div className="timeline">
          {phases.map(([phase, weeks], index) => (
            <div className="timeline-item" key={phase}>
              <span className="timeline-number mono">
                {String(index + 1).padStart(2, "0")}
              </span>
              <span className="timeline-phase">{phase}</span>
              <span className="timeline-week mono">{weeks}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="mini-grid">
        <Mini label="Hard cost" value={money(pf.hard)} />
        <Mini label="Hard cost / unit" value={money(deal.costPerUnit)} />
        <Mini label="Build duration" value="18 weeks" />
      </div>

      <AdvanceButton onClick={advance}>
        Deliver units to market
      </AdvanceButton>
    </div>
  );
}

function SellOrRent({ deal, pf, advance }) {
  if (!deal || !pf) {
    return <Empty message="Choose a parcel before planning disposition." />;
  }

  const isRental = deal.strategy === "rent";

  return (
    <div className="stage-page" style={{ maxWidth: 720 }}>
      <p className="stage-intro">
        The Marketing Manager runs disposition—
        {isRental
          ? "lease-up of the build-to-rent community"
          : "the for-sale absorption plan"}
        .
      </p>

      <Card
        eyebrow={isRental ? "LEASE-UP" : "SELL-OUT"}
        title={
          isRental
            ? "Build-to-rent stabilization"
            : "For-sale absorption"
        }
        style={{ marginTop: 8 }}
      >
        {isRental ? (
          <>
            <Row
              label="Asking rent / unit"
              value={`${money(deal.rent)} / mo`}
            />
            <Row
              label="Gross annual rent"
              value={money(pf.annualRent)}
            />
            <Row label="Net operating income" value={money(pf.noi)} />
            <Row
              label="Stabilized value"
              value={money(pf.stabilizedValue)}
              last
            />
          </>
        ) : (
          <>
            <Row
              label="Target sale price / unit"
              value={money(deal.arv)}
            />
            <Row label="Projected sell-out" value={money(pf.sellRevenue)} />
            <Row label="Projected profit" value={money(pf.profit)} />
            <Row label="Margin on value" value={pct(pf.margin)} last />
          </>
        )}
      </Card>

      <div className="mini-grid">
        <Mini
          label={isRental ? "Target occupancy" : "Monthly absorption"}
          value={isRental ? "95%" : "2–3 units"}
        />
        <Mini
          label={isRental ? "Lease-up period" : "Sell-out period"}
          value={isRental ? "6 months" : `${Math.max(2, Math.ceil(deal.units / 2.5))} months`}
        />
        <Mini
          label={isRental ? "Stabilized DSCR" : "Return on cost"}
          value={isRental ? pf.dscr.toFixed(2) : pct(pf.roi)}
          accent={
            isRental
              ? pf.dscr >= 1.25
                ? C.sage
                : C.clay
              : pf.roi >= 0
                ? C.sage
                : C.clay
          }
        />
      </div>

      <AdvanceButton onClick={advance}>
        Transfer to Property Management
      </AdvanceButton>
    </div>
  );
}

function Manage({ deal, pf, advance }) {
  if (!deal || !pf) {
    return <Empty message="Choose a parcel before reviewing operations." />;
  }

  const isRental = deal.strategy === "rent";
  const learnings = [
    `Realized ${isRental ? "rents" : "sale prices"} in ${deal.market} tracked the AI estimate within tolerance.`,
    `Hard cost per unit calibrated to ${money(deal.costPerUnit)} for ${deal.product.toLowerCase()}.`,
    "Entitlement timeline logged to sharpen the next feasibility study.",
  ];

  return (
    <div className="stage-page" style={{ maxWidth: 760 }}>
      <p className="stage-intro">
        SmithLink Property Management runs operations and feeds real performance
        data back into BuildSight AI—closing the loop that makes the next deal
        smarter.
      </p>

      <Card eyebrow="OPERATING FEEDBACK" title="What the system learned">
        <div className="learning-list">
          {learnings.map((learning) => (
            <div className="learning-item" key={learning}>
              <Check size={16} strokeWidth={2.5} />
              <span>{learning}</span>
            </div>
          ))}
        </div>
      </Card>

      <div className="mini-grid">
        <Mini
          label={isRental ? "Annual NOI" : "Gross sell-out"}
          value={money(isRental ? pf.noi : pf.sellRevenue)}
        />
        <Mini label="Projected profit" value={money(pf.profit)} />
        <Mini label="Return on cost" value={pct(pf.roi)} />
      </div>

      <AdvanceButton onClick={advance}>
        Roll profits up to Holdings
      </AdvanceButton>
    </div>
  );
}

function Reinvest({ deal, pf, reinvest, cycle }) {
  if (!deal || !pf) {
    return <Empty message="Complete a project before reinvesting." />;
  }

  const redeploy = Math.max(0, Math.round(pf.equity + pf.profit * 0.6));

  return (
    <div className="stage-page" style={{ maxWidth: 760 }}>
      <section className="completion-card rise">
        <div className="completion-main">
          <div className="completion-eyebrow mono">
            FLYWHEEL TURN {String(cycle).padStart(2, "0")} · COMPLETE
          </div>
          <h2 className="completion-title disp">
            Profits return to SmithLink Holdings
          </h2>
          <p className="completion-copy">
            {deal.name} generated {money(pf.profit)} in projected profit. Freed
            equity plus retained earnings can redeploy into the next
            acquisition—the same engine, one turn larger.
          </p>
        </div>
        <div className="completion-stats">
          <DarkStat label="Project cost" value={money(pf.totalCost)} />
          <DarkStat label="Exit value" value={money(pf.exitValue)} />
          <DarkStat
            label="Projected profit"
            value={money(pf.profit)}
            accent={pf.profit >= 0 ? C.brassLt : "#E38A73"}
          />
        </div>
      </section>

      <section className="reinvest-panel rise">
        <div className="section-label" style={{ marginBottom: 10 }}>
          ACQUIRE MORE LAND
        </div>
        <button className="reinvest-button" type="button" onClick={reinvest}>
          <RefreshCcw size={17} />
          Deploy {money(redeploy)} into the next deal
        </button>
        <p className="reinvest-note">
          This restarts the engine at Find Land and advances the flywheel
          counter—a continuous growth cycle, not a series of disconnected
          projects.
        </p>
      </section>
    </div>
  );
}

function Empty({ message }) {
  return <div className="empty-state">{message}</div>;
}

function Row({ label, value, note, last = false }) {
  return (
    <div className={`row ${last ? "last" : ""}`}>
      <span className="row-label">
        {label}
        {note && <span className="row-note">{note}</span>}
      </span>
      <span className="row-value mono">{value}</span>
    </div>
  );
}

function Mini({ label, value, accent }) {
  return (
    <div className="mini rise">
      <div className="mini-label mono">{label.toUpperCase()}</div>
      <div className="mini-value disp" style={{ color: accent || C.ink }}>
        {value}
      </div>
    </div>
  );
}

function DarkStat({ label, value, accent }) {
  return (
    <div className="dark-stat">
      <div className="dark-stat-label mono">{label.toUpperCase()}</div>
      <div
        className="dark-stat-value disp"
        style={{ color: accent || "#F4EFE4" }}
      >
        {value}
      </div>
    </div>
  );
}
