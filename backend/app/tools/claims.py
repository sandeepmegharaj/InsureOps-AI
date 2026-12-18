from decimal import Decimal, ROUND_HALF_UP
from typing import Literal
from pydantic import BaseModel, Field, model_validator
from langchain_core.tools import tool


class EstimateInput(BaseModel):
    requested: Decimal = Field(ge=0)
    excluded: Decimal = Field(ge=0)
    room_excess: Decimal = Field(ge=0)
    deductible: Decimal = Field(ge=0)
    copay_percent: Decimal = Field(ge=0, le=100)
    available_sum: Decimal = Field(ge=0)
    policy_evidence_verified: bool
    eligibility_verified: bool
    documentation_complete: bool

    @model_validator(mode='after')
    def amounts_consistent(self):
        if self.excluded + self.room_excess > self.requested:
            raise ValueError('Deductions exceed the requested amount')
        return self


@tool(args_schema=EstimateInput)
def calculate_eligible_amount(requested: Decimal, excluded: Decimal, room_excess: Decimal,
                              deductible: Decimal, copay_percent: Decimal, available_sum: Decimal,
                              policy_evidence_verified: bool, eligibility_verified: bool,
                              documentation_complete: bool) -> dict:
    """Calculate a provisional synthetic claim estimate only when inputs are verified.

    The caller must verify all policy terms, eligibility and document completeness.
    No payment or claim decision is performed by this read-only calculation.
    """
    if not all((policy_evidence_verified, eligibility_verified, documentation_complete)):
        return {'status': 'needs_review', 'estimate': None,
                'reason': 'Policy terms, eligibility and documents must all be verified.'}
    remaining = max(Decimal('0'), requested - excluded - room_excess - deductible)
    estimate = min(available_sum, remaining * (Decimal('1') - copay_percent / Decimal('100')))
    return {'status': 'estimated', 'estimate': str(estimate.quantize(Decimal('1'), rounding=ROUND_HALF_UP)),
            'currency': 'INR', 'provisional': True}


class RequiredDocumentsInput(BaseModel):
    required: list[str] = Field(max_length=50)
    received: list[str] = Field(max_length=50)


@tool(args_schema=RequiredDocumentsInput)
def check_required_documents(required: list[str], received: list[str]) -> dict:
    """Compare verified policy document requirements against readable claim document types."""
    present = {value.strip().casefold() for value in received if value.strip()}
    missing = [value for value in required if value.strip() and value.strip().casefold() not in present]
    return {'complete': bool(required) and not missing, 'missing': missing,
            'uncertain': not bool(required)}


class ReviewDecision(BaseModel):
    action: Literal['approve_claim', 'reject_claim', 'request_information', 'reject_recommendation']
    reason: str = Field(min_length=1, max_length=2000)
