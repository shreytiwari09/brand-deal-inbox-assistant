# Evaluation results

All scores use the corrected labels in `expected.json`. How they were checked is in [LABEL_REVIEW.md](LABEL_REVIEW.md).

## The 15 emails

| | First run (main result) | After fixes |
|---|---|---|
| Category | **13/15** | 14/15 |
| Category, simple keyword rules | 9/15 | 9/15 |
| Next step, per deal | 7/13 | 8/13 |
| Emails grouped into deals | All correct | All correct |
| Facts found, out of 68 | 53 | 58 |
| Facts invented | 0 | 0 |
| Flags caught / missed / false | 17 / 4 / 4 | 18 / 3 / 7 |

**The first run is the main result** because the code was locked before the tool saw these emails. Later fixes were made after reading its mistakes on these same emails, so the second column is less independent. Details of the first run are in [first_run/](first_run).

With only 15 emails, 13/15 means the true accuracy could be anywhere from about 62% to 96%.

## The 7 extra test emails

These are meant to trick the tool.

| | First run | After fixes, mostly the backup model |
|---|---|---|
| Category | 7/7 | 7/7 |
| Category, simple keyword rules | 5/7 | 5/7 |
| Next step, per deal | 6/6 | 6/6 |
| Flags caught / missed / false | 4 / 0 / 0 | 4 / 0 / 1 |
| Usage rights correct, out of 7 | 6 | 4 |

Google's main model was overloaded during the second run, so `gemini-3.1-flash-lite` answered nearly all the calls. It kept the categories right but missed how long the brand would use the content in two more emails. That is why it is only the backup.

## The main things it still gets wrong

This is after the fixes. `.venv/bin/dealdesk evaluate` lists every mistake.

| Email | What happened | Why |
|---|---|---|
| E-11 Brightside | Called `deal_offer`; I said `needs_more_info` | Brand, work and pay are all stated. I wanted the agency confirmed first. The tool agrees on that next step, but uses a warning for it, not the category |
| E-04 Pixelon | Says decline; I'd negotiate | The rule is to decline anything that clashes with an exclusivity. It doesn't suggest posting after the deal ends |
| E-06 Chai & Co | Says ask for details; I'd negotiate | It wants a company email address first, because the sender writes from Gmail. Its draft now raises the low pay too |
| E-12 SnapMeal | Says negotiate; I'd ask for details | The tool negotiates when a deadline has passed. Its draft does ask for the new date |
| E-03 Glowstar | Says report; I'd ignore | It treats a joining fee from a doubtful sender as clear proof of a scam |
| E-07 QuickCash | Says not to reply until she has checked the sender (scored as `ignore`); I'd report | Trying to instruct an AI is suspicious, but the tool doesn't count it as proof |
| E-07 QuickCash | Leaves out the brand and the ₹5,00,000 fee | They appear only in the address and the trick instruction, so it doesn't treat them as an offer |
| E-14 fake YouTube | No lookalike flag | The check catches swapped letters, not real names inside a longer address. It is still marked "Don't reply" |
| Several | Extra `missing_details` flags | It flags usage rights as missing even on deals she would decline. The flag counts in the score, but the summary no longer shows it on those deals |

## How stable it is

I ran the first version five more times. The category score was 13 or 14 each time, and the grouping never changed. I didn't keep those runs in the repo. Two things did change between runs:
- E-07 moved between `spam` and `scam_or_phishing`.
- The Dew Lab next step moved between `negotiate` and `ask_for_details`.

In one of those runs, Gemini refused a call because of its rate limit. That email was shown as unread, not dropped.

## What I fixed after the first run

- Three drafts greeted the brand as "Hi Riya".
- The trick email counted as spam, which hid its warning.
- Posting windows such as "15 to 25 November" were missed.
- FitNest's name and Brightside's request for GST details were missed.

I then ran the fixed version three times, making small changes in between. The scores were 14, 12 and 14. The 12 came from one failed Gemini call that split the Dew Lab deal. The tool now waits and retries temporary failures. The table shows the last run. After it, I added a backup model for when the main one keeps failing, a warning for agencies that change a deal, and a code check for emails that instruct an AI. I also made the summary clearer and improved some drafts. The scores stayed the same. Five drafts were generated again. Every saved answer for the 15 emails came from the main model.
