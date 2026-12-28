import json

import pytest

from dealdesk.llm import MissingResponse, ModelError
from dealdesk.loading import load_profile
from dealdesk.reader import read_email
from tests.helpers import FakeClient, fee, make_deal, make_email, make_facts

PROFILE = load_profile("data/creator_profile.json")


def payload_of(client, call=0):
    return client.calls[call][1]


def test_payload_is_json_and_masked():
    client = FakeClient(make_facts())
    email = make_email(f"Hi {PROFILE.email}, call 98765 43210")
    read_email(email, PROFILE, client, "9876543210")
    data = json.loads(payload_of(client))
    assert PROFILE.email not in payload_of(client)
    assert "98765 43210" not in payload_of(client)
    assert "glowtech.example" in data["email"]["from"]


def test_older_text_is_sent_separately():
    client = FakeClient(make_facts())
    read_email(make_email("Now 35k\n\nOn Mon, X wrote:\n> 20k"), PROFILE, client, None)
    sent = json.loads(payload_of(client))["email"]
    assert sent["new_text"] == "Now 35k"
    assert "20k" in sent["older_quoted_text"]


def test_payload_has_only_needed_profile():
    client = FakeClient(make_facts())
    read_email(make_email(), PROFILE, client, None)
    sent = json.loads(payload_of(client))["creator"]
    assert set(sent) == {"niche", "current_exclusivity", "content_rules"}
    assert "40000" not in payload_of(client)


def test_good_answer_needs_one_call():
    client = FakeClient(make_facts(make_deal(fee=fee(20000, "₹20,000"))))
    facts, problems = read_email(make_email("We pay ₹20,000"), PROFILE, client, None)
    assert (facts.deals[0].fee.amount, problems, len(client.calls)) == (20000, [], 1)


def test_bad_quote_retries_once_and_uses_the_better_answer():
    bad = make_facts(make_deal(fee=fee(20000, "invented")))
    good = make_facts(make_deal(fee=fee(20000, "₹20,000")))
    client = FakeClient(bad, good)
    facts, problems = read_email(make_email("We pay ₹20,000"), PROFILE, client, None)
    assert len(client.calls) == 2
    assert problems == [] and not facts.deals[0].fee.check_this


def test_second_bad_answer_stays_marked():
    bad = make_facts(make_deal(fee=fee(20000, "invented")))
    client = FakeClient(bad, bad.model_copy(deep=True))
    facts, problems = read_email(make_email("Hello"), PROFILE, client, None)
    assert len(client.calls) == 2
    assert facts.deals[0].fee.check_this and problems


def test_failed_retry_keeps_first_answer():
    client = FakeClient(make_facts(make_deal(fee=fee(20000, "invented"))), ModelError("e1", "timeout"))
    facts, _ = read_email(make_email("Hello"), PROFILE, client, None)
    assert facts.deals[0].fee.check_this


def test_model_failure_returns_none():
    facts, problems = read_email(make_email(), PROFILE, FakeClient(ModelError("e1", "timeout")), None)
    assert facts is None
    assert "timeout" in problems[0]


def test_missing_saved_answer_is_not_hidden():
    with pytest.raises(MissingResponse):
        read_email(make_email(), PROFILE, FakeClient(MissingResponse("e1")), None)
