import Example from "./Example";
import { BackIcon } from "./icons";
import type { Inbox } from "./types";

export default function HowItWorks({ inbox }: { inbox: Inbox }) {
  return (
    <div className="how">
      <a className="back" href="#">
        <BackIcon /> All deals
      </a>
      <h2 tabIndex={-1}>How it works</h2>
      <ol>
        <li>
          <strong>Gemini reads and quotes.</strong> It reads each brand email and pulls out the terms, with the exact
          words they came from.
        </li>
        <li>
          <strong>Python checks and decides.</strong> Plain rules compare the terms with your rate and your limits,
          look for scam signs, and choose the next step.
        </li>
        <li>
          <strong>You send.</strong> You get a draft reply. Nothing goes out unless you send it yourself.
        </li>
      </ol>
      <Example inbox={inbox} />
      <h3>How well it did</h3>
      <p>
        On a small test of 15 emails, the first run put 13 of 15 in the right category. After fixes it was 14 of 15.
        Fifteen emails is too few to promise anything about yours.
      </p>
      <h3>Check it yourself</h3>
      <p>
        The saved Gemini answers are in the repository. <code>make demo</code> replays them without a key.{" "}
        <code>make live</code> asks Gemini again with your own key.
      </p>
      <p>This page is a demo built from saved Gemini answers. It can't send anything.</p>
      <a className="text-link" href="https://github.com/shreytiwari09/brand-deal-inbox-assistant">
        Read the code on GitHub
      </a>
    </div>
  );
}
