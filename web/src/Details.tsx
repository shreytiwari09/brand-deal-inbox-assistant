import { useState, type FormEvent } from "react";
import { longDate, rateName, rupees } from "./format";
import { problems, SAMPLE_DETAILS, type Details as Values, type Workspace } from "./workspace";

/** The rules every email is checked against. They can be read, edited and put back. */
export default function Details({ space }: { space: Workspace }) {
  const [draft, setDraft] = useState<Values | null>(null);
  const [wrong, setWrong] = useState<string[]>([]);
  const [said, setSaid] = useState("");
  const shown = space.details;
  const edit = (patch: Partial<Values>) => setDraft({ ...draft!, ...patch });
  const close = (message: string) => {
    setDraft(null);
    setWrong([]);
    setSaid(message);
    requestAnimationFrame(() => document.getElementById("rules-heading")?.focus());
  };
  const save = (event: FormEvent) => {
    event.preventDefault();
    const found = problems(draft!);
    setWrong(found);
    if (found.length) return;
    space.setDetails(draft!);
    close("Details saved.");
  };

  return (
    <section className="rules" aria-labelledby="rules-heading">
      <h2 id="rules-heading" tabIndex={-1}>{draft ? "Edit details" : "Your rules"}</h2>
      <p>Every email is checked against these.</p>
      <p className="sr-only" aria-live="polite">{said}</p>
      {!draft && (
        <>
          <div className="actions">
            <button type="button" className="secondary" onClick={() => { setSaid(""); setDraft(shown); }}>
              Edit details
            </button>
            {!space.sampleDetails && (
              <button type="button" className="secondary"
                onClick={() => { space.setDetails(SAMPLE_DETAILS); close("The original details are back."); }}>
                Reset to {SAMPLE_DETAILS.name.split(" ")[0]}'s originals
              </button>
            )}
          </div>
          <div className="rule-grid">
            <div>
              <h3>Usual rates</h3>
              <dl className="rates">
                {Object.entries(shown.base_rates_inr).map(([key, rate]) => (
                  <div key={key}>
                    <dt>{rateName(key)}</dt>
                    <dd>{rupees(rate)}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div>
              <h3>Content rules</h3>
              <ul>
                {shown.content_rules.map((rule, index) => <li key={index}>{rule}</li>)}
                {shown.content_rules.length === 0 && <li>None.</li>}
              </ul>
            </div>
            <div>
              <h3>Exclusive right now</h3>
              <ul>
                {shown.current_exclusivity.map((deal, index) => (
                  <li key={index}>
                    <strong>{deal.brand}</strong>, {deal.category}, until {longDate(deal.until)}. {deal.terms}
                  </li>
                ))}
                {shown.current_exclusivity.length === 0 && <li>None.</li>}
              </ul>
            </div>
            <div>
              <h3>Use of your content</h3>
              <p>{shown.usage_rights_policy}</p>
            </div>
          </div>
        </>
      )}
      {draft && (
        <form className="fields" onSubmit={save} noValidate>
          <label>Name<input type="text" value={draft.name} onChange={(e) => edit({ name: e.target.value })} /></label>
          <label>Niche<input type="text" value={draft.niche} onChange={(e) => edit({ niche: e.target.value })} /></label>
          <label>
            Own email (hidden from the AI)
            <input type="email" value={draft.email} onChange={(e) => edit({ email: e.target.value })} />
          </label>
          <label>Today<input type="date" value={draft.today} onChange={(e) => edit({ today: e.target.value })} /></label>

          <fieldset>
            <legend>Usual rates, in rupees</legend>
            {Object.entries(draft.base_rates_inr).map(([key, rate]) => (
              <label key={key}>
                {rateName(key)}
                <input type="number" inputMode="numeric" min="1" step="1" value={rate || ""}
                  onChange={(e) => edit({ base_rates_inr: { ...draft.base_rates_inr, [key]: Number(e.target.value) } })} />
              </label>
            ))}
          </fieldset>

          <fieldset>
            <legend>Content rules</legend>
            {draft.content_rules.map((rule, index) => (
              <div className="item" key={index}>
                <input type="text" aria-label={`Content rule ${index + 1}`} value={rule}
                  onChange={(e) => edit({ content_rules: draft.content_rules.map((r, i) => (i === index ? e.target.value : r)) })} />
                <button type="button" className="secondary" aria-label={`Remove content rule ${index + 1}`}
                  onClick={() => edit({ content_rules: draft.content_rules.filter((_, i) => i !== index) })}>
                  Remove
                </button>
              </div>
            ))}
            <button type="button" className="secondary" onClick={() => edit({ content_rules: [...draft.content_rules, ""] })}>
              Add a rule
            </button>
          </fieldset>

          <fieldset>
            <legend>Exclusivity deals</legend>
            {draft.current_exclusivity.map((deal, index) => {
              const change = (patch: Partial<typeof deal>) => edit({
                current_exclusivity: draft.current_exclusivity.map((d, i) => (i === index ? { ...d, ...patch } : d)),
              });
              return (
                <div className="deal-fields" key={index}>
                  <label>Brand<input type="text" value={deal.brand} onChange={(e) => change({ brand: e.target.value })} /></label>
                  <label>Category<input type="text" value={deal.category} onChange={(e) => change({ category: e.target.value })} /></label>
                  <label>Until<input type="date" value={deal.until} onChange={(e) => change({ until: e.target.value })} /></label>
                  <label>Terms<input type="text" value={deal.terms} onChange={(e) => change({ terms: e.target.value })} /></label>
                  <button type="button" className="secondary"
                    onClick={() => edit({ current_exclusivity: draft.current_exclusivity.filter((_, i) => i !== index) })}>
                    Remove this deal
                  </button>
                </div>
              );
            })}
            <button type="button" className="secondary" onClick={() => edit({
              current_exclusivity: [...draft.current_exclusivity, { brand: "", category: "", until: "", terms: "" }],
            })}>
              Add a deal
            </button>
          </fieldset>

          <label>
            Content-use policy
            <textarea rows={3} value={draft.usage_rights_policy}
              onChange={(e) => edit({ usage_rights_policy: e.target.value })} />
          </label>

          {wrong.length > 0 && (
            <ul className="problem" role="alert">{wrong.map((line) => <li key={line}>{line}</li>)}</ul>
          )}
          <div className="actions">
            <button type="submit" className="primary">Save changes</button>
            <button type="button" className="secondary" onClick={() => close("")}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}
