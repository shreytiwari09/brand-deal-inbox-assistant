"""The page's live engine, with Gemini stood in for by a `send` function."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from dealdesk.browser import BrowserError, assess, reply
from dealdesk.drafts import DraftText
from dealdesk.llm import BACKUP_MODEL, MODEL
from dealdesk.pipeline import run
from tests.helpers import FakeClient, fee, make_deal, make_email, make_facts, stated
from tests.test_report import PROFILE

KEY = "AIzaTestKey123"
SECRET = "RAW-RESPONSE-TEXT"
BODY = "GlowTech would love 1 Instagram reel. Fee 30000."


def email(id="e1", **changes):
    return {"id": id, "received_at": "2026-11-11T10:00:00+05:30", "from": "Asha <asha@glowtech.example>",
            "subject": "Collab", "body": BODY} | changes


def profile(**changes):
    return PROFILE.model_dump(mode="json") | changes


def facts():
    return make_facts(make_deal(brand=stated("GlowTech"), fee=fee(30000), payment_type="cash"))


def answer(text):
    """A response shaped as the interactions endpoint sends it: thought steps, then the model's text."""
    return 200, json.dumps({
        "status": "completed",
        "steps": [
            {"type": "thought", "signature": "x"},
            {"type": "model_output", "content": [{"type": "text", "text": text[:5]},
                                                 {"type": "text", "text": text[5:]}]},
        ],
        "usage": {"total_input_tokens": 10, "total_output_tokens": 5},
    })


def gemini(body):
    request = json.loads(body)
    if "read one email" in request["system_instruction"]:
        return answer(facts().model_dump_json())
    return answer(json.dumps({"text": "Thanks for the offer. Could you send the full terms?"}))


class Send:
    def __init__(self, *failures, then=gemini):
        self.failures, self.then, self.requests = list(failures), then, []

    def __call__(self, body):
        self.requests.append(json.loads(body))
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return failure
        return self.then(body)


def go(send, emails=None, who=None):
    steps, waits = [], []
    page = assess(json.dumps([email()] if emails is None else emails), json.dumps(who or profile()), send,
                  lambda *step: steps.append(step), sleep=waits.append)
    return json.loads(page), steps, waits


def error(send=None, emails=None, who=None, raw_emails=None, raw_profile=None):
    with pytest.raises(BrowserError) as caught:
        assess(raw_emails if raw_emails is not None else json.dumps([email()] if emails is None else emails),
               raw_profile if raw_profile is not None else json.dumps(who or profile()),
               send or Send(), lambda *step: None, sleep=lambda seconds: None)
    return str(caught.value)


def test_returns_the_page_and_reports_progress():
    send = Send()
    second = email("e2", received_at="2026-11-11T11:00:00+05:30")
    page, steps, _ = go(send, [email(), second])
    assert page["emails_read"] == 2 and page["creator"] == "Riya"
    assert page["deals"][0]["pay"] == "₹30,000"
    assert page["deals"][0]["draft"].startswith("Hi")
    assert steps[:3] == [("reading", 0, 2), ("reading", 1, 2), ("reading", 2, 2)]
    total = len(page["deals"])
    assert steps[3:] == [("deciding", done, total) for done in range(total + 1)]
    assert send.requests[0]["model"] == MODEL and send.requests[0]["store"] is False


@pytest.mark.parametrize("failure", [(503, SECRET), OSError(KEY), (0, ""), (200, "not json")])
def test_temporary_failures_are_tried_again(failure):
    page, _, waits = go(Send(failure))
    assert page["deals"][0]["unread"] is False and waits == [5]


@pytest.mark.parametrize("failure", [
    (400, '{"error":{"message":"API key not valid. Please pass a valid API key."}}'),
    (401, SECRET), (403, SECRET),
])
def test_a_rejected_key_stops_at_once(failure):
    send = Send(failure)
    message = error(send, [email(), email("e2")])
    assert "key" in message and len(send.requests) == 1
    assert KEY not in message and SECRET not in message


@pytest.mark.parametrize("failure, words", [
    ((429, SECRET), "limit"), ((500, SECRET), "busy"), (OSError(KEY), "connection"),
])
def test_gives_up_after_one_email_if_gemini_never_answers(failure, words):
    def never(body):
        if isinstance(failure, Exception):
            raise failure
        return failure

    send = Send(then=never)
    message = error(send, [email(), email("e2"), email("e3")])
    assert words in message
    assert [r["model"] for r in send.requests] == [MODEL] * 4 + [BACKUP_MODEL] * 4
    assert KEY not in message and SECRET not in message


def test_every_email_unread_is_an_error():
    message = error(Send(then=lambda body: (400, SECRET)))
    assert "read" in message and SECRET not in message


@pytest.mark.parametrize("changes, words", [
    ({"raw_emails": "[{"}, "emails"),
    ({"raw_emails": "{}"}, "emails"),
    ({"emails": []}, "at least one"),
    ({"emails": [email(), {"id": "e2"}]}, "Email 2"),
    ({"emails": [email(), email()]}, "Duplicate"),
    ({"emails": [email(received_at=SECRET)]}, "received_at"),
    ({"raw_profile": "nope"}, "profile"),
    ({"raw_profile": "[]"}, "profile"),
    ({"who": profile(name=" ")}, "name"),
    ({"who": profile(email="")}, "email"),
    ({"who": profile(today="soon")}, "today"),
    ({"who": profile(platforms={"instagram": {}})}, "platforms"),
])
def test_bad_input_gets_a_short_message_and_no_call(changes, words):
    send = Send()
    message = error(send, **changes)
    assert words in message and len(message) < 200 and SECRET not in message
    assert send.requests == []


def test_reply_wraps_the_page_or_the_message():
    good = json.loads(reply(json.dumps([email()]), json.dumps(profile()), Send(), lambda *step: None))
    assert json.loads(good["page"])["creator"] == "Riya"
    assert "at least one" in json.loads(reply("[]", json.dumps(profile()), Send(), lambda *step: None))["error"]


def test_an_unexpected_failure_gives_no_detail():
    def broken(*step):
        raise RuntimeError(SECRET)

    said = json.loads(reply(json.dumps([email()]), json.dumps(profile()), Send(), broken))
    assert SECRET not in said["error"]


def test_run_takes_an_executor():
    made = []

    def executor(workers):
        made.append(workers)
        return ThreadPoolExecutor(1)

    client = FakeClient(facts(), DraftText(text="Thanks."))
    result = run([make_email(BODY)], PROFILE, client, None, mode="live", executor=executor)
    assert made == [4, 4] and len(result.deals) == 1
