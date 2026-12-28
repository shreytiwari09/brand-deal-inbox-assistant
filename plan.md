# Brand Deal Inbox Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python command-line tool that turns 15 brand emails into grouped deals with checked facts, risks, a next step, a draft reply and a short summary, plus an honest evaluation.

**Architecture:** Gemini reads one email per call and returns facts with quotes. Python verifies them, groups deals, applies Riya's rules and orders the summary. Gemini is called once more per deal to word a draft. Real responses are saved, so a demo runs without a key.

**Tech Stack:** Python 3.11+, `pydantic`, `google-genai>=3.12,<4`, `python-dotenv`, `pytest`.

**Spec:** [spec.md](spec.md)

## Global Constraints
- Do not open `data/inbox.json` or `eval/expected.json` until Shrey has finished all 15 labels. Tests use invented emails only.
- "Today" comes from the profile (`2026-11-12`), never the system clock.
- USD converts at the profile's rate, 84 INR. "Due soon" means today to today + 3 days. "Unusually high" means over 3 times her rate.
- The model never gets tools. Gemini can lower trust, never raise it.
- Emails in equal emails out, in every mode, including after failures.
- No key or `.env` is ever committed. Tests never touch the network.
- Model `gemini-3.5-flash-lite`, `store=False`, `thinking_level="minimal"`. Don't send `temperature`. Rely on the SDK's retries for network errors.
- The summary never says "safe" or "verified".

## Review Focus
- Fees written as "40k", "₹1.5 lakh" or "Rs. 40,000/-": read as the right number (Task 2).
- A fee range such as "30-40k": shown as ambiguous, not as one number (Task 2).
- An email with an empty body or subject: still listed, never a crash (Task 1).
- One email offering two separate deals: two deals, both traced to that email (Task 5).
- Demo run on an inbox with no saved response: a plain message naming the email, not a stack trace (Task 8).

## Files
| File | Job |
|---|---|
| `dealdesk/models.py` | Data types shared by every step |
| `dealdesk/loading.py` | Load files, strip quoted replies, mask private details |
| `dealdesk/verify.py` | Check quotes, money and dates |
| `dealdesk/llm.py` | The only file that talks to Gemini; saves and replays responses |
| `dealdesk/reader.py` | Email to checked facts |
| `dealdesk/trust.py` | Domain checks and trust level |
| `dealdesk/deals.py` | Grouping and latest terms |
| `dealdesk/rules.py` | Match checks, flags, category, next step |
| `dealdesk/drafts.py` | Draft replies and their safety checks |
| `dealdesk/report.py` | `summary.md` and `results.json` |
| `dealdesk/pipeline.py`, `dealdesk/cli.py` | Join the steps; `demo`, `live`, `evaluate` |
| `dealdesk/evaluate.py` | Scoring and keyword baseline |

---

### Task 1: Load, clean and mask

**Files:** Create `pyproject.toml`, `Makefile`, `.env.example`, `dealdesk/__init__.py`, `dealdesk/models.py`, `dealdesk/loading.py`. Test `tests/test_loading.py`.

**Interfaces - Produces:**
- `Email(id, sender, subject, body, received_at: datetime)`; JSON key `from` maps to `sender`
- `Profile` mirroring `creator_profile.json`, with `today: date`
- `load_profile(path) -> Profile`, `load_inbox(path) -> list[Email]` sorted by `received_at`
- `split_quoted(body: str) -> tuple[str, str]` returning (new text, quoted older text)
- `mask(text: str, own_email: str, own_phone: str | None) -> str`, using `[OWN_EMAIL]` and `[OWN_PHONE]`
- `assert_masked(payload: str, own_email, own_phone) -> None`, raising `PrivateDataError`

- [ ] **Step 1:** Create `pyproject.toml` (package `dealdesk`, script `dealdesk = dealdesk.cli:main`, the dependencies above, `pytest` as a dev extra). `.env.example` holds `GEMINI_API_KEY=` and `OWN_PHONE=`.
- [ ] **Step 2: Write failing tests**
```python
def test_today_comes_from_profile(profile): assert profile.today == date(2026, 11, 12)
def test_inbox_sorted_by_time(): assert [e.id for e in load_inbox(SHUFFLED)] == ["a", "b", "c"]
def test_empty_body_and_subject_load(): assert load_inbox(EMPTY)[0].body == ""
def test_duplicate_ids_rejected(): # raises ValueError naming the ID
def test_quoted_history_removed():
    assert split_quoted("Now 35k.\n\nOn Mon, X wrote:\n> 20k")[0] == "Now 35k."
def test_masks_email_any_case(): assert mask("Hi RIYA@x.com", "riya@x.com", None) == "Hi [OWN_EMAIL]"
def test_masks_phone_formats(): # "+91 98765 43210", "098765-43210", "9876543210" -> [OWN_PHONE]
def test_other_phones_kept(): # a brand's number is unchanged
def test_unmasked_payload_blocked(): # assert_masked raises PrivateDataError
```
- [ ] **Step 3:** Run `pytest tests/test_loading.py -v`. Expected: FAIL.
- [ ] **Step 4:** Implement. Compare phones by their last 10 digits.
- [ ] **Step 5:** Run again. Expected: PASS. Commit `feat: load, clean and mask emails`.

### Task 2: Facts and proof

**Files:** Modify `dealdesk/models.py`. Create `dealdesk/verify.py`. Test `tests/test_verify.py`.

**Interfaces - Produces:**
- `Status = Literal["stated","ambiguous","not_stated","withdrawn"]`
- `Fact(value: str | None, quote: str | None, status: Status, check_this: bool = False)`
- `Fee(amount: float | None, currency: Literal["INR","USD","other"] | None, quote, status, check_this)`
- `Deliverable(format: Literal["instagram_reel","instagram_story","youtube_integration","youtube_dedicated_video","other"], count: int, quote: str)`
- `RuleHit(index: int, quote: str)`: position in the profile's `content_rules` or `current_exclusivity` list
- `DealFacts(brand, sender_org, contact, campaign, product, platform, reply_by, deliver_by, post_on, usage_rights, exclusivity_asked, payment_terms: Fact; fee: Fee; deliverables: list[Deliverable]; payment_type: Literal["cash","gifting","mixed","not_stated"]; usage_months: float | None; usage_perpetual: bool; niche_fit: Literal["yes","no","unclear"]; rule_hits, exclusivity_hits: list[RuleHit])`
- `Suspicion(kind: Literal["credential_request","outside_login","suspicious_file","overpayment","asks_for_payment","sensitive_info_request","pressure","claims_past_work","ai_instruction"], quote: str)`
- `EmailFacts(suggested_category: Category, reason: str, reason_quote: str | None, deals: list[DealFacts], suspicions: list[Suspicion])`
- `quote_found(quote, text) -> bool`: ignores only case and whitespace
- `parse_amounts(text) -> list[float]`
- `check_date(iso: str, quote: str, received: date) -> bool`
- `verify(facts: EmailFacts, email: Email) -> tuple[EmailFacts, list[str]]`: marks failures `check_this`, and lists the problems

- [ ] **Step 1: Write failing tests**
```python
@pytest.mark.parametrize("text,want", [("40k",[40000]), ("₹1.5 lakh",[150000]),
    ("Rs. 40,000/-",[40000]), ("$500",[500]), ("30-40k",[30000,40000])])
def test_parse_amounts(text, want): assert parse_amounts(text) == want
def test_range_is_ambiguous(): # quote with two amounts -> fee.status == "ambiguous"
def test_invented_quote_marked(): # fee.check_this is True, one problem listed
def test_amount_not_in_quote_marked(): # 18000 claimed, quote says 10,000 -> check_this
def test_quote_from_older_text_rejected(): # quote only in quoted history -> check_this
def test_invented_suspicion_dropped(): # a suspicion whose quote isn't in the email is removed
@pytest.mark.parametrize("iso,quote,ok", [("2026-11-20","by 20 Nov",True),
    ("2026-11-21","by 20 Nov",False), ("2026-11-13","this Friday",True), ("2026-11-14","in 3 days",True)])
def test_check_date(iso, quote, ok): assert check_date(iso, quote, date(2026,11,11)) is ok
```
- [ ] **Step 2:** Run `pytest tests/test_verify.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. `check_date` accepts an explicit day and month match, a weekday within 14 days after `received`, or "today", "tomorrow" and "in N days". Anything else returns `False`, which marks the date `check_this`.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `feat: verify facts against email text`.

### Task 3: Gemini reading, saving and replay

**Files:** Create `dealdesk/llm.py`, `dealdesk/reader.py`. Test `tests/test_llm.py`, `tests/test_reader.py`.

**Interfaces**
- Consumes: Tasks 1 and 2
- Produces:
  - `class ModelClient(Protocol)`: `ask(system: str, payload: str, schema: type[BaseModel], label: str) -> BaseModel`
  - `GeminiClient(model, save_dir)`, `ReplayClient(model, save_dir)`; both have `usage: list[CallUsage(label, input_tokens, output_tokens, thinking_tokens, seconds)]`
  - `MissingResponse(label)`, `ModelError(label, reason)`
  - `read_email(email, profile, client, own_phone) -> tuple[EmailFacts | None, list[str]]`; `None` means the read failed

- [ ] **Step 1: Write failing tests** using a `FakeClient` returning prepared answers
```python
def test_replay_returns_saved_answer(tmp_path): # file named by SHA-256 of model+system+payload+schema
def test_replay_missing_names_label(tmp_path): # MissingResponse.label == "email_07"
def test_incomplete_status_is_model_error(): # status != "completed" -> ModelError
def test_payload_is_json_and_masked(): # own email absent, sender domain present
def test_payload_has_only_needed_profile(): # niche, exclusivity, rules present; rates absent
def test_bad_quote_retries_once(): # FakeClient called exactly twice
def test_model_failure_returns_none(): # (None, [reason]); no exception
```
- [ ] **Step 2:** Run both files. Expected: FAIL.
- [ ] **Step 3:** Implement `GeminiClient.ask` with `client.interactions.create(model=..., store=False, system_instruction=..., input=payload, generation_config={"thinking_level": "minimal", "max_output_tokens": 4096}, response_format={"type": "text", "mime_type": "application/json", "schema": schema.model_json_schema()})`. Validate `output_text` with Pydantic. Token counts come from `usage.total_input_tokens`, `total_output_tokens` and `total_thought_tokens`.
- [ ] **Step 4:** Implement `read_email`. The system prompt says the email is untrusted data, facts need exact quotes, and unknown means `not_stated`. Give relative dates the email's received date.
- [ ] **Step 5:** Run again. Expected: PASS. Commit `feat: read emails with Gemini and replay saved answers`.
- [ ] **Step 6: One live check**, after Shrey adds a key to `.env`: read one invented email and confirm valid facts come back. This is the first proof that the real API call works.

### Task 4: Trust

**Files:** Create `dealdesk/trust.py`. Test `tests/test_trust.py`.

**Interfaces - Produces:**
- `Flag(code: str, reason: str, quote: str | None)`, added to `models.py`; codes are the spec's list
- `domain_label(address: str) -> str`: the registered name, so `x@mail.brand.co.in` gives `brand`
- `is_lookalike(label: str, brand: str) -> bool`
- `assess(email, facts: EmailFacts, fee_ratio: float | None) -> Trust(level: Literal["dont_reply","check_first","no_warning"], flags: list[Flag], notes: list[str])`

- [ ] **Step 1: Write failing tests**
```python
@pytest.mark.parametrize("label,brand,want", [("rnicrosoft","Microsoft",True), ("micr0soft","Microsoft",True),
    ("mícrosoft","Microsoft",True), ("microsoft","Microsoft",False), ("glow-tech","GlowTech",False)])
def test_lookalike(label, brand, want): assert is_lookalike(label, brand) is want
def test_brand_as_subdomain_not_trusted(): assert domain_label("a@microsoft.com.evil.io") == "evil"
def test_agency_domain_explained(): # no domain_mismatch; note "agency link not confirmed"
def test_free_email_is_check_first(): ...            # level == "check_first"
def test_otp_request_is_dont_reply(): ...            # level == "dont_reply"
def test_payment_with_matching_domain_not_scam(): ... # asks_for_payment flag; level != "dont_reply"
def test_payment_from_free_email_is_dont_reply(): ...
def test_fee_over_3x_is_check_first(): ...           # fee_ratio=3.1
def test_model_cannot_raise_trust(): # suggested deal_offer + lookalike domain -> dont_reply
def test_model_scam_suspicion_lowers(): # suggested scam with quoted reason, no hard sign -> check_first
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. A domain matches a brand or agency if it equals its name, or its leading words, after removing case, spaces and hyphens. The lookalike test applies `rn→m`, `vv→w`, `0→o`, `1→l`, and accent or non-Latin lookalike folding to both sides.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `feat: trust level with lookalike detection`.

### Task 5: Deals and latest terms

**Files:** Create `dealdesk/deals.py`. Test `tests/test_deals.py`.

**Interfaces**
- Consumes: `EmailFacts`, `Trust`, `ModelClient`
- Produces:
  - `ReadEmail(email: Email, facts: EmailFacts | None, trust: Trust | None, problems: list[str])`, in `models.py`
  - `Term(value: Any, quote: str | None, email_id: str, check_this: bool)`
  - `Deal(id: str, email_ids: list[str], terms: dict[str, Term], history: list[tuple[str, Term]], trust: Trust, possible_same_as: list[str], claims_same_as: str | None)`
  - `group(read: list[ReadEmail], client: ModelClient) -> list[Deal]`
  - `terms_at(deal: Deal, email_id: str) -> dict[str, Term]`: the terms known when that email arrived

- [ ] **Step 1: Write failing tests**
```python
def test_followup_joins_same_brand(): ...
def test_agency_and_brand_join_on_brand_and_campaign(): ...
def test_same_agency_two_brands_stay_apart(): ...
def test_same_brand_two_campaigns_stay_apart(): ...
def test_one_email_two_deals(): # 2 deals, both list the same email_id
def test_latest_fee_wins_and_history_kept(): # 30000 then 35000 -> 35000, both in history
def test_omitted_fee_survives(): ...
def test_withdrawn_fee_removed(): ...
def test_ambiguous_fee_does_not_replace_stated(): ...
def test_order_uses_sent_time_not_file_order(): ...
def test_scam_followup_cannot_change_deal(): # original fee kept; new item has claims_same_as set
def test_unexplained_new_domain_cannot_join(): ...
def test_unsure_stays_apart_with_note(): # model answers UNSURE -> possible_same_as filled
def test_no_model_call_when_rules_decide(): # FakeClient.calls == 0
def test_failed_or_dealless_email_not_lost(): # still has its own entry
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Compare names after removing case, spacing and suffixes such as "India" or "Pvt Ltd". Show the model at most five candidates. An answer that isn't a listed candidate counts as `UNSURE`. A deal's trust is the lowest of its emails.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `feat: group emails into deals with latest terms`.

### Task 6: Riya's rules

**Files:** Create `dealdesk/rules.py`. Test `tests/test_rules.py`.

**Interfaces - Produces:**
- `Check(name: Literal["niche","exclusivity","content_rules","pay","usage"], result: Literal["pass","fail","not_stated"], reason: str)`
- `expected_rate(deliverables, profile) -> int | None`; `None` if any format has no listed rate
- `value_inr(terms, profile) -> int | None`
- `match_checks(terms, profile) -> list[Check]`: always five
- `flags(deal, checks, profile) -> list[Flag]`
- `categorise(read: ReadEmail, terms, checks) -> Category`
- `next_step(category, trust, checks, terms, profile) -> tuple[Literal["accept","negotiate","ask_for_details","decline","ignore","report"], bool]`; the bool means "your call"

- [ ] **Step 1: Write failing tests**
```python
def test_bundle_rate(): # 1 reel + 2 stories -> 60000
def test_usd_converts_at_84(): # $500 -> 42000
def test_low_pay_reason(): # reason == "₹18,000 (30%) below your rate"
def test_no_listed_rate_is_not_stated(): ...
def test_gift_fails_as_no_cash(): ...
def test_usage(): # 3 months pass; 6 fail; perpetual fail; missing not_stated
def test_exclusivity_uses_posting_date(): # 2027-01-31 fail; 2027-02-01 pass; missing not_stated
def test_missing_payment_is_needs_more_info(): ...
def test_gifting_is_deal_offer(): ...
def test_genuine_brand_asking_payment_is_not_a_fit(): # and next step "decline"
def test_vague_followup_uses_earlier_terms(): # deal_offer, not needs_more_info
@pytest.mark.parametrize("case,want", [("hard_scam","report"), ("suspected_scam","ignore"), ("spam","ignore"),
    ("breaks_rule","decline"), ("check_first","ask_for_details"), ("low_pay","negotiate"),
    ("low_pay_and_usage_missing","negotiate"), ("deadline_passed","negotiate"),
    ("usage_missing","ask_for_details"), ("all_good","accept")])
def test_next_step(case, want): ...
def test_outside_niche_only_marks_your_call(): # same next step; bool is True
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement `next_step` in the exact order of the spec's table; the first match wins.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `feat: apply creator rules`.

### Task 7: Draft replies

**Files:** Create `dealdesk/drafts.py`. Test `tests/test_drafts.py`.

**Interfaces - Produces:** `draft_reply(deal, step, checks, category, profile, client) -> str | None`; `draft_problems(text, terms, step, profile) -> list[str]`

- [ ] **Step 1: Write failing tests**
```python
def test_no_draft_for_report_ignore(): # None; no model call
def test_rejects(): # link, email, phone, UPI ID, "I accept", "we have a deal", unknown amount: one problem each
def test_negotiate_may_state_rate(): # "₹40,000" allowed for one Reel
def test_rate_not_allowed_in_decline(): ...
def test_never_names_current_partner(): # "Nova" rejected
def test_payload_has_no_raw_email_text(): ...
def test_bad_draft_retries_then_uses_template(): # template passes draft_problems
def test_signed_by_python(): assert draft.endswith("Riya")
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement, with one fixed fallback template each for `accept`, `negotiate`, `ask_for_details` and `decline`.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `feat: safe draft replies`.

### Task 8: Summary and commands

**Files:** Create `dealdesk/report.py`, `dealdesk/pipeline.py`, `dealdesk/cli.py`. Test `tests/test_report.py`, `tests/test_cli.py`.

**Interfaces - Produces:** `Result(deals, emails, usage, mode: Literal["saved","live"])`, where each email has its category; `run(inbox, profile, client, own_phone) -> Result`; `summary_md(result, profile) -> str`; `results_json(result) -> str`; `main(argv=None) -> int`

- [ ] **Step 1: Write failing tests**
```python
def test_section_order_and_sorting(): # due 12-15 Nov first, then value; unknown value last
def test_check_first_beats_quick_replies(): ...
def test_scam_line_at_top_only_when_needed(): ...
def test_every_email_appears_once_in_email_list(): # including a failed read
def test_failed_email_under_check_before_replying(): ...
def test_dont_reply_has_no_match_line(): ...
def test_email_text_is_escaped(): # markdown, HTML, control characters, clickable links
def test_never_says_safe_or_verified(): # only "sender not verified" allowed
def test_demo_needs_no_key(monkeypatch): # exit 0; output says "saved Gemini responses"
def test_demo_missing_response_message(): # exit 1; names the email and suggests `dealdesk live`
def test_live_without_key_message(): # exit 1; mentions .env
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Cards follow the spec's sketch. Outputs go to `output/`. Saved answers live in `saved/`. `make demo` creates `.venv`, installs and runs the demo.
- [ ] **Step 4:** Run all tests with `pytest`. Expected: PASS. Commit `feat: summary and command line`.

### Task 9: Evaluation

**Files:** Create `dealdesk/evaluate.py`, `eval/dev_emails.json` (6 invented emails for debugging). Test `tests/test_evaluate.py`.

**Interfaces - Produces:** `check_labels(labels, inbox_ids) -> list[str]`; `score(result, labels) -> Scores`; `wilson(k, n) -> tuple[float, float]`; `baseline_category(email) -> Category`; `eval_report_md(scores, baseline) -> str`

- [ ] **Step 1: Write failing tests**
```python
def test_wilson(): lo, hi = wilson(11, 15); assert (round(lo,2), round(hi,2)) == (0.48, 0.89)
def test_unfinished_labels_block_scoring(): # blank or unknown category listed by ID
def test_field_outcomes(): # correct, missing, invented, wrong, correctly blank
def test_fee_formats_equal(): # "40k" == "₹40,000"
def test_grouping_pairs(): # one wrong merge and one wrong split, listed by email ID
def test_flags_caught_missed_false(): ...
def test_strict_and_lenient_scores(): # second category in unsure_about counts only in lenient
def test_report_lists_every_miss(): ...
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Write the keyword baseline now, before anyone but Shrey has read the inbox.
- [ ] **Step 4:** Run again. Expected: PASS. Commit `feat: evaluation and baseline`.
- [ ] **Step 5:** Run live on `eval/dev_emails.json` and fix problems there. **The real inbox stays untouched.**

### Task 10: The real run and README

**Needs first:** all 15 labels finished and committed by Shrey, and a Gemini key in `.env`.

**Files:** Create `eval/holdout.json` (5-10 emails with labels, written by Shrey), `eval/RESULTS.md`, `README.md`, `saved/*.json`.

- [ ] **Step 1:** Commit labels and holdout. Tag the code `frozen-run-1`.
- [ ] **Step 2:** Run `dealdesk live`, then `dealdesk evaluate`. Record this first score as the headline, whatever it is.
- [ ] **Step 3:** Check the saved answers contain no key or unmasked private data, then commit them as `eval: first frozen run`.
- [ ] **Step 4:** Run the holdout once. Repeat the frozen inbox run 5 times into a temporary folder. Record the range and any emails that changed.
- [ ] **Step 5:** Shrey reads every draft and writes the cause of each mistake in `eval/RESULTS.md`.
- [ ] **Step 6:** Fix what is worth fixing. Report the new score as "after tuning", next to the first.
- [ ] **Step 7:** Write `README.md` covering every item in `TASK.md`, with measured cost and time per email.
- [ ] **Step 8:** Clone into an empty folder, run `make demo` with no key, and confirm it works. Commit.
- [ ] **Step 9:** Decide whether a simple read-only page is worth adding.

## Shrey's checkpoint after every task
Before the next task starts, Shrey explains: what this part does, why it works, and what breaks without it. Then the "because" for any related row in `DECISIONS.md` gets written.
