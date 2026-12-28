"""Write the results: a summary for the creator, the drafts, and full data."""

import re
import textwrap
import unicodedata
from datetime import date
from typing import NamedTuple

from dealdesk.models import Deal, Fee, Flag, Profile, Term
from dealdesk.pipeline import DUE_SOON, DealResult, Result
from dealdesk.rules import inr, missing_details, newer_unclear
from dealdesk.trust import HARD, PAYMENT

WIDTH = 88
TODAY_LIMIT = 5
KIND_ORDER = ["problem", "warning", "unknown", "good", "fact"]
INDENT = " " * 7
SECTIONS = [
    ("attention", "Needs attention"), ("check", "Check before replying"),
    ("quick", "Quick replies"), ("none", "No action needed"),
]
FORMATS = {
    "instagram_reel": ("Reel", "Reels"), "instagram_story": ("Story", "Stories"),
    "youtube_integration": ("YouTube integration", "YouTube integrations"),
    "youtube_dedicated_video": ("YouTube video", "YouTube videos"), "other": ("other item", "other items"),
}
TRUST = {
    "dont_reply": "Don't reply", "check_first": "Check first",
    "no_warning": "No warning signs found (sender not verified)",
}
STEPS = {
    "accept": "Accept, if you like it", "negotiate": "Negotiate", "ask_for_details": "Ask for details",
    "decline": "Decline politely", "ignore": "Ignore", "report": "Report it. Don't click, sign in or pay",
}
TERM_NAMES = {
    "fee": "the pay", "deliverables": "the work", "usage_rights": "how they can use your content",
    "reply_by": "the reply date", "deliver_by": "the due date", "post_on": "the posting date",
}
CATEGORIES = {
    "deal_offer": "Real offer", "needs_more_info": "Needs details", "not_a_fit": "Doesn't fit",
    "scam_or_phishing": "Likely scam", "spam": "Spam",
}
HARD_SIGNS = {"lookalike_domain", PAYMENT[0], *(code for code, _ in HARD.values())}
CHECK_TERMS = {"exclusivity": "exclusivity_hits", "content_rules": "rule_hits", "pay": "fee", "usage": "usage_rights"}
JOINERS = {"\u200c", "\u200d"}  # Needed to write some Hindi letters.


class Finding(NamedTuple):
    """One thing to tell the creator. The terminal and the page both show these."""

    kind: str  # problem, warning, unknown, good or fact
    text: str
    quote: str | None = None
    email_id: str | None = None  # The email a term's quote came from.
    mark: str = "!"  # The terminal's bullet.


def visible(text: object) -> str:
    """Remove control and invisible formatting characters. Line breaks and tabs stay.

    Other control characters that act as spaces, such as a form feed, become one.
    """
    kept = []
    for char in str(text):
        if char in "\r\n\t" or char in JOINERS or unicodedata.category(char) not in ("Cc", "Cf"):
            kept.append(char)
        elif char.isspace():
            kept.append(" ")
    return "".join(kept)


def clean(text: object) -> str:
    """Make email text harmless to display: one line, no formatting, no live links."""
    kept = visible(text).translate(str.maketrans({"`": "'", "<": "‹", ">": "›"}))
    kept = kept.replace("://", "[:]//")
    kept = re.sub(r"www\.", "www[.]", kept, flags=re.IGNORECASE)
    return " ".join(kept.split())


def _short(text: object, limit: int = 160) -> str:
    text = clean(text)
    return text if len(text) <= limit else f"{text[:limit].rstrip()}..."


def _wrap(first: str, text: str, later: str = INDENT) -> list[str]:
    return textwrap.wrap(text, WIDTH, initial_indent=first, subsequent_indent=later,
                         break_long_words=False, break_on_hyphens=False) or [first.rstrip()]


def _day(value: date) -> str:
    return f"{value.day} {value:%b}"


def _money(fee: Fee) -> str:
    text = {"INR": inr(fee.amount), "USD": f"${fee.amount:,.0f}"}.get(fee.currency, f"{fee.amount:,.0f}")
    return f"{text} each" if fee.basis == "per_item" else text


def _address(sender: str) -> str:
    """The last address, which is the one the trust check judges. A long one keeps its end, where the real domain is."""
    address = clean((re.findall(r"[^\s<>()\",;]+@[\w.-]+", sender) or [sender])[-1])
    return address if len(address) <= 60 else f"...{address[-57:]}"


def _pay_change(deal: Deal) -> str | None:
    """Say so if the pay is different from what was offered earlier."""
    offers = [term.value for name, term in deal.history
              if name == "fee" and term.value.amount is not None and term.status == "stated" and not term.check_this]
    fee = deal.terms.get("fee")
    if not fee or fee.value.amount is None or fee.status != "stated" or fee.check_this:
        return None
    now = fee.value
    earlier = [old for old in offers if (old.amount, old.basis) != (now.amount, now.basis)
               or (old.currency and now.currency and old.currency != now.currency)]
    return f"Pay changed from {_money(earlier[-1])} to {_money(fee.value)}" if earlier else None


def _pay(terms: dict[str, Term], value_inr: int | None) -> str:
    fee, kind = terms.get("fee"), terms.get("payment_type")
    if fee and fee.value.amount is not None:
        text = _money(fee.value)
        if fee.value.currency == "USD" and value_inr:
            text += f" (about {inr(value_inr)}{' in total' if fee.value.basis == 'per_item' else ''})"
        if fee.check_this:
            return f"{text} (check this)"
        return f"{text} (not final)" if fee.status == "ambiguous" else text
    if kind and kind.value == "gifting":
        return "free products, no cash"
    return "pay not stated"


def _work(terms: dict[str, Term]) -> str:
    if "deliverables" not in terms:
        return "work not stated"
    text = " + ".join(
        f"{item.count} {FORMATS[item.format][item.count != 1]}" for item in terms["deliverables"].value)
    return f"{text} (check this)" if terms["deliverables"].check_this else text


def _is_hard(flag: Flag) -> bool:
    return flag.code in HARD_SIGNS and not flag.reason.startswith("May be")


def trust_findings(result: DealResult, titles: dict[str, str]) -> tuple[list[Finding], list[Finding], list[Finding]]:
    """What to know about the sender: (notes, warning flags, links to other deals)."""
    trust = result.deal.trust
    notes = [Finding("warning", note, mark="") for note in trust.notes]
    flags = [Finding("problem" if trust.level == "dont_reply" and _is_hard(flag) else "warning",
                     flag.reason, flag.quote) for flag in trust.flags]
    links = [Finding("warning", f"Possibly the same deal as {titles[other]}", mark="")
             for other in result.deal.possible_same_as]
    if claimed := result.deal.claims_same_as:
        links.append(Finding(
            "warning", f"Claims to be about your {titles[claimed]} deal, but the sender doesn't match", mark=""))
    return notes, flags, links


def change_findings(deal: Deal) -> list[Finding]:
    """Newer terms that could not be proven."""
    found = []
    for name, term in newer_unclear(deal.terms).items():
        quote = None if term.check_this else term.quote
        said = f': "{_short(quote)}"' if quote else ""
        found.append(Finding("warning", f"A newer email may change {TERM_NAMES[name]}{said}. Please check it",
                             quote, term.email_id))
    return found


def match_findings(result: DealResult) -> list[Finding]:
    """Failed checks, unknowns and gaps in an offer, each said once."""
    if result.category in ("spam", "scam_or_phishing"):
        return []
    declining = result.next_step == "decline"
    extra = [flag for flag in result.flags if flag.code == "deadline_impossible"
             or (flag.code == "missing_details" and not declining)]
    covered = set()  # Unknown checks that the "Unclear or missing" line already says.
    if any(flag.code == "missing_details" for flag in extra):
        missing = missing_details(result.deal.terms)
        covered.add("usage")
        if "the pay" in missing or "the exact pay" in missing:
            covered.add("pay")

    proof = {flag.reason: flag.quote for flag in result.flags}
    found = []
    for check in result.checks:
        if check.result == "pass" or (check.result == "not_stated" and (declining or check.name in covered)):
            continue
        term = result.deal.terms.get(CHECK_TERMS.get(check.name, ""))
        failed = check.result == "fail"
        found.append(Finding("problem" if failed else "unknown", check.reason, proof.get(check.reason),
                             term.email_id if term else None, "✗" if failed else "?"))
    for flag in extra:
        kind = "warning" if flag.code == "deadline_impossible" else "unknown"
        term = next((t for t in result.deal.terms.values() if flag.quote and t.quote == flag.quote), None)
        found.append(Finding(kind, flag.reason, flag.quote, term.email_id if term else None))
    return found


def action(result: DealResult) -> str:
    """The next step in words."""
    if result.unread:
        return "Open it yourself"
    if result.next_step == "ignore" and result.category == "scam_or_phishing":
        return "Don't reply until you've checked the sender yourself"
    return STEPS[result.next_step]


def why(result: DealResult, titles: dict[str, str]) -> str | None:
    """The one line that says why the deal is in its section. The summary and the page both show it."""
    if result.unread:
        return "I couldn't read this email. Please open it yourself"
    if result.category == "spam":
        return None
    notes, flags, links = trust_findings(result, titles)
    found = flags + notes + links + change_findings(result.deal) + match_findings(result)
    serious = [(item.kind, clean(item.text).rstrip("."))
               for item in sorted(found, key=lambda item: KIND_ORDER.index(item.kind))
               if item.kind in ("problem", "warning", "unknown")]
    if result.section == "check":
        warnings = {clean(flag.text).rstrip(".") for flag in flags}
        if flag := next((text for _, text in serious if text in warnings), None):
            return flag
    offer = result.category != "scam_or_phishing"
    if offer and result.next_step != "decline" and not any(kind == "problem" for kind, _ in serious):
        missing = missing_details(result.deal.terms)
        asked = (("what they want you to make", "what they want"), ("the pay", "what they'll pay"))
        gaps = [words for detail, words in asked if detail in missing]
        if gaps:
            return f"They haven't said {' or '.join(gaps)}"
    return serious[0][1] if serious else None


def _today_line(result: DealResult, titles: dict[str, str]) -> str:
    """One deal as a line: who, what to do, why, and the next date."""
    line = f"{titles[result.deal.id]}: {action(result).lower()}."
    if result.unread:
        return line
    if reason := why(result, titles):
        line += f" {_short(reason)}"
    if result.due and result.category != "spam":
        line += f" (next date {_day(result.due)})"
    return line


def _today(result: Result, titles: dict[str, str], today: date) -> list[str]:
    """What to do today: deals due soon first, then in the summary's order. Likely scams are left out."""
    items = [item for key in ("attention", "check") for item in result.deals
             if item.section == key and item.category != "scam_or_phishing"]
    if not items:
        return ["Nothing needs you today."]

    def soonest(item: DealResult) -> date:
        return item.due if item.due and item.due <= today + DUE_SOON else date.max

    items.sort(key=soonest)  # A stable sort, so the rest keep their order.
    lines = [f"{number}. {_today_line(item, titles)}" for number, item in enumerate(items[:TODAY_LIMIT], 1)]
    if (more := len(items) - TODAY_LIMIT) > 0:
        lines += ["", f"And {more} more below."]
    return ["\n".join(lines)]


def _title(result: DealResult, subjects: dict[str, str]) -> str:
    brand = result.deal.terms.get("brand")
    if brand and brand.value:
        return _short(brand.value, 60) + (" (check this)" if brand.check_this else "")
    return f'"{_short(subjects[result.deal.email_ids[0]], 60)}"'


def _card(result: DealResult, senders: dict[str, str], titles: dict[str, str]) -> list[str]:
    deal = result.deal
    if result.unread:
        return [titles[deal.id], "I couldn't read this email. Please open it yourself."]
    has_offer = result.category not in ("spam", "scam_or_phishing")
    headline = [titles[deal.id]]
    if has_offer:
        headline += [_work(deal.terms), _pay(deal.terms, result.value_inr)]
        if result.due:
            headline.append(f"next date {_day(result.due)}")
    lines = _wrap("", " · ".join(headline), "  ")
    if len(deal.email_ids) > 1:
        lines.append(f"{INDENT}{len(deal.email_ids)} emails, latest terms shown")
    if has_offer and (change := _pay_change(deal)):
        lines.append(f"{INDENT}{change}")

    for found in change_findings(deal):
        lines += _wrap(f"{INDENT}! ", found.text, INDENT + "  ")

    if result.category != "spam":
        lines += _wrap("FROM   ", ", ".join(dict.fromkeys(senders[id] for id in deal.email_ids)))
        lines.append(f"TRUST  {TRUST[deal.trust.level]}")
        notes, flags, links = trust_findings(result, titles)
        for found in notes:
            lines += _wrap(INDENT, found.text)
        for found in flags:
            lines += _wrap(f"{INDENT}! ", _short(found.text), INDENT + "  ")
            if found.quote:
                lines += _wrap(f"{INDENT}  ", f'"{_short(found.quote)}"', INDENT + "  ")
        for found in links:
            lines += _wrap(INDENT, found.text)

    if has_offer:
        passed = sum(check.result == "pass" for check in result.checks)
        unknown = sum(check.result == "not_stated" for check in result.checks)
        lines.append(f"MATCH  {passed} of 5 checks passed" + (f", {unknown} not stated" if unknown else ""))
        for found in match_findings(result):
            lines += _wrap(f"{INDENT}{found.mark} ", _short(found.text), INDENT + "  ")
            if found.quote and found.mark != "!":
                lines += _wrap(f"{INDENT}  ", f'"{_short(found.quote)}"', INDENT + "  ")

    lines.append(f"DO     {action(result)}" + (" (your call)" if result.your_call else "")
                 + (" → draft ready" if result.draft else ""))
    return lines


def _fence(lines: list[str]) -> str:
    return "\n".join(["```text", *lines, "```"])


def _labels(result: Result) -> tuple[dict[str, str], dict[str, str]]:
    subjects = {email.id: email.subject for email in result.emails}
    return subjects, {item.deal.id: _title(item, subjects) for item in result.deals}


def summary_md(result: Result, profile: Profile) -> str:
    _, titles = _labels(result)
    senders = {email.id: _address(email.sender) for email in result.emails}
    count = {key: sum(item.section == key for item in result.deals) for key, _ in SECTIONS}
    scams = len({id for item in result.deals if item.category == "scam_or_phishing" for id in item.deal.email_ids})
    parts = [f"# {profile.name.split()[0]}'s brand inbox, {_day(profile.today)} {profile.today.year}"]
    if scams:
        parts.append(f"**{scams} likely scam{'s' if scams > 1 else ''} in your inbox. "
                     "Don't click, sign in or pay. Details are below.**")
    total, attention, quick = len(result.emails), count["attention"], count["quick"]
    parts.append(f"{total} email{'s' * (total != 1)} read. {attention} need{'s' * (attention == 1)} attention, "
                 f"{count['check']} to check first, {quick} quick repl{'y' if quick == 1 else 'ies'}.")
    if result.mode == "saved":
        parts.append("_Demo: built from saved Gemini responses, not a live run._")
    parts += ["## Today", *_today(result, titles, profile.today)]
    for key, heading in SECTIONS:
        items = [item for item in result.deals if item.section == key]
        if items:
            parts.append(f"## {heading}")
            parts += [_fence(_card(item, senders, titles)) for item in items]
    width = max((len(email.id) for email in result.emails), default=0)
    parts += ["## Every email", _fence([
        f"{clean(email.id):<{width}}  {CATEGORIES[email.category]:<13}  {_short(email.subject, 50)}"
        for email in result.emails
    ])]
    return "\n\n".join(parts) + "\n"


def drafts_md(result: Result, profile: Profile) -> str:
    _, titles = _labels(result)
    parts = ["# Draft replies", "Nothing here has been sent. Read and edit each one before you use it."]
    for item in result.deals:
        if item.draft:
            heading = _fence([f"{titles[item.deal.id]}: {STEPS[item.next_step]}", "DRAFT, NOT SENT", "",
                              *[line for part in item.draft.replace("`", "'").split("\n")
                                for line in (_wrap("", part, "") if part else [""])]])
            parts.append(heading)
    return "\n\n".join(parts) + "\n"


def results_json(result: Result) -> str:
    return result.model_dump_json(indent=2)
