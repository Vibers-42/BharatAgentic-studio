// Usage dashboard (handoff: total requests, tokens and cost; a breakdown by model and by user; a daily
// chart). Reads the real usage API with the chosen filters (user, model, period); costs are estimates
// from prices.json, not a bill. Local models have no API fee, so their cost is ₹0 by design.
import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { compact, fillDays, inr, istToday, niceMax, secs, usd } from "./format.js";
import Icon from "./Icon.jsx";
import { locale, t, useLang } from "./i18n/index.js";

const PERIODS = [7, 14, 30, 90];

function barPath(x, y, w, h, r = 4) {
  // A bar with rounded data-end (top) and a square baseline.
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
}

// The chart is drawn at the container's real pixel width, so text stays readable on phones and wide screens.
function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(240, Math.round(e.contentRect.width))));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

function DailyChart({ days }) {
  const [hover, setHover] = useState(null);
  const [table, setTable] = useState(false);
  const [boxRef, W] = useWidth();
  const H = 220;
  const pad = { l: 40, r: 8, t: 12, b: 26 };
  const nice = niceMax(Math.max(...days.map((d) => d.requests)));
  const iw = W - pad.l - pad.r;
  const ih = H - pad.t - pad.b;
  const step = iw / days.length;
  const bw = Math.max(3, Math.min(28, step - 2));
  const ticks = [0, Math.round(nice / 2), nice];
  const labelEvery = Math.ceil(days.length / Math.max(2, Math.floor(iw / 56)));
  const h = hover !== null ? days[hover] : null;

  return (
    <div className="chart-card card">
      <div className="card-head">
        <h3>{t("usage.perDay")}</h3>
        <span className="muted small">{t("usage.indiaTime")}</span>
        <button className="btn ghost sm push" onClick={() => setTable((x) => !x)} aria-pressed={table}>{table ? t("usage.chart") : t("usage.table")}</button>
      </div>
      {table ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>{t("usage.day")}</th><th>{t("usage.requests")}</th><th>{t("usage.tokens")}</th><th>{t("usage.estCost")}</th><th>{t("usage.failed")}</th></tr></thead>
            <tbody>{days.filter((d) => d.requests).map((d) => (
              <tr key={d.day}><td>{d.day}</td><td>{d.requests}</td><td>{compact(d.input_tokens + d.output_tokens)}</td><td>{inr(d.cost_inr)}</td><td>{d.errors}</td></tr>
            ))}</tbody>
          </table>
        </div>
      ) : (
        <div className="chart-box" ref={boxRef} onMouseLeave={() => setHover(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="chart" role="img" aria-label={t("usage.chartLabel", { n: days.length })}>
            {ticks.map((tk) => {
              const y = pad.t + ih - (ih * tk) / nice;
              return (
                <g key={tk}>
                  <line x1={pad.l} x2={W - pad.r} y1={y} y2={y} className="grid-line" />
                  <text x={pad.l - 6} y={y + 4} textAnchor="end" className="axis-text">{tk}</text>
                </g>
              );
            })}
            {days.map((d, i) => {
              const bh = (ih * d.requests) / nice;
              const x = pad.l + i * step + (step - bw) / 2;
              return (
                <g key={d.day}>
                  {d.requests > 0 && <path d={barPath(x, pad.t + ih - bh, bw, bh)} className={`bar${hover === i ? " on" : ""}`} />}
                  {i % labelEvery === 0 && <text x={x + bw / 2} y={H - 8} textAnchor="middle" className="axis-text">{d.day.slice(8)}/{d.day.slice(5, 7)}</text>}
                  <rect x={pad.l + i * step} y={pad.t} width={step} height={ih} fill="transparent"
                    onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} tabIndex={d.requests ? 0 : -1}
                    aria-label={t("usage.dayLabel", { day: d.day, n: d.requests })} />
                </g>
              );
            })}
          </svg>
          {h && (
            <div className="tooltip" style={{ left: Math.min(W - 90, Math.max(90, pad.l + hover * step + step / 2)) }}>
              <strong>{h.day}</strong>
              <span>{t("usage.nRequests", { n: h.requests })}{h.errors ? ` · ${t("usage.nFailed", { n: h.errors })}` : ""}</span>
              <span>{t("usage.nTokens", { n: compact(h.input_tokens + h.output_tokens) })} · {inr(h.cost_inr)}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Bars({ title, rows, label, value, format, sub, empty }) {
  const max = Math.max(1e-9, ...rows.map(value));
  const sorted = [...rows].sort((a, b) => value(b) - value(a));
  return (
    <div className="card chart-card">
      <div className="card-head"><h3>{title}</h3></div>
      {sorted.length === 0 ? <p className="muted small">{empty || t("usage.noneInPeriod")}</p> : (
        <ul className="hbars">
          {sorted.map((r) => (
            <li key={label(r)} title={`${label(r)}: ${format(value(r))}`}>
              <span className="hbar-label">{label(r)}{sub && <small className="muted"> {sub(r)}</small>}</span>
              <span className="hbar-track"><span className="hbar-fill" style={{ width: `${Math.max(value(r) > 0 ? 2 : 0, (100 * value(r)) / max)}%` }} /></span>
              <span className="hbar-value">{format(value(r))}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Kpi({ label, value, sub, icon }) {
  return (
    <div className="kpi">
      <span className="kpi-label"><Icon name={icon} size={14} /> {label}</span>
      <strong>{value}</strong>
      {sub && <small className="muted">{sub}</small>}
    </div>
  );
}

const modelName = (m) => m.replace(/^([a-z_]+):/, (_, k) => `${{ gemini: "Gemini", groq: "Groq", local: t("usage.local"), local_small: t("usage.localBackup") }[k] || k} · `);

export default function Dashboard({ org, isAdmin }) {
  useLang(); // re-render when the language changes
  const [models, setModels] = useState([]);
  const [scope, setScope] = useState("me");   // "me" or "workspace" (owners and admins); the api enforces it
  const [model, setModel] = useState("");
  const [days, setDays] = useState(14);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/models").then((d) => setModels(d.models)).catch(() => {});
  }, []);

  useEffect(() => {
    const q = (extra) => {
      const p = new URLSearchParams({ days: String(days), ...extra });
      if (scope === "workspace" && org) p.set("org_id", String(org.id));
      if (model) p.set("model", model);
      return `?${p}`;
    };
    setData(null);
    setError("");
    Promise.all([
      api(`/usage/totals${q({})}`),
      api(`/usage/by-model${q({})}`.replace(/&?model=[^&]*/, "")),
      api(`/usage/by-user${q({})}`),
      api(`/usage/by-day${q({})}`),
      api(`/usage/recent${q({ limit: "12" })}`),
      api(`/usage/by-project${q({})}`),
      api(`/usage/by-agent${q({})}`),
    ])
      .then(([totals, byModel, byUser, byDay, recent, byProject, byAgent]) => setData({ totals, byModel, byUser, byDay, recent, byProject, byAgent }))
      .catch((err) => setError(t("usage.cannotLoad", { error: err.message })));
  }, [scope, model, days, org?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const tot = data?.totals;
  const shownByModel = data ? data.byModel.filter((r) => !model || r.model.startsWith(`${model}:`)) : [];

  return (
    <section className="page-pad dashboard">
      <header className="page-head">
        <div>
          <h1>{t("nav.usage")}</h1>
          <p className="muted">{scope === "workspace" ? t("usage.introAll", { org: org?.name }) : t("usage.introMe")} {t("usage.estimates")}</p>
        </div>
      </header>

      <div className="filters" role="group" aria-label={t("usage.filters")}>
        <select value={scope} onChange={(e) => setScope(e.target.value)} aria-label={t("usage.whose")}>
          <option value="me">{t("usage.mine")}</option>
          {isAdmin && org?.kind === "company" && <option value="workspace">{t("usage.whole", { org: org.name })}</option>}
        </select>
        <select value={model} onChange={(e) => setModel(e.target.value)} aria-label={t("usage.modelFilter")}>
          <option value="">{t("usage.allModels")}</option>
          {models.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select>
        <div className="segmented" role="radiogroup" aria-label={t("analytics.period")}>
          {PERIODS.map((d) => (
            <button key={d} role="radio" aria-checked={days === d} className={days === d ? "on" : ""} onClick={() => setDays(d)}>{t("usage.days", { n: d })}</button>
          ))}
        </div>
      </div>

      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}

      <div className="kpi-row">
        {tot ? (
          <>
            <Kpi icon="chat" label={t("usage.requests")} value={compact(tot.requests)} sub={t("usage.reqSub", { e: tot.errors, f: tot.fallbacks })} />
            <Kpi icon="dashboard" label={t("usage.tokens")} value={compact(tot.input_tokens + tot.output_tokens)} sub={t("usage.tokSub", { i: compact(tot.input_tokens), o: compact(tot.output_tokens) })} />
            <Kpi icon="sparkle" label={t("usage.estCostLong")} value={inr(tot.cost_inr)} sub={`${usd(tot.cost_usd)}${tot.unpriced_requests ? ` · ${t("usage.unpriced", { n: tot.unpriced_requests })}` : ""}`} />
            <Kpi icon="clock" label={t("usage.avgTime")} value={secs(tot.avg_response_ms)} sub={t("usage.localCompute", { s: secs(tot.local_compute_ms) })} />
          </>
        ) : [0, 1, 2, 3].map((i) => <div key={i} className="kpi skeleton" />)}
      </div>

      {data && tot.requests === 0 ? (
        <div className="empty">
          <Icon name="dashboard" size={26} />
          <h3>{t("usage.noneFilters")}</h3>
          <p className="muted">{t("usage.noneHint")}</p>
        </div>
      ) : data ? (
        <>
          <DailyChart days={fillDays(data.byDay, days, istToday())} />
          <div className="grid2">
            <Bars title={t("usage.costByModel")} rows={shownByModel} label={(r) => modelName(r.model)} value={(r) => r.cost_inr} format={inr} />
            <Bars title={t("usage.reqByModel")} rows={shownByModel} label={(r) => modelName(r.model)} value={(r) => r.requests} format={compact}
              sub={(r) => (r.errors ? t("usage.nFailed", { n: r.errors }) : "")} />
            <Bars title={t("usage.costByAgent")} rows={data.byAgent} label={(r) => r.agent} value={(r) => r.cost_inr} format={inr}
              sub={(r) => t("usage.nRequests", { n: compact(r.requests) })} />
            <Bars title={t("usage.reqByProject")} rows={data.byProject} label={(r) => r.project} value={(r) => r.requests} format={compact} />
            <Bars title={scope === "workspace" ? t("usage.tokByPerson") : t("usage.yourTokens")} rows={data.byUser} label={(r) => r.user} value={(r) => r.input_tokens + r.output_tokens} format={compact} />
          </div>
          <div className="card">
            <div className="card-head"><h3>{t("usage.latest")}</h3></div>
            <div className="table-wrap">
              <table className="data-table">
                <thead><tr><th>{t("analytics.when")}</th><th>{t("usage.user")}</th><th>{t("usage.model")}</th><th>{t("usage.tokInOut")}</th><th>{t("usage.cost")}</th><th>{t("usage.time")}</th><th>{t("members.status")}</th></tr></thead>
                <tbody>
                  {data.recent.map((r) => (
                    <tr key={r.id}>
                      <td>{new Date(r.created_at).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" })}</td>
                      <td>{r.user}</td>
                      <td className="mono small">{r.model}{r.fallback_from ? ` (${t("usage.from", { m: r.fallback_from })})` : ""}</td>
                      <td>{r.input_tokens.toLocaleString()} / {r.output_tokens.toLocaleString()}{r.tokens_estimated ? ` ${t("usage.est")}` : ""}</td>
                      <td>{r.cost_inr === null ? t("usage.noPrice") : inr(r.cost_inr)}</td>
                      <td>{secs(r.response_ms)}</td>
                      <td><span className={`pill ${r.status === "ok" ? "ok" : "err"}`}>{r.status === "ok" ? "ok" : r.error_code || r.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <div className="card skeleton tall" />
      )}
    </section>
  );
}
