// Settings > API tokens: personal tokens for programs ("Authorization: Bearer ba_..."). A token acts as you, with
// your roles, but cannot manage tokens, change your password or link accounts. It is shown once, when created.
import { useEffect, useState } from "react";
import { api } from "./api.js";
import { timeAgo } from "./format.js";
import Icon from "./Icon.jsx";
import { useLang } from "./i18n/index.js";

export default function ApiTokens() {
  const { t } = useLang();
  const [list, setList] = useState(null);
  const [name, setName] = useState("");
  const [days, setDays] = useState("90");
  const [fresh, setFresh] = useState(null);
  const [copied, setCopied] = useState(false);
  const [msg, setMsg] = useState(null);
  const load = () => api("/auth/tokens").then(setList).catch((err) => setMsg({ tone: "err", text: err.message }));
  useEffect(() => { load(); }, []);

  async function create(e) {
    e.preventDefault(); setMsg(null); setCopied(false);
    try {
      const r = await api("/auth/tokens", { method: "POST", body: { name, days: days === "never" ? null : Number(days) } });
      setFresh(r); setName(""); load();
    } catch (err) { setMsg({ tone: "err", text: err.message }); }
  }
  async function revoke(id) {
    setMsg(null);
    try { await api(`/auth/tokens/${id}`, { method: "DELETE" }); if (fresh?.id === id) setFresh(null); setMsg({ tone: "ok", text: t("tokens.revoked") }); load(); }
    catch (err) { setMsg({ tone: "err", text: err.message }); }
  }

  return (
    <div className="card stack">
      <h3>{t("tokens.title")}</h3>
      <p className="muted small">{t("tokens.intro")}</p>
      <form className="row-wrap" onSubmit={create}>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("tokens.namePlaceholder")} aria-label={t("tokens.name")} required maxLength={60} />
        <select value={days} onChange={(e) => setDays(e.target.value)} aria-label={t("tokens.expires")}>
          <option value="30">{t("tokens.days", { n: 30 })}</option>
          <option value="90">{t("tokens.days", { n: 90 })}</option>
          <option value="365">{t("tokens.days", { n: 365 })}</option>
          <option value="never">{t("tokens.never")}</option>
        </select>
        <button className="btn small">{t("tokens.create")}</button>
      </form>
      {fresh && (
        <div className="inline-msg ok stack" role="status">
          <strong>{t("tokens.copyNow")}</strong>
          <code className="mono token-once">{fresh.token}</code>
          <button type="button" className="btn small ghost" onClick={() => navigator.clipboard?.writeText(fresh.token).then(() => setCopied(true))}>
            {copied ? t("common.copied") : t("tokens.copy")}</button>
        </div>
      )}
      {msg && <p className={`inline-msg ${msg.tone}`} role={msg.tone === "err" ? "alert" : "status"}>{msg.text}</p>}
      {list && list.length === 0 && <p className="muted small">{t("tokens.none")}</p>}
      {list && list.map((x) => (
        <div key={x.id} className="linked-row">
          <span className="linked-name"><Icon name="lock" size={14} /> {x.name}</span>
          <span className="muted small">
            <span className="mono">{x.hint}</span> · {x.last_used_at ? t("tokens.used", { when: timeAgo(x.last_used_at) }) : t("tokens.unused")}
            {" · "}{x.expires_at ? t("tokens.expiresOn", { date: new Date(x.expires_at).toLocaleDateString() }) : t("tokens.noExpiry")}
          </span>
          <span className="linked-actions"><button type="button" className="btn small ghost" onClick={() => revoke(x.id)}>{t("tokens.revoke")}</button></span>
        </div>
      ))}
    </div>
  );
}
