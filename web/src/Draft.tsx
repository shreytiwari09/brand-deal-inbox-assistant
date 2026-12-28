import { useRef, useState } from "react";
import { CopyIcon } from "./icons";
import type { Deal } from "./types";

export default function Draft({ deal }: { deal: Deal }) {
  const [status, setStatus] = useState("");
  const text = useRef<HTMLParagraphElement>(null);

  if (!deal.draft) {
    return <p className="no-draft">There's no draft reply for this one.</p>;
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(deal.draft!);
      setStatus("Copied");
    } catch {
      // Select the words so they can be copied by hand.
      window.getSelection()?.selectAllChildren(text.current!);
      setStatus("Couldn't copy. The reply is now selected, so copy it from your phone or keyboard menu.");
    }
  };

  return (
    <section className="draft" aria-labelledby="draft-heading">
      <h3 id="draft-heading">Draft reply</h3>
      <p className="soft">Not sent. Read it, change what you like, and send it from your own email.</p>
      <p className="draft-text" ref={text}>{deal.draft}</p>
      <button type="button" className="copy" onClick={copy}>
        <CopyIcon /> Copy reply
      </button>
      <p className="copy-status" aria-live="polite">{status}</p>
    </section>
  );
}
