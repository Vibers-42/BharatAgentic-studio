// Task 5 (R4): the audit log of the workspace, for its owners and admins. Who did what, when, to which target, and
// whether it was allowed or denied (a 403). Filters by kind of action; newest first, 50 at a time.
import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";

const when = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "medium" });
const LABEL = {
  "auth.sign_in": "Signed in", "auth.sign_in_failed": "Sign-in failed", "auth.password_changed": "Changed password",
  "workspace.updated": "Changed workspace settings", "member.invited": "Invited a member",
  "member.invitation_revoked": "Revoked an invitation", "member.role_changed": "Changed a member's role",
  "member.confirmed": "Confirmed a member", "member.removed": "Removed a member",
  "project.updated": "Changed project settings", "project.deleted": "Deleted a project",
  "project.member_role_set": "Set a project role", "project.member_removed": "Removed from project",
  "spend_limit.changed": "Changed a spend limit", "document.uploaded": "Uploaded a document",
  "document.added": "Added a document", "document.replaced": "Replaced a document", "document.deleted": "Deleted a document",
  "database.added": "Connected a database", "database.changed": "Changed a database", "database.removed": "Removed a database",
  "agent.deleted": "Deleted an agent", "share.created": "Created a share link", "share.revoked": "Revoked a share link",
  "version.published": "Published a version", "version.rolled_back": "Rolled back a version",
  "evaluation.started": "Ran an evaluation", "approval.approved": "Approved a tool action", "approval.denied": "Denied a tool action",
};
const GROUPS = [["", "All actions"], ["auth.", "Sign-in"], ["member.", "Members"], ["project.", "Projects"],
  ["spend_limit.", "Spend limits"], ["document.", "Documents"], ["database.", "Databases"], ["agent.", "Agents"],
  ["share.", "Share links"], ["version.", "Versions"], ["evaluation.", "Evaluations"], ["approval.", "Approvals"]];
const PAGE = 50;

export default function Audit({ org, isAdmin }) {
  const [group, setGroup] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    if (!org) return;
    setError(null);
    const q = new URLSearchParams({ limit: PAGE, offset: page * PAGE });
    if (group) q.set("action", group);
    api(`/orgs/${org.id}/audit?${q}`).then(setData).catch(setError);
  }, [org, group, page]);
  useEffect(() => { load(); }, [load]);

  if (!isAdmin || error?.status === 403) {
    return <div className="card"><p><Icon name="lock" size={14} /> Only the workspace owners and admins can see the audit log.</p></div>;
  }
  if (error) return <div className="card"><p className="note err"><Icon name="alert" size={13} /> {error.message}</p></div>;
  if (!data) return <p className="muted">Loading the audit log…</p>;

  return (
    <div className="stack">
      <div className="row-wrap">
        <p className="muted small">Critical actions in {org.name}: who, when, what and whether it was allowed. Passwords, keys and document text are never stored here.</p>
        <select className="select-sm push" value={group} onChange={(e) => { setGroup(e.target.value); setPage(0); }} aria-label="Kind of action">
          {GROUPS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <button className="btn" onClick={load}><Icon name="refresh" size={14} /> Refresh</button>
      </div>
      <div className="card">
        {data.items.length === 0 ? <p className="muted small">Nothing recorded yet.</p> : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Target</th><th>Project</th><th>Result</th></tr></thead>
              <tbody>
                {data.items.map((e) => (
                  <tr key={e.id}>
                    <td className="small">{when(e.at)}</td>
                    <td>{e.user ? <><strong>{e.user.name || e.user.email}</strong><span className="muted small block">{e.user.email}</span></> : <span className="muted">Unknown</span>}</td>
                    <td>{LABEL[e.action] || e.action}<span className="muted small block">{e.action}</span></td>
                    <td className="small">{e.target || "—"}</td>
                    <td className="small">{e.project || "—"}</td>
                    <td>{e.outcome === "ok"
                      ? <span className="pill ok"><Icon name="check" size={12} /> Allowed</span>
                      : <span className="pill err"><Icon name="x" size={12} /> {e.outcome === "denied" ? "Denied (403)" : "Failed"}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="row-wrap">
          <span className="muted small">{data.total} entries</span>
          <button className="btn push" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</button>
          <button className="btn" disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>Older</button>
        </div>
      </div>
    </div>
  );
}
