// Assess emails in the browser with the visitor's own Gemini key. Nothing loads until this is called.
import type { FromWorker, Job } from "./live.worker";
import type { Inbox } from "./types";

export interface RawEmail { id: string; received_at: string; from: string; subject: string; body: string }
export type RawProfile = Record<string, unknown>;
export type LiveProgress =
  | { stage: "loading" }
  | { stage: "reading"; done: number; total: number }
  | { stage: "deciding"; done: number; total: number };
export class LiveError extends Error {}

export function assessLive({ emails, profile, key, onProgress, signal }: {
  emails: RawEmail[];
  profile: RawProfile;
  key: string;
  onProgress: (p: LiveProgress) => void;
  signal?: AbortSignal;
}): Promise<Inbox> {
  const clean = key.trim();
  // A key is plain visible characters. Anything else can't be sent as a header.
  if (!/^[\x21-\x7e]+$/.test(clean)) {
    return Promise.reject(new LiveError("That doesn't look like a Gemini API key. Paste the key on its own."));
  }
  if (signal?.aborted) return Promise.reject(new LiveError("Stopped."));

  return new Promise((resolve, reject) => {
    onProgress({ stage: "loading" });
    const worker = new Worker(new URL("./live.worker.ts", import.meta.url), { type: "module" });
    const stop = () => fail("Stopped.");
    const finish = () => {
      worker.terminate();
      signal?.removeEventListener("abort", stop);
    };
    const fail = (message: string) => {
      finish();
      reject(new LiveError(message));
    };
    signal?.addEventListener("abort", stop);
    worker.onerror = () => fail("Couldn't start the live engine. Reload the page and try again.");
    worker.onmessage = ({ data }: MessageEvent<FromWorker>) => {
      if (data.type === "progress") onProgress(data.progress);
      else if (data.type === "error") fail(data.message);
      else {
        finish();
        resolve(JSON.parse(data.page) as Inbox);
      }
    };
    const job: Job = {
      inbox: JSON.stringify(emails),
      profile: JSON.stringify(profile),
      key: clean,
      pyodide: new URL(`${import.meta.env.BASE_URL}pyodide/`, document.baseURI).href,
    };
    worker.postMessage(job);
  });
}
