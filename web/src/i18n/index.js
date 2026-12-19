// Task 6 (R5): translations without an extra library. t("chat.send") looks the key up in the chosen language
// (English, Telugu or Hindi) and falls back to English when a key is missing; {name} placeholders are filled from
// vars. The choice is kept in localStorage and sets <html lang>, so screen readers and read-aloud use the right
// language. Components call useLang() so they re-render when the language changes.
import { useSyncExternalStore } from "react";
import en from "./en.js";
import hi from "./hi.js";
import te from "./te.js";

export const LANGS = [["en", "English"], ["te", "తెలుగు"], ["hi", "हिन्दी"]];
export const DICTS = { en, te, hi };
const LOCALE = { en: "en-IN", te: "te-IN", hi: "hi-IN" };
const KEY = "lang";

function stored() {
  try { const v = localStorage.getItem(KEY); return DICTS[v] ? v : "en"; } catch { return "en"; }
}

let current = stored();
const listeners = new Set();
if (typeof document !== "undefined") document.documentElement.lang = current;

function lookup(dict, key) {
  return key.split(".").reduce((o, k) => (o && typeof o === "object" ? o[k] : undefined), dict);
}

export function translate(lang, key, vars) {
  let s = lookup(DICTS[lang] || en, key);
  if (typeof s !== "string") s = lookup(en, key);
  if (typeof s !== "string") return key;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : m)) : s;
}

export function getLang() { return current; }
export function locale(lang = current) { return LOCALE[lang] || "en-IN"; }
export function t(key, vars) { return translate(current, key, vars); }

export function setLang(code) {
  if (!DICTS[code] || code === current) return;
  current = code;
  try { localStorage.setItem(KEY, code); } catch { /* private mode */ }
  if (typeof document !== "undefined") document.documentElement.lang = code;
  listeners.forEach((fn) => fn());
}

function subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); }

export function useLang() {
  const lang = useSyncExternalStore(subscribe, getLang, getLang);
  return { lang, t: (key, vars) => translate(lang, key, vars), setLang, locale: locale(lang) };
}
