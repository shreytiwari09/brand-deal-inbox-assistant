from datetime import date

import pytest

from dealdesk.models import Deliverable, RuleHit, Suspicion
from dealdesk.verify import check_date, parse_amounts, quote_found, verify
from tests.helpers import fee, make_deal, make_email, make_facts, stated


@pytest.mark.parametrize("text,want", [
    ("40k", [40000]),
    ("₹1.5 lakh", [150000]),
    ("Rs. 40,000/-", [40000]),
    ("₹1,50,000", [150000]),
    ("INR 2L", [200000]),
    ("$500", [500]),
    ("30-40k", [30000, 40000]),
    ("30k to 40k", [30000, 40000]),
    ("₹30,000 – ₹40,000", [30000, 40000]),
    ("no number", []),
])
def test_parse_amounts(text, want):
    assert parse_amounts(text) == want


def test_quote_ignores_case_and_spacing():
    assert quote_found("we  pay\n20K", "Hello, We pay 20k today")


def test_quote_must_match_exactly_otherwise():
    assert not quote_found("we pay 25k", "Hello, we pay 20k today")


def test_empty_quote_is_not_proof():
    assert not quote_found("", "Hello")


def test_quote_ignores_dash_and_quote_style():
    assert quote_found("30-40k, it's fixed", "30–40k, it’s fixed")


def verified_deal(body, **fields):
    facts, problems = verify(make_facts(make_deal(**fields)), make_email(body))
    return facts.deals[0], problems


def test_true_fee_passes():
    deal, problems = verified_deal("We pay ₹20,000.", fee=fee(20000, "We pay ₹20,000"))
    assert not deal.fee.check_this
    assert problems == []


def test_range_is_ambiguous():
    deal, _ = verified_deal("Budget is 30-40k", fee=fee(40000, "30-40k"))
    assert deal.fee.status == "ambiguous"


def test_up_to_is_ambiguous():
    deal, _ = verified_deal("We pay up to 50k", fee=fee(50000, "up to 50k"))
    assert deal.fee.status == "ambiguous"


def test_invented_quote_marked():
    deal, problems = verified_deal("Hello", fee=fee(20000, "We pay ₹20,000"))
    assert deal.fee.check_this
    assert len(problems) == 1


def test_amount_not_in_quote_marked():
    deal, _ = verified_deal("We pay 10,000", fee=fee(18000, "We pay 10,000"))
    assert deal.fee.check_this


def test_quote_from_older_text_rejected():
    body = "Any update?\n\nOn Mon, X wrote:\n> We pay 20k"
    deal, _ = verified_deal(body, fee=fee(20000, "We pay 20k"))
    assert deal.fee.check_this


def test_subject_and_sender_count_as_email_text():
    facts = make_facts(make_deal(brand=stated("GlowTech", "GlowTech x Riya"),
                                 contact=stated("Asha", "Asha")))
    checked, problems = verify(facts, make_email("Hi", subject="GlowTech x Riya"))
    assert problems == []


def test_wrong_date_marked():
    deal, _ = verified_deal("Post by 20 Nov", post_on=stated("2026-11-21", "by 20 Nov"))
    assert deal.post_on.check_this


def test_suspicion_with_wrong_quote_is_marked_not_dropped():
    facts = make_facts(suspicions=[Suspicion(kind="pressure", quote="act now or lose it")])
    checked, problems = verify(facts, make_email("Hello"))
    assert [(s.check_this, s.quote) for s in checked.suspicions] == [(True, "")]
    assert len(problems) == 1


def test_suspicion_in_older_text_kept():
    body = "See below\n\nOn Mon, X wrote:\n> Send me your OTP"
    facts = make_facts(suspicions=[Suspicion(kind="credential_request", quote="Send me your OTP")])
    assert len(verify(facts, make_email(body))[0].suspicions) == 1


def test_unproven_deliverable_dropped_but_rule_hit_marked():
    deal, problems = verified_deal(
        "Hello",
        deliverables=[Deliverable(format="instagram_reel", count=1, quote="one reel")],
        rule_hits=[RuleHit(index=0, quote="betting app")],
    )
    assert deal.deliverables == []
    assert [hit.check_this for hit in deal.rule_hits] == [True]
    assert len(problems) == 2


def test_original_facts_not_changed():
    facts = make_facts(make_deal(fee=fee(1, "invented")))
    verify(facts, make_email("Hello"))
    assert not facts.deals[0].fee.check_this


@pytest.mark.parametrize("iso,quote,ok", [
    ("2026-11-20", "by 20 Nov", True),
    ("2026-11-20", "November 20th", True),
    ("2026-11-20", "20/11/2026", True),
    ("2026-11-20", "2026-11-20", True),
    ("2026-11-21", "by 20 Nov", False),
    ("2027-11-20", "20 Nov 2026", False),
    ("2026-11-13", "this Friday", True),
    ("2026-11-14", "this Friday", False),
    ("2026-12-11", "this Friday", False),
    ("2026-11-11", "today", True),
    ("2026-11-12", "tomorrow", True),
    ("2026-11-14", "in 3 days", True),
    ("2026-11-13", "within 48 hours", True),
    ("2026-11-20", "soon", False),
    ("not a date", "by 20 Nov", False),
])
def test_check_date(iso, quote, ok):
    assert check_date(iso, quote, date(2026, 11, 11)) is ok


def test_fee_split_across_items_can_be_added_up():
    body = "₹30,000 for the reel and ₹10,000 for the story"
    deal, _ = verified_deal(body, fee=fee(40000, body))
    assert (deal.fee.check_this, deal.fee.status) == (False, "stated")


def test_wrong_currency_marked():
    deal, _ = verified_deal("We pay $500", fee=fee(500, "$500", currency="INR"))
    assert deal.fee.check_this


def test_date_beside_fee_is_not_a_range():
    body = "₹20,000 by 20-11-2026"
    deal, _ = verified_deal(body, fee=fee(20000, body))
    assert deal.fee.status == "stated"


def test_pay_mentioned_without_amount_is_ambiguous():
    deal, _ = verified_deal("Good pay", fee=fee(None, "Good pay"))
    assert deal.fee.status == "ambiguous"


@pytest.mark.parametrize("quote,months,bad", [
    ("usage for 6 months", 6, False),
    ("usage for six months", 6, False),
    ("usage for 1 year", 12, False),
    ("usage for 90 days", 3, False),
    ("usage for 6 months", 3, True),
])
def test_usage_length_checked(quote, months, bad):
    deal, _ = verified_deal(quote, usage_rights=stated(quote), usage_months=months)
    assert deal.usage_rights.check_this is bad


@pytest.mark.parametrize("quote,bad", [("rights in perpetuity", False), ("use on our page", True)])
def test_perpetual_use_checked(quote, bad):
    deal, _ = verified_deal(quote, usage_rights=stated(quote), usage_perpetual=True)
    assert deal.usage_rights.check_this is bad


def test_not_stated_value_is_cleared():
    from dealdesk.models import Fact
    deal, problems = verified_deal("Hi", brand=Fact(value="GlowTech", status="not_stated"))
    assert deal.brand.value is None
    assert problems == []
