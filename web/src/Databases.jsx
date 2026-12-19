// Project databases, on the Knowledge page: connect PostgreSQL, upload a SQLite file or add the demo clinic database;
// choose which tables agents may read, whether they may write (each write still needs approval), and try a read-only
// query. Owners and admins manage connections; contributors can try queries; viewers see the list.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { useConfirm } from "./App.jsx";
import { timeAgo } from "./format.js";
import Icon from "./Icon.jsx";
import { t, useLang } from "./i18n/index.js";

const EMPTY_PG = { name: "", host: "host.docker.internal", port: 5432, dbname: "", user: "", password: "", sslmode: "prefer" };

export function ResultTable({ columns = [], rows = [], truncated, changed }) {
  if (changed != null) return <p className="inline-msg ok"><Icon name="check" size={14} /> {t("db.changed", { n: changed })}</p>;
  if (!columns.length) return null;
  return (
    <div className="result-table-wrap">
      <table className="result-table">
        <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={columns.length} className="muted">{t("db.noRows")}</td></tr>}
          {rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v == null ? <span className="muted">null</span> : String(v)}</td>)}</tr>)}
        </tbody>
      </table>
      {truncated && <p className="muted small">{t("db.truncated")}</p>}
    </div>
  );
}

// One form for PostgreSQL and MySQL: they need the same details (MySQL's default port is 3306).
function ServerForm({ engine, busy, onSubmit, onCancel }) {
  const mongo = engine === "mongodb";
  const port = engine === "mysql" ? 3306 : mongo ? 27017 : 5432;
  const [f, setF] = useState({ ...EMPTY_PG, port: String(port), ...(mongo ? { auth_source: "admin", tls: false } : {}) });
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="card stack" onSubmit={(e) => {
      e.preventDefault();
      const { sslmode, ...rest } = f;
      onSubmit(mongo ? { ...rest, port: Number(f.port) || port } : { ...f, port: Number(f.port) || port });
    }}>
      <strong>{engine === "mysql" ? t("db.connectMy") : mongo ? t("db.connectMongo") : t("db.connectPg")}</strong>
      <div className="form-grid">
        <label className="field"><span className="field-label">{t("projects.name")}</span><input value={f.name} onChange={set("name")} placeholder={t("db.namePlaceholder")} required /></label>
        <label className="field"><span className="field-label">{t("db.host")}</span><input value={f.host} onChange={set("host")} required /></label>
        <label className="field"><span className="field-label">{t("db.port")}</span><input value={f.port} onChange={set("port")} inputMode="numeric" /></label>
        <label className="field"><span className="field-label">{t("db.database")}</span><input value={f.dbname} onChange={set("dbname")} required /></label>
        <label className="field"><span className="field-label">{t("usage.user")}</span><input value={f.user} onChange={set("user")} autoComplete="off" required={!mongo} /></label>
        <label className="field"><span className="field-label">{t("db.password")}</span><input type="password" value={f.password} onChange={set("password")} autoComplete="new-password" /></label>
        {mongo ? (
          <>
            <label className="field"><span className="field-label">{t("db.authSource")}</span><input value={f.auth_source} onChange={set("auth_source")} /></label>
            <label className="check-row"><input type="checkbox" checked={f.tls} onChange={(e) => setF({ ...f, tls: e.target.checked })} /> TLS</label>
          </>
        ) : (
          <label className="field"><span className="field-label">{t("db.ssl")}</span>
            <select value={f.sslmode} onChange={set("sslmode")}>{["prefer", "require", "disable", "verify-full"].map((m) => <option key={m}>{m}</option>)}</select></label>
        )}
      </div>
      <span className="field-hint">{mongo ? t("db.mongoHint") : t("db.pgHint")}</span>
      <div className="row-wrap">
        <button className="btn" disabled={busy}>{t("db.testSave")}</button>
        <button type="button" className="btn ghost" onClick={onCancel}>{t("common.cancel")}</button>
      </div>
    </form>
  );
}

function Connection({ db, project, busy, run, ask }) {
  const [open, setOpen] = useState(false);
  const [sql, setSql] = useState(() => (!db.tables[0] ? "" : db.engine === "mongodb"
    ? JSON.stringify({ collection: db.tables[0].name, filter: {}, limit: 10 }) : `SELECT * FROM ${db.tables[0].name} LIMIT 10`));
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const allowed = db.allowed_tables?.length ? db.allowed_tables : db.tables.map((x) => x.name);
  const manage = db.can_manage;

  async function tryQuery(e) {
    e.preventDefault(); setError(""); setResult(null);
    try { setResult(await api(`/databases/${db.id}/query`, { method: "POST", body: { sql } })); }
    catch (err) { setError(err.message); }
  }
  const patch = (body, text) => run(text, () => api(`/databases/${db.id}`, { method: "PATCH", body }), () => t("db.saved", { name: db.name }));
  const toggleTable = (name, on) => {
    const next = on ? [...allowed, name] : allowed.filter((x) => x !== name);
    if (!next.length) return;
    patch({ allowed_tables: next.length === db.tables.length ? [] : next }, t("db.savingTables", { name: db.name }));
  };

  return (
    <li className={`source-row${open ? " open" : ""}`}>
      <button className="source-row-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="chip-icon kind-db"><Icon name="database" size={15} /></span>
        <span className="grow"><strong>{db.name}</strong>
          <span className="muted small block">{db.summary} · {t("db.nTables", { n: db.tables.length })} · {timeAgo(db.created_at)}</span></span>
        <span className={`pill ${db.allow_write ? "warn" : "ok"}`}>{db.allow_write ? t("db.writesApproval") : t("db.readOnly")}</span>
        {db.last_error && <span className="pill err">{t("db.error")}</span>}
      </button>
      {open && (
        <div className="source-detail stack">
          {db.last_error && <p className="inline-msg err"><Icon name="alert" size={14} /> {db.last_error}</p>}
          <div>
            <span className="field-label">{t("db.tablesAllowed")}</span>
            <div className="table-chips">
              {db.tables.map((tb) => (
                <label key={tb.name} className="check-row" title={tb.columns.join(", ")}>
                  <input type="checkbox" checked={allowed.includes(tb.name)} disabled={!manage || !!busy} onChange={(e) => toggleTable(tb.name, e.target.checked)} />
                  <span className="mono">{tb.name}</span> <span className="muted small">{t("db.nColumns", { n: tb.columns.length })}</span>
                </label>
              ))}
            </div>
          </div>
          {manage && (
            <div className="row-wrap">
              {db.engine !== "mongodb" && <label className="check-row">
                <input type="checkbox" checked={db.allow_write} disabled={!!busy}
                  onChange={(e) => patch({ allow_write: e.target.checked }, t("db.savingWrite", { name: db.name }))} />
                {t("db.allowWrite")}
              </label>}
              <label className="check-row">{t("db.rowsPer")}
                <select value={db.row_limit} disabled={!!busy} onChange={(e) => patch({ row_limit: Number(e.target.value) }, t("db.savingRows", { name: db.name }))}>
                  {[10, 25, 50, 100, 200].map((n) => <option key={n}>{n}</option>)}
                </select>
              </label>
            </div>
          )}
          {project.can_contribute && (
            <form className="stack" onSubmit={tryQuery}>
              <span className="field-label">{t("db.tryQuery")}</span>
              <textarea className="mono" rows={2} value={sql} onChange={(e) => setSql(e.target.value)} aria-label={t("db.sqlQuery")} />
              <div className="row-wrap"><button className="btn sm" disabled={!sql.trim()}><Icon name="play" size={13} /> {t("db.run")}</button>
                {result && <span className="muted small">{t("db.rowsIn", { n: result.rows.length, ms: result.ms })}</span>}</div>
              {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
              {result && <ResultTable {...result} />}
            </form>
          )}
          <div className="row-wrap">
            <button className="btn sm" disabled={!!busy} onClick={() => run(t("db.testing", { name: db.name }), () => api(`/databases/${db.id}/test`, { method: "POST" }),
              (r) => (r.ok ? t("db.works", { name: db.name, n: r.connection.tables.length }) : `${db.name}: ${r.error}`))}><Icon name="refresh" size={13} /> {t("db.testRefresh")}</button>
            {manage && (
              <button className="btn ghost sm subtle-danger" onClick={() => ask(`${t("db.removeAsk", { name: db.name })} ${db.engine === "sqlite" ? t("db.fileDeleted") : t("db.notTouched")}`,
                () => run(t("db.removing", { name: db.name }), () => api(`/databases/${db.id}`, { method: "DELETE" }), () => t("db.removed", { name: db.name })))}><Icon name="trash" size={13} /> {t("members.remove")}</button>
            )}
          </div>
        </div>
      )}
    </li>
  );
}

export default function Databases({ project }) {
  useLang(); // re-render when the language changes
  const [dbs, setDbs] = useState(null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(null);
  const [pgOpen, setPgOpen] = useState(""); // "", "postgres", "mysql" or "mongodb"
  const [ask, dialog] = useConfirm();
  const load = useCallback(() => api(`/projects/${project.id}/databases`).then(setDbs).catch((err) => setMsg({ tone: "err", text: err.message })), [project.id]);
  useEffect(() => { load(); }, [load]);

  async function run(label, fn, okText) {
    setBusy(label); setMsg(null);
    try { const r = await fn(); setMsg({ tone: "ok", text: okText(r) }); return true; }
    catch (err) { setMsg({ tone: "err", text: err.message }); return false; }
    finally { setBusy(""); load(); }
  }
  const uploadSqlite = (file) => {
    if (!file) return;
    const form = new FormData();
    form.append("name", file.name.replace(/\.(sqlite3?|db)$/i, ""));
    form.append("file", file);
    run(t("db.uploading", { name: file.name }), () => api(`/projects/${project.id}/databases/sqlite`, { method: "POST", form }), (r) => t("db.connected", { name: r.name, n: r.tables.length }));
  };

  return (
    <section className="stack db-section">
      <header className="section-head">
        <div><h2><Icon name="database" size={18} /> {t("db.title")}</h2>
          <p className="muted">{t("db.intro")}</p></div>
        {project.can_manage && (
          <div className="row-wrap">
            <button className="btn sm" disabled={!!busy} onClick={() => run(t("db.addingDemo"), () => api(`/projects/${project.id}/databases/demo`, { method: "POST" }), (r) => t("db.connectedList", { name: r.name, list: r.tables.map((x) => x.name).join(", ") }))}>
              <Icon name="sparkle" size={13} /> {t("db.addDemo")}</button>
            <label className={`btn sm${busy ? " disabled" : ""}`}><Icon name="upload" size={13} /> {t("db.uploadSqlite")}
              <input type="file" accept=".sqlite,.sqlite3,.db" className="sr-only" disabled={!!busy} onChange={(e) => { uploadSqlite(e.target.files?.[0]); e.target.value = ""; }} /></label>
            <button className="btn sm" disabled={!!busy} onClick={() => setPgOpen(pgOpen === "postgres" ? "" : "postgres")}><Icon name="plus" size={13} /> PostgreSQL</button>
            <button className="btn sm" disabled={!!busy} onClick={() => setPgOpen(pgOpen === "mysql" ? "" : "mysql")}><Icon name="plus" size={13} /> MySQL</button>
            <button className="btn sm" disabled={!!busy} onClick={() => setPgOpen(pgOpen === "mongodb" ? "" : "mongodb")}><Icon name="plus" size={13} /> MongoDB</button>
          </div>
        )}
      </header>
      {pgOpen && <ServerForm key={pgOpen} engine={pgOpen} busy={!!busy} onCancel={() => setPgOpen("")}
        onSubmit={async (body) => { if (await run(t("db.connecting", { name: body.name }), () => api(`/projects/${project.id}/databases/${pgOpen}`, { method: "POST", body }), (r) => t("db.connected", { name: r.name, n: r.tables.length }))) setPgOpen(""); }} />}
      {busy && <div className="progress indeterminate" role="status"><span /><em>{busy}…</em></div>}
      {msg && <p className={`inline-msg ${msg.tone}`} role={msg.tone === "err" ? "alert" : "status"}><Icon name={msg.tone === "err" ? "alert" : "check"} size={14} /> {msg.text}</p>}
      <div className="card">
        {dbs === null ? <div className="skeleton-line" /> : dbs.length === 0 ? (
          <div className="empty small-empty"><Icon name="database" size={22} /><p>{t("db.none")}</p>
            {!project.can_manage && <p className="muted small">{t("db.adminsConnect")}</p>}</div>
        ) : (
          <ul className="source-list">{dbs.map((db) => <Connection key={db.id} db={db} project={project} busy={busy} run={run} ask={ask} />)}</ul>
        )}
      </div>
      {dialog}
    </section>
  );
}
