import Details from "./Details";
import { needLine, plural } from "./headline";
import { SECTION_LOOK } from "./sections";
import type { Inbox } from "./types";
import type { Live } from "./useLive";
import type { Run } from "./useRun";
import type { Workspace } from "./workspace";

interface Props {
  space: Workspace;
  run: Run;
  live: Live;
  results: Inbox | null;
}

/** The day in numbers once assessed, then the rules every email is checked against. */
export default function Overview({ space, run, live, results }: Props) {
  const count = space.emails.length;
  const busy = run.running || live.running;
  const replay = () => {
    live.clear();
    run.start();
    window.location.hash = "emails";
  };
  const scams = results?.scam_emails ?? 0;

  return (
    <main className="overview">
      <h1 tabIndex={-1}>
        {results ? needLine(results) : `${space.first}, ${count} ${plural(count, "email is", "emails are")} waiting`}
      </h1>

      {!results && (
        <div className="assess">
          {busy ? (
            <a className="primary" href="#emails">See the run</a>
          ) : space.pristine ? (
            <button type="button" className="primary" onClick={replay}>Assess my emails</button>
          ) : (
            <>
              <p className="changed">
                You've changed the inbox or details, so assessing needs a live run with your own Gemini key.
              </p>
              <a className="primary" href="#emails">Assess with Gemini</a>
            </>
          )}
        </div>
      )}
      {results && (
        <>
          <ul className="counts" aria-label="Deals by section">
            {results.sections.map((section) => {
              const { icon: Icon, todo } = SECTION_LOOK[section.id];
              return (
                <li key={section.id} className={section.id}>
                  <a className={`count ${section.id}`} href={`#emails/${section.id}`}>
                    <span className="count-number">{results.deals.filter((d) => d.section === section.id).length}</span>
                    <span className="count-name">
                      <Icon />
                      {section.title}
                    </span>
                    <span className="count-todo">{todo}</span>
                  </a>
                </li>
              );
            })}
          </ul>

          <ul className="totals">
            <li>
              <strong>{results.emails_read}</strong> {plural(results.emails_read, "email", "emails")} read, as of {results.today}
            </li>
            <li>
              <strong>{scams}</strong>{" "}
              <span className={scams > 0 ? "hl" : undefined}>likely {plural(scams, "scam", "scams")}</span>
              {scams > 0 && ". Don't click, sign in or pay."}
            </li>
          </ul>
          <p className="source">{results === live.result ? "Live results from your Gemini key." : "Results from saved Gemini answers."}</p>
        </>
      )}

      <Details space={space} />

      {results && (
        <div className="actions">
          <a className="primary" href="#emails">Go to emails</a>
        </div>
      )}
    </main>
  );
}
