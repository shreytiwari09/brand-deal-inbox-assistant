"""Write the results: a summary for the creator, the drafts, and full data."""

import re
import textwrap
import unicodedata
from datetime import date

from dealdesk.models import Deal, Fee, Profile, Term
from dealdesk.pipeline import DealResult, Result
from dealdesk.rules import inr, newer_unclear

WIDTH = 88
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
MARKS = {"fail": "✗", "not_stated": "?"}
JOINERS = {"\u200c", "\u200d"}  # Needed to write some Hindi letters.


def clean(text: object) -> str:
    """Make email text harmless to display: one line, no formatting, no live links."""
    kept = "".join(
        " " if char in "\r\n\t" else char for char in str(text)
        if char in "\r\n\t" or char in JOINERS or unicodedata.category(char) not in ("Cc", "Cf")
    )
    kept = kept.translate(str.maketrans({"`": "'", "<": "‹", ">": "›"}))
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

    for name, term in newer_unclear(deal.terms).items():
        said = f': "{_short(term.quote)}"' if term.quote and not term.check_this else ""
        lines += _wrap(f"{INDENT}! ", f"A newer email may change {TERM_NAMES[name]}{said}. Please check it", INDENT + "  ")

    if result.category != "spam":
        lines += _wrap("FROM   ", ", ".join(dict.fromkeys(senders[id] for id in deal.email_ids)))
        lines.append(f"TRUST  {TRUST[deal.trust.level]}")
        for note in deal.trust.notes:
            lines += _wrap(INDENT, note)
        for flag in deal.trust.flags:
            lines += _wrap(f"{INDENT}! ", _short(flag.reason), INDENT + "  ")
            if flag.quote:
                lines += _wrap(f"{INDENT}  ", f'"{_short(flag.quote)}"', INDENT + "  ")
        for other in deal.possible_same_as:
            lines.append(f"{INDENT}Possibly the same deal as {titles[other]}")
        if deal.claims_same_as:
            lines += _wrap(INDENT, f"Claims to be about your {titles[deal.claims_same_as]} deal, but the sender doesn't match")

    if has_offer:
        passed = sum(check.result == "pass" for check in result.checks)
        unknown = sum(check.result == "not_stated" for check in result.checks)
        lines.append(f"MATCH  {passed} of 5 checks passed" + (f", {unknown} not stated" if unknown else ""))
        proof = {flag.reason: flag.quote for flag in result.flags}
        for check in result.checks:
            if check.result != "pass":
                lines += _wrap(f"{INDENT}{MARKS[check.result]} ", _short(check.reason), INDENT + "  ")
                if proof.get(check.reason):
                    lines += _wrap(f"{INDENT}  ", f'"{_short(proof[check.reason])}"', INDENT + "  ")
        for flag in result.flags:
            if flag.code in ("missing_details", "deadline_impossible"):
                lines += _wrap(f"{INDENT}! ", _short(flag.reason), INDENT + "  ")

    step = STEPS[result.next_step]
    if result.next_step == "ignore" and result.category == "scam_or_phishing":
        step = "Don't reply until you've checked the sender yourself"
    lines.append(f"DO     {step}" + (" (your call)" if result.your_call else "")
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
    for key, heading in SECTIONS:
        items = [item for item in result.deals if item.section == key]
        if items:
            parts.append(f"## {heading}")
            parts += [_fence(_card(item, senders, titles)) for item in items]
    width = max((len(email.id) for email in result.emails), default=0)
    parts += ["## Every email", _fence([
        f"{clean(email.id):<{width}}  {email.category:<16}  {_short(email.subject, 50)}" for email in result.emails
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
