import json
from pathlib import Path

import pytest

from dealdesk import cli
from dealdesk.llm import MODEL, ModelError, ReplayClient
from dealdesk.loading import load_inbox
from dealdesk.models import Suspicion
from dealdesk.pipeline import run
from dealdesk.report import summary_md, why
from dealdesk.web import page_json
from tests.helpers import fee, make_deal, make_email, make_facts, stated
from tests.test_report import PROFILE, ScriptedClient, body_for, offer
from tests.test_rules import work

KINDS = ["problem", "warning", "unknown", "good", "fact"]


def export(*emails):
    """Each value is (facts or error, body, sender, subject)."""
    inbox, answers = [], {}
    for day, (facts, body, sender, subject) in enumerate(emails, 1):
        inbox.append(make_email(body, id=f"e{day}", sender=sender, subject=subject,
                                received_at=f"2026-11-{day:02d}T10:00:00+05:30"))
        answers[f"e{day}"] = facts
    result = run(inbox, PROFILE, ScriptedClient(answers), None, mode="saved")
    return json.loads(page_json(result, PROFILE, inbox))


def one(facts, body, sender="a@glowtech.example", subject="Collab"):
    return export((facts, body, sender, subject))["deals"][0]


def joined(parts):
    return "".join(part["text"] for part in parts)


def marked(parts, id):
    return "".join(part["text"] for part in parts if id in part["findings"])


def finding(deal, start):
    return next(item for item in deal["findings"] if item["text"].startswith(start))


def warned(quote, body, subject="Collab"):
    facts = make_facts(offer("GlowTech"), suspicions=[Suspicion(kind="pressure", quote=quote)])
    return one(facts, body, subject=subject)


def test_top_level_and_an_offer():
    body = body_for("GlowTech", 30000)
    data = export((make_facts(offer("GlowTech", 30000)), body, "a@glowtech.example", "Collab"))
    assert (data["creator"], data["today"], data["emails_read"], data["scam_emails"]) == (
        "Riya", "12 November 2026", 1, 0)
    assert [s["id"] for s in data["sections"]] == ["attention", "check", "quick", "none"]
    deal = data["deals"][0]
    assert (deal["title"], deal["category"], deal["work"], deal["pay"], deal["due"]) == (
        "GlowTech", "Real offer", "1 Reel", "₹30,000", "25 Nov")
    assert (deal["step"], deal["action"], deal["your_call"], deal["passed"]) == ("negotiate", "Negotiate", True, 4)
    assert deal["trust_text"] == "No warning signs found (sender not verified)"
    assert deal["why"] == "₹10,000 (25%) below your rate"
    kinds = [item["kind"] for item in deal["findings"]]
    assert kinds == sorted(kinds, key=KINDS.index)
    assert len({item["id"] for item in deal["findings"]}) == len(kinds)
    assert finding(deal, "Pay: ₹30,000")["kind"] == "fact"
    email = deal["emails"][0]
    assert (email["from"], email["date"], joined(email["body"]), joined(email["subject"])) == (
        "a@glowtech.example", "1 Nov", body, "Collab")
    assert marked(email["body"], finding(deal, "₹10,000")["id"]) == "30000"


def test_overlap_lists_both_findings():
    body = body_for("GlowTech", 40000, "please reply right now today")
    facts = make_facts(offer("GlowTech"), suspicions=[
        Suspicion(kind="pressure", quote="reply right now"),
        Suspicion(kind="sensitive_info_request", quote="right now today")])
    deal = one(facts, body)
    parts = deal["emails"][0]["body"]
    pressure, private = finding(deal, "Pushes")["id"], finding(deal, "Asks for private")["id"]
    assert marked(parts, pressure) == "reply right now"
    assert marked(parts, private) == "right now today"
    assert [p["text"] for p in parts if {pressure, private} <= set(p["findings"])] == ["right now"]
    assert joined(parts) == body


def test_quote_with_other_case_spacing_and_dashes():
    body = body_for("GlowTech", 40000, "Reply  “TODAY” –\nor lose it")
    deal = warned('reply "today" - or', body=body)
    item = finding(deal, "Pushes")
    assert item["quoted"] and marked(deal["emails"][0]["body"], item["id"]) == "Reply  “TODAY” –\nor"


def test_quote_in_subject():
    deal = warned("last chance", body=body_for("GlowTech", 40000), subject="LAST  chance!")
    item = finding(deal, "Pushes")
    assert item["quoted"] and marked(deal["emails"][0]["subject"], item["id"]) == "LAST  chance"


def test_quote_not_found():
    facts = make_facts(make_deal(brand=stated("GlowTech")), suspicions=[Suspicion(kind="pressure", quote="hurry")])
    deal = one(facts, "GlowTech says hello")
    item = finding(deal, "May be a warning sign")
    assert not item["quoted"] and marked(deal["emails"][0]["body"], item["id"]) == ""


def test_own_email_is_masked_everywhere():
    body = body_for("GlowTech", 40000, f"we wrote to {PROFILE.email.upper()} today")
    deal = one(make_facts(offer("GlowTech")), body, subject=f"For {PROFILE.email}")
    assert PROFILE.email not in json.dumps(deal).lower()
    assert "we wrote to [OWN_EMAIL] today" in joined(deal["emails"][0]["body"])
    assert joined(deal["emails"][0]["subject"]) == "For [OWN_EMAIL]"


def test_hostile_text_stays_plain_text():
    name = "<script>alert(1)</script>\u202e"
    body = body_for(name, 40000) + "\r\n\u200b<b>hi</b>\x1b"
    deal = one(make_facts(offer(name)), body, sender="a@evil.example")
    assert deal["title"] == "‹script›alert(1)‹/script›"
    assert joined(deal["emails"][0]["body"]) == body_for("<script>alert(1)</script>", 40000) + "\n<b>hi</b>"
    assert "\u202e" not in json.dumps(deal, ensure_ascii=False)


def test_missing_brand_uses_the_subject():
    facts = make_facts(make_deal(deliverables=work(instagram_reel=1), fee=fee(40000), payment_type="cash"))
    assert one(facts, body_for(40000), subject="Collab?")["title"] == '"Collab?"'


def test_unread_email():
    deal = one(ModelError("e1", "timeout"), "hello")
    assert deal["unread"] and deal["passed"] is None and deal["draft"] is None
    assert (deal["work"], deal["pay"]) == (None, None)
    assert deal["why"] == "I couldn't read this email. Please open it yourself"


def test_scam_has_no_terms_or_draft():
    facts = make_facts(make_deal(brand=stated("GlowTech")),
                       suspicions=[Suspicion(kind="credential_request", quote="send your OTP")])
    deal = one(facts, "GlowTech send your OTP")
    assert (deal["passed"], deal["pay"], deal["draft"], deal["trust"]) == (None, None, None, "dont_reply")
    assert deal["findings"][0]["kind"] == "problem" and deal["category"] == "Likely scam"


def test_decline_has_no_unknown_findings():
    facts = make_facts(offer("GlowTech", usage_rights=make_deal().usage_rights,
                             usage_months=None, rule_hits=[{"index": 0, "quote": "fantasy app"}]))
    deal = one(facts, body_for("GlowTech", 40000, "fantasy app"))
    assert deal["step"] == "decline"
    assert not [item for item in deal["findings"] if item["kind"] == "unknown"]


def test_emails_newest_first():
    data = export((make_facts(offer("GlowTech")), body_for("GlowTech", 40000), "a@glowtech.example", "One"),
                  (make_facts(make_deal(brand=stated("GlowTech"))), "Any news, GlowTech?", "a@glowtech.example", "Two"))
    assert [e["id"] for e in data["deals"][0]["emails"]] == ["e2", "e1"]


def saved_export():
    inbox = load_inbox("data/inbox.json")
    return page_json(run(inbox, PROFILE, ReplayClient(MODEL, "saved"), None, "saved"), PROFILE, inbox)


def test_committed_page_data_is_fresh():
    assert Path("web/src/inbox.json").read_text(encoding="utf-8") == saved_export()


def test_web_command_needs_no_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OWN_PHONE", "")
    target = tmp_path / "page" / "inbox.json"
    assert cli.main(["web", "--web-out", str(target)]) == 0
    assert target.read_text(encoding="utf-8") == saved_export()


def test_unreadable_date_does_not_break_the_export():
    deal = one(make_facts(offer("GlowTech", post_on=stated("soon", "soon"))), body_for("GlowTech", 40000, "soon"))
    assert not [item for item in deal["findings"] if item["text"].startswith("Post")]


def test_why_explains_check_first_over_a_failed_check():
    facts = make_facts(offer("GlowTech", 30000),
                       suspicions=[Suspicion(kind="sensitive_info_request", quote="send your GST")])
    deal = one(facts, body_for("GlowTech", 30000, "send your GST"))
    assert deal["section"] == "check" and deal["findings"][0]["kind"] == "problem"
    assert deal["why"].startswith("Asks for private details")


@pytest.mark.parametrize("missing,why", [
    (("deliverables", "fee"), "They haven't said what they want or what they'll pay"),
    (("deliverables",), "They haven't said what they want"),
    (("fee",), "They haven't said what they'll pay"),
])
def test_why_says_what_is_missing_in_a_sentence(missing, why):
    fields = dict(brand=stated("GlowTech"), deliverables=work(instagram_reel=1), fee=fee(40000),
                  payment_type="cash", niche_fit="yes")
    for name in missing:
        del fields[name]
    if "fee" in missing:
        del fields["payment_type"]
    deal = one(make_facts(make_deal(**fields)), body_for("GlowTech", 40000, "see attached"))
    assert deal["why"] == why
    assert finding(deal, "Unclear or missing") and finding(deal, "Mentions an attachment")


def test_a_problem_beats_the_missing_sentence():
    facts = make_facts(make_deal(brand=stated("GlowTech"), fee=fee(None, "no cash"), payment_type="gifting",
                                 niche_fit="yes"))
    assert one(facts, "GlowTech no cash")["why"] == "No cash, only free products"


def test_unread_email_action():
    assert one(ModelError("e1", "timeout"), "hello")["action"] == "Open it yourself"


def test_why_is_the_reason_the_summary_gives():
    facts = make_facts(offer("GlowTech", 30000))
    result = run([make_email(body_for("GlowTech", 30000), id="e1", sender="a@glowtech.example", subject="Collab",
                             received_at="2026-11-01T10:00:00+05:30")],
                 PROFILE, ScriptedClient({"e1": facts}), None, mode="saved")
    reason = why(result.deals[0], {result.deals[0].deal.id: "GlowTech"})
    assert reason == "₹10,000 (25%) below your rate"
    assert f"GlowTech: negotiate. {reason}" in summary_md(result, PROFILE)


def test_free_products_are_shown_as_the_pay():
    facts = make_facts(make_deal(brand=stated("GlowTech"), fee=fee(None, "no cash"), payment_type="gifting"))
    deal = export((facts, "GlowTech: free kit, no cash", "a@glowtech.example", "Free kit"))["deals"][0]
    assert "Pay: Free products, no cash" in [f["text"] for f in deal["findings"] if f["kind"] == "fact"]


def test_profile_shows_who_is_assessed_and_the_rules_used():
    profile = json.loads(saved_export())["profile"]
    assert (profile["name"], profile["niche"]) == ("Riya Menon", "tech and lifestyle")
    assert profile["audience"] == [
        {"platform": "Instagram", "handle": "@riya.creates", "size": "85,000 followers"},
        {"platform": "YouTube", "handle": "Riya Creates", "size": "41,000 subscribers"},
    ]
    assert profile["rates"][0] == {"name": "Reel", "price": "₹40,000"}
    assert [rate["price"] for rate in profile["rates"]] == ["₹40,000", "₹10,000", "₹60,000", "₹1,50,000"]
    assert profile["rules"] == PROFILE.content_rules
    assert profile["exclusivity"] == [{
        "brand": "Nova Phones", "category": "smartphones", "until": "31 January 2027",
        "terms": "No content for competing smartphone brands until the end date."}]
    assert profile["usage"] == PROFILE.usage_rights_policy


def test_profile_never_carries_her_email_or_phone():
    phone = "+91 98765 43210"
    profile = PROFILE.model_copy(update={"content_rules": [f"Write to {PROFILE.email} or call {phone}."]})
    result = run([], profile, ScriptedClient({}), None, mode="saved")
    text = page_json(result, profile, [], own_phone=phone)
    assert PROFILE.email not in text.lower() and "98765" not in text
    assert set(json.loads(text)["profile"]) == {
        "name", "niche", "audience", "rates", "rules", "exclusivity", "usage"}


def test_arrivals_list_every_email_in_the_order_it_arrived():
    data = export((make_facts(offer("GlowTech")), body_for("GlowTech", 40000), "a@glowtech.example", "One"),
                  (make_facts(offer("Other")), body_for("Other", 40000), "b@other.example", f"For {PROFILE.email}"),
                  (make_facts(make_deal(brand=stated("GlowTech"))), "Any news, GlowTech?", "a@glowtech.example", "Three"))
    glow, other = (next(d["id"] for d in data["deals"] if d["title"] == name) for name in ("GlowTech", "Other"))
    assert data["arrivals"] == [
        {"deal": glow, "subject": "One"}, {"deal": other, "subject": "For [OWN_EMAIL]"},
        {"deal": glow, "subject": "Three"}]
