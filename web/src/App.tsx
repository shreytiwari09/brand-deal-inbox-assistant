import { useEffect, useRef, useState } from "react";
import data from "./inbox.json";
import DealList from "./DealList";
import DealView from "./DealView";
import HowItWorks from "./HowItWorks";
import Overview from "./Overview";
import Start from "./Start";
import TopBar from "./TopBar";
import AssessPanel from "./AssessPanel";
import { longDate } from "./format";
import { foundLine, needLine, plural } from "./headline";
import InboxEditor from "./InboxEditor";
import { useMedia, useRoute } from "./hooks";
import { useLive } from "./useLive";
import { useRun } from "./useRun";
import { useWorkspace } from "./workspace";
import type { Inbox } from "./types";

const saved = data as Inbox; // the sample inbox, assessed with saved answers

export default function App() {
  const route = useRoute();
  const wide = useMedia("(min-width: 900px)");
  const [page, sectionId] = route.split("/");
  const how = route === "how-it-works";
  // Anything that isn't one of the other screens is the emails: the inbox, a deal, a section or a mangled address.
  const view = route === "" ? "start" : route === "overview" ? "overview" : how ? "how" : "emails";

  const live = useLive();
  // Changing an email or a detail makes what was found out of date.
  const space = useWorkspace(() => {
    live.clear();
    run.reset();
  });
  // A link straight to a sample deal shows it, as long as the samples are untouched and no live run is involved.
  const sampleDeal = space.pristine && !live.result && !live.running && !live.error && saved.deals.some((item) => item.id === route);
  const run = useRun(saved.arrivals.length, sampleDeal, space.pristine);

  const results = live.result ?? (space.pristine && run.finished ? saved : null);
  const filled = results ?? saved;
  const running = run.running || live.running;
  const editing = !run.running && (!results || route === "inbox");
  const chosen = results?.deals.find((deal) => deal.id === route);
  // Once assessed, a wide screen always has something open on the right.
  const first = results?.deals.find((deal) => deal.section === sectionId) ?? results?.deals[0];
  const deal = view !== "emails" || route === "inbox" ? undefined
    : run.running ? saved.deals.find((item) => item.id === route) : (chosen ?? (wide ? first : undefined));
  const previous = useRef(route);

  useEffect(() => {
    const from = previous.current;
    previous.current = route;
    const name = `${space.first}'s`;
    document.title = {
      start: "Brand deal inbox assistant",
      overview: `${name} overview`,
      how: "How it works",
      emails: chosen ? chosen.title : `${name} emails`,
    }[view];
    const find = (selector: string) => document.querySelector<HTMLElement>(selector);
    const fromDeal = filled.deals.some((item) => item.id === from);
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
    const opened = row ?? (deal?.id === route ? find("main h2") : find("h1"));
    // On a phone the row has to scroll into view; everywhere else nothing should move.
    opened?.focus({ preventScroll: wide || !row });
  }, [route, view, page, sectionId, wide, chosen]);

  // Said aloud at the start, at a few points and at the end, not at every email.
  const [said, setSaid] = useState("");
  const p = live.progress;
  const stage = run.running ? (run.done! >= run.total / 2 ? "half" : "start")
    : p ? (p.stage === "loading" ? "start" : p.stage === "deciding" ? "deciding" : p.done >= p.total / 2 ? "half" : "start")
    : results ? "end" : "idle";
  const before = useRef(stage);
  useEffect(() => {
    if (before.current === stage) return;
    before.current = stage;
    setSaid({
      idle: "",
      start: "Assessing the emails.",
      half: "More than half of the emails are read.",
      deciding: "Deciding and writing replies.",
      end: results ? `Done. ${foundLine(results)}` : "",
    }[stage]);
    // The buttons that had focus are gone, so move on to what took their place.
    const lost = !document.activeElement || document.activeElement === document.body
      || Boolean(document.activeElement.closest(".run"));
    if (!lost) return;
    const next = stage === "end" ? ".list .found" : stage === "start" ? ".list h1" : null;
    if (next) document.querySelector<HTMLElement>(next)?.focus({ preventScroll: true });
  }, [stage]);

  const total = space.emails.length;
  const list = view === "emails" && (
    <DealList inbox={filled} shown={run.running ? run.done! : filled.arrivals.length} running={run.running}
      alone={!deal} current={deal?.id}
      title={running ? `Assessing ${space.first}'s emails`
        : editing ? `${total} ${plural(total, "email", "emails")}${results ? " in the inbox" : " waiting"}`
        : needLine(filled)}
      subtitle={editing || run.running ? `As of ${longDate(space.details.today)}.`
        : `${filled.emails_read} ${plural(filled.emails_read, "email", "emails")} read, as of ${filled.today}.`}
      panel={<AssessPanel space={space} run={run} live={live} saved={saved} results={results} editing={editing} />}
      waiting={editing ? <InboxEditor space={space} locked={running} /> : null} />
  );
  const screen = view === "start" ? <Start space={space} assessed={Boolean(results)} /> : (
    <div className="app">
      <TopBar creator={space.first} how={how} tab={view === "how" ? undefined : view} />
      {view === "overview" && <Overview space={space} run={run} live={live} results={results} />}
      {how && <main className="pane"><HowItWorks inbox={saved} linked={space.pristine && !live.result} /></main>}
      {view === "emails" && (
        <div className={deal ? "two" : undefined}>
          {(wide || !deal) && list}
          {deal && (
            <main className="pane">
              <DealView key={deal.id} deal={deal}
                section={filled.sections.find((item) => item.id === deal.section)!} />
            </main>
          )}
        </div>
      )}
    </div>
  );
  return (
    <>
      {screen}
      <p className="sr-only" aria-live="polite">{said}</p>
    </>
  );
}
