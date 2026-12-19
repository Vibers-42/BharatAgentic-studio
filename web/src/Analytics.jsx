// Task 4 (R3): usage analytics for the builder. How many questions were asked (chat and share links), how many were
// answered, which questions the documents could not answer (so the builder can add a document), which attempts the
// guardrails blocked and why, languages, and answer time. Questions are stored with phone, Aadhaar, email and PAN
// numbers already hidden. Only builders and admins of the project can open it; end users get a short message.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";
import { locale, t, useLang } from "./i18n/index.js";

const when = (iso) => new Date(iso).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });
const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(locale(), { day: "numeric", month: "short" });
const secs = (ms) => (ms === null || ms === undefined ? "—" : `${(ms / 1000).toFixed(1)} s`);
// Labels for rule, language and channel codes ("analytics.rules.abuse"); an unknown code shows as it is.
const named = (group, k) => { const key = `analytics.${group}.${k}`; const s = t(key); return s === key ? k : s; };

function Stat({ label, value, hint, tone = "" }) {
  return (
    <div className={`card eval-metric ${tone}`}>
      <span className="muted small">{label}</span>
      <strong className="eval-value">{value}</strong>
      {hint && <span className="muted small">{hint}</span>}
    </div>
  );
}

function PerDay({ rows }) {
  if (!rows.length) return <p className="muted small">{t("analytics.noneYet")}</p>;
  const max = Math.max(...rows.map((r) => r.total), 1);
  return (
    <div className="an-days" role="img" aria-label={t("analytics.perDay")}>
      {rows.map((r) => (
        <div key={r.day} className="an-day" title={t("analytics.dayTitle", { day: day(r.day), total: r.total, refused: r.refused, blocked: r.blocked })}>
          <span className="small">{r.total}</span>
          <div className="an-bar" style={{ height: `${Math.max(6, (r.total / max) * 120)}px` }}>
            <span className="an-seg blocked" style={{ flex: r.blocked }} />
            <span className="an-seg refused" style={{ flex: r.refused }} />
            <span className="an-seg answered" style={{ flex: Math.max(0, r.total - r.refused - r.blocked) }} />
          </div>
          <span className="muted small">{day(r.day)}</span>
        </div>
      ))}
    </div>
  );
}

function Split({ title, data, group }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0);
  return (
    <div className="card">
      <h3>{title}</h3>
      {total === 0 ? <p className="muted small">{t("analytics.nothingYet")}</p> : (
        <ul className="an-split">
          {Object.entries(data).sort((a, b) => b[1] - a[1]).map(([k, n]) => (
            <li key={k}>
              <span>{named(group, k)}</span>
              <span className="an-track"><span style={{ width: `${(n / total) * 100}%` }} /></span>
              <strong>{n}</strong>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Analytics({ project }) {
  useLang(); // re-render when the language changes
  const [days, setDays] = useState(7);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    setError(null);
    api(`/projects/${project.id}/analytics?days=${days}`).then(setData).catch((e) => { setData(null); setError(e); });
  }, [project.id, days]);
  useEffect(() => { load(); }, [load]);

  if (error?.status === 403) {
    return <div className="card"><p><Icon name="lock" size={14} /> {t("analytics.buildersOnly")}</p></div>;
  }
  if (error) return <div className="card"><p className="note err"><Icon name="alert" size={13} /> {error.message}</p></div>;
  if (!data) return <p className="muted">{t("analytics.loading")}</p>;

  const o = data.outcomes;
  return (
    <div className="stack an-page">
      <div className="row-wrap">
        <p className="muted small">{t("analytics.intro")}</p>
        <select className="select-sm push" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label={t("analytics.period")}>
          <option value={1}>{t("analytics.last24")}</option>
          <option value={7}>{t("analytics.lastDays", { n: 7 })}</option>
          <option value={30}>{t("analytics.lastDays", { n: 30 })}</option>
        </select>
        <button className="btn" onClick={load}><Icon name="refresh" size={14} /> {t("common.refresh")}</button>
      </div>

      <div className="eval-metrics">
        <Stat label={t("analytics.questions")} value={data.total} hint={t("analytics.fromShare", { n: data.channels.share || 0 })} />
        <Stat label={t("analytics.answered")} value={data.answered_rate === null ? "—" : `${Math.round(data.answered_rate * 100)}%`}
          hint={t("analytics.of", { n: o.answered + (o.partial || 0) + o.direct, total: data.total })} tone={data.answered_rate === null ? "" : data.answered_rate >= 0.8 ? "ok" : ""} />
        <Stat label={t("analytics.notAnswered")} value={o.refused} hint={t("analytics.notCovered")} tone={o.refused ? "warn" : ""} />
        <Stat label={t("analytics.blocked")} value={o.blocked} hint={t("analytics.stopped")} tone={o.blocked ? "err" : ""} />
        <Stat label={t("analytics.median")} value={secs(data.median_ms)} hint={t("analytics.average", { s: secs(data.avg_ms) })} />
        <Stat label={t("analytics.hidden")} value={data.masked_questions} hint={t("analytics.hiddenHint")} />
      </div>

      <div className="card">
        <div className="card-head">
          <h3>{t("analytics.perDay")}</h3>
          <span className="push an-legend small">
            <span><i className="an-seg answered" /> {t("analytics.answered")}</span>
            <span><i className="an-seg refused" /> {t("analytics.notAnswered")}</span>
            <span><i className="an-seg blocked" /> {t("analytics.blocked")}</span>
          </span>
        </div>
        <PerDay rows={data.per_day} />
      </div>

      <div className="card">
        <div className="card-head">
          <h3>{t("analytics.unanswered")}</h3>
          <a className="btn push" href="#/app/knowledge"><Icon name="upload" size={14} /> {t("analytics.addDoc")}</a>
        </div>
        <p className="muted small">{t("analytics.unansweredHint")}</p>
        {data.unanswered.length === 0 ? <p className="muted small">{t("analytics.allAnswered")}</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>{t("analytics.question")}</th><th>{t("analytics.times")}</th><th>{t("analytics.lastAsked")}</th><th>{t("analytics.agent")}</th></tr></thead>
              <tbody>
                {data.unanswered.map((u) => (
                  <tr key={u.question}>
                    <td>{u.question}</td>
                    <td>{u.count}</td>
                    <td className="small">{when(u.last_asked)}</td>
                    <td className="small">{u.agents || t("analytics.projectChat")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-head"><h3><Icon name="guardrails" size={15} /> {t("analytics.blockedAttempts")}</h3></div>
        {o.blocked === 0 ? <p className="muted small">{t("analytics.nothingBlocked")}</p> : (
          <>
            <div className="row-wrap">
              {Object.entries(data.blocked_by_rule).sort((a, b) => b[1] - a[1]).map(([rule, n]) => (
                <span key={rule} className="pill err">{named("rules", rule)}: {n}</span>
              ))}
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>{t("analytics.question")}</th><th>{t("analytics.rule")}</th><th>{t("analytics.where")}</th><th>{t("analytics.when")}</th></tr></thead>
                <tbody>
                  {data.recent_blocked.map((b, i) => (
                    <tr key={i}>
                      <td>{b.question}</td>
                      <td className="small">{named("rules", b.rule)}</td>
                      <td className="small">{named("channels", b.channel)}</td>
                      <td className="small">{when(b.at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      <div className="an-two">
        <Split title={t("analytics.languages")} data={data.languages} group="langs" />
        <Split title={t("analytics.channelsTitle")} data={data.channels} group="channels" />
      </div>
    </div>
  );
}
