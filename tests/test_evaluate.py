import json

import pytest

from dealdesk import cli
from dealdesk.evaluate import (
    Label, baseline_category, check_labels, eval_report_md, field_outcome, score, wilson,
)
from tests.helpers import make_email
from tests.test_report import build, good, offer, scam
from tests.helpers import fee, make_facts, stated


def label(id, category="deal_offer", **fields):
    base = dict(deal_group=id, brand="GlowTech", platform="none", deliverables="1 reel", fee="40000",
                currency="INR", payment_type="cash", deadline="2026-11-25", usage_rights="3 months",
                expected_flags=[], next_step="accept", reason="", unsure_about="")
    return Label(**{**base, "id": id, "category": category, **fields})


def test_wilson():
    low, high = wilson(11, 15)
    assert (round(low, 2), round(high, 2)) == (0.48, 0.89)
    assert round(wilson(15, 15)[0], 2) == 0.80


def test_unfinished_labels_block_scoring():
    labels = [label("e1", category=""), label("e2", category="deal"), label("e3", next_step="maybe"),
              label("e4", expected_flags=["typo_flag"]), label("e9")]
    problems = "\n".join(check_labels(labels, ["e1", "e2", "e3", "e4", "e5"]))
    for id in ("e1", "e2", "e3", "e4", "e5", "e9"):
        assert id in problems


def test_good_labels_have_no_problems():
    assert check_labels([label("e1")], ["e1"]) == []


@pytest.mark.parametrize("expected,got,want", [
    ("40000", 40000, "correct"), ("none", None, "correctly blank"), ("40000", None, "missing"),
    ("none", 40000, "invented"), ("40000", 30000, "wrong"),
    ("40k", 40000, "correct"), ("₹40,000", 40000, "correct"), ("", None, "correctly blank"),
])
def test_fee_outcomes(expected, got, want):
    assert field_outcome("fee", expected, got) == want


@pytest.mark.parametrize("field,expected,got,want", [
    ("brand", "Glowtech", "GlowTech India Pvt Ltd", "correct"),
    ("platform", "Instagram", "instagram", "correct"),
    ("platform", "instagram, youtube", "Instagram", "wrong"),
    ("deliverables", "1 reel, 2 stories", {"instagram_reel": 1, "instagram_story": 2}, "correct"),
    ("deliverables", "one dedicated YouTube video", {"youtube_dedicated_video": 1}, "correct"),
    ("deliverables", "1 reel", {"instagram_reel": 2}, "wrong"),
    ("usage_rights", "6 months paid ads", "for six months", "correct"),
    ("usage_rights", "perpetual", "rights forever", "correct"),
    ("usage_rights", "3 months", "6 months", "wrong"),
    ("currency", "usd", "USD", "correct"),
])
def test_other_field_outcomes(field, expected, got, want):
    assert field_outcome(field, expected, got) == want


def test_strict_and_lenient_scores():
    result = build(e1=good("GlowTech"), e2=good("FitBite"))
    labels = [label("e1", category="needs_more_info", unsure_about="deal_offer"), label("e2", category="spam")]
    scores = score(result, labels)
    assert (scores.category_correct, scores.category_lenient) == (0, 1)
    assert [m.id for m in scores.category_misses] == ["e1", "e2"]


def test_wrong_merges_and_splits_listed():
    result = build(e1=good("GlowTech"), e2=good("GlowTech"), e3=good("FitBite"), e4=good("Zed"))
    labels = [label("e1", deal_group="a"), label("e2", deal_group="b"),
              label("e3", deal_group="c"), label("e4", deal_group="c")]
    scores = score(result, labels)
    assert scores.wrong_merges == [("e1", "e2")]
    assert scores.wrong_splits == [("e3", "e4")]


def test_no_group_means_never_the_same_deal():
    labels = [label("e1", deal_group="none"), label("e2", deal_group="none")]
    assert score(build(e1=good("GlowTech"), e2=good("FitBite")), labels).wrong_splits == []


def test_flags_caught_missed_and_false():
    result = build(e1=good("GlowTech", 30000))
    scores = score(result, [label("e1", fee="30000", expected_flags=["pressure"], next_step="negotiate")])
    assert scores.flags_caught == []
    assert [(m.id, m.expected) for m in scores.flags_missed] == [("e1", "pressure")]
    assert [(m.id, m.got) for m in scores.flags_false] == [("e1", "below_rate")]


def test_next_step_scored_once_per_deal():
    result = build(e1=good("GlowTech"), e2=good("GlowTech"))
    scores = score(result, [label("e1", deal_group="a"), label("e2", deal_group="a", next_step="decline")])
    assert (scores.steps_total, scores.steps_correct) == (1, 0)


def test_critical_errors():
    hidden = score(build(e1=scam()), [label("e1")]).critical
    missed = score(build(e1=good("GlowTech")), [label("e1", category="scam_or_phishing")]).critical
    invented = score(build(e1=good("GlowTech")), [label("e1", fee="none")]).critical
    assert "real deal" in hidden[0] and "scam" in missed[0] and "fee" in invented[0]


def test_report_shows_every_miss_and_the_range():
    result = build(e1=good("GlowTech"), e2=good("FitBite"))
    scores = score(result, [label("e1", category="spam"), label("e2", brand="Other")])
    text = eval_report_md(scores, baseline_correct=1, mode="saved")
    assert "1/2" in text and "9% to 91%" in text
    assert "e1" in text and "FitBite" in text


@pytest.mark.parametrize("body,want", [
    ("Please share your OTP to verify", "scam_or_phishing"),
    ("We offer ₹20,000 for one reel", "deal_offer"),
    ("Would you like to collaborate with our brand?", "needs_more_info"),
    ("Buy SEO backlinks, unsubscribe here", "spam"),
    ("Promote our betting app for ₹50,000", "not_a_fit"),
])
def test_baseline(body, want):
    assert baseline_category(make_email(body)) == want


def test_evaluate_command_refuses_unfinished_labels(tmp_path, capsys):
    inbox = [{"id": "e1", "from": "a@b.example", "subject": "s", "body": "b", "received_at": "2026-11-10T09:00:00+05:30"}]
    (tmp_path / "inbox.json").write_text(json.dumps(inbox))
    (tmp_path / "labels.json").write_text(json.dumps([label("e1", category="").model_dump()]))
    code = cli.main(["evaluate", "--inbox", str(tmp_path / "inbox.json"), "--labels", str(tmp_path / "labels.json"),
                     "--saved", str(tmp_path)])
    assert code == 1 and "e1" in capsys.readouterr().err
