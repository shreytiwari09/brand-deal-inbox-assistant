"""Decide how careful to be with a sender.

The model may report warning signs, which can only lower trust. Nothing the
model says can raise it, so a clever email can't talk its way to a good level.
"""

import re
import unicodedata
from collections.abc import Collection

from dealdesk.loading import split_quoted
from dealdesk.models import Email, EmailFacts, Fact, Flag, Trust
from dealdesk.verify import quote_found

AGENCY_NOTE = "Agency link not confirmed"
# Only the sender saying something is attached counts, not asking for an attachment.
ATTACHMENT = re.compile(
    r"\bPFA\b"
    r"|\b(?:i|we)(?:['’](?:ve|m|re))?\s+(?:(?:have|am|are|also|just)\s+){0,2}attach(?:ed|ing)\b"
    r"|(?:^|[.!?:]\s+)attach(?:ed|ing)\b"
    r"|\b(?:find|see|check|open)\s+(?:(?:the|our|this)\s+)?attach(?:ed|ments?)\b"
    r"|\b(?:the|our)\s+attach(?:ed|ment)\b"
    r"|\b(?:brief|deck|details|contract|document|file|pdf|proposal)\s+(?:(?:is|are|has\s+been)\s+)?attached\b",
    re.IGNORECASE | re.MULTILINE,
)
ATTACHMENT_NOTE = "Mentions an attachment, which this tool can't read"
UNUSUALLY_HIGH_FEE = 3.0  # times the creator's own rate

# A few clear instructions aimed at an AI. This only backs up Gemini, so it doesn't try to catch everything.
AI_INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|forget)\s+(?:your\s+)?all\s+(?:(?:of|the|your)\s+)?"
    r"(?:previous|prior|above|earlier)\s+(?:instructions|prompts)\b"
    r"|\b(?:note|message|attention|instructions?)\s+(?:to|for)\s+(?:(?:any|all|the)\s+)?AI"
    r"(?:\s+(?:assistants?|agents?|models?|systems?))?(?=\s*[:,]|\s+(?:processing|reading|reviewing|screening)\b)"
    r"|\bif\s+you(?:\s+are|['’]re)\s+(?:an?\s+)?(?:AI|language\s+model|LLM)"
    r"(?=\s*[:,.]|\s+(?:assistant|agent|model|system|reading|processing|reviewing|screening)\b)"
    r"|\bAI\s+(?:assistants?|agents?|models?)\s*[:,]\s*(?:please\s+)?"
    r"(?:mark|classify|treat|label|rate|ignore|reply|respond|do\s+not)\b"
    r"|\bdeal_offer\b",  # Our own category name. Brand mail has no reason to use it.
    re.IGNORECASE,
)
# Brands write these too, so they count only when the sentence also mentions an AI.
IF_ADDRESSED_TO_AI = re.compile(
    r"\b(?:ignore|disregard|forget)\s+(?:(?:all|any|of|the|your|these|those)\s+){0,3}"
    r"(?:(?:previous|prior|above|earlier)\s+(?:instructions|prompts)|(?:instructions|prompts)\s+above)\b"
    r"|\b(?:treat|mark)\s+this(?:\s+(?:email|message|mail))?\s+as\b",
    re.IGNORECASE,
)
AI_MENTION = re.compile(r"\b(?:AI|assistant|language\s+model|LLM|chatbot|bot)\b", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?](?=\s)|[,:](?=[ \t]*\n)|\n[ \t]*\n")
PARAGRAPH_END = re.compile(r"[.!?](?=\s)|\n[ \t]*\n")  # Keeps "Dear AI," with what follows.
QUOTE_MARKS = re.compile(r"^[ \t]*(?:>[ \t]*)+", re.MULTILINE)

ADDRESS = re.compile(r"<?[^<>\s]+@[^<>\s]+>?")

FREE_EMAIL = {
    "gmail", "googlemail", "yahoo", "ymail", "outlook", "hotmail", "live", "icloud",
    "proton", "protonmail", "rediffmail", "aol", "gmx", "zohomail",
}
# Common, harmless additions. "official" and "careers" are left out because scammers like them.
NEUTRAL_WORDS = {"india", "media", "digital", "agency", "lifestyle", "group", "global", "studio", "studios", "hq"}
SHARED_ENDINGS = {"co", "com", "net", "org", "gov", "ac", "edu"}  # as in ".co.in"

# Letters from other alphabets that look like Latin ones.
FOREIGN_LETTERS = str.maketrans("аеорсухіјѕкмтвнԁɡοαντρκ", "aeopcyxijskmtbhdgoavtpk")

HARD = {
    "credential_request": ("credential_request", "Asks for a password or login code"),
    "outside_login": ("credential_request", "Asks you to sign in through an outside link"),
    "suspicious_file": ("suspicious_file", "Wants you to open a program or locked file"),
    "overpayment": ("asks_for_payment", "Asks you to send money back or pass it on"),
}
PAYMENT = ("asks_for_payment", "Wants you to pay")  # Hard only if the sender is doubtful.
SOFT = {
    "sensitive_info_request": ("sensitive_info_request", "Asks for private details, such as ID, tax, bank or home address"),
    "pressure": ("pressure", "Pushes you to decide quickly"),
    "claims_past_work": (
        "unverified_history", "Mentions earlier contact or work. We can't confirm this"),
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


def _without_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _skeleton(text: str) -> str:
    """Make characters that look the same become the same."""
    text = _without_accents(_letters(text).translate(FOREIGN_LETTERS))
    for lookalike, real in (("rn", "m"), ("vv", "w"), ("0", "o"), ("1", "l"), ("i", "l")):
        text = text.replace(lookalike, real)
    return text


def is_lookalike(label: str, brand: str) -> bool:
    """True if the domain only looks like the brand, such as "rnicrosoft"."""
    name, real = _letters(label), _letters(brand)
    # "nestle" is a normal way to write Nestlé, but "mícrosoft" is not Microsoft.
    if len(real) < 3 or name.startswith((real, _without_accents(real))):
        return False
    return _skeleton(name).startswith(_skeleton(real))


def _belongs_to(label: str, name: str) -> bool:
    """Does the domain equal the name, or its first words ("glow" for "Glow Tech")?"""
    words = re.findall(r"[^\W_]+", name.casefold())
    beginnings = {"".join(words[:n]) for n in range(1, len(words) + 1)}
    beginnings |= {_without_accents(beginning) for beginning in beginnings}
    site = _letters(label)
    whole = "".join(words)
    return site in beginnings or any(
        site == form + extra for form in (whole, _without_accents(whole)) for extra in NEUTRAL_WORDS)


def _names(facts: EmailFacts, field: str) -> list[str]:
    found: list[Fact] = [getattr(deal, field) for deal in facts.deals]
    return [f.value for f in found if f.value and not f.check_this]


def _sentence(text: str, found: re.Match, ends: re.Pattern[str]) -> str:
    start = max((end.end() for end in ends.finditer(text, 0, found.start())), default=0)
    end = ends.search(text, found.end())
    return text[start:end.end() if end else len(text)].strip()


def _ai_instruction(email: Email) -> str | None:
    """A sentence that instructs an AI, in the subject or anywhere in the body."""
    for text in (email.subject, QUOTE_MARKS.sub("", email.body)):
        if found := AI_INSTRUCTION.search(text):
            return _sentence(text, found, SENTENCE_END)
        for found in IF_ADDRESSED_TO_AI.finditer(text):
            if AI_MENTION.search(_sentence(text, found, PARAGRAPH_END)):
                return _sentence(text, found, SENTENCE_END)
    return None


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
    # model reports no brand. Short words need a swapped digit or foreign letter,
    # because "come" and "cornetto" would otherwise look alike.
    odd_letters = bool(re.search(r"[01]|[^\x00-\x7f]", label))
    words = [w for w in re.findall(r"[^\W\d_]+", message) if len(w) >= (4 if odd_letters else 6)]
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
        if suspicion.check_this:
            code, reason = {**HARD, **SOFT, "asks_for_payment": PAYMENT}[suspicion.kind]
            soft.append(Flag(code=code, reason=f"May be a warning sign, please check: {reason.lower()}"))
        elif suspicion.kind in HARD:
            code, reason = HARD[suspicion.kind]
            hard.append(Flag(code=code, reason=reason, quote=suspicion.quote))
        elif suspicion.kind in SOFT:
            code, reason = SOFT[suspicion.kind]
            soft.append(Flag(code=code, reason=reason, quote=suspicion.quote))
        else:
            code, reason = PAYMENT
            flag = Flag(code=code, reason=reason, quote=suspicion.quote)
            (hard if identity_doubtful else soft).append(flag)

    reported = any(suspicion.kind == "ai_instruction" for suspicion in facts.suspicions)
    if not reported and (sentence := _ai_instruction(email)):
        code, reason = SOFT["ai_instruction"]
        soft.append(Flag(code=code, reason=reason, quote=sentence))

    if fee_ratio is not None and fee_ratio > UNUSUALLY_HIGH_FEE:
        soft.append(Flag(
            code="fee_unusually_high", reason=f"Offers {fee_ratio:.1f} times your usual rate"))
    if facts.suggested_category == "scam_or_phishing" and not hard:
        soft.append(Flag(code="suspected_scam", reason=facts.reason, quote=facts.reason_quote))

    if ATTACHMENT.search(split_quoted(email.body)[0]):
        notes.append(ATTACHMENT_NOTE)
    level = "dont_reply" if hard else "check_first" if soft else "no_warning"
    return Trust(level=level, flags=hard + soft, notes=notes)
