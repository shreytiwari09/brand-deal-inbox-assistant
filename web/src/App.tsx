import { useEffect, useRef, useState } from "react";
import data from "./inbox.json";
import DealList from "./DealList";
import DealView from "./DealView";
import HowItWorks from "./HowItWorks";
import Overview from "./Overview";
import Start from "./Start";
import TopBar from "./TopBar";
import { foundLine } from "./headline";
import { useMedia, useRoute } from "./hooks";
import { useRun } from "./useRun";
import type { Inbox } from "./types";

const inbox = data as Inbox;

export default function App() {
  const route = useRoute();
  const wide = useMedia("(min-width: 900px)");
  const [page, sectionId] = route.split("/");
  const how = route === "how-it-works";
  // Anything that isn't one of the other screens is the emails: a deal, a section, or a mangled address.
  const view = route === "" ? "start" : route === "overview" ? "overview" : how ? "how" : "emails";
  const chosen = inbox.deals.find((deal) => deal.id === route);
  const run = useRun(inbox.arrivals.length, Boolean(chosen));
  // Once assessed, a wide screen always has something open on the right.
  const first = inbox.deals.find((deal) => deal.section === sectionId) ?? inbox.deals[0];
  const deal = view === "emails" ? (chosen ?? (wide && run.finished ? first : undefined)) : undefined;
  const previous = useRef(route);

  useEffect(() => {
    const from = previous.current;
    previous.current = route;
    const name = `${inbox.creator}'s`;
    document.title = {
      start: "Brand deal inbox assistant",
      overview: `${name} overview`,
      how: "How it works",
      emails: chosen ? chosen.title : `${name} emails`,
    }[view];
    const find = (selector: string) => document.querySelector<HTMLElement>(selector);
    const fromDeal = inbox.deals.some((item) => item.id === from);
    const changed = from !== route;
    if (changed) window.scrollTo(0, 0);
    // Keep the open deal in sight in the list beside it.
    if (wide) find(".list [aria-current]")?.scrollIntoView({ block: "nearest" });
    // A section asked for by name is brought to the top, unless we are coming back from one of its deals.
    const heading = page === "emails" && sectionId && !fromDeal ? find(`#section-${CSS.escape(sectionId)} h2`) : null;
    if (heading) {
      const list = find(".two .list");
      if (wide && list) list.scrollTop += heading.getBoundingClientRect().top - list.getBoundingClientRect().top - 16;
      else heading.scrollIntoView();
      heading.focus({ preventScroll: true });
      return;
    }
    if (!changed) return;
    // Focus follows the change of screen: into what was opened, or back to the row it was opened from.
    const row = view === "emails" && !chosen && fromDeal ? find(`a.row[href="#${CSS.escape(from)}"]`) : null;
    const opened = row ?? (chosen ? find("main h2") : find("h1"));
    // On a phone the row has to scroll into view; everywhere else nothing should move.
    opened?.focus({ preventScroll: wide || !row });
  }, [route, view, page, sectionId, wide, chosen]);

  // Said aloud at the start, halfway and the end, not at every email.
  const [said, setSaid] = useState("");
  const stage = run.finished ? "end" : run.done === null ? "idle" : run.done >= run.total / 2 ? "half" : "start";
  const before = useRef(stage);
  useEffect(() => {
    if (before.current === stage) return;
    before.current = stage;
    setSaid({
      idle: "",
      start: `Assessing ${run.total} emails.`,
      half: `More than half of the ${run.total} emails assessed.`,
      end: `Done. ${foundLine(inbox)}`,
    }[stage]);
    // The buttons that had focus are gone, so move on to what took their place.
    const lost = !document.activeElement || document.activeElement === document.body
      || Boolean(document.activeElement.closest(".run"));
    if (!lost) return;
    const next = stage === "end" ? ".list .found" : stage === "start" ? ".list h1" : null;
    if (next) document.querySelector<HTMLElement>(next)?.focus({ preventScroll: true });
  }, [stage, run.total]);
  const live = <p className="sr-only" aria-live="polite">{said}</p>;

  const list = <DealList inbox={inbox} run={run} alone={!deal} current={deal?.id} />;
  const screen = view === "start" ? <Start inbox={inbox} run={run} /> : (
    <div className="app">
      <TopBar creator={inbox.creator} how={how} tab={view === "how" ? undefined : view} />
      {view === "overview" && <Overview inbox={inbox} run={run} />}
      {how && <main className="pane"><HowItWorks inbox={inbox} /></main>}
      {view === "emails" && (
        <div className={deal ? "two" : undefined}>
          {(wide || !deal) && list}
          {deal && (
            <main className="pane">
              <DealView key={deal.id} deal={deal}
                section={inbox.sections.find((item) => item.id === deal.section)!} />
            </main>
          )}
        </div>
      )}
    </div>
  );
  return (
    <>
      {screen}
      {live}
    </>
  );
}
