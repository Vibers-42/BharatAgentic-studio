// Settings for the selected node. Agent: model (all four), language, local-only. Guardrails: which checks.
// Sources: upload a PDF, fetch a docs link or download a GitHub repo into THIS saved graph's documents
// (?graph_id=...), with the stored chunks shown from the api. Tools: what they do, the MCP server's
// read-only tools (listed live from the mcp-runner), and a keyboard-friendly "connect to Agent" switch.
import Icon from "../Icon.jsx";
import { useEffect, useState } from "react";
import { api, upload } from "../api.js";
import { kindOf, NODE_KINDS } from "./graphModel.js";
import { t, useLang } from "../i18n/index.js";
import { kindLabel } from "./PipelineNode.jsx";

const CHECKS = ["empty", "abuse", "off_topic"];
const ABOUT = ["input", "router", "output", "tool_calculator", "tool_datetime", "tool_web", "tool_http"];

function Field({ label, children, hint }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

function Switch({ checked, onChange, label, hint, disabled }) {
  return (
    <label className={`switch-row${disabled ? " disabled" : ""}`}>
      <span>
        <span className="switch-label">{label}</span>
        {hint && <span className="field-hint">{hint}</span>}
      </span>
      <input type="checkbox" role="switch" className="switch" checked={checked} disabled={disabled}
        onChange={(e) => onChange(e.target.checked)} aria-label={label} />
    </label>
  );
}

function McpTools({ tools, allowWrite, name }) {
  const server = tools?.mcp_servers?.find((s) => s.name === name) || tools?.mcp_servers?.[0];
  if (!tools) return <div className="skeleton-line" />;
  if (!server?.ok) return <p className="inline-msg err"><Icon name="alert" size={14} /> {server?.error || t("config.mcpDown")}</p>;
  return (
    <ul className="mcp-tools">
      {server.tools.map((x) => (
        <li key={x.name}>
          <span className="mono">{x.name}</span>
          <span className={`pill ${x.read_only ? "ok" : "warn"}`}>{x.read_only ? t("db.readOnly") : server.external ? t("config.everyCallAsks") : allowWrite ? t("config.writesAsk") : t("config.writesOff")}</span>
          <span className="muted small">{x.description}</span>
        </li>
      ))}
    </ul>
  );
}

export default function ConfigPanel({ node, models, project, sources = [], canEdit = true, tools, connected, onConnect, onConfig, onDelete, errors, onChangedSources }) {
  useLang(); // re-render when the language changes
  if (!node) {
    return (
      <div className="empty small-empty">
        <Icon name="builder" size={22} />
        <p>{t("config.select")}</p>
        <p className="muted small">{t("config.drag")}</p>
      </div>
    );
  }
  const { type, config } = node.data;
  const kind = kindOf(type, config);
  const spec = NODE_KINDS[kind];
  const set = (key, value) => onConfig({ ...config, [key]: value });
  const isExtra = spec.group !== "main";

  return (
    <div className="inspector">
      <div className="inspector-head">
        <span className={`chip-icon group-${spec.group}`}><Icon name={kind} size={16} /></span>
        <div>
          <strong>{kindLabel(kind, spec.label)}</strong>
          <div className="muted mono small">{node.id} · {type}</div>
        </div>
      </div>

      {errors?.length > 0 && (
        <div className="inline-msg err" role="alert">
          <Icon name="alert" size={14} />
          <span>{errors.join(" ")}</span>
        </div>
      )}

      {ABOUT.includes(type) && <p className="muted">{t(`config.about.${type}`)}</p>}

      {type === "router" && (
        <Field label={t("config.howDecides")} hint={config.mode === "model" ? t("config.modelHint") : t("config.rulesHint")}>
          <select value={config.mode || "rules"} disabled={!canEdit} aria-label={t("config.routerMode")}
            onChange={(e) => onConfig(e.target.value === "model" ? { ...config, mode: "model" } : (({ mode, ...rest }) => rest)(config))}>
            <option value="rules">{t("config.rules")}</option>
            <option value="model">{t("config.modelPlans")}</option>
          </select>
        </Field>
      )}
      {type === "router" && config.mode === "model" && (
        <>
          <Field label={t("config.maxSteps")} hint={t("config.maxStepsHint")}>
            <select value={config.max_steps || 4} disabled={!canEdit} aria-label={t("config.maxSteps")}
              onChange={(e) => set("max_steps", Number(e.target.value))}>
              {[4, 6, 8].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </Field>
          <Switch label={t("config.subagents")} checked={config.subagents === true} disabled={!canEdit}
            hint={t("config.subagentsHint")} onChange={(on) => set("subagents", on)} />
        </>
      )}

      {type === "agent" && (
        <>
          <Field label={t("usage.model")} hint={models.find((m) => m.key === (config.model || "groq"))?.why_not_ready || t("config.modelOverride")}>
            <select value={config.model || "groq"} onChange={(e) => set("model", e.target.value)} aria-label={t("config.agentModel")}>
              {models.filter((m) => (!config.local_only || m.local) && (m.ready || m.key === (config.model || "groq"))).map((m) => (
                <option key={m.key} value={m.key}>{m.label}{m.local ? "" : ` · ${t("config.cloud")}`}{m.ready ? "" : ` (${t("status.notSetUp")})`}</option>
              ))}
            </select>
          </Field>
          <Field label={t("config.answerLang")}>
            <select value={config.language || "en"} onChange={(e) => set("language", e.target.value)} aria-label={t("config.answerLang")}>
              <option value="en">English</option>
              <option value="te">తెలుగు · Telugu</option>
              <option value="hi">हिन्दी · Hindi</option>
            </select>
          </Field>
          <Field label={t("config.role")} hint={t("config.roleHint")}>
            <textarea value={config.instructions || ""} rows={3} maxLength={800} disabled={!canEdit}
              onChange={(e) => onConfig(e.target.value ? { ...config, instructions: e.target.value } : (({ instructions, ...rest }) => rest)(config))}
              placeholder={t("config.rolePlaceholder")} aria-label={t("config.role")} />
          </Field>
          <Switch label={t("projects.localOnly")} checked={config.local_only === true}
            hint={t("config.localHint")}
            onChange={(on) => onConfig({ ...config, local_only: on,
              model: on && !models.find((m) => m.key === config.model)?.local ? "local" : config.model })} />
        </>
      )}

      {type === "guardrails" && (
        <div className="stack">
          <span className="field-label">{t("config.block")}</span>
          {CHECKS.map((c) => (
            <label key={c} className="check-row">
              <input type="checkbox" checked={(config.block || []).includes(c)}
                onChange={(e) => set("block", e.target.checked ? [...(config.block || []), c] : (config.block || []).filter((x) => x !== c))} />
              {t(`config.checks.${c}`)}
            </label>
          ))}
          <span className="field-label">{t("config.alwaysOn")}</span>
          <span className="check-row muted"><Icon name="lock" size={13} /> {t("config.injection")}</span>
          <span className="check-row muted"><Icon name="lock" size={13} /> {t("config.pii")}</span>
        </div>
      )}

      {(type === "source_doc" || type === "source_repo") && (
        <ProjectSource key={node.id} kind={kind} config={config} project={project} sources={sources} canEdit={canEdit}
          onPick={(id) => onConfig({ ...config, source_ref: id })} onChangedSources={onChangedSources} />
      )}

      {type === "tool_http" && (
        <>
          <Field label={t("config.httpBase")} hint={t("config.httpBaseHint")}>
            <input value={config.base_url || ""} disabled={!canEdit} inputMode="url" placeholder={"https://api.example.org/v1/"}
              onChange={(e) => set("base_url", e.target.value.trim())} aria-label={t("config.httpBase")} />
          </Field>
          <Field label={t("config.httpName")}>
            <input value={config.name || ""} disabled={!canEdit} maxLength={40} onChange={(e) => set("name", e.target.value)} aria-label={t("config.httpName")} />
          </Field>
          <Switch label={t("config.httpPost")} checked={config.allow_post === true} disabled={!canEdit}
            hint={t("config.httpPostHint")} onChange={(on) => set("allow_post", on)} />
        </>
      )}

      {type === "tool_sql" && (
        <DatabasePicker key={node.id} config={config} project={project} canEdit={canEdit} onConfig={onConfig} />
      )}

      {type === "tool_mcp" && (
        <>
          <Field label={t("config.server")} hint={t("config.serverHint")}>
            <select value={config.server || ""} aria-label={t("config.server")} onChange={(e) => {
              const s = (tools?.mcp_servers || []).find((x) => x.name === e.target.value);
              const { name, ...rest } = config;
              onConfig({ ...rest, server: e.target.value, ...(s?.external ? { name: s.label } : {}) });
            }}>
              {!config.server && <option value="">{t("config.choose")}</option>}
              {(tools?.mcp_servers || [{ name: "orders-db" }]).map((s) => <option key={s.name} value={s.name}>{s.label || s.name}</option>)}
            </select>
          </Field>
          <Switch label={t("config.allowActions")} checked={config.allow_write === true} disabled={!canEdit}
            hint={t("config.allowActionsHint")}
            onChange={(on) => onConfig(on ? { ...config, mode: "read_write", allow_write: true }
              : (({ allow_write, ...rest }) => ({ ...rest, mode: "read_only" }))(config))} />
          <div className="stack">
            <span className="field-label">{t("config.toolsOn", { server: config.server || "—" })}</span>
            <McpTools tools={tools} allowWrite={config.allow_write === true} name={config.server} />
          </div>
        </>
      )}

      {type.startsWith("tool_") && (
        <Field label={t("config.approval")} hint={t("config.approvalHint")}>
          <select value={config.approval || "default"} disabled={!canEdit} aria-label={t("config.approval")}
            onChange={(e) => onConfig(e.target.value === "default"
              ? (({ approval, ...rest }) => rest)(config) : { ...config, approval: e.target.value })}>
            <option value="default">{t("config.approvalDefault")}</option>
            <option value="always">{t("config.approvalAlways")}</option>
            <option value="never">{t("config.approvalNever")}</option>
          </select>
        </Field>
      )}

      {isExtra && (
        <Switch label={t("config.connected")} checked={connected} onChange={onConnect}
          hint={t("config.connectedHint")} />
      )}

      {isExtra && (
        <button className="btn ghost subtle-danger" onClick={onDelete}><Icon name="trash" size={14} /> {t("config.removeBlock")}</button>
      )}
      {!isExtra && <p className="muted small">{t("config.mainLine")}</p>}
    </div>
  );
}


// A Database block points at one of the project's database connections (config.connection_ref). The agent writes the
// SQL; the api checks it (one statement, allowed tables only, read-only unless writes are on for both the connection
// and this block) and every write waits for approval.
function DatabasePicker({ config, project, canEdit, onConfig }) {
  const [dbs, setDbs] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api(`/projects/${project.id}/databases`).then(setDbs).catch((err) => setError(err.message)); }, [project.id]);
  const current = dbs?.find((d) => d.id === config.connection_ref);
  const pick = (id) => {
    const d = dbs.find((x) => x.id === id);
    onConfig(d ? { ...config, connection_ref: d.id, name: d.name, allow_write: config.allow_write && d.allow_write ? true : undefined }
      : (({ connection_ref, name, ...rest }) => rest)(config));
  };
  return (
    <div className="stack">
      <p className="muted">{t("config.sqlAbout")}</p>
      <label className="field">
        <span className="field-label">{t("db.database")}</span>
        <select value={config.connection_ref || ""} disabled={!canEdit || !dbs} onChange={(e) => pick(e.target.value ? Number(e.target.value) : undefined)} aria-label={t("db.database")}>
          <option value="">{dbs?.length === 0 ? t("config.noDbs") : t("config.chooseDb")}</option>
          {(dbs || []).map((d) => <option key={d.id} value={d.id}>{d.name} ({t("db.nTables", { n: d.tables.length })})</option>)}
        </select>
        <span className="field-hint">{current ? `${current.summary}. ${t("config.tables")}: ${(current.allowed_tables?.length ? current.allowed_tables : current.tables.map((x) => x.name)).join(", ")}.`
          : t("config.connectDbs")}</span>
      </label>
      {current && (
        <Switch label={t("config.allowRows")} checked={config.allow_write === true} disabled={!canEdit || !current.allow_write}
          hint={current.allow_write ? t("config.allowRowsHint") : t("config.writingOff")}
          onChange={(on) => onConfig(on ? { ...config, allow_write: true } : (({ allow_write, ...rest }) => rest)(config))} />
      )}
      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
    </div>
  );
}


// A source block points at one source of the project's knowledge (config.source_ref). Pick an existing one (it is
// reused, not uploaded again), or add a new file or link to the project, which is then picked.
function ProjectSource({ kind, config, project, sources, canEdit, onPick, onChangedSources }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [link, setLink] = useState(config.url || "");  // a generated agent may already suggest the address
  const fits = sources.filter((s) => (kind === "repo" ? s.kind === "repo" : kind === "url" ? s.kind === "url" : !["url", "repo"].includes(s.kind)));
  const current = sources.find((s) => s.id === config.source_ref);

  async function add(fn, label) {
    setBusy(label); setError("");
    try { const r = await fn(); await onChangedSources(); onPick(r.id); }
    catch (err) { setError(err.message); }
    finally { setBusy(""); }
  }
  return (
    <div className="stack">
      <label className="field">
        <span className="field-label">{t("config.knowledge")}</span>
        <select value={config.source_ref || ""} disabled={!canEdit} onChange={(e) => onPick(e.target.value ? Number(e.target.value) : undefined)} aria-label={t("config.knowledge")}>
          <option value="">{t("config.chooseSource")}</option>
          {fits.map((s) => <option key={s.id} value={s.id}>{s.title} ({s.status}{s.status === "ready" ? `, ${t("builder.chunks", { n: s.chunk_count })}` : ""})</option>)}
        </select>
        <span className="field-hint">{current ? t("config.addedBy", { name: current.uploaded_by_name, n: current.used_by_agents }) : t("config.shared")}</span>
      </label>
      {canEdit && project.can_contribute && (
        kind === "pdf" ? (
          <label className={`dropzone${busy ? " disabled" : ""}`}>
            <input type="file" className="sr-only" accept=".pdf,.txt,.md,.markdown,.docx,.csv,.xlsx" disabled={!!busy}
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) add(() => upload(`/projects/${project.id}/sources/file`, f), t("config.indexingFile", { name: f.name })); }} />
            <Icon name="upload" size={16} /><span>{t("config.addFile")}</span>
          </label>
        ) : (
          <form className="link-form" onSubmit={(e) => { e.preventDefault(); add(() => api(`/projects/${project.id}/sources/${kind}`, { method: "POST", body: { url: link.trim() } }), t("config.indexing")); }}>
            <input value={link} onChange={(e) => setLink(e.target.value)} placeholder={kind === "repo" ? "https://github.com/owner/repo" : "https://docs.example.com/page"}
              aria-label={kind === "repo" ? t("config.repoAddr") : t("config.linkAddr")} disabled={!!busy} />
            <button className="btn" disabled={!!busy || !link.trim()}>{kind === "repo" ? t("config.download") : t("config.fetch")}</button>
          </form>
        )
      )}
      {busy && <div className="progress indeterminate" role="status"><span /><em>{busy}: {t("config.reading")}</em></div>}
      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
    </div>
  );
}
