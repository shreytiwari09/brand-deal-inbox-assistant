import { longDate } from "./format";
import { plural } from "./headline";
import type { Workspace } from "./workspace";

const ACCOUNTS = [["instagram", "Instagram", "followers"], ["youtube", "YouTube", "subscribers"]] as const;

/** Choose whose inbox to assess. There is one creator, so there is one choice. */
export default function Start({ space, assessed }: { space: Workspace; assessed: boolean }) {
  const { details } = space;
  const count = space.emails.length;
  return (
    <main className="start">
      <h1 tabIndex={-1}>Whose inbox are we checking?</h1>
      <a className="creator" href="#overview">
        <span className="creator-name">{details.name}</span>
        <span className="creator-niche">Creates about {details.niche}</span>
        <span className="audience">
          {ACCOUNTS.map(([key, label, unit]) => details.platforms[key] && (
            <span key={key}>
              <strong>{label}</strong> {Number(details.platforms[key][unit]).toLocaleString("en-US")} {unit}
            </span>
          ))}
        </span>
        <span className="waiting">
          <strong>{count}</strong> {plural(count, "email", "emails")} {assessed ? "assessed" : "waiting to be assessed"}
        </span>
        {details.current_exclusivity.map((deal, index) => (
          <span key={index} className="creator-read">
            Current deal: {deal.brand}, {deal.category}, until {longDate(deal.until)}
          </span>
        ))}
        <span className="go">Open {space.first}'s inbox</span>
      </a>
      <p className="soft">
        A demo with a sample inbox. Add emails or change the details, then assess them with your own Gemini key. It can't
        send anything.
      </p>
      <a className="text-link" href="#how-it-works">How it works</a>
    </main>
  );
}
