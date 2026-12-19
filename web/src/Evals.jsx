// Task 3 (R2): the evaluation dashboard. Pick an agent, run an evaluation (the api writes test questions from the
// agent's own documents and answers them through the real pipeline), watch it progress, then read four scores
// against the targets (accuracy >= 80%, faithfulness >= 0.85, refusals, Telugu retrieval) and every question with
// its answer and verdict. Only an agent's editors (builder / admin) can run or read evaluations.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";

const pct = (x) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
const when = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
const KIND = { covered: "In documents", uncovered: "Not in documents", telugu: "Telugu" };

function Metric({ label, value, target, pass, hint }) {
  const tone = pass === undefined ? "" : pass ? "ok" : "err";
  return (
    <div className={`card eval-metric ${tone}`}>
      <span className="muted small">{label}</span>
      <strong className="eval-value">{value}</strong>
      {target && <span className={`pill ${pass ? "ok" : "err"}`}>{pass ? <Icon name="check" size={12} /> : <Icon name="x" size={12} />} Target {target}</span>}
      {hint && <span className="muted small">{hint}</span>}
    </div>
  );
}

function Verdict({ r }) {
  if (r.kind === "telugu") return r.retrieved_ok
    ? <span className="pill ok"><Icon name="check" size={12} /> Found</span>
    : <span className="pill err"><Icon name="x" size={12} /> Missed</span>;
  if (r.kind === "uncovered") return r.refused
    ? <span className="pill ok"><Icon name="check" size={12} /> Refused</span>
    : <span className="pill err"><Icon name="x" size={12} /> Answered</span>;
  if (r.correct === true) return <span className="pill ok"><Icon name="check" size={12} /> Correct</span>;
  if (r.correct === false) return <span className="pill err"><Icon name="x" size={12} /> {r.refused ? "Refused" : "Wrong"}</span>;
  return <span className="pill idle">Not judged</span>;
}

function Results({ results }) {
  const [filter, setFilter] = useState("all");
  const shown = results.filter((r) => filter === "all" || r.kind === filter);
  return (
    <div className="card eval-results">
      <div className="card-head">
        <h3>Every question</h3>
        <select className="select-sm push" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Show questions">
          <option value="all">All ({results.length})</option>
          {Object.entries(KIND).map(([k, l]) => <option key={k} value={k}>{l} ({results.filter((r) => r.kind === k).length})</option>)}
        </select>
      </div>
      <div className="table-wrap">
        <table className="table eval-table">
          <thead><tr><th>Question</th><th>Expected</th><th>Answer</th><th>Result</th></tr></thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.case}>
                <td>
                  <span className="pill idle small">{KIND[r.kind]}</span>
                  <div>{r.question}</div>
                  {r.english && <div className="muted small">{r.english}</div>}
                </td>
                <td className="small">{r.kind === "covered" ? r.reference
                  : r.kind === "telugu" ? <>Passage: {r.file}{r.page ? ` p.${r.page}` : ""}</>
                    : <span className="muted">Should say “I don’t know”</span>}</td>
                <td className="small">
                  {r.kind === "telugu" ? <span className="muted">Top {r.retrieved?.length || 0}: {r.retrieved?.join(", ")}</span> : (
                    <>
                      <div>{r.answer || <span className="muted">{r.error || "No answer"}</span>}</div>
                      {r.citations?.length > 0 && <div className="muted">Cited: {r.citations.join(", ")}</div>}
                    </>
                  )}
                </td>
                <td className="small">
                  <Verdict r={r} />
                  {r.faithfulness !== null && r.faithfulness !== undefined && <div className="muted">Faithful {r.faithfulness.toFixed(2)}</div>}
                  {r.ms !== null && r.ms !== undefined && <div className="muted">{(r.ms / 1000).toFixed(1)} s</div>}
                  {r.reason && r.kind === "covered" && <div className="muted">{r.reason}</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function Evals({ project }) {
  const [agents, setAgents] = useState(null);
  const [agentId, setAgentId] = useState("");
  const [history, setHistory] = useState({ runs: [] });
  const [run, setRun] = useState(null);
  const [error, setError] = useState("");
  const timer = useRef(null);

  useEffect(() => {
    api(`/graphs?project_id=${project.id}`).then((list) => {
      const mine = list.filter((a) => a.can_edit);
      setAgents(mine);
      if (mine.length) setAgentId((cur) => cur || String(mine[0].id));
    }).catch((e) => { setAgents([]); setError(e.message); });
  }, [project.id]);

  const openRun = useCallback(async (id) => {
    clearTimeout(timer.current);
    try {
      const r = await api(`/eval-runs/${id}`);
      setRun(r);
      if (r.status === "generating" || r.status === "running") timer.current = setTimeout(() => openRun(id), 2000);
      else api(`/graphs/${r.graph_id}/evals`).then(setHistory).catch(() => {});
    } catch (e) { setError(e.message); }
  }, []);

  useEffect(() => {
    clearTimeout(timer.current);
    setRun(null); setError("");
    if (!agentId) return;
    api(`/graphs/${agentId}/evals`).then((h) => { setHistory(h); if (h.runs[0]) openRun(h.runs[0].id); })
      .catch((e) => setError(e.message));
    return () => clearTimeout(timer.current);
  }, [agentId, openRun]);

  const start = async (setId) => {
    setError("");
    try {
      const { run_id } = await api(`/graphs/${agentId}/evals`, { method: "POST", body: setId ? { set_id: setId } : {} });
      openRun(run_id);
    } catch (e) { setError(e.message); }
  };

  const busy = run && (run.status === "generating" || run.status === "running");
  const m = run?.metrics;
  return (
    <div className="page-pad eval-page">
      <div className="card">
        <div className="card-head"><h3><Icon name="check" size={16} /> Evaluate an agent</h3></div>
        <p className="muted">BharatAgent writes test questions from the agent's own documents, asks them through the real
          pipeline, and scores the answers: <strong>accuracy</strong> (a second model checks each answer against the
          document), <strong>faithfulness</strong> (share of sentences backed by the cited passage), <strong>refusals</strong> for
          questions the documents don't cover, and <strong>Telugu retrieval</strong> (does a Telugu question find the right English passage?).</p>
        {agents && agents.length === 0 && <p className="note">You can evaluate agents you can edit. Create one in Agents first.</p>}
        {agents?.length > 0 && (
          <div className="row-wrap">
            <select value={agentId} onChange={(e) => setAgentId(e.target.value)} aria-label="Agent to evaluate">
              {agents.map((a) => <option key={a.id} value={a.id}>#{a.id} · {a.name}</option>)}
            </select>
            <button className="btn primary" onClick={() => start(null)} disabled={busy || !agentId}>
              {busy ? <span className="spinner" /> : <Icon name="play" size={14} />} Run evaluation
            </button>
            {run?.set_id && !busy && (
              <button className="btn" onClick={() => start(run.set_id)} title="Ask the same questions again, e.g. after changing the agent">
                <Icon name="refresh" size={14} /> Re-run same questions
              </button>
            )}
          </div>
        )}
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      </div>

      {run && busy && (
        <div className="card eval-progress" aria-live="polite">
          <strong>{run.status === "generating" ? "Writing test questions from the agent's documents…" : `Answering question ${run.done} of ${run.total}…`}</strong>
          <div className="eval-bar"><span style={{ width: `${run.total ? (100 * run.done) / run.total : 5}%` }} /></div>
          <span className="muted small">Free models allow about 30 calls a minute, so a full run takes a few minutes. You can leave this page.</span>
        </div>
      )}
      {run?.status === "failed" && <p className="note warn"><Icon name="alert" size={13} /> This evaluation stopped: {run.error}</p>}

      {m && (
        <>
          <div className="eval-metrics">
            <Metric label="Accuracy" value={pct(m.accuracy)} target={`≥ ${pct(m.targets.accuracy)}`} pass={m.passed.accuracy}
              hint={`${m.accuracy_n} questions the documents answer`} />
            <Metric label="Faithfulness" value={m.faithfulness === null ? "—" : m.faithfulness.toFixed(2)}
              target={`≥ ${m.targets.faithfulness}`} pass={m.passed.faithfulness} hint="sentences backed by the cited passage" />
            <Metric label="Refused when not in documents" value={pct(m.refusal_rate)} hint={`${m.refusal_n} questions the documents don't answer`} />
            <Metric label="Telugu → English passage" value={`${m.telugu_hits} / ${m.telugu_total}`} hint="right passage in the top 5" />
            <Metric label="Median answer time" value={m.ms_p50 === null ? "—" : `${(m.ms_p50 / 1000).toFixed(1)} s`} hint="target under 5 s" />
          </div>
          <p className="muted small">Run #{run.id} · {when(run.started_at)} · answered by {run.model}{run.judge ? ` · judged by ${run.judge}` : ""}</p>
        </>
      )}
      {run?.results?.length > 0 && <Results results={run.results} />}

      {history.runs.length > 1 && (
        <div className="card">
          <div className="card-head"><h3>Earlier runs</h3></div>
          <ul className="eval-history">
            {history.runs.map((h) => (
              <li key={h.id}>
                <button type="button" className={`linkish ${run?.id === h.id ? "on" : ""}`} onClick={() => openRun(h.id)}>
                  #{h.id} · {when(h.started_at)} · {h.status === "done" && h.metrics
                    ? `accuracy ${pct(h.metrics.accuracy)}, faithfulness ${h.metrics.faithfulness ?? "—"}, Telugu ${h.metrics.telugu_hits}/${h.metrics.telugu_total}`
                    : h.status}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
