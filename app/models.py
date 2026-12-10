"""Typed models for the accounts receivable (AR) workflow.

Ideas adapted from arXiv:2611.26649, arXiv:2602.24068 and arXiv:2602.05723. The citations are
unverified, and none of these papers is reproduced here.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field, field_validator


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    ISSUED = "issued"
    PARTIALLY_PAID = "partially_paid"
    OVERDUE = "overdue"
    DISPUTED = "disputed"
    PAID = "paid"


class LineItem(BaseModel):
    sku: str
    description: str
    quantity: int = Field(gt=0)
    unit_price_usd: float = Field(ge=0.0)
    tax_rate: float = Field(ge=0.0, le=0.5, default=0.0)

    @property
    def subtotal(self) -> float:
        return round(self.quantity * self.unit_price_usd, 2)

    @property
    def tax_amount(self) -> float:
        return round(self.subtotal * self.tax_rate, 2)

    @property
    def line_total(self) -> float:
        return round(self.subtotal + self.tax_amount, 2)


class InvoiceRecord(BaseModel):
    invoice_id: str
    customer_id: str
    customer_name: str
    issue_date: date
    due_date: date
    status: InvoiceStatus
    currency: str = "USD"
    line_items: list[LineItem]
    amount_paid_usd: float = Field(ge=0.0, default=0.0)
    late_fee_rate_monthly: float = Field(ge=0.0, le=0.10, default=0.015)
    last_updated_iso: str
    dispute_note: str | None = None

    @property
    def computed_subtotal(self) -> float:
        return round(sum(item.subtotal for item in self.line_items), 2)

    @property
    def computed_tax(self) -> float:
        return round(sum(item.tax_amount for item in self.line_items), 2)

    @property
    def computed_total(self) -> float:
        return round(sum(item.line_total for item in self.line_items), 2)

    @property
    def outstanding_principal(self) -> float:
        return round(max(0.0, self.computed_total - self.amount_paid_usd), 2)


class ARPolicy(BaseModel):
    """Policy limits used by the replies and the judge. The $5,000 supervisor threshold is never enforced."""

    max_auto_discount_pct: float = Field(default=5.0, ge=0.0, le=25.0)
    max_payment_plan_installments: int = Field(default=3, ge=1, le=12)
    late_fee_waiver_limit_usd: float = Field(default=150.0, ge=0.0)
    require_supervisor_above_usd: float = Field(default=5000.0, ge=0.0)
    materiality_tolerance_pct: float = Field(default=0.01, ge=0.0, le=5.0)


class CalculationContract(BaseModel):
    """Deterministic Python calculation result."""

    invoice_id: str
    as_of_date: date
    subtotal_usd: float
    tax_usd: float
    invoice_total_usd: float
    amount_paid_usd: float
    outstanding_principal_usd: float
    days_past_due: int
    aging_bucket: Literal["current", "1-30", "31-60", "61-90", "90+"]
    accrued_late_fee_usd: float
    total_balance_due_usd: float
    cross_footing_ok: bool
    python_expression_audit: str


class AtomicClaim(BaseModel):
    claim_type: Literal["amount", "date", "status", "policy", "entity"]
    claim_text: str
    expected_value: str
    observed_value: str
    grounded: bool
    severity: Literal["none", "minor", "critical"] = "none"


class JudgeVerdict(BaseModel):
    """Result of the pattern-based checks. `faithfulness_score` is a heuristic, never fitted to data."""

    passed: bool
    faithfulness_score: float = Field(ge=0.0, le=1.0)
    deterministic_checks_passed: bool
    abstained: bool = False
    hallucinated_spans: list[str] = Field(default_factory=list)
    atomic_claims: list[AtomicClaim] = Field(default_factory=list)
    rationale: str
    latency_ms: float = Field(ge=0.0)


class LatencyBreakdown(BaseModel):
    """Local CPU timings. No voice latency has been measured, so the voice fields stay empty."""

    triage_ms: float = Field(ge=0.0)
    rag_cache_ms: float = Field(ge=0.0)
    finance_ms: float = Field(ge=0.0)
    editor_and_repair_ms: float = Field(ge=0.0)
    judge_gate_ms: float = Field(ge=0.0)
    # Voice timing fields: never measured, and no code in this project sets them
    semantic_eou_ms: float | None = None
    stt_ms: float | None = None
    llm_ttft_ms: float | None = None
    tts_ttfb_ms: float | None = None

    @computed_field
    @property
    def measured_backend_ms(self) -> float:
        return round(
            self.triage_ms
            + self.rag_cache_ms
            + self.finance_ms
            + self.editor_and_repair_ms
            + self.judge_gate_ms,
            3,
        )


class AgentHandoffStep(BaseModel):
    tier: Literal["Triage", "Research", "Finance", "Editor/Supervisor"]
    action: str
    summary: str
    elapsed_ms: float
    contract_verified: bool = True


class VoiceCallRequest(BaseModel):
    caller_name: str = Field(min_length=1, max_length=120)
    utterance: str = Field(min_length=2, max_length=1000)
    invoice_id: str | None = None
    requested_discount_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    requested_installments: int = Field(default=1, ge=1, le=24)
    simulate_barge_in: bool = False
    barge_in_char_offset: int | None = None
    as_of_date: date | None = None

    @field_validator("invoice_id")
    @classmethod
    def normalize_invoice_id(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        return v or None


class VoiceCallResponse(BaseModel):
    call_id: str
    invoice_id: str | None
    status: Literal["resolved", "escalated", "refused_out_of_bounds", "abstained"]
    spoken_response: str
    delivered_transcript: str
    barge_in_truncated: bool
    handoff_trace: list[AgentHandoffStep]
    calculation: CalculationContract | None
    judge_verdict: JudgeVerdict
    latency: LatencyBreakdown
    rag_cache_hit: bool
    audit_payload: dict[str, Any]
