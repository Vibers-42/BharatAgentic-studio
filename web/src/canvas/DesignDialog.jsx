// "Describe your use case, get a ready agent". The api asks a free model for a small design and compiles it
// into a valid graph (POST /pipeline/design); this dialog only collects the description and shows progress.
// DesignNotes is shown beside the canvas afterwards: why each block was chosen, what is still to add, and
// example questions to try.
import { useState } from "react";
import { api } from "../api.js";
import { Modal } from "../App.jsx";
import Icon from "../Icon.jsx";
import { t, useLang } from "../i18n/index.js";

const EXAMPLES = ["design.ex1", "design.ex2", "design.ex3"];

export default function DesignDialog({ project, onClose, onDesigned, initial = "" }) {
  useLang(); // re-render when the language changes
  const [description, setDescription] = useState(initial);
  const [localOnly, setLocalOnly] = useState(!!project.local_only);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await api("/pipeline/design", { method: "POST", body: { description, project_id: project.id, local_only: localOnly } });
      onDesigned(data);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title={t("design.title")} onClose={() => !busy && onClose()}>
      <form className="stack form" onSubmit={submit}>
        <label className="field">
          <span className="field-label">{t("design.what")}</span>
          <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={4} maxLength={1500} autoFocus
            disabled={busy} placeholder={t("design.placeholder")} />
          <span className="field-hint">{t("design.hint")}</span>
        </label>
        <div className="stack">
          <span className="field-label">{t("design.orExample")}</span>
          <div className="design-examples">
            {EXAMPLES.map((k) => (
              <button key={k} type="button" className="suggestion" disabled={busy} onClick={() => setDescription(t(k))}>{t(k)}</button>
            ))}
          </div>
        </div>
        <label className="switch-row">
          <span>
            <span className="switch-label">{t("projects.localOnly")}</span>
            <span className="field-hint">{t("design.localHint")}</span>
          </span>
          <input type="checkbox" role="switch" className="switch" checked={localOnly} disabled={busy || project.local_only}
            onChange={(e) => setLocalOnly(e.target.checked)} aria-label={t("projects.localOnly")} />
        </label>
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
        <div className="row-end">
          <button type="button" className="btn ghost" onClick={onClose} disabled={busy}>{t("common.cancel")}</button>
          <button className="btn primary" disabled={busy || description.trim().length < 10}>
            {busy ? <span className="spinner" /> : <Icon name="sparkle" size={15} />} {busy ? t("design.designing") : t("design.generate")}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function DesignNotes({ design, onSelectNode, onAsk, onDismiss }) {
  useLang(); // re-render when the language changes
  const g = design.generation;
  return (
    <div className="inspector design-notes">
      <div className="inspector-head">
        <span className="chip-icon group-main"><Icon name="sparkle" size={16} /></span>
        <div>
          <strong>{design.name}</strong>
          <div className="muted small">{t("design.by", { model: g.label, s: (g.ms / 1000).toFixed(1) })}{g.fallback ? ` ${t("design.after", { from: g.fallback.from })}` : ""}</div>
        </div>
        <button className="btn ghost icon-btn sm push" onClick={onDismiss} aria-label={t("design.close")}><Icon name="x" size={14} /></button>
      </div>
      {design.summary && <p>{design.summary}</p>}

      {design.reasons?.length > 0 && (
        <div className="stack">
          <span className="field-label">{t("design.why")}</span>
          <ul className="design-list">{design.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      )}

      <div className="stack">
        <span className="field-label">{t("design.next")}</span>
        <ol className="design-steps">
          {design.reused_sources?.map((name) => (
            <li key={name} className="done"><Icon name="check" size={13} /> {t("design.uses", { name })}</li>
          ))}
          {design.todo.map((s) => (
            <li key={s.node_id}>
              <button type="button" className="linkish" onClick={() => onSelectNode(s.node_id)}>{s.text}</button>
              <span className="muted small"> · {t("design.block", { id: s.node_id })}</span>
            </li>
          ))}
          <li>{t("design.askRun")}</li>
        </ol>
      </div>

      {design.suggested_questions?.length > 0 && (
        <div className="stack">
          <span className="field-label">{t("design.try")}</span>
          <div className="design-examples">
            {design.suggested_questions.map((q) => (
              <button key={q} type="button" className="suggestion" onClick={() => onAsk(q)}>{q}</button>
            ))}
          </div>
        </div>
      )}
      <p className="muted small">{t("design.click")}</p>
    </div>
  );
}
