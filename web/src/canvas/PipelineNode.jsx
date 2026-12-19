// One canvas node, for all nine types. It shows the node's kind, id, its settings, what it holds (sources:
// chunks and file from the api's source listing) or last did (tools: the latest call and result), and its
// live status from the run's SSE events (running / done / blocked / skipped / error; sources: searched /
// cited; tools: called / cited). Handles: the main line flows top to bottom (Input only sends, Output only
// receives); sources send from their right side into the Agent's left handle, tools from their left side
// into its right handle.
import { Handle, Position } from "@xyflow/react";
import Icon from "../Icon.jsx";
import { NODE_KINDS, summary } from "./graphModel.js";
import { t } from "../i18n/index.js";

// "builder.status.running" etc.; an unknown status shows as it is.
const statusText = (s) => { const k = `builder.status.${s}`; const v = t(k); return v === k ? s : v; };
// The block's name in the chosen language ("builder.kinds.agent"), else the English label from graphModel.
export const kindLabel = (kind, fallback) => { const k = `builder.kinds.${kind}`; const v = t(k); return v === k ? fallback : v; };

const KIND_ICON = {
  input: "input", guardrails: "guardrails", router: "router", agent: "agent", output: "output",
  pdf: "pdf", url: "url", repo: "repo", calculator: "calculator", mcp: "mcp", database: "database",
  datetime: "clock", web: "link", http: "link",
};

function SourceLine({ data }) {
  const info = data.source;
  if (!info) {
    const wanted = data.config.title;  // set by a generated agent: what this block should hold
    return <span className="node-line warn" title={wanted}><Icon name="alert" size={13} /> {wanted ? t("builder.add", { what: wanted }) : t("builder.chooseKnowledge")}</span>;
  }
  if (info.status !== "ready") return <span className="node-line warn"><Icon name="alert" size={13} /> {info.file}: {info.status}</span>;
  return (
    <span className="node-line ok" title={info.file_names?.join("\n")}>
      <Icon name="check" size={13} /> {t("builder.chunks", { n: info.chunks })} · {info.file}
    </span>
  );
}

function ToolLine({ data }) {
  const tl = data.tool;
  if (!tl) return null;
  if (tl.pending) return <span className="node-line running">{t("builder.calling", { tool: tl.tool })}</span>;
  return tl.ok ? (
    <span className="node-line ok mono" title={tl.output}>{tl.tool === "calculator" ? tl.output : tl.table ? (tl.table.changed != null ? t("db.changed", { n: tl.table.changed }) : t("builder.rows", { n: `${tl.table.rows.length}${tl.table.truncated ? "+" : ""}` })) : `${tl.tool} ✓`}</span>
  ) : (
    <span className="node-line err" title={tl.error}><Icon name="alert" size={13} /> {tl.error}</span>
  );
}

function agentSummary(data) {
  const c = data.config;
  const lang = t(`analytics.langs.${c.language || "en"}`);
  return `${data.modelLabel || c.model || "groq"} · ${lang}`;
}

export default function PipelineNode({ id, data, selected }) {
  const spec = NODE_KINDS[data.kind];
  const group = spec?.group || "main";
  const status = data.status;
  const classes = ["pnode", `pnode-${group}`, `kind-${data.kind}`, status ? `is-${status}` : "",
    data.invalid ? "is-invalid" : "", selected ? "is-selected" : ""];
  const text = data.type === "agent" ? agentSummary(data) : data.kind === "pdf" ? "" : summary(data.type, data.config);
  return (
    <div className={classes.join(" ")} data-node-id={id} data-status={status || "idle"}
      title={data.invalid?.join("\n")} aria-label={`${kindLabel(data.kind, spec?.label || data.type)} ${id}${status ? `, ${statusText(status)}` : ""}`}>
      {data.type !== "input" && group === "main" && <Handle type="target" id="top" position={Position.Top} />}
      {data.type === "agent" && <Handle type="target" id="left" position={Position.Left} className="side-handle" />}
      {data.type === "agent" && <Handle type="target" id="right" position={Position.Right} className="side-handle" />}
      <div className="pnode-head">
        <span className="pnode-icon"><Icon name={KIND_ICON[data.kind] || "info"} size={16} /></span>
        <span className="pnode-titles">
          <strong>{kindLabel(data.kind, spec?.label || data.type)}</strong>
          <span className="pnode-id">{id}</span>
        </span>
        {status && <span className={`pnode-status s-${status}`}>{statusText(status)}</span>}
      </div>
      {text && <div className="pnode-summary" title={text}>{text}</div>}
      {data.type === "agent" && data.config.local_only && (
        <span className="node-line ok"><Icon name="lock" size={13} /> {t("projects.localOnly")}</span>
      )}
      {(data.type === "source_doc" || data.type === "source_repo") && <SourceLine data={data} />}
      {group === "tool" && <ToolLine data={data} />}
      {data.invalid && <div className="pnode-error"><Icon name="alert" size={13} /> {data.invalid[0]}</div>}
      {group === "main" && data.type !== "output" && <Handle type="source" position={Position.Bottom} />}
      {group === "source" && <Handle type="source" position={Position.Right} />}
      {group === "tool" && <Handle type="source" position={Position.Left} />}
    </div>
  );
}
