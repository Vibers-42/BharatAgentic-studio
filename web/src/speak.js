// Task 6 (R5): read an answer aloud with the browser's own speech (Web Speech API), in Telugu, Hindi or English.
// The language comes from the answer itself (its script), else from the language the answer was asked in.
// When the device has no voice for that language, say so (no silent failure, no English voice reading Telugu).
import { useEffect, useState } from "react";

const TAG = { en: "en-IN", te: "te-IN", hi: "hi-IN" };

export function scriptLanguage(text) {
  const letters = [...(text || "")].filter((ch) => /\p{L}/u.test(ch));
  if (!letters.length) return null;
  const te = letters.filter((ch) => ch >= "\u0C00" && ch <= "\u0C7F").length;
  const hi = letters.filter((ch) => ch >= "\u0900" && ch <= "\u097F").length;
  if (Math.max(te, hi) / letters.length < 0.3) return null;
  return te >= hi ? "te" : "hi";
}

export function cleanForSpeech(text) {
  return (text || "").replace(/\[\d+\]/g, "").replace(/[*_#`>]/g, "").replace(/\s+/g, " ").trim();
}

export function pickVoice(voices, lang) {
  const tag = TAG[lang] || "en-IN";
  const base = tag.split("-")[0];
  return voices.find((v) => v.lang === tag) || voices.find((v) => v.lang?.replace("_", "-").startsWith(`${base}-`))
    || voices.find((v) => v.lang === base) || (lang === "en" ? voices.find((v) => v.lang?.startsWith("en")) : null) || null;
}

function voicesNow() {
  return typeof window !== "undefined" && window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
}

// Voices load asynchronously in Chrome; wait briefly for them.
function loadVoices() {
  return new Promise((resolve) => {
    const now = voicesNow();
    if (now.length || !window.speechSynthesis) { resolve(now); return; }
    const done = () => resolve(voicesNow());
    window.speechSynthesis.addEventListener?.("voiceschanged", done, { once: true });
    setTimeout(done, 1200);
  });
}

// Returns {ok: true} or {ok: false, reason: "unsupported" | "no_voice", lang}.
export async function speak(text, fallbackLang = "en", onEnd) {
  if (typeof window === "undefined" || !window.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") {
    return { ok: false, reason: "unsupported" };
  }
  const lang = scriptLanguage(text) || fallbackLang || "en";
  const voice = pickVoice(await loadVoices(), lang);
  if (!voice) return { ok: false, reason: "no_voice", lang };
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(cleanForSpeech(text));
  u.voice = voice;
  u.lang = voice.lang;
  u.rate = 0.95;
  u.onend = () => onEnd?.();
  u.onerror = () => onEnd?.();
  window.speechSynthesis.speak(u);
  return { ok: true, lang };
}

export function stopSpeaking() {
  if (typeof window !== "undefined" && window.speechSynthesis) window.speechSynthesis.cancel();
}

export function useStopOnUnmount() {
  useEffect(() => () => stopSpeaking(), []);
}

export function useSpeaking() {
  const [speaking, setSpeaking] = useState(false);
  return [speaking, setSpeaking];
}
