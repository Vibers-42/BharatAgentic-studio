// Task 1 (R1): the public chat page behind a share link, #/share/<slug>. No sign-in: visitors ask questions and
// read cited answers. With ?embed=1 (inside the website widget's iframe) the header is hidden.
import { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";
import LangSwitch from "./LangSwitch.jsx";
import SpeakButton from "./SpeakButton.jsx";
import { t, useLang } from "./i18n/index.js";

const LANGS = [["", null], ["en", "English"], ["te", "తెలుగు"], ["hi", "हिन्दी"]];

async function call(path, body) {
  const res = await fetch(`/api${path}`, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? t("share.check") : `Error ${res.status}`);
  }
  return data;
}

function Answer({ a, language }) {
  const [open, setOpen] = useState(null);
  return (
    <div className="share-answer">
      <p className="answer-text">{a.answer}</p>
      {!a.blocked && <SpeakButton text={a.answer} language={a.language || language} />}
      {a.citations.length > 0 && (
        <ol className="citations">
          {a.citations.map((c) => (
            <li key={c.n} className={open === c.n ? "on" : ""}>
              <button type="button" className="citation-head" onClick={() => setOpen(open === c.n ? null : c.n)} aria-expanded={open === c.n}>
                <span className="cite-chip static">{c.n}</span>
                <Icon name={c.origin ? "url" : "pdf"} size={14} />
                <span className="citation-file">{c.file}</span>
                {c.page && <span className="muted small">{t("answer.page", { page: c.page }).replace(" · ", "")}</span>}
              </button>
              {open === c.n && <div className="citation-body"><blockquote>{c.snippet}…</blockquote></div>}
            </li>
          ))}
        </ol>
      )}
      <div className="answer-meta">
        {a.blocked ? <span className="pill err"><Icon name="guardrails" size={12} /> {t("share.notAnswered")}</span>
          : a.supported ? <span className="pill ok"><Icon name="check" size={12} /> {t("share.fromDocs")}</span>
            : a.grounded ? <span className="pill warn"><Icon name="alert" size={12} /> {t("share.notFound")}</span>
              : <span className="pill idle">{t("share.general")}</span>}
      </div>
    </div>
  );
}

export default function ShareChat({ arg }) {
  useLang();
  const [slug, query] = (arg || "").split("?");
  const embedded = new URLSearchParams(query || "").get("embed") === "1";
  const [info, setInfo] = useState(undefined);   // undefined loading, null not found
  const [gone, setGone] = useState("");
  const [turns, setTurns] = useState([]);
  const [question, setQuestion] = useState("");
  const [language, setLanguage] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);

  useEffect(() => {
    call(`/public/share/${encodeURIComponent(slug)}`).then(setInfo).catch((e) => { setInfo(null); setGone(e.message); });
  }, [slug]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [turns]);

  const ask = async (e) => {
    e.preventDefault();
    const q = question.trim();
    if (!q || busy) return;
    setBusy(true); setQuestion("");
    setTurns((ts) => [...ts, { q }]);
    let reply;
    try { reply = { a: await call(`/public/share/${encodeURIComponent(slug)}/ask`, { question: q, language: language || null }) }; }
    catch (err) { reply = { error: err.message }; }
    setTurns((ts) => [...ts.slice(0, -1), { q, ...reply }]);
    setBusy(false);
  };

  if (info === undefined) return <div className="boot"><span className="spinner" /> {t("common.loading")}</div>;
  if (info === null) {
    return (
      <main className="share-page">
        <div className="share-gone card"><Icon name="alert" size={22} /><p>{gone}</p></div>
      </main>
    );
  }

  return (
    <main className={`share-page${embedded ? " embedded" : ""}`}>
      {!embedded && (
        <header className="share-head">
          <span className="chip-icon group-main"><Icon name="agent" size={18} /></span>
          <div>
            <h1>{info.name}</h1>
            {info.description && <p className="muted small">{info.description}</p>}
          </div>
          <LangSwitch className="push" />
        </header>
      )}
      <section className="share-thread" aria-live="polite">
        {turns.length === 0 && (
          <p className="muted share-hello">{t("share.hello")}</p>
        )}
        {turns.map((turn, i) => (
          <div key={i} className="share-turn">
            <p className="share-q">{turn.q}</p>
            {turn.a ? <Answer a={turn.a} language={language} />
              : turn.error ? <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {turn.error}</p>
                : <div className="thinking"><span className="dots"><i /><i /><i /></span> {t("common.workingOnIt")}</div>}
          </div>
        ))}
        <div ref={end} />
      </section>
      <form className="composer share-composer" onSubmit={ask}>
        <select value={language} onChange={(e) => setLanguage(e.target.value)} aria-label={t("chat.answerLanguage")} className="select-sm">
          {LANGS.map(([v, l]) => <option key={v} value={v}>{l || t("share.auto")}</option>)}
        </select>
        <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={1} maxLength={2000}
          placeholder={t("share.placeholder")} aria-label={t("share.yourQuestion")}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) ask(e); }} />
        <button className="btn primary icon-btn" disabled={busy || !question.trim()} aria-label={t("share.send")}>
          {busy ? <span className="spinner" /> : <Icon name="send" size={16} />}
        </button>
      </form>
      <p className="muted small share-foot">{t("share.foot")}</p>
    </main>
  );
}
