from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, HttpUrl, model_validator


class PolicyMetadata(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=80)
    effective_from: date
    effective_to: date | None = None
    source_url: HttpUrl | None = None
    synthetic: bool = True

    @model_validator(mode='after')
    def valid_dates_and_source(self):
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError('Effective end date precedes start date')
        if not self.synthetic and not self.source_url:
            raise ValueError('A verified public source URL is required for real policy documents')
        return self


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    policy_ids: list[UUID] = Field(default_factory=list, max_length=2)
    version: str | None = Field(None, max_length=80)
    effective_date: date | None = None


class QueryPlan(BaseModel):
    query: str = Field(max_length=4000)
    intent: Literal['question', 'comparison', 'eligibility', 'checklist', 'out_of_scope']


class Claim(BaseModel):
    text: str = Field(max_length=1200)
    source_id: str
    quote: str = Field(min_length=12, max_length=1600)


class GroundedAnswer(BaseModel):
    insufficient: bool
    clarification: str | None = Field(default=None, max_length=300)
    claims: list[Claim] = Field(default_factory=list, max_length=10)


class GroundingVerdict(BaseModel):
    supported: bool
