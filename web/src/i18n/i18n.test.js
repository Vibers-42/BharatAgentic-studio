// Task 6 (R5): every English key exists in Telugu and Hindi, placeholders match, and the main screens have no
// hard-coded English left (visible text, labels and placeholders go through t()).
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import en from "./en.js";
import hi from "./hi.js";
import te from "./te.js";
import { translate } from "./index.js";

function flat(obj, prefix = "") {
  return Object.entries(obj).flatMap(([k, v]) => (typeof v === "object" ? flat(v, `${prefix}${k}.`) : [[`${prefix}${k}`, v]]));
}
const vars = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

describe("translations", () => {
  const base = flat(en);
  for (const [name, dict] of [["te", te], ["hi", hi]]) {
    const other = Object.fromEntries(flat(dict));
    it(`${name} has every English key, non-empty, with the same placeholders`, () => {
      const missing = base.filter(([k]) => typeof other[k] !== "string" || !other[k].trim()).map(([k]) => k);
      expect(missing).toEqual([]);
      const wrong = base.filter(([k, v]) => JSON.stringify(vars(v)) !== JSON.stringify(vars(other[k]))).map(([k]) => k);
      expect(wrong).toEqual([]);
    });
    it(`${name} has no keys English lacks`, () => {
      const known = new Set(base.map(([k]) => k));
      expect(flat(dict).map(([k]) => k).filter((k) => !known.has(k))).toEqual([]);
    });
  }

  it("fills placeholders and falls back to English, then to the key", () => {
    expect(translate("te", "chat.askAgent", { name: "Clinic" })).toBe("Clinicని అడగండి");
    expect(translate("hi", "nav.chat")).toBe("चैट");
    expect(translate("xx", "nav.chat")).toBe("Chat");
    expect(translate("te", "no.such.key")).toBe("no.such.key");
  });

  it("keeps a missing placeholder when only some values are supplied", () => {
    expect(translate("en", "tour.step", { n: 2 })).toBe("Step 2 of {total}");
  });

  it("Telugu and Hindi screens are really in their script", () => {
    const script = (s, lo, hiCp) => [...s].some((ch) => ch.codePointAt(0) >= lo && ch.codePointAt(0) <= hiCp);
    expect(script(te.nav.knowledge, 0x0c00, 0x0c7f)).toBe(true);
    expect(script(hi.nav.knowledge, 0x0900, 0x097f)).toBe(true);
  });
});

// Main screens named in R5: shell, landing, sign-in, overview, chat, answers, share page, knowledge, settings, tour.
const MAIN = ["App.jsx", "Landing.jsx", "AuthPages.jsx", "Overview.jsx", "Chat.jsx", "AnswerCard.jsx", "ShareChat.jsx",
  "Knowledge.jsx", "Settings.jsx", "Onboarding.jsx", "SpeakButton.jsx", "LangSwitch.jsx",
  // Builder, results and admin screens (translated after R5's main screens).
  "Audit.jsx", "Members.jsx", "Analytics.jsx", "Status.jsx", "Evals.jsx", "Projects.jsx", "Dashboard.jsx",
  "Databases.jsx", "McpServers.jsx", "ApiTokens.jsx", "ApprovalCard.jsx", "canvas/Builder.jsx", "canvas/ConfigPanel.jsx", "canvas/DesignDialog.jsx",
  "canvas/PipelineNode.jsx", "canvas/RunConsole.jsx", "canvas/SharePanel.jsx", "canvas/Versions.jsx"];
const here = dirname(fileURLToPath(import.meta.url));
// Product and language names that stay the same in every language.
const ALLOWED = /^(BharatAgent Studio|BharatAgent|Studio|English|తెలుగు|हिन्दी|తెలుగు · Telugu|हिन्दी · Hindi|PDF|SQL|GitHub|PostgreSQL|MySQL|MongoDB|TLS|null)$/;

describe("no hard-coded English on the main screens", () => {
  for (const file of MAIN) {
    it(file, () => {
      const src = readFileSync(join(here, "..", file), "utf8").replace(/\/\/.*$/gm, "").replace(/\{\/\*[\s\S]*?\*\/\}/g, "");
      const found = [];
      // JSX text between tags: ">Some words<"
      for (const m of src.matchAll(/>\s*([A-Za-z][A-Za-z ,.'!:·()\u2013\u2014-]*[A-Za-z.!)])\s*</g)) {
        const text = m[1].trim();
        if (text && !ALLOWED.test(text) && /[a-z]{3,}/.test(text)) found.push(text);
      }
      // Labels people see or hear.
      for (const m of src.matchAll(/\b(aria-label|placeholder|title|label|subtitle)="([^"]*[A-Za-z]{3,}[^"]*)"/g)) {
        if (!ALLOWED.test(m[2])) found.push(`${m[1]}="${m[2]}"`);
      }
      expect(found).toEqual([]);
    });
  }
});

// A key used in a screen but missing from the dictionary shows up as raw text (e.g. "share.btn"), so every fixed
// t("...") key in the screens must exist in English. Keys built at run time (t(`x.${y}`)) fall back on purpose.
describe("every key a screen uses exists", () => {
  const srcDir = join(dirname(fileURLToPath(import.meta.url)), "..");
  const known = new Set(flat(en).map(([k]) => k));
  for (const file of MAIN) {
    it(file, () => {
      const text = readFileSync(join(srcDir, file), "utf8");
      const used = [...text.matchAll(/\bt\(\s*["']([\w.]+)["']/g)].map((m) => m[1]);
      expect(used.filter((k) => !known.has(k))).toEqual([]);
    });
  }
});
