import Category from "./Category";
import { AlertIcon } from "./icons";
import type { Deal } from "./types";

/** The decision and its reason, readable in one glance. */
export default function DealHeader({ deal }: { deal: Deal }) {
  // Yellow for something missing, pink for a problem or warning.
  const reason = deal.findings.find((finding) => finding.text === deal.why);
  const missing = !reason || reason.kind === "unknown";

  return (
    <header className="deal-head">
      <h2 tabIndex={-1}>
        <span className="brand">{deal.title}</span>
        <span className="step">{deal.action}</span>
      </h2>
      {deal.why && (
        <p className={missing ? "reason missing" : "reason"}>
          <AlertIcon />
          <span>
            <span className="hl">{deal.why}</span>
          </span>
        </p>
      )}
      <p className="verdict">
        {deal.your_call && <span className="your-call">It's your call</span>}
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
  );
}
