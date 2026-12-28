import { useState } from "react";
import sampleEmails from "../../data/inbox.json";
import sampleProfile from "../../data/creator_profile.json";
import holdout from "../../eval/holdout_emails.json";
import type { RawEmail } from "./live";

/** The creator's details as the page reads and edits them. Fields it doesn't know are kept as they are. */
export interface Details {
  name: string;
  email: string;
  niche: string;
  platforms: Record<string, Record<string, string | number>>;
  base_rates_inr: Record<string, number>;
  current_exclusivity: { brand: string; category: string; until: string; terms: string }[];
  content_rules: string[];
  usage_rights_policy: string;
  today: string;
  [other: string]: unknown;
}

export const SAMPLE_EMAILS: RawEmail[] = sampleEmails;
export const SAMPLE_DETAILS = sampleProfile as unknown as Details;
export const MOCK_EMAILS: RawEmail[] = holdout;

export const MAX_EMAILS = 20;
export const MAX_CHARS = 5000;

// Other sites under the same github.io address share this storage, so the names say whose they are.
const EMAILS_KEY = "brand-deal-inbox.emails";
const DETAILS_KEY = "brand-deal-inbox.details";

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const text = (value: unknown, max = MAX_CHARS) => typeof value === "string" && value.length <= max;
const object = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isEmails = (value: unknown): value is RawEmail[] =>
  Array.isArray(value) && value.length <= MAX_EMAILS
  && value.every((e) => object(e) && ["id", "received_at", "from", "subject", "body"].every((k) => text(e[k])));

/** What is wrong with these details, in plain words. Empty when the tool can use them. */
export function problems(d: Details): string[] {
  const found: string[] = [];
  if (!d.name.trim()) found.push("Add a name.");
  if (!/^\S+@\S+\.\S+$/.test(d.email)) found.push("Add the creator's own email address, like name@example.com.");
  if (!d.niche.trim()) found.push("Add a niche.");
  if (!Object.values(d.base_rates_inr).every((rate) => Number.isInteger(rate) && rate > 0))
    found.push("Each rate must be a whole number of rupees above 0.");
  if (!d.content_rules.every((rule) => rule.trim())) found.push("Fill in or remove the empty content rule.");
  if (!d.current_exclusivity.every((x) => x.brand.trim() && x.category.trim() && x.until))
    found.push("Each exclusivity deal needs a brand, a category and an end date.");
  if (!/\d+ months?/.test(d.usage_rights_policy))
    found.push("Say in the content-use policy how many months are included, like \"3 months\".");
  if (!d.today) found.push("Choose today's date.");
  return found;
}

const isDetails = (value: unknown): value is Details => {
  if (!object(value)) return false;
  const d = value as Details;
  try {
    return object(d.platforms) && object(d.base_rates_inr) && Array.isArray(d.content_rules)
      && Array.isArray(d.current_exclusivity) && text(d.today) && d.content_rules.every((rule) => text(rule))
      && d.current_exclusivity.every((x) => [x.brand, x.category, x.until, x.terms].every((value) => text(value)))
      && problems(d).length === 0;
  } catch {
    return false; // a field has the wrong type
  }
};

// Storage can be off or hold rubbish; either way the samples are used.
function load<T>(key: string, valid: (value: unknown) => value is T, fallback: T): T {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) ?? "null");
    return valid(value) ? value : fallback;
  } catch {
    return fallback;
  }
}
function save(key: string, value: unknown, fallback: unknown) {
  try {
    if (same(value, fallback)) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* the edits then last until reload */
  }
}

/** The emails and details that will be assessed. Edits are kept in this browser. */
export function useWorkspace(changed: () => void) {
  const [emails, setEmailState] = useState(() => load(EMAILS_KEY, isEmails, SAMPLE_EMAILS));
  const [details, setDetailState] = useState(() => load(DETAILS_KEY, isDetails, SAMPLE_DETAILS));

  // Any change makes earlier results out of date, so they are cleared at once.
  const setEmails = (next: RawEmail[]) => {
    if (same(next, emails)) return;
    save(EMAILS_KEY, next, SAMPLE_EMAILS);
    setEmailState(next);
    changed();
  };
  const setDetails = (next: Details) => {
    if (same(next, details)) return;
    save(DETAILS_KEY, next, SAMPLE_DETAILS);
    setDetailState(next);
    changed();
  };
  const sampleInbox = same(emails, SAMPLE_EMAILS);
  const sampleDetails = same(details, SAMPLE_DETAILS);

  return {
    emails, details, setEmails, setDetails, sampleInbox, sampleDetails,
    pristine: sampleInbox && sampleDetails, // the saved answers apply only to these
    first: details.name.trim().split(/\s+/)[0],
  };
}

export type Workspace = ReturnType<typeof useWorkspace>;
