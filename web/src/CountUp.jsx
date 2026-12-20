// Counts a number up from zero when it first appears (about 0.7 s, easing out). Anything that is not a plain
// number (a percentage text, a dash) is shown as is; with reduced motion the final value shows at once.
import { useEffect, useRef, useState } from "react";

export default function CountUp({ value, duration = 700 }) {
  const n = typeof value === "number" ? value : null;
  const [shown, setShown] = useState(n === null ? value : 0);
  const from = useRef(0);
  useEffect(() => {
    if (n === null) { setShown(value); return undefined; }
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setShown(n); return undefined; }
    const start = performance.now(), a = from.current;
    let id = 0;
    const tick = (now) => {
      const p = Math.min(1, (now - start) / duration);
      const v = a + (n - a) * (1 - Math.pow(1 - p, 3));
      setShown(Number.isInteger(n) ? Math.round(v) : Math.round(v * 100) / 100);
      if (p < 1) id = requestAnimationFrame(tick); else from.current = n;
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [n, value, duration]);
  return <>{typeof shown === "number" ? shown.toLocaleString("en-IN") : shown}</>;
}
