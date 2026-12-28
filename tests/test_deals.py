"""Deals are built from invented facts; Gemini is replaced by FakeClient."""

import pytest

from dealdesk.deals import Match, group, terms_at
from dealdesk.llm import ModelError
from dealdesk.models import Deliverable, ReadEmail, RuleHit, Suspicion
from dealdesk.trust import assess
from tests.helpers import FakeClient, fee, make_deal, make_email, make_facts, stated

BRAND = "a@glowtech.example"


def read(id, *deals, sender=BRAND, day=10, kinds=(), category="deal_offer", body="Hello StarReach"):
    email = make_email(body, id=id, sender=sender, received_at=f"2026-11-{day:02d}T10:00:00+05:30")
    facts = make_facts(*deals, category=category,
                       suspicions=[Suspicion(kind=k, quote=k) for k in kinds])
    return ReadEmail(email=email, facts=facts, trust=assess(email, facts, None))


def offer(brand="GlowTech", **fields):
    if brand:
        fields["brand"] = stated(brand)
    return make_deal(**fields)


def reel(count=1):
    return Deliverable(format="instagram_reel", count=count, quote="reel")


def story(count=1):
    return Deliverable(format="instagram_story", count=count, quote="story")


def groups(deals):
    return [d.email_ids for d in deals]


def test_followup_joins_same_brand():
    client = FakeClient()
    deals = group([read("1", offer()), read("2", offer("Glowtech India Pvt Ltd"), day=11)], client)
    assert groups(deals) == [["1", "2"]]
    assert client.calls == []


def test_unnamed_followup_from_same_person_joins():
    assert groups(group([read("1", offer()), read("2", offer(None), day=11)], FakeClient())) == [["1", "2"]]


def test_followup_without_any_deal_entry_joins():
    later = read("2", day=11, category="needs_more_info")
    assert groups(group([read("1", offer()), later], FakeClient())) == [["1", "2"]]


def test_agency_and_brand_join_on_brand_and_campaign():
    first = read("1", offer(campaign=stated("Diwali Glow")))
    agency = read("2", offer(campaign=stated("diwali glow"), sender_org=stated("StarReach")),
                  sender="b@starreach.example", day=11)
    assert groups(group([first, agency], FakeClient())) == [["1", "2"]]


def test_same_agency_two_brands_stay_apart():
    one = read("1", offer("GlowTech", sender_org=stated("StarReach")), sender="b@starreach.example")
    two = read("2", offer("FitBite", sender_org=stated("StarReach")), sender="b@starreach.example", day=11)
    assert groups(group([one, two], FakeClient())) == [["1"], ["2"]]


def test_same_brand_two_campaigns_stay_apart():
    one, two = offer(campaign=stated("Diwali")), offer(campaign=stated("New Year"))
    assert groups(group([read("1", one), read("2", two, day=11)], FakeClient())) == [["1"], ["2"]]


def test_one_email_two_deals():
    deals = group([read("1", offer("GlowTech"), offer("FitBite"))], FakeClient())
    assert groups(deals) == [["1"], ["1"]]


def test_latest_fee_wins_and_history_kept():
    deal = group([read("1", offer(fee=fee(30000))), read("2", offer(fee=fee(35000)), day=11)], FakeClient())[0]
    assert deal.terms["fee"].value.amount == 35000
    assert deal.terms["fee"].email_id == "2"
    assert [t.value.amount for name, t in deal.history if name == "fee"] == [30000, 35000]


def test_omitted_fee_survives():
    deal = group([read("1", offer(fee=fee(30000))), read("2", offer(), day=11)], FakeClient())[0]
    assert deal.terms["fee"].value.amount == 30000


def test_withdrawn_fee_removed():
    gone = fee(None, "no longer paying", status="withdrawn")
    deal = group([read("1", offer(fee=fee(30000))), read("2", offer(fee=gone), day=11)], FakeClient())[0]
    assert "fee" not in deal.terms


@pytest.mark.parametrize("newer", [
    fee(None, "fee is negotiable", status="ambiguous"),
    fee(50000).model_copy(update={"check_this": True}),
])
def test_unproven_fee_does_not_replace_clear_one(newer):
    deal = group([read("1", offer(fee=fee(30000))), read("2", offer(fee=newer), day=11)], FakeClient())[0]
    assert deal.terms["fee"].value.amount == 30000
    assert "fee_update" in deal.terms


def test_unclear_fee_shown_when_it_is_all_we_have():
    deal = group([read("1", offer(fee=fee(50000, "up to 50k", status="ambiguous")))], FakeClient())[0]
    assert deal.terms["fee"].status == "ambiguous"


@pytest.mark.parametrize("change,want", [
    ("added", [("instagram_reel", 1), ("instagram_story", 2)]), ("full", [("instagram_story", 2)]),
])
def test_deliverables_added_or_replaced(change, want):
    later = offer(deliverables=[story(2)], deliverables_change=change)
    deal = group([read("1", offer(deliverables=[reel()])), read("2", later, day=11)], FakeClient())[0]
    assert [(d.format, d.count) for d in deal.terms["deliverables"].value] == want


def test_order_uses_sent_time_not_file_order():
    deal = group([read("2", offer(fee=fee(35000)), day=11), read("1", offer(fee=fee(30000)))], FakeClient())[0]
    assert deal.terms["fee"].value.amount == 35000


def test_terms_at_shows_what_was_known_then():
    deal = group([read("1", offer(fee=fee(30000))), read("2", offer(fee=fee(35000)), day=11)], FakeClient())[0]
    assert terms_at(deal, "1")["fee"].value.amount == 30000
    assert terms_at(deal, "2")["fee"].value.amount == 35000


@pytest.mark.parametrize("sender,kinds", [
    ("x@g1owtech.example", ()), ("glowtech.deals@gmail.com", ()),
    ("x@other.example", ()), ("b@starreach.example", ("credential_request",)),
])
def test_doubtful_sender_cannot_change_deal(sender, kinds):
    bad = read("2", offer(fee=fee(99000)), sender=sender, kinds=kinds, day=11)
    real, other = group([read("1", offer(fee=fee(30000))), bad], FakeClient())
    assert real.terms["fee"].value.amount == 30000
    assert real.trust.level == "no_warning"
    assert (other.email_ids, other.claims_same_as) == (["2"], real.id)


def test_same_sender_turning_bad_marks_the_deal():
    bad = read("2", offer(fee=fee(99000)), kinds=("credential_request",), day=11)
    deals = group([read("1", offer(fee=fee(30000))), bad], FakeClient())
    assert groups(deals) == [["1", "2"]]
    assert deals[0].trust.level == "dont_reply"
    assert deals[0].terms["fee"].value.amount == 30000


def test_real_brand_does_not_join_an_earlier_fake():
    fake = read("1", offer(), sender="x@g1owtech.example")
    deals = group([fake, read("2", offer(), day=11)], FakeClient())
    assert groups(deals) == [["1"], ["2"]]
    assert deals[1].claims_same_as is None


def two_products():
    return [read("1", offer(product=stated("Lamp"))), read("2", offer(product=stated("Desk")), day=11)]


def test_model_settles_unclear_match():
    client = FakeClient(Match(choice="deal-1", reason="same offer"))
    assert groups(group(two_products(), client)) == [["1", "2"]]
    assert len(client.calls) == 1


def test_model_says_new():
    deals = group(two_products(), FakeClient(Match(choice="NEW", reason="")))
    assert groups(deals) == [["1"], ["2"]]
    assert deals[1].possible_same_as == []


@pytest.mark.parametrize("answer", [
    Match(choice="UNSURE", reason=""), Match(choice="deal-99", reason=""), ModelError("2", "timeout"),
])
def test_unsure_stays_apart_with_note(answer):
    deals = group(two_products(), FakeClient(answer))
    assert groups(deals) == [["1"], ["2"]]
    assert deals[1].possible_same_as == ["deal-1"]


def test_at_most_five_candidates_shown():
    emails = [read(str(n), offer(campaign=stated(f"Campaign {n}")), day=n) for n in range(1, 8)]
    client = FakeClient(Match(choice="UNSURE", reason=""))
    group([*emails, read("8", offer(), day=9)], client)
    assert client.calls[0][1].count('"id": "deal-') == 5


def test_failed_or_dealless_email_not_lost():
    failed = ReadEmail(email=make_email(id="1"), problems=["Could not be read"])
    deals = group([failed, read("2", category="spam", day=11)], FakeClient())
    assert groups(deals) == [["1"], ["2"]]
    assert deals[0].trust.level == "check_first"


def test_broken_rules_are_remembered():
    first = offer(rule_hits=[RuleHit(index=0, quote="betting")])
    deal = group([read("1", first), read("2", offer(), day=11)], FakeClient())[0]
    assert deal.terms["rule_hits"].value[0].index == 0


def test_same_name_on_a_different_domain_cannot_change_deal():
    copy = read("2", offer(fee=fee(99000)), sender="a@glowtech.xyz", day=11)
    real, other = group([read("1", offer(fee=fee(30000))), copy], FakeClient())
    assert real.terms["fee"].value.amount == 30000
    assert other.claims_same_as == real.id


def brand_offer(**changes):
    fields = {"fee": fee(120000, "₹1,20,000"), "deliverables": [reel(2)], **changes}
    return read("1", offer(**fields))


def agency(id="2", day=11, **fields):
    named = offer(sender_org=stated("StarReach"), **fields)
    return read(id, named, sender="b@starreach.example", day=day)


@pytest.mark.parametrize("change,quote", [
    ({"fee": fee(20000, "₹20,000"), "deliverables": [reel(6)]}, "₹20,000"),
    ({"deliverables": [story(1)], "deliverables_change": "added"}, "story"),
    ({"post_on": stated("2026-11-20", "20 November")}, "20 November"),
    ({"usage_rights": stated("forever"), "usage_perpetual": True}, "forever"),
    ({"payment_type": "gifting"}, None),
    ({"fee": fee(20000, "₹20,000").model_copy(update={"check_this": True})}, None),
])
def test_unconfirmed_agency_changing_terms_is_flagged(change, quote):
    first = brand_offer(payment_type="cash", post_on=stated("2026-11-25"), usage_rights=stated("3 months"),
                        usage_months=3)
    deals = group([first, agency(**change)], FakeClient())
    assert groups(deals) == [["1", "2"]]
    assert deals[0].trust.level == "check_first"
    flag = next(f for f in deals[0].trust.flags if f.code == "agency_changed_terms")
    assert (flag.reason, flag.quote) == ("An unconfirmed agency changed the terms. Check with the brand first", quote)


@pytest.mark.parametrize("emails", [
    [brand_offer(), agency(fee=fee(120000, "1.2 lakh"), deliverables=[reel(2)])],
    [brand_offer(), agency(fee=fee(None, "fee is negotiable", status="ambiguous"))],
    [brand_offer(), agency(post_on=stated("2026-11-20"))],  # The brand set no date.
    [agency(id="1", fee=fee(20000)), agency(fee=fee(30000), day=12)],
    [agency(id="1", day=9, fee=fee(20000)), read("2", offer(fee=fee(30000)))],
])
def test_agency_that_changes_nothing_of_the_brands_only_gets_the_note(emails):
    deal = group(emails, FakeClient())[0]
    assert len(deal.email_ids) == 2
    assert (deal.trust.level, deal.trust.flags) == ("no_warning", [])
    assert deal.trust.notes == ["Agency link not confirmed"]


PRIVATE_NOTE = "Check with the brand before you send any private details"


def test_agency_asking_for_private_details_adds_a_note():
    ask = read("2", offer(sender_org=stated("StarReach")), sender="b@starreach.example", day=11,
               kinds=("sensitive_info_request",))
    deal = group([read("1", offer()), ask], FakeClient())[0]
    assert deal.trust.notes == ["Agency link not confirmed", PRIVATE_NOTE]


@pytest.mark.parametrize("emails", [
    [agency(id="1")], [read("1", offer(), kinds=("sensitive_info_request",))],
])
def test_no_private_details_note_without_both(emails):
    assert PRIVATE_NOTE not in group(emails, FakeClient())[0].trust.notes


def flagged(*emails):
    deal = group(list(emails), FakeClient())[0]
    assert len(deal.email_ids) == len(emails)
    return next((f for f in deal.trust.flags if f.code == "agency_changed_terms"), None)


def per_item(amount):
    return fee(amount).model_copy(update={"basis": "per_item"})


@pytest.mark.parametrize("brand,agency_says", [
    ({"fee": fee(40000), "deliverables": [reel(2)]}, {"fee": per_item(20000)}),
    ({"fee": fee(40000), "deliverables": [reel()]}, {"fee": per_item(40000)}),
    ({"deliverables": [reel(2)]}, {"deliverables": [reel(), reel()]}),
    ({"payment_type": "cash"}, {"fee": fee(20000)}),
    ({"fee": fee(None, "paid collab", status="ambiguous")}, {"fee": fee(20000)}),
    ({"fee": fee(50000, "up to 50k", status="ambiguous")}, {"fee": fee(20000)}),
    ({"usage_rights": stated("ads")}, {"usage_rights": stated("3 months"), "usage_months": 3}),
    ({}, {"post_on": stated("2026-11-20")}),
    ({"usage_rights": stated("3 months"), "usage_months": 3}, {"usage_rights": stated("ads")}),
])
def test_honest_agency_is_not_flagged(brand, agency_says):
    assert flagged(read("1", offer(**brand)), agency(**agency_says)) is None


@pytest.mark.parametrize("currency", ["INR", "USD"])
def test_agency_cutting_the_total_is_still_flagged(currency):
    first = read("1", offer(fee=fee(120000, currency=currency), deliverables=[reel(2)]))
    assert flagged(first, agency(fee=fee(20000, "₹20,000"), deliverables=[reel(6)])).quote == "₹20,000"


def restated(id, **fields):
    return read(id, offer(**fields), day=12)


def test_brand_restating_the_new_terms_clears_the_flag():
    first = brand_offer()
    changed = agency(fee=fee(20000, "₹20,000"), deliverables=[reel(6)])
    assert flagged(first, changed, restated("3", fee=fee(20000), deliverables=[reel(6)])) is None


def test_brand_restating_one_term_keeps_the_flag_for_the_other():
    changed = agency(fee=fee(20000, "₹20,000"), deliverables=[reel(6)])
    assert flagged(brand_offer(), changed, restated("3", fee=fee(20000))).quote == "reel"
    assert flagged(brand_offer(), changed, restated("3", deliverables=[reel(6)])).quote == "₹20,000"
    assert flagged(brand_offer(), changed, restated("3", fee=fee(120000))).quote == "₹20,000"
