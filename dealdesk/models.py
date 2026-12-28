"""Data types shared by every step."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class Email(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    sender: str = Field(alias="from")
    subject: str
    body: str
    received_at: datetime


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
