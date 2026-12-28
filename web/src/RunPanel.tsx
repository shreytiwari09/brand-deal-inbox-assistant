import { foundLine } from "./headline";
import type { Inbox } from "./types";
import type { Run } from "./useRun";

/** The button, then the bar, then what was found. It replays saved answers and says so. */
export default function RunPanel({ inbox, run }: { inbox: Inbox; run: Run }) {
  const { done, total, running, finished, start, skip } = run;

  if (finished) {
    return (
      <div className="run finished">
        <p className="found" tabIndex={-1}>
          <strong>Done.</strong> {foundLine(inbox)}
        </p>
        <button type="button" className="secondary" onClick={start}>Run again</button>
      </div>
    );
  }
  if (!running) {
    return (
      <div className="run">
        <button type="button" className="primary" onClick={start}>Assess my emails</button>
        <p className="soft">Replays saved Gemini answers. It takes a few seconds.</p>
      </div>
    );
  }
  return (
    <div className="run running">
      <p className="run-count">Email {done! + 1} of {total}</p>
      <div className="track" role="progressbar" aria-label="Emails assessed" aria-valuemin={0}
        aria-valuemax={total} aria-valuenow={done!}>
        <span style={{ transform: `scaleX(${done! / total})` }} />
      </div>
      <p className="run-subject">{inbox.arrivals[done!].subject}</p>
      <p className="soft">Replaying saved Gemini answers. Nothing is being sent to an AI now.</p>
      <button type="button" className="secondary" onClick={skip}>Show results now</button>
    </div>
  );
}
