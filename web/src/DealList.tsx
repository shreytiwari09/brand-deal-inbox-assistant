import Category from "./Category";
import { needLine, plural } from "./headline";
import RunPanel from "./RunPanel";
import { SECTION_LOOK } from "./sections";
import type { Deal, Inbox } from "./types";
import type { Run } from "./useRun";

function Row({ deal, current, joined }: { deal: Deal; current: boolean; joined: number }) {
  // Spelled out on the row only when it is a warning in itself.
  const junk = deal.category === "Likely scam" || deal.category === "Spam";
  const Icon = SECTION_LOOK[deal.section].icon;
  return (
    <a className="row" href={`#${deal.id}`} aria-current={current ? "page" : undefined}>
      <span className="row-head">
        <span className="row-title">{deal.title}</span>
        {deal.pay && <span className="row-pay">{deal.pay}</span>}
        {junk && <Category name={deal.category} />}
      </span>
      {deal.why && <span className="row-why">{deal.why}</span>}
      {joined > 1 && <span className="row-joined">{joined} emails, one deal</span>}
      <span className="row-foot">
        <span className="row-step">
          <Icon />
          {deal.action}
        </span>
        {deal.due && <span className="row-due">Next date {deal.due}</span>}
      </span>
    </a>
  );
}

export default function DealList({ inbox, run, current, alone }: {
  inbox: Inbox; run: Run; current?: string; alone: boolean;
}) {
  const scams = inbox.scam_emails;
  const { finished, running } = run;
  // How many of each deal's emails have been assessed so far.
  const joined = new Map<string, number>();
  for (const { deal } of inbox.arrivals.slice(0, run.done ?? 0)) joined.set(deal, (joined.get(deal) ?? 0) + 1);
  return (
    // Beside an open deal, the deal is the main part.
    <div className={running ? "list filling" : "list"} role={alone ? "main" : undefined}>
      <header>
        <h1 tabIndex={-1}>
          {finished ? needLine(inbox) : running ? "Assessing your emails" : `${inbox.emails_read} emails waiting`}
        </h1>
        {finished && scams > 0 && (
          <p className="scam-line">
            <span className="hl">
              {scams} likely {plural(scams, "scam", "scams")}. Don't click, sign in or pay.
            </span>
          </p>
        )}
        <p className="soft demo">
          {finished ? `${inbox.emails_read} emails read, as of ${inbox.today}.` : `As of ${inbox.today}.`}
        </p>
      </header>

      <RunPanel inbox={inbox} run={run} />

      <nav aria-label="Deals">
        {inbox.sections.map((section) => {
          const deals = inbox.deals.filter((deal) => deal.section === section.id && joined.has(deal.id));
          const { icon: Icon, todo } = SECTION_LOOK[section.id];
          return (
            (!finished || deals.length > 0) && (
              <section key={section.id} id={`section-${section.id}`} className={section.id}>
                <div className="section-head">
                  <h2 tabIndex={-1}>
                    <Icon />
                    {section.title}
                    {run.done !== null && <span className="section-count">{deals.length}</span>}
                  </h2>
                  <p>{todo}</p>
                </div>
                {deals.length === 0 ? (
                  <p className="empty">Nothing here yet</p>
                ) : (
                  <ul>
                    {deals.map((deal) => (
                      <li key={deal.id}>
                        <Row deal={deal} current={deal.id === current} joined={joined.get(deal.id)!} />
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )
          );
        })}
      </nav>
    </div>
  );
}
