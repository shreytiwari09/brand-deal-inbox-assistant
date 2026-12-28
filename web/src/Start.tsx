import type { Inbox } from "./types";
import type { Run } from "./useRun";

/** Choose whose inbox to assess. There is one creator, so there is one choice. */
export default function Start({ inbox, run }: { inbox: Inbox; run: Run }) {
  const { profile } = inbox;
  return (
    <main className="start">
      <h1 tabIndex={-1}>Whose inbox are we checking?</h1>
      <a className="creator" href="#overview">
        <span className="creator-name">{profile.name}</span>
        <span className="creator-niche">Creates about {profile.niche}</span>
        <span className="audience">
          {profile.audience.map((account) => (
            <span key={account.platform}>
              <strong>{account.platform}</strong> {account.size}
            </span>
          ))}
        </span>
        <span className="waiting">
          <strong>{inbox.emails_read}</strong> {run.finished ? "emails assessed" : "emails waiting to be assessed"}
        </span>
        {profile.exclusivity.map((deal) => (
          <span key={deal.brand} className="creator-read">
            Current deal: {deal.brand}, {deal.category}, until {deal.until}
          </span>
        ))}
        <span className="go">Open {inbox.creator}'s inbox</span>
      </a>
      <p className="soft">A demo with a sample inbox, built from saved Gemini answers. It can't send anything.</p>
      <a className="text-link" href="#how-it-works">How it works</a>
    </main>
  );
}
