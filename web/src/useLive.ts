import { useRef, useState } from "react";
import { assessLive, LiveError, type LiveProgress, type RawEmail, type RawProfile } from "./live";
import type { Inbox } from "./types";

/** A real run with the visitor's own key. The key and the results live in memory only. */
export function useLive() {
  const [key, setKey] = useState("");
  const [progress, setProgress] = useState<LiveProgress | null>(null); // set while running
  const [error, setError] = useState("");
  const [result, setResult] = useState<Inbox | null>(null);
  const current = useRef<AbortController | null>(null);

  const stop = () => {
    current.current?.abort();
    current.current = null;
    setProgress(null);
    setError("");
  };
  /** Stop any run and forget what it found. */
  const clear = () => {
    stop();
    setResult(null);
  };
  const start = async (emails: RawEmail[], profile: RawProfile) => {
    clear();
    const controller = new AbortController();
    current.current = controller;
    setProgress({ stage: "loading" });
    try {
      const inbox = await assessLive({
        emails, profile, key: key.trim(), signal: controller.signal,
        onProgress: (p) => current.current === controller && setProgress(p),
      });
      if (current.current !== controller) return; // cancelled or out of date
      setResult(inbox);
    } catch (problem) {
      if (current.current !== controller) return;
      setError(problem instanceof LiveError ? problem.message : "Something went wrong with the live run. Try again.");
    }
    current.current = null;
    setProgress(null);
  };

  return { key, setKey, progress, running: progress !== null, error, result, start, cancel: stop, clear };
}

export type Live = ReturnType<typeof useLive>;
