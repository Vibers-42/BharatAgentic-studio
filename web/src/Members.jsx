// Company members and invitations. Owners change roles; owners and admins invite (owners also invite admins),
// confirm people who accepted an invitation, and remove ordinary members. No email is sent: the invitation link
// is shown once, to copy and share yourself.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import { useConfirm } from "./App.jsx";
import Icon from "./Icon.jsx";
import { useLang } from "./i18n/index.js";

export default function Members({ org, session }) {
  const { t, locale } = useLang();
  const [members, setMembers] = useState(null);
  const [invites, setInvites] = useState([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("member");
  const [link, setLink] = useState(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [ask, dialog] = useConfirm();
  const admin = org && ["owner", "admin"].includes(org.role);

  const load = useCallback(() => {
    if (!org || org.kind !== "company") return;
    api(`/orgs/${org.id}/members`).then(setMembers).catch((err) => setError(err.message));
    if (admin) api(`/orgs/${org.id}/invitations`).then(setInvites).catch(() => {});
  }, [org?.id, admin]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(load, [load]);

  if (!org || org.kind !== "company") {
    return <section className="page-pad"><div className="empty"><Icon name="user" size={26} /><h3>{t("members.privateTitle")}</h3>
      <p className="muted">{t("members.privateHint")}</p></div></section>;
  }
  async function act(fn) { setError(""); try { await fn(); load(); } catch (err) { setError(err.message); } }
  const showLink = (r) => { setLink({ email: r.email, url: `${window.location.origin}/#/invite/${r.token}`, expires: r.expires_at }); setCopied(false); };

  return (
    <section className="page-pad">
      <header className="page-head"><div><h1>{t("nav.members")}</h1><p className="muted">{t("members.youAre", { org: org.name, role: t(`roles.${org.role}`) })}</p></div></header>
      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      {admin && (
        <div className="card">
          <div className="card-head"><h3>{t("members.invite")}</h3></div>
          <form className="row-wrap" onSubmit={(e) => { e.preventDefault(); act(async () => { showLink(await api(`/orgs/${org.id}/invitations`, { method: "POST", body: { email, role } })); setEmail(""); }); }}>
            <input type="email" placeholder={t("members.emailPlaceholder")} value={email} onChange={(e) => setEmail(e.target.value)} required aria-label={t("members.emailLabel")} className="grow" />
            <select value={role} onChange={(e) => setRole(e.target.value)} aria-label={t("members.role")}>
              <option value="member">{t("roles.member")}</option>{org.role === "owner" && <option value="admin">{t("roles.admin")}</option>}
            </select>
            <button className="btn primary"><Icon name="plus" size={14} /> {t("members.createInvite")}</button>
          </form>
          {link && (
            <div className="invite-link" role="status">
              <p className="small">{t("members.linkInfo", { email: link.email, date: new Date(link.expires).toLocaleDateString(locale) })}</p>
              <div className="row-wrap"><input readOnly value={link.url} aria-label={t("members.linkLabel")} className="grow mono" onFocus={(e) => e.target.select()} />
                <button className="btn" onClick={() => navigator.clipboard?.writeText(link.url).then(() => setCopied(true))}>{copied ? t("common.copied") : t("members.copyLink")}</button></div>
            </div>
          )}
        </div>
      )}
      <div className="card">
        <div className="card-head"><h3>{t("members.people")}</h3></div>
        {members === null ? <div className="skeleton-line" /> : (
          <ul className="list">
            {members.map((m) => (
              <li key={m.user_id} className="member-row">
                <span className="avatar sm">{m.full_name.slice(0, 1)}</span>
                <span className="grow"><strong>{m.full_name}{m.user_id === session.user.id ? ` ${t("members.you")}` : ""}</strong>
                  <span className="muted small block">{m.email || ""}{m.projects?.length ? ` · ${m.projects.join(", ")}` : ""}</span></span>
                {m.status === "pending" ? (
                  <>
                    <span className="pill warn">{t("members.waiting")}</span>
                    {admin && <button className="btn primary sm" onClick={() => act(() => api(`/orgs/${org.id}/members/${m.user_id}/confirm`, { method: "POST" }))}>{t("members.confirm")}</button>}
                  </>
                ) : org.role === "owner" && m.user_id !== session.user.id ? (
                  <select value={m.role} aria-label={t("members.roleOf", { name: m.full_name })} onChange={(e) => act(() => api(`/orgs/${org.id}/members/${m.user_id}`, { method: "PATCH", body: { role: e.target.value } }))}>
                    <option value="owner">{t("members.ownerAdmin")}</option><option value="admin">{t("roles.admin")}</option><option value="member">{t("roles.member")}</option>
                  </select>
                ) : <span className="pill">{t(`roles.${m.role}`)}</span>}
                {admin && m.user_id !== session.user.id && (org.role === "owner" || m.role === "member") && (
                  <button className="btn ghost sm subtle-danger" onClick={() => ask(t("members.removeAsk", { name: m.full_name, org: org.name }), () => act(() => api(`/orgs/${org.id}/members/${m.user_id}`, { method: "DELETE" })), t("members.remove"))}>{t("members.remove")}</button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      {admin && invites.length > 0 && (
        <div className="card">
          <div className="card-head"><h3>{t("members.invitations")}</h3></div>
          <div className="table-wrap"><table className="data-table">
            <thead><tr><th>{t("members.email")}</th><th>{t("members.role")}</th><th>{t("members.status")}</th><th>{t("members.expires")}</th><th>{t("members.by")}</th><th /></tr></thead>
            <tbody>{invites.map((i) => (
              <tr key={i.id}><td>{i.email}</td><td>{t(`roles.${i.role}`)}</td><td><span className={`pill ${i.status === "accepted" ? "ok" : i.status === "pending" ? "running" : "idle"}`}>{t(`members.st.${i.status}`)}</span></td>
                <td>{new Date(i.expires_at).toLocaleDateString(locale)}</td><td>{i.invited_by}</td>
                <td className="row-end">{i.status !== "accepted" && <button className="btn ghost sm" onClick={() => act(async () => showLink({ ...(await api(`/invitations/${i.id}/regenerate`, { method: "POST" })), email: i.email }))}>{t("members.newLink")}</button>}
                  {i.status === "pending" && <button className="btn ghost sm subtle-danger" onClick={() => act(() => api(`/invitations/${i.id}/revoke`, { method: "POST" }))}>{t("members.revoke")}</button>}</td></tr>
            ))}</tbody>
          </table></div>
        </div>
      )}
      {dialog}
    </section>
  );
}
