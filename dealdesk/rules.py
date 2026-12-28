"""Apply the creator's own rules. Everything here is plain, repeatable code."""

import re
from datetime import date

from dealdesk.deals import terms_from
from dealdesk.models import (
    Category, Check, Deal, Deliverable, EmailFacts, Flag, NextStep, Profile, ReadEmail, Term, Trust,
)
from dealdesk.verify import window_start

Terms = dict[str, Term]


def inr(amount: float) -> str:
    """Write rupees the Indian way: ₹1,50,000."""
    digits = str(round(amount))
    head, tail = digits[:-3], digits[-3:]
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    return f"₹{head},{tail}" if head else f"₹{tail}"


def _value(terms: Terms, name: str) -> object:
    """A term's value, only if it is clear and proven."""
    term = terms.get(name)
    return term.value if term and term.status == "stated" and not term.check_this else None


def _date(terms: Terms, name: str) -> date | None:
    value = _value(terms, name)
    return date.fromisoformat(value) if value else None


def _rupees_per_dollar(profile: Profile) -> float:
    return float(re.search(r"1 USD = ([\d.]+) INR", profile.currency_note)[1])


def _included_months(profile: Profile) -> float:
    return float(re.search(r"(\d+) months?", profile.usage_rights_policy)[1])


def expected_rate(deliverables: list[Deliverable], profile: Profile) -> int | None:
    """What the creator would normally charge. None if any item has no listed rate."""
    rates = [profile.base_rates_inr.get(item.format) for item in deliverables]
    if not rates or None in rates:
        return None
    return sum(rate * item.count for rate, item in zip(rates, deliverables))


def rate_for(terms: Terms, profile: Profile) -> int | None:
    return expected_rate(_value(terms, "deliverables") or [], profile)


def value_inr(terms: Terms, profile: Profile) -> int | None:
    fee = _value(terms, "fee")
    if fee is None or fee.amount is None or fee.currency not in ("INR", "USD"):
        return None
    amount = fee.amount * (_rupees_per_dollar(profile) if fee.currency == "USD" else 1)
    if fee.basis == "per_item":
        work = _value(terms, "deliverables") or []
        if len({item.format for item in work}) != 1:  # Pay per which item?
            return None
        amount *= sum(item.count for item in work)
    return round(amount) or None


def fee_ratio(facts: EmailFacts, profile: Profile) -> float | None:
    """The highest offer in this email, as a multiple of the creator's rate."""
    ratios = []
    for deal in facts.deals:
        terms = terms_from(deal, "")
        value, rate = value_inr(terms, profile), rate_for(terms, profile)
        if value and rate:
            ratios.append(value / rate)
    return max(ratios, default=None)


def _check_niche(terms: Terms, profile: Profile) -> tuple[str, str]:
    return {
        "yes": ("pass", "Fits your niche"),
        "no": ("fail", f"Outside your niche ({profile.niche})"),
    }.get(_value(terms, "niche_fit"), ("not_stated", "Not clear if it fits your niche"))


def _check_exclusivity(terms: Terms, profile: Profile) -> tuple[str, str]:
    partners = profile.current_exclusivity
    hits = [h for h in _value(terms, "exclusivity_hits") or [] if 0 <= h.index < len(partners)]
    clashes = [partners[h.index] for h in hits if not h.check_this]
    if clashes:
        partner = max(clashes, key=lambda p: p.until)
        posted = _date(terms, "post_on")
        until = f"{partner.until.day} {partner.until:%b %Y}"
        if posted is None:
            return "not_stated", f"Competes with {partner.brand}. Only possible after {until}, and no posting date is given"
        # A window counts from its first day, so part of it can't fall inside the deal.
        if window_start(terms["post_on"].quote or "", posted) <= partner.until:
            return "fail", f"Clashes with your {partner.brand} deal until {until}"
    elif hits:
        return "not_stated", f"May compete with {partners[hits[0].index].brand}. Please check"
    if not (terms.get("brand") or terms.get("product")):
        return "not_stated", "Can't check for clashes without the brand or product"
    return "pass", "No clash with your current deals"


def _check_content(terms: Terms, profile: Profile, must_pay: bool) -> tuple[str, str]:
    rules = profile.content_rules
    hits = [h for h in _value(terms, "rule_hits") or [] if 0 <= h.index < len(rules)]
    broken = [rules[h.index] for h in hits if not h.check_this]
    if broken:
        return "fail", f"Breaks your rule: {broken[0]}"
    if must_pay:
        return "fail", "Asks you to pay, which is against your rules"
    if hits:
        return "not_stated", f"May break your rule: {rules[hits[0].index]} Please check"
    if "fit_doubt" in terms:
        return "not_stated", f"May not fit your rules: {terms['fit_doubt'].value}"
    if not (terms.get("brand") or terms.get("product")):
        return "not_stated", "Can't check your content rules without the brand or product"
    return "pass", "Follows your content rules"


def _check_pay(terms: Terms, profile: Profile) -> tuple[str, str]:
    if _value(terms, "payment_type") == "gifting":
        return "fail", "No cash, only free products"
    fee, value = terms.get("fee"), value_inr(terms, profile)
    if value is None:
        if fee is None:
            return "not_stated", "Pay is not stated"
        return "not_stated", f'Pay is unclear: "{fee.quote}"'
    rate = rate_for(terms, profile)
    if rate is None and not _value(terms, "deliverables"):
        return "not_stated", f"Pays {inr(value)}, but the work isn't clear enough to compare"
    if rate is None:
        return "not_stated", f"Pays {inr(value)}, but you have no listed rate to compare"
    if value >= rate:
        return "pass", f"Meets your rate ({inr(value)} against {inr(rate)})"
    return "fail", f"{inr(rate - value)} ({round(100 * (rate - value) / rate)}%) below your rate"


def _check_usage(terms: Terms, profile: Profile) -> tuple[str, str]:
    usage, included = _value(terms, "usage_rights"), _included_months(profile)
    if usage is None or (usage.months is None and not usage.perpetual):
        return "not_stated", "How long they can use your content is not stated"
    if usage.perpetual:
        return "fail", f"Wants to use your content forever; you include {included:g} months"
    if usage.months == 0:
        return "pass", "No ad use"
    if usage.months > included:
        return "fail", f"Wants {usage.months:g} months of ad use; you include {included:g}"
    return "pass", f"Ad use is within your {included:g} months"


def match_checks(terms: Terms, profile: Profile, must_pay: bool = False) -> list[Check]:
    results = {
        "niche": _check_niche(terms, profile),
        "exclusivity": _check_exclusivity(terms, profile),
        "content_rules": _check_content(terms, profile, must_pay),
        "pay": _check_pay(terms, profile),
        "usage": _check_usage(terms, profile),
    }
    return [Check(name=name, result=result, reason=reason) for name, (result, reason) in results.items()]


def _payment_known(terms: Terms) -> bool:
    fee = terms.get("fee")
    return _value(terms, "payment_type") == "gifting" or bool(
        fee and fee.value.amount is not None and not fee.check_this)


def _core_missing(terms: Terms) -> list[str]:
    missing = []
    if not _value(terms, "brand"):
        missing.append("the brand's name")
    if "deliverables" not in terms:
        missing.append("what they want you to make")
    if not _payment_known(terms):
        missing.append("the pay")
    return missing


def newer_unclear(terms: Terms) -> dict[str, Term]:
    """Newer values that could not be proven, so the creator should check them."""
    return {name.removesuffix("_update"): term for name, term in terms.items() if name.endswith("_update")}


def _exact_pay_unknown(terms: Terms) -> bool:
    fee = terms.get("fee")
    if not fee or not _payment_known(terms) or fee.value.amount is None:
        return False
    mixed_work = len({item.format for item in _value(terms, "deliverables") or []}) > 1
    return (fee.status == "ambiguous" or fee.value.currency is None
            or (fee.value.basis == "per_item" and mixed_work))


def missing_details(terms: Terms) -> list[str]:
    missing = _core_missing(terms)
    if "deliverables" in terms and not _value(terms, "deliverables"):
        missing.append("exactly how many posts they want")
    usage = _value(terms, "usage_rights")
    if usage is None or (usage.months is None and not usage.perpetual):
        missing.append("how long they can use your content")
    if not (_value(terms, "post_on") or _value(terms, "deliver_by")):
        missing.append("when the content is due")
    if _exact_pay_unknown(terms):
        missing.append("the exact pay")
    if newer_unclear(terms):
        missing.append("the latest terms")
    return missing


def passed_deadline(terms: Terms, profile: Profile) -> Term | None:
    for name in ("reply_by", "deliver_by", "post_on"):
        day = _date(terms, name)
        if day and day < profile.today:
            return terms[name]
    return None


def _result(checks: list[Check], name: str) -> str:
    return next(check.result for check in checks if check.name == name)


def categorise(read: ReadEmail, terms: Terms, checks: list[Check]) -> Category:
    """Gemini suggests a category. Code overrides it when there is hard evidence."""
    if read.facts is None or read.trust is None:
        return "needs_more_info"
    suggested = read.facts.suggested_category
    if read.trust.level == "dont_reply":
        return "scam_or_phishing"
    if suggested == "scam_or_phishing" and read.facts.reason_quote:
        return "scam_or_phishing"
    core_missing = _core_missing(terms)
    if suggested == "spam" and core_missing:
        # No real offer, but it tries to steer an AI: warn her instead of hiding it.
        tricks_ai = any(flag.code == "ai_instruction" for flag in read.trust.flags)
        return "scam_or_phishing" if tricks_ai else "spam"
    if "fail" in (_result(checks, "content_rules"), _result(checks, "exclusivity")):
        return "not_a_fit"
    return "needs_more_info" if core_missing else "deal_offer"


def next_step(
    category: Category, trust: Trust, checks: list[Check], terms: Terms, profile: Profile
) -> tuple[NextStep, bool]:
    """Pick one step. The first rule that fits wins. True means "your call"."""
    your_call = _result(checks, "niche") == "fail"
    if trust.level == "dont_reply":
        return "report", False
    if category in ("scam_or_phishing", "spam"):
        return "ignore", False
    if category == "not_a_fit":
        return "decline", False
    if _core_missing(terms) or trust.level == "check_first":
        return "ask_for_details", your_call
    if _result(checks, "content_rules") == "not_stated":
        return "ask_for_details", True
    if "fail" in (_result(checks, "pay"), _result(checks, "usage")) or passed_deadline(terms, profile):
        return "negotiate", True
    if missing_details(terms) or _result(checks, "exclusivity") == "not_stated":
        return "ask_for_details", your_call
    if _result(checks, "pay") == "not_stated":  # No listed rate to compare with.
        return "negotiate", True
    return "accept", your_call


def flags(deal: Deal, checks: list[Check], profile: Profile, category: Category) -> list[Flag]:
    found = list(deal.trust.flags)
    if category in ("spam", "scam_or_phishing"):
        return found

    def quote(name: str) -> str | None:
        return deal.terms[name].quote if name in deal.terms else None

    gifting = _value(deal.terms, "payment_type") == "gifting"
    failed = {
        "exclusivity": ("exclusivity_conflict", quote("exclusivity_hits")),
        "content_rules": ("content_rule", quote("rule_hits")),
        "pay": ("no_cash", None) if gifting else ("below_rate", quote("fee")),
        "usage": ("usage_rights", quote("usage_rights")),
    }
    for check in checks:
        if check.result == "fail" and check.name in failed:
            code, proof = failed[check.name]
            found.append(Flag(code=code, reason=check.reason, quote=proof))
    passed = passed_deadline(deal.terms, profile)
    if passed:
        day = date.fromisoformat(passed.value)
        found.append(Flag(code="deadline_impossible", quote=passed.quote,
                          reason=f"A deadline has already passed ({day.day} {day:%b})"))
    missing = missing_details(deal.terms)
    if missing:
        found.append(Flag(code="missing_details", reason=f"Unclear or missing: {', '.join(missing)}"))
    return found
