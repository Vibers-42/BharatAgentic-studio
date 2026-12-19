// Task 6 (R5): the first-run tour, five steps: add documents → generate an agent from one sentence → ask in Telugu,
// Hindi or English → share the link → see analytics. Shown once after the first sign-in (remembered in
// localStorage), with Skip, Back and Next; "Replay the tour" in Settings and the ? button bring it back.
import { useEffect, useRef, useState } from "react";
import Icon from "./Icon.jsx";
import LangSwitch from "./LangSwitch.jsx";
import { useLang } from "./i18n/index.js";

const KEY = "tour_done";
const STEPS = [["upload", "s1", "knowledge"], ["sparkle", "s2", "agents"], ["chat", "s3", "chat"], ["link", "s4", "agents"], ["dashboard", "s5", "analytics"]];

export function tourSeen() { try { return localStorage.getItem(KEY) === "1"; } catch { return true; } }
export function replayTour() { try { localStorage.removeItem(KEY); } catch { /* private mode */ } window.dispatchEvent(new Event("tour-replay")); }

export default function Onboarding() {
  const { t } = useLang();
  const [open, setOpen] = useState(() => !tourSeen());
  const [i, setI] = useState(0);
  const nextRef = useRef(null);
  useEffect(() => {
    const replay = () => { setI(0); setOpen(true); };
    window.addEventListener("tour-replay", replay);
    return () => window.removeEventListener("tour-replay", replay);
  }, []);
  useEffect(() => { if (open) nextRef.current?.focus(); }, [open, i]);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && finish();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  if (!open) return null;

  function finish() { try { localStorage.setItem(KEY, "1"); } catch { /* private mode */ } setOpen(false); }
  const [icon, key, screen] = STEPS[i];
  const last = i === STEPS.length - 1;

  return (
    <div className="modal-back tour-back">
      <div className="modal card tour" role="dialog" aria-modal="true" aria-labelledby="tour-title">
        <div className="card-head">
          <span className="muted small">{t("tour.title")} · {t("tour.step", { n: i + 1, total: STEPS.length })}</span>
          <LangSwitch className="push" />
        </div>
        <ol className="tour-dots" aria-hidden="true">{STEPS.map((_, n) => <li key={n} className={n === i ? "on" : n < i ? "done" : ""} />)}</ol>
        <span className="chip-icon group-main tour-icon"><Icon name={icon} size={22} /></span>
        <h2 id="tour-title">{t(`tour.${key}t`)}</h2>
        <p>{t(`tour.${key}`)}</p>
        <a className="small" href={`#/app/${screen}`} onClick={finish}>{t(`nav.${screen}`)} →</a>
        <div className="row-end tour-actions">
          <button className="btn ghost" onClick={finish}>{t("common.skip")}</button>
          {i > 0 && <button className="btn" onClick={() => setI(i - 1)}>{t("common.back")}</button>}
          <button ref={nextRef} className="btn primary" onClick={() => (last ? finish() : setI(i + 1))}>{last ? t("tour.finish") : t("common.next")}</button>
        </div>
      </div>
    </div>
  );
}
