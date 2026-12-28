import { useState, type ReactNode } from "react";
import DealHeader from "./DealHeader";
import Draft from "./Draft";
import MarkedEmail from "./MarkedEmail";
import Note from "./Note";
import Terms from "./Terms";
import { useMedia } from "./hooks";
import { AlertIcon, BackIcon, CheckIcon } from "./icons";
import type { Deal, Email, Finding, Inbox } from "./types";

const calm = () => (window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

export default function DealView({ deal, section }: { deal: Deal; section: Inbox["sections"][number] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const byId = new Map(deal.findings.map((finding) => [finding.id, finding]));
  const facts = deal.findings.filter((finding) => finding.kind === "fact");
  const good = deal.findings.filter((finding) => finding.kind === "good");
  const concerns = deal.findings.filter((finding) => finding.kind !== "fact" && finding.kind !== "good");
  const marked = concerns.filter((finding) => finding.quoted);
  const unmarked = concerns.filter((finding) => !finding.quoted);
  // A note and its marked words carry the same number, 1 being the most serious.
  const numbers = new Map(marked.map((finding, index) => [finding.id, index + 1]));
  const chosen = selected ? byId.get(selected) : undefined;
  // Matches the media query in styles.css that puts the notes beside the email.
  const beside = useMedia("(min-width: 71rem)");

  // One quiet line by the email: how many there are, and what the highlighting means.
  const lead = [
    deal.emails.length > 1 ? `${deal.emails.length} emails, newest first.` : "",
    deal.findings.some((finding) => finding.quoted) ? "Highlighted words are the proof. Tap them, or a note, to match them up." : "",
  ].join(" ").trim();
  const leadLine = lead && <p className="soft lead">{lead}</p>;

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

  const noteProps = { selected, onShow: showWords };

  const concern = (finding: Finding) => (
    <li key={finding.id}>
      <Note finding={finding} {...noteProps}>
        {numbers.has(finding.id) ? (
          <span className="key">{numbers.get(finding.id)}</span>
        ) : finding.kind === "unknown" ? (
          <span className="dash" aria-hidden="true" />
        ) : (
          <AlertIcon />
        )}
        <span>{finding.text}</span>
      </Note>
    </li>
  );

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
          <li key={finding.id}>
            <Note finding={finding} {...noteProps}>
              <CheckIcon />
              <span>{finding.text}</span>
            </Note>
          </li>
        ))}
      </ul>
    </div>
  );
  const emails = (key: string, label: string, list: Email[], intro?: ReactNode) =>
    list.length > 0 && (
      <section key={key} className="emails" aria-label={label}>
        {intro}
        {list.map((email) => (
          <MarkedEmail key={email.id} email={email} findings={byId} numbers={numbers}
            selected={selected} onSelect={showNote} />
        ))}
      </section>
    );
  const notes = (key: string, label: string, content: ReactNode) =>
    content && <section key={key} className="notes" aria-label={label}>{content}</section>;

  return (
      <>
      <div className={chosen ? "deal captioned" : "deal"}>
        <a className="back" href="#emails">
          <BackIcon /> All emails
        </a>

        <div className="brief">
          <DealHeader deal={deal} section={section} />
          {facts.length > 0 && <Terms facts={facts} {...noteProps} />}
        </div>

        <div className="review">
          {beside
            ? [
                emails("emails", "Email", deal.emails),
                notes("all", "Notes", (leadLine || concernNotes || passedNotes) && <>{leadLine}{concernNotes}{passedNotes}</>),
              ]
            : [
                // On a narrow screen the newest email comes first, with every note right under it.
                emails("emails", "Email", deal.emails.slice(0, 1), leadLine),
                notes("concerns", "Problems and warnings", concernNotes),
                emails("earlier", "Earlier emails", deal.emails.slice(1)),
                notes("passed", "Checks", passedNotes),
              ]}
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
