// Small interface effects, written for this app (inspired by "spotlight card" style effects) with no animation
// library: one shared pointer listener, at most one style update per frame, only on devices with a mouse, and
// nothing at all when the person asked their system to reduce motion.
const SPOT = ".card, .kpi, .eval-metric, .feature, .palette-item";

export function startEffects() {
  if (typeof window === "undefined") return;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  const fine = window.matchMedia("(hover: hover) and (pointer: fine)");
  let frame = 0, last = null, el = null;
  window.addEventListener("pointermove", (e) => {
    if (reduce.matches || !fine.matches) return;
    last = e;
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      const target = last.target instanceof Element ? last.target.closest(SPOT) : null;
      if (el && el !== target) el.classList.remove("spot-on");
      el = target;
      if (!el) return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${last.clientX - r.left}px`);
      el.style.setProperty("--my", `${last.clientY - r.top}px`);
      el.classList.add("spot-on");
    });
  }, { passive: true });
  document.addEventListener("pointerleave", () => { el?.classList.remove("spot-on"); el = null; });
}
