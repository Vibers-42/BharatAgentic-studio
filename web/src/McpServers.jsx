// MCP servers added to the project (Knowledge page, under Databases). Owners and admins add one by its address and
// an optional access token; the api checks it (public address, lists its tools) before saving and stores the token
// encrypted. Agents use it from the MCP tool block; every call to it waits for a person to approve.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { useConfirm } from "./App.jsx";
import { timeAgo } from "./format.js";
import Icon from "./Icon.jsx";
import { t, useLang } from "./i18n/index.js";

const EMPTY = { name: "", url: "", token: "" };

export default function McpServers({ project }) {
  useLang();
  const [list, setList] = useState(null);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(null);
  const [ask, dialog] = useConfirm();
  const load = useCallback(() => api(`/projects/${project.id}/mcp-servers`).then(setList).catch((err) => setMsg({ tone: "err", text: err.message })), [project.id]);
  useEffect(() => { load(); }, [load]);

  async function run(label, fn, okText) {
    setBusy(label); setMsg(null);
    try { const r = await fn(); setMsg({ tone: "ok", text: okText(r) }); return true; }
    catch (err) { setMsg({ tone: "err", text: err.message }); return false; }
    finally { setBusy(""); load(); }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <section className="stack db-section">
      <header className="section-head">
        <div><h2><Icon name="mcp" size={18} /> {t("mcpServers.title")}</h2>
          <p className="muted">{t("mcpServers.intro")}</p></div>
        {project.can_manage && !form && (
          <button className="btn sm" disabled={!!busy} onClick={() => setForm(EMPTY)}><Icon name="plus" size={13} /> {t("mcpServers.add")}</button>
        )}
      </header>
      {form && (
        <form className="card stack" onSubmit={async (e) => {
          e.preventDefault();
          if (await run(t("mcpServers.checking", { name: form.name }), () => api(`/projects/${project.id}/mcp-servers`, { method: "POST", body: form }),
            (r) => t("mcpServers.added", { name: r.name, n: r.tools.length }))) setForm(null);
        }}>
          <div className="form-grid">
            <label className="field"><span className="field-label">{t("projects.name")}</span><input value={form.name} onChange={set("name")} placeholder={t("mcpServers.namePlaceholder")} required maxLength={60} /></label>
            <label className="field"><span className="field-label">{t("mcpServers.url")}</span><input value={form.url} onChange={set("url")} placeholder={"https://example.com/mcp"} inputMode="url" required /></label>
            <label className="field"><span className="field-label">{t("mcpServers.token")}</span><input type="password" value={form.token} onChange={set("token")} autoComplete="off" /></label>
          </div>
          <span className="field-hint">{t("mcpServers.hint")}</span>
          <div className="row-wrap">
            <button className="btn" disabled={!!busy}>{t("db.testSave")}</button>
            <button type="button" className="btn ghost" onClick={() => setForm(null)}>{t("common.cancel")}</button>
          </div>
        </form>
      )}
      {busy && <div className="progress indeterminate" role="status"><span /><em>{busy}…</em></div>}
      {msg && <p className={`inline-msg ${msg.tone}`} role={msg.tone === "err" ? "alert" : "status"}><Icon name={msg.tone === "err" ? "alert" : "check"} size={14} /> {msg.text}</p>}
      <div className="card">
        {list === null ? <div className="skeleton-line" /> : list.length === 0 ? (
          <div className="empty small-empty"><Icon name="mcp" size={22} /><p>{t("mcpServers.none")}</p></div>
        ) : (
          <ul className="source-list">{list.map((s) => (
            <li key={s.id} className="source-row">
              <div className="source-main">
                <strong>{s.name}</strong>
                <span className="muted small">{s.url} · {t("mcpServers.toolCount", { n: s.tools.length })}{s.checked_at ? ` · ${t("mcpServers.checked", { when: timeAgo(s.checked_at) })}` : ""}</span>
                {s.last_error && <span className="inline-msg err small"><Icon name="alert" size={12} /> {s.last_error}</span>}
                <span className="muted small">{s.tools.map((x) => x.name).join(", ")}</span>
              </div>
              {s.can_manage && (
                <div className="row-wrap">
                  <button className="btn ghost sm" disabled={!!busy} onClick={() => run(t("mcpServers.checking", { name: s.name }), () => api(`/mcp-servers/${s.id}/check`, { method: "POST" }),
                    (r) => r.last_error ? r.last_error : t("mcpServers.added", { name: r.name, n: r.tools.length }))}><Icon name="refresh" size={13} /> {t("mcpServers.check")}</button>
                  <button className="btn ghost sm subtle-danger" disabled={!!busy} onClick={() => ask(t("mcpServers.removeAsk", { name: s.name }),
                    () => run(t("mcpServers.removing"), () => api(`/mcp-servers/${s.id}`, { method: "DELETE" }), () => t("mcpServers.removed", { name: s.name })))}><Icon name="trash" size={13} /> {t("members.remove")}</button>
                </div>
              )}
            </li>
          ))}</ul>
        )}
      </div>
      {dialog}
    </section>
  );
}
