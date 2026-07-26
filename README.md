# test3
Test 3 source code Buildsight 
Code import React, { useState, useMemo, useRef } from "react"; import { MapPin, Sparkles, Handshake, Landmark, HardHat, Home, Store, Gauge, RefreshCcw, ArrowDown, Loader2, Check, ChevronRight, ShieldCheck, AlertTriangle, TrendingUp, Building2, Wand2, FileText } from "lucide-react";

/* ------------------------------------------------------------------ *

BuildSight AI — the operating system for SmithLink Holdings
A working demonstration of the land-to-reinvestment flywheel.
------------------------------------------------------------------ */
const C = { pine: "#14312A", // OS chrome / brand ink pine2: "#1C4034", // raised panels on chrome pine3: "#0F2620", // deepest bone: "#F4EFE4", // working surface (survey paper) card: "#FBF8F1", // raised card on bone brass: "#B0894E", // capital / premium accent brassLt: "#CBA76A", ink: "#23211C", // body text on bone taupe: "#7C7A6E", // secondary text / hairlines sage: "#5B7A5E", // positive clay: "#B0553E", // caution line: "#DED7C6", // dividers on bone };

const fontCSS = ` @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,500;9..144,600;9..144,700&family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap');

{ box-sizing: border-box; } .disp { font-family: 'Fraunces', Georgia, serif; } .ui { font-family: 'IBM Plex Sans', system-ui, sans-serif; } .mono { font-family: 'IBM Plex Mono', ui-monospace, monospace; } @keyframes flowPulse { 0%{opacity:.25} 50%{opacity:1} 100%{opacity:.25} } @keyframes riseIn { from{opacity:0; transform:translateY(8px)} to{opacity:1; transform:translateY(0)} } .rise { animation: riseIn .45s cubic-bezier(.2,.7,.3,1) both; } .bs-scroll::-webkit-scrollbar { width: 9px; height: 9px; } .bs-scroll::-webkit-scrollbar-thumb { background: #c9bfa6; border-radius: 9px; } .bs-scroll::-webkit-scrollbar-track { background: transparent; } input.bs, select.bs { font-family:'IBM Plex Mono',monospace; } input.bs:focus, select.bs:focus { outline: 2px solid ${C.brass}; outline-offset: 1px; } button:focus-visible { outline: 2px solid ${C.brass}; outline-offset: 2px; } @media (prefers-reduced-motion: reduce){ .rise{animation:none} } `;
/* ---- pipeline definition (mirrors the SmithLink core engine) ---- */ const STAGES = [ { key: "find", label: "Find Land", sub: "Sourcing", Icon: MapPin, entity: "SmithLink Development", assistant: "Land Acquisition Analyst" }, { key: "analyze", label: "Analyze with AI", sub: "Feasibility", Icon: Sparkles, entity: "BuildSight AI", assistant: "Zoning Specialist" }, { key: "acquire", label: "Acquire Land", sub: "Close", Icon: Handshake, entity: "SmithLink Development", assistant: "Compliance Officer" }, { key: "finance", label: "Finance Project", sub: "Capital stack", Icon: Landmark, entity: "SmithLink Capital", assistant: "Investor Relations Manager" }, { key: "infra", label: "Develop Infrastructure",sub: "Site work", Icon: HardHat, entity: "SmithLink Development", assistant: "Civil Engineering Assistant" }, { key: "build", label: "Build Homes", sub: "Vertical", Icon: Home, entity: "Cannon Mills Homes", assistant: "Construction Superintendent" }, { key: "sell", label: "Sell or Rent", sub: "Disposition", Icon: Store, entity: "SmithLink Development", assistant: "Marketing Manager" }, { key: "manage", label: "Manage Assets", sub: "Operations", Icon: Gauge, entity: "SmithLink Property Mgmt", assistant: "Property Manager" }, { key: "reinvest", label: "Reinvest Profits", sub: "Compound", Icon: RefreshCcw, entity: "SmithLink Holdings", assistant: "Executive Assistant" }, ];

const PRESETS = [ { name: "Watson St. Assemblage", market: "Rock Hill, SC", acres: 2.4, price: 310000, units: 14, product: "Build-to-Rent Townhomes", rent: 1875, arv: 289000, infra: 420000, note: "Two contiguous parcels, sewer at street." }, { name: "Saunders St. Infill", market: "Chester, SC", acres: 0.8, price: 78000, units: 4, product: "For-Sale Cottages", rent: 1550, arv: 245000, infra: 140000, note: "New construction, corner lot, R-2." }, { name: "America St. Subdivision",market: "Rock Hill, SC", acres: 5.1, price: 540000, units: 26, product: "Build-to-Rent Community", rent: 1950, arv: 305000, infra: 980000, note: "Requires minor subdivision + variance." }, ];

/* ------------------------------ helpers ------------------------------ */ const money = (n) => n === null || n === undefined || isNaN(n) ? "—" : n >= 1_000_000 ? "$" + (n / 1_000_000).toFixed(2) + "M" : "$" + Math.round(n).toLocaleString(); const pct = (n) => (isNaN(n) ? "—" : (n * 100).toFixed(1) + "%");

function proforma(d) { const hard = d.units * d.costPerUnit; const soft = 0.15 * (hard + d.infra); const totalCost = d.price + hard + d.infra + soft;

const capRate = 0.065, rate = 0.0725, ltv = 0.65; const annualRent = d.units * d.rent * 12; const opEx = annualRent * 0.35; const noi = annualRent - opEx; const stabilizedValue = noi / capRate;

const sellRevenue = d.units * d.arv;

const strategy = d.strategy; const exitValue = strategy === "rent" ? stabilizedValue : sellRevenue; const profit = exitValue - totalCost; const margin = profit / exitValue; const roi = profit / totalCost;

// DSCR on stabilized rental debt (mortgage constant, 30yr) const loan = stabilizedValue * ltv; const mRate = rate / 12, nPer = 360; const debtService = loan * (mRate / (1 - Math.pow(1 + mRate, -nPer))) * 12; const dscr = noi / debtService;

const equity = totalCost * 0.30, senior = totalCost * 0.60, oz = totalCost * 0.10;

return { hard, soft, totalCost, annualRent, noi, stabilizedValue, sellRevenue, exitValue, profit, margin, roi, dscr, loan, equity, senior, oz }; }

/* ============================ APP ============================ */ export default function App() { const [stage, setStage] = useState(0); const [reached, setReached] = useState(0); // furthest stage unlocked const [cycle, setCycle] = useState(1); // flywheel turn const [deal, setDeal] = useState(null); const [analysis, setAnalysis] = useState(null); const [loading, setLoading] = useState(false); const [err, setErr] = useState(null); const mainRef = useRef(null);

const pf = useMemo(() => (deal ? proforma(deal) : null), [deal]);

const goto = (i) => { if (i <= reached) { setStage(i); mainRef.current && (mainRef.current.scrollTop = 0); } }; const advance = () => { const n = Math.min(stage + 1, STAGES.length - 1); setReached((r) => Math.max(r, n)); setStage(n); mainRef.current && (mainRef.current.scrollTop = 0); };

const startDeal = (p) => { setDeal({ name: p.name, market: p.market, acres: p.acres, price: p.price, units: p.units, product: p.product, rent: p.rent, arv: p.arv, infra: p.infra, note: p.note, costPerUnit: p.product.includes("Rent") ? 168000 : 152000, strategy: p.product.includes("Rent") ? "rent" : "sell", }); setAnalysis(null); setErr(null); setReached(1); setStage(1); mainRef.current && (mainRef.current.scrollTop = 0); };

const reinvest = () => { setCycle((c) => c + 1); setDeal(null); setAnalysis(null); setErr(null); setReached(0); setStage(0); mainRef.current && (mainRef.current.scrollTop = 0); };

/* -------------------- the live AI feasibility call -------------------- */ async function runAnalysis() { if (!deal) return; setLoading(true); setErr(null); setAnalysis(null); const prompt = `You are the Zoning Specialist and Land Acquisition Analyst inside BuildSight AI, the operating system for a vertically integrated real estate developer (SmithLink Holdings). Produce a concise, realistic feasibility read on this parcel. Be specific and pragmatic; note real entitlement considerations for the stated market.

PARCEL

Name: ${deal.name}
Market: ${deal.market}
Size: ${deal.acres} acres
Asking price: $${deal.price.toLocaleString()}
Intended product: ${deal.product}
Target unit count: ${deal.units}
Notes: ${deal.note}
Respond with ONLY a valid JSON object, no markdown, no code fences, no preamble. Shape: { "verdict": "Proceed" | "Proceed with caution" | "Pass", "confidence": <integer 0-100>, "headline": "", "zoning": "<2-3 sentences on likely zoning posture & entitlement path for this market>", "yield": "<2 sentences estimating realistic developable yield vs the target unit count>", "market": "<2 sentences on demand / absorption / rent or price support>", "risks": [ {"risk":"","mitigation":""}, ... 3 items ], "next": "" }`;

try {
  const res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: "claude-sonnet-4-6",
      max_tokens: 1000,
      messages: [{ role: "user", content: prompt }],
    }),
  });
  const data = await res.json();
  const text = (data.content || []).map((b) => (b.type === "text" ? b.text : "")).join("");
  const clean = text.replace(/```json|```/g, "").trim();
  const parsed = JSON.parse(clean);
  setAnalysis(parsed);
  setReached((r) => Math.max(r, 2));
} catch (e) {
  setErr("The analysis couldn't be completed. Check the connection and run it again.");
} finally {
  setLoading(false);
}
}

const active = STAGES[stage];

return ( <div className="ui" style={{ background: C.bone, color: C.ink, minHeight: "100vh", display: "flex" }}> <style dangerouslySetInnerHTML={{ __html: fontCSS }} />

  {/* ============ LEFT CHROME: brand + pipeline ============ */}
  <aside style={{ width: 288, background: C.pine, color: "#EDE6D6", flexShrink: 0,
                  display: "flex", flexDirection: "column", position: "sticky", top: 0, height: "100vh" }}>
    <div style={{ padding: "22px 22px 18px", borderBottom: `1px solid ${C.pine2}` }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <div style={{ width: 30, height: 30, borderRadius: 7, background: C.brass,
                      display: "grid", placeItems: "center", color: C.pine3 }}>
          <Building2 size={17} strokeWidth={2.4} />
        </div>
        <div>
          <div className="disp" style={{ fontSize: 19, fontWeight: 600, letterSpacing: "-.01em", lineHeight: 1 }}>BuildSight <span style={{ color: C.brassLt }}>AI</span></div>
          <div className="mono" style={{ fontSize: 9.5, color: "#9DB0A2", letterSpacing: ".14em", marginTop: 3 }}>SMITHLINK HOLDINGS OS</div>
        </div>
      </div>
    </div>

    <div className="mono" style={{ padding: "16px 22px 8px", fontSize: 10, letterSpacing: ".16em", color: "#8CA294" }}>
      CORE BUSINESS ENGINE
    </div>

    <nav className="bs-scroll" style={{ padding: "0 12px 12px", overflowY: "auto", flex: 1 }}>
      {STAGES.map((s, i) => {
        const done = i < reached && i !== stage;
        const isActive = i === stage;
        const locked = i > reached;
        const S = s.Icon;
        return (
          <div key={s.key}>
            <button
              onClick={() => goto(i)}
              disabled={locked}
              style={{
                width: "100%", textAlign: "left", border: "none", cursor: locked ? "default" : "pointer",
                background: isActive ? C.pine2 : "transparent",
                color: locked ? "#5C7266" : "#E7E0D0",
                borderRadius: 9, padding: "9px 10px", display: "flex", alignItems: "center", gap: 11,
                position: "relative", opacity: locked ? 0.55 : 1,
                boxShadow: isActive ? `inset 3px 0 0 ${C.brass}` : "none",
              }}
            >
              <span style={{
                width: 27, height: 27, borderRadius: 7, flexShrink: 0, display: "grid", placeItems: "center",
                background: isActive ? C.brass : done ? "#28564A" : C.pine3,
                color: isActive ? C.pine3 : done ? C.brassLt : "#7E948A",
              }}>
                {done ? <Check size={15} strokeWidth={3} /> : <S size={15} strokeWidth={2.2} />}
              </span>
              <span style={{ flex: 1 }}>
                <span className="mono" style={{ fontSize: 9, letterSpacing: ".1em", color: isActive ? C.brassLt : "#7E948A", display: "block" }}>
                  {String(i + 1).padStart(2, "0")} · {s.sub.toUpperCase()}
                </span>
                <span style={{ fontSize: 13.5, fontWeight: isActive ? 600 : 500 }}>{s.label}</span>
              </span>
            </button>
            {i < STAGES.length - 1 && (
              <div style={{ height: 12, marginLeft: 23, display: "flex", alignItems: "center" }}>
                <div style={{ width: 1.5, height: "100%",
                              background: i < reached ? C.brass : C.pine2,
                              animation: i === stage ? "flowPulse 1.8s ease-in-out infinite" : "none" }} />
              </div>
            )}
          </div>
        );
      })}
      {/* loop-back indicator */}
      <div style={{ marginTop: 6, marginLeft: 6, display: "flex", alignItems: "center", gap: 8, color: "#7E948A" }}>
        <RefreshCcw size={12} />
        <span className="mono" style={{ fontSize: 9.5, letterSpacing: ".08em" }}>REINVEST → ACQUIRE MORE LAND</span>
      </div>
    </nav>

    <div style={{ padding: "12px 22px", borderTop: `1px solid ${C.pine2}`, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
      <span className="mono" style={{ fontSize: 10, color: "#8CA294", letterSpacing: ".1em" }}>FLYWHEEL TURN</span>
      <span className="disp" style={{ fontSize: 20, fontWeight: 600, color: C.brassLt }}>{String(cycle).padStart(2, "0")}</span>
    </div>
  </aside>

  {/* ============ MAIN ============ */}
  <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
    {/* top bar */}
    <header style={{ padding: "16px 28px", borderBottom: `1px solid ${C.line}`,
                     display: "flex", alignItems: "center", justifyContent: "space-between", background: C.bone }}>
      <div>
        <div className="mono" style={{ fontSize: 10, color: C.taupe, letterSpacing: ".14em" }}>
          {active.entity.toUpperCase()}
        </div>
        <h1 className="disp" style={{ fontSize: 25, fontWeight: 600, letterSpacing: "-.015em", margin: "2px 0 0" }}>
          {active.label}
        </h1>
      </div>
      {deal && (
        <div style={{ textAlign: "right" }}>
          <div style={{ fontSize: 13.5, fontWeight: 600 }}>{deal.name}</div>
          <div className="mono" style={{ fontSize: 11, color: C.taupe }}>{deal.market} · {deal.acres} ac · {deal.units} units</div>
        </div>
      )}
    </header>

    <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
      {/* stage canvas */}
      <main ref={mainRef} className="bs-scroll" style={{ flex: 1, overflowY: "auto", padding: "26px 28px 48px", minWidth: 0 }}>
        <Stage
          stageKey={active.key} deal={deal} setDeal={setDeal} pf={pf}
          analysis={analysis} loading={loading} err={err}
          runAnalysis={runAnalysis} startDeal={startDeal}
          advance={advance} reinvest={reinvest} cycle={cycle}
        />
      </main>

      {/* right rail: AI workforce + running numbers */}
      <aside className="bs-scroll" style={{ width: 300, flexShrink: 0, borderLeft: `1px solid ${C.line}`,
                                            overflowY: "auto", padding: "22px 20px", background: "#F0EADB" }}>
        <div className="mono" style={{ fontSize: 10, letterSpacing: ".14em", color: C.taupe, marginBottom: 10 }}>ACTIVE AI ASSISTANT</div>
        <div style={{ background: C.pine, color: "#EDE6D6", borderRadius: 12, padding: "14px 15px" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 9 }}>
            <span style={{ width: 32, height: 32, borderRadius: 8, background: C.brass, color: C.pine3, display: "grid", placeItems: "center" }}>
              <Wand2 size={16} />
            </span>
            <div>
              <div style={{ fontSize: 13.5, fontWeight: 600, lineHeight: 1.15 }}>{active.assistant}</div>
              <div className="mono" style={{ fontSize: 9.5, color: "#9DB0A2", marginTop: 2 }}>ON TASK · {active.sub.toUpperCase()}</div>
            </div>
          </div>
        </div>

        <div className="mono" style={{ fontSize: 10, letterSpacing: ".14em", color: C.taupe, margin: "22px 0 10px" }}>LIVE PRO FORMA</div>
        {pf ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 1, background: C.line, borderRadius: 12, overflow: "hidden" }}>
            <Metric label="Total project cost" value={money(pf.totalCost)} />
            <Metric label={deal.strategy === "rent" ? "Stabilized value" : "Gross sell-out"} value={money(pf.exitValue)} />
            <Metric label="Projected profit" value={money(pf.profit)} accent={pf.profit >= 0 ? C.sage : C.clay} />
            <Metric label="Margin on value" value={pct(pf.margin)} />
            <Metric label="Return on cost" value={pct(pf.roi)} accent={C.brass} />
            {deal.strategy === "rent" && <Metric label="Stabilized DSCR" value={pf.dscr.toFixed(2) + "×"} accent={pf.dscr >= 1.25 ? C.sage : C.clay} />}
          </div>
        ) : (
          <div className="mono" style={{ fontSize: 11.5, color: C.taupe, background: C.card, border: `1px dashed ${C.line}`, borderRadius: 12, padding: 14, lineHeight: 1.5 }}>
            Select or enter a parcel to begin. Numbers populate here and flow through every stage.
          </div>
        )}

        <div className="mono" style={{ fontSize: 9.5, color: C.taupe, marginTop: 20, lineHeight: 1.6, borderTop: `1px solid ${C.line}`, paddingTop: 14 }}>
          Every completed project feeds performance data back into BuildSight AI, improving the next recommendation.
        </div>
      </aside>
    </div>
  </div>
</div>
); }

/* ---------------------------- small parts ---------------------------- */ function Metric({ label, value, accent }) { return ( <div style={{ background: C.card, padding: "11px 13px", display: "flex", justifyContent: "space-between", alignItems: "baseline" }}> <span style={{ fontSize: 12, color: C.taupe }}>{label} <span className="mono" style={{ fontSize: 14, fontWeight: 600, color: accent || C.ink }}>{value} ); }

function AdvanceBtn({ onClick, children }) { return ( <button onClick={onClick} style={{ marginTop: 26, background: C.pine, color: "#F4EFE4", border: "none", borderRadius: 10, padding: "13px 22px", fontSize: 14, fontWeight: 600, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 9 }} onMouseDown={(e)=>e.currentTarget.style.transform="scale(.98)"} onMouseUp={(e)=>e.currentTarget.style.transform="scale(1)"} onMouseLeave={(e)=>e.currentTarget.style.transform="scale(1)"}> {children} ); }

function Card({ title, eyebrow, children, style }) { return ( <section className="rise" style={{ background: C.card, border: 1px solid ${C.line}, borderRadius: 14, padding: "20px 22px", ...style }}> {eyebrow && <div className="mono" style={{ fontSize: 10, letterSpacing: ".14em", color: C.brass, marginBottom: 6 }}>{eyebrow}} {title && <h3 className="disp" style={{ fontSize: 18, fontWeight: 600, margin: "0 0 12px" }}>{title}} {children} ); }

function Field({ label, value, onChange, prefix, suffix, options }) { return ( <label style={{ display: "block" }}> <span className="mono" style={{ fontSize: 10, letterSpacing: ".08em", color: C.taupe, display: "block", marginBottom: 5 }}>{label.toUpperCase()} <div style={{ display: "flex", alignItems: "center", background: C.bone, border: 1px solid ${C.line}, borderRadius: 8, padding: "0 10px" }}> {prefix && <span className="mono" style={{ color: C.taupe, fontSize: 13 }}>{prefix}} {options ? ( <select className="bs" value={value} onChange={(e) => onChange(e.target.value)} style={{ border: "none", background: "transparent", padding: "9px 4px", fontSize: 13.5, width: "100%", color: C.ink }}> {options.map((o) => {o.label})} ) : ( <input className="bs" value={value} onChange={(e) => onChange(e.target.value)} style={{ border: "none", background: "transparent", padding: "9px 4px", fontSize: 13.5, width: "100%", color: C.ink }} /> )} {suffix && <span className="mono" style={{ color: C.taupe, fontSize: 12 }}>{suffix}} ); }

/* ---------------------------- stage router ---------------------------- */ function Stage(props) { const { stageKey } = props; switch (stageKey) { case "find": return <FindLand {...props} />; case "analyze": return <Analyze {...props} />; case "acquire": return <Acquire {...props} />; case "finance": return <Finance {...props} />; case "infra": return <Infra {...props} />; case "build": return <Build {...props} />; case "sell": return <Sell {...props} />; case "manage": return <Manage {...props} />; case "reinvest": return <Reinvest {...props} />; default: return null; } }

/* ===== 1 · FIND LAND ===== */ function FindLand({ startDeal }) { return ( <div style={{ maxWidth: 760 }}> <p style={{ fontSize: 15, lineHeight: 1.6, color: C.ink, maxWidth: 560, marginTop: 0 }}> SmithLink Development sources and entitles land. Pick a live opportunity from the pipeline to run it end-to-end, or enter your own parcel. BuildSight AI carries the deal through all nine stages.

  <div className="mono" style={{ fontSize: 10, letterSpacing: ".14em", color: C.taupe, margin: "22px 0 12px" }}>SOURCED OPPORTUNITIES</div>
  <div style={{ display: "grid", gap: 12 }}>
    {PRESETS.map((p) => (
      <button key={p.name} onClick={() => startDeal(p)} className="rise"
        style={{ textAlign: "left", background: C.card, border: `1px solid ${C.line}`, borderRadius: 14,
                 padding: "16px 18px", cursor: "pointer", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}
        onMouseEnter={(e)=>e.currentTarget.style.borderColor=C.brass}
        onMouseLeave={(e)=>e.currentTarget.style.borderColor=C.line}>
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <MapPin size={15} color={C.brass} />
            <span style={{ fontSize: 15.5, fontWeight: 600 }}>{p.name}</span>
          </div>
          <div className="mono" style={{ fontSize: 11.5, color: C.taupe, marginTop: 5 }}>
            {p.market} · {p.acres} ac · {p.product}
          </div>
          <div style={{ fontSize: 13, color: C.ink, marginTop: 6, opacity: .85 }}>{p.note}</div>
        </div>
        <div style={{ textAlign: "right", flexShrink: 0 }}>
          <div className="disp" style={{ fontSize: 20, fontWeight: 600 }}>{money(p.price)}</div>
          <div className="mono" style={{ fontSize: 10.5, color: C.taupe }}>{p.units} UNITS</div>
          <div style={{ marginTop: 8, display: "inline-flex", alignItems: "center", gap: 5, color: C.brass, fontSize: 12.5, fontWeight: 600 }}>
            Run deal <ChevronRight size={15} />
          </div>
        </div>
      </button>
    ))}
  </div>
  <p className="mono" style={{ fontSize: 11, color: C.taupe, marginTop: 18, lineHeight: 1.6 }}>
    These map to your active SC pipeline. In production, the Land Acquisition Analyst surfaces off-market parcels
    automatically from GIS, tax records, and comparable sales.
  </p>
</div>
); }

/* ===== 2 · ANALYZE WITH AI (live Claude call) ===== */ function Analyze({ deal, analysis, loading, err, runAnalysis, advance }) { if (!deal) return ; const verdictColor = (v) => v === "Proceed" ? C.sage : v === "Pass" ? C.clay : C.brass;

return ( <div style={{ maxWidth: 820 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 580, marginTop: 0 }}> BuildSight AI reads zoning posture, developable yield, market support, and risk — a feasibility study in seconds instead of weeks. This calls a live model on the parcel you selected.

  {!analysis && !loading && (
    <button onClick={runAnalysis} className="rise"
      style={{ marginTop: 8, background: C.brass, color: C.pine3, border: "none", borderRadius: 11,
               padding: "14px 24px", fontSize: 14.5, fontWeight: 600, cursor: "pointer",
               display: "inline-flex", alignItems: "center", gap: 10 }}>
      <Sparkles size={18} /> Generate feasibility study
    </button>
  )}

  {loading && (
    <div className="rise" style={{ marginTop: 16, display: "flex", alignItems: "center", gap: 12, color: C.pine }}>
      <Loader2 size={22} className="spin" style={{ animation: "spin 1s linear infinite" }} />
      <style>{`@keyframes spin{to{transform:rotate(360deg)}}`}</style>
      <span style={{ fontSize: 14 }}>Zoning Specialist analyzing {deal.name}…</span>
    </div>
  )}

  {err && (
    <div className="rise" style={{ marginTop: 16, background: "#F7E9E4", border: `1px solid ${C.clay}`, borderRadius: 12, padding: "14px 16px", color: C.clay, fontSize: 13.5 }}>
      {err} <button onClick={runAnalysis} style={{ marginLeft: 8, textDecoration: "underline", background: "none", border: "none", color: C.clay, cursor: "pointer", fontSize: 13.5 }}>Retry</button>
    </div>
  )}

  {analysis && (
    <div style={{ marginTop: 18, display: "grid", gap: 14 }}>
      <div className="rise" style={{ background: C.pine, color: "#EDE6D6", borderRadius: 16, padding: "22px 24px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
          <div>
            <div className="mono" style={{ fontSize: 10, letterSpacing: ".14em", color: "#9DB0A2" }}>BUILDSIGHT VERDICT</div>
            <div className="disp" style={{ fontSize: 27, fontWeight: 600, color: verdictColor(analysis.verdict), marginTop: 4 }}>
              {analysis.verdict}
            </div>
          </div>
          <div style={{ textAlign: "right" }}>
            <div className="disp" style={{ fontSize: 34, fontWeight: 600, color: C.brassLt, lineHeight: 1 }}>{analysis.confidence}<span style={{ fontSize: 16 }}>%</span></div>
            <div className="mono" style={{ fontSize: 9.5, color: "#9DB0A2", letterSpacing: ".1em" }}>CONFIDENCE</div>
          </div>
        </div>
        <p style={{ fontSize: 15, lineHeight: 1.55, marginTop: 14, marginBottom: 0 }}>{analysis.headline}</p>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
        <ReadCard icon={<ShieldCheck size={15} />} title="Zoning & entitlement" body={analysis.zoning} />
        <ReadCard icon={<Building2 size={15} />} title="Developable yield" body={analysis.yield} />
      </div>
      <ReadCard icon={<TrendingUp size={15} />} title="Market read" body={analysis.market} />

      <Card eyebrow="RISK REGISTER" title="Key risks & mitigations" style={{ padding: "18px 20px" }}>
        <div style={{ display: "grid", gap: 10 }}>
          {(analysis.risks || []).map((r, i) => (
            <div key={i} style={{ display: "flex", gap: 11, alignItems: "flex-start" }}>
              <AlertTriangle size={15} color={C.clay} style={{ marginTop: 2, flexShrink: 0 }} />
              <div>
                <div style={{ fontSize: 13.5, fontWeight: 600 }}>{r.risk}</div>
                <div style={{ fontSize: 13, color: C.taupe, marginTop: 1 }}>Mitigation — {r.mitigation}</div>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <div style={{ background: "#EFE7D6", border: `1px solid ${C.line}`, borderRadius: 12, padding: "14px 16px", display: "flex", gap: 10, alignItems: "center" }}>
        <FileText size={16} color={C.brass} />
        <span style={{ fontSize: 13.5 }}><strong>Recommended next action —</strong> {analysis.next}</span>
      </div>

      <AdvanceBtn onClick={advance}>Package for acquisition</AdvanceBtn>
    </div>
  )}
</div>
); } function ReadCard({ icon, title, body }) { return ( <Card style={{ padding: "16px 18px" }}> <div style={{ display: "flex", alignItems: "center", gap: 8, color: C.brass, marginBottom: 7 }}> {icon}<span className="mono" style={{ fontSize: 10.5, letterSpacing: ".1em", color: C.ink }}>{title.toUpperCase()} <p style={{ fontSize: 13.5, lineHeight: 1.55, margin: 0, color: C.ink }}>{body}

); }
/* ===== 3 · ACQUIRE ===== */ function Acquire({ deal, pf, advance }) { if (!deal) return ; const emd = Math.round(deal.price * 0.02); return ( <div style={{ maxWidth: 720 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 560, marginTop: 0 }}> With a favorable read, Development assembles the acquisition package — the investor-ready output that moves a parcel from sourced to under control.

<Card eyebrow="LETTER OF INTENT · DRAFT" title={deal.name} style={{ marginTop: 8 }}> <Row k="Recommended offer" v={money(Math.round(deal.price * 0.93))} note="7% below ask, supported by feasibility" /> <Row k="Basis per unit" v={money(deal.price / deal.units)} last /> <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginTop: 14 }}> <Mini label="All-in basis / unit" value={money(pf.totalCost / deal.units)} /> <Mini label="Land as % of cost" value={pct(deal.price / pf.totalCost)} /> Route to SmithLink Capital ); }
/* ===== 4 · FINANCE (interactive) ===== */ function Finance({ deal, setDeal, pf, advance }) { if (!deal) return ; const upd = (k) => (v) => setDeal({ ...deal, [k]: Number(v) || 0 }); const stack = [ { label: "LP / Owner equity (30%)", amt: pf.equity, color: C.brass }, { label: "Senior construction debt (60%)", amt: pf.senior, color: C.pine }, { label: "Opportunity Zone / gap (10%)", amt: pf.oz, color: C.sage }, ]; return ( <div style={{ maxWidth: 820 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 580, marginTop: 0 }}> SmithLink Capital assembles the financing package straight from project data. Adjust the drivers — the whole pro forma, DSCR, and stack recompute live.

<div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginTop: 8 }}> <Card title="Deal drivers" style={{ padding: "18px 20px" }}> <div style={{ display: "grid", gap: 12 }}> <Field label="Land basis" prefix="$" value={deal.price} onChange={upd("price")} /> <Field label="Units" value={deal.units} onChange={upd("units")} /> <Field label="Hard cost / unit" prefix="$" value={deal.costPerUnit} onChange={upd("costPerUnit")} /> <Field label="Infrastructure budget" prefix="$" value={deal.infra} onChange={upd("infra")} /> <Field label="Exit strategy" value={deal.strategy} onChange={(v) => setDeal({ ...deal, strategy: v })} options={[{ value: "rent", label: "Hold & rent (BTR)" }, { value: "sell", label: "Sell (for-sale)" }]} /> {deal.strategy === "rent" ? <Field label="Rent / unit / mo" prefix="$" value={deal.rent} onChange={upd("rent")} /> : <Field label="Sale price / unit (ARV)" prefix="$" value={deal.arv} onChange={upd("arv")} />} <div style={{ display: "grid", gap: 14, alignContent: "start" }}> <Card title="Returns" style={{ padding: "18px 20px" }}> <BigStat label={deal.strategy === "rent" ? "Stabilized value" : "Gross sell-out"} value={money(pf.exitValue)} /> <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginTop: 12 }}> = 0 ? C.sage : C.clay} /> {deal.strategy === "rent" ? <Mini label="DSCR" value={pf.dscr.toFixed(2) + "×"} accent={pf.dscr >= 1.25 ? C.sage : C.clay} /> : <Mini label="Cost / unit" value={money(pf.totalCost / deal.units)} />}
  <Card eyebrow="CAPITAL STACK" title={`Sources — ${money(pf.totalCost)} total`} style={{ marginTop: 14 }}>
    <div style={{ display: "flex", height: 34, borderRadius: 8, overflow: "hidden", marginBottom: 14 }}>
      {stack.map((s) => (
        <div key={s.label} style={{ width: pct(s.amt / pf.totalCost), background: s.color }} title={s.label} />
      ))}
    </div>
    <div style={{ display: "grid", gap: 8 }}>
      {stack.map((s) => (
        <div key={s.label} style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5 }}>
            <span style={{ width: 11, height: 11, borderRadius: 3, background: s.color }} /> {s.label}
          </span>
          <span className="mono" style={{ fontSize: 13.5, fontWeight: 600 }}>{money(s.amt)}</span>
        </div>
      ))}
    </div>
  </Card>
  <AdvanceBtn onClick={advance}>Fund & break ground</AdvanceBtn>
</div>
); }

/* ===== 5 · INFRASTRUCTURE ===== */ function Infra({ deal, advance }) { if (!deal) return ; const scope = [ ["Survey & staking", "Complete"], ["Grading & earthwork", "In progress"], ["Storm & sanitary sewer", "In progress"], ["Water & utility taps", "Scheduled"], ["Road base & curb", "Scheduled"], ["Erosion control / NPDES", "Permitted"], ]; return ( <div style={{ maxWidth: 720 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 560, marginTop: 0 }}> The Civil Engineering Assistant coordinates horizontal development — turning raw acreage into buildable, served lots before Cannon Mills goes vertical.

<Card eyebrow="SITE WORK · HORIZONTAL" title={${deal.acres} acres → ${deal.units} lots} style={{ marginTop: 8 }}> {scope.map(([task, status], i) => ( <div key={task} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "11px 0", borderBottom: i < scope.length - 1 ? 1px solid ${C.line} : "none" }}> <span style={{ fontSize: 14, display: "flex", alignItems: "center", gap: 9 }}> <span style={{ width: 8, height: 8, borderRadius: 99, background: status === "Complete" ? C.sage : status === "In progress" ? C.brass : C.taupe }} /> {task} <span className="mono" style={{ fontSize: 11, letterSpacing: ".06em", color: C.taupe }}>{status.toUpperCase()} ))} <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginTop: 14 }}> <Mini label="Per lot" value={money(deal.infra / deal.units)} /> Release lots to Cannon Mills ); }
/* ===== 6 · BUILD ===== */ function Build({ deal, pf, advance }) { if (!deal) return ; return ( <div style={{ maxWidth: 720 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 560, marginTop: 0 }}> Cannon Mills Homes builds standardized, repeatable product. The Construction Superintendent and Cost Estimator drive schedule and takeoffs to shorten build time without sacrificing quality.

<div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginTop: 8 }}> <Card title="Build program" style={{ padding: "18px 20px" }}> <Row k="Units" v={${deal.units}} /> <Row k="Plan" v={deal.product.includes("Cottage") ? "The Kannapolis · 2/2" : "The Cannon · 3/2.5"} /> <Card title="Schedule" style={{ padding: "18px 20px" }}> {[["Foundations", "Wk 1–3"], ["Framing & dry-in", "Wk 3–8"], ["MEP rough", "Wk 6–10"], ["Finishes", "Wk 10–16"], ["CO & punch", "Wk 16–18"]].map(([p, w], i, a) => ( <div key={p} style={{ display: "flex", justifyContent: "space-between", padding: "10px 0", borderBottom: i < a.length - 1 ? 1px solid ${C.line} : "none" }}> <span style={{ fontSize: 13.5 }}>{p} <span className="mono" style={{ fontSize: 12.5, color: C.taupe }}>{w} ))} Deliver units to market ); }
/* ===== 7 · SELL OR RENT ===== */ function Sell({ deal, pf, advance }) { if (!deal) return ; const rent = deal.strategy === "rent"; return ( <div style={{ maxWidth: 720 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 560, marginTop: 0 }}> The Marketing Manager runs disposition — {rent ? "lease-up of the build-to-rent community" : "the for-sale absorption plan"}.

<Card eyebrow={rent ? "LEASE-UP" : "SELL-OUT"} title={rent ? "Build-to-rent stabilization" : "For-sale absorption"} style={{ marginTop: 8 }}> {rent ? ( <> <Row k="Units" v={${deal.units}} /> <Row k="Asking rent / unit" v={${money(deal.rent)} / mo} /> </> ) : ( <> <Row k="Units" v={${deal.units}} /> </> )} Transfer to Property Management ); }
/* ===== 8 · MANAGE ===== */ function Manage({ deal, pf, advance }) { if (!deal) return ; const rent = deal.strategy === "rent"; return ( <div style={{ maxWidth: 760 }}> <p style={{ fontSize: 15, lineHeight: 1.6, maxWidth: 560, marginTop: 0 }}> SmithLink Property Management runs operations and feeds real performance data back into BuildSight AI — closing the loop that makes the next deal smarter.

<div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 12, marginTop: 8 }}> <Mini label="Occupancy" value={rent ? "96%" : "Sold"} accent={C.sage} /> <Mini label={rent ? "In-place NOI" : "Realized profit"} value={money(rent ? pf.noi : pf.profit)} /> <Mini label="Collections" value={rent ? "99.2%" : "—"} /> <Mini label="Open work orders" value={rent ? "3" : "0"} /> <Card eyebrow="DATA FEEDBACK LOOP" title="What this project taught the system" style={{ marginTop: 14 }}> {[ Realized ${rent ? "rents" : "sale prices"} in ${deal.market} tracked the AI estimate within tolerance., Hard cost / unit calibrated to ${money(deal.costPerUnit)} for ${deal.product.toLowerCase()}., "Entitlement timeline logged to sharpen the next feasibility study.", ].map((t) => ( <div key={t} style={{ display: "flex", gap: 9, alignItems: "flex-start", padding: "8px 0" }}> <Check size={15} color={C.sage} style={{ marginTop: 2, flexShrink: 0 }} /> <span style={{ fontSize: 13.5, lineHeight: 1.5 }}>{t} ))} Roll profits up to Holdings ); }
/* ===== 9 · REINVEST (loops the flywheel) ===== */ function Reinvest({ deal, pf, reinvest, cycle }) { if (!deal) return ; const redeploy = Math.max(0, Math.round(pf.equity + pf.profit * 0.6)); return ( <div style={{ maxWidth: 720 }}> <div className="rise" style={{ background: C.pine, color: "#EDE6D6", borderRadius: 18, padding: "26px 28px" }}> <div className="mono" style={{ fontSize: 10, letterSpacing: ".14em", color: "#9DB0A2" }}>FLYWHEEL TURN {String(cycle).padStart(2, "0")} · COMPLETE <h2 className="disp" style={{ fontSize: 26, fontWeight: 600, margin: "8px 0 4px" }}>Profits return to SmithLink Holdings <p style={{ fontSize: 14.5, lineHeight: 1.55, maxWidth: 520, opacity: .92 }}> {deal.name} generated <strong style={{ color: C.brassLt }}>{money(pf.profit)} in projected profit. Freed equity plus retained earnings redeploy into the next acquisition — the same engine, one turn larger.

<div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, margin: "18px 0 6px" }}>
  <div style={{ display: "flex", alignItems: "center", gap: 10, justifyContent: "center", margin: "18px 0", color: C.taupe }}>
    <ArrowDown size={16} /><span className="mono" style={{ fontSize: 11, letterSpacing: ".1em" }}>ACQUIRE MORE LAND</span><ArrowDown size={16} />
  </div>

  <button onClick={reinvest}
    style={{ width: "100%", background: C.brass, color: C.pine3, border: "none", borderRadius: 12,
             padding: "16px", fontSize: 15, fontWeight: 700, cursor: "pointer",
             display: "flex", alignItems: "center", justifyContent: "center", gap: 10 }}>
    <RefreshCcw size={18} /> Deploy {money(redeploy)} into the next deal
  </button>
  <p className="mono" style={{ fontSize: 11, color: C.taupe, textAlign: "center", marginTop: 12, lineHeight: 1.6 }}>
    This restarts the engine at Find Land and advances the flywheel counter — a continuous growth cycle,
    not a series of disconnected projects.
  </p>
</div>
); }

/* ---------------------------- shared bits ---------------------------- */ function Empty({ msg }) { return ( <div style={{ maxWidth: 440, background: C.card, border: 1px dashed ${C.line}, borderRadius: 14, padding: "26px 24px", textAlign: "center" }}> <div style={{ color: C.taupe, fontSize: 14 }}>{msg} ); } function Row({ k, v, note, last }) { return ( <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", padding: "10px 0", borderBottom: last ? "none" : 1px solid ${C.line} }}> <span style={{ fontSize: 13.5, color: C.taupe }}>{k}{note && <span style={{ display: "block", fontSize: 11.5, color: C.taupe, opacity: .8 }}>{note}} <span className="mono" style={{ fontSize: 14, fontWeight: 600, textAlign: "right" }}>{v} ); } function Mini({ label, value, accent }) { return ( <div style={{ background: C.card, border: 1px solid ${C.line}, borderRadius: 11, padding: "12px 14px" }}> <div className="mono" style={{ fontSize: 9.5, letterSpacing: ".08em", color: C.taupe }}>{label.toUpperCase()} <div className="disp" style={{ fontSize: 20, fontWeight: 600, color: accent || C.ink, marginTop: 3 }}>{value} ); } function BigStat({ label, value }) { return (

<div className="mono" style={{ fontSize: 10, letterSpacing: ".1em", color: C.taupe }}>{label.toUpperCase()}
<div className="disp" style={{ fontSize: 30, fontWeight: 600, marginTop: 2 }}>{value} ); } function DarkStat({ label, value, accent }) { return ( <div style={{ background: "#0F2620", borderRadius: 10, padding: "12px 14px" }}> <div className="mono" style={{ fontSize: 9, letterSpacing: ".08em", color: "#8CA294" }}>{label.toUpperCase()} <div className="disp" style={{ fontSize: 19, fontWeight: 600, color: accent ? C.brassLt : "#EDE6D6", marginTop: 3 }}>{value} ); }