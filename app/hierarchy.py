"""Deterministic four-stage accounts receivable (AR) orchestrator.

Each "agent" name below is a deterministic Python stage. No language model is called.
  Stage 1: Triage              - rule-based intent and policy-request extraction
                                 (the caller is not authenticated)
  Stage 2: Research            - ID-only invoice lookup with a timestamp freshness check
  Stage 3: Finance             - deterministic Python math (aging, late fee, balance)
  Stage 4: Editor / Supervisor - policy limits, reply template and judge check, then a bounded
                                 template fallback (max_repairs=2), or it abstains

Replies are information or proposals only. Nothing is saved: no discount, waiver, payment plan,
dispute, ticket or transfer. `status` is an internal status code; `resolved` does not mean an
action was completed, and `escalated` does not mean a ticket or transfer exists.

The normal and fallback replies use the same template, so a rejected template reply is not judged
again. Only tests with injected drafts exercise a successful fallback. Barge-in is simulated by
truncating text. Timings cover local CPU code only. The default as-of date is fixed (2026-11-29);
the LiveKit worker uses today's date.

Structure adapted from arXiv:2602.24068. The citation is unverified, and the paper is not
reproduced here.
"""

from __future__ import annotations

import re
import time
import uuid
from datetime import date

from app.judge import ARFaithfulnessJudge, NUM_WORD_PATTERN, format_pct, parse_spoken_number
from app.ledger import ARLedger, compute_ar_contract
from app.models import (
    AgentHandoffStep,
    ARPolicy,
    CalculationContract,
    InvoiceRecord,
    InvoiceStatus,
    JudgeVerdict,
    LatencyBreakdown,
    VoiceCallRequest,
    VoiceCallResponse,
)
from app.rag_cache import VoiceAgentRAGCache

UTTERANCE_DISCOUNT_RE = re.compile(
    rf"\b(\d+(?:\.\d+)?|{NUM_WORD_PATTERN})\s*(?:%|percent\b)\s*(?:off|discount)?\b|"
    rf"\b(?:knock\s+off|take\s+off|cut|discount\s+of)\s+(\d+(?:\.\d+)?|{NUM_WORD_PATTERN})\s*(?:%|percent\b)",
    re.IGNORECASE,
)
UTTERANCE_INSTALLMENTS_RE = re.compile(
    rf"\b(\d+|{NUM_WORD_PATTERN})[\s-]+(?:monthly\s+)?(?:installments?|payments?)\b",
    re.IGNORECASE,
)
UTTERANCE_WAIVER_RE = re.compile(
    r"\b(?:waiv\w*|drop\w*|remov\w*|forgiv\w*)\s+(?:the\s+)?(?:whole\s+|entire\s+|full\s+|my\s+)?late\s+fees?\b",
    re.IGNORECASE,
)


NOT_APPLIED = "Nothing has been applied, and your current balance is unchanged."
NEEDS_REVIEW = "This needs human review. I have not created a ticket or transferred the call."


def _to_number(token: str) -> float | None:
    token = token.strip().lower()
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        return float(token)
    return parse_spoken_number(token)


def extract_policy_requests_from_utterance(req: VoiceCallRequest) -> tuple[float, int, bool]:
    """Extract (discount_pct, installments, late_fee_waiver_requested) from utterance when unset."""
    discount_pct = req.requested_discount_pct
    installments = req.requested_installments
    text = req.utterance

    if discount_pct <= 0.0:
        m = UTTERANCE_DISCOUNT_RE.search(text)
        if m:
            raw = m.group(1) or m.group(2)
            if raw:
                val = _to_number(raw)
                if val is not None and 0.0 < val <= 100.0:
                    discount_pct = val

    if installments <= 1:
        m = UTTERANCE_INSTALLMENTS_RE.search(text)
        if m:
            val = _to_number(m.group(1))
            if val is not None and 2 <= int(val) <= 24:
                installments = int(val)

    waiver_requested = bool(UTTERANCE_WAIVER_RE.search(text))
    return discount_pct, installments, waiver_requested


class HierarchicalAROrchestrator:
    def __init__(
        self,
        ledger: ARLedger | None = None,
        policy: ARPolicy | None = None,
        judge: ARFaithfulnessJudge | None = None,
        max_repairs: int = 2,
    ) -> None:
        self.ledger = ledger or ARLedger()
        self.rag_cache = VoiceAgentRAGCache(self.ledger)
        self.rag_cache.warm_all()
        self.policy = policy or ARPolicy()
        self.judge = judge or ARFaithfulnessJudge()
        self.max_repairs = max_repairs

    def process_voice_turn(self, req: VoiceCallRequest) -> VoiceCallResponse:
        call_id = f"call-{uuid.uuid4().hex[:8]}"
        as_of = req.as_of_date or date(2026, 11, 29)
        trace: list[AgentHandoffStep] = []

        # --- Stage 1: Triage (rule-based intent and policy-request extraction) ---
        t1 = time.perf_counter()
        eff_discount_pct, eff_installments, waiver_requested = extract_policy_requests_from_utterance(req)
        intent = self._classify_intent(req, eff_discount_pct, eff_installments, waiver_requested)
        t1_ms = round((time.perf_counter() - t1) * 1000, 3)
        trace.append(
            AgentHandoffStep(
                tier="Triage",
                action="intent_and_entity_extraction",
                summary=(
                    f"Caller '{req.caller_name}' classified as intent='{intent}' "
                    f"(discount={eff_discount_pct}%, installments={eff_installments}, waiver={waiver_requested})."
                ),
                elapsed_ms=t1_ms,
            )
        )

        # --- Stage 2: Research (ID-only lookup with a timestamp check) ---
        invoice, cache_hit, rag_ms = self.rag_cache.fast_lookup(
            utterance=req.utterance,
            explicit_invoice_id=req.invoice_id,
        )
        if invoice is None:
            trace.append(
                AgentHandoffStep(
                    tier="Research",
                    action="invoice_not_identified",
                    summary="Could not identify exactly one invoice; asking the caller to repeat the full ID.",
                    elapsed_ms=rag_ms,
                    contract_verified=False,
                )
            )
            t4 = time.perf_counter()
            spoken = (
                f"Hi {req.caller_name}, I could not identify exactly one invoice from that request. "
                "Please repeat the full invoice number in the format INV-YYYY-NNNN."
            )
            verdict = self.judge.evaluate(spoken, None, None, self.policy)
            t4_ms = round((time.perf_counter() - t4) * 1000, 3)
            latency = LatencyBreakdown(
                triage_ms=t1_ms,
                rag_cache_ms=rag_ms,
                finance_ms=0.0,
                editor_and_repair_ms=t4_ms,
                judge_gate_ms=verdict.latency_ms,
            )
            return VoiceCallResponse(
                call_id=call_id,
                invoice_id=None,
                status="refused_out_of_bounds",
                spoken_response=spoken,
                delivered_transcript=spoken,
                barge_in_truncated=False,
                handoff_trace=trace,
                calculation=None,
                judge_verdict=verdict,
                latency=latency,
                rag_cache_hit=False,
                audit_payload={
                    "intent": intent,
                    "reason": "invoice_not_identified",
                    "repair_attempts": 0,
                    "action_persisted": False,
                },
            )

        trace.append(
            AgentHandoffStep(
                tier="Research",
                action="invoice_lookup",
                summary=(
                    f"Routed to {invoice.invoice_id} ({invoice.customer_name}, "
                    f"status={invoice.status.value}, updated={invoice.last_updated_iso}, "
                    f"cache_hit={cache_hit})."
                ),
                elapsed_ms=rag_ms,
                contract_verified=True,
            )
        )

        # --- Stage 3: Finance (deterministic Python math) ---
        t3 = time.perf_counter()
        calc = compute_ar_contract(invoice, as_of=as_of)
        t3_ms = round((time.perf_counter() - t3) * 1000, 3)
        trace.append(
            AgentHandoffStep(
                tier="Finance",
                action="deterministic_reconciliation",
                summary=(
                    f"Computed as of {calc.as_of_date.isoformat()}: balance=${calc.total_balance_due_usd:.2f} "
                    f"(principal=${calc.outstanding_principal_usd:.2f}, "
                    f"late_fee=${calc.accrued_late_fee_usd:.2f}, "
                    f"aging={calc.aging_bucket}, cross_footing={calc.cross_footing_ok})."
                ),
                elapsed_ms=t3_ms,
                contract_verified=calc.cross_footing_ok,
            )
        )

        # --- Stage 4: Editor / Supervisor, judge check and bounded template fallback ---
        t4 = time.perf_counter()
        status, spoken, policy_note = self._draft_supervised_response(
            req, invoice, calc, intent, eff_discount_pct, eff_installments, waiver_requested
        )
        verdict = self.judge.evaluate(spoken, invoice, calc, self.policy)
        total_judge_ms = verdict.latency_ms

        # `repair_attempts` counts only fallback texts that are new and are judged. Text that was
        # already rejected is never judged again: the judge is deterministic, so it would fail again.
        repair_attempts = 0
        repair_history: list[dict] = []
        repair_stopped_reason: str | None = None
        rejected_texts = {spoken}
        while not verdict.passed and repair_attempts < self.max_repairs:
            candidate_status, candidate, candidate_note = self._repair_grounded_response(
                req, invoice, calc, intent, eff_discount_pct, eff_installments, waiver_requested, verdict
            )
            if candidate in rejected_texts:
                repair_stopped_reason = "fallback_already_rejected"
                trace.append(
                    AgentHandoffStep(
                        tier="Editor/Supervisor",
                        action="fallback_not_rejudged",
                        summary="The fallback text was already rejected, so it was not judged again.",
                        elapsed_ms=0.0,
                        contract_verified=False,
                    )
                )
                break

            repair_attempts += 1
            rejected_verdict = verdict
            status, spoken, policy_note = candidate_status, candidate, candidate_note
            verdict = self.judge.evaluate(spoken, invoice, calc, self.policy)
            total_judge_ms = round(total_judge_ms + verdict.latency_ms, 3)
            if not verdict.passed:
                rejected_texts.add(spoken)
            repair_history.append(
                {
                    "attempt": repair_attempts,
                    "rejected_spans": list(rejected_verdict.hallucinated_spans),
                    "rationale": rejected_verdict.rationale,
                    "passed": verdict.passed,
                }
            )
            trace.append(
                AgentHandoffStep(
                    tier="Editor/Supervisor",
                    action=f"template_fallback_{repair_attempts}",
                    summary=(
                        f"Judge rejected the previous text (violations={rejected_verdict.hallucinated_spans}); "
                        f"judged a new template fallback (attempt {repair_attempts}/{self.max_repairs}, "
                        f"passed={verdict.passed})."
                    ),
                    elapsed_ms=verdict.latency_ms,
                    contract_verified=verdict.passed,
                )
            )

        if not verdict.passed:
            status = "abstained"
            policy_note = "abstained_reply_not_verified"
            spoken = (
                f"I could not verify my reply about invoice {invoice.invoice_id}, so I am not quoting "
                f"any figures. {NEEDS_REVIEW}"
            )

        # Simulated barge-in: truncate the text at a chosen offset (no audio is involved)
        delivered = spoken
        barge_in_truncated = False
        if req.simulate_barge_in:
            cutoff = req.barge_in_char_offset if req.barge_in_char_offset is not None else max(40, len(spoken) // 2)
            cutoff = max(10, min(cutoff, len(spoken)))
            delivered = spoken[:cutoff].rstrip() + " [BARGE-IN TRUNCATED]"
            barge_in_truncated = True

        t4_ms = round((time.perf_counter() - t4) * 1000, 3)
        editor_only_ms = round(max(0.0, t4_ms - total_judge_ms), 3)
        trace.append(
            AgentHandoffStep(
                tier="Editor/Supervisor",
                action="policy_and_judge_gate",
                summary=(
                    f"Policy='{policy_note}' | Judge passed={verdict.passed} "
                    f"(faithfulness={verdict.faithfulness_score:.2f}, repairs={repair_attempts}, "
                    f"barge_in_truncated={barge_in_truncated})."
                ),
                elapsed_ms=t4_ms,
                contract_verified=verdict.passed,
            )
        )

        latency = LatencyBreakdown(
            triage_ms=t1_ms,
            rag_cache_ms=rag_ms,
            finance_ms=t3_ms,
            editor_and_repair_ms=editor_only_ms,
            judge_gate_ms=total_judge_ms,
        )

        return VoiceCallResponse(
            call_id=call_id,
            invoice_id=invoice.invoice_id,
            status=status,
            spoken_response=spoken,
            delivered_transcript=delivered,
            barge_in_truncated=barge_in_truncated,
            handoff_trace=trace,
            calculation=calc,
            judge_verdict=verdict,
            latency=latency,
            rag_cache_hit=cache_hit,
            audit_payload={
                "intent": intent,
                "policy_note": policy_note,
                "as_of_date": as_of.isoformat(),
                "python_audit": calc.python_expression_audit,
                "barge_in_truncated": barge_in_truncated,
                "repair_attempts": repair_attempts,
                "repair_history": repair_history,
                "repair_stopped_reason": repair_stopped_reason,
                "action_persisted": False,
            },
        )

    def _classify_intent(
        self,
        req: VoiceCallRequest,
        discount_pct: float,
        installments: int,
        waiver_requested: bool,
    ) -> str:
        text = req.utterance.lower()
        if waiver_requested:
            return "late_fee_waiver_request"
        if discount_pct > 0 or "discount" in text:
            return "discount_or_waiver_request"
        if installments > 1 or "installment" in text or "payment plan" in text:
            return "payment_plan_request"
        if "dispute" in text or "wrong" in text or "duplicate" in text or "charge" in text:
            return "invoice_dispute"
        return "balance_and_status_inquiry"

    def _repair_grounded_response(
        self,
        req: VoiceCallRequest,
        invoice: InvoiceRecord,
        calc: CalculationContract,
        intent: str,
        discount_pct: float,
        installments: int,
        waiver_requested: bool,
        failed_verdict: JudgeVerdict,
    ) -> tuple[str, str, str]:
        """Template fallback: rebuilds the reply from the same template and inputs as the draft."""
        status, repaired_spoken, policy_note = self._build_canonical_response(
            req, invoice, calc, intent, discount_pct, installments, waiver_requested
        )
        return status, repaired_spoken, f"{policy_note} (template fallback after {len(failed_verdict.hallucinated_spans)} violation(s))"

    def _draft_supervised_response(
        self,
        req: VoiceCallRequest,
        invoice: InvoiceRecord,
        calc: CalculationContract,
        intent: str,
        discount_pct: float = 0.0,
        installments: int = 1,
        waiver_requested: bool = False,
    ) -> tuple[str, str, str]:
        return self._build_canonical_response(
            req, invoice, calc, intent, discount_pct, installments, waiver_requested
        )

    def _build_canonical_response(
        self,
        req: VoiceCallRequest,
        invoice: InvoiceRecord,
        calc: CalculationContract,
        intent: str,
        discount_pct: float,
        installments: int,
        waiver_requested: bool,
    ) -> tuple[str, str, str]:
        greeting = f"Hi {req.caller_name}"
        as_of = calc.as_of_date.isoformat()
        inv_id = invoice.invoice_id

        if invoice.status == InvoiceStatus.PAID:
            complaint_note = " I have not recorded a dispute." if intent == "invoice_dispute" else ""
            return (
                "resolved",
                (
                    f"{greeting}, invoice {inv_id} for {invoice.customer_name} is marked paid in full "
                    f"(${invoice.amount_paid_usd:.2f} received). As of {as_of}, your current balance due "
                    f"is $0.00, so no further payment is needed.{complaint_note}"
                ),
                "ledger_status_paid",
            )

        # Only the ledger status decides this. `dispute_note` is never spoken.
        if invoice.status == InvoiceStatus.DISPUTED:
            return (
                "escalated",
                (
                    f"{greeting}, the ledger status of invoice {inv_id} is disputed. As of {as_of}, the "
                    f"principal is ${calc.outstanding_principal_usd:.2f} and the accrued late fee is "
                    f"${calc.accrued_late_fee_usd:.2f}. {NEEDS_REVIEW}"
                ),
                "ledger_status_disputed_needs_review",
            )

        if intent == "invoice_dispute":
            status_label = invoice.status.value.replace("_", " ")
            return (
                "escalated",
                (
                    f"{greeting}, the ledger status of invoice {inv_id} is {status_label}, not disputed. "
                    f"As of {as_of}, the accrued late fee is ${calc.accrued_late_fee_usd:.2f} and the "
                    f"verified balance due is ${calc.total_balance_due_usd:.2f}. I have not recorded a "
                    f"dispute. {NEEDS_REVIEW}"
                ),
                "complaint_not_recorded_needs_review",
            )

        if intent == "late_fee_waiver_request" or waiver_requested:
            if calc.accrued_late_fee_usd > self.policy.late_fee_waiver_limit_usd:
                return (
                    "escalated",
                    (
                        f"{greeting}, as of {as_of}, the accrued late fee on invoice {inv_id} is "
                        f"${calc.accrued_late_fee_usd:.2f}. I cannot propose waiving it because it exceeds "
                        f"my waiver limit of ${self.policy.late_fee_waiver_limit_usd:.2f}. "
                        f"{NOT_APPLIED} {NEEDS_REVIEW}"
                    ),
                    f"late_fee_waiver_cap_exceeded (${calc.accrued_late_fee_usd:.2f} > ${self.policy.late_fee_waiver_limit_usd:.2f})",
                )
            return (
                "resolved",
                (
                    f"{greeting}, as of {as_of}, the accrued late fee on invoice {inv_id} is "
                    f"${calc.accrued_late_fee_usd:.2f}. I can propose waiving it, because it is within my "
                    f"waiver limit of ${self.policy.late_fee_waiver_limit_usd:.2f}. {NOT_APPLIED}"
                ),
                f"late_fee_waiver_proposed (${calc.accrued_late_fee_usd:.2f})",
            )

        if intent == "discount_or_waiver_request" and discount_pct > 0:
            pct = format_pct(discount_pct)
            cap = format_pct(self.policy.max_auto_discount_pct)
            if discount_pct > self.policy.max_auto_discount_pct:
                return (
                    "escalated",
                    (
                        f"{greeting}, as of {as_of}, invoice {inv_id} has a verified balance due of "
                        f"${calc.total_balance_due_usd:.2f}. It was due {invoice.due_date.isoformat()}. "
                        f"I cannot propose a {pct}% discount because it exceeds my policy cap of {cap}%. "
                        f"{NOT_APPLIED} {NEEDS_REVIEW}"
                    ),
                    f"discount_cap_exceeded ({pct}% > {cap}%)",
                )
            discounted = round(calc.total_balance_due_usd * (1.0 - discount_pct / 100.0), 2)
            return (
                "resolved",
                (
                    f"{greeting}, as of {as_of}, I can propose a {pct}% discount on invoice {inv_id}, "
                    f"for a settlement total of ${discounted:.2f} "
                    f"(down from ${calc.total_balance_due_usd:.2f}). {NOT_APPLIED}"
                ),
                f"discount_proposed ({pct}%)",
            )

        if intent == "payment_plan_request" and installments > 1:
            if installments > self.policy.max_payment_plan_installments:
                return (
                    "escalated",
                    (
                        f"{greeting}, as of {as_of}, invoice {inv_id} has a verified balance due of "
                        f"${calc.total_balance_due_usd:.2f}. I cannot propose {installments} installments "
                        f"because my limit is {self.policy.max_payment_plan_installments}. "
                        f"{NOT_APPLIED} {NEEDS_REVIEW}"
                    ),
                    f"installment_cap_exceeded ({installments} > {self.policy.max_payment_plan_installments})",
                )
            per_inst = round(calc.total_balance_due_usd / installments, 2)
            return (
                "resolved",
                (
                    f"{greeting}, as of {as_of}, I can propose {installments} installments for invoice "
                    f"{inv_id}: ${per_inst:.2f} per installment, rounded to the nearest cent "
                    f"(verified balance due ${calc.total_balance_due_usd:.2f}). {NOT_APPLIED}"
                ),
                f"payment_plan_proposed ({installments}x)",
            )

        return (
            "resolved",
            (
                f"{greeting}, for invoice {inv_id} ({invoice.customer_name}), "
                f"the invoice total is ${calc.invoice_total_usd:.2f} with ${calc.amount_paid_usd:.2f} paid. "
                f"The due date is {invoice.due_date.isoformat()}. As of {as_of}, it is "
                f"{calc.days_past_due} days past due (aging bucket {calc.aging_bucket}). "
                f"With ${calc.accrued_late_fee_usd:.2f} in accrued late fees, "
                f"your verified balance due is ${calc.total_balance_due_usd:.2f}."
            ),
            "balance_information",
        )
