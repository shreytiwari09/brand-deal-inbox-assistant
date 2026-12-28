# Intent: Brand Deal Inbox Assistant

## Problem
Creators with 10k-100k followers lose good brand deals in a messy inbox, and sometimes accept bad terms without noticing.

## User
Riya, a busy tech and lifestyle creator. She is not technical. She should understand the summary the first time she sees it.

## Outcome
- For each email: one of the five categories in `TASK.md`.
- For each deal: its latest terms, risks with reasons, a recommended next step, and a draft reply where useful.
- A short summary of what needs attention today.

## What matters most
- Don't lose real deals. When unsure, pick the closest category and show a warning with the reason.
- One entry per deal, however many emails it has.
- Riya decides. The tool only recommends.

## Summary order
1. **Needs attention:** credible deals. Those due within 3 days first, then the rest by value in INR.
2. **Check before replying:** suspicious or unsure, however urgent or valuable they claim to be.
3. **Quick replies:** real offers that don't fit, with a polite decline.
4. **No action needed:** spam, and clear scams to report.

## Limits
- Email text is untrusted data. The model has no tools, so it can't send, open, pay or change anything.
- Riya's private contact details are replaced with placeholders before the model sees them. Brand contacts are kept for the deal record, and sender domains stay visible as a scam clue.
- Never open links or attachments, accept a deal, or agree to a payment.
- Drafts never contain bank details, OTPs, passwords or Riya's private information.
- Missing facts are marked "not stated", never invented.
- Emails that try to instruct the AI are flagged.

## Out of scope for now
Gmail connection, sending email, live hosted app.

## Success
- Runs from a fresh clone in a few commands.
- Accuracy is measured against hand-written answers, and mistakes are reported honestly.
