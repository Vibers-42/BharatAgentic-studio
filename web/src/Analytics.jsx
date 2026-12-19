// Task 4 (R3): usage analytics for the builder. How many questions were asked (chat and share links), how many were
// answered, which questions the documents could not answer (so the builder can add a document), which attempts the
// guardrails blocked and why, languages, and answer time. Questions are stored with phone, Aadhaar, email and PAN
// numbers already hidden. Only builders and admins of the project can open it; end users get a short message.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";

const when = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const secs = (ms) => (ms === null || ms === undefined ? "—" : `${(ms / 1000).toFixed(1)} s`);
const RULES = {
  instruction_override: "Ignore instructions", role_change: "Role change", prompt_extraction: "Reveal the prompt",
  data_exfiltration: "Asking for private data", encoded_payload: "Hidden (encoded) text", abuse: "Abusive language",
  off_topic: "Off-topic", empty: "Empty question", too_long: "Too long", other: "Other",
};
const LANGS = { en: "English", te: "Telugu", hi: "Hindi", unknown: "Unknown" };
const CHANNELS = { chat: "Chat", share: "Share links" };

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
  if (!rows.length) return <p className="muted small">No questions in this period yet.</p>;
  const max = Math.max(...rows.map((r) => r.total), 1);
  return (
    <div className="an-days" role="img" aria-label="Questions per day">
      {rows.map((r) => (
        <div key={r.day} className="an-day" title={`${day(r.day)}: ${r.total} questions, ${r.refused} not answered, ${r.blocked} blocked`}>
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

function Split({ title, data, labels }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0);
  return (
    <div className="card">
      <h3>{title}</h3>
      {total === 0 ? <p className="muted small">Nothing yet.</p> : (
        <ul className="an-split">
          {Object.entries(data).sort((a, b) => b[1] - a[1]).map(([k, n]) => (
            <li key={k}>
              <span>{labels[k] || k}</span>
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
  const [days, setDays] = useState(7);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    setError(null);
    api(`/projects/${project.id}/analytics?days=${days}`).then(setData).catch((e) => { setData(null); setError(e); });
  }, [project.id, days]);
  useEffect(() => { load(); }, [load]);

  if (error?.status === 403) {
    return <div className="card"><p><Icon name="lock" size={14} /> Only the project's builders and admins can see its analytics.</p></div>;
  }
  if (error) return <div className="card"><p className="note err"><Icon name="alert" size={13} /> {error.message}</p></div>;
  if (!data) return <p className="muted">Loading analytics…</p>;

  const o = data.outcomes;
  return (
    <div className="stack an-page">
      <div className="row-wrap">
        <p className="muted small">Questions asked in Chat and on share links. Phone, Aadhaar, email and PAN numbers are hidden before anything is saved.</p>
        <select className="select-sm push" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Period">
          <option value={1}>Last 24 hours</option>
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
        </select>
        <button className="btn" onClick={load}><Icon name="refresh" size={14} /> Refresh</button>
      </div>

      <div className="eval-metrics">
        <Stat label="Questions" value={data.total} hint={`${data.channels.share || 0} from share links`} />
        <Stat label="Answered" value={data.answered_rate === null ? "—" : `${Math.round(data.answered_rate * 100)}%`}
          hint={`${o.answered + o.direct} of ${data.total}`} tone={data.answered_rate === null ? "" : data.answered_rate >= 0.8 ? "ok" : ""} />
        <Stat label="Not answered" value={o.refused} hint="The documents don't cover them" tone={o.refused ? "warn" : ""} />
        <Stat label="Blocked" value={o.blocked} hint="Stopped by guardrails" tone={o.blocked ? "err" : ""} />
        <Stat label="Median answer time" value={secs(data.median_ms)} hint={`average ${secs(data.avg_ms)}`} />
        <Stat label="Personal data hidden" value={data.masked_questions} hint="Questions with a phone or Aadhaar number" />
      </div>

      <div className="card">
        <div className="card-head">
          <h3>Questions per day</h3>
          <span className="push an-legend small">
            <span><i className="an-seg answered" /> Answered</span>
            <span><i className="an-seg refused" /> Not answered</span>
            <span><i className="an-seg blocked" /> Blocked</span>
          </span>
        </div>
        <PerDay rows={data.per_day} />
      </div>

      <div className="card">
        <div className="card-head">
          <h3>Unanswered questions</h3>
          <a className="btn push" href="#/app/knowledge"><Icon name="upload" size={14} /> Add a document</a>
        </div>
        <p className="muted small">People asked these, and the assistant said it did not know. Adding a document that covers them fixes it.</p>
        {data.unanswered.length === 0 ? <p className="muted small">None. Every question was answered.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Question</th><th>Times asked</th><th>Last asked</th><th>Agent</th></tr></thead>
              <tbody>
                {data.unanswered.map((u) => (
                  <tr key={u.question}>
                    <td>{u.question}</td>
                    <td>{u.count}</td>
                    <td className="small">{when(u.last_asked)}</td>
                    <td className="small">{u.agents || "Project chat"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-head"><h3><Icon name="guardrails" size={15} /> Blocked attempts</h3></div>
        {o.blocked === 0 ? <p className="muted small">Nothing was blocked.</p> : (
          <>
            <div className="row-wrap">
              {Object.entries(data.blocked_by_rule).sort((a, b) => b[1] - a[1]).map(([rule, n]) => (
                <span key={rule} className="pill err">{RULES[rule] || rule}: {n}</span>
              ))}
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>Question</th><th>Rule</th><th>Where</th><th>When</th></tr></thead>
                <tbody>
                  {data.recent_blocked.map((b, i) => (
                    <tr key={i}>
                      <td>{b.question}</td>
                      <td className="small">{RULES[b.rule] || b.rule}</td>
                      <td className="small">{CHANNELS[b.channel]}</td>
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
        <Split title="Languages" data={data.languages} labels={LANGS} />
        <Split title="Where questions come from" data={data.channels} labels={CHANNELS} />
      </div>
    </div>
  );
}
