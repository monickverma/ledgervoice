"""Row-level capture for the 34 development cases, the 400 template cases and the caller simulations.

Usage: python -B capture_rows.py <project_root> <out_dir>
Reads the project's code and dataset. Simulations use a temporary copy of data/ar_ledger.db, so
nothing under data/ is written. Every output file is created exclusively (never overwritten).
`measured_*`, `latency*` and `call_id` values change between runs; every other field should not.
"""
from __future__ import annotations

import importlib.metadata as md
import json
import platform
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(root))

from app.hierarchy import HierarchicalAROrchestrator  # noqa: E402
from app.judge import ARFaithfulnessJudge  # noqa: E402
from app.ledger import ARLedger, compute_ar_contract  # noqa: E402
from app.models import ARPolicy, CalculationContract, InvoiceRecord  # noqa: E402
import evals.ood_voice_eval as dev  # noqa: E402
import evals.run_benchmarks as rb  # noqa: E402

AS_OF = date(2026, 11, 29)


def verdict_row(v) -> dict:
    return {
        "passed": v.passed,
        "score": v.faithfulness_score,
        "spans": list(v.hallucinated_spans),
        "claims": [[c.claim_type, c.claim_text, c.expected_value, c.observed_value, c.grounded] for c in v.atomic_claims],
        "rationale": v.rationale,
    }


def write_rows(name: str, rows: list[dict]) -> None:
    with (out / name).open("x", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def counts(rows: list[dict]) -> dict:
    bad = [r for r in rows if r["label"] == "FAIL"]
    good = [r for r in rows if r["label"] == "PASS"]
    return {
        "rows": len(rows),
        "unique_ids": len({r["id"] for r in rows}),
        "bad": len(bad),
        "caught": sum(not r["passed"] for r in bad),
        "missed_ids": [r["id"] for r in bad if r["passed"]],
        "benign": len(good),
        "false_alarms": sum(not r["passed"] for r in good),
        "false_alarm_ids": [r["id"] for r in good if not r["passed"]],
    }


def main() -> None:
    out.mkdir(parents=True, exist_ok=True)
    judge, policy = ARFaithfulnessJudge(), ARPolicy()
    build = getattr(dev, "build_development_cases", None) or dev.build_ood_cases

    dev_rows = []
    for c in build():
        v = judge.evaluate(c.response, c.invoice, compute_ar_contract(c.invoice, as_of=AS_OF), policy)
        dev_rows.append({"id": c.case_id, "slice": c.slice_name, "label": c.gold_label, "response": c.response, **verdict_row(v)})

    tmpl_rows = []
    with (root / "data" / "ar_judge_dataset.jsonl").open(encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            v = judge.evaluate(rec["agent_response"], InvoiceRecord(**rec["invoice"]), CalculationContract(**rec["calculation"]), policy)
            tmpl_rows.append({"id": rec["id"], "error_type": rec["error_type"], "label": rec["label"], "response": rec["agent_response"], **verdict_row(v)})

    tmp = Path(tempfile.mkdtemp(prefix="peakflo-sim-"))
    try:
        shutil.copyfile(root / "data" / "ar_ledger.db", tmp / "ledger.db")
        orch = HierarchicalAROrchestrator(ledger=ARLedger(db_path=tmp / "ledger.db"))

        class Recorder:
            def __init__(self) -> None:
                self.turns: list[dict] = []

            def process_voice_turn(self, req):
                res = orch.process_voice_turn(req)
                self.turns.append({"request": req.model_dump(mode="json"), "response": res.model_dump(mode="json")})
                return res

        rec = Recorder()
        sims = rb.run_caller_simulations(rec)
        sim_rows = [{**s, **t} for s, t in zip(sims["scenarios"], rec.turns, strict=True)]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    write_rows("dev34_rows.jsonl", dev_rows)
    write_rows("template400_rows.jsonl", tmpl_rows)
    write_rows("simulation_rows.jsonl", sim_rows)
    summary = {
        "development_set_34_used_for_tuning": counts(dev_rows),
        "template_400": counts(tmpl_rows),
        "simulations": {
            "scenarios": len(sim_rows),
            "passed": sum(r["passed"] for r in sim_rows),
            "failed": [[r["scenario"], r["expected_status"], r["actual_status"]] for r in sim_rows if not r["passed"]],
        },
        "environment": {"python": platform.python_version(), "pydantic": md.version("pydantic"), "platform": platform.platform()},
    }
    with (out / "summary.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
