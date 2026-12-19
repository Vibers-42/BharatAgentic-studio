// Task 3 (R2): the evaluation dashboard. Pick an agent, run an evaluation (the api writes test questions from the
// agent's own documents and answers them through the real pipeline), watch it progress, then read four scores
// against the targets (accuracy >= 80%, faithfulness >= 0.85, refusals, Telugu retrieval) and every question with
// its answer and verdict. Only an agent's editors (builder / admin) can run or read evaluations.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";
import { locale, t, useLang } from "./i18n/index.js";

const pct = (x) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
const when = (iso) => new Date(iso).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });
const KINDS = ["covered", "uncovered", "telugu"];
const kind = (k) => t(`evals.kind.${k}`);

function Metric({ label, value, target, pass, hint }) {
  const tone = pass === undefined ? "" : pass ? "ok" : "err";
  return (
    <div className={`card eval-metric ${tone}`}>
      <span className="muted small">{label}</span>
      <strong className="eval-value">{value}</strong>
      {target && <span className={`pill ${pass ? "ok" : "err"}`}>{pass ? <Icon name="check" size={12} /> : <Icon name="x" size={12} />} {t("evals.target", { target })}</span>}
      {hint && <span className="muted small">{hint}</span>}
    </div>
  );
}

function Verdict({ r }) {
  if (r.kind === "telugu") return r.retrieved_ok
    ? <span className="pill ok"><Icon name="check" size={12} /> {t("evals.found")}</span>
    : <span className="pill err"><Icon name="x" size={12} /> {t("evals.missed")}</span>;
  if (r.kind === "uncovered") return r.refused
    ? <span className="pill ok"><Icon name="check" size={12} /> {t("evals.refused")}</span>
    : <span className="pill err"><Icon name="x" size={12} /> {t("evals.answeredAnyway")}</span>;
  if (r.correct === true) return <span className="pill ok"><Icon name="check" size={12} /> {t("evals.correct")}</span>;
  if (r.correct === false) return <span className="pill err"><Icon name="x" size={12} /> {r.refused ? t("evals.refused") : t("evals.wrong")}</span>;
  return <span className="pill idle">{t("evals.notJudged")}</span>;
}

function Results({ results }) {
  const [filter, setFilter] = useState("all");
  const shown = results.filter((r) => filter === "all" || r.kind === filter);
  return (
    <div className="card eval-results">
      <div className="card-head">
        <h3>{t("evals.every")}</h3>
        <select className="select-sm push" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label={t("evals.show")}>
          <option value="all">{t("evals.all", { n: results.length })}</option>
          {KINDS.map((k) => <option key={k} value={k}>{kind(k)} ({results.filter((r) => r.kind === k).length})</option>)}
        </select>
      </div>
      <div className="table-wrap">
        <table className="table eval-table">
          <thead><tr><th>{t("evals.question")}</th><th>{t("evals.expected")}</th><th>{t("evals.answer")}</th><th>{t("evals.result")}</th></tr></thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.case}>
                <td>
                  <span className="pill idle small">{kind(r.kind)}</span>
                  <div>{r.question}</div>
                  {r.english && <div className="muted small">{r.english}</div>}
                </td>
                <td className="small">{r.kind === "covered" ? r.reference
                  : r.kind === "telugu" ? <>{t("evals.passage")}: {r.file}{r.page ? ` p.${r.page}` : ""}</>
                    : <span className="muted">{t("evals.shouldRefuse")}</span>}</td>
                <td className="small">
                  {r.kind === "telugu" ? <span className="muted">{t("evals.top", { n: r.retrieved?.length || 0 })}: {r.retrieved?.join(", ")}</span> : (
                    <>
                      <div>{r.answer || <span className="muted">{r.error || t("evals.noAnswer")}</span>}</div>
                      {r.citations?.length > 0 && <div className="muted">{t("evals.cited")}: {r.citations.join(", ")}</div>}
                    </>
                  )}
                </td>
                <td className="small">
                  <Verdict r={r} />
                  {r.faithfulness !== null && r.faithfulness !== undefined && <div className="muted">{t("evals.faithful", { n: r.faithfulness.toFixed(2) })}</div>}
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

const METRIC_LABEL = { accuracy: "evals.accuracy", faithfulness: "evals.faithfulness", refusal_rate: "evals.refusals",
  telugu_hits: "evals.telugu", ms_p50: "evals.median" };
const showMetric = (name, v) => v === null || v === undefined ? "—"
  : name === "accuracy" || name === "refusal_rate" ? pct(v) : name === "ms_p50" ? `${(v / 1000).toFixed(1)} s`
    : name === "faithfulness" ? v.toFixed(2) : String(v);
const showDelta = (name, d) => d === null || d === 0 ? "=" : (d > 0 ? "+" : "−")
  + (name === "accuracy" || name === "refusal_rate" ? `${Math.round(Math.abs(d) * 1000) / 10} pts`
    : name === "ms_p50" ? `${(Math.abs(d) / 1000).toFixed(1)} s` : name === "faithfulness" ? Math.abs(d).toFixed(2) : Math.abs(d));

function Compare({ data, onClose }) {
  return (
    <div className="card" aria-live="polite">
      <div className="card-head">
        <h3>{t("evals.compareTitle", { a: data.a.id, b: data.b.id })}</h3>
        <button className="btn ghost" onClick={onClose}>{t("common.close")}</button>
      </div>
      <table className="table compare-table">
        <thead><tr><th>{t("evals.compareScore")}</th><th>#{data.a.id}</th><th>#{data.b.id}</th><th>{t("evals.compareChange")}</th></tr></thead>
        <tbody>
          {data.metrics.map((m) => (
            <tr key={m.name}>
              <td>{t(METRIC_LABEL[m.name])}</td><td>{showMetric(m.name, m.a)}</td><td>{showMetric(m.name, m.b)}</td>
              <td className={m.better === true ? "delta-good" : m.better === false ? "delta-bad" : "muted"}>{showDelta(m.name, m.delta)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!data.same_questions ? <p className="muted small">{t("evals.compareOtherSet")}</p>
        : data.changes.length === 0 ? <p className="muted small">{t("evals.compareNoChange")}</p> : (
          <>
            <h4>{t("evals.compareChanged", { n: data.changes.length })}</h4>
            <ul className="compare-changes">
              {data.changes.map((c) => (
                <li key={`${c.kind}-${c.case}`} className={c.better === true ? "delta-good" : c.better === false ? "delta-bad" : ""}>
                  <strong>{c.better === true ? "▲" : c.better === false ? "▼" : "•"} {c.question}</strong>
                  <span className="muted small block">{t(`evals.verdict.${c.a}`)} → {t(`evals.verdict.${c.b}`)}</span>
                </li>
              ))}
            </ul>
          </>
        )}
    </div>
  );
}

export default function Evals({ project }) {
  useLang(); // re-render when the language changes
  const [agents, setAgents] = useState(null);
  const [agentId, setAgentId] = useState("");
  const [history, setHistory] = useState({ runs: [] });
  const [run, setRun] = useState(null);
  const [error, setError] = useState("");
  const [comparison, setComparison] = useState(null);
  const timer = useRef(null);
  const compareWith = async (older) => {
    try { setComparison(await api(`/eval-runs/${older}/compare/${run.id}`)); setError(""); }
    catch (e) { setError(e.message); }
  };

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
        <div className="card-head"><h3><Icon name="check" size={16} /> {t("evals.title")}</h3></div>
        <p className="muted">{t("evals.intro")}</p>
        {agents && agents.length === 0 && <p className="note">{t("evals.noAgents")}</p>}
        {agents?.length > 0 && (
          <div className="row-wrap">
            <select value={agentId} onChange={(e) => setAgentId(e.target.value)} aria-label={t("evals.agent")}>
              {agents.map((a) => <option key={a.id} value={a.id}>#{a.id} · {a.name}</option>)}
            </select>
            <button className="btn primary" onClick={() => start(null)} disabled={busy || !agentId}>
              {busy ? <span className="spinner" /> : <Icon name="play" size={14} />} {t("evals.run")}
            </button>
            {run?.set_id && !busy && (
              <button className="btn" onClick={() => start(run.set_id)} title={t("evals.rerunHint")}>
                <Icon name="refresh" size={14} /> {t("evals.rerun")}
              </button>
            )}
          </div>
        )}
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      </div>

      {run && busy && (
        <div className="card eval-progress" aria-live="polite">
          <strong>{run.status === "generating" ? t("evals.writing") : t("evals.answering", { done: run.done, total: run.total })}</strong>
          <div className="eval-bar"><span style={{ width: `${run.total ? (100 * run.done) / run.total : 5}%` }} /></div>
          <span className="muted small">{t("evals.slow")}</span>
        </div>
      )}
      {run?.status === "failed" && <p className="note warn"><Icon name="alert" size={13} /> {t("evals.stopped", { error: run.error })}</p>}

      {m && (
        <>
          <div className="eval-metrics">
            <Metric label={t("evals.accuracy")} value={pct(m.accuracy)} target={`≥ ${pct(m.targets.accuracy)}`} pass={m.passed.accuracy}
              hint={t("evals.accuracyHint", { n: m.accuracy_n })} />
            <Metric label={t("evals.faithfulness")} value={m.faithfulness === null ? "—" : m.faithfulness.toFixed(2)}
              target={`≥ ${m.targets.faithfulness}`} pass={m.passed.faithfulness} hint={t("evals.faithfulnessHint")} />
            <Metric label={t("evals.refusals")} value={pct(m.refusal_rate)} hint={t("evals.refusalsHint", { n: m.refusal_n })} />
            <Metric label={t("evals.telugu")} value={`${m.telugu_hits} / ${m.telugu_total}`} hint={t("evals.teluguHint")} />
            <Metric label={t("evals.median")} value={m.ms_p50 === null ? "—" : `${(m.ms_p50 / 1000).toFixed(1)} s`} hint={t("evals.medianHint")} />
          </div>
          <p className="muted small">{t("evals.runLine", { id: run.id, when: when(run.started_at), model: run.model })}{run.judge ? ` · ${t("evals.judgedBy", { judge: run.judge })}` : ""}</p>
        </>
      )}
      {comparison && comparison.b.id === run?.id && <Compare data={comparison} onClose={() => setComparison(null)} />}
      {run?.results?.length > 0 && <Results results={run.results} />}

      {history.runs.length > 1 && (
        <div className="card">
          <div className="card-head"><h3>{t("evals.earlier")}</h3></div>
          <ul className="eval-history">
            {history.runs.map((h) => (
              <li key={h.id}>
                <button type="button" className={`linkish ${run?.id === h.id ? "on" : ""}`} onClick={() => openRun(h.id)}>
                  #{h.id} · {when(h.started_at)} · {h.status === "done" && h.metrics
                    ? t("evals.historyLine", { acc: pct(h.metrics.accuracy), faith: h.metrics.faithfulness ?? "—", hits: h.metrics.telugu_hits, total: h.metrics.telugu_total })
                    : t(`evals.status.${h.status}`)}
                </button>
                {run?.status === "done" && h.id !== run.id && h.status === "done" && (
                  <button type="button" className="btn ghost btn-xs" onClick={() => compareWith(h.id)}
                    title={t("evals.compareHint", { a: h.id, b: run.id })}>{t("evals.compare")}</button>)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
