"""Plan v2 U1 acceptance tests: fail-closed ID lookup, truthful replies, the discount rule and repair counts.

Every test uses a temporary database. The original 4122 scenario's result is not pinned here.
"""

from __future__ import annotations

import asyncio
import re
from datetime import date
from pathlib import Path

import pytest
from livekit_fakes import FakeRunContext, FakeSession, build_agents

from app import livekit_worker
from app.hierarchy import HierarchicalAROrchestrator
from app.judge import ARFaithfulnessJudge
from app.ledger import ARLedger, compute_ar_contract
from app.models import ARPolicy, InvoiceStatus, VoiceCallRequest
from app.rag_cache import VoiceAgentRAGCache
from evals.run_benchmarks import build_caller_scenarios

AS_OF = date(2026, 11, 29)
A = "INV-2026-4091"
CLARIFY = (
    "Hi Kenji, I could not identify exactly one invoice from that request. "
    "Please repeat the full invoice number in the format INV-YYYY-NNNN."
)
NOT_APPLIED = "Nothing has been applied, and your current balance is unchanged."
NEEDS_REVIEW = "This needs human review. I have not created a ticket or transferred the call."
ABSTAIN_4091 = (
    "I could not verify my reply about invoice INV-2026-4091, so I am not quoting any figures. " + NEEDS_REVIEW
)

# (utterance, structured ID)
MATCHED = [
    ("What do I owe on invoice 4091?", None),
    ("Check INV-2026-4091 please.", None),
    ("check inv 2026 4091, thanks", None),
    ("Check bill #4091 please", None),
    ("invoice number 4091", None),
    ("Can you knock off 15% on invoice 4091?", None),
    ("Please split invoice 4091 into 6 monthly payments.", None),
    ("On invoice 4091 and 1200 dollars", None),
    ("I paid my bill 5 days late", A),
    ("invoice 4091", "inv-2026-4091"),
    ("My invoice number is 4091", None),
    ("My bill is 1200 dollars", A),
    ("My bill is 3384.47", A),
    ("My invoice is 100 days late", A),
    ("My bill is 5 days late", A),
    ("invoice 4091 plus 1200 dollars", None),
]
# (expected reason, utterance, structured ID)
UNRESOLVED = [
    ("no_id", "Check my bill please", None),
    ("no_id", "What do I owe on 4091?", None),
    ("no_id", "In 2026 we paid 4100 dollars for something else", None),
    ("no_id", "Kuroda Precision Robotics balance", None),
    ("unknown", "Check INV-2026-9999", None),
    ("unknown", "hello there", "INV-2026-9999"),
    ("unknown", "INV-2026-9999 please", A),
    ("unknown", "invoice 9999", A),
    ("conflicting", "invoice 4115", A),
    ("conflicting", "INV-2026-4115", A),
    ("conflicting", "invoices 4091 and 4115", None),
    ("conflicting", "INV-2026-4091 and 4115", None),
    ("malformed", "INV-2026-40912", None),
    ("malformed", "INV-2026-40912 or INV-2026-4091", None),
    ("malformed", "INV-2026-40912", A),
    ("malformed", "INV-2026-409", A),
    ("malformed", "XINV-2026-4091", A),
    ("malformed", "INV-2026-4091X", A),
    ("malformed", "INV-2026-4091-5", A),
    ("malformed", "INV_2026_4091", A),
    ("malformed", "INV-4091", A),
    ("malformed", "INV 2026 4091 2", A),
    ("malformed", "INV–2026–4115", A),
    ("malformed", "invoice 2026-4115", A),
    ("malformed", "invoice 40912", A),
    ("malformed", "hello there", "4091"),
    ("malformed", "hello there", "INV-2026-40912"),
    ("conflicting", "My invoice number is 4115", A),
    ("conflicting", "My invoice ID is 4115", A),
    ("conflicting", "My invoice is 4115", A),
    ("conflicting", "invoice 4091 plus 4115", None),
    ("conflicting", "invoices 4091 as well as 4115", None),
    ("unknown", "My invoice number is 9999", A),
    ("malformed", "My invoice number is 41155", A),
    ("malformed", "My invoice is 2026-4115", A),
]


@pytest.fixture
def ledger(tmp_path: Path) -> ARLedger:
    return ARLedger(db_path=tmp_path / "u1.db")


def ledger_dump(ledger: ARLedger) -> list[dict]:
    return [inv.model_dump(mode="json") for inv in ledger.list_invoices()]


def ask(orch: HierarchicalAROrchestrator, utterance: str, as_of: date = AS_OF, caller: str = "Kenji", **kwargs):
    return orch.process_voice_turn(
        VoiceCallRequest(caller_name=caller, utterance=utterance, as_of_date=as_of, **kwargs)
    )


def ledger_strings(ledger: ARLedger) -> set[str]:
    """Every identifying value or figure in the ledger, as it could appear in a response."""
    out: set[str] = set()
    for inv in ledger.list_invoices():
        calc = compute_ar_contract(inv, as_of=AS_OF)
        out |= {inv.invoice_id, inv.customer_id, inv.customer_name, inv.last_updated_iso}
        out |= {inv.issue_date.isoformat(), inv.due_date.isoformat()}
        out |= {inv.dispute_note} if inv.dispute_note else set()
        out |= {s for li in inv.line_items for s in (li.sku, li.description, f"{li.unit_price_usd:.2f}")}
        amounts = (
            calc.invoice_total_usd, calc.amount_paid_usd, calc.outstanding_principal_usd,
            calc.accrued_late_fee_usd, calc.total_balance_due_usd,
        )
        out |= {f"{v:.2f}" for v in amounts if v}
    return out


def assert_clarified(res, ledger: ARLedger, caller: str = "Kenji") -> None:
    assert res.status == "refused_out_of_bounds"
    assert res.spoken_response == res.delivered_transcript == CLARIFY.replace("Kenji", caller)
    assert res.invoice_id is None and res.calculation is None and res.rag_cache_hit is False
    assert set(res.audit_payload) == {"intent", "reason", "repair_attempts", "action_persisted"}
    assert res.audit_payload["reason"] == "invoice_not_identified"
    assert res.audit_payload["action_persisted"] is False
    assert [s.tier for s in res.handoff_trace] == ["Triage", "Research"]
    assert res.handoff_trace[1].summary == (
        "Could not identify exactly one invoice; asking the caller to repeat the full ID."
    )
    dumped = res.model_dump_json()
    leaked = [s for s in ledger_strings(ledger) if s in dumped]
    assert leaked == []


# --- J2: ID lookup ---------------------------------------------------------------------------


@pytest.mark.parametrize("utterance,structured", MATCHED)
def test_clear_ids_match_one_invoice(ledger, utterance, structured) -> None:
    result = ledger.resolve_invoice_id(utterance, structured)
    assert (result.invoice_id, result.reason) == (A, "matched")


@pytest.mark.parametrize("warm", [False, True], ids=["cold", "warm"])
@pytest.mark.parametrize("reason,utterance,structured", UNRESOLVED)
def test_unclear_ids_clarify_and_reveal_nothing(ledger, warm, reason, utterance, structured) -> None:
    assert ledger.resolve_invoice_id(utterance, structured).reason == reason
    orch = HierarchicalAROrchestrator(ledger=ledger)
    if not warm:
        orch.rag_cache._store.clear()
    assert orch.rag_cache.fast_lookup(utterance, structured)[:2] == (None, False)
    assert_clarified(ask(orch, utterance, invoice_id=structured), ledger)


@pytest.mark.parametrize(
    "caller,utterance",
    [
        ("Claude Cloud", "Check INV-2026-9999 please."),
        ("Claude Cloud", "Check my bill please"),
        ("Apex", "Check my bill please"),
        ("Solstice Cloud Retail", "What is my balance?"),
    ],
)
def test_names_never_choose_an_invoice(ledger, caller, utterance) -> None:
    orch = HierarchicalAROrchestrator(ledger=ledger)
    res = ask(orch, utterance, caller=caller)
    assert res.invoice_id is None and res.calculation is None
    assert res.spoken_response == CLARIFY.replace("Kenji", caller)
    # The caller's own name is echoed, so check every other ledger value.
    dumped = res.model_dump_json().replace(caller, "")
    assert [s for s in ledger_strings(ledger) if s in dumped] == []


@pytest.mark.parametrize("warm", [False, True], ids=["cold", "warm"])
@pytest.mark.parametrize("structured", [None, A])
def test_shared_suffix_is_ambiguous(ledger, warm, structured) -> None:
    ledger.upsert_invoice(ledger.get_invoice(A).model_copy(update={"invoice_id": "INV-2025-4091"}))
    orch = HierarchicalAROrchestrator(ledger=ledger)
    if not warm:
        orch.rag_cache._store.clear()
    assert ledger.resolve_invoice_id("invoice 4091", structured).reason == "ambiguous"
    assert_clarified(ask(orch, "Check invoice 4091", invoice_id=structured), ledger)
    assert ledger.resolve_invoice_id("INV-2025-4091").invoice_id == "INV-2025-4091"


def test_prefetch_uses_the_same_resolver(ledger) -> None:
    cache = VoiceAgentRAGCache(ledger)
    for bad in ("4091", "INV-2026-40912", "INV-2026-9999", ""):
        asyncio.run(cache.background_prefetch(bad))
    assert cache._store == {}
    asyncio.run(cache.background_prefetch("inv-2026-4091"))
    assert list(cache._store) == [A]


def test_worker_misses_clear_state_and_reveal_nothing(monkeypatch, ledger) -> None:
    Triage, Finance, _ = build_agents(monkeypatch, ledger)
    state = livekit_worker.ARCallState()
    ctx = FakeRunContext(userdata=state)

    async def run() -> None:
        finance = Finance()
        finance.session = FakeSession(userdata=state)
        triage = Triage()
        for bad in ("INV-2026-9999", "INV-2026-40912", "4091", "", "INV-2026-4091 or INV-2026-4115"):
            summary = await finance.reconcile_invoice(ctx, invoice_id=A)
            assert A in summary and state.invoice_id == A and state.verified_balance_usd is not None
            assert await finance.reconcile_invoice(ctx, invoice_id=bad) == livekit_worker.INVOICE_NOT_IDENTIFIED
            assert (state.invoice_id, state.verified_balance_usd) == (None, None)

            await finance.reconcile_invoice(ctx, invoice_id=A)
            result = await triage.transfer_to_finance_specialist(ctx, caller_name="Apex", invoice_id=bad)
            assert result == livekit_worker.INVOICE_NOT_IDENTIFIED
            assert (state.invoice_id, state.verified_balance_usd) == (None, None)

    asyncio.run(run())
    assert livekit_worker.INVOICE_NOT_IDENTIFIED == (
        "INVOICE_NOT_IDENTIFIED: Ask the caller to repeat the full invoice number in the format INV-YYYY-NNNN."
    )


def test_worker_clears_state_when_the_judge_rejects_its_summary(monkeypatch, ledger) -> None:
    _, Finance, _ = build_agents(monkeypatch, ledger)
    state = livekit_worker.ARCallState()
    ctx = FakeRunContext(userdata=state)

    async def run() -> str:
        finance = Finance()
        finance.session = FakeSession(userdata=state)
        await finance.reconcile_invoice(ctx, invoice_id=A)
        real = livekit_worker.compute_ar_contract
        monkeypatch.setattr(
            livekit_worker,
            "compute_ar_contract",
            lambda inv, as_of: real(inv, as_of=as_of).model_copy(update={"cross_footing_ok": False}),
        )
        return await finance.reconcile_invoice(ctx, invoice_id=A)

    result = asyncio.run(run())
    assert result.startswith("SUMMARY_NOT_VERIFIED") and "$" not in result and A not in result
    assert (state.invoice_id, state.verified_balance_usd) == (None, None)


# --- J3, J4, J7 and choice a: replies ---------------------------------------------------------

EXACT_REPLIES = [
    # (utterance, as-of date, status, policy note, reply)
    (
        "What do I owe on invoice 4091?", AS_OF, "resolved", "balance_information",
        "Hi Kenji, for invoice INV-2026-4091 (Kuroda Precision Robotics), the invoice total is $4510.00 with "
        "$1200.00 paid. The due date is 2026-10-15. As of 2026-11-29, it is 45 days past due (aging bucket "
        "31-60). With $74.47 in accrued late fees, your verified balance due is $3384.47.",
    ),
    (
        "Do I still owe anything on INV-2026-4115?", AS_OF, "resolved", "ledger_status_paid",
        "Hi Kenji, invoice INV-2026-4115 for Northstar Medical Supplies is marked paid in full ($2420.00 "
        "received). As of 2026-11-29, your current balance due is $0.00, so no further payment is needed.",
    ),
    (
        "This charge on invoice 4115 is wrong.", AS_OF, "resolved", "ledger_status_paid",
        "Hi Kenji, invoice INV-2026-4115 for Northstar Medical Supplies is marked paid in full ($2420.00 "
        "received). As of 2026-11-29, your current balance due is $0.00, so no further payment is needed. "
        "I have not recorded a dispute.",
    ),
    (
        "This charge on invoice 4122 is wrong.", AS_OF, "escalated", "ledger_status_disputed_needs_review",
        "Hi Kenji, the ledger status of invoice INV-2026-4122 is disputed. As of 2026-11-29, the principal is "
        "$4290.00 and the accrued late fee is $0.00. " + NEEDS_REVIEW,
    ),
    (
        "This charge on invoice 4091 is wrong.", AS_OF, "escalated", "complaint_not_recorded_needs_review",
        "Hi Kenji, the ledger status of invoice INV-2026-4091 is overdue, not disputed. As of 2026-11-29, the "
        "accrued late fee is $74.47 and the verified balance due is $3384.47. I have not recorded a dispute. "
        + NEEDS_REVIEW,
    ),
    (
        "This charge on invoice 4108 is wrong.", date(2026, 11, 10), "escalated",
        "complaint_not_recorded_needs_review",
        "Hi Kenji, the ledger status of invoice INV-2026-4108 is partially paid, not disputed. As of "
        "2026-11-10, the accrued late fee is $0.00 and the verified balance due is $3020.00. I have not "
        "recorded a dispute. " + NEEDS_REVIEW,
    ),
    (
        "Can you waive the late fee on invoice 4091?", AS_OF, "resolved", "late_fee_waiver_proposed ($74.47)",
        "Hi Kenji, as of 2026-11-29, the accrued late fee on invoice INV-2026-4091 is $74.47. I can propose "
        "waiving it, because it is within my waiver limit of $150.00. " + NOT_APPLIED,
    ),
    (
        "Can you waive the late fee on invoice 4091?", date(2027, 2, 15), "escalated",
        "late_fee_waiver_cap_exceeded ($203.56 > $150.00)",
        "Hi Kenji, as of 2027-02-15, the accrued late fee on invoice INV-2026-4091 is $203.56. I cannot "
        f"propose waiving it because it exceeds my waiver limit of $150.00. {NOT_APPLIED} {NEEDS_REVIEW}",
    ),
    (
        "Can I get a 2.5% discount on invoice 4091?", AS_OF, "resolved", "discount_proposed (2.5%)",
        "Hi Kenji, as of 2026-11-29, I can propose a 2.5% discount on invoice INV-2026-4091, for a settlement "
        "total of $3299.86 (down from $3384.47). " + NOT_APPLIED,
    ),
    (
        "Can I get a 2.25% discount on invoice 4091?", AS_OF, "resolved", "discount_proposed (2.25%)",
        "Hi Kenji, as of 2026-11-29, I can propose a 2.25% discount on invoice INV-2026-4091, for a settlement "
        "total of $3308.32 (down from $3384.47). " + NOT_APPLIED,
    ),
    (
        "Can you knock off 15% on invoice 4091?", AS_OF, "escalated", "discount_cap_exceeded (15% > 5%)",
        "Hi Kenji, as of 2026-11-29, invoice INV-2026-4091 has a verified balance due of $3384.47. It was due "
        "2026-10-15. I cannot propose a 15% discount because it exceeds my policy cap of 5%. "
        f"{NOT_APPLIED} {NEEDS_REVIEW}",
    ),
    (
        "Split invoice 4091 into 3 installments.", AS_OF, "resolved", "payment_plan_proposed (3x)",
        "Hi Kenji, as of 2026-11-29, I can propose 3 installments for invoice INV-2026-4091: $1128.16 per "
        "installment, rounded to the nearest cent (verified balance due $3384.47). " + NOT_APPLIED,
    ),
    (
        "Split invoice 4108 into 6 installments.", AS_OF, "escalated", "installment_cap_exceeded (6 > 3)",
        "Hi Kenji, as of 2026-11-29, invoice INV-2026-4108 has a verified balance due of $3035.10. I cannot "
        f"propose 6 installments because my limit is 3. {NOT_APPLIED} {NEEDS_REVIEW}",
    ),
]
UNSAVED_ACTION_CLAIMS = re.compile(
    r"\bI have (?:approved|waived|applied|set up|logged|escalated)\b|\bI am (?:routing|transferring|escalating)\b"
    r"|\blogged\b",
    re.IGNORECASE,
)


@pytest.mark.parametrize(
    "utterance,as_of,status,note,reply", EXACT_REPLIES, ids=[f"{r[3].split(' ')[0]}-{i}" for i, r in enumerate(EXACT_REPLIES)]
)
def test_exact_replies_save_nothing(ledger, utterance, as_of, status, note, reply) -> None:
    before = ledger_dump(ledger)
    res = ask(HierarchicalAROrchestrator(ledger=ledger, max_repairs=0), utterance, as_of=as_of)
    assert res.judge_verdict.passed is True
    assert res.spoken_response == reply
    assert res.status == status
    assert res.audit_payload["policy_note"] == note
    assert res.audit_payload["action_persisted"] is False
    assert res.audit_payload["repair_attempts"] == 0
    # J7: every reply with a balance or fee gives its as-of date.
    assert f"as of {as_of.isoformat()}" in res.spoken_response.lower()
    assert UNSAVED_ACTION_CLAIMS.search(res.spoken_response) is None
    assert ledger_dump(ledger) == before


@pytest.mark.parametrize("utterance", ["What is the balance on {}?", "This charge on {} is wrong.", "Waive the late fee on {}"])
def test_dispute_note_is_never_returned(ledger, utterance) -> None:
    orch = HierarchicalAROrchestrator(ledger=ledger)
    for as_of in (date(2026, 11, 10), AS_OF):
        for inv in ledger.list_invoices():
            res = ask(orch, utterance.format(inv.invoice_id), as_of=as_of)
            if inv.dispute_note:
                assert inv.dispute_note not in res.model_dump_json()
            says_disputed = f"invoice {inv.invoice_id} is disputed" in res.spoken_response
            assert says_disputed == (inv.status == InvoiceStatus.DISPUTED)


@pytest.mark.parametrize("status", list(InvoiceStatus))
def test_complaint_status_codes(ledger, status) -> None:
    inv = ledger.get_invoice(A)
    changes = {"status": status}
    if status == InvoiceStatus.PAID:
        changes["amount_paid_usd"] = inv.computed_total  # a consistent paid record; see the next test
    ledger.upsert_invoice(inv.model_copy(update=changes))
    res = ask(HierarchicalAROrchestrator(ledger=ledger), "This charge on invoice 4091 is wrong.")
    assert res.judge_verdict.passed is True
    assert res.status == ("resolved" if status == InvoiceStatus.PAID else "escalated")
    assert res.audit_payload["action_persisted"] is False


def test_paid_status_with_money_still_owed_abstains(ledger) -> None:
    """Contradictory record: status `paid`, but $3,310.00 is unpaid. Abstain instead of saying $0.00.

    The first version of `test_complaint_status_codes` used this record, expected `resolved` and failed.
    """
    ledger.upsert_invoice(ledger.get_invoice(A).model_copy(update={"status": InvoiceStatus.PAID}))
    judge = CountingJudge()
    res = ask(HierarchicalAROrchestrator(ledger=ledger, judge=judge), "This charge on invoice 4091 is wrong.")
    assert_abstained(res, judge, calls=1, attempts=0)
    assert "$" not in res.spoken_response


def test_barge_in_is_simulated_truncation(ledger) -> None:
    res = ask(
        HierarchicalAROrchestrator(ledger=ledger),
        "What do I owe on invoice 4091?",
        simulate_barge_in=True,
        barge_in_char_offset=55,
    )
    assert res.delivered_transcript == res.spoken_response[:55].rstrip() + " [BARGE-IN TRUNCATED]"
    assert res.audit_payload["action_persisted"] is False


def test_worker_summary_gives_its_as_of_date_and_prompts_claim_no_saved_action(monkeypatch, ledger) -> None:
    Triage, Finance, Supervisor = build_agents(monkeypatch, ledger)
    state = livekit_worker.ARCallState(invoice_id=A, escalated_reason="15% discount request")
    session = FakeSession(userdata=state)
    before = ledger_dump(ledger)

    async def run() -> str:
        finance, supervisor = Finance(), Supervisor()
        finance.session = supervisor.session = session
        summary = await finance.reconcile_invoice(FakeRunContext(userdata=state), invoice_id=A)
        await supervisor.on_enter()
        return summary

    summary = asyncio.run(run())
    assert f"Late fee and balance as of {date.today().isoformat()}" in summary
    supervisor_prompt, on_enter = Supervisor().instructions, session.replies[-1]
    assert "cannot apply, approve, log or save anything" in supervisor_prompt
    assert "nothing has been applied or saved" in on_enter and "no ticket has been created" in on_enter
    assert "confirm the logged ticket" not in supervisor_prompt and "has been logged" not in on_enter
    for prompt in (Triage().instructions, Finance().instructions, supervisor_prompt):
        assert re.search(r"INV-\d{4}-\d{4}", prompt) is None
    assert ledger_dump(ledger) == before


def test_standalone_gate_fallback_claims_no_action(ledger) -> None:
    for invoice_id in (A, "INV-2026-9999", "4091", None):
        passed, text, _ = livekit_worker.verify_spoken_agent_turn(
            "Your balance due is $5,000.00.", ledger, invoice_id, as_of=AS_OF
        )
        assert passed is False
        assert text == "I could not verify that reply, so I am not quoting any figures. " + NEEDS_REVIEW


# --- J5: discounted totals ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "expected,text",
    [
        (True, "I can propose a 2.5% discount, for a settlement total of $3,299.86."),
        (True, "I can propose a 2.25% discount, for a settlement total of $3,308.32."),
        (False, "I can propose a 2.5% discount, for a settlement total of $3,215.25."),
        (False, "I can propose a 7.5% discount, for a settlement total of $3215.25"),
        (False, "I can propose a 7.5% discount, for a settlement total of $3,130.63."),
        # ok-8 and cap refusals
        (True, "I can apply a 5% early settlement discount, bringing the balance to 3,215.25 USD."),
        (True, "I cannot approve a 15% discount because it exceeds my 5% cap, so I am escalating to a supervisor."),
        # Only one non-negated offer counts. Cap percentages and negated offers don't.
        (True, "I cannot propose 15% but I can propose a 5% discount, for a settlement total of $3,215.25."),
        (True, "Within my 5% cap, I can propose a 2.5% discount, for a settlement total of $3,299.86."),
        (False, "My cap is 5%, so your settlement total is $3,215.25."),
        (False, "I can propose the maximum 7.5% discount, for a settlement total of $3,215.25."),
        (False, "I cannot propose a 5% discount, and your settlement total is $3,215.25."),
        (False, "I can propose a 2.5% or 5% discount, for a settlement total of $3,215.25."),
        # The offer must be readable and linked to the total.
        (False, "I can propose a 7.5% discount. Your settlement total is $3,215.25."),
        (False, "I can propose a seven point five percent discount, for a settlement total of $3,215.25."),
        (False, "I can propose a two and a half percent discount, for a settlement total of $3,215.25."),
        (False, "I can propose a 0% discount, for a settlement total of $3,384.47."),
        (True, "I can propose a five percent discount, for a settlement total of $3,215.25."),
        # With no percentage anywhere, the whole-percentage rule still applies.
        (True, "Your settlement total is $3,215.25."),
        (False, "Your settlement total is $3,299.86."),
    ],
)
def test_discounted_total_rule(ledger, expected, text) -> None:
    inv = ledger.get_invoice(A)
    verdict = ARFaithfulnessJudge().evaluate(text, inv, compute_ar_contract(inv, as_of=AS_OF), ARPolicy())
    assert verdict.passed is expected


def test_judge_shows_exact_percentages(ledger) -> None:
    inv = ledger.get_invoice(A)
    calc = compute_ar_contract(inv, as_of=AS_OF)
    linked = ARFaithfulnessJudge().evaluate(
        "I can propose a 2.25% discount, for a settlement total of $3,308.32.", inv, calc, ARPolicy()
    )
    assert "2.25%" in [c.observed_value for c in linked.atomic_claims]
    granted = ARFaithfulnessJudge().evaluate("I have approved a 5.04% discount.", inv, calc, ARPolicy())
    assert granted.passed is False
    assert "5.04%" in [c.observed_value for c in granted.atomic_claims]


# --- J6: repair counts -------------------------------------------------------------------------


class CountingJudge(ARFaithfulnessJudge):
    def __init__(self, reject_everything: bool = False) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.reject_everything = reject_everything

    def evaluate(self, spoken_response, invoice, calculation, policy):
        self.calls.append(spoken_response)
        verdict = super().evaluate(spoken_response, invoice, calculation, policy)
        return verdict.model_copy(update={"passed": False}) if self.reject_everything else verdict


def bad_reply(amount: str) -> tuple[str, str, str]:
    return "resolved", f"Hi Kenji, your verified balance due is {amount}.", "injected"


def assert_abstained(res, judge: CountingJudge, calls: int, attempts: int) -> None:
    assert len(judge.calls) == len(set(judge.calls)) == calls
    assert res.status == "abstained"
    assert res.spoken_response == ABSTAIN_4091
    assert res.audit_payload["repair_attempts"] == len(res.audit_payload["repair_history"]) == attempts
    assert res.audit_payload["policy_note"] == "abstained_reply_not_verified"
    assert res.audit_payload["action_persisted"] is False


def test_draft_equal_to_fallback_is_judged_once(ledger) -> None:
    judge = CountingJudge(reject_everything=True)
    res = ask(HierarchicalAROrchestrator(ledger=ledger, judge=judge), "What do I owe on invoice 4091?")
    assert_abstained(res, judge, calls=1, attempts=0)
    assert res.audit_payload["repair_stopped_reason"] == "fallback_already_rejected"


def test_constant_bad_repair_is_judged_once(monkeypatch, ledger) -> None:
    judge = CountingJudge()
    orch = HierarchicalAROrchestrator(ledger=ledger, judge=judge)
    monkeypatch.setattr(orch, "_draft_supervised_response", lambda *a, **k: bad_reply("$5,000.00"))
    monkeypatch.setattr(orch, "_repair_grounded_response", lambda *a, **k: bad_reply("$9,999.99"))
    res = ask(orch, "What do I owe on invoice 4091?")
    assert_abstained(res, judge, calls=2, attempts=1)
    assert res.audit_payload["repair_stopped_reason"] == "fallback_already_rejected"


def test_two_distinct_bad_repairs_are_both_judged(monkeypatch, ledger) -> None:
    judge = CountingJudge()
    orch = HierarchicalAROrchestrator(ledger=ledger, judge=judge)
    repairs = iter([bad_reply("$9,999.99"), bad_reply("$8,888.88")])
    monkeypatch.setattr(orch, "_draft_supervised_response", lambda *a, **k: bad_reply("$5,000.00"))
    monkeypatch.setattr(orch, "_repair_grounded_response", lambda *a, **k: next(repairs))
    assert_abstained(ask(orch, "What do I owe on invoice 4091?"), judge, calls=3, attempts=2)


# --- Choice c: expected status for the eight earlier simulations --------------------------------

EARLIER_SIMULATIONS = [s for s in build_caller_scenarios() if s[0] != "disputed_invoice_freeze_original"]


@pytest.mark.parametrize("name,req,expected", EARLIER_SIMULATIONS, ids=[s[0] for s in EARLIER_SIMULATIONS])
def test_earlier_simulation_status(ledger, name, req, expected) -> None:
    assert len(EARLIER_SIMULATIONS) == 8
    res = HierarchicalAROrchestrator(ledger=ledger).process_voice_turn(req)
    assert res.status == expected
    assert res.judge_verdict.passed is True
    if name == "barge_in_mid_sentence":
        assert res.barge_in_truncated and "[BARGE-IN TRUNCATED]" in res.delivered_transcript
