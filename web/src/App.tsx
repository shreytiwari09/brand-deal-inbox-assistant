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
    if (wide) return;
    // On a phone each screen replaces the last, so focus follows: into the deal, or back to its row.
    const target = route
      ? document.querySelector<HTMLElement>("main h2")
      : document.querySelector<HTMLElement>(`a[href="#${CSS.escape(from)}"]`);
    target?.focus({ preventScroll: !!route });
  }, [route, wide, how, chosen]);

  const showList = wide || (!deal && !how);
  return (
    <div className="app">
      {showList && <DealList inbox={inbox} wide={wide} current={how ? "how-it-works" : deal?.id} />}
      {(deal || how) && (
        <main className="pane">
          {how ? <HowItWorks inbox={inbox} /> : deal && <DealView key={deal.id} deal={deal} />}
        </main>
      )}
    </div>
  );
}
