// Task 1 (R1): the builder's Share button and panel. A saved agent gets one public link (anyone with it can ask
// questions, no sign-in) and an embed snippet for any website. The api decides who may create or revoke a link:
// the agent's creator and the project managers; everyone who can open the agent can see the link.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Modal } from "../App.jsx";
import Icon from "../Icon.jsx";
import { t, useLang } from "../i18n/index.js";

function linkUrl(link) { return `${window.location.origin}${link.path}`; }

export function embedSnippet(link, origin = window.location.origin) {
  return `<script src="${origin}/embed.js" data-agent="${link.slug}" async></script>`;
}

function CopyButton({ text, label = t("sharePanel.copy") }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); } catch { /* clipboard blocked: the text is still selectable */ }
    setDone(true);
    setTimeout(() => setDone(false), 1500);
  };
  return (
    <button type="button" className="btn sm" onClick={copy} aria-label={`${label}: ${text}`}>
      <Icon name={done ? "check" : "save"} size={13} /> {done ? t("common.copied") : label}
    </button>
  );
}

function SharePanel({ graphId, canEdit, dirty, onClose }) {
  useLang(); // re-render when the language changes
  const [link, setLink] = useState(undefined);  // undefined: loading, null: no link yet
  const [rate, setRate] = useState(30);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api(`/graphs/${graphId}/share`).then(setLink).catch((e) => { setLink(null); setError(e.message); });
  }, [graphId]);

  const create = async () => {
    setBusy(true); setError("");
    try { setLink(await api(`/graphs/${graphId}/share`, { method: "POST", body: { rate_per_min: Number(rate) } })); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };
  const revoke = async () => {
    if (!window.confirm(t("sharePanel.offAsk"))) return;
    setBusy(true); setError("");
    try { await api(`/share/${link.id}`, { method: "DELETE" }); setLink(null); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };

  return (
    <Modal title={t("sharePanel.title")} onClose={onClose}>
      <div className="share-panel">
        {link === undefined && <p className="muted"><span className="spinner" /> {t("sharePanel.loading")}</p>}

        {link === null && (
          <>
            <p>{t("sharePanel.intro")}</p>
            {canEdit ? (
              <div className="row-wrap">
                <label className="field share-rate">
                  <span className="field-label">{t("sharePanel.rate")}</span>
                  <select value={rate} onChange={(e) => setRate(e.target.value)} disabled={busy}>
                    {[10, 30, 60, 120].map((n) => <option key={n} value={n}>{n}</option>)}
                  </select>
                </label>
                <button className="btn primary" onClick={create} disabled={busy}>
                  {busy ? <span className="spinner" /> : <Icon name="link" size={14} />} {t("sharePanel.create")}
                </button>
              </div>
            ) : <p className="note">{t("sharePanel.onlyCreator")}</p>}
          </>
        )}

        {link && (
          <>
            {dirty && <p className="note warn"><Icon name="alert" size={13} /> {t("sharePanel.dirty")}</p>}
            <div className="field">
              <span className="field-label"><Icon name="link" size={13} /> {t("sharePanel.link")}</span>
              <div className="share-copy">
                <input readOnly value={linkUrl(link)} onFocus={(e) => e.target.select()} aria-label={t("sharePanel.link")} />
                <CopyButton text={linkUrl(link)} />
                <a className="btn sm ghost" href={linkUrl(link)} target="_blank" rel="noreferrer">{t("sharePanel.open")}</a>
              </div>
            </div>
            <div className="field">
              <span className="field-label"><Icon name="output" size={13} /> {t("sharePanel.embed")}</span>
              <span className="field-hint">{t("sharePanel.embedHint")}</span>
              <div className="share-copy">
                <textarea readOnly rows={2} value={embedSnippet(link)} onFocus={(e) => e.target.select()} aria-label={t("sharePanel.embedCode")} />
                <CopyButton text={embedSnippet(link)} />
              </div>
            </div>
            <p className="muted small">{t("sharePanel.limit", { n: link.rate_per_min })}</p>
            {canEdit && (
              <div className="row-end">
                <button className="btn danger" onClick={revoke} disabled={busy}><Icon name="trash" size={14} /> {t("sharePanel.off")}</button>
              </div>
            )}
          </>
        )}
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      </div>
    </Modal>
  );
}

// The toolbar button. It owns its own state, so the builder needs only one line for it.
export default function ShareButton({ graphId, canEdit, dirty }) {
  useLang(); // re-render when the language changes
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="btn ghost" onClick={() => setOpen(true)} disabled={!graphId}
        title={graphId ? t("sharePanel.btnHint") : t("sharePanel.saveFirst")}>
        <Icon name="link" size={15} /> <span className="hide-sm">{t("sharePanel.btn")}</span>
      </button>
      {open && <SharePanel graphId={graphId} canEdit={canEdit} dirty={dirty} onClose={() => setOpen(false)} />}
    </>
  );
}
