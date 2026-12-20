// The app: public pages (landing, sign in, register, invitation) and, after sign-in, the workspace shell.
// Routes live in the URL hash (#/login, #/invite/<token>, #/app/chat ...). Who the user is comes only from the
// api's /auth/me (the session cookie is HttpOnly); the active workspace and project are UI choices kept in
// localStorage for convenience, and the api checks access on every request anyway.
import { Component, Suspense, lazy, useCallback, useEffect, useMemo, useState } from "react";
import { api, setCsrf } from "./api.js";
import { Invite, Login, Register, SessionEnded } from "./AuthPages.jsx";
import Icon from "./Icon.jsx";
import Overview from "./Overview.jsx";
import LangSwitch from "./LangSwitch.jsx"; // Task 6
import Onboarding, { replayTour } from "./Onboarding.jsx"; // Task 6
import { t, useLang } from "./i18n/index.js"; // Task 6
// If a screen crashes, show a message with a way back instead of an empty dark page.
class ScreenGuard extends Component {
  constructor(props) { super(props); this.state = { failed: false }; }
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error) { console.error(error); }
  // A new screen gets a fresh chance (not a new key: that would unmount the kept-alive builder and lose its work).
  componentDidUpdate(prev) { if (prev.screen !== this.props.screen && this.state.failed) this.setState({ failed: false }); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page-pad card" role="alert">
        <p>{t("shell.crashed")}</p>
        <button className="btn primary" onClick={() => window.location.reload()}>{t("shell.reload")}</button>
      </div>
    );
  }
}

// After the app is rebuilt, an open tab may ask for a screen file that no longer exists. Reload once to get the
// new version instead of showing an empty page (sessionStorage stops a reload loop).
function load(importer) {
  const store = {  // sessionStorage can be blocked (private modes, strict settings): never let that break loading
    get() { try { return sessionStorage.getItem("chunk-reload"); } catch { return "1"; } },
    set() { try { sessionStorage.setItem("chunk-reload", "1"); } catch { /* no storage: no auto reload */ } },
    clear() { try { sessionStorage.removeItem("chunk-reload"); } catch { /* ignore */ } },
  };
  return importer().then((m) => { store.clear(); return m; }).catch((err) => {
    if (!store.get()) { store.set(); window.location.reload(); return new Promise(() => {}); }
    throw err;
  });
}
// Screens load when first opened, so the first visit (and a phone opening a share link) downloads far less.
const Builder = lazy(() => load(() => import("./canvas/Builder.jsx")));
const Chat = lazy(() => load(() => import("./Chat.jsx")));
const Dashboard = lazy(() => load(() => import("./Dashboard.jsx")));
const Knowledge = lazy(() => load(() => import("./Knowledge.jsx")));
const Landing = lazy(() => load(() => import("./Landing.jsx")));
const Members = lazy(() => load(() => import("./Members.jsx")));
const Projects = lazy(() => load(() => import("./Projects.jsx")));
const Evals = lazy(() => load(() => import("./Evals.jsx")));
const Analytics = lazy(() => load(() => import("./Analytics.jsx")));
const Audit = lazy(() => load(() => import("./Audit.jsx")));
const Settings = lazy(() => load(() => import("./Settings.jsx")));
const ShareChat = lazy(() => load(() => import("./ShareChat.jsx")));
const Status = lazy(() => load(() => import("./Status.jsx")));
const Loading = () => <div className="page-pad" aria-busy="true"><div className="skeleton-line" /><div className="skeleton-line" /></div>;

function parseHash() {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [first, ...rest] = h.split("/");
  return { page: first || "home", arg: rest.join("/") };
}

// This month's spend of the open project: a banner on every screen at 80% of its limit, and when it is used up.
function SpendBanner({ project }) {
  const m = project?.budget?.month;
  if (!m?.limit || m.ratio == null || m.ratio < 0.8) return null;
  const full = m.ratio >= 1;
  return (
    <div className={`note ${full ? "err" : "warn"} spend-banner`} role={full ? "alert" : "status"}>
      <Icon name="alert" size={14} />
      <span>{t(full ? "shell.spendFull" : "shell.spendWarn", { pct: Math.round(m.ratio * 100), spent: m.spent.toFixed(2), limit: m.limit })}</span>
      {project.can_manage && <a href="#/app/projects">{t("shell.spendChange")}</a>}
    </div>
  );
}

export function go(path) { window.location.hash = `#/${path}`; }

function remember(key, value) { try { localStorage.setItem(key, String(value)); } catch { /* private mode */ } }
function recall(key) { try { return localStorage.getItem(key); } catch { return null; } }

function storedTheme() { return recall("theme") || "dark"; }

export default function App() {
  const [session, setSession] = useState(undefined); // undefined while loading, null when signed out
  const [ended, setEnded] = useState(false);
  const [route, setRoute] = useState(parseHash);
  const [theme, setTheme] = useState(storedTheme);
  useLang(); // Task 6: re-render every screen when the language changes

  const loadMe = useCallback(() => api("/auth/me").then((m) => { setCsrf(m.csrf_token); setSession(m); return m; })
    .catch(() => { setCsrf(""); setSession(null); return null; }), []);

  useEffect(() => {
    loadMe();
    const onHash = () => setRoute(parseHash());
    const onEnded = () => { setCsrf(""); setSession(null); setEnded(true); };
    window.addEventListener("hashchange", onHash);
    window.addEventListener("session-ended", onEnded);
    return () => { window.removeEventListener("hashchange", onHash); window.removeEventListener("session-ended", onEnded); };
  }, [loadMe]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    remember("theme", theme);
  }, [theme]);

  const signedIn = (me) => { setCsrf(me.csrf_token); setSession(me); setEnded(false); };

  if (route.page === "share") return <Suspense fallback={<Loading />}><ShareChat arg={route.arg} /></Suspense>; // Task 1: public, no sign-in
  if (session === undefined) return <div className="boot"><span className="spinner" /> {t("common.loading")}</div>;
  const themeButton = <><LangSwitch /><ThemeButton theme={theme} setTheme={setTheme} /></>;

  if (route.page === "invite") return <Invite token={route.arg} session={session} onSignedIn={signedIn} reload={loadMe} themeButton={themeButton} />;
  if (!session) {
    if (ended && route.page === "app") return <SessionEnded themeButton={themeButton} />;
    if (route.page === "login" || route.page === "app") return <Login onSignedIn={signedIn} themeButton={themeButton} />;
    if (route.page === "register") return <Register onSignedIn={signedIn} themeButton={themeButton} />;
    return <Suspense fallback={<Loading />}><Landing themeButton={themeButton} /></Suspense>;
  }
  if (route.page !== "app") { go("app/overview"); return null; }
  return <Shell session={session} screen={route.arg || "overview"} reload={loadMe} themeButton={themeButton}
    onSignedOut={() => { setCsrf(""); setSession(null); go("login"); }} />;
}

function ThemeButton({ theme, setTheme }) {
  return (
    <button className="btn ghost icon-btn sm" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
      aria-label={t("shell.theme")} title={t("shell.theme")}>
      <Icon name={theme === "dark" ? "sun" : "moon"} size={16} />
    </button>
  );
}

const SCREENS = [
  ["overview", "Overview", "dashboard"],
  ["projects", "Projects", "folder"],
  ["knowledge", "Knowledge", "knowledge"],
  ["agents", "Agents", "builder"],
  ["chat", "Chat", "chat"],
  ["evaluation", "Evaluation", "check"], // Task 3
  ["analytics", "Analytics", "dashboard"], // Task 4
  ["usage", "Usage", "status"],
  ["members", "Members", "user"],
  ["audit", "Audit log", "lock"], // Task 5: owners and admins only
  ["settings", "Settings", "validate"],
];

function Shell({ session, screen, reload, themeButton, onSignedOut }) {
  const active = session.workspaces.filter((w) => w.status === "active");
  const pending = session.workspaces.filter((w) => w.status === "pending");
  const [orgId, setOrgId] = useState(() => {
    const saved = Number(recall("org"));
    return active.some((w) => w.id === saved) ? saved : active[0]?.id;
  });
  const org = active.find((w) => w.id === orgId) || active[0];
  const [projects, setProjects] = useState(null);
  const [projectId, setProjectId] = useState(() => Number(recall("project")) || null);
  const [drawer, setDrawer] = useState(false);
  const [creating, setCreating] = useState(false);
  const [builderOpened, setBuilderOpened] = useState(null);  // project id whose builder is kept alive across tabs

  const loadProjects = useCallback(() => {
    if (!org) return Promise.resolve();
    // No setProjects(null) here: a refresh after an upload must not unmount the open screen (and lose its
    // message). The list is cleared only when the workspace changes (switchOrg, a new company).
    return api(`/projects?org_id=${org.id}`).then((list) => {
      setProjects(list);
      setProjectId((cur) => (list.some((p) => p.id === cur) ? cur : list.find((p) => !p.archived)?.id ?? null));
    }).catch(() => setProjects([]));
  }, [org?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { loadProjects(); }, [loadProjects]);
  // Workspaces change outside this tab (an owner confirms an invitation, adds you to a project): re-check when
  // the tab is focused again, and every 15 s while a membership is still waiting for confirmation.
  useEffect(() => {
    const refresh = () => { reload(); loadProjects(); };
    window.addEventListener("focus", refresh);
    const timer = pending.length ? setInterval(reload, 15000) : null;
    return () => { window.removeEventListener("focus", refresh); if (timer) clearInterval(timer); };
  }, [pending.length, reload, loadProjects]);
  useEffect(() => { if (org) remember("org", org.id); }, [org]);
  useEffect(() => { if (projectId) remember("project", projectId); }, [projectId]);

  const project = projects?.find((p) => p.id === projectId) || null;
  
  const isAdmin = org && ["owner", "admin"].includes(org.role);
  // An End user (project viewer) only asks questions: hide the pages for building and managing. The api refuses
  // them anyway (403); hiding them keeps the app simple for people who only chat.
  const endUser = !isAdmin && !!project && !project.can_contribute;
  const BUILDER_ONLY = ["knowledge", "agents", "evaluation", "analytics", "usage", "members"];
  const visible = SCREENS.filter(([key]) => (endUser && BUILDER_ONLY.includes(key) ? false
    : key === "members" ? org?.kind === "company" : key === "audit" ? isAdmin : true));
  const view = screen === "status" || visible.some(([key]) => key === screen) ? screen : "chat";
  useEffect(() => { if (view === "agents" && project) setBuilderOpened(project.id); }, [view, project]);

  async function signOut() {
    try { await api("/auth/logout", { method: "POST" }); } catch { /* already ended */ }
    onSignedOut();
  }

  function switchOrg(value) {
    if (value === "new") { setCreating(true); return; }
    if (Number(value) === org?.id) return;  // same workspace: nothing to reload (and the list must not be cleared)
    setProjects(null);
    setOrgId(Number(value));
    setProjectId(null);
    setDrawer(false);
  }

  const ctx = { session, org, isAdmin, endUser, project, projects, setProjectId, reloadProjects: loadProjects, reloadMe: reload };
  const title = t(`nav.${SCREENS.some(([k]) => k === view) ? view : view === "status" ? "status" : "overview"}`);

  return (
    <div className={`app${drawer ? " drawer-open" : ""}`}>
      <a className="skip-link" href="#main">{t("shell.skip")}</a>
      <aside className="sidebar" aria-label={t("shell.mainNav")}>
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="28" height="28"><defs><linearGradient id="bm" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#8b7bff" /><stop offset="1" stopColor="#2fc8a0" /></linearGradient></defs><rect width="32" height="32" rx="9" fill="url(#bm)" /><path d="M9 21V11h6.5a3 3 0 0 1 0 6H9m6.5 0H17a3 3 0 0 1 0 6H9" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" transform="translate(0 -1)" /></svg>
          </span>
          <span className="brand-text"><strong>BharatAgent</strong><span>Studio</span></span>
        </div>

        <label className="field ws-switch">
          <span className="field-label">{t("shell.workspace")}</span>
          <select value={org?.id || ""} onChange={(e) => switchOrg(e.target.value)} aria-label={t("shell.workspace")}>
            {active.map((w) => <option key={w.id} value={w.id}>{w.kind === "personal" ? t("shell.personal", { name: w.name }) : w.name}</option>)}
            <option value="new">{t("shell.createCompany")}</option>
          </select>
        </label>
        <label className="field ws-switch">
          <span className="field-label">{t("shell.project")}</span>
          <select value={project?.id || ""} onChange={(e) => setProjectId(Number(e.target.value))} aria-label={t("shell.project")}
            disabled={!projects?.length}>
            {!projects?.length && <option value="">{projects ? t("shell.noProjects") : t("common.loading")}</option>}
            {projects?.map((p) => <option key={p.id} value={p.id}>{p.name}{p.archived ? t("shell.archived") : ""}</option>)}
          </select>
        </label>

        <nav>
          {visible.map(([key, , icon]) => (
            <a key={key} href={`#/app/${key}`} className={`nav-item${view === key ? " on" : ""}`}
              aria-current={view === key ? "page" : undefined} onClick={() => setDrawer(false)}>
              <Icon name={icon} size={18} /> <span>{t(`nav.${key}`)}</span>
            </a>
          ))}
        </nav>
        {pending.length > 0 && (
          <p className="note small side-note"><Icon name="clock" size={13} /> {t("shell.waiting", { names: pending.map((w) => w.name).join(", ") })}</p>
        )}
        <div className="sidebar-foot">
          <div className="user-chip">
            <span className="avatar sm">{(session.user.full_name || "?").slice(0, 1).toUpperCase()}</span>
            <span className="user-text"><strong>{session.user.full_name}</strong><span className="muted small">{session.user.email}</span></span>
          </div>
          <div className="foot-row">
            <a href="#/app/status" className="health"><Icon name="status" size={13} /> {t("nav.status")}</a>
            {themeButton}
            <button className="btn ghost icon-btn sm" onClick={signOut} aria-label={t("common.signOut")} title={t("common.signOut")}><Icon name="x" size={16} /></button>
          </div>
        </div>
      </aside>
      <button className="scrim" aria-label={t("shell.closeMenu")} onClick={() => setDrawer(false)} tabIndex={drawer ? 0 : -1} />

      <div className="main-col">
        <header className="topbar">
          <button className="btn ghost icon-btn" onClick={() => setDrawer(true)} aria-label={t("shell.openMenu")}><Icon name="menu" size={18} /></button>
          <strong>{title}</strong>
          <span className="topbar-user muted small">{org?.name}</span>
          <span className="topbar-tools"><LangSwitch />
            <button className="btn ghost icon-btn sm" onClick={replayTour} aria-label={t("shell.help")} title={t("shell.help")}>?</button></span>
        </header>
        <main id="main" className={`main screen-${view}`}>
          <SpendBanner project={project} />
          <ScreenGuard screen={screen}>
          <Suspense fallback={<Loading />}>
          {view === "overview" && <Overview {...ctx} />}
          {view === "projects" && <Projects {...ctx} />}
          {view === "knowledge" && <Gate project={project}><Knowledge {...ctx} /></Gate>}
          {/* The builder stays mounted (only hidden) once opened, so an unsaved or generated agent, its run and its
              canvas survive a visit to another tab. A new project gets a fresh builder (key). */}
          {project && (view === "agents" || builderOpened === project.id) && !endUser && (
            <div className="keep-alive" hidden={view !== "agents"}><Builder key={project.id} {...ctx} /></div>
          )}
          {view === "agents" && !project && <Gate project={project} />}
          {view === "chat" && <Gate project={project}><Chat key={project?.id} {...ctx} /></Gate>}
          {view === "evaluation" && <Gate project={project}><Evals key={project?.id} {...ctx} /></Gate>}{/* Task 3 */}
          {view === "analytics" && <Gate project={project}><Analytics key={project?.id} {...ctx} /></Gate>}{/* Task 4 */}
          {view === "audit" && <Audit key={org?.id} {...ctx} />}{/* Task 5 */}
          {view === "usage" && <Dashboard {...ctx} />}
          {view === "members" && <Members {...ctx} />}
          {view === "settings" && <Settings {...ctx} />}
          {view === "status" && <Status />}
          </Suspense>
          </ScreenGuard>
        </main>
      </div>
      <Onboarding />{/* Task 6: first-run tour */}
      {creating && <CreateCompany onClose={() => setCreating(false)} onCreated={async (o) => {
        setCreating(false); await reload(); setProjects(null); setOrgId(o.id); go("app/overview");
      }} />}
    </div>
  );
}

function Gate({ project, children }) {
  if (!project) {
    return (
      <div className="page-pad"><div className="empty">
        <Icon name="folder" size={26} />
        <h3>{t("shell.gateTitle")}</h3>
        <p className="muted">{t("shell.gateText")}</p>
        <a className="btn primary" href="#/app/projects">{t("shell.openProjects")}</a>
      </div></div>
    );
  }
  return children;
}

export function Modal({ title, children, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal card" role="dialog" aria-modal="true" aria-label={title}>
        <div className="card-head"><h3>{title}</h3><button className="btn ghost icon-btn sm push" onClick={onClose} aria-label={t("common.close")}><Icon name="x" size={16} /></button></div>
        {children}
      </div>
    </div>
  );
}

function CreateCompany({ onClose, onCreated }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError("");
    try { onCreated(await api("/orgs", { method: "POST", body: { name, description } })); }
    catch (err) { setError(err.message); setBusy(false); }
  }
  return (
    <Modal title={t("shell.newCompany")} onClose={onClose}>
      <form className="stack form" onSubmit={submit}>
        <label className="field"><span className="field-label">{t("shell.companyName")}</span>
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} autoFocus /></label>
        <label className="field"><span className="field-label">{t("shell.companyDesc")}</span>
          <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} maxLength={1000} /></label>
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
        <p className="muted small">{t("shell.companyHint")}</p>
        <button className="btn primary" disabled={busy || !name.trim()}>{busy ? <span className="spinner" /> : null} {t("shell.createButton")}</button>
      </form>
    </Modal>
  );
}

export function useConfirm() {
  const [state, setState] = useState(null);
  const ask = useCallback((message, action, label = t("common.delete")) => setState({ message, action, label }), []);
  const dialog = useMemo(() => state && (
    <Modal title={t("common.confirm")} onClose={() => setState(null)}>
      <p>{state.message}</p>
      <div className="row-end">
        <button className="btn ghost" onClick={() => setState(null)}>{t("common.cancel")}</button>
        <button className="btn danger" onClick={async () => { const a = state.action; setState(null); await a(); }}>{state.label}</button>
      </div>
    </Modal>
  ), [state]);
  return [ask, dialog];
}
