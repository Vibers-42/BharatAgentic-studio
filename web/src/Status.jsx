// System status: whether each container is reachable (GET /api/status), which models are ready
// (GET /api/models) and which read-only tools the MCP runner offers (GET /api/tools).
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";
import { useLang } from "./i18n/index.js";

const SERVICES = [["api", "builder"], ["db", "knowledge"], ["ollama", "cpu"], ["mcp_runner", "mcp"]];

export default function Status() {
  const { t } = useLang();
  const [status, setStatus] = useState(null);
  const [models, setModels] = useState(null);
  const [tools, setTools] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    const [s, m, tl] = await Promise.allSettled([api("/status"), api("/models"), api("/tools")]);
    setStatus(s.status === "fulfilled" ? s.value : null);
    setModels(m.status === "fulfilled" ? m.value : null);
    setTools(tl.status === "fulfilled" ? tl.value : null);
    if (s.status === "rejected") setError("unreachable");
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  return (
    <section className="page-pad">
      <header className="page-head">
        <div>
          <h1>{t("nav.status")}</h1>
          <p className="muted">{t("status.intro")}</p>
        </div>
        <button className="btn" onClick={load} disabled={loading}>
          {loading ? <span className="spinner" /> : <Icon name="refresh" size={15} />} {t("common.refresh")}
        </button>
      </header>

      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {t("status.unreachable")}</p>}

      <div className="card-grid four">
        {SERVICES.map(([key, icon]) => {
          const ok = status?.[key];
          return (
            <div key={key} className={`service card${loading ? " skeleton-soft" : ""}`} data-service={key} data-ok={String(Boolean(ok))}>
              <div className="service-head">
                <span className="chip-icon"><Icon name={icon} size={16} /></span>
                <span className={`pill ${loading ? "idle" : ok ? "ok" : "err"}`}>
                  <span className={`dot ${loading ? "" : ok ? "up" : "down"}`} /> {loading ? t("status.checking") : ok ? t("status.healthy") : t("status.down")}
                </span>
              </div>
              <strong>{t(`status.svc.${key}`)}</strong>
              <span className="muted small">{t(`status.about.${key}`)}{key === "db" && status?.pgvector ? ` · pgvector ${status.pgvector}` : ""}</span>
            </div>
          );
        })}
      </div>

      <div className="grid2">
        <div className="card">
          <div className="card-head"><h3>{t("status.models")}</h3>{models?.local_only && <span className="pill ok"><Icon name="lock" size={12} /> {t("status.localOnly")}</span>}</div>
          {!models ? <div className="skeleton-line" /> : (
            <ul className="model-list">
              {models.models.map((m) => (
                <li key={m.key}>
                  <span className="chip-icon"><Icon name={m.local ? "cpu" : "cloud"} size={15} /></span>
                  <span className="model-text">
                    <strong>{m.label}</strong>
                    <span className="muted small mono">{m.provider} · {m.model_id}</span>
                    {!m.ready && <span className="field-hint">{m.why_not_ready}</span>}
                  </span>
                  <span className="model-price muted small">{m.local ? t("status.noFee") : m.priced ? t("status.price", { i: m.input_per_million_usd, o: m.output_per_million_usd }) : t("status.noPrice")}</span>
                  <span className={`pill ${m.ready ? "ok" : "warn"}`}>{m.ready ? t("status.ready") : t("status.notSetUp")}</span>
                </li>
              ))}
            </ul>
          )}
          {models && <p className="muted small">{t("status.fallback", { chain: models.fallback?.join?.(" → ") || "local", date: models.prices_checked_on })}</p>}
        </div>
        <div className="card">
          <div className="card-head"><h3>{t("status.tools")}</h3></div>
          <ul className="model-list">
            <li>
              <span className="chip-icon"><Icon name="calculator" size={15} /></span>
              <span className="model-text"><strong>{t("status.calculator")}</strong><span className="muted small">{tools?.calculator?.operations || t("status.safeMath")}</span></span>
              <span className="pill ok">{t("status.ready")}</span>
            </li>
            {(tools?.mcp_servers || []).map((s) => (
              <li key={s.name}>
                <span className="chip-icon"><Icon name="mcp" size={15} /></span>
                <span className="model-text">
                  <strong>{t("status.mcpTool", { name: s.name })}</strong>
                  <span className="muted small">{s.ok ? s.tools.map((x) => `${x.name}${x.read_only ? "" : ` ${t("status.writesBlocked")}`}`).join(", ") : s.error}</span>
                </span>
                <span className={`pill ${s.ok ? "ok" : "err"}`}>{s.ok ? t("status.readOnlyCount", { n: s.tools.filter((x) => x.read_only).length }) : t("status.down")}</span>
              </li>
            ))}
            {!tools && <div className="skeleton-line" />}
          </ul>
          <p className="muted small">{t("status.keys", { gemini: status?.keys?.gemini ? t("status.set") : t("status.missing"), groq: status?.keys?.groq ? t("status.set") : t("status.missing") })}</p>
        </div>
      </div>
    </section>
  );
}
