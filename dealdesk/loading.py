"""Load the input files, separate old quoted text, and hide private details."""

import json
import re
from collections import Counter
from pathlib import Path

from dealdesk.models import Email, Profile

EMAIL_MASK = "[OWN_EMAIL]"
PHONE_MASK = "[OWN_PHONE]"

HISTORY_START = re.compile(
    r"^(?:On .{1,200} wrote:|-+ ?Original Message ?-+)\s*$",
    re.IGNORECASE,
)


class PrivateDataError(Exception):
    """Private details were about to be sent to the model."""


def load_profile(path: str | Path) -> Profile:
    return Profile.model_validate_json(Path(path).read_text(encoding="utf-8"))


def load_inbox(path: str | Path) -> list[Email]:
    """Return the emails, oldest first."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    emails = [Email.model_validate(item) for item in raw]
    repeated = [id for id, count in Counter(e.id for e in emails).items() if count > 1]
    if repeated:
        raise ValueError(f"Duplicate email IDs: {', '.join(repeated)}")
    return sorted(emails, key=lambda e: e.received_at)


def split_quoted(body: str) -> tuple[str, str]:
    """Split a reply into (new text, older quoted text).

    Without this, an old fee quoted in a reply could look like a new offer.
    """
    lines = body.splitlines()
    new: list[str] = []
    old: list[str] = []
    for position, line in enumerate(lines):
        if HISTORY_START.match(line.strip()):
            old.append(line)
            following = lines[position + 1 :]
            if not any(later.lstrip().startswith(">") for later in following):
                old.extend(following)
                break
        elif line.lstrip().startswith(">"):
            old.append(line)
        else:
            new.append(line)
    return "\n".join(new).strip(), "\n".join(old).strip()


def _email_pattern(own_email: str) -> re.Pattern[str]:
    # %40 is how "@" appears inside links.
    address = re.escape(own_email).replace("@", "(?:@|%40)")
    return re.compile(rf"(?<![\w.+-]){address}(?!\.?\w)", re.IGNORECASE)


def _phone_pattern(own_phone: str) -> re.Pattern[str]:
    digits = re.sub(r"\D", "", own_phone)[-10:]
    if len(digits) < 10:
        raise ValueError("OWN_PHONE must have at least 10 digits")
    gap = r"[\s\-.()]*"
    prefix = rf"(?:\+\d{{1,3}}{gap}|91{gap}|0)?"
    return re.compile(rf"(?<!\d){prefix}{gap.join(digits)}(?!\d)")


def mask(text: str, own_email: str, own_phone: str | None) -> str:
    """Replace the creator's own email and phone number with placeholders."""
    text = _email_pattern(own_email).sub(EMAIL_MASK, text)
    if own_phone:
        text = _phone_pattern(own_phone).sub(PHONE_MASK, text)
    return text


def assert_masked(payload: str, own_email: str, own_phone: str | None) -> None:
    """Last check before a model call: stop if a private detail is still there."""
    # JSON writes a line break as the two characters "\n", which would
    # otherwise look like part of the word next to it.
    plain = re.sub(r"\\[nrt]", " ", payload)
    if mask(plain, own_email, own_phone) != plain:
        raise PrivateDataError("Private details found in a model request; it was not sent")
