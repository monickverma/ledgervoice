"""Compare saved before and after rows. Reads JSON files only; it runs no project code.

    python -I -B records/compare_rows.py evals/baseline_v1 AFTER_FOLDER

Every difference is listed. Rationale-only differences are listed separately from differences in
the verdict, score, spans or claims. It exits with code 1 if the inputs, labels or IDs differ.
"""

import json
import sys
from pathlib import Path

INPUT_FIELDS = {"id", "label", "response", "slice", "error_type"}
RESULT_FIELDS = ("passed", "score", "spans", "claims", "rationale")


def load(folder: str, name: str) -> list[dict]:
    with (Path(folder) / name).open(encoding="utf-8", newline="\n") as handle:
        return [json.loads(line) for line in handle]


def compare(before: list[dict], after: list[dict]) -> dict:
    same_ids = [r["id"] for r in before] == [r["id"] for r in after]
    result = {
        "rows_before": len(before),
        "rows_after": len(after),
        "unique_ids_before": len({r["id"] for r in before}),
        "unique_ids_after": len({r["id"] for r in after}),
        "same_ids_in_order": same_ids,
        "inputs_changed": [],
        "other_fields_changed": [],
        "identical": 0,
        "changed_by_field": dict.fromkeys(RESULT_FIELDS, 0),
        "rationale_only": [],
        "verdict_score_span_or_claim_differences": [],
    }
    if not same_ids:
        return result
    for old, new in zip(before, after, strict=True):
        changed = [k for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]
        if INPUT_FIELDS & set(changed):
            result["inputs_changed"].append(old["id"])
        others = sorted(set(changed) - INPUT_FIELDS - set(RESULT_FIELDS))
        if others:
            result["other_fields_changed"].append({"id": old["id"], "fields": others})
        results = [k for k in RESULT_FIELDS if k in changed]
        for key in results:
            result["changed_by_field"][key] += 1
        if results == ["rationale"]:
            result["rationale_only"].append(old["id"])
        elif results:
            result["verdict_score_span_or_claim_differences"].append(
                {"id": old["id"], "label": old["label"], **{k: {"before": old[k], "after": new[k]} for k in results}}
            )
        if not changed:
            result["identical"] += 1
    return result


def totals(rows: list[dict]) -> dict:
    bad = [r for r in rows if r["label"] == "FAIL"]
    good = [r for r in rows if r["label"] == "PASS"]
    return {
        "bad": len(bad), "caught": sum(not r["passed"] for r in bad),
        "missed_ids": [r["id"] for r in bad if r["passed"]],
        "benign": len(good), "false_alarm_ids": [r["id"] for r in good if not r["passed"]],
    }


def main() -> int:
    before_dir, after_dir = sys.argv[1:]
    report, ok = {}, True
    for name in ("dev34_rows.jsonl", "template400_rows.jsonl"):
        before, after = load(before_dir, name), load(after_dir, name)
        report[name] = {
            "totals_before": totals(before), "totals_after": totals(after), **compare(before, after),
        }
        ok = ok and report[name]["same_ids_in_order"] and not report[name]["inputs_changed"]
    report["simulation_rows.jsonl"] = {
        "before": load(before_dir, "simulation_rows.jsonl"),
        "after": load(after_dir, "simulation_rows.jsonl"),
    }
    print(json.dumps(report, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
