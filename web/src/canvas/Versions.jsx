// Task 2 (R1): version history in the builder. "Publish" stores the saved agent as a fixed version that Chat and
// share links use; editing the draft afterwards changes nothing for users until the next publish. The panel lists
// every version, compares any version with the published one, and rolls back (publishes an old version again and
// restores it on the canvas). The api decides who may publish or roll back: the agent's creator and the managers.
import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { Modal } from "../App.jsx";
import Icon from "../Icon.jsx";

const when = (iso) => new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
const show = (v) => (v === undefined || v === null ? "—" : typeof v === "string" ? v : JSON.stringify(v));

function Diff({ d }) {
  if (d.same) return <p className="muted small">No differences: v{d.from} and v{d.to} are the same agent.</p>;
  return (
    <div className="version-diff">
      <strong className="small">Changes from v{d.from} to v{d.to}</strong>
      <ul>
        {d.nodes.added.map((n) => <li key={`a${n.id}`} className="diff-add">+ Added block {n.id} ({n.type})</li>)}
        {d.nodes.removed.map((n) => <li key={`r${n.id}`} className="diff-del">− Removed block {n.id} ({n.type})</li>)}
        {d.nodes.changed.map((n) => n.changes.map((c) => (
          <li key={`c${n.id}${c.key}`} className="diff-mod">~ {n.id} ({n.type}) · {c.key}: {show(c.old)} → {show(c.new)}</li>
        )))}
        {d.edges.added.map((e) => <li key={`ea${e.from}${e.to}`} className="diff-add">+ Connected {e.from} → {e.to}</li>)}
        {d.edges.removed.map((e) => <li key={`er${e.from}${e.to}`} className="diff-del">− Disconnected {e.from} → {e.to}</li>)}
      </ul>
    </div>
  );
}

function VersionsPanel({ graphId, canEdit, dirty, history, reload, onRestored, onClose }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [compare, setCompare] = useState(null);   // { id, diff }

  const run = async (fn) => {
    setBusy(true); setError("");
    try { await fn(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const publish = () => run(async () => {
    await api(`/graphs/${graphId}/versions`, { method: "POST", body: { note } });
    setNote(""); setCompare(null);
    await reload();
  });
  const rollback = (v) => {
    if (!window.confirm(`Roll back to v${v.number}? It becomes the published version for new chats and share links, `
      + "and the canvas is replaced by it. Unsaved changes on the canvas are lost. Newer versions stay in the history.")) return;
    run(async () => {
      await api(`/versions/${v.id}/rollback`, { method: "POST" });
      setCompare(null);
      await reload();
      onRestored(v.number);
    });
  };
  const compareWith = (v) => run(async () => {
    const other = history.published_version_id && history.published_version_id !== v.id
      ? history.published_version_id
      : history.versions.find((x) => x.number === v.number - 1)?.id;
    if (!other) { setCompare({ id: v.id, diff: null }); return; }
    const [from, to] = v.id < other ? [v.id, other] : [other, v.id];
    setCompare({ id: v.id, diff: await api(`/versions/${from}/diff/${to}`) });
  });

  return (
    <Modal title="Versions" onClose={onClose}>
      <div className="versions-panel">
        <p className="muted small">Chat and share links use the <strong>published</strong> version. Edit and run the canvas freely;
          users see your changes only after you publish.</p>

        {canEdit && (
          <div className="versions-publish">
            <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} disabled={busy || dirty}
              placeholder="What changed? e.g. Added the calculator" aria-label="Version note" />
            <button className="btn primary" onClick={publish} disabled={busy || dirty}
              title={dirty ? "Save the agent first: only saved agents are published" : "Publish the saved agent as a new version"}>
              {busy ? <span className="spinner" /> : <Icon name="check" size={14} />} Publish
            </button>
          </div>
        )}
        {canEdit && dirty && <p className="note warn"><Icon name="alert" size={13} /> Save your changes first; only the saved agent is published.</p>}

        {history.versions.length === 0 ? (
          <p className="muted">Not published yet. Chat and share links use the saved agent until you publish it.</p>
        ) : (
          <ol className="versions-list">
            {history.versions.map((v) => (
              <li key={v.id} className={v.published ? "on" : ""}>
                <div className="versions-row">
                  <span className="version-num">v{v.number}</span>
                  <div className="versions-info">
                    <span>{v.note || <span className="muted">No note</span>}</span>
                    <span className="muted small">{v.created_by_name || "someone"} · {when(v.created_at)}</span>
                  </div>
                  {v.published && <span className="pill ok"><Icon name="check" size={12} /> Published</span>}
                  <div className="versions-actions">
                    <button className="btn sm ghost" onClick={() => compareWith(v)} disabled={busy}>Compare</button>
                    {canEdit && !v.published && (
                      <button className="btn sm" onClick={() => rollback(v)} disabled={busy}><Icon name="refresh" size={13} /> Roll back</button>
                    )}
                  </div>
                </div>
                {compare?.id === v.id && (compare.diff ? <Diff d={compare.diff} /> : <p className="muted small">Nothing to compare with yet.</p>)}
              </li>
            ))}
          </ol>
        )}
        {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      </div>
    </Modal>
  );
}

// The toolbar button: shows the published version ("v3") and opens the panel. One line in the builder.
export default function VersionsButton({ graphId, canEdit, dirty, onRestored }) {
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState({ published_version_id: null, versions: [] });
  const reload = useCallback(async () => {
    if (!graphId) return setHistory({ published_version_id: null, versions: [] });
    try { setHistory(await api(`/graphs/${graphId}/versions`)); } catch { /* the panel shows errors when opened */ }
  }, [graphId]);
  useEffect(() => { reload(); }, [reload]);
  const published = history.versions.find((v) => v.published);
  return (
    <>
      <button className="btn ghost" onClick={() => { reload(); setOpen(true); }} disabled={!graphId}
        title={graphId ? "Publish this agent and see its version history" : "Save the agent first"}>
        <Icon name="clock" size={15} /> <span className="hide-sm">{published ? `v${published.number}` : "Publish"}</span>
      </button>
      {open && <VersionsPanel graphId={graphId} canEdit={canEdit} dirty={dirty} history={history} reload={reload}
        onRestored={onRestored} onClose={() => setOpen(false)} />}
    </>
  );
}
