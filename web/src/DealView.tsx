import { useState, type ReactNode } from "react";
import Category from "./Category";
import Draft from "./Draft";
import MarkedEmail from "./MarkedEmail";
import { useMedia } from "./hooks";
import { AlertIcon, BackIcon, CheckIcon } from "./icons";
import type { Deal, Finding } from "./types";

const calm = () => (window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

export default function DealView({ deal }: { deal: Deal }) {
  const [selected, setSelected] = useState<string | null>(null);
  const byId = new Map(deal.findings.map((finding) => [finding.id, finding]));
  const facts = deal.findings.filter((finding) => finding.kind === "fact");
  const good = deal.findings.filter((finding) => finding.kind === "good");
  const concerns = deal.findings.filter((finding) => finding.kind !== "fact" && finding.kind !== "good");
  const marked = concerns.filter((finding) => finding.quoted);
  const unmarked = concerns.filter((finding) => !finding.quoted);
  const chosen = selected ? byId.get(selected) : undefined;
  // Matches the media query in styles.css that puts the notes beside the email.
  const beside = useMedia("(min-width: 71rem)");

  // One quiet line above the email: how many there are, and what the highlighting means.
  const lead = [
    deal.emails.length > 1 ? `${deal.emails.length} emails, newest first.` : "",
    deal.findings.some((finding) => finding.quoted) ? "Highlighted words are the proof. Tap any underlined or highlighted text to match them up." : "",
  ].join(" ").trim();

  const showWords = (id: string, byKeyboard: boolean) => {
    setSelected(id);
    const words = document.querySelector<HTMLElement>(`mark[data-findings~="${CSS.escape(id)}"]`);
    // On a phone the words can be a screen away, so a keyboard user is taken to them.
    if (byKeyboard && !window.matchMedia("(min-width: 900px)").matches) words?.focus({ preventScroll: true });
    words?.scrollIntoView({ block: "center", behavior: calm() });
  };
  const showNote = (id: string) => {
    setSelected(id);
    // On a phone the caption at the bottom shows the note, so the page stays put.
    if (window.matchMedia("(min-width: 900px)").matches) {
      document.getElementById(`note-${id}`)?.scrollIntoView({ block: "nearest", behavior: calm() });
    }
  };

  // A finding is a button when its words are marked in an email, plain text when they aren't.
  const note = (finding: Finding, content = <>{finding.text}</>) =>
    finding.quoted ? (
      <button type="button" id={`note-${finding.id}`} className={`note ${finding.kind}`}
        aria-pressed={selected === finding.id} onClick={(event) => showWords(finding.id, event.detail === 0)}>
        {content}
      </button>
    ) : (
      <div id={`note-${finding.id}`} className={`note ${finding.kind}`}>{content}</div>
    );

  const concern = (finding: Finding) => (
    <li key={finding.id}>
      {note(finding, (
        <>
            {finding.kind === "unknown" ? <span className="dash" aria-hidden="true" /> : <AlertIcon />}
            <span>{finding.text}</span>
          </>
        ))}
      </li>
    );

    const fact = (finding: Finding) => {
      const split = finding.text.indexOf(": ");
      const [name, value] = split > 0 ? [finding.text.slice(0, split), finding.text.slice(split + 2)] : ["", finding.text];
      return (
        <li key={finding.id}>
          {note(finding, (
            <>
              {name && <span className="term-name">{name}</span>}
              <span className="term-value">{value}</span>
            </>
          ))}
        </li>
      );
    };

    const concernNotes = concerns.length > 0 && (
    <>
      {marked.length > 0 && <ul>{marked.map(concern)}</ul>}
      {unmarked.length > 0 && (
        <>
          {marked.length > 0 && <h3>Also worth knowing</h3>}
          <ul>{unmarked.map(concern)}</ul>
        </>
      )}
    </>
  );
  const passedNotes = (good.length > 0 || deal.passed !== null) && (
    <div className="passed">
      <h3>{deal.passed !== null ? `${deal.passed} of 5 checks passed` : "Checks passed"}</h3>
      <ul>
        {good.map((finding) => (
          <li key={finding.id}>{note(finding, <><CheckIcon /><span>{finding.text}</span></>)}</li>
        ))}
      </ul>
    </div>
  );
  const emails = (
    <section key="emails" className="emails" aria-label="Email">
      {lead && <p className="soft lead">{lead}</p>}
      {deal.emails.map((email) => (
        <MarkedEmail key={email.id} email={email} findings={byId} selected={selected} onSelect={showNote} />
      ))}
    </section>
  );
  const notes = (key: string, label: string, content: ReactNode) =>
    content && <section key={key} className="notes" aria-label={label}>{content}</section>;

  return (
      <>
      <div className={chosen ? "deal captioned" : "deal"}>
        <a className="back" href="#">
          <BackIcon /> All deals
        </a>

        <header className="deal-head">
          <h2 tabIndex={-1}>
            <span className="step-line">
              <span className="step">{deal.action}</span>
              {deal.your_call && <span className="your-call">It's your call</span>}
            </span>
            <span className="brand">{deal.title}</span>
          </h2>
          <p className="verdict">
            <Category name={deal.category} />
            {deal.trust_text && (
              <span className={`trust ${deal.trust}`}>
                <span className={deal.trust === "no_warning" ? undefined : "hl"}>{deal.trust_text}</span>
              </span>
            )}
          </p>
          {deal.unread && <p>I couldn't read this email. Please open it yourself.</p>}
          {deal.pay_change && <p className="pay-change">{deal.pay_change}</p>}
        </header>

        {facts.length > 0 && <ul className="terms" aria-label="What they're offering">{facts.map(fact)}</ul>}

        <div className={lead ? "review led" : "review"}>
          {beside
            ? [emails, notes("all", "Notes", (concernNotes || passedNotes) && <>{concernNotes}{passedNotes}</>)]
            : [notes("concerns", "Problems and warnings", concernNotes), emails, notes("passed", "Checks", passedNotes)]}
        </div>

        <Draft deal={deal} />

      </div>
      <div aria-live="polite">
        {chosen && (
          <div className="caption">
            <p>{chosen.text}</p>
            <button type="button" onClick={() => setSelected(null)}>Close</button>
          </div>
        )}
      </div>
    </>
  );
}
