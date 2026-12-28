"""Data types shared by every step."""

from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

IST = timezone(timedelta(hours=5, minutes=30))


class Email(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    sender: str = Field(alias="from")
    subject: str
    body: str
    received_at: datetime

    @field_validator("subject", "body", mode="before")
    @classmethod
    def _missing_text_is_empty(cls, value: Any) -> Any:
        return "" if value is None else value

    @field_validator("received_at")
    @classmethod
    def _assume_indian_time(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=IST)


class Exclusivity(BaseModel):
    brand: str
    category: str
    until: date
    terms: str


class Profile(BaseModel):
    name: str
    email: str
    niche: str
    languages: list[str]
    platforms: dict[str, dict[str, str | int]]
    base_rates_inr: dict[str, int]
    currency_note: str
    current_exclusivity: list[Exclusivity]
    content_rules: list[str]
    usage_rights_policy: str
    today: date


Category = Literal[
    "deal_offer", "needs_more_info", "not_a_fit", "scam_or_phishing", "spam"
]
Status = Literal["stated", "ambiguous", "not_stated", "withdrawn"]
DeliverableFormat = Literal[
    "instagram_reel",
    "instagram_story",
    "youtube_integration",
    "youtube_dedicated_video",
    "other",
]


class Fact(BaseModel):
    """One thing an email says, with the exact words that say it."""

    value: str | None = None
    quote: str | None = None
    status: Status = "not_stated"
    check_this: bool = False


class Fee(BaseModel):
    amount: float | None = None
    currency: Literal["INR", "USD", "other"] | None = None
    basis: Literal["total", "per_item"] = "total"
    quote: str | None = None
    status: Status = "not_stated"
    check_this: bool = False


class Deliverable(BaseModel):
    format: DeliverableFormat
    count: int
    quote: str
    check_this: bool = False


class RuleHit(BaseModel):
    """A profile rule this deal breaks, by its position in the profile's list."""

    index: int
    quote: str
    check_this: bool = False


class DealFacts(BaseModel):
    brand: Fact = Fact()
    sender_org: Fact = Fact()
    contact: Fact = Fact()
    campaign: Fact = Fact()
    product: Fact = Fact()
    platform: Fact = Fact()
    deliverables: list[Deliverable] = []
    deliverables_change: Literal["full", "added"] = "full"
    fee: Fee = Fee()
    payment_type: Literal["cash", "gifting", "mixed", "not_stated"] = "not_stated"
    reply_by: Fact = Fact()
    deliver_by: Fact = Fact()
    post_on: Fact = Fact()
    usage_rights: Fact = Fact()
    usage_months: float | None = None
    usage_perpetual: bool = False
    exclusivity_asked: Fact = Fact()
    payment_terms: Fact = Fact()
    niche_fit: Literal["yes", "no", "unclear"] = "unclear"
    rule_hits: list[RuleHit] = []
    exclusivity_hits: list[RuleHit] = []


SuspicionKind = Literal[
    "credential_request",
    "outside_login",
    "suspicious_file",
    "overpayment",
    "asks_for_payment",
    "sensitive_info_request",
    "pressure",
    "claims_past_work",
    "ai_instruction",
]


class Suspicion(BaseModel):
    kind: SuspicionKind
    quote: str
    check_this: bool = False


class EmailFacts(BaseModel):
    suggested_category: Category
    reason: str
    reason_quote: str | None = None
    deals: list[DealFacts] = []
    suspicions: list[Suspicion] = []


class Flag(BaseModel):
    """One risk, in words the creator can understand."""

    code: str
    reason: str
    quote: str | None = None


TrustLevel = Literal["dont_reply", "check_first", "no_warning"]


class Trust(BaseModel):
    level: TrustLevel = "no_warning"
    flags: list[Flag] = []
    notes: list[str] = []


class ReadEmail(BaseModel):
    """An email with what we learned from it. No facts means it could not be read."""

    email: Email
    facts: EmailFacts | None = None
    trust: Trust | None = None
    problems: list[str] = []


class Term(BaseModel):
    """One deal term and the email it came from."""

    value: Any = None
    quote: str | None = None
    status: Status = "stated"
    email_id: str
    check_this: bool = False


class Usage(BaseModel):
    text: str
    months: float | None = None
    perpetual: bool = False


class Deal(BaseModel):
    id: str
    email_ids: list[str]
    terms: dict[str, Term] = {}
    history: list[tuple[str, Term]] = []
    trust: Trust = Trust()
    possible_same_as: list[str] = []
    claims_same_as: str | None = None


class Check(BaseModel):
    """One of the five match checks."""

    name: Literal["niche", "exclusivity", "content_rules", "pay", "usage"]
    result: Literal["pass", "fail", "not_stated"]
    reason: str


NextStep = Literal["accept", "negotiate", "ask_for_details", "decline", "ignore", "report"]
