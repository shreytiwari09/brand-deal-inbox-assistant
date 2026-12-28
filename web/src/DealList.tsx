import Category from "./Category";
import type { Deal, Inbox } from "./types";

const plural = (count: number, one: string, many: string) => (count === 1 ? one : many);

function Row({ deal, current }: { deal: Deal; current: boolean }) {
  // Spelled out on the row only when it is a warning in itself.
  const junk = deal.category === "Likely scam" || deal.category === "Spam";
  return (
    <a className="row" href={`#${deal.id}`} aria-current={current ? "page" : undefined}>
      <span className="row-head">
        <span className="row-title">{deal.title}</span>
        {deal.pay && <span className="row-pay">{deal.pay}</span>}
        {junk && <Category name={deal.category} />}
      </span>
      {deal.why && <span className="row-why">{deal.why}</span>}
      <span className="row-foot">
        <span className="row-step">{deal.action}</span>
        {deal.due && <span className="row-due">Next date {deal.due}</span>}
      </span>
    </a>
  );
}

export default function DealList({ inbox, current, alone }: { inbox: Inbox; current?: string; alone: boolean }) {
  const need = inbox.deals.filter((deal) => deal.section === "attention").length;
  const scams = inbox.scam_emails;
  const Main = alone ? "main" : "div"; // beside an open deal, the deal is the main part
  return (
    <Main className="list">
      <header>
        <h1 tabIndex={-1}>
          {need === 0 ? "Nothing needs you today" : `${inbox.creator}, ${need} ${plural(need, "deal needs", "deals need")} you`}
        </h1>
        {scams > 0 && (
          <p className="scam-line">
            <span className="hl">
              {scams} likely {plural(scams, "scam", "scams")}. Don't click, sign in or pay.
            </span>
          </p>
        )}
        <p className="soft demo">
          {inbox.emails_read} emails read, as of {inbox.today}. Demo with a sample inbox, built from saved Gemini
          answers. It can't send anything.{" "}
          <a className="text-link" href="#how-it-works" aria-current={current === "how-it-works" ? "page" : undefined}>
            How it works
          </a>
        </p>
      </header>

      <nav aria-label="Deals">
        {inbox.sections.map((section) => {
          const deals = inbox.deals.filter((deal) => deal.section === section.id);
          return (
            deals.length > 0 && (
              <section key={section.id}>
                <h2>{section.title}</h2>
                <ul>
                  {deals.map((deal) => (
                    <li key={deal.id}>
                      <Row deal={deal} current={deal.id === current} />
                    </li>
                  ))}
                </ul>
              </section>
            )
          );
        })}
      </nav>
    </Main>
  );
}
