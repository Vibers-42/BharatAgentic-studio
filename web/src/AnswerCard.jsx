// Shows one answer: the text as it streams, then the checked final answer with [n] markers as links to
// their citations, the tool calls the agent made, the model that answered (and any fallback), token
// counts (actual or estimated), the estimated cost, and the same tokens priced on the other models.
// Costs are estimates from prices.json, not a bill.
import { useState } from "react";
import { inr, secs, splitCitations, usd, toolArgs } from "./format.js";
import { ResultTable } from "./Databases.jsx";
import Icon from "./Icon.jsx";
import SpeakButton from "./SpeakButton.jsx";
import { t } from "./i18n/index.js";

function costText(cost) {
  if (!cost) return null;
  if (!cost.api_fee) return cost.local_compute_ms == null ? t("answer.noApiCost") : `${t("answer.noApiCost")} · ${secs(cost.local_compute_ms)}`;
  if (!cost.priced) return t("answer.noPrice");
  return `${inr(cost.inr)} est. (${usd(cost.usd)})`;
}

function comparisonText(rows, used) {
  const parts = rows
    .filter((r) => r.model !== used)
    .map((r) => {
      if (!r.api_fee) return `free locally (${r.label})`;
      if (!r.priced) return `${r.label}: no published price`;
      return `${inr(r.inr)} on ${r.label}`;
    });
  return parts.length ? `Same tokens: ${parts.join(" · ")}.` : null;
}

function AnswerText({ text, citations, onCite, active }) {
  const known = new Set((citations || []).map((c) => c.n));
  return (
    <p className="answer-text" lang="und">
      {splitCitations(text).map((p, i) =>
        p.text !== undefined ? <span key={i}>{p.text}</span> : known.has(p.cite) ? (
          <button key={i} type="button" className={`cite-chip${active === p.cite ? " on" : ""}`}
            onClick={() => onCite(p.cite)} aria-label={t("answer.showCitation", { n: p.cite })}>{p.cite}</button>
        ) : <span key={i} className="cite-chip dead">{p.cite}</span>)}
    </p>
  );
}

export function ToolCalls({ calls }) {
  if (!calls?.length) return null;
  return (
    <ul className="tool-calls" aria-label={t("answer.toolCalls")}>
      {calls.map((c, i) => (
        <li key={i} className={c.pending ? "pending" : c.ok ? "ok" : "err"}>
          <Icon name={c.tool === "calculator" ? "calculator" : c.tool?.startsWith("sql_") ? "database" : "mcp"} size={14} />
          <span className="mono">{c.tool?.startsWith("sql_") ? c.tool : `${c.tool}(${toolArgs(c.args)})`}</span>
          {c.pending ? <span className="muted">{t("answer.running")}</span> : c.ok ? (
            <span className="tool-out mono" title={c.output}>→ {c.tool === "calculator" ? c.output.split(" = ").pop() : t("answer.resultReturned")}</span>
          ) : <span className="tool-out err" title={c.error}>✕ {c.error}</span>}
          {c.ms !== undefined && <span className="muted small">{secs(c.ms)}</span>}
          {c.tool?.startsWith("sql_") && c.args?.sql && (
            <details className="sql-detail" open={!!c.table}>
              <summary>{t("answer.sqlRows")}</summary>
              <pre className="mono sql-code">{c.args.sql}</pre>
              {c.table && <ResultTable {...c.table} />}
            </details>
          )}
        </li>
      ))}
    </ul>
  );
}

// Model-driven agent: each step the model chose (what it searched for, which tool it used), in order.
export function AgentSteps({ steps }) {
  if (!steps?.length) return null;
  return (
    <details className="agent-steps" open>
      <summary>{t("answer.agentSteps")}</summary>
      <ol>
        {steps.map((s) => (
          <li key={s.step} className={`step-${s.action}${s.sub ? " sub-step" : ""}`}>
            <Icon name={s.action === "search" ? "knowledge" : s.action === "tool" ? "tool" : s.action === "delegate" ? "agent" : "check"} size={13} />
            <span>
              {s.action === "search" && <>{t("answer.stepSearch")} <q className="mono">{s.query}</q>
                {s.passages !== undefined && <span className="muted small"> · {t("answer.stepPassages", { n: s.passages })}</span>}</>}
              {s.action === "tool" && <>{t("answer.stepTool")} <span className="mono">{s.tool}({toolArgs(s.args)})</span></>}
              {s.action === "answer" && (s.sub ? t("answer.stepSubDone", { n: s.sub }) : t("answer.stepAnswer"))}
              {s.action === "delegate" && <>{s.subagent ? t("answer.stepDelegate", { n: s.subagent }) : t("answer.stepNoSub")} <q>{s.task}</q></>}
              {s.repeated && <span className="muted small"> · {t("answer.stepRepeated")}</span>}
              {s.thought && <span className="step-thought muted small">{s.thought}</span>}
            </span>
          </li>
        ))}
      </ol>
    </details>
  );
}

export default function AnswerCard({ streamed, result, busy, toolCalls, steps, language }) {
  const [active, setActive] = useState(null);
  if (!result && !streamed && !busy) return null;

  if (!result) {
    return (
      <div className="answer" aria-live="polite" aria-busy="true">
        <AgentSteps steps={steps} />
        <ToolCalls calls={toolCalls} />
        {streamed ? <p className="answer-text streaming">{streamed}<span className="caret" /></p> : (
          <div className="thinking"><span className="dots"><i /><i /><i /></span> {t("common.workingOnIt")}</div>
        )}
      </div>
    );
  }

  const used = result.model?.split(":")[0];
  const removed = result.claims?.filter((c) => c.verdict !== "supported") || [];
  let verdict = null;
  if (result.blocked) verdict = <span className="pill err"><Icon name="guardrails" size={12} /> {t("answer.blocked")}</span>;
  else if (result.supported && result.partial) verdict = <span className="pill warn"><Icon name="check" size={12} /> {t("answer.partial")}</span>;
  else if (result.supported) verdict = <span className="pill ok"><Icon name="check" size={12} /> {t("answer.cited")}</span>;
  else if (result.grounded) verdict = <span className="pill warn"><Icon name="alert" size={12} /> {t("answer.noSource")}</span>;
  else verdict = <span className="pill idle">{t("answer.notFromSources")}</span>;

  return (
    <div className="answer" aria-live="polite">
      <AgentSteps steps={result.steps} />
      <ToolCalls calls={result.tool_calls} />
      <AnswerText text={result.answer || ""} citations={result.citations} onCite={(n) => setActive(active === n ? null : n)} active={active} />
      {!result.blocked && <SpeakButton text={result.answer} language={result.language || language} />}{/* Task 6 */}

      {result.citations?.length > 0 && (
        <ol className="citations">
          {result.citations.map((c) => (
            <li key={c.n} className={active === c.n ? "on" : ""}>
              <button type="button" className="citation-head" onClick={() => setActive(active === c.n ? null : c.n)}
                aria-expanded={active === c.n}>
                <span className="cite-chip static">{c.n}</span>
                <Icon name={c.file?.endsWith("(tool)") ? "tool" : c.origin ? "url" : "pdf"} size={14} />
                <span className="citation-file">{c.file}</span>
                <span className="muted small">{c.page ? t("answer.page", { page: c.page }) : ""}{t("answer.chunk", { n: c.chunk })}</span>
              </button>
              {active === c.n && (
                <div className="citation-body">
                  <blockquote>{c.snippet}…</blockquote>
                  {c.origin && <a href={c.origin} target="_blank" rel="noreferrer" className="small"><Icon name="link" size={12} /> {t("answer.openSource")}</a>}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}

      <div className="answer-meta">
        {verdict}
        {result.model && <span className="pill"><Icon name={result.cost?.api_fee === false ? "cpu" : "cloud"} size={12} /> {result.model}</span>}
        {result.local_only && <span className="pill ok"><Icon name="lock" size={12} /> {t("answer.localOnly")}</span>}
        {result.fallback && <span className="pill warn">{t("answer.fallbackFrom", { from: result.fallback.from, code: result.fallback.code })}</span>}
        {result.usage && (
          <span className="pill" title={t("answer.tokensTitle")}>
            {t("answer.tokens", { inp: result.usage.input_tokens.toLocaleString(), out: result.usage.output_tokens.toLocaleString() })}{result.usage.estimated ? t("answer.est") : ""}
          </span>
        )}
        {result.cost && <span className="pill">{costText(result.cost)}</span>}
        {result.response_ms !== null && result.response_ms !== undefined && <span className="pill"><Icon name="clock" size={12} /> {secs(result.response_ms)}</span>}
        {result.language && <span className="pill">{{ en: "English", te: "తెలుగు", hi: "हिन्दी" }[result.language] || result.language}</span>}
      </div>

      {result.model_note && <p className="note">{result.model_note}</p>}
      {removed.length > 0 && (
        <details className="note warn">
          <summary>{t("answer.removed", { n: removed.length })}</summary>
          <ul>{removed.map((c) => <li key={c.sentence}>“{c.sentence}” — {c.reason}</li>)}</ul>
        </details>
      )}
      {result.warnings?.map((w) => <p key={w} className="note warn"><Icon name="alert" size={13} /> {w}</p>)}
      {result.masked?.length > 0 && (
        <p className="note"><Icon name="lock" size={13} /> {t("answer.masked", { kinds: result.masked.join(", ") })}</p>
      )}{/* Task 4 */}
      {result.cost && result.comparison?.length > 0 && (
        <p className="note muted">{comparisonText(result.comparison, used)} {t("answer.estimates")}</p>
      )}
    </div>
  );
}
