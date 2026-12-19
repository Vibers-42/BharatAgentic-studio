// Project chat. Ask the project's knowledge directly (every ready source of the project) or one of its shared
// agents. Conversations are saved by the api, are private to you, and a follow-up question sees the last few
// messages. The answer streams in from the real pipeline events; the stored message keeps the model that really
// answered, citations, tool calls, tokens and cost. A local-only project only offers local models (and the api
// refuses cloud models for it anyway).
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import { useConfirm } from "./App.jsx";
import ApprovalCard from "./ApprovalCard.jsx";
import AnswerCard from "./AnswerCard.jsx";
import { STAGES } from "./graph.js";
import Icon from "./Icon.jsx";
import { runPipeline } from "./sse.js";
import { t, useLang } from "./i18n/index.js";

const translateNotice = t;

const LANGUAGES = [["", null], ["en", "English"], ["te", "తెలుగు · Telugu"], ["hi", "हिन्दी · Hindi"]];

function Stepper({ stages }) {
  return (
    <ol className="stepper" aria-label={t("chat.stages")}>
      {STAGES.map(([id, stage]) => <li key={id} className={`step ${stages[stage] || "idle"}`}><i />{t(`chat.${stage}`)}</li>)}
    </ol>
  );
}

// The api's "I don't know" sentences (rag/prompt.py DONT_KNOW): a searched question with no supporting source.
const DONT_KNOW = ["I don't know based on the connected sources.", "కనెక్ట్ చేసిన మూలాల ఆధారంగా నాకు ఈ సమాచారం తెలియదు.",
  "जुड़े हुए स्रोतों के आधार पर मुझे यह जानकारी नहीं पता।", "Connect chesina sources lo ee samaachaaram naaku teliyadu.",
  "Jude hue sources ke aadhaar par mujhe yeh jaankari nahi pata."];

// A stored assistant message in the shape AnswerCard shows. A cited answer came from the sources; an "I don't know"
// came from searching them and finding nothing; anything else (a greeting, the app describing itself) did not use them.
function asResult(m) {
  const local = (m.model || "").startsWith("local");
  const cited = (m.citations || []).length > 0;
  return {
    answer: m.content, citations: m.citations || [], tool_calls: m.tool_calls || [], model: m.model, fallback: m.fallback,
    supported: cited, grounded: cited || DONT_KNOW.includes((m.content || "").trim()), blocked: false,
    usage: m.input_tokens != null ? { input_tokens: m.input_tokens, output_tokens: m.output_tokens } : null,
    cost: m.model ? { usd: m.cost_usd, inr: m.cost_inr, priced: m.cost_usd != null, api_fee: !local, local_compute_ms: null } : null,
  };
}

function uuid() {
  return (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);
}

export default function Chat({ project }) {
  const { locale } = useLang();
  const [agents, setAgents] = useState([]);
  const [agentId, setAgentId] = useState("");     // "" = project knowledge chat
  const [models, setModels] = useState([]);
  const [model, setModel] = useState("groq");
  const [language, setLanguage] = useState("");
  const [localOnly, setLocalOnly] = useState(project.local_only);
  const [convs, setConvs] = useState(null);
  const [active, setActive] = useState(null);     // conversation with messages
  const [live, setLive] = useState(null);         // the answer being streamed
  const [question, setQuestion] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(null);
  const [ask, dialog] = useConfirm();
  const endRef = useRef(null);
  const abortRef = useRef(null);

  const loadConvs = useCallback(() => api(`/conversations?project_id=${project.id}`).then(setConvs).catch(() => setConvs([])), [project.id]);
  useEffect(() => {
    loadConvs();
    api(`/graphs?project_id=${project.id}`).then(setAgents).catch(() => setAgents([]));
    api("/models").then((d) => {
      setModels(d.models);
      if (d.local_only) setLocalOnly(true);
      // Start on a model that is set up: Groq first (fastest, answers in a few seconds), then Gemini, then the
      // local models. Local-only projects only ever use the local models.
      const ready = (k) => d.models.some((m) => m.key === k && m.ready);
      const order = d.local_only || project.local_only ? ["local", "local_small"] : ["groq", "gemini", "local", "local_small"];
      setModel((cur) => (ready(cur) && order.includes(cur) ? cur : order.find(ready) || cur));
    }).catch(() => {});
    return () => abortRef.current?.abort();
  }, [project.id, loadConvs]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [active, live]);

  const forcedLocal = project.local_only;
  const offLocal = forcedLocal || localOnly;
  // Only models that are set up are offered (no "not set up" entries in a demo); the current choice always stays.
  const visibleModels = models.filter((m) => (!offLocal || m.local) && (m.ready || m.key === model));
  useEffect(() => { if (offLocal && !models.find((m) => m.key === model)?.local) setModel("local"); }, [offLocal, models, model]);

  async function openConv(id) {
    setError("");
    try {
      const c = await api(`/conversations/${id}`);
      setActive(c);
      setAgentId(c.graph_id ? String(c.graph_id) : "");
    } catch (err) { setError(err.message); }
  }

  function newConv() { setActive(null); setLive(null); setError(""); }

  async function send(text) {
    const q = (text ?? question).trim();
    if (!q || live?.busy) return;
    setQuestion(""); setError("");
    let conv = active;
    try {
      if (!conv) {
        const created = await api("/conversations", { method: "POST", body: { project_id: project.id, graph_id: agentId ? Number(agentId) : null, title: q.slice(0, 80) } });
        conv = { ...created, messages: [], justCreated: true };
        setActive(conv);
        loadConvs();
      }
    } catch (err) { setError(err.message); return; }
    const turn = { question: q, stages: {}, streamed: "", result: null, tools: [], steps: [], notices: [], approvals: [], busy: true, error: "" };
    setLive(turn);
    const patch = (fn) => setLive((t) => (t ? { ...t, ...fn(t) } : t));
    abortRef.current = new AbortController();
    let refused = false;
    try {
      await runPipeline({ question: q, conversation_id: conv.id, request_id: uuid(), model, language: language || null, local_only: offLocal }, (ev) => {
        if (ev.type === "stage") patch((t) => ({ stages: { ...t.stages, [ev.stage]: ev.status } }));
        if (ev.type === "token") patch((t) => ({ streamed: t.streamed + ev.text }));
        if (ev.type === "token_reset") patch((t) => ({ streamed: "", notices: ev.code === "about_fallback" ? t.notices
          : [...t.notices, translateNotice("chat.partial", { model: ev.model })] }));
        if (ev.type === "budget") patch((t) => ({ notices: [...t.notices, ev.message] }));
        if (ev.type === "fallback") patch((t) => ({ notices: [...t.notices, translateNotice("chat.fallback", { from: ev.from, code: ev.code, to: ev.to })] }));
        if (ev.type === "agent_step") patch((t) => ({ steps: [...t.steps, ev] }));
        if (ev.type === "tool_call") patch((t) => ({ tools: [...t.tools, { node_id: ev.node_id, tool: ev.tool, args: ev.args, pending: true }] }));
        if (ev.type === "tool_result") patch((t) => ({ tools: [...t.tools.filter((x) => !(x.pending && x.node_id === ev.node_id)), ev] }));
        if (ev.type === "approval_required") patch((t) => ({ approvals: [...t.approvals, { ask: ev, decision: null }] }));
        if (ev.type === "approval_result") patch((t) => ({ approvals: t.approvals.map((x) => (x.ask.approval_id === ev.approval_id ? { ...x, decision: ev.decision } : x)) }));
        if (ev.type === "result") patch(() => ({ result: ev }));
        if (ev.type === "error") patch(() => ({ error: ev.code === "access_revoked" ? translateNotice("chat.revoked") : `${ev.code === "all_providers_failed" ? translateNotice("chat.noModel") : ""}${ev.message}` }));
      }, abortRef.current.signal);
    } catch (err) {
      if (err.name === "AbortError") patch((t) => ({ notices: [...t.notices, translateNotice("chat.stopped")] }));
      else { patch(() => ({ error: err.message })); refused = true; }
    }
    patch(() => ({ busy: false }));
    // A question refused before it started (spend limit, validation) is not stored, so keep it on screen with its
    // reason instead of reloading the conversation over it.
    if (refused) {
      if (conv.justCreated) {  // nothing was stored in it: remove it again, keep the refusal on screen
        try { await api(`/conversations/${conv.id}`, { method: "DELETE" }); } catch { /* keep it */ }
        setActive(null);
      }
      loadConvs();
      return;
    }
    try { setActive(await api(`/conversations/${conv.id}`)); setLive(null); loadConvs(); } catch { /* keep the live view */ }
  }

  const agent = agents.find((a) => String(a.id) === agentId);
  const copy = (text, id) => navigator.clipboard?.writeText(text).then(() => { setCopied(id); setTimeout(() => setCopied(null), 1500); });
  const messages = active?.messages || [];
  const pairs = [];
  for (let i = 0; i < messages.length; i += 1) {
    if (messages[i].role === "user") pairs.push({ q: messages[i], a: messages[i + 1]?.role === "assistant" ? messages[i + 1] : null });
  }

  return (
    <section className="chat-page with-history">
      <aside className="conv-list" aria-label={t("chat.yourConversations", { project: project.name })}>
        <button className="btn primary" onClick={newConv}><Icon name="plus" size={15} /> {t("chat.newConversation")}</button>
        <div className="section-label">{t("chat.yourConversations", { project: project.name })}</div>
        {convs === null ? <div className="skeleton-line" /> : convs.length === 0 ? <p className="muted small">{t("common.none")}</p> : (
          <ul className="list">
            {convs.map((c) => (
              <li key={c.id} className={`conv-item${active?.id === c.id ? " on" : ""}`}>
                <button className="list-btn" onClick={() => openConv(c.id)}><span><strong>{c.title}</strong>
                  <span className="muted small block">{c.graph_id ? agents.find((a) => a.id === c.graph_id)?.name || t("chat.agentFallback") : t("chat.projectKnowledge")} · {new Date(c.updated_at).toLocaleDateString(locale)}</span></span></button>
                <span className="conv-actions">
                  <button className="btn ghost icon-btn sm" aria-label={t("chat.rename")} title={t("chat.rename")} onClick={async () => {
                    const title = window.prompt(t("chat.newTitle"), c.title);
                    if (title?.trim()) { await api(`/conversations/${c.id}`, { method: "PATCH", body: { title } }); loadConvs(); }
                  }}><Icon name="newfile" size={13} /></button>
                  <button className="btn ghost icon-btn sm" aria-label={t("common.delete")} title={t("common.delete")} onClick={() => ask(t("chat.deleteConfirm", { title: c.title }), async () => {
                    await api(`/conversations/${c.id}`, { method: "DELETE" }); if (active?.id === c.id) newConv(); loadConvs();
                  })}><Icon name="trash" size={13} /></button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <div className="chat-main">
        <header className="chat-bar">
          <select value={agentId} onChange={(e) => { setAgentId(e.target.value); newConv(); }} aria-label={t("chat.askWhat")} className="select-agent" disabled={!!active}>
            <option value="">{t("chat.allSources")}</option>
            {agents.map((a) => <option key={a.id} value={a.id}>{t("chat.agentOption", { name: a.name })}</option>)}
          </select>
          <select value={model} onChange={(e) => setModel(e.target.value)} aria-label={t("chat.model")}>
            {(visibleModels.length ? visibleModels : [{ key: "local", label: "Qwen 3 14B (local)", local: true, ready: true }]).map((m) => (
              <option key={m.key} value={m.key}>{m.label}{m.local ? "" : t("chat.cloud")}{m.ready ? "" : t("chat.notSetUp")}</option>
            ))}
          </select>
          <select value={language} onChange={(e) => setLanguage(e.target.value)} aria-label={t("chat.answerLanguage")}>
            {LANGUAGES.map(([v, label]) => <option key={v} value={v}>{label || t("chat.autoLanguage")}</option>)}
          </select>
          <label className={`privacy-switch${offLocal ? " on" : ""}`} title={forcedLocal ? t("chat.localProject") : t("chat.localTitle")}>
            <input type="checkbox" role="switch" className="switch" checked={offLocal} disabled={forcedLocal} onChange={(e) => setLocalOnly(e.target.checked)} />
            <Icon name="lock" size={14} /> {forcedLocal ? t("chat.localOnlyProject") : t("chat.localOnly")}
          </label>
        </header>

        <div className="messages" aria-live="polite">
          {!active && !live ? (
            <div className="empty chat-empty">
              <span className="hero-icon"><Icon name="sparkle" size={28} /></span>
              <h2>{agent ? t("chat.askAgent", { name: agent.name }) : t("chat.askAbout", { project: project.name })}</h2>
              <p className="muted">{agent ? t("chat.fromAgent") : t("chat.fromProject")}</p>
              <div className="suggestions">
                {[t("chat.s1"), t("chat.s2"), t("chat.s3")].map((s) => (
                  <button key={s} className="suggestion" onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            </div>
          ) : (
            <>
              {pairs.map(({ q, a }) => (
                <div className="turn" key={q.id}>
                  <div className="msg user"><div className="bubble">{q.content}</div></div>
                  {a && (
                    <div className="msg bot">
                      <span className="avatar"><Icon name="agent" size={16} /></span>
                      <div className="bot-body">
                        {a.status === "error" ? <p className="inline-msg err"><Icon name="alert" size={14} /> {a.content}</p>
                          : <AnswerCard result={asResult(a)} language={language} />}
                        {a.status !== "error" && <button className="btn ghost sm copy-btn" onClick={() => copy(a.content, a.id)}>{copied === a.id ? t("common.copied") : t("chat.copy")}</button>}
                      </div>
                    </div>
                  )}
                </div>
              ))}
              {live && (
                <div className="turn">
                  <div className="msg user"><div className="bubble">{live.question}</div></div>
                  <div className="msg bot">
                    <span className="avatar"><Icon name="agent" size={16} /></span>
                    <div className="bot-body">
                      <div className="bot-head"><strong>{agent ? agent.name : t("chat.projectKnowledge")}</strong><Stepper stages={live.stages} /></div>
                      {live.notices.map((n) => <p key={n} className="note warn"><Icon name="alert" size={13} /> {n}</p>)}
                      {live.approvals.map((a) => <ApprovalCard key={a.ask.approval_id} ask={a.ask} decision={a.decision} />)}
                      {live.error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {live.error}</p>}
                      {(!live.error || live.result) && <AnswerCard streamed={live.streamed} result={live.result} busy={live.busy} toolCalls={live.tools} steps={live.steps} language={language} />}
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
          {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
          <div ref={endRef} />
        </div>

        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(); }}>
          <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={1} aria-label={t("chat.question")}
            placeholder={active ? t("chat.followUp") : t("chat.placeholder")}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
          {live?.busy ? (
            <button type="button" className="btn icon-btn stop-btn" onClick={() => abortRef.current?.abort()} aria-label={t("chat.stop")} title={t("chat.stop")}>
              <span className="stop-square" />
            </button>
          ) : (
          <button className="btn primary icon-btn" disabled={!question.trim()} aria-label={t("chat.send")}>
            <Icon name="send" size={16} />
          </button>
          )}
        </form>
        <p className="composer-hint muted small">{t("chat.hint")}</p>
      </div>
      {dialog}
    </section>
  );
}
