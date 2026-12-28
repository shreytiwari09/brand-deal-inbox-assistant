"""Builders for invented emails and facts."""

from datetime import datetime

from dealdesk.models import DealFacts, Email, EmailFacts, Fact, Fee


def make_email(body="Hello", id="e1", sender="Asha <asha@glowtech.example>",
               subject="Collab", received_at="2026-11-11T10:00:00+05:30"):
    return Email(id=id, sender=sender, subject=subject, body=body,
                 received_at=datetime.fromisoformat(received_at))


def stated(value, quote=None):
    return Fact(value=value, quote=quote or value, status="stated")


def fee(amount, quote=None, currency="INR", status="stated"):
    return Fee(amount=amount, currency=currency, quote=quote or f"{amount}", status=status)


def make_facts(*deals, category="deal_offer", suspicions=(), reason="", reason_quote=None):
    return EmailFacts(suggested_category=category, reason=reason, reason_quote=reason_quote,
                      deals=list(deals), suspicions=list(suspicions))


def make_deal(**fields):
    return DealFacts(**fields)


class FakeClient:
    """Stands in for Gemini. Returns prepared answers in order."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []
        self.usage = []

    def ask(self, system, payload, schema, label):
        self.calls.append((system, payload, label))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
