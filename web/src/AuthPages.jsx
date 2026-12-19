// Sign in, register, invitation acceptance and "session ended" pages. Passwords are only ever sent to the api
// over the same origin; nothing about the session is stored in the browser except the HttpOnly cookie.
import { useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";
import { t } from "./i18n/index.js";

function AuthFrame({ title, subtitle, children, themeButton }) {
  return (
    <div className="auth-page">
      <header className="landing-bar">
        <a className="brand-inline" href="#/"><span className="brand-dot" /> BharatAgent Studio</a>
        {themeButton}
      </header>
      <main className="auth-card card" id="main">
        <h1>{title}</h1>
        {subtitle && <p className="muted">{subtitle}</p>}
        {children}
      </main>
    </div>
  );
}

// Sign in with GitHub / Google: a button appears only for a provider the server has keys for. The provider sends
// the person back to the api, which sets the session cookie and returns to the app (or adds ?oauth_error=<code>).
export function oauthError() {
  const code = new URLSearchParams(window.location.search).get("oauth_error");
  if (code) window.history.replaceState(null, "", window.location.pathname + window.location.hash);
  if (!code) return "";
  const key = `auth.oauthErr.${code}`;
  const text = t(key);
  return text === key ? t("auth.oauthErr.failed") : text;
}

function ProviderButtons() {
  const [on, setOn] = useState({});
  useEffect(() => { api("/auth/oauth/providers").then(setOn).catch(() => setOn({})); }, []);
  if (!on.github && !on.google) return null;
  return (
    <div className="stack oauth-buttons">
      {on.github && <a className="btn oauth-btn" href="/api/auth/oauth/github/start"><Icon name="repo" size={16} /> {t("auth.withGithub")}</a>}
      {on.google && <a className="btn oauth-btn" href="/api/auth/oauth/google/start"><span className="g-mark" aria-hidden="true">G</span> {t("auth.withGoogle")}</a>}
      <p className="or-line muted small"><span>{t("auth.orEmail")}</span></p>
    </div>
  );
}

function Field({ label, ...props }) {
  return <label className="field"><span className="field-label">{label}</span><input {...props} /></label>;
}

export function Login({ onSignedIn, themeButton, after }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(oauthError);
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const me = await api("/auth/login", { method: "POST", body: { email, password } });
      onSignedIn(me);
      if (!after) window.location.hash = "#/app/overview";
    } catch (err) { setError(err.message); setBusy(false); }
  }
  return (
    <AuthFrame title={t("common.signIn")} subtitle={t("auth.welcome")} themeButton={themeButton}>
      {!after && <ProviderButtons />}
      <form className="stack form" onSubmit={submit}>
        <Field label={t("auth.email")} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        <Field label={t("auth.password")} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
        <button className="btn primary" disabled={busy}>{busy && <span className="spinner" />} {t("common.signIn")}</button>
        {!after && <p className="muted small">{t("auth.newHere")} <a href="#/register">{t("auth.createAccount")}</a></p>}
        <p className="muted small">{t("auth.forgot")}</p>
      </form>
    </AuthFrame>
  );
}

export function Register({ onSignedIn, themeButton, after, presetEmail = "" }) {
  const [form, setForm] = useState({ full_name: "", email: presetEmail, password: "", confirm_password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const mismatch = form.confirm_password && form.password !== form.confirm_password;
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const me = await api("/auth/register", { method: "POST", body: form });
      onSignedIn(me);
      if (!after) window.location.hash = "#/app/overview";
    } catch (err) { setError(err.message); setBusy(false); }
  }
  return (
    <AuthFrame title={t("auth.registerTitle")} subtitle={t("auth.registerSub")} themeButton={themeButton}>
      {!after && <ProviderButtons />}
      <form className="stack form" onSubmit={submit}>
        <Field label={t("auth.fullName")} autoComplete="name" value={form.full_name} onChange={set("full_name")} required maxLength={100} autoFocus />
        <Field label={t("auth.email")} type="email" autoComplete="email" value={form.email} onChange={set("email")} required />
        <Field label={t("auth.password")} type="password" autoComplete="new-password" value={form.password} onChange={set("password")} required minLength={10} />
        <span className="field-hint">{t("auth.passwordHint")}</span>
        <Field label={t("auth.confirmPassword")} type="password" autoComplete="new-password" value={form.confirm_password} onChange={set("confirm_password")} required />
        {mismatch && <span className="field-hint err-text">{t("auth.mismatch")}</span>}
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
        <button className="btn primary" disabled={busy || mismatch}>{busy && <span className="spinner" />} {t("auth.createButton")}</button>
        {!after && <p className="muted small">{t("auth.haveAccount")} <a href="#/login">{t("common.signIn")}</a></p>}
      </form>
    </AuthFrame>
  );
}

export function Invite({ token, session, onSignedIn, reload, themeButton }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [mode, setMode] = useState("register");
  useEffect(() => {
    api(`/invitations/preview?token=${encodeURIComponent(token)}`).then(setInfo).catch((err) => setError(err.message));
  }, [token]);

  async function accept() {
    setError("");
    try {
      const r = await api("/invitations/accept", { method: "POST", body: { token } });
      setResult(r);
      await reload();
    } catch (err) { setError(err.message); }
  }

  const header = info && (
    <div className="invite-box">
      <span className="chip-icon group-main"><Icon name="user" size={16} /></span>
      <div><strong>{info.organization}</strong><div className="muted small">{t("auth.roleFor", { role: info.role, email: info.email_hint })}</div></div>
    </div>
  );
  if (error && !info) return <AuthFrame title={t("auth.invitation")} themeButton={themeButton}><p className="inline-msg err"><Icon name="alert" size={14} /> {error}</p></AuthFrame>;
  if (!info) return <AuthFrame title={t("auth.invitation")} themeButton={themeButton}><p className="muted"><span className="spinner" /> {t("auth.checkingLink")}</p></AuthFrame>;
  if (info.status !== "pending") {
    return <AuthFrame title={t("auth.invitation")} themeButton={themeButton}>{header}<p className="inline-msg err"><Icon name="alert" size={14} /> {t("auth.inviteNot", { status: info.status })}</p></AuthFrame>;
  }
  if (result) {
    return (
      <AuthFrame title={t("auth.accepted")} themeButton={themeButton}>
        {header}
        <p className="inline-msg ok"><Icon name="check" size={14} /> {result.message}</p>
        <a className="btn primary" href="#/app/overview">{t("auth.openWorkspace")}</a>
      </AuthFrame>
    );
  }
  if (!session) {
    return (
      <div>
        {mode === "register"
          ? <Register onSignedIn={onSignedIn} themeButton={themeButton} after presetEmail="" />
          : <Login onSignedIn={onSignedIn} themeButton={themeButton} after />}
        <p className="center muted small">{t("auth.invitedTo", { org: info.organization, role: info.role, email: info.email_hint })}{" "}
          <button className="link-btn" onClick={() => setMode(mode === "register" ? "login" : "register")}>
            {mode === "register" ? t("auth.haveAccountSwitch") : t("auth.createInstead")}</button></p>
      </div>
    );
  }
  return (
    <AuthFrame title={t("auth.join")} subtitle={t("auth.signedInAs", { email: session.user.email })} themeButton={themeButton}>
      {header}
      <p className="muted small">{t("auth.joinText")}</p>
      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      <button className="btn primary" onClick={accept}>{t("auth.accept")}</button>
    </AuthFrame>
  );
}

export function SessionEnded({ themeButton }) {
  return (
    <AuthFrame title={t("auth.endedTitle")} subtitle={t("auth.endedText")} themeButton={themeButton}>
      <a className="btn primary" href="#/login">{t("common.signIn")}</a>
    </AuthFrame>
  );
}
