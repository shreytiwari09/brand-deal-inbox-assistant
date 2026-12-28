"""Check what the model extracted against the email's real words.

A quote proves the words exist. It does not prove the model understood them.
"""

import math
import re
from datetime import date, timedelta

from dealdesk.loading import split_quoted
from dealdesk.models import DealFacts, Deliverable, Email, EmailFacts, Fact, Fee, RuleHit, Suspicion

UNITS = {
    "k": 1_000, "thousand": 1_000,
    "l": 100_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000,
    "cr": 10_000_000, "crore": 10_000_000, "crores": 10_000_000,
}
UNIT = r"(?:\s*(k|thousand|lakhs?|lacs?|l|crores?|cr)\b)?"
NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
CURRENCY = r"(?:₹|rs\.?|inr|\$|usd)?\s*"
AMOUNT = re.compile(
    rf"(?<!\d)(?<!\d\.){NUMBER}{UNIT}(?:\s*(?:-|to|and)\s*{CURRENCY}{NUMBER}{UNIT})?",
    re.IGNORECASE,
)
VAGUE_AMOUNT = re.compile(
    r"\b(?:up\s?to|between|starting (?:at|from)|around|approx\w*|roughly)\b\D{0,8}\d",
    re.IGNORECASE,
)
RAISED_OFFER = re.compile(  # "We can go up to 48k now" is a clear new offer.
    r"\b(?:go|stretch|increase|raise|move|extend)\w*(?:\s+\w+){0,2}?\s+(?:up\s?)?to\b", re.IGNORECASE
)
SMALLEST_FEE = 100  # Below this, a number is more likely a count or a day.

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTH = rf"({'|'.join(MONTHS)})[a-z]*\.?"
DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
DAY_RANGE = rf"(?:{DAY}\s*(?:-|to|and)\s*)?{DAY}"
YEAR = r"(?:[-,\s]*(\d{4}))?"
DAY_MONTH = re.compile(rf"\b{DAY_RANGE}[\s-]*(?:of\s+)?{MONTH}\b{YEAR}", re.IGNORECASE)
MONTH_DAY = re.compile(rf"\b{MONTH}[\s-]*{DAY_RANGE}\b{YEAR}", re.IGNORECASE)
DAY_ONLY = re.compile(r"\bthe (\d{1,2})(?:st|nd|rd|th)\b")
MONTH_END = re.compile(rf"\bend of (?:the |this )?(?:month|{MONTH})\b")
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
VAGUE_DATE = re.compile(
    r"\b(?:around|about|roughly|approx\w*|maybe|probably|tentative\w*|ideally|mid|early|late|or)\b"
)
NUMERIC_DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}))?\b")

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
}
LENGTH = re.compile(
    rf"\b(\d+|{'|'.join(NUMBER_WORDS)})[\s-]*(hour|day|week|month|year)s?\b", re.IGNORECASE
)
MONTHS_PER = {"day": 1 / 30, "week": 1 / 4, "month": 1, "year": 12}
FOREVER = re.compile(
    r"perpetu|forever|lifetime|unlimited|permanent|indefinite|no (?:time|end)", re.IGNORECASE
)


def _plain(text: str) -> str:
    """Ignore case, spacing, and curly or straight punctuation."""
    text = text.translate(str.maketrans({"–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"'}))
    return " ".join(text.split()).casefold()


def quote_found(quote: str | None, text: str) -> bool:
    return bool(quote and quote.strip()) and _plain(quote) in _plain(text)


def _number(digits: str, unit: str | None) -> float:
    return round(float(digits.replace(",", "")) * UNITS.get((unit or "").lower(), 1), 2)


def _amount_groups(text: str) -> list[list[float]]:
    """Read amounts, keeping the two ends of a range such as "30-40k" together."""
    groups = []
    for first, first_unit, second, second_unit in AMOUNT.findall(_plain(text)):
        if not second:
            groups.append([_number(first, first_unit)])
            continue
        start, end = _number(first, first_unit), _number(second, second_unit)
        if second_unit and not first_unit and start < SMALLEST_FEE * 10:
            start = _number(first, second_unit)
        groups.append([start, end])
    return groups


def parse_amounts(text: str) -> list[float]:
    return [amount for group in _amount_groups(text) for amount in group]


def _is_vague(quote: str) -> bool:
    is_range = any(
        len(group) == 2 and min(group) >= SMALLEST_FEE and not re.search(r"\band\b", quote, re.I)
        for group in _amount_groups(quote)
    )
    return is_range or bool(VAGUE_AMOUNT.search(quote) and not RAISED_OFFER.search(quote))


def _currency_matches(fee: Fee) -> bool:
    quote = fee.quote or ""
    dollars = bool(re.search(r"\$|\busd\b|dollar", quote, re.IGNORECASE))
    rupees = bool(re.search(r"₹|\brs\b|\binr|rupee", quote, re.IGNORECASE))
    if dollars and not rupees:
        return fee.currency == "USD"
    if rupees and not dollars:
        return fee.currency == "INR"
    return True


def _check_fee(fee: Fee, text: str) -> str | None:
    if fee.status == "not_stated":
        fee.amount = fee.currency = fee.quote = None
        return None
    problem = None
    if not quote_found(fee.quote, text):
        problem = "fee: quote is not in the email"
    elif fee.amount is None:
        if fee.status == "stated":
            fee.status = "ambiguous"
    elif fee.status != "withdrawn":
        amounts = parse_amounts(fee.quote)
        total = sum(amount for amount in amounts if amount >= SMALLEST_FEE)
        if fee.amount not in amounts and fee.amount != total:
            problem = "fee: amount is not in its quote"
        elif not _currency_matches(fee):
            problem = "fee: currency does not match its quote"
        elif _is_vague(fee.quote):
            fee.status = "ambiguous"
    fee.check_this = problem is not None
    return problem


def _check_fact(name: str, fact: Fact, text: str) -> str | None:
    if fact.status == "not_stated":
        fact.value = fact.quote = None
        return None
    if not quote_found(fact.quote, text):
        fact.check_this = True
        return f"{name}: quote is not in the email"
    return None


def _explicit_dates(text: str) -> list[tuple[int, int, int | None]]:
    """Find written dates as (day, month, year or None)."""
    found = [(int(d), int(m), int(y)) for y, m, d in ISO_DATE.findall(text)]
    if found:
        return found
    for start, end, month, year in DAY_MONTH.findall(text):
        found += [(int(d), MONTHS.index(month[:3].lower()) + 1, int(year) if year else None)
                  for d in (start, end) if d]
    for month, start, end, year in MONTH_DAY.findall(text):
        found += [(int(d), MONTHS.index(month[:3].lower()) + 1, int(year) if year else None)
                  for d in (start, end) if d]
    if not found:
        found = [(int(d), int(m), int(y) if y else None) for d, m, y in NUMERIC_DATE.findall(text)]
    return found


def check_date(iso: str, quote: str, received: date) -> bool:
    """Does this date really follow from the quoted words?"""
    try:
        claimed = date.fromisoformat(iso)
    except ValueError:
        return False
    text = _plain(quote)
    days_ahead = (claimed - received).days

    explicit = _explicit_dates(text)
    if explicit:
        return any(
            (claimed.day, claimed.month) == (day, month)
            and (claimed.year == year if year else -60 < days_ahead < 305)
            for day, month, year in explicit
        )
    for amount, unit in LENGTH.findall(text):
        count = int(amount) if amount.isdigit() else NUMBER_WORDS[amount]
        days = {"hour": math.ceil(count / 24), "day": count, "week": count * 7}.get(unit)
        if days is not None and claimed == received + timedelta(days=days):
            return True
    day_only = DAY_ONLY.search(text)
    if day_only:
        return claimed.day == int(day_only[1]) and 0 <= days_ahead <= 31
    month_end = MONTH_END.search(text)
    if month_end:
        month = MONTHS.index(month_end[1]) + 1 if month_end[1] else received.month
        is_last_day = (claimed + timedelta(days=1)).day == 1
        return is_last_day and claimed.month == month and 0 <= days_ahead < 365
    if "weekend" in text:
        return claimed.weekday() >= 5 and 0 <= days_ahead <= 14
    if "tomorrow" in text:
        return days_ahead == 1
    if re.search(r"\b(?:today|tonight)\b", text):
        return days_ahead == 0
    weekday = re.search(rf"\b({'|'.join(WEEKDAYS)})(?:[a-z]*day)?\b", text)
    if weekday:
        return claimed.weekday() == WEEKDAYS.index(weekday[1]) and 0 <= days_ahead <= 14
    return False


# "15 to 25 November" or "25 January - 5 February", but not two separate dates in one sentence.
DATE_RANGE = re.compile(
    r"\d(?:st|nd|rd|th)?(?:\s+[a-z]{3,9})?\s*(?:to|and|till|until|[-\u2013\u2014])\s*(?:[a-z]{3,9}\s+)?\d", re.IGNORECASE)


def window_start(quote: str, last: date) -> date:
    """The first day of a window such as "25 January to 5 February"."""
    days = [last]
    for day, month, year in _explicit_dates(_plain(quote)):
        try:
            found = date(year or last.year, month, day)
            days.append(found if year or found <= last else date(last.year - 1, month, day))
        except ValueError:
            continue
    return min(days)


def parse_months(text: str) -> list[float]:
    """Lengths of time in months: "90 days" gives 3."""
    return [
        (int(n) if n.isdigit() else NUMBER_WORDS[n.lower()]) * MONTHS_PER[unit.lower()]
        for n, unit in LENGTH.findall(_plain(text)) if unit in MONTHS_PER
    ]


def _check_usage(deal: DealFacts) -> str | None:
    fact = deal.usage_rights
    if fact.status == "not_stated":
        deal.usage_months, deal.usage_perpetual = None, False
        return None
    if fact.check_this:
        return None
    quote = _plain(fact.quote or "")
    if deal.usage_perpetual and not FOREVER.search(quote):
        fact.check_this = True
        return "usage_rights: quote does not say the use is unlimited"
    if deal.usage_months == 0:
        if not re.search(r"\b(?:no|not|without|nahi)\b", quote):
            fact.check_this = True
            return "usage_rights: quote does not say there is no ad use"
    elif deal.usage_months is not None:
        if not any(abs(length - deal.usage_months) < 0.2 for length in parse_months(quote)):
            fact.check_this = True
            return "usage_rights: length does not match its quote"
    return None


WORK_WORDS = {
    "instagram_reel": r"reels?|रील",
    "instagram_story": r"stor(?:y|ies)|स्टोरी",
    "youtube_integration": r"integrat\w*|mention|segment|video|youtube|वीडियो",
    "youtube_dedicated_video": r"video|youtube|वीडियो",
    "other": r"[^\W\d]+",
}
VAGUE_COUNT = re.compile(r"\b(?:some|few|several|multiple|many|couple)\b")


def _count_is_proven(item: Deliverable) -> bool:
    quote, work = _plain(item.quote), WORK_WORDS[item.format]
    if item.count < 1 or VAGUE_COUNT.search(quote):
        return False
    if item.format == "other":
        return True
    counts = [
        int(n) if n.isdigit() else NUMBER_WORDS[n]
        for n in re.findall(
            rf"(?<![\d,.₹$])\b(\d{{1,2}}|{'|'.join(NUMBER_WORDS)})(?:\s*x\s+|\s+|(?={work}))"
            rf"(?:(?:[^\W\d]|\d+-)[\w-]*\s+){{0,3}}?(?:{work})", quote)
    ]
    return item.count in (counts or [1]) or item.count == sum(counts)


def _check_work(deal: DealFacts, text: str) -> list[str]:
    problems, proven = [], []
    for item in deal.deliverables:
        if not quote_found(item.quote, text):
            problems.append("deliverables: quote is not in the email")
        elif not re.search(WORK_WORDS[item.format], _plain(item.quote)):
            problems.append("deliverables: quote does not name the work")
        else:
            if not _count_is_proven(item):
                item.check_this = True
                problems.append("deliverables: count does not match its quote")
            proven.append(item)
    deal.deliverables = proven
    return problems


def _mark_unproven(items: list[RuleHit] | list[Suspicion], text: str, name: str) -> list[str]:
    """Keep a warning even if its quote is wrong: dropping it could hide a real risk."""
    problems = []
    for item in items:
        if not quote_found(item.quote, text):
            item.check_this, item.quote = True, ""
            problems.append(f"{name}: quote is not in the email")
    return problems


def _check_deal(deal: DealFacts, text: str, received: date) -> list[str]:
    problems = [_check_fee(deal.fee, text)]
    for name in DealFacts.model_fields:
        fact = getattr(deal, name)
        if isinstance(fact, Fact):
            problems.append(_check_fact(name, fact, text))
    for name in ("reply_by", "deliver_by", "post_on"):
        fact = getattr(deal, name)
        # The model calls "15-25 November" ambiguous, but it is a clear window.
        if fact.status == "ambiguous" and not fact.check_this and fact.value:
            quote = _plain(fact.quote)
            if _explicit_dates(quote) and not VAGUE_DATE.search(quote) and check_date(fact.value, quote, received):
                fact.status = "stated"
        if fact.status == "stated" and not fact.check_this:
            if not check_date(fact.value or "", fact.quote or "", received):
                fact.check_this = True
                problems.append(f"{name}: date does not match its quote")
    problems.append(_check_usage(deal))
    problems += _check_work(deal, text)
    problems += _mark_unproven(deal.rule_hits, text, "rule_hits")
    problems += _mark_unproven(deal.exclusivity_hits, text, "exclusivity_hits")
    return [problem for problem in problems if problem]


def verify(facts: EmailFacts, email: Email) -> tuple[EmailFacts, list[str]]:
    """Return a checked copy of the facts and a list of what failed.

    Terms must come from the new text, because older quoted text may hold old
    terms. Warnings may come from anywhere, so a scam can't hide in history.
    """
    checked = facts.model_copy(deep=True)
    new_text, _ = split_quoted(email.body)
    header = f"{email.subject}\n{email.sender}"
    received = email.received_at.date()

    problems = []
    for deal in checked.deals:
        problems += _check_deal(deal, f"{header}\n{new_text}", received)

    everything = f"{header}\n{email.body}"
    problems += _mark_unproven(checked.suspicions, everything, "suspicions")
    if not quote_found(checked.reason_quote, everything):
        checked.reason_quote = None
    return checked, problems
