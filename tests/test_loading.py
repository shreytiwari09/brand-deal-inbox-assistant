"""Every email here is invented."""

import json
from datetime import date

import pytest

from dealdesk.loading import (
    PrivateDataError,
    assert_masked,
    load_inbox,
    load_profile,
    mask,
    split_quoted,
)

OWN_EMAIL = "riya@x.com"
OWN_PHONE = "+91 98765 43210"


def email(id, received_at="2026-11-10T09:00:00+05:30", subject="Hi", body="Hello"):
    return {
        "id": id,
        "from": "a@brand.example",
        "subject": subject,
        "body": body,
        "received_at": received_at,
    }


@pytest.fixture
def write_inbox(tmp_path):
    def write(*emails):
        path = tmp_path / "inbox.json"
        path.write_text(json.dumps(emails), encoding="utf-8")
        return path

    return write


def test_today_comes_from_profile():
    assert load_profile("data/creator_profile.json").today == date(2026, 11, 12)


def test_profile_keeps_rates_and_rules():
    profile = load_profile("data/creator_profile.json")
    assert profile.base_rates_inr["instagram_reel"] == 40000
    assert profile.current_exclusivity[0].until == date(2027, 1, 31)
    assert len(profile.content_rules) == 3


def test_inbox_sorted_by_time(write_inbox):
    path = write_inbox(
        email("c", "2026-11-12T09:00:00+05:30"),
        email("a", "2026-11-10T09:00:00+05:30"),
        email("b", "2026-11-11T09:00:00+05:30"),
    )
    assert [e.id for e in load_inbox(path)] == ["a", "b", "c"]


def test_empty_body_and_subject_load(write_inbox):
    loaded = load_inbox(write_inbox(email("a", subject="", body="")))[0]
    assert (loaded.subject, loaded.body) == ("", "")


def test_duplicate_ids_rejected(write_inbox):
    with pytest.raises(ValueError, match="dup-1"):
        load_inbox(write_inbox(email("dup-1"), email("dup-1")))


def test_quoted_history_removed():
    new, old = split_quoted("Now 35k.\n\nOn Mon, X wrote:\n> 20k")
    assert new == "Now 35k."
    assert "20k" in old


def test_history_without_arrows_removed():
    new, old = split_quoted("Now 35k.\n\nOn Mon, X wrote:\nWe offer 20k")
    assert new == "Now 35k."
    assert "20k" in old


def test_answers_between_quoted_lines_kept():
    new, _ = split_quoted("On Mon, X wrote:\n> Your fee?\n35k\n> When?\nFriday")
    assert new == "35k\nFriday"


def test_plain_email_unchanged():
    assert split_quoted("Hello\n\nWe pay 20k") == ("Hello\n\nWe pay 20k", "")


def test_masks_email_any_case():
    assert mask("Hi RIYA@x.com.", OWN_EMAIL, None) == "Hi [OWN_EMAIL]."


def test_masks_email_inside_link():
    text = "https://brand.example/?to=riya%40x.com"
    assert mask(text, OWN_EMAIL, None) == "https://brand.example/?to=[OWN_EMAIL]"


def test_similar_email_kept():
    assert mask("priya@x.com", OWN_EMAIL, None) == "priya@x.com"


@pytest.mark.parametrize(
    "written", ["+91 98765 43210", "098765-43210", "9876543210", "919876543210"]
)
def test_masks_phone_formats(written):
    assert mask(f"Call {written} now", OWN_EMAIL, OWN_PHONE) == "Call [OWN_PHONE] now"


def test_other_phones_kept():
    assert mask("Call 91234 56789", OWN_EMAIL, OWN_PHONE) == "Call 91234 56789"


def test_too_short_own_phone_rejected():
    with pytest.raises(ValueError, match="OWN_PHONE"):
        mask("Hi", OWN_EMAIL, "12345")


@pytest.mark.parametrize("private", ["riya@x.com", "98765 43210"])
def test_unmasked_payload_blocked(private):
    payload = json.dumps({"body": f"Hi\n{private}"})
    with pytest.raises(PrivateDataError) as error:
        assert_masked(payload, OWN_EMAIL, OWN_PHONE)
    assert private not in str(error.value)


def test_masked_payload_allowed():
    body = mask("Hi\nriya@x.com or 9876543210", OWN_EMAIL, OWN_PHONE)
    assert_masked(json.dumps({"body": body}), OWN_EMAIL, OWN_PHONE)
