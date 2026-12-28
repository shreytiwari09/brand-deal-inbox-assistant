import { needLine, plural } from "./headline";
import { SECTION_LOOK } from "./sections";
import type { Inbox } from "./types";
import type { Run } from "./useRun";

/** The day in numbers, then the rules every email is checked against. */
export default function Overview({ inbox, run }: { inbox: Inbox; run: Run }) {
  const assess = () => {
    run.start();
    window.location.hash = "emails";
  };
  const { profile, scam_emails: scams } = inbox;
  return (
    <main className="overview">
      <h1 tabIndex={-1}>
        {run.finished ? needLine(inbox) : `${inbox.creator}, ${inbox.emails_read} emails are waiting`}
      </h1>

      {!run.finished && (
        <div className="assess">
          {run.running ? (
            <a className="primary" href="#emails">See the run, {run.done} of {run.total} done</a>
          ) : (
            <button type="button" className="primary" onClick={assess}>Assess my emails</button>
          )}
        </div>
      )}
      {run.finished && (
        <>

      <ul className="counts" aria-label="Deals by section">
        {inbox.sections.map((section) => {
          const { icon: Icon, todo } = SECTION_LOOK[section.id];
          const count = inbox.deals.filter((deal) => deal.section === section.id).length;
          return (
            <li key={section.id} className={section.id}>
              <a className={`count ${section.id}`} href={`#emails/${section.id}`}>
                <span className="count-number">{count}</span>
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
          <strong>{inbox.emails_read}</strong> emails read, as of {inbox.today}
        </li>
        <li>
          <strong>{scams}</strong>{" "}
          <span className={scams > 0 ? "hl" : undefined}>likely {plural(scams, "scam", "scams")}</span>
          {scams > 0 && ". Don't click, sign in or pay."}
        </li>
      </ul>
        </>
      )}

      <section className="rules" aria-labelledby="rules-heading">
        <h2 id="rules-heading">Your rules</h2>
        <p>Every email is checked against these.</p>
        <div className="rule-grid">
          <div>
            <h3>Usual rates</h3>
            <dl className="rates">
              {profile.rates.map((rate) => (
                <div key={rate.name}>
                  <dt>{rate.name}</dt>
                  <dd>{rate.price}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div>
            <h3>Content rules</h3>
            <ul>
              {profile.rules.map((rule) => <li key={rule}>{rule}</li>)}
            </ul>
          </div>
          <div>
            <h3>Exclusive right now</h3>
            <ul>
              {profile.exclusivity.map((deal) => (
                <li key={deal.brand}>
                  <strong>{deal.brand}</strong>, {deal.category}, until {deal.until}. {deal.terms}
                </li>
              ))}
              {profile.exclusivity.length === 0 && <li>None.</li>}
            </ul>
          </div>
          <div>
            <h3>Use of your content</h3>
            <p>{profile.usage}</p>
          </div>
        </div>
      </section>

      {run.finished && (
        <div className="actions">
          <a className="primary" href="#emails">Go to emails</a>
          <button type="button" className="secondary" onClick={assess}>Run again</button>
        </div>
      )}
    </main>
  );
}
