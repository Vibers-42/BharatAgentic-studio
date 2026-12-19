// Task 6 (R5): English / తెలుగు / हिन्दी switch for the whole app. Shown in the top bar, the sidebar, the landing,
// sign-in and share pages, and in Settings.
import { LANGS, useLang } from "./i18n/index.js";

export default function LangSwitch({ className = "" }) {
  const { lang, setLang, t } = useLang();
  return (
    <select className={`select-sm lang-switch ${className}`} value={lang} onChange={(e) => setLang(e.target.value)}
      aria-label={t("common.language")}>
      {LANGS.map(([code, name]) => <option key={code} value={code} lang={code}>{name}</option>)}
    </select>
  );
}
