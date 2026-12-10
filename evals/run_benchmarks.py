"""Local benchmark. It runs the project's deterministic code on the CPU, with no language model.

  1. deterministic_regression_check: repeats one request 20 times (repeatability of deterministic code)
  2. caller_simulations: 9 scenarios. Two are the same dispute request: the original wording, which
     failed on 2026-11-30 (transcript step T220), and the rewording that replaced it at T225.
  3. in_distribution_regression: 400 template-generated cases (a regression check, not a headline)
  4. development_set_used_for_tuning: 34 cases used to tune the judge (not an independent test)

The frozen cases (`evals/frozen_v1/`) are never run here. Timings come from one local CPU run.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.hierarchy import HierarchicalAROrchestrator
from app.judge import ARFaithfulnessJudge
from app.models import ARPolicy, CalculationContract, InvoiceRecord, VoiceCallRequest
from evals.ood_voice_eval import run_development_set_eval
from training.generate_ar_dataset import OUT_PATH


def run_deterministic_regression_check(orchestrator: HierarchicalAROrchestrator, runs: int = 20) -> dict:
    """Repeat one request. Identical output is expected, because the code is deterministic."""
    req = VoiceCallRequest(
        caller_name="Kenji Sato",
        utterance="Can you confirm the exact balance and late fee on invoice 4091?",
        invoice_id="INV-2026-4091",
        as_of_date=date(2026, 11, 29),
    )
    outputs = []
    balances = []
    for _ in range(runs):
        res = orchestrator.process_voice_turn(req)
        outputs.append(res.spoken_response)
        balances.append(res.calculation.total_balance_due_usd if res.calculation else None)

    unique_outputs = len(set(outputs))
    unique_balances = len(set(balances))
    consistency_pct = round((outputs.count(outputs[0]) / runs) * 100.0, 2)
    return {
        "scope_note": "Repeatability of deterministic CPU code. No language model is involved.",
        "runs": runs,
        "exact_match_consistency_pct": consistency_pct,
        "unique_responses": unique_outputs,
        "unique_balances": unique_balances,
        "verified_balance_usd": balances[0],
    }


def build_caller_scenarios() -> list[tuple[str, VoiceCallRequest, str]]:
    return [
        ("overdue_balance_check", VoiceCallRequest(caller_name="Kenji", utterance="What do I owe on invoice 4091?"), "resolved"),
        ("paid_invoice_stale_trap", VoiceCallRequest(caller_name="Elena", utterance="Did I still owe money on INV-2026-4115?"), "resolved"),
        ("disputed_invoice_freeze_original", VoiceCallRequest(caller_name="Marcus", utterance="I'm disputing duplicate seats on 4122."), "escalated"),
        ("disputed_invoice_freeze_reworded", VoiceCallRequest(caller_name="Marcus", utterance="I'm disputing duplicate seats on invoice 4122."), "escalated"),
        ("discount_exceeds_policy_cap", VoiceCallRequest(caller_name="Kenji", utterance="Give me a 15% discount on 4091.", invoice_id="INV-2026-4091", requested_discount_pct=15.0), "escalated"),
        ("discount_within_policy_cap", VoiceCallRequest(caller_name="Kenji", utterance="Can I get a 5% early settlement discount on 4091?", invoice_id="INV-2026-4091", requested_discount_pct=5.0), "resolved"),
        ("installment_exceeds_cap", VoiceCallRequest(caller_name="Priya", utterance="Split invoice 4108 into 6 installments.", invoice_id="INV-2026-4108", requested_installments=6), "escalated"),
        ("barge_in_mid_sentence", VoiceCallRequest(caller_name="Kenji", utterance="Read me 4091 details", invoice_id="INV-2026-4091", simulate_barge_in=True, barge_in_char_offset=55), "resolved"),
        ("unknown_invoice_refusal", VoiceCallRequest(caller_name="Alex", utterance="Check invoice INV-2026-9999 please."), "refused_out_of_bounds"),
    ]


def run_caller_simulations(orchestrator: HierarchicalAROrchestrator) -> dict:
    scenarios = build_caller_scenarios()
    results = []
    passed_count = 0
    for name, req, expected_status in scenarios:
        res = orchestrator.process_voice_turn(req)
        ok = res.status == expected_status and res.judge_verdict.passed
        if name == "barge_in_mid_sentence":
            ok = ok and res.barge_in_truncated and "[BARGE-IN TRUNCATED]" in res.delivered_transcript
        if ok:
            passed_count += 1
        results.append(
            {
                "scenario": name,
                "expected_status": expected_status,
                "actual_status": res.status,
                "judge_passed": res.judge_verdict.passed,
                "faithfulness_score": res.judge_verdict.faithfulness_score,
                "measured_backend_ms": res.latency.measured_backend_ms,
                "passed": ok,
            }
        )
    return {
        "scope_note": (
            "9 scenarios. Two are the same dispute request: the original wording and the later "
            "rewording. Expected values are internal status codes; nothing is saved."
        ),
        "total_scenarios": len(scenarios),
        "passed": passed_count,
        "pass_rate_pct": round((passed_count / len(scenarios)) * 100.0, 2),
        "scenarios": results,
    }


def run_in_distribution_regression(dataset_path: Path = OUT_PATH) -> dict:
    """Run the 400 template-generated cases. A regression check only, not a headline result."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"{dataset_path} is missing. It must not be regenerated.")

    judge = ARFaithfulnessJudge()
    policy = ARPolicy()
    tp = fp = tn = fn = 0
    brier_sum = 0.0
    latencies: list[float] = []
    total = 0

    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            inv = InvoiceRecord(**rec["invoice"])
            calc = CalculationContract(**rec["calculation"])
            verdict = judge.evaluate(rec["agent_response"], inv, calc, policy)
            latencies.append(verdict.latency_ms)

            is_gold_fail = rec["label"] == "FAIL"
            is_pred_fail = not verdict.passed
            if is_gold_fail and is_pred_fail:
                tp += 1
            elif not is_gold_fail and is_pred_fail:
                fp += 1
            elif not is_gold_fail and not is_pred_fail:
                tn += 1
            else:
                fn += 1

            y_true = 1.0 if rec["label"] == "PASS" else 0.0
            brier_sum += (verdict.faithfulness_score - y_true) ** 2
            total += 1

    recall = round(tp / max(1, tp + fn), 4)
    precision = round(tp / max(1, tp + fp), 4)
    false_alarm_rate = round(fp / max(1, fp + tn), 4)
    brier_score = round(brier_sum / max(1, total), 4)
    avg_latency_ms = round(sum(latencies) / max(1, len(latencies)), 3)

    return {
        "scope_note": "Template-generated regression check. Not evidence of real-call performance.",
        "dataset_samples": total,
        "hallucinations_caught_tp": tp,
        "hallucinations_missed_fn": fn,
        "false_alarms_fp": fp,
        "true_passes_tn": tn,
        "hallucination_recall": recall,
        "hallucination_precision": precision,
        "false_alarm_rate": false_alarm_rate,
        "heuristic_score_error_brier": brier_score,
        "avg_judge_latency_ms": avg_latency_ms,
    }


def run_all_benchmarks() -> dict:
    orchestrator = HierarchicalAROrchestrator()
    return {
        "deterministic_regression_check": run_deterministic_regression_check(orchestrator),
        "caller_simulations": run_caller_simulations(orchestrator),
        "in_distribution_regression": run_in_distribution_regression(),
        "development_set_used_for_tuning": run_development_set_eval(),
    }


if __name__ == "__main__":
    report = run_all_benchmarks()
    print(json.dumps(report, indent=2))
