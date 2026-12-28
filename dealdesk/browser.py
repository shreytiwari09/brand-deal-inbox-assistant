"""Run the same steps inside the web page, on the visitor's own key.

The page's worker does the HTTP request, so the key never reaches Python.
"""

import json
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import Executor
from pathlib import Path
from types import SimpleNamespace

from pydantic import ValidationError

from dealdesk.llm import BACKUP_MODEL, MODEL, TEMPORARY_CODES, GeminiClient, KeyRejected
from dealdesk.loading import load_inbox, load_profile
from dealdesk.models import Email, Profile
from dealdesk.pipeline import run
from dealdesk.web import page_json

Send = Callable[[str], tuple[int, str]]  # The request body in; the status and response text out.
Progress = Callable[[str, int, int], None]  # "reading" or "deciding", how many done, out of how many.


class BrowserError(Exception):
    """A message that is safe to show on the page."""


class HttpError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"Gemini returned HTTP {status}")
        self.status_code, self.body = status, body  # The body only tells a bad key apart; it is never shown.


class _Sdk:
    """Stands in for google-genai, which the page doesn't load."""

    def __init__(self, send: Send):
        self.send, self.interactions = send, self
        self.answered = False
        self.failure: int | None = None  # The last temporary failure: an HTTP status, or 0 for no connection.

    def create(self, **request) -> SimpleNamespace:
        try:
            status, text = self.send(json.dumps(request))
            data = json.loads(text) if status == 200 else None
        except Exception:
            self.failure = 0
            raise ConnectionError("No usable answer from Gemini") from None
        if status == 0:
            self.failure = 0
            raise ConnectionError("No connection to Gemini")
        if status != 200:
            self.failure = status if status in TEMPORARY_CODES else None
            raise HttpError(status, text)
        self.answered = True
        usage = data.get("usage") or {}
        tokens = ("total_input_tokens", "total_output_tokens", "total_thought_tokens")
        return SimpleNamespace(
            status=data.get("status"), output_text=_output_text(data.get("steps") or []),
            usage=SimpleNamespace(**{name: usage.get(name) for name in tokens}),
        )


def _output_text(steps: list[dict]) -> str:
    """The trailing run of the model's text, as google-genai builds `output_text`."""
    parts: list[str] = []
    for step in reversed(steps):
        kind = step.get("type")
        if kind == "user_input":
            break
        if kind == "thought":
            continue
        if kind != "model_output":
            if parts:
                break
            continue
        for item in reversed(step.get("content") or []):
            if item.get("type") == "text":
                parts.append(item.get("text") or "")
            elif parts:
                return "".join(reversed(parts))
    return "".join(reversed(parts))


def _no_answer(failure: int) -> str:
    if failure == 429:
        return "Gemini says this key has reached its limit. Wait a few minutes, or check the key's quota."
    if failure == 0:
        return "Couldn't reach Gemini. Check your internet connection and try again."
    return "Gemini is busy or not working right now. Please try again in a few minutes."


class _Serial(Executor):
    """The browser can't start threads, so calls run one at a time, and each one is reported."""

    def __init__(self, stage: str, progress: Progress, sdk: _Sdk):
        self.stage, self.progress, self.sdk = stage, progress, sdk

    def map(self, function, items):
        items = list(items)
        self.progress(self.stage, 0, len(items))
        for done, item in enumerate(items, 1):
            result = function(item)
            # If the first email got no answer after every retry, the rest would only wait as long.
            if not self.sdk.answered and self.sdk.failure is not None:
                raise BrowserError(_no_answer(self.sdk.failure))
            self.progress(self.stage, done, len(items))
            yield result


def _field(error: ValidationError) -> str:
    """Where the problem is, without repeating what was typed."""
    return ".".join(str(part) for part in error.errors()[0]["loc"]) or "its contents"


def _parse(text: str, kind: type, name: str):
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if not isinstance(value, kind):
        raise BrowserError(f"The {name} couldn't be read. Check that it is valid JSON.")
    return value


def _emails(text: str, path: Path) -> list[Email]:
    for number, item in enumerate(_parse(text, list, "emails"), 1):
        try:
            Email.model_validate(item)
        except ValidationError as error:
            raise BrowserError(f"Email {number} has a missing or wrong field: {_field(error)}.") from None
    path.write_text(text, encoding="utf-8")
    try:
        inbox = load_inbox(path)
    except ValueError as error:
        raise BrowserError(f"{str(error)[:150]}.") from None
    if not inbox:
        raise BrowserError("Add at least one email.")
    return inbox


def _profile(text: str, path: Path) -> Profile:
    _parse(text, dict, "profile")
    path.write_text(text, encoding="utf-8")
    try:
        profile = load_profile(path)
    except ValidationError as error:
        raise BrowserError(f"The profile has a missing or wrong field: {_field(error)}.") from None
    if not profile.name.strip():
        raise BrowserError("The profile needs a name.")
    if "@" not in profile.email:
        raise BrowserError("The profile needs an email address, so it can be hidden from Gemini.")
    for key, account, count in (("instagram", "handle", "followers"), ("youtube", "channel", "subscribers")):
        platform = profile.platforms.get(key)
        if platform is not None and not (account in platform and isinstance(platform.get(count), int)):
            raise BrowserError(f"In the profile's platforms, {key} needs a {account} and a number of {count}.")
    return profile


def assess(
    inbox_json: str, profile_json: str, send: Send, progress: Progress,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Assess the emails and return the page's data. Raises BrowserError with a plain message."""
    sdk = _Sdk(send)
    stages = iter(("reading", "deciding"))
    with tempfile.TemporaryDirectory() as folder:  # In the browser this is memory only.
        inbox = _emails(inbox_json, Path(folder) / "inbox.json")
        profile = _profile(profile_json, Path(folder) / "profile.json")
        client = GeminiClient(MODEL, Path(folder) / "answers", sdk, sleep=sleep, backup=BACKUP_MODEL)
        try:
            result = run(inbox, profile, client, None, mode="live",
                         executor=lambda workers: _Serial(next(stages), progress, sdk))
        except KeyRejected:
            raise BrowserError("Gemini didn't accept that API key. Check it and try again.") from None
        if all(email.facts is None for email in result.emails):
            raise BrowserError("Gemini couldn't read any of your emails. Please try again in a few minutes.")
        return page_json(result, profile, inbox)


def reply(inbox_json: str, profile_json: str, send: Send, progress: Progress) -> str:
    """What the worker calls: JSON holding either the page's data or a message. Nothing else gets out."""
    try:
        return json.dumps({"page": assess(inbox_json, profile_json, send, progress)})
    except BrowserError as error:
        return json.dumps({"error": str(error)})
    except Exception as error:
        return json.dumps({"error": f"Something went wrong while assessing the emails ({type(error).__name__})."})
