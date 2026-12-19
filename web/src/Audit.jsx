// Task 5 (R4): the audit log of the workspace, for its owners and admins. Who did what, when, to which target, and
// whether it was allowed or denied (a 403). Filters by kind of action; newest first, 50 at a time.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";
import { useLang } from "./i18n/index.js";

const GROUPS = ["", "auth.", "member.", "project.", "spend_limit.", "document.", "database.", "agent.", "share.",
  "version.", "evaluation.", "approval."];
const PAGE = 50;
// "member.role_changed" -> "audit.actions.member_role_changed"; an action without a translation shows its code.
const actionKey = (a) => `audit.actions.${a.replace(/\./g, "_")}`;

export default function Audit({ org, isAdmin }) {
  const { t, locale } = useLang();
  const [group, setGroup] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const when = (iso) => new Date(iso).toLocaleString(locale, { dateStyle: "medium", timeStyle: "medium" });
  const label = (a) => { const k = actionKey(a); const s = t(k); return s === k ? a : s; };

  const load = useCallback(() => {
    if (!org) return;
    setError(null);
    const q = new URLSearchParams({ limit: PAGE, offset: page * PAGE });
    if (group) q.set("action", group);
    api(`/orgs/${org.id}/audit?${q}`).then(setData).catch(setError);
  }, [org, group, page]);
  useEffect(() => { load(); }, [load]);

  if (!isAdmin || error?.status === 403) {
    return <div className="card"><p><Icon name="lock" size={14} /> {t("audit.adminsOnly")}</p></div>;
  }
  if (error) return <div className="card"><p className="note err"><Icon name="alert" size={13} /> {error.message}</p></div>;
  if (!data) return <p className="muted">{t("audit.loading")}</p>;

  return (
    <div className="stack">
      <div className="row-wrap">
        <p className="muted small">{t("audit.intro", { org: org.name })}</p>
        <select className="select-sm push" value={group} onChange={(e) => { setGroup(e.target.value); setPage(0); }} aria-label={t("audit.kind")}>
          {GROUPS.map((k) => <option key={k} value={k}>{t(`audit.groups.${k.replace(".", "") || "all"}`)}</option>)}
        </select>
        <button className="btn" onClick={load}><Icon name="refresh" size={14} /> {t("common.refresh")}</button>
      </div>
      <div className="card">
        {data.items.length === 0 ? <p className="muted small">{t("audit.empty")}</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>{t("audit.when")}</th><th>{t("audit.who")}</th><th>{t("audit.action")}</th><th>{t("audit.target")}</th><th>{t("audit.project")}</th><th>{t("audit.result")}</th></tr></thead>
              <tbody>
                {data.items.map((e) => (
                  <tr key={e.id}>
                    <td className="small">{when(e.at)}</td>
                    <td>{e.user ? <><strong>{e.user.name || e.user.email}</strong><span className="muted small block">{e.user.email}</span></> : <span className="muted">{t("audit.unknown")}</span>}</td>
                    <td>{label(e.action)}<span className="muted small block">{e.action}</span></td>
                    <td className="small">{e.target || "—"}</td>
                    <td className="small">{e.project || "—"}</td>
                    <td>{e.outcome === "ok"
                      ? <span className="pill ok"><Icon name="check" size={12} /> {t("audit.allowed")}</span>
                      : <span className="pill err"><Icon name="x" size={12} /> {e.outcome === "denied" ? t("audit.denied") : t("audit.failed")}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="row-wrap">
          <span className="muted small">{t("audit.entries", { n: data.total })}</span>
          <button className="btn push" disabled={page === 0} onClick={() => setPage(page - 1)}>{t("audit.newer")}</button>
          <button className="btn" disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>{t("audit.older")}</button>
        </div>
      </div>
    </div>
  );
}
