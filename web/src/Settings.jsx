// Settings: the company's name and description (owners), your password, and the GitHub / Google accounts you sign
// in with. Changing the password signs out every other session of your account. Connecting GitHub with private
// repository access lets Knowledge read your private repositories (the token is stored encrypted on the server).
import { useEffect, useState } from "react";
import { api } from "./api.js";
import ApiTokens from "./ApiTokens.jsx";
import { oauthError } from "./AuthPages.jsx";
import Icon from "./Icon.jsx";
import LangSwitch from "./LangSwitch.jsx";
import { replayTour } from "./Onboarding.jsx";
import { useLang } from "./i18n/index.js";

export default function Settings({ org, session, reloadMe }) {
  const { t } = useLang();
  const [form, setForm] = useState({ name: org?.name || "", description: "" });
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm_password: "" });
  const [msg, setMsg] = useState(() => { const e = oauthError(); return e ? { tone: "err", text: e } : null; });
  const [linked, setLinked] = useState(null);
  const say = (tone, text) => setMsg({ tone, text });
  const loadLinked = () => api("/auth/oauth/accounts").then(setLinked).catch(() => setLinked(null));
  useEffect(() => { loadLinked(); }, []);
  async function disconnect(provider) {
    try { await api(`/auth/oauth/${provider}`, { method: "DELETE" }); await loadLinked(); say("ok", t("settings.disconnected")); }
    catch (err) { say("err", err.message); }
  }
  async function saveOrg(e) {
    e.preventDefault();
    try { await api(`/orgs/${org.id}`, { method: "PATCH", body: form }); await reloadMe(); say("ok", t("settings.saved")); } catch (err) { say("err", err.message); }
  }
  async function savePw(e) {
    e.preventDefault();
    try { await api("/auth/password", { method: "POST", body: pw }); await reloadMe(); await loadLinked(); setPw({ current_password: "", new_password: "", confirm_password: "" }); say("ok", t("settings.changed")); }
    catch (err) { say("err", err.message); }
  }
  return (
    <section className="page-pad narrow">
      <header className="page-head"><div><h1>{t("settings.title")}</h1></div></header>
      {msg && <p className={`inline-msg ${msg.tone}`} role="status"><Icon name={msg.tone === "ok" ? "check" : "alert"} size={14} /> {msg.text}</p>}
      <div className="card stack">{/* Task 6: language and tour */}
        <h3>{t("settings.language")}</h3>
        <p className="muted small">{t("settings.languageHint")}</p>
        <LangSwitch />
        <h3>{t("settings.tour")}</h3>
        <p className="muted small">{t("settings.tourHint")}</p>
        <button type="button" className="btn" onClick={replayTour}>{t("settings.replay")}</button>
      </div>
      {org?.kind === "company" && org.role === "owner" && (
        <form className="card stack form" onSubmit={saveOrg}>
          <h3>{t("settings.company")}</h3>
          <label className="field"><span className="field-label">{t("settings.name")}</span><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required maxLength={120} /></label>
          <label className="field"><span className="field-label">{t("settings.description")}</span><textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
          <button className="btn primary">{t("settings.saveCompany")}</button>
        </form>
      )}
      {linked && (linked.providers.github || linked.providers.google || linked.accounts.length > 0) && (
        <div className="card stack">
          <h3>{t("settings.connected")}</h3>
          <p className="muted small">{t("settings.connectedHint")}</p>
          {["github", "google"].filter((p) => linked.providers[p] || linked.accounts.some((a) => a.provider === p)).map((p) => {
            const a = linked.accounts.find((x) => x.provider === p);
            return (
              <div key={p} className="linked-row">
                <span className="linked-name">{p === "github" ? <Icon name="repo" size={16} /> : <span className="g-mark" aria-hidden="true">G</span>} {p === "github" ? "GitHub" : "Google"}</span>
                <span className="muted small">
                  {a ? t("settings.linkedAs", { who: a.login ? `@${a.login}` : a.email || "" }) : t("settings.notLinked")}
                  {p === "github" && a && " · " + (a.private_repos ? t("settings.privateOn") : t("settings.privateOff"))}
                </span>
                <span className="linked-actions">
                  {p === "github" && linked.providers.github && !(a && a.private_repos) && (
                    <a className="btn small" href="/api/auth/oauth/github/start?purpose=connect">{a ? t("settings.allowPrivate") : t("settings.connectGithub")}</a>)}
                  {a && <button type="button" className="btn small ghost" onClick={() => disconnect(p)}>{t("settings.disconnect")}</button>}
                </span>
              </div>
            );
          })}
        </div>
      )}
      <ApiTokens />
      <form className="card stack form" onSubmit={savePw}>
        <h3>{t("settings.account")}</h3>
        <p className="muted small">{session.user.full_name} · {session.user.email}</p>
        {linked && !linked.has_password && <p className="muted small">{t("settings.noPassword")}</p>}
        {!(linked && !linked.has_password) && <label className="field"><span className="field-label">{t("settings.current")}</span><input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></label>}
        <label className="field"><span className="field-label">{t("settings.newPassword")}</span><input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required minLength={10} /></label>
        <label className="field"><span className="field-label">{t("settings.confirmNew")}</span><input type="password" autoComplete="new-password" value={pw.confirm_password} onChange={(e) => setPw({ ...pw, confirm_password: e.target.value })} required /></label>
        <button className="btn">{linked && !linked.has_password ? t("settings.setPassword") : t("settings.change")}</button>
      </form>
    </section>
  );
}
