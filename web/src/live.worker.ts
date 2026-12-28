// Runs the project's Python in Pyodide. The key stays in this worker's memory and goes only to Gemini.
import type { LiveProgress } from "./live";

export interface Job { inbox: string; profile: string; key: string; pyodide: string } // pyodide: folder URL
export type FromWorker =
  | { type: "progress"; progress: LiveProgress }
  | { type: "page"; page: string }
  | { type: "error"; message: string };

const GEMINI = "https://generativelanguage.googleapis.com/v1beta/interactions";

// The same files the command line runs, minus the ones only it needs.
const sources = import.meta.glob<string>(
  ["../../dealdesk/*.py", "!../../dealdesk/cli.py", "!../../dealdesk/evaluate.py",
    "!../../dealdesk/terminal.py"],
  { query: "?raw", import: "default", eager: true },
);

const post = (message: FromWorker) => postMessage(message);

async function loadPython(folder: string) {
  // Served by our own site, so it is imported by address rather than bundled.
  const { loadPyodide, version } = await import(/* @vite-ignore */ `${folder}pyodide.mjs`);
  const quiet = () => {};
  const python = await loadPyodide({
    indexURL: folder,
    // Only the pydantic wheels come from here; Pyodide checks each against the lock file's hash.
    packageBaseUrl: `https://cdn.jsdelivr.net/pyodide/v${version}/full/`,
    stdout: quiet,
    stderr: quiet,
  });
  await python.loadPackage("pydantic", { messageCallback: quiet, errorCallback: quiet });
  python.FS.mkdirTree("/home/pyodide/dealdesk");
  for (const [path, text] of Object.entries(sources)) {
    python.FS.writeFile(`/home/pyodide/dealdesk/${path.split("/").pop()}`, text);
  }
  return python.pyimport("dealdesk.browser");
}

onmessage = async ({ data }: MessageEvent<Job>) => {
  const { inbox, profile, key, pyodide } = data;

  // Python waits for each answer, which a worker may do with a synchronous request.
  const send = (body: string) => {
    const request = new XMLHttpRequest();
    request.open("POST", GEMINI, false);
    request.timeout = 60_000;
    request.setRequestHeader("content-type", "application/json");
    request.setRequestHeader("x-goog-api-key", key);
    request.send(body);
    return [request.status, request.responseText];
  };
  const progress = (stage: "reading" | "deciding", done: number, total: number) =>
    post({ type: "progress", progress: { stage, done, total } });

  let engine;
  try {
    engine = await loadPython(pyodide);
  } catch {
    post({ type: "error", message: "Couldn't load the Python engine. Check your internet connection and try again." });
    return;
  }
  try {
    const answer = JSON.parse(engine.reply(inbox, profile, send, progress));
    post(answer.page ? { type: "page", page: answer.page } : { type: "error", message: answer.error });
  } catch {
    post({ type: "error", message: "Something went wrong while assessing the emails." });
  }
};
