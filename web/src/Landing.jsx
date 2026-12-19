// The public landing page. Everything it describes is implemented in this app; no customers, logos or numbers
// are invented.
import Icon from "./Icon.jsx";
import { useLang } from "./i18n/index.js";

const FEATURES = [["knowledge", "f1"], ["quote", "f2"], ["builder", "f3"], ["lock", "f4"], ["chat", "f5"], ["user", "f6"]];

export default function Landing({ themeButton }) {
  const { t } = useLang();
  return (
    <div className="landing">
      <header className="landing-bar">
        <span className="brand-inline"><span className="brand-dot" /> BharatAgent Studio</span>
        <span className="row-end">
          {themeButton}
          <a className="btn ghost" href="#/login">{t("common.signIn")}</a>
          <a className="btn primary" href="#/register">{t("landing.getStarted")}</a>
        </span>
      </header>
      <section className="hero">
        <p className="eyebrow">{t("landing.eyebrow")}</p>
        <h1>{t("landing.title1")}<br />{t("landing.title2")}</h1>
        <p className="lead">{t("landing.lead")}</p>
        <div className="row-center">
          <a className="btn primary lg" href="#/register">{t("landing.getStartedFree")}</a>
          <a className="btn lg" href="#/login">{t("common.signIn")}</a>
        </div>
        <ol className="flow-strip" aria-label={t("landing.howItWorks")}>
          <li><Icon name="upload" size={16} /> {t("landing.flow1")}</li>
          <li><Icon name="builder" size={16} /> {t("landing.flow2")}</li>
          <li><Icon name="chat" size={16} /> {t("landing.flow3")}</li>
        </ol>
      </section>
      <section className="feature-grid" aria-label={t("landing.features")}>
        {FEATURES.map(([icon, key]) => (
          <article key={key} className="feature card">
            <span className="chip-icon group-main"><Icon name={icon} size={17} /></span>
            <h2>{t(`landing.${key}t`)}</h2>
            <p className="muted">{t(`landing.${key}`)}</p>
          </article>
        ))}
      </section>
      <section className="models card" aria-label={t("landing.models")}>
        <h2>{t("landing.modelsTitle")}</h2>
        <p className="muted">{t("landing.modelsText")}</p>
      </section>
      <footer className="landing-foot muted small">{t("landing.foot")}</footer>
    </div>
  );
}
