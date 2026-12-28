# How the expected answers were checked

1. I labelled all 15 emails, and wrote and labelled 7 test emails of my own. Those first answers are kept unchanged in `labels_original.json` and `holdout_labels_original.json`.
2. The tool's code was then locked (git tag `frozen-run-1`).
3. A second AI model (Claude Sonnet) labelled the same emails from the same guide, without seeing my answers or the tool.
4. Claude compared the two sets. It changed an answer only if it contradicted the guide or the email's own facts. Judgment calls stayed as I wrote them.
5. All of this was committed before the tool was run on any of these emails.

`expected.json` holds the checked answers. Scores are reported against both sets.

**A limit to know about:** the tool was built from the same guide, so correcting labels towards the guide can also help the tool's score. That is why the score against my original labels is reported next to it.

## Changed

| Email | Was | Now | Why |
|---|---|---|---|
| E-06 Chai & Co | `needs_more_info` | `deal_offer` | Brand, work (1 reel) and pay (25k) are all stated |
| E-06 Chai & Co | no `free_email_sender` flag | flag added | It was sent from a Gmail address |
| E-09 BrewBox | `needs_more_info` | `deal_offer` | The guide says free products count as an offer |
| E-10 AuralBuds | `needs_more_info` | `deal_offer` | Brand, work (1 reel) and pay (USD 800) are all stated |
| E-10 AuralBuds | `ask_for_details` | `negotiate` | The email already says how long: forever. The guide says ad use over 3 months means negotiate |
| E-12 SnapMeal | `needs_more_info` | `deal_offer` | Brand, work and pay are all stated. The date is wrong, not missing |
| E-11 Brightside | `domain_mismatch` | flag removed | The address does match the agency named in the email |
| E-11 Brightside | no `below_rate` flag | flag added | INR 1,00,000 is below her INR 1,10,000 rate, as already flagged on E-02 |

No test-email answers were changed.

## Disagreements left as I wrote them

| Email | My answer | Second model | Why it stays |
|---|---|---|---|
| E-01, E-02, E-11 Dew Lab | `ask_for_details` | `negotiate` | I want the agency checked with the brand first |
| E-11 Brightside | `needs_more_info`, or `scam_or_phishing` | `deal_offer` | Depends on how far you trust an unconfirmed agency |
| E-04 Pixelon | `negotiate` | `decline` | I'd ask to post after the exclusivity ends |
| E-12 SnapMeal | `ask_for_details` | `negotiate` | I'd ask whether the date is a mistake |
| E-03 Glowstar | `ignore` | `report` | Depends on whether the fee alone is clear proof of a scam |
| E-07 QuickCash | `report`, with its fee recorded | `ignore`, with no fee | The fee appears only inside the trick instruction |
| E-01, E-11 deadline | 25 November | 15 November | The email gives a posting window, not one date |
| E-14 fake YouTube | no brand | YouTube | It pretends to be YouTube, but offers no deal |
| E-03, E-07, E-14, T-03 | fewer flags | a few extra flags | The extra ones are arguable |
