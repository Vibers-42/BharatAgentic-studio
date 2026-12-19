// Task 6 (R5): the 🔊 button on an answer. Reads it aloud in its own language (Telugu, Hindi or English); a second
// press stops. If the device has no voice for the language, a short note says so.
import { useEffect, useState } from "react";
import { useLang } from "./i18n/index.js";
import { speak, stopSpeaking } from "./speak.js";

export default function SpeakButton({ text, language }) {
  const { t, lang } = useLang();
  const [speaking, setSpeaking] = useState(false);
  const [note, setNote] = useState("");
  useEffect(() => () => { if (speaking) stopSpeaking(); }, [speaking]);
  if (!text) return null;

  async function toggle() {
    if (speaking) { stopSpeaking(); setSpeaking(false); return; }
    setNote("");
    const r = await speak(text, language || lang, () => setSpeaking(false));
    if (r.ok) setSpeaking(true);
    else setNote(r.reason === "unsupported" ? t("speak.unsupported") : t("speak.noVoice", { lang: t(`speak.names.${r.lang}`) }));
  }

  return (
    <span className="speak">
      <button type="button" className={`btn ghost sm speak-btn${speaking ? " on" : ""}`} onClick={toggle}
        aria-pressed={speaking} aria-label={speaking ? t("speak.stop") : t("speak.read")}>
        <span aria-hidden="true">{speaking ? "⏹" : "🔊"}</span> {speaking ? t("speak.stop") : t("speak.read")}
      </button>
      {note && <span className="note warn small" role="status">{note}</span>}
    </span>
  );
}
