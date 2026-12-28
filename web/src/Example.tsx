import { AlertIcon } from "./icons";
import type { Inbox } from "./types";

/** One real finding beside the sentence that proves it, taken from the data. */
export default function Example({ inbox, linked }: { inbox: Inbox; linked: boolean }) {
  for (const deal of inbox.deals) {
    for (const finding of deal.findings.filter((f) => f.kind === "problem" && f.quoted)) {
      for (const { body } of deal.emails) {
        const at = body.findIndex((part) => part.findings.includes(finding.id));
        if (at < 0) continue;
        // The rest of the sentence around the marked words.
        const before = (body[at - 1]?.text ?? "").split(/[.!?]\s+/).pop();
        const after = (body[at + 1]?.text ?? "").match(/^[^.!?]*[.!?]?/)?.[0];
        return (
          <figure className="example">
            <blockquote className="paper">
              {before}
              <span className="hl">{body[at].text}</span>
              {after}
            </blockquote>
            <figcaption>
              <p className="example-note">
                <AlertIcon />
                <span>{finding.text}</span>
              </p>
              {linked && (
                <a className="text-link" href={`#${deal.id}`}>
                  See it in the {deal.title} email
                </a>
              )}
            </figcaption>
          </figure>
        );
      }
    }
  }
  return null;
}
