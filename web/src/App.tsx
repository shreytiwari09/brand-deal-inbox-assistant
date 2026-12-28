import { useEffect, useRef } from "react";
import data from "./inbox.json";
import DealList from "./DealList";
import DealView from "./DealView";
import HowItWorks from "./HowItWorks";
import { useMedia, useRoute } from "./hooks";
import type { Inbox } from "./types";

const inbox = data as Inbox;

export default function App() {
  const route = useRoute();
  const wide = useMedia("(min-width: 900px)");
  const how = route === "how-it-works";
  const chosen = inbox.deals.find((deal) => deal.id === route);
  // A wide screen always has something open on the right.
  const deal = how ? undefined : (chosen ?? (wide ? inbox.deals[0] : undefined));
  const previous = useRef(route);

  useEffect(() => {
    const from = previous.current;
    previous.current = route;
    document.title = how ? "How it works" : chosen ? chosen.title : `${inbox.creator}'s brand inbox`;
    // Keep the open deal in sight in the list beside it.
    if (wide) document.querySelector("nav [aria-current]")?.scrollIntoView({ block: "nearest" });
    if (from === route) return;
    window.scrollTo(0, 0);
    // Focus follows the change of screen: into what was opened, or on a phone back to its row.
    const find = (selector: string) => document.querySelector<HTMLElement>(selector);
    const opened = wide || route ? find("main h2") : find(`a[href="#${CSS.escape(from)}"]`);
    // On a phone the row has to scroll into view; everywhere else nothing should move.
    (opened ?? find("h1"))?.focus({ preventScroll: wide || !!route });
  }, [route, wide, how, chosen]);

  const pane = Boolean(deal || how);
  const showList = wide || !pane;
  return (
    <div className={pane ? "app two" : "app"}>
      {showList && <DealList inbox={inbox} alone={!pane} current={how ? "how-it-works" : deal?.id} />}
      {pane && (
        <main className="pane">
          {how ? <HowItWorks inbox={inbox} /> : deal && <DealView key={deal.id} deal={deal} />}
        </main>
      )}
    </div>
  );
}
