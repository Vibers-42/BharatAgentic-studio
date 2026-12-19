// Task 1 (R1): the public chat page behind a share link, #/share/<slug>. No sign-in: visitors ask questions and
// read cited answers. With ?embed=1 (inside the website widget's iframe) the header is hidden.
import { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";

const LANGS = [["", "Auto"], ["en", "English"], ["te", "తెలుగు"], ["hi", "हिन्दी"]];

async function call(path, body) {
  const res = await fetch(`/api${path}`, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? "Please check your question." : `Error ${res.status}`);
  }
  return data;
}

function Answer({ a }) {
  const [open, setOpen] = useState(null);
  return (
    <div className="share-answer">
      <p className="answer-text">{a.answer}</p>
      {a.citations.length > 0 && (
        <ol className="citations">
          {a.citations.map((c) => (
            <li key={c.n} className={open === c.n ? "on" : ""}>
              <button type="button" className="citation-head" onClick={() => setOpen(open === c.n ? null : c.n)} aria-expanded={open === c.n}>
                <span className="cite-chip static">{c.n}</span>
                <Icon name={c.origin ? "url" : "pdf"} size={14} />
                <span className="citation-file">{c.file}</span>
                {c.page && <span className="muted small">p. {c.page}</span>}
              </button>
              {open === c.n && <div className="citation-body"><blockquote>{c.snippet}…</blockquote></div>}
            </li>
          ))}
        </ol>
      )}
      <div className="answer-meta">
        {a.blocked ? <span className="pill err"><Icon name="guardrails" size={12} /> Not answered</span>
          : a.supported ? <span className="pill ok"><Icon name="check" size={12} /> From the documents</span>
            : a.grounded ? <span className="pill warn"><Icon name="alert" size={12} /> Not found in the documents</span>
              : <span className="pill idle">General reply</span>}
      </div>
    </div>
  );
}

export default function ShareChat({ arg }) {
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
    setTurns((t) => [...t, { q }]);
    let reply;
    try { reply = { a: await call(`/public/share/${encodeURIComponent(slug)}/ask`, { question: q, language: language || null }) }; }
    catch (err) { reply = { error: err.message }; }
    setTurns((t) => [...t.slice(0, -1), { q, ...reply }]);
    setBusy(false);
  };

  if (info === undefined) return <div className="boot"><span className="spinner" /> Loading…</div>;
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
        </header>
      )}
      <section className="share-thread" aria-live="polite">
        {turns.length === 0 && (
          <p className="muted share-hello">Ask a question in English, Telugu or Hindi. Answers come from this
            assistant's documents and show where they came from.</p>
        )}
        {turns.map((t, i) => (
          <div key={i} className="share-turn">
            <p className="share-q">{t.q}</p>
            {t.a ? <Answer a={t.a} />
              : t.error ? <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {t.error}</p>
                : <div className="thinking"><span className="dots"><i /><i /><i /></span> Working on it…</div>}
          </div>
        ))}
        <div ref={end} />
      </section>
      <form className="composer share-composer" onSubmit={ask}>
        <select value={language} onChange={(e) => setLanguage(e.target.value)} aria-label="Answer language" className="select-sm">
          {LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={1} maxLength={2000}
          placeholder="Type your question…" aria-label="Your question"
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) ask(e); }} />
        <button className="btn primary icon-btn" disabled={busy || !question.trim()} aria-label="Send">
          {busy ? <span className="spinner" /> : <Icon name="send" size={16} />}
        </button>
      </form>
      <p className="muted small share-foot">Powered by BharatAgent Studio · answers can be wrong; check the cited source.</p>
    </main>
  );
}
