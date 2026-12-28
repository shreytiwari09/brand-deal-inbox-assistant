"""Run every step in order."""

from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from dealdesk.deals import group, lowest_trust, terms_at
from dealdesk.drafts import draft_reply
from dealdesk.llm import CallUsage, ModelClient
from dealdesk.models import (
    Category, Check, Deal, Email, EmailFacts, Flag, NextStep, Profile, ReadEmail, Term, Trust, TrustLevel,
)
from dealdesk.reader import read_email
from dealdesk.rules import categorise, fee_ratio, flags, match_checks, next_step, value_inr
from dealdesk.trust import AGENCY_NOTE, assess, registered_domain
from dealdesk.verify import DATE_RANGE, window_start

DUE_SOON = timedelta(days=3)
WORKERS = 4

Section = Literal["attention", "check", "quick", "none"]

# If one email holds several deals, it takes the category that matters most.
CATEGORY_ORDER: list[Category] = ["scam_or_phishing", "deal_offer", "needs_more_info", "not_a_fit", "spam"]


class DealResult(BaseModel):
    deal: Deal
    category: Category
    checks: list[Check]
    flags: list[Flag]
    next_step: NextStep
    your_call: bool
    value_inr: int | None
    due: date | None
    section: Section
    draft: str | None
    unread: bool = False


class EmailResult(BaseModel):
    id: str
    sender: str
    subject: str
    category: Category
    reason: str
    deal_ids: list[str]
    problems: list[str]
    trust: TrustLevel | None
    flags: list[str]
    facts: EmailFacts | None


class Result(BaseModel):
    mode: Literal["saved", "live"]
    deals: list[DealResult]
    emails: list[EmailResult]
    usage: list[CallUsage]


def _must_pay(trust: Trust) -> bool:
    return any(flag.code == "asks_for_payment" and flag.quote for flag in trust.flags)


def _category(read: ReadEmail, trust: Trust, terms: dict[str, Term], profile: Profile) -> Category:
    if any(flag.code == "suspected_scam" and flag.quote for flag in trust.flags):
        return "scam_or_phishing"
    checks = match_checks(terms, profile, _must_pay(trust))
    return categorise(read.model_copy(update={"trust": trust}), terms, checks)


def _email_category(read: dict[str, ReadEmail], id: str, deal: Deal, profile: Profile) -> Category:
    """Judge an email together with the earlier emails in its deal, not later ones."""
    trust = read[id].trust
    if trust is None:
        return "needs_more_info"
    if trust.level == "dont_reply":
        return "scam_or_phishing"
    for earlier in deal.email_ids[: deal.email_ids.index(id)]:
        if read[earlier].trust:
            trust = lowest_trust(trust, read[earlier].trust)
    return _category(read[id], trust, terms_at(deal, id), profile)


def _email_flags(read: dict[str, ReadEmail], id: str, deal: Deal, profile: Profile) -> set[str]:
    """The flags as they stood when this email arrived."""
    trust = read[id].trust or Trust()
    then = deal.model_copy(update={"terms": terms_at(deal, id), "trust": trust})
    checks = match_checks(then.terms, profile, _must_pay(trust))
    return {flag.code for flag in flags(then, checks, profile, _email_category(read, id, deal, profile))}


def _next_deadline(terms: dict[str, Term], today: date) -> date | None:
    days = []
    for name in ("reply_by", "deliver_by", "post_on"):
        if name in terms and terms[name].status == "stated" and not terms[name].check_this:
            last = date.fromisoformat(terms[name].value)
            quote = terms[name].quote or ""
            if name == "post_on" and DATE_RANGE.search(quote):
                days.append(window_start(quote, last))
            days.append(last)
    return min((day for day in days if day >= today), default=None)


def _section(category: Category, trust: Trust, step: NextStep) -> Section:
    if trust.level == "dont_reply" or category == "spam":
        return "none"
    if trust.level == "check_first" or category == "scam_or_phishing":
        return "check"
    return "quick" if step == "decline" else "attention"


def _decide(deal: Deal, read: dict[str, ReadEmail], profile: Profile, client: ModelClient) -> DealResult:
    checks = match_checks(deal.terms, profile, _must_pay(deal.trust))
    unread = all(read[id].facts is None for id in deal.email_ids)
    # Every email in the deal counts, so a polite follow-up can't hide an earlier warning.
    category = _category(read[deal.email_ids[-1]], deal.trust, deal.terms, profile)
    step, your_call = next_step(category, deal.trust, checks, deal.terms, profile)
    return DealResult(
        deal=deal, category=category, checks=checks, flags=flags(deal, checks, profile, category),
        next_step=step, your_call=your_call, value_inr=value_inr(deal.terms, profile),
        due=_next_deadline(deal.terms, profile.today), section=_section(category, deal.trust, step),
        draft=None if unread else draft_reply(deal, step, checks, category, profile, client), unread=unread,
    )


def _order(result: DealResult, today: date) -> tuple:
    soon = result.due is not None and result.due <= today + DUE_SOON
    return (not soon, result.due if soon else date.max, result.value_inr is None, -(result.value_inr or 0))


def run(
    inbox: list[Email], profile: Profile, client: ModelClient, own_phone: str | None,
    mode: Literal["saved", "live"], executor: Callable[[int], Executor] | None = None,
) -> Result:
    """`executor` makes what runs the calls, given a number of workers. The default uses threads."""
    make_pool = executor or ThreadPoolExecutor
    def read_one(email: Email) -> ReadEmail:
        facts, problems = read_email(email, profile, client, own_phone)
        return ReadEmail(email=email, facts=facts, problems=problems)

    with make_pool(WORKERS) as pool:
        read = list(pool.map(read_one, inbox))
    # Oldest first, so an agency that introduced itself once stays explained.
    agencies: set[str] = set()
    for item in read:
        if item.facts:
            item.trust = assess(item.email, item.facts, fee_ratio(item.facts, profile), agencies)
            if AGENCY_NOTE in item.trust.notes:
                agencies.add(registered_domain(item.email.sender))
    by_id = {item.email.id: item for item in read}

    deals = group(read, client)
    with make_pool(WORKERS) as pool:
        results = list(pool.map(lambda deal: _decide(deal, by_id, profile, client), deals))

    emails = []
    for item in read:
        own = [deal for deal in deals if item.email.id in deal.email_ids]
        categories = [_email_category(by_id, item.email.id, deal, profile) for deal in own]
        emails.append(EmailResult(
            id=item.email.id, sender=item.email.sender, subject=item.email.subject,
            category=min(categories, key=CATEGORY_ORDER.index),
            reason=item.facts.reason if item.facts else "Could not be read",
            deal_ids=[deal.id for deal in own], problems=item.problems,
            trust=item.trust.level if item.trust else None, facts=item.facts,
            flags=sorted(set().union(*(_email_flags(by_id, item.email.id, deal, profile) for deal in own))),
        ))
    results.sort(key=lambda r: _order(r, profile.today))
    return Result(mode=mode, deals=results, emails=emails, usage=sorted(client.usage, key=lambda u: u.label))
