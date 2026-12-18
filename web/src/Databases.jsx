// Project databases, on the Knowledge page: connect PostgreSQL, upload a SQLite file or add the demo clinic database;
// choose which tables agents may read, whether they may write (each write still needs approval), and try a read-only
// query. Owners and admins manage connections; contributors can try queries; viewers see the list.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { useConfirm } from "./App.jsx";
import { timeAgo } from "./format.js";
import Icon from "./Icon.jsx";

const EMPTY_PG = { name: "", host: "host.docker.internal", port: 5432, dbname: "", user: "", password: "", sslmode: "prefer" };

export function ResultTable({ columns = [], rows = [], truncated, changed }) {
  if (changed != null) return <p className="inline-msg ok"><Icon name="check" size={14} /> {changed} row(s) changed.</p>;
  if (!columns.length) return null;
  return (
    <div className="result-table-wrap">
      <table className="result-table">
        <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={columns.length} className="muted">No rows</td></tr>}
          {rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j}>{v == null ? <span className="muted">null</span> : String(v)}</td>)}</tr>)}
        </tbody>
      </table>
      {truncated && <p className="muted small">More rows exist; only the first ones are shown.</p>}
    </div>
  );
}

function PostgresForm({ busy, onSubmit, onCancel }) {
  const [f, setF] = useState(EMPTY_PG);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="card stack" onSubmit={(e) => { e.preventDefault(); onSubmit({ ...f, port: Number(f.port) || 5432 }); }}>
      <strong>Connect PostgreSQL</strong>
      <div className="form-grid">
        <label className="field"><span className="field-label">Name</span><input value={f.name} onChange={set("name")} placeholder="Orders database" required /></label>
        <label className="field"><span className="field-label">Host</span><input value={f.host} onChange={set("host")} required /></label>
        <label className="field"><span className="field-label">Port</span><input value={f.port} onChange={set("port")} inputMode="numeric" /></label>
        <label className="field"><span className="field-label">Database</span><input value={f.dbname} onChange={set("dbname")} required /></label>
        <label className="field"><span className="field-label">User</span><input value={f.user} onChange={set("user")} autoComplete="off" required /></label>
        <label className="field"><span className="field-label">Password</span><input type="password" value={f.password} onChange={set("password")} autoComplete="new-password" /></label>
        <label className="field"><span className="field-label">SSL</span>
          <select value={f.sslmode} onChange={set("sslmode")}>{["prefer", "require", "disable", "verify-full"].map((m) => <option key={m}>{m}</option>)}</select></label>
      </div>
      <span className="field-hint">The connection is tested before it is saved. The password is stored encrypted and never shown again. Use a database user with read-only rights where you can. A database on this computer is reached as host.docker.internal.</span>
      <div className="row-wrap">
        <button className="btn" disabled={busy}>Test and save</button>
        <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function Connection({ db, project, busy, run, ask }) {
  const [open, setOpen] = useState(false);
  const [sql, setSql] = useState(() => (db.tables[0] ? `SELECT * FROM ${db.tables[0].name} LIMIT 10` : ""));
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const allowed = db.allowed_tables?.length ? db.allowed_tables : db.tables.map((t) => t.name);
  const manage = db.can_manage;

  async function tryQuery(e) {
    e.preventDefault(); setError(""); setResult(null);
    try { setResult(await api(`/databases/${db.id}/query`, { method: "POST", body: { sql } })); }
    catch (err) { setError(err.message); }
  }
  const patch = (body, text) => run(text, () => api(`/databases/${db.id}`, { method: "PATCH", body }), () => text.replace("Saving", "Saved"));
  const toggleTable = (name, on) => {
    const next = on ? [...allowed, name] : allowed.filter((t) => t !== name);
    if (!next.length) return;
    patch({ allowed_tables: next.length === db.tables.length ? [] : next }, `Saving tables for ${db.name}`);
  };

  return (
    <li className={`source-row${open ? " open" : ""}`}>
      <button className="source-row-head" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="chip-icon kind-db"><Icon name="database" size={15} /></span>
        <span className="grow"><strong>{db.name}</strong>
          <span className="muted small block">{db.summary} · {db.tables.length} table{db.tables.length === 1 ? "" : "s"} · {timeAgo(db.created_at)}</span></span>
        <span className={`pill ${db.allow_write ? "warn" : "ok"}`}>{db.allow_write ? "writes need approval" : "read-only"}</span>
        {db.last_error && <span className="pill err">error</span>}
      </button>
      {open && (
        <div className="source-detail stack">
          {db.last_error && <p className="inline-msg err"><Icon name="alert" size={14} /> {db.last_error}</p>}
          <div>
            <span className="field-label">Tables agents may use</span>
            <div className="table-chips">
              {db.tables.map((t) => (
                <label key={t.name} className="check-row" title={t.columns.join(", ")}>
                  <input type="checkbox" checked={allowed.includes(t.name)} disabled={!manage || !!busy} onChange={(e) => toggleTable(t.name, e.target.checked)} />
                  <span className="mono">{t.name}</span> <span className="muted small">({t.columns.length} columns)</span>
                </label>
              ))}
            </div>
          </div>
          {manage && (
            <div className="row-wrap">
              <label className="check-row">
                <input type="checkbox" checked={db.allow_write} disabled={!!busy}
                  onChange={(e) => patch({ allow_write: e.target.checked }, `Saving write access for ${db.name}`)} />
                Allow agents to change rows (INSERT, UPDATE, DELETE). Every change waits for a person to approve it.
              </label>
              <label className="check-row">Rows per answer
                <select value={db.row_limit} disabled={!!busy} onChange={(e) => patch({ row_limit: Number(e.target.value) }, `Saving row limit for ${db.name}`)}>
                  {[10, 25, 50, 100, 200].map((n) => <option key={n}>{n}</option>)}
                </select>
              </label>
            </div>
          )}
          {project.can_contribute && (
            <form className="stack" onSubmit={tryQuery}>
              <span className="field-label">Try a read-only query</span>
              <textarea className="mono" rows={2} value={sql} onChange={(e) => setSql(e.target.value)} aria-label="SQL query" />
              <div className="row-wrap"><button className="btn sm" disabled={!sql.trim()}><Icon name="play" size={13} /> Run</button>
                {result && <span className="muted small">{result.rows.length} row(s) in {result.ms} ms</span>}</div>
              {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
              {result && <ResultTable {...result} />}
            </form>
          )}
          <div className="row-wrap">
            <button className="btn sm" disabled={!!busy} onClick={() => run(`Testing ${db.name}`, () => api(`/databases/${db.id}/test`, { method: "POST" }),
              (r) => (r.ok ? `${db.name} works: ${r.connection.tables.length} tables.` : `${db.name}: ${r.error}`))}><Icon name="refresh" size={13} /> Test and refresh tables</button>
            {manage && (
              <button className="btn ghost sm subtle-danger" onClick={() => ask(`Remove the database "${db.name}"? Agents that use it stop working until another database is picked.${db.engine === "sqlite" ? " The uploaded file is deleted." : " The database itself is not touched."}`,
                () => run(`Removing ${db.name}`, () => api(`/databases/${db.id}`, { method: "DELETE" }), () => `Removed ${db.name}.`))}><Icon name="trash" size={13} /> Remove</button>
            )}
          </div>
        </div>
      )}
    </li>
  );
}

export default function Databases({ project }) {
  const [dbs, setDbs] = useState(null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(null);
  const [pgOpen, setPgOpen] = useState(false);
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
    run(`Uploading ${file.name}`, () => api(`/projects/${project.id}/databases/sqlite`, { method: "POST", form }), (r) => `${r.name} is connected: ${r.tables.length} tables.`);
  };

  return (
    <section className="stack db-section">
      <header className="section-head">
        <div><h2><Icon name="database" size={18} /> Databases</h2>
          <p className="muted">Live records agents can query with SQL, next to your documents. Read-only unless you allow changes; every change needs approval.</p></div>
        {project.can_manage && (
          <div className="row-wrap">
            <button className="btn sm" disabled={!!busy} onClick={() => run("Adding the demo clinic database", () => api(`/projects/${project.id}/databases/demo`, { method: "POST" }), (r) => `${r.name} is connected: ${r.tables.map((t) => t.name).join(", ")}.`)}>
              <Icon name="sparkle" size={13} /> Add demo clinic database</button>
            <label className={`btn sm${busy ? " disabled" : ""}`}><Icon name="upload" size={13} /> Upload SQLite
              <input type="file" accept=".sqlite,.sqlite3,.db" className="sr-only" disabled={!!busy} onChange={(e) => { uploadSqlite(e.target.files?.[0]); e.target.value = ""; }} /></label>
            <button className="btn sm" disabled={!!busy} onClick={() => setPgOpen(!pgOpen)}><Icon name="plus" size={13} /> PostgreSQL</button>
          </div>
        )}
      </header>
      {pgOpen && <PostgresForm busy={!!busy} onCancel={() => setPgOpen(false)}
        onSubmit={async (body) => { if (await run(`Connecting ${body.name}`, () => api(`/projects/${project.id}/databases/postgres`, { method: "POST", body }), (r) => `${r.name} is connected: ${r.tables.length} tables.`)) setPgOpen(false); }} />}
      {busy && <div className="progress indeterminate" role="status"><span /><em>{busy}…</em></div>}
      {msg && <p className={`inline-msg ${msg.tone}`} role={msg.tone === "err" ? "alert" : "status"}><Icon name={msg.tone === "err" ? "alert" : "check"} size={14} /> {msg.text}</p>}
      <div className="card">
        {dbs === null ? <div className="skeleton-line" /> : dbs.length === 0 ? (
          <div className="empty small-empty"><Icon name="database" size={22} /><p>No database connected yet.</p>
            {!project.can_manage && <p className="muted small">Workspace owners and admins connect databases.</p>}</div>
        ) : (
          <ul className="source-list">{dbs.map((db) => <Connection key={db.id} db={db} project={project} busy={busy} run={run} ask={ask} />)}</ul>
        )}
      </div>
      {dialog}
    </section>
  );
}
