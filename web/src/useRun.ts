import { useEffect, useState } from "react";

const KEY = "brand-deal-inbox.assessed";
const STEP_MS = 450; // the same for every email: it is a replay, not live work

// Storage can be switched off; then the finished state just isn't remembered.
const remembered = () => {
  try {
    return sessionStorage.getItem(KEY) === "yes";
  } catch {
    return false;
  }
};
const remember = (finished: boolean) => {
  try {
    if (finished) sessionStorage.setItem(KEY, "yes");
    else sessionStorage.removeItem(KEY);
  } catch {
    /* nothing to do */
  }
};

/** How far the replay has got: how many emails are assessed, or null before it starts. */
export function useRun(total: number, openedDeal: boolean, pristine: boolean) {
  // A link straight to a deal shows everything, with no run to sit through.
  const [done, setDone] = useState<number | null>(() => (openedDeal || (pristine && remembered()) ? total : null));
  const running = done !== null && done < total;
  const finished = done === total;

  if (openedDeal && done === null) setDone(total);

  useEffect(() => {
    if (finished) remember(true);
  }, [finished]);
  useEffect(() => {
    if (!running) return;
    const timer = setTimeout(() => setDone(done + 1), STEP_MS);
    return () => clearTimeout(timer);
  }, [done, running]);

  const start = () => {
    remember(false);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setDone(still ? total : 0);
  };
  const skip = () => setDone(total);
  const reset = () => {
    remember(false);
    setDone(null);
  };

  return { done, total, running, finished, start, skip, reset };
}

export type Run = ReturnType<typeof useRun>;
