// The builder's run console: ask a question, then follow the run as the api reports it. Every line is a
// real Server-Sent Event from POST /pipeline/run (stage changes, tool calls and results, fallbacks,
// errors), stamped with the time it arrived. Token events are shown as the streaming answer instead.
import Icon from "../Icon.jsx";
import AnswerCard from "../AnswerCard.jsx";
import ApprovalCard from "../ApprovalCard.jsx";
import { secs } from "../format.js";
import { t, useLang } from "../i18n/index.js";
import { kindLabel } from "./PipelineNode.jsx";

const stageLabel = (st) => kindLabel(st, st);
const statusWord = (s) => { const k = `builder.status.${s}`; const v = t(k); return v === k ? s : v; };

function describe(ev) {
  switch (ev.type) {
    case "stage": {
      const name = stageLabel(ev.stage);
      if (ev.stage === "router" && ev.status === "done" && ev.detail?.route) return t("runlog.chose", { name, route: ev.detail.route, why: ev.detail.why });
      if (ev.stage === "agent" && ev.status === "done" && ev.detail?.retrieval) {
        const r = ev.detail.retrieval;
        return t("runlog.searched", { name, list: r.searched.join(", "), n: r.relevant });
      }
      if (ev.status === "blocked") return t("runlog.blocked", { name, reason: ev.detail?.reason || t("runlog.refused") });
      return `${name} · ${statusWord(ev.status)}${ev.ms !== undefined && ev.status !== "running" ? ` · ${secs(ev.ms)}` : ""}`;
    }
    case "agent_step": return `${t("runlog.step", { n: ev.step })}: ${ev.action === "search" ? t("runlog.search", { q: ev.query, n: ev.passages ?? 0 }) : ev.action === "tool" ? t("runlog.use", { tool: ev.tool }) : ev.action === "delegate" ? t("runlog.delegate", { task: ev.task }) : t("answer.stepAnswer")}${ev.thought ? ` (${ev.thought})` : ""}`;
    case "tool_call": return t("runlog.called", { node: ev.node_id, call: `${ev.tool}(${JSON.stringify(ev.args)})` });
    case "tool_result": return ev.ok ? t("runlog.returned", { node: ev.node_id, out: ev.output.length > 90 ? `${ev.output.slice(0, 90)}…` : ev.output }) : t("runlog.failed", { node: ev.node_id, error: ev.error });
    case "fallback": return t("runlog.fallback", { from: ev.from, code: ev.code, to: ev.to });
    case "approval_required": return t("runlog.waits", { node: ev.node_id, call: `${ev.tool}(${JSON.stringify(ev.args)})` });
    case "approval_result": return t(`approval.${ev.decision === "approved" ? "approved" : ev.decision === "timeout" ? "timeout" : "denied"}`);
    case "budget": return ev.message;
    case "token_reset": return t("runlog.reset", { model: ev.model, code: ev.code });
    case "error": return `${ev.stage}: ${ev.message}`;
    case "result": return t("runlog.ready");
    default: return ev.type;
  }
}

function tone(ev) {
  if (ev.type === "error" || (ev.type === "tool_result" && !ev.ok) || ev.status === "blocked") return "err";
  if (ev.type === "fallback" || ev.type === "token_reset" || ev.status === "skipped" || ev.type === "approval_required" || ev.type === "budget") return "warn";
  if (ev.type === "approval_result") return ev.decision === "approved" ? "ok" : "err";
  if (ev.status === "running" || ev.type === "tool_call") return "running";
  return "ok";
}

export default function RunConsole({ question, setQuestion, onRun, busy, log, streamed, result, toolCalls, runError, agentInfo, inputRef, approvals = [], onStop, chat = [], onClearChat }) {
  useLang(); // re-render when the language changes
  return (
    <div className="run-console">
      {chat.length > 0 && (
        <div className="test-chat" aria-label={t("runlog.testChat")}>
          <div className="test-chat-head">
            <span className="section-label">{t("runlog.testChat")} <span className="muted">({chat.length})</span></span>
            <button type="button" className="btn ghost btn-xs" onClick={onClearChat} disabled={busy}>{t("runlog.clearChat")}</button>
          </div>
          {chat.map((c, i) => (
            <div key={i} className="test-turn">
              <p className="test-q">{c.question}</p>
              <AnswerCard result={c.result} toolCalls={c.tools} />
            </div>
          ))}
          <p className="muted small">{t("runlog.followUp")}</p>
        </div>
      )}
      <form className="run-form" onSubmit={onRun}>
        <label htmlFor="run-q" className="field-label">{t("analytics.question")}</label>
        <textarea id="run-q" ref={inputRef} value={question} rows={3}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) onRun(e); }}
          placeholder={t("runlog.placeholder")} />
        <div className="run-form-row">
          <span className="muted small">{agentInfo}</span>
          {busy ? (
            <button type="button" className="btn stop-btn" onClick={onStop}><span className="stop-square" /> {t("runlog.stop")}</button>
          ) : (
            <button className="btn primary" disabled={!question.trim()}><Icon name="play" size={14} /> {t("db.run")}</button>
          )}
        </div>
      </form>

      {runError && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {runError}</p>}

      {approvals.map((a) => <ApprovalCard key={a.ask.approval_id} ask={a.ask} decision={a.decision} />)}

      {(busy || result || streamed) && (
        <div className="run-answer">
          <div className="section-label">{t("evals.answer")}</div>
          <AnswerCard streamed={streamed} result={result} busy={busy} toolCalls={toolCalls} />
        </div>
      )}

      {log.length > 0 && (
        <details className="event-log" open={busy && !streamed && !result}>
          <summary className="section-label">{t("runlog.events")} <span className="muted">({log.length})</span></summary>
          <ol>
            {log.map((e, i) => (
              <li key={i} className={`ev ${tone(e.ev)}`}>
                <span className="ev-time mono">{secs(e.t)}</span>
                <span className="ev-dot" />
                <span className="ev-text">{describe(e.ev)}</span>
              </li>
            ))}
          </ol>
        </details>
      )}

      {!busy && !result && !log.length && !chat.length && (
        <div className="empty small-empty">
          <Icon name="sparkle" size={22} />
          <p>{t("runlog.empty")}</p>
          <div className="suggestions">
            {["What is the refund policy?",
              "My lab test cost Rs. 1200 and I cancelled before the sample was collected. How much will I get back?",
              "What is the status of order ORD-1002?",
              "Please cancel order ORD-1001."].map((q) => (
              <button key={q} type="button" className="suggestion" onClick={() => setQuestion(q)}>{q}</button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
