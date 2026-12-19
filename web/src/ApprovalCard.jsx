// Shown when the agent wants to run a tool that changes data (an approval_required event). The run is paused on the
// server until the person who asked clicks Approve or Deny (POST /pipeline/approvals/{id}); after the countdown the
// server denies it by itself. The final state comes from the approval_result event, not from the click.
import { useEffect, useState } from "react";
import { api } from "./api.js";
import Icon from "./Icon.jsx";
import { useLang } from "./i18n/index.js";

const DONE = { approved: ["ok", "check"], denied: ["err", "x"], timeout: ["err", "clock"] };

export default function ApprovalCard({ ask, decision }) {
  const { t } = useLang();
  const [left, setLeft] = useState(ask.timeout_s || 120);
  const [sending, setSending] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (decision) return undefined;
    const timer = setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000);
    return () => clearInterval(timer);
  }, [decision]);

  async function decide(approve) {
    setSending(approve ? "approve" : "deny");
    setError("");
    try {
      await api(`/pipeline/approvals/${ask.approval_id}`, { method: "POST", body: { approve } });
    } catch (err) {
      setError(err.message);
      setSending("");
    }
  }

  if (decision) {
    const key = DONE[decision] ? decision : "denied";
    const [tone, icon] = DONE[key];
    const text = t(`approval.${key}`);
    return (
      <div className={`approval done ${tone}`} role="status">
        <Icon name={icon} size={15} /> <span><b className="mono">{ask.tool}</b> · {text}</span>
      </div>
    );
  }
  return (
    <div className="approval" role="alertdialog" aria-label={t("approval.needed")}>
      <div className="approval-head">
        <Icon name="lock" size={16} />
        <strong>{t("approval.needed")}</strong>
        <span className="pill warn push"><Icon name="clock" size={12} /> {left}s</span>
      </div>
      <p>{t("approval.wants")} <b className="mono">{ask.tool}</b>. {ask.risk}</p>
      <pre className="approval-args mono">{JSON.stringify(ask.args, null, 2)}</pre>
      {error && <p className="inline-msg err" role="alert"><Icon name="alert" size={14} /> {error}</p>}
      <div className="row-end">
        <button type="button" className="btn ghost subtle-danger" disabled={!!sending} onClick={() => decide(false)}>
          {sending === "deny" ? <span className="spinner" /> : <Icon name="x" size={14} />} {t("approval.deny")}
        </button>
        <button type="button" className="btn primary" disabled={!!sending} onClick={() => decide(true)} autoFocus>
          {sending === "approve" ? <span className="spinner" /> : <Icon name="check" size={14} />} {t("approval.approve")}
        </button>
      </div>
    </div>
  );
}
