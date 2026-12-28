import Example from "./Example";
import type { Inbox } from "./types";

export default function HowItWorks({ inbox, linked }: { inbox: Inbox; linked: boolean }) {
  return (
    <div className="how">
      <h1 tabIndex={-1}>How it works</h1>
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
      <h2>Try your own</h2>
      <p>
        Under Emails you can add or remove emails, and on Overview you can change the creator's details. Assessing those
        is a live run with your own Gemini key, using the same Python rules inside your browser.
      </p>
      <Example inbox={inbox} linked={linked} />
      <h2>How well it did</h2>
      <p>
        On a small test of 15 emails, the first run put 13 of 15 in the right category. After fixes it was 14 of 15.
        Fifteen emails is too few to promise anything about yours.
      </p>
      <h2>Check it yourself</h2>
      <p>
        The saved Gemini answers are in the repository. <code>make demo</code> replays them without a key.{" "}
        <code>make live</code> asks Gemini again with your own key.
      </p>
      <p>This page is a demo. The sample results come from saved Gemini answers. It can't send anything.</p>
      <a className="text-link" href="https://github.com/shreytiwari09/brand-deal-inbox-assistant">
        Read the code on GitHub
      </a>
    </div>
  );
}
