"""Decide how careful to be with a sender.

The model may report warning signs, which can only lower trust. Nothing the
model says can raise it, so a clever email can't talk its way to a good level.
"""

import re
import unicodedata
from collections.abc import Collection

from dealdesk.models import Email, EmailFacts, Fact, Flag, Trust
from dealdesk.verify import quote_found

AGENCY_NOTE = "Agency link not confirmed"
UNUSUALLY_HIGH_FEE = 3.0  # times the creator's own rate

ADDRESS = re.compile(r"<?[^<>\s]+@[^<>\s]+>?")

FREE_EMAIL = {
    "gmail", "googlemail", "yahoo", "ymail", "outlook", "hotmail", "live", "icloud",
    "proton", "protonmail", "rediffmail", "aol", "gmx", "zohomail",
}
SHARED_ENDINGS = {"co", "com", "net", "org", "gov", "ac", "edu"}  # as in ".co.in"

# Letters from other alphabets that look like Latin ones.
FOREIGN_LETTERS = str.maketrans("аеорсухіјѕкмтвнԁɡοαντρκ", "aeopcyxijskmtbhdgoavtpk")

HARD = {
    "credential_request": ("credential_request", "Asks for a password or login code"),
    "outside_login": ("credential_request", "Asks you to sign in through an outside link"),
    "suspicious_file": ("suspicious_file", "Wants you to open a program or locked file"),
    "overpayment": ("asks_for_payment", "Asks you to send money back or pass it on"),
}
SOFT = {
    "sensitive_info_request": ("sensitive_info_request", "Asks for ID or bank details"),
    "pressure": ("pressure", "Pushes you to decide quickly"),
    "claims_past_work": (
        "unverified_history", "Says you've worked together. We can't confirm this"),
    "ai_instruction": ("ai_instruction", "Contains text that tries to instruct an AI"),
}


def registered_domain(sender: str) -> str:
    """The domain someone had to register: "x@mail.brand.co.in" gives "brand.co.in"."""
    domains = re.findall(r"@([\w.-]+)", sender)
    if not domains:
        return ""
    parts = domains[-1].strip(".").lower().split(".")
    shared = len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in SHARED_ENDINGS
    return ".".join(parts[-3:] if shared else parts[-2:])


def domain_label(sender: str) -> str:
    """The name part of that domain: "x@mail.brand.co.in" gives "brand"."""
    label = registered_domain(sender).split(".")[0]
    if label.startswith("xn--"):
        try:
            label = label.encode("ascii").decode("idna")
        except UnicodeError:
            pass
    return label


def _letters(text: str) -> str:
    return re.sub(r"[\W_]", "", text.casefold())


def _skeleton(text: str) -> str:
    """Make characters that look the same become the same."""
    text = unicodedata.normalize("NFKD", _letters(text).translate(FOREIGN_LETTERS))
    text = "".join(c for c in text if not unicodedata.combining(c))
    for lookalike, real in (("rn", "m"), ("vv", "w"), ("0", "o"), ("1", "l"), ("i", "l")):
        text = text.replace(lookalike, real)
    return text


def is_lookalike(label: str, brand: str) -> bool:
    """True if the domain only looks like the brand, such as "rnicrosoft"."""
    name, real = _letters(label), _letters(brand)
    if len(real) < 3 or name.startswith(real):
        return False
    return _skeleton(name).startswith(_skeleton(real))


def _belongs_to(label: str, name: str) -> bool:
    """Does the domain equal the name, or its first words ("glow" for "Glow Tech")?"""
    words = re.findall(r"[^\W_]+", name.casefold())
    beginnings = {"".join(words[:n]) for n in range(1, len(words) + 1)}
    return _letters(label) in beginnings


def _names(facts: EmailFacts, field: str) -> list[str]:
    found: list[Fact] = [getattr(deal, field) for deal in facts.deals]
    return [f.value for f in found if f.value and not f.check_this]


def assess(
    email: Email, facts: EmailFacts, fee_ratio: float | None, known_agencies: Collection[str] = ()
) -> Trust:
    """known_agencies: domains whose agency was named in an earlier email."""
    label = domain_label(email.sender)
    brands = _names(facts, "brand")
    # An agency must be named in the message. Its own address doesn't explain itself.
    display_name = ADDRESS.sub(" ", email.sender)
    message = f"{display_name}\n{email.subject}\n{email.body}"
    agencies = [name for name in _names(facts, "sender_org") if quote_found(name, message)]

    hard: list[Flag] = []
    soft: list[Flag] = []
    notes: list[str] = []

    # Also compare with every word in the message, so this works even when the
    # model reports no brand.
    words = re.findall(r"[^\W\d_]{4,}", message)
    copied = next((n for n in brands + agencies + words if is_lookalike(label, n)), None)
    from_brand = any(_belongs_to(label, brand) for brand in brands)
    from_agency = (registered_domain(email.sender) in known_agencies
                   or any(_belongs_to(label, agency) for agency in agencies))
    if copied:
        hard.append(Flag(
            code="lookalike_domain",
            reason=f'The address uses "{label}", which only looks like {copied}'))
    elif label in FREE_EMAIL:
        soft.append(Flag(
            code="free_email_sender", reason="Writes from a free email address, not a company one"))
    elif from_agency and not from_brand:
        notes.append(AGENCY_NOTE)
    elif brands and not from_brand:
        soft.append(Flag(
            code="domain_mismatch",
            reason=f'The address ("{label}") doesn\'t match {brands[0]}, and nothing explains why'))
    identity_doubtful = not (from_brand or from_agency) or copied is not None

    for suspicion in facts.suspicions:
        if suspicion.kind in HARD:
            code, reason = HARD[suspicion.kind]
            hard.append(Flag(code=code, reason=reason, quote=suspicion.quote))
        elif suspicion.kind in SOFT:
            code, reason = SOFT[suspicion.kind]
            soft.append(Flag(code=code, reason=reason, quote=suspicion.quote))
        else:
            flag = Flag(code="asks_for_payment", reason="Wants you to pay", quote=suspicion.quote)
            (hard if identity_doubtful else soft).append(flag)

    if fee_ratio is not None and fee_ratio > UNUSUALLY_HIGH_FEE:
        soft.append(Flag(
            code="fee_unusually_high", reason=f"Offers {fee_ratio:.1f} times your usual rate"))
    if facts.suggested_category == "scam_or_phishing" and not hard:
        soft.append(Flag(code="suspected_scam", reason=facts.reason, quote=facts.reason_quote))

    level = "dont_reply" if hard else "check_first" if soft else "no_warning"
    return Trust(level=level, flags=hard + soft, notes=notes)
