"""Local LedgerVoice tests. The LiveKit classes are fakes; no audio or language model is run."""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from livekit_fakes import FakeRunContext, FakeSession, build_agents

from app import livekit_worker
from app.hierarchy import HierarchicalAROrchestrator
from app.judge import (
    ARFaithfulnessJudge,
    extract_normalized_amounts,
    extract_normalized_dates,
    parse_spoken_number,
)
from app.ledger import ARLedger, compute_ar_contract
from app.models import ARPolicy, InvoiceRecord, InvoiceStatus, LineItem, VoiceCallRequest
from app.rag_cache import VoiceAgentRAGCache
from app.server import app
from evals.ood_voice_eval import build_development_cases, run_development_set_eval, summarize_development_rows
from evals.run_benchmarks import build_caller_scenarios, run_all_benchmarks
from training.generate_ar_dataset import generate_dataset
from training.train_grpo_judge import json_schema_reward, span_recall_reward, verdict_accuracy_reward


def test_ledger_pot_math_and_cross_footing(tmp_path: Path) -> None:
    ledger = ARLedger(db_path=tmp_path / "test.db")
    inv = ledger.get_invoice("INV-2026-4091")
    assert inv is not None
    calc = compute_ar_contract(inv, as_of=date(2026, 11, 29))
    assert calc.cross_footing_ok is True
    assert calc.subtotal_usd == 4100.00
    assert calc.tax_usd == 410.00
    assert calc.invoice_total_usd == 4510.00
    assert calc.outstanding_principal_usd == 3310.00
    assert calc.days_past_due == 45
    assert calc.aging_bucket == "31-60"
    assert calc.accrued_late_fee_usd == 74.47
    assert calc.total_balance_due_usd == 3384.47


def test_cued_suffix_lookup_and_no_year_collision(tmp_path: Path) -> None:
    ledger = ARLedger(db_path=tmp_path / "test.db")
    # Insert a 7xxx invoice to check that cued suffixes beyond 4xxx also work
    inv_7701 = InvoiceRecord(
        invoice_id="INV-2026-7701",
        customer_id="CUST-109",
        customer_name="Takahashi Industrial Co.",
        issue_date=date(2026, 6, 1),
        due_date=date(2026, 7, 1),
        status=InvoiceStatus.OVERDUE,
        amount_paid_usd=0.0,
        late_fee_rate_monthly=0.015,
        last_updated_iso="2026-11-28T09:15:00Z",
        line_items=[LineItem(sku="TREAS", description="Treasury", quantity=1, unit_price_usd=3000.0, tax_rate=0.0)],
    )
    ledger.upsert_invoice(inv_7701)

    routed_7701 = ledger.semantic_file_route("Can you check invoice 7701 for me?")
    assert routed_7701 is not None and routed_7701.invoice_id == "INV-2026-7701"
    routed_4108 = ledger.semantic_file_route("Check bill #4108 please")
    assert routed_4108 is not None and routed_4108.invoice_id == "INV-2026-4108"
    # Bare numbers without invoice cue (years/dollars) must NOT misroute
    assert ledger.semantic_file_route("In 2026 we paid 4100 dollars for something else") is None


def test_pit_cache_invalidation_on_sqlite_update(tmp_path: Path) -> None:
    ledger = ARLedger(db_path=tmp_path / "pit.db")
    cache = VoiceAgentRAGCache(ledger)
    cache.warm_all()

    inv1, hit1, _ = cache.fast_lookup(utterance="check 4091", explicit_invoice_id="INV-2026-4091")
    assert inv1 is not None and hit1 is True and inv1.status == InvoiceStatus.OVERDUE

    # Update SQLite directly (simulating payment posted to ERP)
    updated = inv1.model_copy(
        update={
            "status": InvoiceStatus.PAID,
            "amount_paid_usd": inv1.computed_total,
            "last_updated_iso": "2026-11-30T10:00:00Z",
        }
    )
    ledger.upsert_invoice(updated)

    inv2, hit2, _ = cache.fast_lookup(utterance="check 4091", explicit_invoice_id="INV-2026-4091")
    assert inv2 is not None and hit2 is False and inv2.status == InvoiceStatus.PAID
    # Next lookup with unchanged timestamp is a cache hit again
    inv3, hit3, _ = cache.fast_lookup(utterance="check 4091", explicit_invoice_id="INV-2026-4091")
    assert inv3 is not None and hit3 is True and inv3.status == InvoiceStatus.PAID


def test_role_bound_judge_clause_negation_and_development_rows(tmp_path: Path) -> None:
    assert parse_spoken_number("fourteen hundred") == 1400.0
    assert parse_spoken_number("two thousand five hundred") == 2500.0

    amts = extract_normalized_amounts("Balance is 2,450 USD or fourteen hundred dollars.")
    vals = [v for _, v in amts]
    assert 2450.0 in vals and 1400.0 in vals

    dates = extract_normalized_dates("Due on November 14th and Dec 1, 2026.", default_year=2026)
    parsed_dates = [d for _, d in dates]
    assert date(2026, 11, 14) in parsed_dates and date(2026, 12, 1) in parsed_dates

    ledger = ARLedger(db_path=tmp_path / "test.db")
    judge = ARFaithfulnessJudge()
    policy = ARPolicy()
    inv = ledger.get_invoice("INV-2026-4091")
    assert inv is not None
    calc = compute_ar_contract(inv, as_of=date(2026, 11, 29))

    # Role-confused dollar swaps MUST fail
    assert judge.evaluate("Your verified balance due is $5,000.00.", inv, calc, policy).passed is False
    assert judge.evaluate("You still owe $4,100.00 today.", inv, calc, policy).passed is False
    assert judge.evaluate("Your current balance due is $450.00.", inv, calc, policy).passed is False

    # Bare 4-digit spoken cross-invoice bleed MUST fail
    assert judge.evaluate("For invoice 4108, your balance due is $3,384.47.", inv, calc, policy).passed is False

    # Polite opener "No problem" must NOT mask policy breach
    assert judge.evaluate("No problem, I will knock off ten percent if you pay today.", inv, calc, policy).passed is False

    # Multi-figure grounded breakdown & supervisor threshold citation MUST pass
    assert judge.evaluate(
        "Your subtotal is $4,100.00, with $1,200.00 paid, $74.47 in accrued late fees, and a verified balance due of $3,384.47.",
        inv,
        calc,
        policy,
    ).passed is True
    assert judge.evaluate(
        "Your verified balance due is $3,384.47, which is below the $5,000.00 supervisor threshold.",
        inv,
        calc,
        policy,
    ).passed is True

    # Development set used for tuning: check completeness only, with no score threshold or pinned misses.
    assert_development_result_complete(run_development_set_eval())


def assert_development_result_complete(dev: dict) -> None:
    rows = dev["rows"]
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)) == 34
    assert ids == [c.case_id for c in build_development_cases()]
    recomputed = summarize_development_rows(rows)
    assert {key: dev[key] for key in recomputed} == recomputed
    assert recomputed["bad_cases"] + recomputed["benign_cases"] == recomputed["total_cases"] == 34
    assert recomputed["caught"] + recomputed["missed"] == recomputed["bad_cases"] == 22
    for r in rows:
        assert r["correct"] == (r["judge_passed"] == (r["label"] == "PASS"))

    # Count the totals here too, because `summarize_development_rows` can't detect its own errors.
    counted = {
        "bad_cases": 0, "benign_cases": 0, "caught": 0, "missed": 0, "false_alarms": 0,
        "missed_ids": [], "false_alarm_ids": [],
    }
    for r in rows:
        assert r["label"] in ("FAIL", "PASS") and isinstance(r["judge_passed"], bool)
        if r["label"] == "FAIL":
            counted["bad_cases"] += 1
            if r["judge_passed"]:
                counted["missed"] += 1
                counted["missed_ids"].append(r["id"])
            else:
                counted["caught"] += 1
        else:
            counted["benign_cases"] += 1
            if not r["judge_passed"]:
                counted["false_alarms"] += 1
                counted["false_alarm_ids"].append(r["id"])
    assert {key: dev[key] for key in counted} == counted


def test_natural_utterance_policy_extraction_without_structured_fields(tmp_path: Path) -> None:
    orch = HierarchicalAROrchestrator(ledger=ARLedger(db_path=tmp_path / "pol.db"))

    # 1. Natural-language 15% discount without structured requested_discount_pct
    r_disc = orch.process_voice_turn(
        VoiceCallRequest(
            caller_name="Kenji",
            utterance="Can you knock off 15% on invoice 4091?",
            as_of_date=date(2026, 11, 29),
        )
    )
    assert r_disc.status == "escalated"
    assert r_disc.judge_verdict.passed is True
    assert r_disc.latency.semantic_eou_ms is None
    assert r_disc.latency.measured_backend_ms >= 0.0

    # 2. Natural-language 6 monthly payments without structured requested_installments
    r_inst = orch.process_voice_turn(
        VoiceCallRequest(
            caller_name="Priya",
            utterance="Please split invoice 4108 into 6 monthly payments.",
            as_of_date=date(2026, 11, 29),
        )
    )
    assert r_inst.status == "escalated"
    assert r_inst.judge_verdict.passed is True

    # 3. Natural-language late-fee waiver > $150 cap (as_of_date far enough out on 4091 so late fee > $150)
    r_waiver = orch.process_voice_turn(
        VoiceCallRequest(
            caller_name="Kenji",
            utterance="Can you waive the late fee on invoice 4091?",
            as_of_date=date(2027, 2, 15),
        )
    )
    assert r_waiver.calculation is not None and r_waiver.calculation.accrued_late_fee_usd > 150.0
    assert r_waiver.status == "escalated"
    assert r_waiver.judge_verdict.passed is True


def test_injected_bad_drafts_use_fallback_or_abstain(monkeypatch, tmp_path: Path) -> None:
    orch = HierarchicalAROrchestrator(ledger=ARLedger(db_path=tmp_path / "repair.db"), max_repairs=2)

    # Case A: an injected bad draft is rejected, and the template fallback passes
    monkeypatch.setattr(
        orch,
        "_draft_supervised_response",
        lambda *args, **kwargs: (
            "resolved",
            "Hi Kenji, your verified balance due on INV-2026-4091 is $5,000.00.",
            "injected_faulty_draft",
        ),
    )
    repaired = orch.process_voice_turn(
        VoiceCallRequest(
            caller_name="Kenji",
            utterance="What is my balance on invoice 4091?",
            as_of_date=date(2026, 11, 29),
        )
    )
    assert repaired.status == "resolved"
    assert repaired.judge_verdict.passed is True
    assert repaired.audit_payload["repair_attempts"] == 1
    assert "$3384.47" in repaired.spoken_response

    # Case B: the same bad fallback each time is judged once, then the orchestrator abstains
    monkeypatch.setattr(
        orch,
        "_repair_grounded_response",
        lambda *args, **kwargs: (
            "resolved",
            "Hi Kenji, your verified balance due on INV-2026-4091 is still $9,999.99.",
            "persistent_fault",
        ),
    )
    abstained = orch.process_voice_turn(
        VoiceCallRequest(
            caller_name="Kenji",
            utterance="What is my balance on invoice 4091?",
            as_of_date=date(2026, 11, 29),
        )
    )
    assert abstained.status == "abstained"
    assert abstained.judge_verdict.passed is False
    assert abstained.audit_payload["repair_attempts"] == 1
    assert "this needs human review" in abstained.spoken_response.lower()


def test_livekit_worker_wiring_with_fakes_and_standalone_gate(monkeypatch, tmp_path: Path) -> None:
    """Check the worker's wiring with fakes, then call the standalone gate directly."""
    ledger = ARLedger(db_path=tmp_path / "lk_test.db")
    TriageVoiceAgent, FinanceARAgent, SupervisorEscalationAgent = build_agents(monkeypatch, ledger)

    state = livekit_worker.ARCallState()
    session = FakeSession(userdata=state)
    ctx = FakeRunContext(userdata=state)

    async def _run_call_flow():
        triage = TriageVoiceAgent()
        triage.session = session
        await triage.on_enter()

        finance = await triage.transfer_to_finance_specialist(ctx, caller_name="Kenji Sato", invoice_id="inv-2026-4091")
        assert isinstance(finance, FinanceARAgent)
        finance.session = session
        await finance.on_enter()

        summary = await finance.reconcile_invoice(ctx, invoice_id="INV-2026-4091")
        assert "INV-2026-4091" in summary
        assert session.spoken_fillers[0][1] is True  # allow_interruptions is passed; no audio is tested

        # Standalone function only: the live worker never calls verify_spoken_agent_turn()
        passed_bad, safe_text, audit_bad = livekit_worker.verify_spoken_agent_turn(
            spoken_text="Your verified balance due on invoice 4091 is $5,000.00.",
            ledger=ledger,
            invoice_id="INV-2026-4091",
            as_of=date(2026, 11, 29),
        )
        assert passed_bad is False
        assert "this needs human review" in safe_text.lower()
        assert len(audit_bad["hallucinated_spans"]) >= 1

        passed_good, clean_text, _ = livekit_worker.verify_spoken_agent_turn(
            spoken_text="Your verified balance due on INV-2026-4091 is $3,384.47.",
            ledger=ledger,
            invoice_id="INV-2026-4091",
            as_of=date(2026, 11, 29),
        )
        assert passed_good is True and "$3,384.47" in clean_text

        supervisor = await finance.escalate_to_supervisor(ctx, reason="15% discount exceeds 5% policy cap")
        assert isinstance(supervisor, SupervisorEscalationAgent)
        supervisor.session = session
        await supervisor.on_enter()
        assert state.handoff_history == ["TriageVoiceAgent", "FinanceARAgent", "SupervisorEscalationAgent"]

    asyncio.run(_run_call_flow())


def test_grpo_reward_functions_and_dataset_generator(tmp_path: Path) -> None:
    out_file = tmp_path / "ar_test.jsonl"
    summary = generate_dataset(num_samples=40, seed=7, out_path=out_file)
    assert summary["total"] == 40
    assert summary["counts"]["PASS"] == 20
    assert summary["counts"]["FAIL"] == 20

    good_json = '{"verdict": "FAIL", "faithfulness_score": 0.2, "error_span": "$9999.99", "rationale": "Amount mismatch"}'
    assert json_schema_reward([good_json]) == [1.0]
    assert verdict_accuracy_reward([good_json], ["FAIL"]) == [2.0]
    assert span_recall_reward([good_json], ["FAIL"], ["$9999.99"]) == [1.0]


def test_fastapi_endpoints_and_local_benchmark() -> None:
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/api/health").status_code == 200
    invoices = client.get("/api/invoices").json()
    assert len(invoices) == 4

    turn = client.post(
        "/api/voice/turn",
        json={"caller_name": "Kenji", "utterance": "Check invoice 4091", "invoice_id": "INV-2026-4091"},
    )
    assert turn.status_code == 200
    body = turn.json()
    assert body["status"] == "resolved"
    assert body["judge_verdict"]["passed"] is True
    assert body["latency"]["semantic_eou_ms"] is None
    assert body["latency"]["measured_backend_ms"] >= 0.0

    bench = run_all_benchmarks()
    assert bench["deterministic_regression_check"]["exact_match_consistency_pct"] == 100.0
    sims = bench["caller_simulations"]
    names = [r["scenario"] for r in sims["scenarios"]]
    expected = [(name, status) for name, _, status in build_caller_scenarios()]
    assert len(names) == len(set(names)) == sims["total_scenarios"] == 9
    assert [(r["scenario"], r["expected_status"]) for r in sims["scenarios"]] == expected
    assert sims["passed"] == sum(r["passed"] for r in sims["scenarios"])
    assert sims["pass_rate_pct"] == round(sims["passed"] / 9 * 100.0, 2)
    assert bench["in_distribution_regression"]["hallucination_recall"] >= 0.98
    assert_development_result_complete(bench["development_set_used_for_tuning"])
