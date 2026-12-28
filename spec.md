# Design: Brand Deal Inbox Assistant

Status: approved by Shrey on 2026-12-28. Items marked **[proposed]** were suggested by Claude and accepted with the design.

## Why
Riya is busy and not technical. She loses good deals in a messy inbox and can miss bad terms. This tool cuts each deal down to what matters, checks it against her own rules, and recommends a next step. She always decides.

**Goals:** the six outputs in `TASK.md`, an honest evaluation, and a summary she understands on first read.
**Not now:** Gmail, sending email, chatbot, past-deal scoring, live hosting. A simple read-only page is considered only after the command-line tool is evaluated.
**Failure even if it runs:** a real deal is hidden, a scam looks safe, a fee is invented, or a warning has no reason.

## Approaches considered
| Approach | Trade-off |
|---|---|
| **A. Gemini reads, Python decides (chosen)** | Testable and explainable; more code |
| B. One big call for the whole inbox | Quick; rules hidden in a prompt, mistakes hard to trace |
| C. Agent with tools | Flexible; unpredictable and riskier with untrusted email |

A follows the brief: AI where it helps, plain code where it must be right.

## How it works
1. **Load and clean (Python).** Read both JSON files. Separate quoted older text in replies. Mask Riya's own email, and her phone number if one is set in local config. Stop the call if a raw value remains.
2. **Read (Gemini, one call per email).** No tools. The email is sent as JSON and described as untrusted data. Only the profile parts needed for judging meaning are included: niche, exclusivity and content rules. Returns a suggested category, facts with exact quotes, suspicious requests, and meaning judgements such as "is this a fantasy-sports app?".
3. **Check (Python).** Each quote must appear in that email, and amounts must appear in their quote. Retry once, then mark the field "check this".
4. **Group (Python first).** See below.
5. **Decide (Python).** Final category, trust level, match checks, flags, next step and order.
6. **Draft (Gemini, one call per deal that needs a reply).** It gets the decision and checked facts, not the raw email.
7. **Write results (Python).** `summary.md` for Riya and `results.json` with everything.

If a call fails, that email appears under "Check before replying". Emails in must always equal emails out.

## Facts per email
Advertiser brand, sender's organisation, contact, campaign or product, product category, platform, deliverables with counts, fee, currency, payment type, deadlines (reply, delivery, posting), usage rights, exclusivity asked for, payment terms, and claims of past work.

Each fact has a value, a quote and a status: `stated`, `ambiguous`, `not_stated` or `withdrawn`. An email can contain more than one deal. **[proposed]**

## Grouping and latest terms
- **Link:** same brand and same campaign, or same brand where only one deal is known and nothing conflicts.
- **Keep apart:** different brands, or different named campaigns. A shared agency domain is never enough to link.
- **Unclear:** Gemini chooses from up to five candidates, `NEW` or `UNSURE`. If unsure, keep them apart and show "possibly the same as...". **[proposed]**
- **Terms:** replay stated facts in `received_at` order; the latest wins. Leaving out a fee doesn't erase it. Only an explicit withdrawal does. Keep the history.
- **Protect real deals:** an email with a hard scam sign, or from a new domain that isn't explained, never joins or changes an existing deal. It is shown separately as "claims to be about the same deal". **[proposed]**
- After each new email, re-check the whole deal for risks.

## Category for each email
Gemini suggests; Python overrides on hard evidence. Vague follow-ups are judged with earlier emails in the same deal.

| Category | Rule |
|---|---|
| `scam_or_phishing` | A hard scam sign (below), or Gemini suspects a scam and gives a quoted reason |
| `not_a_fit` | Real, but breaks a content rule or active exclusivity, or a genuine brand asks Riya to pay |
| `needs_more_info` | Possibly real, but who, what or payment is missing |
| `deal_offer` | Who, what and payment are known, including free products |
| `spam` | Bulk or irrelevant mail with no offer for Riya |

If Gemini suspects a scam but there is no hard sign, trust is "Check first", not "Don't reply". The email stays visible with the reason and gets no draft.

## Trust level
Gemini can lower trust but never raise it. Python sets the level.

| Level | When |
|---|---|
| **Don't reply** | Any hard sign: asks for an OTP or password; asks to sign in on an outside site; asks her to open a program or locked archive; asks her to return an overpayment; a lookalike domain; or asks for payment while the sender's identity is doubtful |
| **Check first** | Any soft sign: free email address, unexplained domain mismatch, unusually high fee, pressure, early request for PAN or bank details, unconfirmed claim of past work, or text that tries to instruct the AI |
| **No warning signs found** | None of the above. Always adds "sender not verified". Never says "safe" |

**When is a sender's identity doubtful? [proposed]** When they use a free email address, a lookalike domain, or a domain that matches neither the brand nor an agency they name. A named agency writing from its own matching domain counts as explained, but the summary says "agency link not confirmed".

**Lookalike check:** normalise swaps such as `rn`/`m`, `0`/`o`, `1`/`l` and non-Latin letters, then compare the sender's domain with the brand named in the email. Matching only after normalising is a hard sign. It can't prove a normal-looking domain is genuine.

## Match: checks passed
Shown as, for example, "3 of 5 checks passed, 1 not stated". Python computes the result. Niche and content rules depend on Gemini reading the product correctly.

1. Fits her niche.
2. No clash with current exclusivity. The posting date decides: smartphone content on or before 2027-01-31 clashes, later content doesn't, and no date means "not stated".
3. Follows her content rules.
4. Pay meets her rate. USD converts at 84. Free products fail as "no cash".
5. Ad usage is within 3 months.

Each check is pass, fail or not stated. "Don't reply" deals show no match result.

## Next step
First match wins; the other concerns still appear as flags.

| Situation | Next step |
|---|---|
| Hard scam sign | `report` |
| Suspected scam without a hard sign | `ignore` until she has checked the sender herself; no draft |
| Spam | `ignore` |
| Breaks a content rule or exclusivity, or she must pay | `decline` |
| Who, what or payment is missing, or trust is "Check first" | `ask_for_details` |
| Low pay, free products, long usage, or an impossible deadline | `negotiate`, marked "your call"; the draft also asks for anything missing |
| Usage rights, posting date or deadline not stated | `ask_for_details` |
| Everything known and within her rules | `accept` |

Being outside her niche never changes the next step. It fails that match check and is marked "your call", because her profile has no rule against it. **[proposed]**

Every date check uses `today` from the profile (2026-11-12), never the computer's clock. Relative dates such as "next Friday" count from the email's own date. An impossible deadline is one already passed. **[proposed]**

## Flags
`below_rate`, `no_cash`, `exclusivity_conflict`, `content_rule`, `usage_rights`, `deadline_impossible`, `asks_for_payment`, `credential_request`, `suspicious_file`, `lookalike_domain`, `domain_mismatch`, `free_email_sender`, `pressure`, `sensitive_info_request`, `unverified_history`, `ai_instruction`, `missing_details`. Each has a plain-language reason, with a quote where one exists.

## Drafts
English, short, no greeting filler. Labelled "DRAFT, NOT SENT". Python adds Riya's name. Code rejects drafts containing links, payment details, private information, facts from outside the deal, or a commitment. A decline because of Nova Phones says "an existing commitment" and never names the brand. **[proposed]**

A negotiation draft may state her normal rate for the exact deliverables asked for. It is the only profile fact a draft may include. Even an `accept` draft shows interest and asks for written terms.

## Summary for Riya
One line at the top if there is a likely scam, then a "Today" list of at most five deals to act on. Then:
1. **Needs attention:** next step is `accept`, `negotiate` or `ask_for_details`, with no warning signs. Deals whose nearest stated deadline is from today to 3 days ahead (12-15 November) come first, then the rest by value in INR. Unknown values come last.
2. **Check before replying:** trust is "Check first", or a call failed. This wins over sections 1 and 3.
3. **Quick replies:** next step is `decline`.
4. **No action needed:** spam, and scams marked "Don't reply".

```text
GlowTech · 1 Reel · ₹30,000 · reply by 14 Nov       (invented example)
TRUST  No warning signs found (sender not verified)
MATCH  3 of 5 checks passed
       ✗ ₹10,000 below your Reel rate
       ✗ Wants 6 months of ad use; you include 3
         "usage rights for 6 months across paid media"
DO     Negotiate (your call) → draft ready
```
Email text is escaped before display, and links are never clickable.

## Running it
- **Demo:** replays saved real Gemini responses, clearly labelled as saved. No key needed.
- **Live:** calls Gemini with a key from `.env`.
- **Evaluate:** scores results against the labels.
- **Also delivered:** `.env.example`, and a README covering every item listed in `TASK.md`.

Model: start with `gemini-3.5-flash-lite` through `google-genai`, with storage turned off. The provider sits behind one function so it can be swapped. Log tokens and time for each call.

## Evaluation
1. Shrey labels all 15 emails before the first real run. If two categories are acceptable, the second is recorded beforehand in `unsure_about`. The headline score uses the main label only; a second score accepts either.
   Scored fields: category, deal group, brand, platform, deliverables, fee, currency, payment type, deadline, usage rights, flags and next step. Next step is labelled for the deal's latest state.
2. Debug on self-written emails, not the 15.
3. Freeze the code and prompt, run once, and report that score as the headline. Later scores are labelled "after tuning".
4. Report separately: category, fields (correct, missing, invented, wrong), wrong merges and splits, flags, and next step. List every mistake with its cause.
5. Add 5-10 self-written test emails, reported separately, covering trick instructions, lookalike domains, withdrawn fees and two deals from one brand. **[proposed]**
6. Compare with a simple keyword baseline. Read every draft by hand. Repeat the frozen run 5 times to check stability. **[proposed]**

## What we'd build next
- Gmail through MCP or the Gmail API. Reading and sending get separate permissions, and Riya approves every send.
- Past-deal history that adds trust by exact domain, but never switches off a warning.
- A chatbot that answers questions about the results.
- At 1,000 emails a day: a queue, a few workers, a status for each email, and no double processing. Early estimate: $3-6 a day, to be replaced with measured numbers.

## Left to the builder
File layout, test framework, prompt wording, exact schema names, pressure phrases, and what counts as an "unusually high" fee (start at 3 times her rate).

## Changes made while building

Found by testing on invented emails and by a code review, before the real run.

- **Warnings are never dropped.** If a warning's quote can't be found in the email, the warning stays and says "please check". Facts without proof are still marked or removed.
- **Newer terms:** the latest proven value wins, even if it is vaguer. If a newer value can't be proven, the older one stays and the card says a newer email may change it.
- **The whole deal is judged,** so a polite follow-up can't hide an earlier warning.
- **Lookalike check:** it also compares the sender's domain with words in the email, in case Gemini reports no brand. Ordinary additions such as "india" or "media" don't count as a mismatch.
- **Similar brand names** (such as "Zed" and "Zed Lifestyle") are sent to Gemini to compare, not merged automatically.
- **Extra flags:** `suspected_scam` and `fee_unusually_high` are shown to Riya but not scored.
- **Draft replies** are saved in a separate file, `drafts.md`.

## Changes made after the first real run

- **Contact names:** "Hi Riya" is never read as the sender's name, so drafts no longer greet the brand as Riya.
- **Trick emails without an offer:** if an email only tries to instruct an AI, it is marked as a suspected scam and shown under "Check before replying" with its warning. It used to count as spam, which hid the warning.
- **Posting windows:** for "15 to 25 November", the summary shows the first day until it has passed, then the last. When checking exclusivity, the first day counts, so part of a window can't fall inside the Nova Phones deal.
- **Vague emails:** a message that names only the brand still gets a deal entry, so the brand isn't lost.
- **Early requests for GST details, a home address or a personal phone number** now count as a warning sign.
- **Agencies:** drafts ask for the brand to confirm that the agency is handling the campaign.
- **Missing brand:** if the only company named is the sender's own, and it isn't an agency, it is used as the brand.
- **Failed calls:** temporary failures are retried for about a minute. If the main model still fails, `gemini-3.1-flash-lite` is used instead. The model behind each answer is saved with it.
- **Clearer summary:** each card shows the sender's real address, any change in pay, the rupee value of dollar pay, and a note if the email mentions an attachment. The line at the top counts suspected scams as well as clear ones.
- **Agency changing a deal:** if an agency on a different domain changes the pay, work, dates or usage terms clearly stated in the brand's own emails, the deal is "check first" (`agency_changed_terms`, shown but not scored). Pay is compared as a total, and the warning clears for a term the brand then restates.
- **Instructions aimed at an AI:** a few clear patterns in the subject and body back up Gemini. If it reports none and one matches, the same warning is added, quoting the sentence.
- **Fuller drafts:** a request for details also raises pay below her rate, unless a newer pay or work is still unproven (negotiations too). If the sender says a brief is attached and the work or pay is missing, the draft asks for it in the email.
- **Agency asking for private details:** the deal notes "Check with the brand before you send any private details".
