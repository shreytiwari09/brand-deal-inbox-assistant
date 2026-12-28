import pytest

from dealdesk.loading import load_profile
from dealdesk.models import Deal, Deliverable, Flag, ReadEmail, RuleHit, Term, Trust, Usage
from dealdesk.rules import (
    categorise, expected_rate, fee_ratio, flags, inr, match_checks, missing_details, next_step, value_inr,
)
from tests.helpers import fee, make_deal, make_email, make_facts, stated

PROFILE = load_profile("data/creator_profile.json")


def work(**counts):
    return [Deliverable(format=f, count=n, quote=f) for f, n in counts.items()]


def terms(**changes):
    """A complete offer within all of Riya's rules, with any changes applied. None removes a term."""
    values = {
        "brand": "GlowTech", "product": "Lamp", "deliverables": work(instagram_reel=1),
        "fee": fee(40000), "payment_type": "cash", "post_on": "2026-11-25", "niche_fit": "yes",
        "usage_rights": Usage(text="3 months", months=3),
    }
    values.update(changes)
    return {k: v if isinstance(v, Term) else Term(value=v, quote="quote", email_id="1")
            for k, v in values.items() if v is not None}


def check(name, must_pay=False, **changes):
    return next(c for c in match_checks(terms(**changes), PROFILE, must_pay) if c.name == name)


@pytest.mark.parametrize("amount,want", [(500, "₹500"), (40000, "₹40,000"), (150000, "₹1,50,000"), (12345678, "₹1,23,45,678")])
def test_indian_number_format(amount, want):
    assert inr(amount) == want


def test_bundle_rate():
    assert expected_rate(work(instagram_reel=1, instagram_story=2), PROFILE) == 60000


@pytest.mark.parametrize("deliverables", [work(other=1), work(instagram_reel=1, other=1), []])
def test_no_rate_when_any_work_is_unlisted(deliverables):
    assert expected_rate(deliverables, PROFILE) is None


def test_usd_converts_at_84():
    assert value_inr(terms(fee=fee(500, currency="USD")), PROFILE) == 42000


def test_fee_per_item_is_multiplied():
    each = fee(30000).model_copy(update={"basis": "per_item"})
    assert value_inr(terms(fee=each, deliverables=work(instagram_reel=2)), PROFILE) == 60000


@pytest.mark.parametrize("bad", [
    fee(500, currency="other"), fee(50000, status="ambiguous"),
    fee(40000).model_copy(update={"check_this": True}),
])
def test_unreliable_fee_has_no_value(bad):
    term = Term(value=bad, quote="q", status=bad.status, check_this=bad.check_this, email_id="1")
    assert value_inr(terms(fee=term), PROFILE) is None


def test_always_five_checks():
    assert [c.name for c in match_checks({}, PROFILE)] == ["niche", "exclusivity", "content_rules", "pay", "usage"]
    assert {c.result for c in match_checks({}, PROFILE)} == {"not_stated"}


def test_low_pay_reason():
    result = check("pay", fee=fee(42000), deliverables=work(instagram_reel=1, instagram_story=2))
    assert (result.result, result.reason) == ("fail", "₹18,000 (30%) below your rate")


def test_pay_at_rate_passes():
    assert check("pay").result == "pass"


def test_no_listed_rate_is_not_stated():
    assert check("pay", deliverables=work(other=1)).result == "not_stated"


def test_gift_fails_as_no_cash():
    result = check("pay", fee=None, payment_type="gifting")
    assert result.result == "fail" and "no cash" in result.reason.lower()


@pytest.mark.parametrize("usage,want", [
    (Usage(text="3 months", months=3), "pass"), (Usage(text="6 months", months=6), "fail"),
    (Usage(text="forever", perpetual=True), "fail"), (Usage(text="usage included"), "not_stated"), (None, "not_stated"),
])
def test_usage(usage, want):
    assert check("usage", usage_rights=usage).result == want


@pytest.mark.parametrize("post_on,want", [("2027-01-31", "fail"), ("2027-02-01", "pass"), (None, "not_stated")])
def test_exclusivity_uses_posting_date(post_on, want):
    hits = [RuleHit(index=0, quote="phone")]
    assert check("exclusivity", exclusivity_hits=hits, post_on=post_on).result == want


def test_content_rule_names_the_rule():
    result = check("content_rules", rule_hits=[RuleHit(index=0, quote="betting")])
    assert result.result == "fail" and "gambling" in result.reason.lower()


def test_unknown_rule_index_is_ignored():
    assert check("content_rules", rule_hits=[RuleHit(index=99, quote="x")]).result == "pass"


def test_paying_breaks_a_content_rule():
    assert check("content_rules", must_pay=True).result == "fail"


def category(suggested="deal_offer", trust=Trust(), reason_quote=None, **changes):
    facts = make_facts(category=suggested, reason_quote=reason_quote)
    t = terms(**changes)
    must_pay = any(f.code == "asks_for_payment" for f in trust.flags)
    return categorise(ReadEmail(email=make_email(), facts=facts, trust=trust), t, match_checks(t, PROFILE, must_pay))


PAY = Trust(level="check_first", flags=[Flag(code="asks_for_payment", reason="pay")])


@pytest.mark.parametrize("given,want", [
    ({}, "deal_offer"),
    ({"fee": None, "payment_type": None}, "needs_more_info"),
    ({"deliverables": None}, "needs_more_info"),
    ({"brand": None}, "needs_more_info"),
    ({"fee": None, "payment_type": "gifting"}, "deal_offer"),
    ({"rule_hits": [RuleHit(index=1, quote="crypto")]}, "not_a_fit"),
    ({"trust": PAY}, "not_a_fit"),
    ({"trust": Trust(level="dont_reply")}, "scam_or_phishing"),
    ({"suggested": "scam_or_phishing", "reason_quote": "odd"}, "scam_or_phishing"),
    ({"suggested": "scam_or_phishing"}, "deal_offer"),
    ({"suggested": "spam", "brand": None}, "spam"),
    ({"suggested": "spam"}, "deal_offer"),
])
def test_category(given, want):
    assert category(**given) == want


def test_vague_followup_uses_earlier_terms():
    assert category(suggested="needs_more_info") == "deal_offer"


def test_unread_email_still_gets_a_category():
    assert categorise(ReadEmail(email=make_email()), {}, match_checks({}, PROFILE)) == "needs_more_info"


CHECK_FIRST = Trust(level="check_first")
LOW, NO_USAGE = {"fee": fee(20000)}, {"usage_rights": None}


@pytest.mark.parametrize("cat,trust,changes,want", [
    ("scam_or_phishing", Trust(level="dont_reply"), {}, "report"),
    ("scam_or_phishing", CHECK_FIRST, {}, "ignore"),
    ("spam", Trust(), {}, "ignore"),
    ("not_a_fit", CHECK_FIRST, {}, "decline"),
    ("deal_offer", CHECK_FIRST, LOW, "ask_for_details"),
    ("needs_more_info", Trust(), {"brand": None}, "ask_for_details"),
    ("deal_offer", Trust(), LOW, "negotiate"),
    ("deal_offer", Trust(), {**LOW, **NO_USAGE}, "negotiate"),
    ("deal_offer", Trust(), {"fee": None, "payment_type": "gifting"}, "negotiate"),
    ("deal_offer", Trust(), {"reply_by": "2026-11-11"}, "negotiate"),
    ("deal_offer", Trust(), {"reply_by": "2026-11-12"}, "accept"),
    ("deal_offer", Trust(), {"deliverables": work(other=1)}, "negotiate"),
    ("deal_offer", Trust(), NO_USAGE, "ask_for_details"),
    ("deal_offer", Trust(), {"post_on": None}, "ask_for_details"),
    ("deal_offer", Trust(), {}, "accept"),
])
def test_next_step(cat, trust, changes, want):
    t = terms(**changes)
    step, your_call = next_step(cat, trust, match_checks(t, PROFILE), t, PROFILE)
    assert step == want
    assert your_call is (want == "negotiate")


def test_unclear_fee_is_never_accepted():
    t = terms(fee=Term(value=fee(50000, status="ambiguous"), quote="q", status="ambiguous", email_id="1"))
    assert next_step("deal_offer", Trust(), match_checks(t, PROFILE), t, PROFILE)[0] == "ask_for_details"


def test_outside_niche_only_marks_your_call():
    t = terms(niche_fit="no")
    assert next_step("deal_offer", Trust(), match_checks(t, PROFILE), t, PROFILE) == ("accept", True)


def deal_flags(cat="deal_offer", trust=Trust(), **changes):
    t = terms(**changes)
    deal = Deal(id="deal-1", email_ids=["1"], terms=t, trust=trust)
    return {f.code for f in flags(deal, match_checks(t, PROFILE), PROFILE, cat)}


def test_flags():
    assert deal_flags() == set()
    assert deal_flags(fee=fee(1000), usage_rights=Usage(text="x", perpetual=True)) == {"below_rate", "usage_rights"}
    assert deal_flags(fee=None, payment_type="gifting") == {"no_cash"}
    assert deal_flags(post_on="2026-11-01") == {"deadline_impossible"}
    assert deal_flags(usage_rights=None) == {"missing_details"}
    assert deal_flags(trust=PAY) == {"asks_for_payment"}


def test_spam_keeps_only_trust_flags():
    assert deal_flags("spam", brand=None) == set()


def test_missing_details_in_plain_words():
    assert missing_details(terms(brand=None, usage_rights=None)) == ["the brand's name", "how long they can use your content"]


def test_fee_ratio():
    offer = make_deal(brand=stated("X"), deliverables=work(instagram_reel=1), fee=fee(160000))
    assert fee_ratio(make_facts(offer), PROFILE) == 4
    assert fee_ratio(make_facts(), PROFILE) is None
