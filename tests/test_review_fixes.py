"""Problems found in review, each reproduced here before it was fixed. All emails are invented."""

import json
from datetime import date

import pytest

from dealdesk.deals import Match, group
from dealdesk.drafts import draft_problems, draft_reply
from dealdesk.evaluate import check_labels, eval_report_md, field_outcome, score
from dealdesk.llm import ModelError
from dealdesk.loading import load_inbox, load_profile
from dealdesk.models import Deal, Deliverable, RuleHit, Suspicion, Term, Trust, Usage
from dealdesk.reader import read_email
from dealdesk.report import summary_md
from dealdesk.rules import match_checks, missing_details, next_step, value_inr
from dealdesk.trust import assess, is_lookalike
from dealdesk.verify import check_date, parse_amounts, verify
from tests.helpers import FakeClient, fee, make_deal, make_email, make_facts, stated
from tests.test_deals import groups, offer as deal_offer, read
from tests.test_drafts import GOOD
from tests.test_evaluate import label
from tests.test_report import body_for, build, good, offer, scam
from tests.test_rules import terms, work

PROFILE = load_profile("data/creator_profile.json")


# Money written without a space

@pytest.mark.parametrize("text,want", [
    ("Rs.40,000/-", [40000]), ("Rs.40000/-", [40000]), ("Rs.1.5 lakh", [150000]),
    ("Rs.30-40k", [30000, 40000]), ("₹40,000.00", [40000]),
])
def test_rupee_amounts_without_a_space(text, want):
    assert parse_amounts(text) == want


# Genuine brands must not look like fakes

@pytest.mark.parametrize("domain,brand", [("nestle", "Nestlé"), ("lakme", "Lakmé"), ("esteelauder", "Estée Lauder")])
def test_accented_brands_are_genuine(domain, brand):
    email = make_email(f"Hi from {brand}", sender=f"a@{domain}.example")
    assert assess(email, make_facts(make_deal(brand=stated(brand))), None).flags == []


@pytest.mark.parametrize("domain", [
    "cornetto", "cornerstone", "hornet", "mailmodo", "mailchimp", "tailorbird", "baileys", "bilibili", "garnet",
    "burnt", "learnly", "modernliving", "millets", "williams", "furnishly", "journal", "kiln", "illume",
])
def test_ordinary_domains_do_not_look_copied(domain):
    body = ("Come home and join our mall game. All of us call it a tall ball, bill, mail and comet. Million of modem "
            "users learn more, familiar summer journey, normal, internal, client, final, email, small, still, will.")
    trust = assess(make_email(body, sender=f"a@{domain}.example"), make_facts(), None)
    assert "lookalike_domain" not in {f.code for f in trust.flags}


def test_digit_swap_still_caught_for_short_words():
    trust = assess(make_email("Canva and Adobe offer", sender="a@ad0be.example"), make_facts(), None)
    assert trust.level == "dont_reply"


@pytest.mark.parametrize("domain,name", [
    ("glowtechindia", "GlowTech"), ("boat-lifestyle", "boAt"), ("starreachmedia", "StarReach"),
])
def test_common_company_domains_match(domain, name):
    email = make_email(f"Hi from {name}", sender=f"a@{domain}.example")
    assert assess(email, make_facts(make_deal(brand=stated(name))), None).level == "no_warning"


@pytest.mark.parametrize("domain", ["glowtech-careers", "glowtechofficial", "glowtech-partners"])
def test_scam_style_domains_still_flagged(domain):
    email = make_email("Hi from GlowTech", sender=f"a@{domain}.example")
    assert assess(email, make_facts(make_deal(brand=stated("GlowTech"))), None).level == "check_first"


# Warnings must not vanish

OTP = Suspicion(kind="credential_request", quote="Send us the OTP")


def test_warning_with_wrong_quote_still_lowers_trust():
    facts, _ = verify(make_facts(make_deal(brand=stated("GlowTech")), suspicions=[OTP]),
                      make_email("GlowTech here. Kindly send the OTP"))
    trust = assess(make_email("GlowTech here. Kindly send the OTP"), facts, None)
    assert trust.level == "check_first"
    assert trust.flags[0].quote is None


def test_retry_cannot_erase_a_proven_warning():
    first = make_facts(make_deal(post_on=stated("2026-11-21", "by 20 Nov")),
                       suspicions=[Suspicion(kind="credential_request", quote="send the OTP")])
    second = make_facts(make_deal(post_on=stated("2026-11-20", "by 20 Nov")))
    facts, _ = read_email(make_email("Kindly send the OTP by 20 Nov"), PROFILE, FakeClient(first, second), None)
    assert [s.kind for s in facts.suspicions] == ["credential_request"]


def test_retry_cannot_erase_a_proven_rule_hit():
    first = make_facts(make_deal(post_on=stated("2026-11-21", "by 20 Nov"), rule_hits=[RuleHit(index=0, quote="betting app")]))
    second = make_facts(make_deal(post_on=stated("2026-11-20", "by 20 Nov")))
    facts, _ = read_email(make_email("Our betting app, by 20 Nov"), PROFILE, FakeClient(first, second), None)
    assert [h.index for h in facts.deals[0].rule_hits] == [0]


def test_unproven_rule_hit_blocks_accept():
    facts = make_facts(offer("BetGo", rule_hits=[RuleHit(index=0, quote="paraphrased")]))
    result = build(e1=(facts, body_for("BetGo", 40000), "a@betgo.example"))
    assert result.deals[0].next_step != "accept"
    assert "gambling" in summary_md(result, PROFILE).lower()


def test_not_a_fit_without_proof_blocks_accept():
    facts = make_facts(offer("BetGo"), category="not_a_fit", reason="This is a betting app")
    result = build(e1=(facts, body_for("BetGo", 40000), "a@betgo.example"))
    assert result.deals[0].next_step != "accept"
    assert "This is a betting app" in summary_md(result, PROFILE)


# The whole deal counts, not only its last email

def nudge(brand):
    return make_facts(make_deal(brand=stated(brand)), category="needs_more_info"), f"Any update? {brand}", f"a@{brand.lower()}.example"


def test_payment_demand_survives_a_followup():
    facts, body, sender = good("GlowTech")
    facts.suspicions = [Suspicion(kind="asks_for_payment", quote="pay ₹999 to join")]
    result = build(e1=(facts, body + " pay ₹999 to join", sender), e2=nudge("GlowTech"))
    assert (result.deals[0].category, result.deals[0].next_step) == ("not_a_fit", "decline")
    assert result.emails[1].category == "not_a_fit"


def test_suspected_scam_survives_a_followup():
    facts, body, sender = good("GlowTech")
    facts.suggested_category, facts.reason, facts.reason_quote = "scam_or_phishing", "Odd offer", "GlowTech"
    result = build(e1=(facts, body, sender), e2=nudge("GlowTech"))
    assert (result.deals[0].next_step, result.deals[0].draft) == ("ignore", None)


# Newer but less certain terms

def test_newer_range_replaces_older_fee_but_is_not_final():
    later = deal_offer(fee=fee(20000, "15-20k", status="ambiguous"))
    deal = group([read("1", deal_offer(fee=fee(45000))), read("2", later, day=11)], FakeClient())[0]
    assert (deal.terms["fee"].value.amount, deal.terms["fee"].status) == (20000, "ambiguous")


def test_raised_offer_is_a_clear_fee():
    facts, _ = verify(make_facts(make_deal(fee=fee(48000, "we can go up to ₹48,000 now"))),
                      make_email("Good news, we can go up to ₹48,000 now"))
    assert facts.deals[0].fee.status == "stated"


def test_unproven_newer_fee_is_mentioned_and_blocks_accept():
    first, body, sender = good("GlowTech", 45000)
    second = make_facts(make_deal(brand=stated("GlowTech"), fee=fee(20000, "not in the email")))
    result = build(e1=(first, body, sender), e2=(second, "GlowTech budget changed", sender))
    assert result.deals[0].next_step != "accept"
    assert "newer email may change the pay" in summary_md(result, PROFILE).lower()


# Work counts

def checked_work(quote, count, body=None, kind="instagram_reel"):
    item = Deliverable(format=kind, count=count, quote=quote)
    return verify(make_facts(make_deal(deliverables=[item])), make_email(body or quote))[0].deals[0].deliverables


@pytest.mark.parametrize("quote,count,kind", [
    ("3 Reels", 3, "instagram_reel"), ("one reel", 1, "instagram_reel"), ("a 60-second Reel", 1, "instagram_reel"),
    ("an Instagram Reel", 1, "instagram_reel"), ("2x Stories", 2, "instagram_story"),
    ("dedicated YouTube video", 1, "youtube_dedicated_video"), ("two short Instagram Reels", 2, "instagram_reel"),
])
def test_true_counts_pass(quote, count, kind):
    assert [d.check_this for d in checked_work(quote, count, kind=kind)] == [False]


@pytest.mark.parametrize("quote,count", [("3 Reels", 1), ("some Reels", 0), ("a few Reels", 1), ("Reels", 4)])
def test_doubtful_counts_marked(quote, count):
    assert [d.check_this for d in checked_work(quote, count)] == [True]


def test_quote_must_name_the_work():
    assert checked_work("Same deliverables", 1) == []


def test_unclear_count_blocks_accept_and_is_asked_about():
    items = [Deliverable(format="instagram_reel", count=1, quote="some Reels", check_this=True)]
    t = terms(deliverables=Term(value=items, quote="some Reels", check_this=True, email_id="1"))
    assert "exactly how many posts they want" in missing_details(t)
    assert next_step("deal_offer", Trust(), match_checks(t, PROFILE), t, PROFILE)[0] == "ask_for_details"


def test_per_item_fee_on_mixed_work_is_unclear():
    each = fee(30000).model_copy(update={"basis": "per_item"})
    t = terms(fee=each, deliverables=work(instagram_reel=2, instagram_story=2))
    assert value_inr(t, PROFILE) is None
    assert "the exact pay" in missing_details(t)


def test_missing_currency_is_asked_about():
    assert "the exact pay" in missing_details(terms(fee=fee(45000, currency=None)))


# Small naming differences

@pytest.mark.parametrize("first,second", [
    (dict(campaign=stated("Diwali Glow")), dict(campaign=stated("Diwali Glow campaign"))),
])
def test_same_campaign_with_extra_word_joins(first, second):
    assert groups(group([read("1", deal_offer(**first)), read("2", deal_offer(**second), day=11)], FakeClient())) == [["1", "2"]]


@pytest.mark.parametrize("first,second", [
    (deal_offer("boAt"), deal_offer("boAt Lifestyle")),
    (deal_offer(campaign=stated("Diwali")), deal_offer(campaign=stated("Diwali Glow"))),
])
def test_partly_matching_names_ask_the_model(first, second):
    client = FakeClient(Match(choice="deal-1", reason="same"))
    assert groups(group([read("1", first), read("2", second, day=11)], client)) == [["1", "2"]]
    assert len(client.calls) == 1


# Dates people really write

@pytest.mark.parametrize("iso,quote", [
    ("2026-11-20", "20-Nov-2026"), ("2026-11-20", "by the 20th"), ("2026-11-30", "end of November"),
    ("2026-11-14", "this weekend"),
])
def test_more_ways_to_write_dates(iso, quote):
    assert check_date(iso, quote, date(2026, 11, 11))


def test_unclear_date_is_not_called_unmentioned():
    t = terms(post_on=Term(value="2026-12-01", quote="around Diwali", check_this=True, email_id="1"))
    result = build(e1=good("GlowTech", post_on=stated("2026-12-01", "around Diwali")))
    assert "when the content is due" in missing_details(t)
    assert "Not mentioned" not in summary_md(result, PROFILE)


# Drafts

@pytest.mark.parametrize("text", [
    "I'd be happy to accept this offer.", "Yes, let's proceed.", "I am in.", "I will make the reel by Friday.",
    "Happy to go ahead.", "We can move forward with this.",
])
def test_more_commitments_rejected(text):
    assert draft_problems(text, terms(), "accept", PROFILE)


@pytest.mark.parametrize("text", [
    "I'm interested. Could you send the terms so I can decide whether to go forward?",
    "Before I accept anything, could you share the fee?",
])
def test_careful_wording_allowed(text):
    assert draft_problems(text, terms(), "accept", PROFILE) == []


def test_blank_contact_does_not_crash():
    t = terms(contact=" ")
    draft = draft_reply(Deal(id="d", email_ids=["1"], terms=t), "accept", match_checks(t, PROFILE), "deal_offer", PROFILE, FakeClient(GOOD))
    assert draft.startswith("Hi,\n")


def test_brand_on_its_own_domain_is_not_asked_for_company_email():
    facts, body, sender = good("GlowTech")
    facts.suspicions = [Suspicion(kind="pressure", quote="reply now")]
    draft = build(e1=(facts, body + " reply now", sender)).deals[0].draft
    assert "official company email" not in draft


# Loading

def write(tmp_path, *emails):
    path = tmp_path / "inbox.json"
    path.write_text(json.dumps([{"from": "a@b.example", "subject": "s", "body": "b", **e} for e in emails]))
    return path


def test_null_subject_and_body_load(tmp_path):
    email = load_inbox(write(tmp_path, {"id": "1", "subject": None, "body": None, "received_at": "2026-11-10T09:00:00"}))[0]
    assert (email.subject, email.body) == ("", "")


def test_dates_with_and_without_time_zone_can_be_sorted(tmp_path):
    path = write(tmp_path, {"id": "2", "received_at": "2026-11-10T09:00:00"}, {"id": "1", "received_at": "2026-11-10T03:00:00Z"})
    assert [e.id for e in load_inbox(path)] == ["1", "2"]


# Usage

def test_no_ad_use_passes():
    facts, _ = verify(make_facts(make_deal(usage_rights=stated("No paid ads"), usage_months=0)), make_email("No paid ads"))
    assert not facts.deals[0].usage_rights.check_this
    t = terms(usage_rights=Usage(text="No paid ads", months=0))
    assert next(c for c in match_checks(t, PROFILE) if c.name == "usage").result == "pass"


# Report and scoring

def test_unproven_brand_is_marked():
    facts = make_facts(offer("GlowTech"))
    facts.deals[0].brand.quote = "not there"
    assert "GlowTech (check this)" in summary_md(build(e1=(facts, body_for(40000), "a@glowtech.example")), PROFILE)


def test_second_answer_must_be_a_category_not_a_mention():
    result = build(e1=good("GlowTech"))
    assert score(result, [label("e1", category="spam", unsure_about="not deal_offer, I think")]).category_lenient == 0
    assert score(result, [label("e1", category="spam", unsure_about="needs_more_info, deal_offer")]).category_lenient == 1


@pytest.mark.parametrize("field,value", [
    ("deadline", "14 Nov 2026"), ("payment_type", "barter"), ("currency", "₹"), ("fee", "lots"),
])
def test_label_format_checked_before_scoring(field, value):
    assert field in check_labels([label("e1", **{field: value})], ["e1"])[0]


def test_video_length_is_not_a_count():
    assert field_outcome("deliverables", "60-second youtube integration", {"youtube_integration": 1}) == "correct"


def test_evaluation_report_has_no_control_characters():
    facts = make_facts(offer("Evil\x1b[31m"))
    result = build(e1=(facts, body_for("Evil\x1b[31m", 40000), "a@evil.example"))
    assert "\x1b" not in eval_report_md(score(result, [label("e1")]), 0, "saved")


def test_spacing_in_a_brand_name_does_not_split_a_deal():
    deals = group([read("1", deal_offer("Zed Alpha")), read("2", deal_offer("ZedAlpha"), day=11)], FakeClient())
    assert groups(deals) == [["1", "2"]]
