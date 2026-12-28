"""Write the web page's data. Everything is decided here; the page only shows it."""

import json
from datetime import date

from dealdesk.loading import mask
from dealdesk.models import Email, Profile
from dealdesk.pipeline import DealResult, Result
from dealdesk.rules import inr
from dealdesk.report import (
    CATEGORIES, FORMATS, KIND_ORDER, SECTIONS, TRUST, Finding, _address, _day, _pay, _pay_change, _short, _title, _work, action,
    change_findings, clean, match_findings, trust_findings, visible, why,
)
from dealdesk.verify import DATE_RANGE, _plain, window_start

DATE_LABELS = {"reply_by": "Reply by", "deliver_by": "Deliver by", "post_on": "Post by"}


def _readable(text: str, profile: Profile, own_phone: str | None) -> str:
    """Email text as the page shows it: nothing invisible, the creator's details masked, line breaks kept."""
    text = visible(text).replace("\r\n", "\n").replace("\r", "\n")
    return mask(text, profile.email, own_phone)


def _find(quote: str, text: str) -> tuple[int, int] | None:
    """Where the quote sits in the text, matched the way verify.quote_found matches."""
    flat, at = [], []  # The simplified text, and where each of its characters came from.
    for position, char in enumerate(text):
        for simple in " " if char.isspace() else _plain(char):
            if simple != " " or (flat and flat[-1] != " "):
                flat.append(simple)
                at.append(position)
    wanted = _plain(quote)
    start = "".join(flat).find(wanted) if wanted else -1
    return None if start < 0 else (at[start], at[start + len(wanted) - 1] + 1)


def _parts(text: str, spans: list[tuple[int, int, str]]) -> list[dict]:
    """Cut the text wherever a quote starts or ends, and name the findings on each piece."""
    cuts = sorted({0, len(text), *(edge for start, end, _ in spans for edge in (start, end))})
    return [
        {"text": text[a:b], "findings": list(dict.fromkeys(id for start, end, id in spans if start <= a and b <= end))}
        for a, b in zip(cuts, cuts[1:])
    ]


def _date(value: str | None) -> date | None:
    """None if the model's value isn't a date, which can happen on a term that failed its check."""
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return None


def _quoted_facts(result: DealResult) -> list[tuple[Finding, list[str]]]:
    """The terms as the emails state them, each with its quotes."""
    terms, found = result.deal.terms, []

    def add(name: str, text: str, quotes: list[str | None]) -> None:
        found.append((Finding("fact", text, email_id=terms[name].email_id), [q for q in quotes if q]))

    if "deliverables" in terms:
        add("deliverables", f"Work: {_work(terms)}", [item.quote for item in terms["deliverables"].value])
    if "fee" in terms and terms["fee"].value.amount is not None:
        add("fee", f"Pay: {_pay(terms, result.value_inr)}", [terms["fee"].quote])
    elif "payment_type" in terms and terms["payment_type"].value == "gifting":
        pay = _pay(terms, None)
        add("payment_type", f"Pay: {pay[0].upper()}{pay[1:]}", [terms["payment_type"].quote])
    for name, label in DATE_LABELS.items():
        term = terms.get(name)
        last = _date(term.value) if term else None
        if not last:
            continue
        text = f"{label}: {_day(last)}"
        if name == "post_on" and DATE_RANGE.search(term.quote or ""):
            first = window_start(term.quote, last)
            if first != last:
                text = f"Post between: {_day(first)} and {_day(last)}"
        if term.check_this:
            text += " (check this)"
        elif term.status != "stated":
            text += " (not final)"
        add(name, text, [term.quote])
    if "usage_rights" in terms:
        term = terms["usage_rights"]
        check = " (check this)" if term.check_this else ""
        add("usage_rights", f"Use of your content: {_short(term.value.text)}{check}", [term.quote])
    return found


def _passed(result: DealResult) -> list[tuple[Finding, list[str]]]:
    found = []
    for check in result.checks:
        if check.result == "pass":
            term = result.deal.terms.get({"pay": "fee", "usage": "usage_rights"}.get(check.name, ""))
            quotes = [term.quote] if term and term.quote else []
            found.append((Finding("good", check.reason, email_id=term.email_id if term else None), quotes))
    return found


def _findings(result: DealResult, titles: dict[str, str], offer: bool) -> list[tuple[Finding, list[str]]]:
    """Every finding for a deal with its quotes, the most serious first."""
    if result.unread:
        return [(Finding("warning", "I couldn't read this email. Please open it yourself."), [])]
    if result.category == "spam":
        return []
    notes, flags, links = trust_findings(result, titles)
    shared = flags + notes + links + change_findings(result.deal) + match_findings(result)
    found = [(item, [item.quote] if item.quote else []) for item in shared]
    if offer:
        found += _passed(result) + _quoted_facts(result)
    return sorted(found, key=lambda pair: KIND_ORDER.index(pair[0].kind))


def _deal(
    result: DealResult, titles: dict[str, str], emails: dict[str, Email], profile: Profile, own_phone: str | None,
) -> dict:
    deal = result.deal
    offer = result.category not in ("spam", "scam_or_phishing") and not result.unread
    newest = [emails[id] for id in reversed(deal.email_ids)]
    texts = {(email.id, field): _readable(getattr(email, field), profile, own_phone)
             for email in newest for field in ("subject", "body")}
    spans: dict[tuple[str, str], list] = {key: [] for key in texts}

    findings = []
    for number, (item, quotes) in enumerate(_findings(result, titles, offer), 1):
        id, quoted = f"{deal.id}-f{number}", False
        for quote in quotes:
            quote = _readable(quote, profile, own_phone)
            for email in newest:
                if item.email_id not in (None, email.id):
                    continue
                key, span = next(((key, span) for key in [(email.id, "body"), (email.id, "subject")]
                                  if (span := _find(quote, texts[key]))), (None, None))
                if span:
                    spans[key].append((*span, id))
                    quoted = True
                    break
        findings.append({"id": id, "kind": item.kind, "text": clean(item.text).rstrip("."), "quoted": quoted})

    terms = deal.terms
    work, pay = _work(terms), _pay(terms, result.value_inr)
    spam = result.category == "spam"
    return {
        "id": deal.id, "section": result.section, "title": titles[deal.id], "category": CATEGORIES[result.category],
        "work": work if offer and work != "work not stated" else None,
        "pay": pay if offer and pay != "pay not stated" else None,
        "pay_change": _pay_change(deal) if offer else None,
        "due": _day(result.due) if offer and result.due else None,
        "step": result.next_step, "action": action(result), "your_call": result.your_call,
        "trust": None if spam else deal.trust.level, "trust_text": None if spam else TRUST[deal.trust.level],
        "passed": sum(check.result == "pass" for check in result.checks) if offer else None,
        "why": why(result, titles),
        "findings": findings,
        "emails": [{
            "id": email.id, "from": _address(email.sender), "date": _day(email.received_at),
            "subject": _parts(texts[email.id, "subject"], spans[email.id, "subject"]),
            "body": _parts(texts[email.id, "body"], spans[email.id, "body"]),
        } for email in newest],
        "draft": _readable(result.draft, profile, own_phone) if result.draft else None,
        "unread": result.unread,
    }


def _masked(value: object, profile: Profile, own_phone: str | None) -> object:
    """Mask every string, so no field can carry the creator's details onto the page."""
    if isinstance(value, str):
        return mask(value, profile.email, own_phone)
    if isinstance(value, dict):
        return {key: _masked(item, profile, own_phone) for key, item in value.items()}
    if isinstance(value, list):
        return [_masked(item, profile, own_phone) for item in value]
    return value


def _profile(profile: Profile) -> dict:
    """Who the inbox belongs to and the rules it is checked against. Her email and phone stay out."""
    audience = []
    for key, label, account, count in (("instagram", "Instagram", "handle", "followers"),
                                       ("youtube", "YouTube", "channel", "subscribers")):
        if key in profile.platforms:
            platform = profile.platforms[key]
            audience.append({"platform": label, "handle": platform[account], "size": f"{platform[count]:,} {count}"})
    return {
        "name": profile.name,
        "niche": profile.niche,
        "audience": audience,
        "rates": [{"name": FORMATS[key][0] if key in FORMATS else key.replace("_", " "), "price": inr(rate)}
                  for key, rate in profile.base_rates_inr.items()],
        "rules": profile.content_rules,
        "exclusivity": [{
            "brand": item.brand, "category": item.category,
            "until": f"{item.until.day} {item.until:%B %Y}", "terms": item.terms,
        } for item in profile.current_exclusivity],
        "usage": profile.usage_rights_policy,
    }


def _arrivals(result: Result, emails: dict[str, Email], profile: Profile, own_phone: str | None) -> list[dict]:
    """Every email in the order it came in, with the deal it belongs to, for the page's replay."""
    deal_of = {id: item.deal.id for item in result.deals for id in item.deal.email_ids}
    return [
        {"deal": deal_of[email.id], "subject": _readable(email.subject, profile, own_phone)}
        for email in sorted((emails[id] for id in deal_of), key=lambda email: email.received_at)
    ]


def page_json(result: Result, profile: Profile, inbox: list[Email], own_phone: str | None = None) -> str:
    """The data file for the page, in the same order as the terminal summary."""
    subjects = {email.id: mask(email.subject, profile.email, own_phone) for email in result.emails}
    titles = {item.deal.id: _title(item, subjects) for item in result.deals}
    emails = {email.id: email for email in inbox}
    order = [key for key, _ in SECTIONS]
    deals = sorted(result.deals, key=lambda item: order.index(item.section))
    data = {
        "creator": profile.name.split()[0],
        "today": f"{profile.today.day} {profile.today:%B %Y}",
        "emails_read": len(result.emails),
        "scam_emails": len({id for item in deals if item.category == "scam_or_phishing" for id in item.deal.email_ids}),
        "profile": _profile(profile),
        "arrivals": _arrivals(result, emails, profile, own_phone),
        "sections": [{"id": key, "title": title} for key, title in SECTIONS],
        "deals": [_deal(item, titles, emails, profile, own_phone) for item in deals],
    }
    return json.dumps(_masked(data, profile, own_phone), ensure_ascii=False, indent=1) + "\n"
