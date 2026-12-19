// Project knowledge: every source of the active project with what the api really knows about it (status,
// who added it, when, chunks, size, revision, link, error), and the actions the user's role allows: add a file
// (PDF, TXT, Markdown, DOCX, CSV, XLSX), a docs link or a GitHub repo; re-index, replace, download, delete.
// New sources are indexed in the background (background=1): the bar shows "Uploading x%" while the bytes are sent,
// then the source appears as "processing" and the list refreshes every 2 s until it is ready or failed, with a
// message when it finishes (no invented progress). Re-index and replace still wait for the api's answer.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, upload } from "./api.js";
import { useConfirm } from "./App.jsx";
import { timeAgo } from "./format.js";
import Icon from "./Icon.jsx";
import Databases from "./Databases.jsx";
import McpServers from "./McpServers.jsx";
import { useLang } from "./i18n/index.js";

const ACCEPT = ".pdf,.txt,.md,.markdown,.html,.htm,.docx,.csv,.xlsx";
const KIND_ICON = { pdf: "pdf", url: "url", repo: "repo", text: "pdf", markdown: "pdf", html: "url", docx: "pdf", csv: "dashboard", xlsx: "dashboard" };
const size = (b) => (b == null ? "" : b < 1024 * 1024 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`);

export default function Knowledge({ project, reloadProjects }) {
  const { t, locale } = useLang();
  const [sources, setSources] = useState(null);
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState("");
  const [progress, setProgress] = useState(0);
  const [msg, setMsg] = useState(null);
  const [link, setLink] = useState("");
  const [linkKind, setLinkKind] = useState("url");
  const [pasteTitle, setPasteTitle] = useState("");
  const [open, setOpen] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [ask, dialog] = useConfirm();
  const can = project.can_contribute;

  const load = useCallback(() => api(`/projects/${project.id}/sources`).then(setSources).catch((err) => setMsg({ tone: "err", text: err.message })), [project.id]);
  useEffect(() => { load(); }, [load]);
  // Sources being indexed in the background: refresh until each is ready or failed, then say so.
  const watching = useRef(new Set());
  const working = (sources || []).some((s) => s.status === "processing" || s.status === "pending");
  useEffect(() => {
    if (!working) return undefined;
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, [working, load]);
  useEffect(() => {
    for (const s of sources || []) {
      if (!watching.current.has(s.id) || s.status === "processing" || s.status === "pending") continue;
      watching.current.delete(s.id);
      setMsg(s.status === "ready" ? { tone: "ok", text: t("knowledge.readyMsg", { title: s.title, n: s.chunk_count }) }
        : { tone: "err", text: `${s.title}: ${s.error || t("knowledge.status.failed")}` });
      reloadProjects();
    }
  }, [sources]); // eslint-disable-line react-hooks/exhaustive-deps
  const started = (r) => { watching.current.add(r.id); return t("knowledge.started", { title: r.title }); };

  async function run(label, fn, okText) {
    setBusy(label); setMsg(null); setProgress(0);
    try { const r = await fn(); setMsg({ tone: "ok", text: okText(r) }); }
    catch (err) { setMsg({ tone: "err", text: err.message }); }
    finally { setBusy(""); load(); reloadProjects(); }
  }
  const sendFile = (file) => file && run(t("knowledge.uploading", { name: file.name }), () => upload(`/projects/${project.id}/sources/file?background=1`, file, setProgress), started);
  const addLink = (e) => {
    e.preventDefault();
    if (linkKind === "text") {
      run(t("knowledge.indexing", { name: pasteTitle }), () => api(`/projects/${project.id}/sources/text?background=1`,
        { method: "POST", body: { title: pasteTitle.trim(), text: link } }), (r) => { setLink(""); setPasteTitle(""); return started(r); });
      return;
    }
    const url = link.trim();
    run(t("knowledge.indexing", { name: url }), () => api(`/projects/${project.id}/sources/${linkKind}?background=1`, { method: "POST", body: { url } }), (r) => { setLink(""); return started(r); });
  };

  const shown = (sources || []).filter((s) => !filter || `${s.title} ${s.kind} ${s.uploaded_by_name} ${s.url || ""}`.toLowerCase().includes(filter.toLowerCase()));
  const ready = (sources || []).filter((s) => s.status === "ready");

  return (
    <section className="page-pad">
      <header className="page-head">
        <div><h1>{t("knowledge.title")}</h1><p className="muted">{t("knowledge.subtitle", { project: project.name })}</p></div>
        <div className="head-actions"><input type="search" placeholder={t("knowledge.search")} value={filter} onChange={(e) => setFilter(e.target.value)} aria-label={t("knowledge.search")} /></div>
      </header>
      <div className="kpi-row compact">
        <div className="kpi"><span className="kpi-label">{t("knowledge.ready")}</span><strong>{sources ? ready.length : "—"}<small> / {sources?.length ?? "—"}</small></strong></div>
        <div className="kpi"><span className="kpi-label">{t("knowledge.chunks")}</span><strong>{sources ? ready.reduce((n, s) => n + s.chunk_count, 0).toLocaleString() : "—"}</strong></div>
        <div className="kpi"><span className="kpi-label">{t("knowledge.role")}</span><strong className="kpi-text">{project.can_manage ? t("knowledge.manager") : t(`roles.${project.my_project_role}`)}</strong></div>
        <div className="kpi"><span className="kpi-label">{t("knowledge.privacy")}</span><strong className="kpi-text">{project.local_only ? t("knowledge.localOnly") : t("knowledge.cloud")}</strong></div>
      </div>

      {can ? (
        <div className="card-grid two">
          <label className={`dropzone big${dragOver ? " over" : ""}${busy ? " disabled" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }} onDragLeave={() => setDragOver(false)}
            onDrop={(e) => { e.preventDefault(); setDragOver(false); if (!busy) sendFile(e.dataTransfer.files?.[0]); }}>
            <input type="file" accept={ACCEPT} disabled={!!busy} className="sr-only" aria-label={t("knowledge.upload")}
              onChange={(e) => { sendFile(e.target.files?.[0]); e.target.value = ""; }} />
            <Icon name="upload" size={22} />
            <span><b>{t("knowledge.drop")}</b> {t("knowledge.orChoose")}<br /><span className="muted small">{t("knowledge.types")}</span></span>
          </label>
          <form className="card stack" onSubmit={addLink}>
            <div className="segmented" role="radiogroup" aria-label={t("knowledge.linkType")}>
              <button type="button" role="radio" aria-checked={linkKind === "url"} className={linkKind === "url" ? "on" : ""} onClick={() => setLinkKind("url")}>{t("knowledge.docsPage")}</button>
              <button type="button" role="radio" aria-checked={linkKind === "repo"} className={linkKind === "repo" ? "on" : ""} onClick={() => setLinkKind("repo")}>{t("knowledge.repo")}</button>
              <button type="button" role="radio" aria-checked={linkKind === "text"} className={linkKind === "text" ? "on" : ""} onClick={() => setLinkKind("text")}>{t("knowledge.pasteText")}</button>
            </div>
            {linkKind === "text" ? (
              <>
                <input value={pasteTitle} onChange={(e) => setPasteTitle(e.target.value)} disabled={!!busy} maxLength={120}
                  aria-label={t("knowledge.pasteTitle")} placeholder={t("knowledge.pasteTitle")} />
                <textarea rows={5} value={link} onChange={(e) => setLink(e.target.value)} disabled={!!busy} maxLength={200000}
                  aria-label={t("knowledge.pasteBody")} placeholder={t("knowledge.pasteBody")} />
                <button className="btn" disabled={!!busy || !link.trim() || !pasteTitle.trim()}>{t("knowledge.addText")}</button>
              </>
            ) : (
              <>
              <input value={link} onChange={(e) => setLink(e.target.value)} disabled={!!busy} inputMode="url" aria-label={linkKind === "repo" ? t("knowledge.repoAddress") : t("knowledge.docsAddress")}
                placeholder={linkKind === "repo" ? "https://github.com/owner/repo" : "https://docs.example.com/page"} />
              <button className="btn" disabled={!!busy || !link.trim()}>{linkKind === "repo" ? t("knowledge.download") : t("knowledge.fetch")}</button>
              </>
            )}
            <span className="field-hint">{linkKind === "repo" ? t("knowledge.repoHint") : linkKind === "text" ? t("knowledge.pasteHint") : t("knowledge.urlHint")}</span>
          </form>
        </div>
      ) : <p className="note"><Icon name="info" size={14} /> {t("knowledge.readOnly")}</p>}

      {busy && (
        <div className={`progress${progress > 0 && progress < 1 ? "" : " indeterminate"}`} role="status">
          <span style={progress > 0 && progress < 1 ? { width: `${Math.round(progress * 100)}%` } : undefined} />
          <em>{busy}{progress > 0 && progress < 1 ? ` ${Math.round(progress * 100)}%` : t("knowledge.working")}</em>
        </div>
      )}
      {msg && <p className={`inline-msg ${msg.tone}`} role={msg.tone === "err" ? "alert" : "status"}><Icon name={msg.tone === "err" ? "alert" : "check"} size={14} /> {msg.text}</p>}

      <div className="card">
        {sources === null ? <div className="skeleton-line" /> : shown.length === 0 ? (
          <div className="empty small-empty"><Icon name="knowledge" size={22} /><p>{sources.length ? t("knowledge.noMatch") : t("knowledge.empty")}</p></div>
        ) : (
          <ul className="source-list">
            {shown.map((s) => (
              <li key={s.id} className={`source-row${open === s.id ? " open" : ""}`}>
                <button className="source-row-head" onClick={() => setOpen(open === s.id ? null : s.id)} aria-expanded={open === s.id}>
                  <span className={`chip-icon kind-${s.kind}`}><Icon name={KIND_ICON[s.kind] || "pdf"} size={15} /></span>
                  <span className="grow"><strong>{s.title}</strong>
                    <span className="muted small block">{t("knowledge.addedBy", { kind: s.kind.toUpperCase(), who: s.uploaded_by_name, when: timeAgo(s.created_at) })}{s.size_bytes ? ` · ${size(s.size_bytes)}` : ""}{s.chunk_count ? t("knowledge.chunksN", { n: s.chunk_count }) : ""}{s.used_by_agents ? t("knowledge.usedBy", { n: s.used_by_agents }) : ""}</span></span>
                  <span className={`pill ${s.status === "ready" ? "ok" : s.status === "failed" ? "err" : "running"}`}>{t(`knowledge.status.${s.status}`)}</span>
                </button>
                {open === s.id && (
                  <div className="source-detail">
                    <dl className="facts">
                      {s.url && <><dt>{t("knowledge.link")}</dt><dd><a href={s.url} target="_blank" rel="noreferrer">{s.url}</a></dd></>}
                      {s.revision && <><dt>{t("knowledge.revision")}</dt><dd className="mono">{s.revision}</dd></>}
                      {s.original_name && <><dt>{t("knowledge.file")}</dt><dd>{s.original_name}</dd></>}
                      {s.content_hash && <><dt>SHA-256</dt><dd className="mono small">{s.content_hash.slice(0, 16)}…</dd></>}
                      <dt>{t("knowledge.updated")}</dt><dd>{new Date(s.updated_at).toLocaleString(locale)}</dd>
                      {s.error && <><dt>{t("knowledge.problem")}</dt><dd className="err-text">{s.error}</dd></>}
                    </dl>
                    <div className="row-wrap">
                      {s.storage_path && <a className="btn sm" href={`/api/sources/${s.id}/file`}><Icon name="upload" size={13} /> {t("knowledge.downloadFile")}</a>}
                      {can && (s.kind === "url" || s.kind === "repo" || s.storage_path) && (
                        <button className="btn sm" disabled={!!busy} onClick={() => run(t("knowledge.reindexing", { title: s.title }), () => api(`/sources/${s.id}/reindex`, { method: "POST" }), (r) => `${r.title}: ${r.chunk_count} chunks (${r.status}).`)}><Icon name="refresh" size={13} /> {t("knowledge.reindex")}</button>
                      )}
                      {can && !["url", "repo"].includes(s.kind) && (
                        <label className="btn sm"><Icon name="upload" size={13} /> {t("knowledge.replace")}
                          <input type="file" accept={ACCEPT} className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) run(t("knowledge.replacing", { name: f.name }), () => upload(`/sources/${s.id}/file`, f, setProgress), (r) => `${r.title}: ${r.chunk_count} chunks.`); }} /></label>
                      )}
                      {can && (
                        <button className="btn ghost sm subtle-danger" onClick={() => ask(t("knowledge.deleteConfirm", { title: s.title }),
                          () => run(t("knowledge.deleting", { title: s.title }), () => api(`/sources/${s.id}`, { method: "DELETE" }), () => t("knowledge.deleted", { title: s.title })))}><Icon name="trash" size={13} /> {t("common.delete")}</button>
                      )}
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      <Databases project={project} />
      <McpServers project={project} />
      {dialog}
    </section>
  );
}
