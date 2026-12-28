# Web page plan

**Goal:** a fast, read-only React page that shows Riya her deals, hosted for free from GitHub, using the same saved results as the terminal.

**Why:** Riya isn't technical, so a page suits her better than a terminal. JEEVIT can open one link and see the tool work.

**Approach chosen:** a static page. Python writes one JSON file with everything already decided and cleaned, and React only displays it. Rejected: a live app that calls Gemini, because it needs a server, exposes the quota to strangers and can fail during a review.

**Spec:** `spec.md`, plus this file for the page.

## Global Constraints

- React never decides anything: no trust, rate, date or category logic in the browser.
- Email text is untrusted. It is shown as text only: no `dangerouslySetInnerHTML`, no clickable links made from email text.
- The page can't send anything. It says that it is a demo built from saved Gemini answers.
- The creator's own email address is masked. No API key, analytics, or request to another site. Fonts are self-hosted.
- Plain words a creator understands. Never show internal names such as `deal_offer`.
- Never say or imply that a sender is safe or verified.
- No AI attribution lines in commits. Each task commits only its own files, by path.

## The data file: `web/src/inbox.json`

```ts
type Section = "attention" | "check" | "quick" | "none";
type Kind = "problem" | "warning" | "unknown" | "good" | "fact";
interface Finding { id: string; kind: Kind; text: string; quoted: boolean }  // quoted: its words are marked in an email
interface Part { text: string; findings: string[] }                           // joined in order, parts give the full text
interface Email { id: string; from: string; date: string; subject: Part[]; body: Part[] }
interface Deal {
  id: string; section: Section; title: string; category: string;
  work: string | null; pay: string | null; pay_change: string | null; due: string | null;
  step: "accept" | "negotiate" | "ask_for_details" | "decline" | "ignore" | "report";
  action: string; your_call: boolean;
  trust: "no_warning" | "check_first" | "dont_reply" | null; trust_text: string | null;
  passed: number | null;      // of 5 checks; null when there is no offer to check
  why: string | null;         // the one finding that matters most, for the list
  findings: Finding[]; emails: Email[]; draft: string | null; unread: boolean;
}
interface Inbox {
  creator: string; today: string; emails_read: number; scam_emails: number;
  sections: { id: Section; title: string }[]; deals: Deal[];
}
```

Deals are in the same order as the terminal summary. Emails in a deal are newest first.

- `problem`: a failed check, or a hard scam sign. `warning`: any other trust flag or note, a passed deadline, or a newer unclear term. `unknown`: not stated or missing. `good`: a passed check. `fact`: the work, pay, dates and usage terms as stated, for example "Pay: $800".
- Findings are ordered problem, warning, unknown, good, fact. `why` explains the deal's section: in `check` it is the first sender flag; otherwise, if what they want or the pay is missing and nothing is a problem, a short sentence saying so; otherwise the text of the first problem, warning or unknown.

## Task 1: Terminal wording and the data file (Python)

**Files:** modify `dealdesk/report.py`, `dealdesk/cli.py`; create `dealdesk/web.py`, `web/src/inbox.json`; tests in `tests/test_report.py`, `tests/test_web.py`.

**Terminal summary:**
1. Say each missing thing once. When a "Unclear or missing" line is shown, leave out the "?" lines for pay and usage, which it already covers. Other "?" lines stay.
2. When the next step is `decline`, leave out "?" lines and the "Unclear or missing" line.
3. "Every email" uses plain words: `deal_offer` "Real offer", `needs_more_info` "Needs details", `not_a_fit` "Doesn't fit", `scam_or_phishing` "Likely scam", `spam` "Spam". `results.json` keeps the original names.

**Data file:** `page_json(result: Result, profile: Profile, inbox: list[Email]) -> str` in `dealdesk/web.py`, reusing `report.py`'s formatting and the same rules 1 and 2 (for `decline`, no `unknown` findings). New command `dealdesk web` replays the saved answers and writes `web/src/inbox.json` (`--web-out` changes the path); it needs no key.

- Quotes are matched the way `verify.quote_found` matches them (case, spacing, curly quotes and dashes ignored) and turned into parts. Overlapping quotes share a part. A flag's quote is looked for in the deal's emails, newest first, body then subject; a term's quote in the email it came from. If it isn't found, `quoted` is false.
- Body text keeps its line breaks. Control and invisible formatting characters are removed as in `clean`, and `mask` hides the creator's email. Joining the parts gives exactly that cleaned text.

**Tests must cover:** the three wording rules; parts join back to the full text; overlapping quotes; a quote with different case, spacing and dashes; a quote in the subject; a quote that isn't found; masking; a hostile brand and body (script tag, bidi characters) staying plain text; a missing brand; an unread email; and that the committed `web/src/inbox.json` equals a fresh export of the saved answers.

## Task 2: The page (React)

**Files:** everything in `web/` except `web/src/inbox.json`; `.github/workflows/pages.yml`.

**Stack:** Vite, React, TypeScript, plain CSS, `@fontsource-variable/anek-latin`. No UI kit, no router library, no animation library. `base: "./"`, so it works at any address.

**Who and where:** Riya, on her phone, with a minute before a shoot. The second reader is a hiring engineer on a laptop who needs to see within seconds that every finding is backed by the email's own words.

**Idea:** a manager has gone through her inbox with a pen. Opening a deal shows the real email on white paper with the exact words behind each finding highlighted, and the notes beside it. That marked-up email is the one bold element; everything else stays quiet.

- **Colour:** paper `#FFFFFF`, desk about `#E8EDF7`, pen ink about `#1A2160` for text, softer ink for secondary text, highlighter yellow about `#FFE84D` for facts, highlighter pink about `#FFB3C7` for problems and warnings, green only for passed checks. Light only.
- **Type:** Anek Latin throughout, using its width axis: slightly condensed for amounts and list details, wider for the headline. Check that `₹` renders in it. Tabular numbers in the list.
- **Wide screens:** list on the left, open deal on the right, first deal open by default. In the deal: brand and next step, the key terms, the marked-up email with notes beside it, then the draft reply.
- **Phones:** one screen at a time. The list first; a tap opens the deal, with a clear way back. The browser's Back button works (`#deal-id` in the address).

**Behaviour:**
- The headline says how many deals need her, for example "Riya, 5 deals need you". The scam line sits right under it: "3 likely scams. Don't click, sign in or pay."
- The list keeps the four sections and their order. Each row shows brand, pay, date and `why`.
- Tapping a finding scrolls to and emphasises its words; tapping highlighted words emphasises the finding. Works with a keyboard. Findings without a quote are visibly separate, under a plain heading such as "Not in the email".
- The draft has "Copy reply", which confirms with "Copied" and explains what to do if copying fails. It says the draft hasn't been sent.
- Scam deals show no draft and say plainly what to do.
- "How it works" is reachable from the list: Gemini reads and quotes, Python checks and decides, Riya sends. It gives the honest scores (first run 13 of 15 categories, 14 of 15 after fixes, on a small test of 15 emails) and links to `https://github.com/shreytiwari09/brand-deal-inbox-assistant`.
- When a deal opens, its highlights draw in like pen strokes, once. Nothing else moves by itself. `prefers-reduced-motion` turns it off.

**Avoid:** a cream background with a serif, near-black with a neon accent, grids of identical rounded cards, small capital-letter labels above headings, middle dots between facts, arrows in button text, coloured left borders, gradients, emoji or characters used as icons, modals.

**Quality floor:** WCAG AA contrast, 44px touch targets, visible focus, no sideways scrolling at 320px, long brand names and addresses wrap, no console errors, first load under about 150 KB of compressed JavaScript and one or two font files.

**Hosting:** `pages.yml` builds `web/` and publishes `web/dist` with GitHub's official Pages actions, on a push to `master` that touches `web/`, or by hand. Least permissions.

**Check:** `npm run build` passes. Take screenshots with local Chrome at 390x844 and 1440x900 for: the list, a normal deal, the three-email Dew Lab deal, a scam, the trick email ("Urgent partnership"), and How it works. Look at them, fix what is wrong, then look again.

## Changed after this plan

The first version only displayed saved results. The page now also:
- starts with choosing the creator, then has an Overview tab (key numbers and the rules every email is checked against) and an Emails tab
- shows the waiting emails first, then assesses them. On the untouched sample it replays saved answers and says so
- lets visitors edit the emails and the creator's details, and assess them live with their own Gemini key

Live runs use the repo's own Python, run in the browser by Pyodide, so there is still no server and no second copy of the rules. The key is kept in memory only. A live run downloads five Python packages from cdn.jsdelivr.net, checked against the hashes in our own copy of the lock file, and calls Google. Until then the page contacts no other site.
