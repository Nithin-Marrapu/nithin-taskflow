/**
 * useCountUp(value): a number that counts up smoothly from its old value to the new one.
 * Used for the dashboard stat cards (0 → 36). Shows the final number at once if
 * animations are switched off.
 */
import { useEffect, useRef, useState } from "react";

import { effectsEnabled } from "./effects.js";

export default function useCountUp(value, duration = 900) {
  const [shown, setShown] = useState(effectsEnabled() ? 0 : value);
  const from = useRef(effectsEnabled() ? 0 : value);

  useEffect(() => {
    if (!effectsEnabled()) {
      setShown(value);
      from.current = value;
      return undefined;
    }
    const start = performance.now();
    const startValue = from.current;
    let frame;
    // Every animation frame, move a bit closer; ease-out so it slows down at the end.
    const tick = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - (1 - progress) ** 3;
      setShown(Math.round(startValue + (value - startValue) * eased));
      if (progress < 1) frame = requestAnimationFrame(tick);
      else from.current = value;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value, duration]);

  return shown;
}
