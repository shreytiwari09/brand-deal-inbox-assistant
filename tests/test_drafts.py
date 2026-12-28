import json

import pytest

from dealdesk.drafts import DraftText, draft_problems, draft_reply
from dealdesk.llm import MissingResponse, ModelError
from dealdesk.loading import load_profile
from dealdesk.models import Deal, Flag, RuleHit, Term, Trust, Usage
from dealdesk.rules import match_checks, next_step
from dealdesk.trust import ATTACHMENT_NOTE
from tests.helpers import FakeClient, fee, stated
from tests.test_rules import terms, work

PROFILE = load_profile("data/creator_profile.json")
GOOD = DraftText(text="Thanks for the offer. Could we talk about the details?")


def write(client, category="deal_offer", trust=Trust(), **changes):
    t = terms(contact="Asha Rao", **changes)
    must_pay = any(f.code == "asks_for_payment" for f in trust.flags)
    checks = match_checks(t, PROFILE, must_pay)
    step, _ = next_step(category, trust, checks, t, PROFILE)
    deal = Deal(id="deal-1", email_ids=["1"], terms=t, trust=trust)
    return draft_reply(deal, step, checks, category, PROFILE, client)


@pytest.mark.parametrize("category,trust", [
    ("scam_or_phishing", Trust(level="dont_reply")), ("scam_or_phishing", Trust(level="check_first")), ("spam", Trust()),
])
def test_no_draft_for_report_or_ignore(category, trust):
    client = FakeClient()
    assert write(client, category, trust) is None
    assert client.calls == []


def test_greeting_and_name_added_by_python():
    draft = write(FakeClient(GOOD))
    assert draft.startswith("Hi Asha,\n") and draft.endswith("Riya")


@pytest.mark.parametrize("name", ["http://evil.io", "Asha <b>", "A" * 60, None])
def test_odd_contact_name_not_used(name):
    t = terms(contact=name)
    deal = Deal(id="d", email_ids=["1"], terms=t)
    assert draft_reply(deal, "accept", match_checks(t, PROFILE), "deal_offer", PROFILE, FakeClient(GOOD)).startswith("Hi,\n")


@pytest.mark.parametrize("text", [
    "See https://evil.io", "See evil.io/pay", "Mail me at a@b.com", "Call +91 98765 43210", "Pay to riya@okaxis",
    "I accept your offer.", "Sounds good, we have a deal!", "I agree to these terms.", "Consider it confirmed.",
    "My fee is ₹75,000.", "I charge 75k for this.", "I already work with Nova Phones.", "", "word " * 200,
    "Thanks!\nBest,\nRiya",
])
def test_unsafe_drafts_rejected(text):
    assert len(draft_problems(text, terms(), "negotiate", PROFILE)) >= 1


@pytest.mark.parametrize("text", [
    "The offer of ₹40,000 for 1 Reel works well for my schedule on 25 November 2026.",
    "Could you share the 2 dates and the 6 months of usage in writing?",
])
def test_normal_drafts_allowed(text):
    assert draft_problems(text, terms(), "accept", PROFILE) == []


def test_only_negotiate_may_state_rate():
    low = terms(fee=fee(20000))
    text = "My usual rate is ₹40,000 for this."
    assert draft_problems(text, low, "negotiate", PROFILE) == []
    assert draft_problems(text, low, "decline", PROFILE)


def test_current_partner_may_be_named_to_itself():
    assert draft_problems("Glad to hear from Nova Phones.", terms(brand="Nova Phones"), "accept", PROFILE) == []


def test_payload_has_no_quotes_and_no_partner():
    client = FakeClient(GOOD)
    t = {"exclusivity_hits": [RuleHit(index=0, quote="SECRET QUOTE")]}
    write(client, "not_a_fit", **t)
    payload = client.calls[0][1]
    assert "quote" not in payload.lower() and "Nova" not in payload
    assert "existing commitment" in payload


def test_rate_sent_only_when_negotiating_pay():
    client = FakeClient(GOOD)
    write(client, fee=fee(20000))
    assert "₹40,000" in client.calls[0][1]
    client = FakeClient(GOOD)
    write(client)
    assert "₹40,000" not in json.loads(client.calls[0][1]).get("points_to_make", [])


def test_bad_draft_retries_then_uses_template():
    bad = DraftText(text="I accept! See https://evil.io")
    client = FakeClient(bad, bad)
    draft = write(client, fee=fee(20000))
    assert len(client.calls) == 2
    assert "evil" not in draft and "₹40,000" in draft


def test_model_failure_uses_template():
    assert "in writing" in write(FakeClient(ModelError("d", "timeout")))


def test_missing_saved_answer_is_not_hidden():
    with pytest.raises(MissingResponse):
        write(FakeClient(MissingResponse("d")))


FREE_MAIL = Trust(level="check_first", flags=[Flag(code="free_email_sender", reason="free")])
PAY = Trust(level="check_first", flags=[Flag(code="asks_for_payment", reason="pay")])


@pytest.mark.parametrize("category,trust,changes,expected", [
    ("deal_offer", Trust(), {}, "in writing"),
    ("deal_offer", Trust(), {"fee": None, "payment_type": "gifting"}, "paid"),
    ("deal_offer", Trust(), {"usage_rights": Usage(text="x", perpetual=True)}, "separately"),
    ("deal_offer", Trust(), {"reply_by": "2026-11-01"}, "passed"),
    ("deal_offer", Trust(), {"deliverables": work(other=1)}, "fee"),
    ("needs_more_info", Trust(), {"brand": None}, "which brand"),
    ("deal_offer", FREE_MAIL, {}, "official company email"),
    ("not_a_fit", Trust(), {"rule_hits": [RuleHit(index=0, quote="b")]}, "kind of content"),
    ("not_a_fit", PAY, {}, "don't pay"),
    ("not_a_fit", Trust(), {"exclusivity_hits": [RuleHit(index=0, quote="b")]}, "existing commitment"),
])
def test_templates_are_safe_and_specific(category, trust, changes, expected):
    draft = write(FakeClient(ModelError("d", "timeout")), category, trust, **changes)
    assert expected in draft
    body = draft.split("\n\n", 1)[1].rsplit("\n\n", 1)[0]
    t = terms(contact="Asha Rao", **changes)
    checks = match_checks(t, PROFILE)
    assert draft_problems(body, t, next_step(category, trust, checks, t, PROFILE)[0], PROFILE) == []


def fallback(trust=Trust(), **changes):
    return write(FakeClient(ModelError("d", "timeout")), "deal_offer", trust, **changes)


ASK_RATE = "My usual rate for this work is ₹40,000. Could you match that?"


def test_asking_for_details_also_raises_low_pay():
    draft = fallback(FREE_MAIL, fee=fee(20000), post_on=None)
    assert draft.index("posting date") < draft.index("official company email") < draft.index(ASK_RATE)


def test_low_pay_with_nothing_missing_still_asks_for_confirmation_first():
    draft = fallback(FREE_MAIL, fee=fee(20000))
    assert draft.index("official company email") < draft.index(ASK_RATE)


def test_stating_rate_allowed_when_asking_about_low_pay():
    text = "My usual rate is ₹40,000 for this."
    assert draft_problems(text, terms(fee=fee(20000)), "ask_for_details", PROFILE) == []
    assert draft_problems(text, terms(fee=None), "ask_for_details", PROFILE)
    assert draft_problems(text, terms(fee=fee(50000)), "ask_for_details", PROFILE)
    gift = terms(fee=fee(20000), payment_type="gifting")
    assert draft_problems(text, gift, "ask_for_details", PROFILE)


ATTACHED = Trust(notes=[ATTACHMENT_NOTE])
IN_THE_EMAIL = "Could you put the main details from the brief in the email itself?"


@pytest.mark.parametrize("changes", [{"fee": None}, {"deliverables": None}])
def test_attachment_with_work_or_pay_missing_asks_for_details_in_the_email(changes):
    draft = fallback(ATTACHED, **changes)
    assert draft.index(IN_THE_EMAIL) < draft.index("Could you tell me")


def test_attachment_with_work_and_pay_known_adds_nothing():
    assert IN_THE_EMAIL not in fallback(ATTACHED, post_on=None)


@pytest.mark.parametrize("name", ["fee_update", "deliverables_update"])
@pytest.mark.parametrize("step", ["ask_for_details", "negotiate"])
def test_no_rate_request_while_a_newer_value_is_unproven(name, step):
    t = terms(fee=fee(20000), **{name: Term(value=fee(50000), email_id="2", check_this=True)})
    deal = Deal(id="d", email_ids=["1"], terms=t)
    client = FakeClient(ModelError("d", "timeout"))
    draft = draft_reply(deal, step, match_checks(t, PROFILE), "deal_offer", PROFILE, client)
    assert "usual rate" not in draft
    assert draft_problems("My usual rate is ₹40,000 for this.", t, step, PROFILE)
