import json
import re

import pytest

from dealdesk.llm import ModelError
from dealdesk.loading import load_profile
from dealdesk.models import Suspicion, Usage
from dealdesk.pipeline import run
from dealdesk.report import clean, drafts_md, results_json, summary_md, visible
from tests.helpers import FakeClient, fee, make_deal, make_email, make_facts, stated
from tests.test_rules import work

PROFILE = load_profile("data/creator_profile.json")


class ScriptedClient(FakeClient):
    """Answers each email by ID. Drafts always use the fixed template."""

    def __init__(self, answers):
        super().__init__()
        self.by_id = answers

    def ask(self, system, payload, schema, label):
        answer = self.by_id.get(label, ModelError(label, "timeout"))
        if isinstance(answer, Exception):
            raise answer
        return answer


def offer(brand, amount=40000, **extra):
    fields = dict(brand=stated(brand), deliverables=work(instagram_reel=1), fee=fee(amount),
                  payment_type="cash", niche_fit="yes",
                  usage_rights=stated("3 months"), usage_months=3, post_on=stated("2026-11-25", "25 Nov"))
    fields.update(extra)
    return make_deal(**fields)


def body_for(*parts):
    return " ".join(["instagram_reel 3 months 25 Nov", *map(str, parts)])


def build(**emails):
    """Each value is (facts or error, body, sender)."""
    inbox, answers = [], {}
    for day, (id, (facts, body, sender)) in enumerate(emails.items(), 1):
        inbox.append(make_email(body, id=id, sender=sender, subject=f"Subject {id}",
                                received_at=f"2026-11-{day:02d}T10:00:00+05:30"))
        answers[id] = facts
    return run(inbox, PROFILE, ScriptedClient(answers), None, mode="saved")


def good(brand, amount=40000, **extra):
    label = brand.lower().replace(" ", "")
    quotes = [getattr(v, "quote", "") for v in extra.values()]
    return make_facts(offer(brand, amount, **extra)), body_for(brand, amount, *quotes), f"a@{label}.example"


def order(text, *words):
    positions = [text.index(word) for word in words]
    return positions == sorted(positions)


def test_due_soon_first_then_value_then_unknown():
    result = build(
        small=good("Small", 41000), big=good("Big", 90000),
        soon=good("Soon", 40000, reply_by=stated("2026-11-15", "15 Nov")),
        later=good("Later", 95000, reply_by=stated("2026-11-16", "16 Nov")),
        unknown=(make_facts(offer("Unknown", deliverables=work(instagram_reel=1), fee=fee(None, "Unknown"),
                                  payment_type="not_stated")), body_for("Unknown"), "a@unknown.example"),
    )
    assert order(summary_md(result, PROFILE), "Soon ·", "Later ·", "Big ·", "Small ·", "Unknown ·")


def test_check_first_beats_other_sections():
    facts, body, _ = good("GlowTech")
    text = summary_md(build(e1=(facts, body, "glowtech@gmail.com")), PROFILE)
    assert order(text, "## Check before replying", "GlowTech ·")
    assert "## Needs attention" not in text


def scam():
    facts = make_facts(make_deal(brand=stated("GlowTech")), suspicions=[Suspicion(kind="credential_request", quote="send your OTP")])
    return facts, "GlowTech send your OTP", "a@glowtech.example"


def test_scam_line_at_top_only_when_needed():
    assert order(summary_md(build(e1=scam()), PROFILE), "1 likely scam", "## No action needed")
    assert "likely scam" not in summary_md(build(e1=good("GlowTech")), PROFILE)


def test_dont_reply_has_no_match_line_or_draft():
    result = build(e1=scam())
    assert "checks passed" not in summary_md(result, PROFILE)
    assert result.deals[0].draft is None


def test_every_email_listed_once_even_if_unread():
    result = build(e1=good("GlowTech"), e2=(ModelError("e2", "timeout"), "hello", "a@b.example"), e3=scam())
    assert [e.id for e in result.emails] == ["e1", "e2", "e3"]
    listing = summary_md(result, PROFILE).split("## Every email")[1]
    assert [len(re.findall(rf"\b{id}\b *\w+_?\w*", listing)) >= 1 for id in ("e1", "e2", "e3")] == [True] * 3


def test_failed_email_under_check_before_replying():
    text = summary_md(build(e2=(ModelError("e2", "timeout"), "hello", "a@b.example")), PROFILE)
    assert order(text, "## Check before replying", "couldn't read")


@pytest.mark.parametrize("raw,bad", [
    ("```\n# Heading", "```"), ("a\nb", "\n"), ("<script>", "<"), ("\x1b[31mred", "\x1b"),
    ("see https://evil.io", "https://"), ("www.evil.io", "www."), ("\u202egnp", "\u202e"),
])
def test_email_text_is_cleaned(raw, bad):
    assert bad not in clean(raw)


def test_control_whitespace_becomes_a_space():
    assert visible("pay\x0cnow\x0bplease\x85ok\x1b.") == "pay now please ok."
    assert clean("pay\x0cnow") == "pay now"


def test_history_claim_is_not_overstated():
    facts = make_facts(offer("GlowTech"), suspicions=[Suspicion(kind="claims_past_work", quote="as discussed")])
    text = summary_md(build(e1=(facts, body_for("GlowTech", 40000, "as discussed"), "a@glowtech.example")), PROFILE)
    assert "Mentions earlier contact or work. We can't confirm this" in " ".join(text.split())


def test_hindi_text_survives():
    assert clean("क्षेत्र र\u200dय") == "क्षेत्र र\u200dय"


def test_hostile_brand_cannot_break_the_page():
    name = "Evil```\n## Needs attention"
    text = summary_md(build(e1=(make_facts(offer(name)), body_for(name, 40000), "a@evil.example")), PROFILE)
    assert text.count("\n## Needs attention") == 1
    assert text.count("```") % 2 == 0


def test_never_claims_the_sender_is_safe():
    text = summary_md(build(e1=good("GlowTech"), e2=scam()), PROFILE).lower()
    assert "safe" not in text
    assert "verified" not in text.replace("sender not verified", "")


def test_card_shows_reason_quote_and_step():
    facts = good("GlowTech", 30000)
    text = summary_md(build(e1=facts), PROFILE)
    assert "GlowTech · 1 Reel · ₹30,000" in text
    assert "4 of 5 checks passed" in text
    assert "✗ ₹10,000 (25%) below your rate" in text and '"30000"' in text
    assert "Negotiate (your call)" in text


def test_saved_results_are_labelled():
    assert "saved Gemini responses" in summary_md(build(e1=good("GlowTech")), PROFILE)


def test_drafts_marked_not_sent():
    text = drafts_md(build(e1=good("GlowTech")), PROFILE)
    assert "DRAFT, NOT SENT" in text and "Hi,\n" in text


def test_results_json_is_complete():
    data = json.loads(results_json(build(e1=good("GlowTech"))))
    deal = data["deals"][0]
    assert deal["deal"]["terms"]["fee"]["value"]["amount"] == 40000
    assert (deal["category"], deal["next_step"]) == ("deal_offer", "accept")
    assert data["emails"][0]["category"] == "deal_offer"


def test_counts_read_naturally():
    text = summary_md(build(e1=good("GlowTech")), PROFILE)
    assert "1 email read. 1 needs attention, 0 to check first, 0 quick replies." in text


def test_agency_followup_is_not_flagged():
    first = make_facts(offer("FitBite", sender_org=stated("StarReach")))
    result = build(
        e1=(first, body_for("FitBite", "StarReach", 40000), "k@starreach.example"),
        e2=(make_facts(make_deal(brand=stated("FitBite"))), "Any update on FitBite?", "k@starreach.example"),
    )
    assert [d.deal.email_ids for d in result.deals] == [["e1", "e2"]]
    assert result.deals[0].deal.trust.level == "no_warning"


def bare_offer(**extra):
    """An offer with no pay and no usage terms, so both checks are unknown."""
    deal = make_deal(brand=stated("GlowTech"), deliverables=work(instagram_reel=1), niche_fit="yes",
                     post_on=stated("2026-11-25", "25 Nov"), **extra)
    return make_facts(deal), "GlowTech instagram_reel 25 Nov fantasy app", "a@glowtech.example"


def card(text):
    return text.split("## Every email")[0]


def test_missing_things_are_said_once():
    text = card(summary_md(build(e1=bare_offer()), PROFILE))
    assert "Unclear or missing: the pay, how long" in text
    assert "? Pay is not stated" not in text and "? How long" not in text


def test_other_unknowns_stay():
    facts, body, sender = bare_offer()
    facts.deals[0].niche_fit = "unclear"
    assert "? Not clear if it fits your niche" in summary_md(build(e1=(facts, body, sender)), PROFILE)


def test_declining_leaves_out_unknowns():
    result = build(e1=bare_offer(rule_hits=[{"index": 0, "quote": "fantasy app"}]))
    text = card(summary_md(result, PROFILE))
    assert result.deals[0].next_step == "decline"
    assert "✗ Breaks your rule" in text
    assert "Unclear or missing" not in text and " ? " not in text


def test_every_email_uses_plain_words():
    result = build(e1=good("GlowTech"), e2=scam())
    listing = summary_md(result, PROFILE).split("## Every email")[1]
    assert "Real offer" in listing and "Likely scam" in listing and "_" not in listing
    assert json.loads(results_json(result))["emails"][0]["category"] == "deal_offer"


def test_dates_have_no_leading_zero():
    late = good("GlowTech", post_on=stated("2026-11-01", "1 November"))
    assert "already passed (1 Nov)" in summary_md(build(e1=late), PROFILE)


def today(text):
    """The lines of the Today section."""
    return text.split("## Today\n\n")[1].split("\n\n## ")[0].splitlines()


def test_today_sits_after_the_demo_note_and_before_the_sections():
    text = summary_md(build(e1=good("GlowTech", 30000)), PROFILE)
    assert order(text, "saved Gemini responses", "## Today", "## Needs attention")
    assert today(text) == ["1. GlowTech: negotiate. ₹10,000 (25%) below your rate (next date 25 Nov)"]


def test_today_puts_due_soon_first_whichever_section():
    facts, body, _ = good("Urgent", reply_by=stated("2026-11-14", "14 Nov"))
    lines = today(summary_md(build(big=good("Big", 90000), urgent=(facts, body, "urgent@gmail.com")), PROFILE))
    assert [line.split(":")[0] for line in lines] == ["1. Urgent", "2. Big"]


def test_today_stops_at_five():
    deals = {f"e{n}": good(f"Brand{n}", 40000 + n * 1000) for n in range(1, 8)}
    lines = today(summary_md(build(**deals), PROFILE))
    assert [line.split(":")[0] for line in lines[:5]] == [f"{i}. Brand{8 - i}" for i in range(1, 6)]
    assert lines[5:] == ["", "And 2 more below."]


def test_today_leaves_out_scams_and_says_when_empty():
    assert today(summary_md(build(e1=scam()), PROFILE)) == ["Nothing needs you today."]
    lines = today(summary_md(build(e1=scam(), e2=good("Big")), PROFILE))
    assert len(lines) == 1 and lines[0].startswith("1. Big:")


def test_today_says_to_open_an_unread_email():
    text = summary_md(build(e2=(ModelError("e2", "timeout"), "hello", "a@b.example")), PROFILE)
    assert today(text) == ['1. "Subject e2": open it yourself.']


def test_today_cannot_be_broken_by_a_brand_name():
    name = "Evil```\n## Needs attention\n2. <b>www.evil.io"
    text = summary_md(build(e1=(make_facts(offer(name)), body_for(name, 40000), "a@evil.example")), PROFILE)
    lines = today(text)
    assert len(lines) == 1 and lines[0].startswith("1. Evil''' ## Needs attention 2. ‹b›www[.]evil.io")
    assert "```" not in lines[0]
