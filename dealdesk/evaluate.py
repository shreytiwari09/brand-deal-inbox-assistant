"""Compare the results with hand-written answers, and report every mistake."""

import math
import re
from collections import Counter
from itertools import combinations
from typing import get_args

from pydantic import BaseModel

from dealdesk.deals import company_name
from dealdesk.models import Category, DealFacts, Email, EmailFacts, NextStep
from dealdesk.pipeline import EmailResult, Result
from dealdesk.report import clean
from dealdesk.trust import FREE_EMAIL, domain_label
from dealdesk.verify import parse_amounts, parse_months

FIELDS = ["brand", "platform", "deliverables", "fee", "currency", "payment_type", "deadline", "usage_rights"]
OUTCOMES = ["correct", "correctly blank", "missing", "invented", "wrong"]
BLANK = {"", "none", "n/a", "na", "-", "not stated", "not_stated"}
FLAGS = {
    "below_rate", "no_cash", "exclusivity_conflict", "content_rule", "usage_rights", "deadline_impossible",
    "asks_for_payment", "credential_request", "suspicious_file", "lookalike_domain", "domain_mismatch",
    "free_email_sender", "pressure", "sensitive_info_request", "unverified_history", "ai_instruction",
    "missing_details",
}


class Label(BaseModel):
    """One hand-written answer."""

    id: str
    category: str
    deal_group: str = ""
    brand: str = ""
    platform: str = ""
    deliverables: str = ""
    fee: str = ""
    currency: str = ""
    payment_type: str = ""
    deadline: str = ""
    usage_rights: str = ""
    expected_flags: list[str] = []
    next_step: str = ""
    reason: str = ""
    unsure_about: str = ""


class Miss(BaseModel):
    id: str
    what: str
    expected: str
    got: str


class Scores(BaseModel):
    total: int
    category_correct: int
    category_lenient: int
    category_misses: list[Miss]
    fields: dict[str, dict[str, int]]
    field_misses: list[Miss]
    pairs_correct: int
    wrong_merges: list[tuple[str, str]]
    wrong_splits: list[tuple[str, str]]
    flags_caught: list[Miss]
    flags_missed: list[Miss]
    flags_false: list[Miss]
    steps_total: int
    steps_correct: int
    step_misses: list[Miss]
    critical: list[str]


def wilson(correct: int, total: int) -> tuple[float, float]:
    """95% range for the true accuracy behind a small sample."""
    z = 1.959964
    share = correct / total
    middle = share + z * z / (2 * total)
    spread = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return (middle - spread) / scale, (middle + spread) / scale


def _format_problems(label: Label) -> list[str]:
    """Catch answers that would be scored wrong only because of how they are written."""
    def blank(text: str) -> bool:
        return text.strip().casefold() in BLANK

    good = {
        "deadline": blank(label.deadline) or bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", label.deadline.strip())),
        "payment_type": blank(label.payment_type) or label.payment_type.strip().casefold() in ("cash", "gifting", "mixed"),
        "currency": blank(label.currency) or label.currency.strip().casefold() in ("inr", "usd", "other"),
        "fee": blank(label.fee) or bool(parse_amounts(label.fee)),
    }
    return [f"{label.id}: {field} is {getattr(label, field)!r}" for field, ok in good.items() if not ok]


def check_labels(labels: list[Label], inbox_ids: list[str]) -> list[str]:
    problems = []
    ids = [label.id for label in labels]
    problems += [f"{id}: no label" for id in inbox_ids if id not in ids]
    problems += [f"{id}: labelled more than once" for id, count in Counter(ids).items() if count > 1]
    for label in labels:
        if label.id not in inbox_ids:
            problems.append(f"{label.id}: not in the inbox")
        if label.category not in get_args(Category):
            problems.append(f"{label.id}: category is {label.category or 'blank'!r}")
        if label.next_step not in get_args(NextStep):
            problems.append(f"{label.id}: next step is {label.next_step or 'blank'!r}")
        problems += _format_problems(label)
        unknown = set(label.expected_flags) - FLAGS
        if unknown:
            problems.append(f"{label.id}: unknown flags {', '.join(sorted(unknown))}")
    return problems


WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
WORK = [
    ("youtube_dedicated_video", r"dedicated\b[\w\s]*video|full video"),
    ("youtube_integration", r"integration"),
    ("instagram_reel", r"reel"),
    ("instagram_story", r"stor(?:y|ies)"),
]


def _work(text: str) -> dict[str, int]:
    found: Counter[str] = Counter()
    for part in re.split(r",|\+|&|\band\b", text.casefold()):
        kind = next((name for name, pattern in WORK if re.search(pattern, part)), "other")
        count = re.search(rf"\b\d+\b(?!\s*-?\s*(?:sec|min))|\b(?:{'|'.join(WORDS)})\b", part)
        found[kind] += (int(count[0]) if count[0].isdigit() else WORDS[count[0]]) if count else 1
    return dict(found)


def _comparable(field: str, value: object) -> object:
    """Reduce a value to what matters, so "40k" equals "₹40,000"."""
    if value is None or str(value).strip().casefold() in BLANK or value == {}:
        return None
    text = str(value).strip().casefold()
    if field == "brand":
        return company_name(text)
    if field == "fee":
        amounts = parse_amounts(text)
        return max(amounts) if amounts else text
    if field == "platform":
        known = {name for name in ("instagram", "youtube") if name in text}
        return known or text
    if field == "deliverables":
        return value if isinstance(value, dict) else _work(text)
    if field == "usage_rights":
        if re.search(r"perpetu|forever|unlimited|lifetime|permanent", text):
            return "forever"
        months = parse_months(text)
        return round(months[0], 1) if months else "stated"
    return text


def field_outcome(field: str, expected: object, got: object) -> str:
    want, have = _comparable(field, expected), _comparable(field, got)
    if want is None:
        return "correctly blank" if have is None else "invented"
    if have is None:
        return "missing"
    return "correct" if want == have else "wrong"


def _found(facts: EmailFacts | None) -> dict[str, object]:
    """What the system read in one email, in the same shape as a label."""
    deal = facts.deals[0] if facts and facts.deals else DealFacts()
    work: Counter[str] = Counter()
    for item in deal.deliverables:
        work[item.format] += item.count
    days = [f.value for f in (deal.reply_by, deal.deliver_by, deal.post_on) if f.value]
    return {
        "brand": deal.brand.value, "platform": deal.platform.value, "deliverables": dict(work),
        "fee": deal.fee.amount, "currency": deal.fee.currency if deal.fee.amount is not None else None,
        "payment_type": deal.payment_type, "deadline": min(days, default=None),
        "usage_rights": deal.usage_rights.quote,
    }


def _pairs(groups: list[set[str]]) -> set[tuple[str, str]]:
    return {pair for group in groups for pair in combinations(sorted(group), 2)}


def _label_groups(labels: list[Label]) -> list[list[Label]]:
    groups: dict[str, list[Label]] = {}
    for label in labels:
        name = label.deal_group.strip().casefold()
        groups.setdefault(f"only {label.id}" if name in BLANK else name, []).append(label)
    return list(groups.values())


def _critical(label: Label, email: EmailResult, fee_outcome: str) -> list[str]:
    found = []
    if label.category in ("deal_offer", "needs_more_info") and (
        email.category == "spam" or email.trust == "dont_reply"
    ):
        found.append(f"{label.id}: a real deal was hidden as {email.category}")
    if label.category == "scam_or_phishing" and email.trust == "no_warning":
        found.append(f"{label.id}: a scam got no warning")
    if fee_outcome == "invented":
        found.append(f"{label.id}: a fee was invented")
    return found


def score(result: Result, labels: list[Label]) -> Scores:
    emails = {email.id: email for email in result.emails}
    order = [email.id for email in result.emails]
    labels = sorted(labels, key=lambda label: order.index(label.id))

    category_misses, field_misses, critical = [], [], []
    fields = {field: dict.fromkeys(OUTCOMES, 0) for field in FIELDS}
    lenient = 0
    for label in labels:
        email = emails[label.id]
        if email.category != label.category:
            category_misses.append(Miss(id=label.id, what="category", expected=label.category, got=email.category))
        second = {part.strip() for part in re.split(r"[,;/]|\bor\b", label.unsure_about)}
        lenient += email.category == label.category or email.category in second
        found, outcomes = _found(email.facts), {}
        for field in FIELDS:
            expected = getattr(label, field)
            outcomes[field] = field_outcome(field, expected, found[field])
            fields[field][outcomes[field]] += 1
            if outcomes[field] in ("missing", "invented", "wrong"):
                field_misses.append(Miss(id=label.id, what=f"{field} ({outcomes[field]})",
                                         expected=str(expected or "none"), got=str(found[field] or "none")))
        critical += _critical(label, email, outcomes["fee"])

    groups = _label_groups(labels)
    true_pairs = _pairs([{label.id for label in group} for group in groups])
    found_pairs = _pairs([set(item.deal.email_ids) for item in result.deals])

    caught, missed, false, step_misses = [], [], [], []
    deals = {item.deal.id: item for item in result.deals}
    for group in groups:
        last = group[-1]
        want = {flag for label in group for flag in label.expected_flags}
        have = {flag for label in group for flag in emails[label.id].flags} & FLAGS
        caught += [Miss(id=last.id, what="flag", expected=f, got=f) for f in sorted(want & have)]
        missed += [Miss(id=last.id, what="flag", expected=f, got="none") for f in sorted(want - have)]
        false += [Miss(id=last.id, what="flag", expected="none", got=f) for f in sorted(have - want)]
        step = deals[emails[last.id].deal_ids[0]].next_step
        if step != last.next_step:
            step_misses.append(Miss(id=last.id, what="next step", expected=last.next_step, got=step))

    return Scores(
        total=len(labels), category_correct=len(labels) - len(category_misses), category_lenient=lenient,
        category_misses=category_misses, fields=fields, field_misses=field_misses,
        pairs_correct=len(true_pairs & found_pairs), wrong_merges=sorted(found_pairs - true_pairs),
        wrong_splits=sorted(true_pairs - found_pairs), flags_caught=caught, flags_missed=missed,
        flags_false=false, steps_total=len(groups), steps_correct=len(groups) - len(step_misses),
        step_misses=step_misses, critical=critical,
    )


def baseline_category(email: Email) -> Category:
    """Simple keyword rules, to show what Gemini adds. Written before reading the real inbox."""
    text = f"{email.subject} {email.body}".casefold()

    def has(*words: str) -> bool:
        return any(re.search(rf"\b{word}", text) for word in words)

    if has("otp", "password", "log ?in", "sign in", "verify your", "registration fee", "bank details"):
        return "scam_or_phishing"
    if has("bet", "casino", "crypto", "trading", "fantasy"):
        return "not_a_fit"
    if has("unsubscribe", "seo", "backlink", "followers", "newsletter"):
        return "spam"
    has_pay = bool(re.search(r"₹|\brs\b|\binr\b|\$|\d\s?k\b|lakh|barter|free product", text))
    if has_pay and has("reel", "stor(y|ies)", "video", "post", "integration"):
        return "deal_offer"
    if has("collab", "partner", "brand", "campaign", "sponsor"):
        return "scam_or_phishing" if has_pay and domain_label(email.sender) in FREE_EMAIL else "needs_more_info"
    return "spam"


def _table(misses: list[Miss]) -> str:
    def cell(text: str) -> str:
        return f"`{clean(text).replace('|', '/')}`"

    rows = [f"| {cell(m.id)} | {m.what} | {cell(m.expected)} | {cell(m.got)} |" for m in misses]
    return "\n".join(["| Email | What | Expected | Got |", "|---|---|---|---|", *rows])


def eval_report_md(scores: Scores, baseline_correct: int, mode: str) -> str:
    low, high = wilson(scores.category_correct, scores.total)
    pairs = scores.pairs_correct + len(scores.wrong_splits)
    parts = [
        "# Evaluation",
        f"{scores.total} hand-labelled emails, {mode} Gemini responses.",
        "| What | Score |\n|---|---|\n"
        f"| **Category** | **{scores.category_correct}/{scores.total}** |\n"
        f"| Category, accepting a second answer noted beforehand | {scores.category_lenient}/{scores.total} |\n"
        f"| Category, simple keyword rules | {baseline_correct}/{scores.total} |\n"
        f"| Next step, per deal | {scores.steps_correct}/{scores.steps_total} |\n"
        f"| Email pairs correctly grouped | {scores.pairs_correct}/{pairs} |\n"
        f"| Wrong merges / wrong splits | {len(scores.wrong_merges)} / {len(scores.wrong_splits)} |\n"
        f"| Flags caught / missed / false | {len(scores.flags_caught)} / {len(scores.flags_missed)} / {len(scores.flags_false)} |",
        f"With so few emails, the true category accuracy could be anywhere from {low:.0%} to {high:.0%}.",
        "## Serious mistakes",
        "\n".join(f"- {item}" for item in scores.critical) or "None found in these emails.",
        "## Fields",
        "| Field | " + " | ".join(OUTCOMES) + " |\n|---|" + "---|" * len(OUTCOMES) + "\n"
        + "\n".join(f"| {field} | " + " | ".join(str(counts[o]) for o in OUTCOMES) + " |"
                    for field, counts in scores.fields.items()),
        "## Every mistake",
    ]
    misses = [*scores.category_misses, *scores.step_misses, *scores.field_misses, *scores.flags_missed, *scores.flags_false]
    misses += [Miss(id=f"{a}, {b}", what="grouping", expected="separate", got="merged") for a, b in scores.wrong_merges]
    misses += [Miss(id=f"{a}, {b}", what="grouping", expected="same deal", got="split") for a, b in scores.wrong_splits]
    parts.append(_table(misses) if misses else "None found in these emails.")
    return "\n\n".join(parts) + "\n"
