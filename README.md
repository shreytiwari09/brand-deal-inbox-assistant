# Brand Deal Inbox Assistant

Reads a creator's brand emails and tells her what each one is, what the deal says, what's risky and what to do next. It drafts replies but never sends anything.

```text
AuralBuds · 1 Reel · $800 (about ₹67,200) · next date 30 Nov
FROM   influence@auralbuds.com
TRUST  No warning signs found (sender not verified)
MATCH  4 of 5 checks passed
       ✗ Wants to use your content forever; you include 3 months
         "perpetual usage rights across all media, including whitelisting on your handle
         for ads"
DO     Negotiate (your call) → draft ready
```

## Run it

You need Python 3.11 or newer.

```bash
git clone https://github.com/shreytiwari09/brand-deal-inbox-assistant.git
cd brand-deal-inbox-assistant
make demo
```

**Or use the web page:** [open the demo](https://shreytiwari09.github.io/brand-deal-inbox-assistant/), choose Riya and press "Assess my emails". Open a deal to see the exact words behind each finding, highlighted in the email.

**Try to break it there.** Add or remove emails, change her rates or rules, then run it live with your own Gemini key. There is no server: this same Python code runs in your browser. The key stays in the tab's memory and is sent only to Google. Don't paste private emails, because Google may use free-tier content to improve its products.

**Or use it in the terminal:**

```bash
make app
```

This is the web page's flow as a menu. Look at Riya's overview, assess the emails, and open a deal to see the marked words and the draft. You can add or remove emails and change her rates or rules. The untouched sample replays the saved answers with no key. After any change it needs a live run, with the key from `.env` or one you type, which isn't shown or saved. Your changes are kept in `output/app/`, never in `data/`.

`make demo` needs no API key. It replays real Gemini answers saved in `saved/`, and the summary says so. The web page replays the same answers until you run it live. If your default Python is older, use `make demo PYTHON=python3.12`.

To call Gemini yourself:

```bash
cp .env.example .env    # then add your GEMINI_API_KEY
make live
```

`make live` keeps its answers in `output/live/`, so it can't damage the demo.

**Try your own emails.** Put them in a file such as `my_inbox.json`:

```json
[{"id": "1", "received_at": "2026-11-12T10:00:00+05:30", "from": "Asha <asha@brand.example>",
  "subject": "Reel for our launch", "body": "Hi Riya, we'd like 1 reel for Rs 35,000 by 28 November."}]
```

```bash
.venv/bin/dealdesk live --inbox my_inbox.json
```

Dates are checked against "today" in `data/creator_profile.json`, which is 12 November 2026.

**Are the demo results hardcoded?** No. Each file in `saved/` holds one Gemini answer and what it cost, stored under a fingerprint of the exact request. Everything after that, from checking quotes to choosing the next step, runs again each time. Change one word of an email in `data/inbox.json` and `make demo` stops, because no saved answer matches it.

| Output file | What's in it |
|---|---|
| `output/summary.md` | The summary for the creator. Start here |
| `output/drafts.md` | Draft replies, all marked "DRAFT, NOT SENT" |
| `output/results.json` | Every fact, quote, flag and decision |

`make test` runs the tests. `.venv/bin/dealdesk evaluate` scores the saved answers against my labels.

## Design: Gemini reads, Python decides

| Step | Who | What happens |
|---|---|---|
| 1. Clean | Python | Separates old quoted replies and hides the creator's own email, plus her phone number if `OWN_PHONE` is set |
| 2. Read | Gemini, one call per email, and a second if a check fails | Pulls out facts, each with an exact quote |
| 3. Check | Python | Confirms each quote is in the email, and that amounts and dates match their quotes |
| 4. Group | Python; Gemini only for unclear matches | Joins emails about one deal and keeps the latest terms |
| 5. Decide | Python | Trust level, five checks against her profile, flags and next step |
| 6. Draft | Gemini, one call per reply, and a second if a check fails | Words a reply from points Python chose. It never sees the original email |

**Why this split.** Emails are messy, and one of the 15 is in Hindi written in English letters, so a model reads them. Rates, dates and exclusivity have one right answer, so code checks them. Code can also be tested, and each decision can be traced to a rule.

I considered two other designs. One big prompt for the whole inbox is quicker to build, but its mistakes are hard to trace. An agent with tools is more flexible, but less predictable and riskier with untrusted email.

**When Gemini is busy or down.** The tool waits and retries for about a minute, then switches to an older, cheaper model, `gemini-3.1-flash-lite`, for the rest of that run. If that fails too, the email is shown as "I couldn't read this", so nothing is lost.

**Safety**
- Gemini has no tools. It can't send, open, pay or change anything.
- It can lower an email's trust level but never raise it.
- Lookalike addresses, such as `rnicrosoft` for Microsoft, are caught in code.
- An email with a serious scam sign, a free address or an unexplained domain can't change another sender's deal. An agency that names itself and writes from a matching domain can, but the deal then shows "Check first" and a warning to ask the brand.
- Drafts are rejected if they contain links, unknown amounts or contact details. A check for wording that commits her to a deal catches common phrases, not all of them, so she should read each draft before sending it.

**Where the code is**

| File | Job |
|---|---|
| `loading.py`, `reader.py`, `llm.py` | Clean, read, and call Gemini |
| `verify.py` | Check facts against the email |
| `deals.py` | Group emails and track terms |
| `trust.py`, `rules.py` | Decide |
| `drafts.py`, `report.py`, `web.py` | Write replies, the summary and the web page's data |
| `pipeline.py` | Runs the steps in order |
| `evaluate.py` | Scoring |
| `terminal.py` | The interactive terminal app, progress and colour |
| `browser.py` | Lets the same pipeline run inside a web page |
| `web/` | The web page, in React. It shows what Python decided, and runs the Python with Pyodide for live runs |

The full design is in [spec.md](spec.md).

## Evaluation

I labelled all 15 emails by hand, then locked the code before the first real run.

| | First run (main result) | After fixes |
|---|---|---|
| Category | **13/15** | 14/15 |
| Category, simple keyword rules | 9/15 | 9/15 |
| Next step, per deal | 7/13 | 8/13 |
| Emails grouped into deals | All correct | All correct |
| Facts invented | 0 | 0 |

The "after fixes" column is less independent, because I fixed the tool using its mistakes on these same emails.

**On 7 extra emails meant to trick it,** the first run got 7/7 categories and 6/6 next steps. I ran them again after the fixes, while Gemini was overloaded, so the backup model answered nearly all the calls. The scores were the same, but it got more small details wrong.

**How the labels were checked.** Before the first run, a second AI model labelled the emails without seeing my answers. Eight of my answers broke the labelling guide, which uses the category and next-step rules in `spec.md`. They were corrected, including four categories. Against my uncorrected labels, the first run would have scored 9/15.

**What it gets wrong**
- **Next steps are the weakest part.** After the fixes, all five misses are places where the tool's rule differs from my own judgment. For example, it declines Pixelon, but I'd ask to post after the exclusivity ends.
- **It misses some details,** mostly in scam emails.
- **It adds extra "missing details" flags,** even on deals she would decline, though the summary hides them there.
- **Results vary a little.** Repeating the first version five times gave 13 or 14 each time.

15 emails is a small test: 13/15 means the true accuracy could be anywhere from about 62% to 96%. The main mistakes and their causes are in [eval/RESULTS.md](eval/RESULTS.md), and `.venv/bin/dealdesk evaluate` lists every one.

## Cost and time

Measured on the 15 emails with `gemini-3.5-flash-lite`, at Google's prices on 28 December 2026:

| | Per email | 1,000 emails a day |
|---|---|---|
| Cost, including drafts | about $0.002 | about $2 a day |
| Gemini calls | about 1.6 | about 1,600 a day |

**Time.** In the saved run, half of the 24 calls took under 6 seconds. The other half were slower, up to 136 seconds, because Gemini was limiting requests or overloaded and the tool waited and retried. The full inbox took between 2 and 6 minutes across my runs.

**At 1,000 emails a day,** cost isn't the problem. These are:
- **Rate limits and outages.** My key slowed down after about 15 calls in a minute. At that speed, a day's emails would take nearly 2 hours. It would need a paid key with higher limits, and a queue that spreads out the work.
- **Privacy.** Google may use free-tier content to improve its products. Real creators' emails need the paid tier.
- **Storage.** The tool rereads the whole inbox each run. It would need a database, so it reads only new emails and updates only the deals they affect.
- **Quality checks.** At this size, a 5% error rate means 50 wrong emails a day. I'd check a sample by hand each week and track which drafts creators edit.

## With another week

1. **Better answers for conflicts.** Pixelon pays well but clashes with an exclusivity that ends on 31 January. I'd have the tool suggest posting after that date instead of declining.
2. **More test emails**, labelled by real creators. 15 is too few to trust a percentage.
3. **Gmail connection**, read-only at first.
4. **Past-deal history**, so a known brand gets more context. It would never switch off a warning.
5. **Attachments.** FitNest sent its brief as an attachment, which the tool can't read.
6. **A proper test of the backup model,** scored on the main 15 emails too.
7. **Many creators, not one.** Logins, and a Postgres database for each creator's emails, deals and rules. I left this out because the task has one creator and 15 emails, and her details are short enough to send with every email. Vector search would only earn its place once there are years of past deals to look through.

## How I used AI coding tools

I built this with Claude Code, following a plan, design, build and test process.

- **Claude wrote** the code, the tests, most of the documents and this README. It also ran the evaluation.
- **I labelled** the 15 emails by hand, before the tool saw them.
- **My ideas that shaped the product:**
  - Judge an email the way a person would: who is writing, and is there a reason to trust them? Then show Riya the key point, without the greetings and filler.
  - Catch lookalike names such as "RNICROSOFT" for Microsoft.
  - Put urgent and valuable deals first, but keep a well-paid offer lower if it looks like a scam.
  - Hide her private details from the AI, and treat emails only as text, so they can't make it do anything.
  - Have a second model check my labels, so my own slips wouldn't distort the score.
  - Fall back to another Gemini model when the main one is overloaded.
  - Build a web page for people who don't use a terminal. Start from the creator and her rules, then assess the inbox, and let visitors change the emails and rules and use their own key.
- **I decided** between options Claude laid out:
  - Gemini reads and Python decides, which Claude recommended.
  - "4 of 5 checks passed" with reasons. I first wanted a score, and changed my mind.
  - Low offers and free products are Riya's call, and unsure emails are shown with a warning.
  - Drafts are always in English and can state her usual rate.
- **A separate Claude agent reviewed the code** before the first real run. It found serious bugs, such as misreading "Rs.40,000".
- **Claude agents also built the web page.** Before submitting, I had another agent, which hadn't seen the earlier discussion, judge the project against the task. It found a bug where a failed live run wiped the demo's saved answers.
- **A second Claude model checked my labels** by labelling the emails without seeing mine. Every change is listed in [eval/LABEL_REVIEW.md](eval/LABEL_REVIEW.md).
