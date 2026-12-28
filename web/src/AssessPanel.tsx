import { useState, type FormEvent } from "react";
import { foundLine } from "./headline";
import type { Inbox } from "./types";
import type { Live } from "./useLive";
import type { Run } from "./useRun";
import type { Workspace } from "./workspace";

interface Props {
  space: Workspace;
  run: Run;
  live: Live;
  saved: Inbox;
  results: Inbox | null;
  editing: boolean;
}

/** The buttons, then the bar, then what was found. It always says which kind of answers these are. */
export default function AssessPanel({ space, run, live, saved, results, editing }: Props) {
  const [asking, setAsking] = useState(false);
  const count = space.emails.length;
  const toEmails = () => {
    window.location.hash = "emails";
  };
  const replay = () => {
    live.clear();
    run.start();
    toEmails();
  };
  const goLive = (event?: FormEvent) => {
    event?.preventDefault();
    if (!live.key.trim() || count === 0) return;
    run.reset();
    setAsking(false);
    void live.start(space.emails, space.details);
    toEmails();
  };

  if (run.running) {
    const done = run.done!;
    return (
      <div className="run running">
        <p className="run-count">Email {done + 1} of {run.total}</p>
        <Bar done={done} total={run.total} />
        <p className="run-subject">{saved.arrivals[done].subject}</p>
        <p className="soft">Replaying saved Gemini answers. Nothing is being sent to an AI now.</p>
        <button type="button" className="secondary" onClick={run.skip}>Show results now</button>
      </div>
    );
  }
  if (live.progress) {
    const p = live.progress;
    const total = p.stage === "loading" ? count : p.total;
    const done = p.stage === "loading" ? 0 : p.stage === "reading" ? p.done : p.total;
    return (
      <div className="run running">
        <p className="run-count">
          {p.stage === "loading" ? "Getting ready" : p.stage === "reading"
            ? `Read ${p.done} of ${p.total} emails` : "Deciding and writing replies"}
        </p>
        <Bar done={done} total={total} />
        <p className="soft">A live run with your Gemini key. Often 5 to 15 seconds an email. If Google is busy it waits and retries, which can take minutes.</p>
        <button type="button" className="secondary" onClick={live.cancel}>Cancel</button>
      </div>
    );
  }

  const keyForm = (
    <form className="key-form" onSubmit={goLive}>
      <label htmlFor="gemini-key">Your Gemini API key</label>
      <input id="gemini-key" type="password" autoComplete="off" spellCheck={false} value={live.key}
        onChange={(event) => live.setKey(event.target.value)} />
      <p className="soft">
        <a className="text-link" href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
          Get a key from Google AI Studio
        </a>
      </p>
      <p className="soft">
        The key stays in this tab, goes only to Google and is forgotten on reload. If your browser offers to save it, say no.
        On Google's free tier, emails may be used to improve its products, so don't paste private emails. A run often
        takes 5 to 15 seconds an email, longer if Google is busy.
      </p>
      <button type="submit" className="primary" disabled={!live.key.trim() || count === 0}>Assess with Gemini</button>
    </form>
  );
  const failed = live.error && (
    <div className="failed" role="alert">
      <p><strong>The live run didn't finish.</strong> {live.error}</p>
      <p className="soft">Your emails and details are still here.</p>
      <button type="button" className="secondary" onClick={() => goLive()}>Try again</button>
    </div>
  );

  if (results && !editing) {
    const isLive = results === live.result;
    return (
      <div className="run finished">
        <p className="found" tabIndex={-1}>
          <strong>Done.</strong> {foundLine(results)}
        </p>
        <p className="source">{isLive ? "Live results from your Gemini key." : "Results from saved Gemini answers."}</p>
        <div className="actions">
          <button type="button" className="secondary" onClick={isLive ? () => goLive() : replay}>Run again</button>
          <a className="secondary" href="#inbox">Add or remove emails</a>
          {!isLive && (
            <button type="button" className="secondary" aria-expanded={asking} onClick={() => setAsking(!asking)}>
              Run it live with Gemini
            </button>
          )}
        </div>
        {asking && !isLive && keyForm}
      </div>
    );
  }

  return (
    <div className="run">
      {failed}
      {space.pristine ? (
        <>
          <div className="actions">
            {results
              ? <a className="primary" href="#emails">Back to the results</a>
              : <button type="button" className="primary" onClick={replay}>Assess my emails</button>}
            <button type="button" className="secondary" aria-expanded={asking} onClick={() => setAsking(!asking)}>
              Run it live with Gemini
            </button>
          </div>
          <p className="soft">"Assess my emails" replays saved Gemini answers. No key needed.</p>
          {(asking || live.error) && keyForm}
        </>
      ) : results ? (
        <a className="primary" href="#emails">Back to the results</a>
      ) : (
        <>
          <p className="changed">
            You've changed the {space.sampleInbox ? "details" : space.sampleDetails ? "emails" : "emails and details"}, so
            the saved answers no longer apply. Assessing now needs a live run with your own Gemini key.
          </p>
          {count === 0 ? <p>Add an email to assess.</p> : keyForm}
        </>
      )}
    </div>
  );
}

function Bar({ done, total }: { done: number; total: number }) {
  return (
    <div className="track" role="progressbar" aria-label="Emails read" aria-valuemin={0} aria-valuemax={total}
      aria-valuenow={done}>
      <span style={{ transform: `scaleX(${total ? done / total : 0})` }} />
    </div>
  );
}
