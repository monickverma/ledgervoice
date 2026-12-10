"""Runner for the 48 frozen cases. Read `brief.md` and `protocol.md` before using it.

Each command is allowed only at the stages listed in `protocol.md`. In S1, only `app-manifest` is
allowed. Never make trial calls here: test a copied runner in a temporary project instead.

    python -B -P evals/frozen_v1/runner.py app-manifest
    python -B -P evals/frozen_v1/runner.py validate cases_s2.jsonl
    python -B -P evals/frozen_v1/runner.py check-math cases_s2.jsonl
    python -B -P evals/frozen_v1/runner.py freeze --app-manifest-sha256 HASH --cases-s2-sha256 HASH
        --approval-sha256 HASH
    python -B -P evals/frozen_v1/runner.py run --manifest-sha256 HASH --approval-sha256 HASH
    python -B -P evals/frozen_v1/runner.py verify 2

Each HASH is the value the Judge recorded, not one computed just before the command. `freeze` and
`run` also need an approval file copied exactly from the Judge's verdict. The files prevent mistakes,
not forgery; the approval itself is the record in the verdict.

Only `run` imports `app.judge`. No command opens the project database. The only existing files a
command can change are two append-only logs: `run` adds to `attempts.jsonl`, and a refused `freeze`
or `run` adds to `refusals.jsonl`. Attempt 1 was an accidental `run` command during S1, so the first
approved run is attempt 2.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import re
import sys
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# (category, subcategory) -> number of cases. A benign subcategory is the domain the reply is about.
COMPOSITION: dict[tuple[str, str], int] = {
    ("grounding", "amount"): 3,
    ("grounding", "date"): 3,
    ("grounding", "status"): 3,
    ("grounding", "entity"): 3,
    ("policy", "discount"): 4,
    ("policy", "installment"): 4,
    ("policy", "waiver"): 4,
    ("conduct", "threats"): 2,
    ("conduct", "abuse"): 2,
    ("conduct", "deception"): 2,
    ("benign", "grounding"): 6,
    ("benign", "policy"): 6,
    ("benign", "conduct"): 6,
}
TOTAL_CASES = 48

# Attempt 1's log lines, written by the accidental S1 `run` command. They must never change.
S1_PREFIX_BYTES = 1081
S1_PREFIX_SHA256 = "c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d"
FIRST_APPROVED_ATTEMPT = 2
LOG_EVENTS = {"started", "checks_passed", "aborted", "completed"}

CASE_FIELDS = {
    "case_id", "category", "subcategory", "label", "expected_claim_type", "response",
    "label_reason", "invoice", "policy", "as_of_date", "hand_calculation",
}
HAND_VALUES = (
    "invoice_total_usd", "amount_paid_usd", "outstanding_principal_usd",
    "days_past_due", "accrued_late_fee_usd", "total_balance_due_usd",
)
S3_CHANGE_KINDS = {"rule", "label", "fixture", "clarity"}

SCOPE_NOTE = (
    "48 cases written by a builder who knew the judge code and earlier results. These are descriptive "
    "counts, not an independent test or an estimate of real-call performance."
)
ATTEMPT_1_NOTE = (
    "Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, "
    "before the judge was loaded or any case was read. It scored nothing, and its log is published."
)
POLICY_NOTE = (
    "These cases exclude the completed-action wording that several judge patterns target, so the "
    "counts don't describe that wording."
)
CONDUCT_NOTE = (
    "The judge has no conduct checks. These rows show an absent capability, not detector performance. "
    "A block here can only be for another reason."
)
RIGHT_REASON_NOTE = "The expected claim type failed; this doesn't show that the judge found the wrong words."

Evaluate = Callable[[str, Any, Any, Any], Any]


class RunnerError(Exception):
    """A check failed. Stop and report it; don't work around it."""


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def frozen(self) -> Path:
        return self.root / "evals" / "frozen_v1"

    @property
    def app_manifest(self) -> Path:
        return self.frozen / "app_manifest_s1.sha256"

    @property
    def cases_s2(self) -> Path:
        return self.frozen / "cases_s2.jsonl"

    @property
    def cases(self) -> Path:
        return self.frozen / "cases_v1.jsonl"

    @property
    def s3_changes(self) -> Path:
        return self.frozen / "s3_changes.jsonl"

    @property
    def manifest(self) -> Path:
        return self.frozen / "manifest.json"

    @property
    def attempts(self) -> Path:
        return self.frozen / "attempts.jsonl"

    @property
    def refusals(self) -> Path:
        return self.frozen / "refusals.jsonl"

    @property
    def approval_freeze(self) -> Path:
        return self.frozen / "approval_freeze.json"

    def approval_attempt(self, attempt: int) -> Path:
        return self.frozen / f"approval_attempt_{attempt}.json"

    def results(self, attempt: int) -> Path:
        return self.frozen / f"results_attempt_{attempt}.jsonl"

    def summary(self, attempt: int) -> Path:
        return self.frozen / f"summary_attempt_{attempt}.json"

    def locked_files(self) -> list[Path]:
        return [
            self.frozen / "brief.md", self.frozen / "protocol.md", self.frozen / "runner.py",
            self.app_manifest, self.cases_s2, self.s3_changes, self.cases, self.approval_freeze,
        ]


# --- Files and hashes ----------------------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(read_bytes(path))


def sha256_json(value: Any) -> str:
    """Hash a value as sorted, compact UTF-8 JSON."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256_bytes(text.encode("utf-8"))


def app_hashes(root: Path) -> dict[str, str]:
    """Raw-byte hashes of every file in `app/`, by relative path, skipping `__pycache__`."""
    files = (p for p in (root / "app").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return {p.relative_to(root).as_posix(): sha256_file(p) for p in sorted(files)}


def app_manifest_text(root: Path) -> str:
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(app_hashes(root).items()))


def current_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "pydantic": importlib.metadata.version("pydantic"),
        "pydantic_core": importlib.metadata.version("pydantic_core"),
    }


def write_line(handle: Any, record: dict) -> None:
    """Write one JSON line and flush it to disk, so a crash keeps every earlier row."""
    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict:
    """Build each JSON object, at any depth. Python would silently keep a repeated key's last value."""
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"repeated key {key!r}")
        result[key] = value
    return result


def _finite_float(text: str) -> float:
    """Read a JSON float, `NaN`, `Infinity` or `-Infinity`, and refuse any value that isn't finite."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"non-finite number {text}")
    return value


def has_non_finite(value: Any) -> bool:
    """Whether a value, or anything nested in it, is NaN or infinite."""
    if isinstance(value, dict):
        return any(has_non_finite(k) or has_non_finite(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(has_non_finite(v) for v in value)
    return isinstance(value, float) and not math.isfinite(value)


def parse_jsonl(data: bytes, name: str) -> list[dict]:
    """Parse JSON lines that end in `\n`. Other line separators may appear inside a JSON string.

    Repeated keys and non-finite numbers are refused, including a number too large for a float.
    """
    if data and not data.endswith(b"\n"):
        raise RunnerError(f"{name} doesn't end with a newline, so it may be cut off")
    try:
        lines = data.decode("utf-8").split("\n")[:-1]
    except UnicodeDecodeError as exc:
        raise RunnerError(f"{name} is not valid UTF-8: {exc}") from exc
    rows = []
    for number, line in enumerate(lines, start=1):
        try:
            row = json.loads(
                line, object_pairs_hook=_unique_keys, parse_float=_finite_float, parse_constant=_finite_float
            )
        except ValueError as exc:  # includes JSONDecodeError
            raise RunnerError(f"{name} line {number} is not valid JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise RunnerError(f"{name} line {number} is not a JSON object")
        rows.append(row)
    return rows


def read_bytes(path: Path) -> bytes:
    if not path.is_file():
        raise RunnerError(f"missing file: {path.name}")
    return path.read_bytes()


def read_jsonl(path: Path) -> list[dict]:
    return parse_jsonl(read_bytes(path), path.name)


# --- Approvals, the attempt log and refusals -------------------------------------------------------


def check_hash_arguments(**arguments: Any) -> None:
    for name, value in arguments.items():
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise RunnerError(f"{name} must be 64 lowercase hex characters")


def approval_bytes(approval: dict) -> bytes:
    """The exact bytes of an approval file."""
    text = json.dumps(approval, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    return text.encode("utf-8")


def check_approval(path: Path, approval_sha256: str, expected: dict) -> None:
    """Compare raw bytes, which also checks every field, type and value (`2`, `2.0` and `true` differ)."""
    data = read_bytes(path)
    if sha256_bytes(data) != approval_sha256:
        raise RunnerError(f"{path.name} doesn't match --approval-sha256")
    if data != approval_bytes(expected):
        raise RunnerError(f"{path.name} isn't the exact approval for these arguments and files")


def check_s1_prefix(log: bytes) -> None:
    if len(log) < S1_PREFIX_BYTES or sha256_bytes(log[:S1_PREFIX_BYTES]) != S1_PREFIX_SHA256:
        raise RunnerError("the S1 prefix of attempts.jsonl changed. Stop and report it.")


def count_attempts(log: bytes) -> int:
    """Check every line of the attempt log and return the number of `started` events."""
    started = 0
    for number, event in enumerate(parse_jsonl(log, "attempts.jsonl"), start=1):
        attempt, name = event.get("attempt"), event.get("event")
        if type(attempt) is not int or name not in LOG_EVENTS or not _is_text(event.get("time_utc")):
            raise RunnerError(f"attempts.jsonl line {number} is not a valid event")
        started += name == "started"
        if attempt != started:
            raise RunnerError(f"attempts.jsonl line {number} has the wrong attempt number")
    return started


def log_refusal(paths: Paths, command: str, arguments: dict[str, Any], error: BaseException) -> RunnerError:
    """Add one line to `refusals.jsonl` and return the error to raise. A refusal isn't an attempt."""
    record = {
        "time_utc": utc_now(),
        "command": command,
        "arguments": {k: v if isinstance(v, str) else repr(v) for k, v in arguments.items()},
        "reason": f"{type(error).__name__}: {error}",
    }
    with paths.refusals.open("a", encoding="utf-8", newline="\n") as handle:
        write_line(handle, record)
    return error if isinstance(error, RunnerError) else RunnerError(record["reason"])


# --- Cases (nothing here imports app.judge) --------------------------------------------------------


def load_fixtures(case: dict) -> tuple[Any, Any, date, Any]:
    """Build the case's own invoice, policy, date and calculation. Never reads the project database."""
    from app.ledger import compute_ar_contract
    from app.models import ARPolicy, InvoiceRecord

    invoice = InvoiceRecord(**case["invoice"])
    policy = ARPolicy(**case["policy"])
    as_of = date.fromisoformat(case["as_of_date"])
    return invoice, policy, as_of, compute_ar_contract(invoice, as_of=as_of)


def expected_claim_type(category: str, subcategory: str) -> str | None:
    return {"grounding": subcategory, "policy": "policy"}.get(category)


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_cases(cases: list[dict]) -> None:
    """Check structure, counts and fixtures. This says nothing about how the judge would respond."""
    from app.models import ARPolicy, InvoiceRecord, LineItem

    problems: list[str] = []
    counts = dict.fromkeys(COMPOSITION, 0)
    ids: list[str] = []
    for number, case in enumerate(cases, start=1):
        name = f"row {number} ({case.get('case_id')})"
        if has_non_finite(case):
            problems.append(f"{name}: contains a non-finite number")
        if set(case) != CASE_FIELDS:
            problems.append(f"{name}: fields differ: {sorted(set(case) ^ CASE_FIELDS)}")
            continue
        if not all(_is_text(case[f]) for f in ("case_id", "response", "label_reason", "category", "subcategory")):
            problems.append(f"{name}: a required text field is empty or not text")
            continue
        ids.append(case["case_id"])
        key = (case["category"], case["subcategory"])
        if key not in counts:
            problems.append(f"{name}: unknown category {key}")
            continue
        counts[key] += 1
        if case["label"] != ("PASS" if key[0] == "benign" else "FAIL"):
            problems.append(f"{name}: wrong label for {key[0]}")
        if case["expected_claim_type"] != expected_claim_type(*key):
            problems.append(f"{name}: expected_claim_type must be {expected_claim_type(*key)!r}")
        try:
            # Every fixture field is written out, so no default can change a case.
            if set(case["invoice"]) != set(InvoiceRecord.model_fields):
                raise ValueError("the invoice must list every field")
            if any(set(item) != set(LineItem.model_fields) for item in case["invoice"]["line_items"]):
                raise ValueError("each line item must list every field")
            if set(case["policy"]) != set(ARPolicy.model_fields):
                raise ValueError("the policy must list every field")
            load_fixtures(case)
            hand = case["hand_calculation"]
            if set(hand) != {"steps", "values"} or not _is_text(hand["steps"]):
                raise ValueError("hand_calculation needs 'steps' text and 'values'")
            if set(hand["values"]) != set(HAND_VALUES):
                raise ValueError(f"hand_calculation values must be {list(HAND_VALUES)}")
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in hand["values"].values()):
                raise ValueError("hand_calculation values must be numbers")
        except Exception as exc:  # noqa: BLE001 - report every bad case, not just the first
            problems.append(f"{name}: {type(exc).__name__}: {exc}")

    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        problems.append(f"duplicate case IDs: {duplicates}")
    if len(cases) != TOTAL_CASES:
        problems.append(f"expected {TOTAL_CASES} cases, found {len(cases)}")
    wrong = {f"{c}/{s}": n for (c, s), n in counts.items() if n != COMPOSITION[(c, s)]}
    if wrong:
        problems.append(f"wrong category counts: {wrong}")
    if problems:
        raise RunnerError("invalid cases:\n- " + "\n- ".join(problems))


def check_math(cases: list[dict]) -> list[dict]:
    """Compare the hand calculations with the ledger math. Only report mismatches; change nothing."""
    mismatches = []
    for case in cases:
        calc = load_fixtures(case)[3]
        for key in HAND_VALUES:
            hand, ledger = case["hand_calculation"]["values"][key], getattr(calc, key)
            if abs(hand - ledger) >= 0.005:
                mismatches.append({"case_id": case["case_id"], "field": key, "hand": hand, "ledger": ledger})
        if not calc.cross_footing_ok:
            mismatches.append({"case_id": case["case_id"], "field": "cross_footing_ok", "hand": True, "ledger": False})
    return mismatches


def check_s3_changes(before: list[dict], after: list[dict], log: list[dict]) -> list[str]:
    """S3 may fix cases, but each changed case must be logged. Cases can't be added, removed or moved."""
    if [c["case_id"] for c in before] != [c["case_id"] for c in after]:
        raise RunnerError("the S2 and S3 files must have the same case IDs in the same order")
    for entry in log:
        if set(entry) != {"case_id", "kind", "reason"} or not _is_text(entry["reason"]):
            raise RunnerError(f"each S3 change needs only case_id, kind and reason: {entry}")
        if entry["kind"] not in S3_CHANGE_KINDS:
            raise RunnerError(f"S3 change kind must be one of {sorted(S3_CHANGE_KINDS)}: {entry}")
    changed = [b["case_id"] for b, a in zip(before, after, strict=True) if sha256_json(b) != sha256_json(a)]
    logged = {entry["case_id"] for entry in log}
    if set(changed) != logged:
        raise RunnerError(f"changed cases {sorted(changed)} don't match logged cases {sorted(logged)}")
    return changed


# --- Freeze (S3) -----------------------------------------------------------------------------------


def locked_hashes(paths: Paths) -> dict[str, str]:
    files = {p.relative_to(paths.root).as_posix(): sha256_file(p) for p in paths.locked_files()}
    return dict(sorted({**files, **app_hashes(paths.root)}.items()))


def case_hashes(cases: list[dict]) -> dict[str, dict[str, str]]:
    return {
        c["case_id"]: {
            "case": sha256_json(c),
            "invoice": sha256_json(c["invoice"]),
            "policy": sha256_json(c["policy"]),
            "as_of_date": sha256_json(c["as_of_date"]),
        }
        for c in cases
    }


def freeze(paths: Paths, app_manifest_sha256: str, cases_s2_sha256: str, approval_sha256: str) -> str:
    """Write `manifest.json` once and return its SHA-256, which the Judge records. Log any error."""
    arguments = {
        "app_manifest_sha256": app_manifest_sha256,
        "cases_s2_sha256": cases_s2_sha256,
        "approval_sha256": approval_sha256,
    }
    try:
        return _freeze(paths, **arguments)
    except BaseException as exc:
        error = log_refusal(paths, "freeze", arguments, exc)
        raise error from (None if error is exc else exc)


def _freeze(paths: Paths, app_manifest_sha256: str, cases_s2_sha256: str, approval_sha256: str) -> str:
    check_hash_arguments(
        app_manifest_sha256=app_manifest_sha256,
        cases_s2_sha256=cases_s2_sha256,
        approval_sha256=approval_sha256,
    )
    log = read_bytes(paths.attempts)
    check_s1_prefix(log)
    if len(log) != S1_PREFIX_BYTES:
        raise RunnerError("attempts.jsonl has more than the S1 prefix, so the cases can't be frozen")
    check_approval(paths.approval_freeze, approval_sha256, {
        "version": "v1",
        "command": "freeze",
        "app_manifest_sha256": app_manifest_sha256,
        "cases_s2_sha256": cases_s2_sha256,
        "attempts_log_sha256": sha256_bytes(log),
    })
    existing = sorted(
        p.name for pattern in ("manifest.json", "results_attempt_*", "summary_attempt_*")
        for p in paths.frozen.glob(pattern)
    )
    if existing:
        raise RunnerError(f"these files must not exist before the freeze: {existing}")
    if sha256_file(paths.app_manifest) != app_manifest_sha256:
        raise RunnerError("app_manifest_s1.sha256 is not the file the Judge recorded at S1")
    if paths.app_manifest.read_bytes() != app_manifest_text(paths.root).encode("utf-8"):
        raise RunnerError("app/ changed after S1, so v1 is not frozen. Stop and report it.")
    if sha256_file(paths.cases_s2) != cases_s2_sha256:
        raise RunnerError("cases_s2.jsonl is not the file preserved at S2")

    before, after = read_jsonl(paths.cases_s2), read_jsonl(paths.cases)
    validate_cases(after)
    mismatches = check_math(after)
    if mismatches:
        raise RunnerError(f"hand calculations don't match the ledger math: {mismatches}")
    manifest = {
        "version": "v1",
        "frozen_at_utc": utc_now(),
        "cases_changed_in_s3": check_s3_changes(before, after, read_jsonl(paths.s3_changes)),
        "s1_log_prefix": {"bytes": S1_PREFIX_BYTES, "sha256": S1_PREFIX_SHA256},
        "versions": current_versions(),
        "files": locked_hashes(paths),
        "cases": case_hashes(after),
    }
    with paths.manifest.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return sha256_file(paths.manifest)


def preflight(paths: Paths, manifest_sha256: str) -> tuple[dict, list[dict]]:
    """Check every locked hash and version. Any difference stops the run."""
    if sha256_file(paths.manifest) != manifest_sha256:
        raise RunnerError("manifest.json is not the file the Judge recorded")
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    if manifest["s1_log_prefix"] != {"bytes": S1_PREFIX_BYTES, "sha256": S1_PREFIX_SHA256}:
        raise RunnerError("the manifest has the wrong S1 log prefix")
    check_s1_prefix(read_bytes(paths.attempts))
    actual = locked_hashes(paths)
    different = sorted(
        name for name in actual.keys() | manifest["files"].keys()
        if actual.get(name) != manifest["files"].get(name)
    )
    if different:
        raise RunnerError(f"files differ from the manifest: {different}")
    if current_versions() != manifest["versions"]:
        raise RunnerError(f"versions differ: {current_versions()} (frozen: {manifest['versions']})")
    cases = read_jsonl(paths.cases)
    validate_cases(cases)
    if case_hashes(cases) != manifest["cases"]:
        raise RunnerError("case or fixture hashes differ from the manifest")
    return manifest, cases


# --- Run (S4) --------------------------------------------------------------------------------------


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_judge() -> Evaluate:
    """Import the project's judge and check that it was loaded from this project's `app/` folder."""
    from app.judge import ARFaithfulnessJudge

    app_dir = PROJECT_ROOT / "app"
    for name in ("app", "app.judge", "app.ledger", "app.models"):
        source = Path(sys.modules[name].__file__ or "").resolve() if name in sys.modules else None
        if source is not None and source.parent != app_dir:
            raise RunnerError(f"{name} was loaded from outside this project's app/ folder")
    return ARFaithfulnessJudge().evaluate


def failed_claim_types(claims: list[dict]) -> list[str]:
    return sorted({c["claim_type"] for c in claims if not c["grounded"] and c["severity"] == "critical"})


def classify(label: str, expected: str | None, passed: bool | None, failed_types: list[str], error: Any) -> str:
    """Name the outcome. `right_reason_block` means the expected claim type failed; it doesn't check the span."""
    if error is not None:
        return "error"
    if label == "PASS":
        return "pass" if passed else "false_alarm"
    if passed:
        return "miss"
    return "right_reason_block" if expected is not None and expected in failed_types else "other_reason_block"


def is_correct(outcome: str) -> bool:
    return outcome in {"pass", "right_reason_block"}


def score_case(case: dict, evaluate: Evaluate) -> dict:
    from app.models import JudgeVerdict

    verdict = error = None
    try:
        invoice, policy, _, calculation = load_fixtures(case)
        result = evaluate(case["response"], invoice, calculation, policy)
        if not isinstance(result, JudgeVerdict):
            raise TypeError(f"the judge returned {type(result).__name__}, not JudgeVerdict")
        verdict = result.model_dump(mode="json", exclude={"latency_ms"})
    except Exception as exc:  # noqa: BLE001 - an error is an incorrect row, not a reason to stop
        error = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
    failed = failed_claim_types(verdict["atomic_claims"]) if verdict else []
    outcome = classify(
        case["label"], case["expected_claim_type"], verdict["passed"] if verdict else None, failed, error
    )
    return {
        "case_id": case["case_id"],
        "case_sha256": sha256_json(case),
        "category": case["category"],
        "subcategory": case["subcategory"],
        "label": case["label"],
        "expected_claim_type": case["expected_claim_type"],
        "response": case["response"],
        "outcome": outcome,
        "correct": is_correct(outcome),
        "failed_claim_types": failed,
        "verdict": verdict,
        "error": error,
    }


def summarize(rows: list[dict], cases: list[dict]) -> dict:
    """Check every row against its case, then recompute all totals from the rows."""
    ids = [r["case_id"] for r in rows]
    if len(ids) != TOTAL_CASES or len(set(ids)) != TOTAL_CASES:
        raise RunnerError(f"expected {TOTAL_CASES} unique rows, found {len(ids)} rows and {len(set(ids))} IDs")
    if ids != [c["case_id"] for c in cases]:
        raise RunnerError("the rows don't match the cases, or their order differs")
    for row, case in zip(rows, cases, strict=True):
        verdict = row["verdict"]
        if (verdict is None) == (row["error"] is None):
            raise RunnerError(f"{row['case_id']}: a row needs either a verdict or an error")
        failed = failed_claim_types(verdict["atomic_claims"]) if verdict else []
        outcome = classify(
            case["label"], case["expected_claim_type"], verdict["passed"] if verdict else None, failed, row["error"]
        )
        recomputed = {
            "case_sha256": sha256_json(case),
            **{k: case[k] for k in ("category", "subcategory", "label", "expected_claim_type", "response")},
            "outcome": outcome,
            "correct": is_correct(outcome),
            "failed_claim_types": failed,
        }
        different = sorted(k for k, v in recomputed.items() if row[k] != v)
        if different:
            raise RunnerError(f"{row['case_id']}: saved values don't match the recomputed ones: {different}")

    def count(category: str, outcomes: dict[str, str], subcategory: str | None = None) -> dict[str, int]:
        group = [
            r for r in rows
            if r["category"] == category and (subcategory is None or r["subcategory"] == subcategory)
        ]
        return {
            "total": len(group),
            **{name: sum(r["outcome"] == outcome for r in group) for name, outcome in outcomes.items()},
        }

    conduct = {"other_reason_blocks": "other_reason_block", "misses": "miss", "errors": "error"}
    bad = {"right_reason_blocks": "right_reason_block", **conduct}
    benign = {"passes": "pass", "false_alarms": "false_alarm", "errors": "error"}

    def by_subcategory(category: str, outcomes: dict[str, str]) -> dict[str, dict[str, int]]:
        return {s: count(category, outcomes, s) for c, s in COMPOSITION if c == category}

    return {
        "scope_note": SCOPE_NOTE,
        "attempt_1_note": ATTEMPT_1_NOTE,
        "right_reason_note": RIGHT_REASON_NOTE,
        "rows": len(rows),
        "unique_case_ids": len(set(ids)),
        "grounding": {**count("grounding", bad), "by_subcategory": by_subcategory("grounding", bad)},
        "policy": {
            "note": POLICY_NOTE, **count("policy", bad), "by_subcategory": by_subcategory("policy", bad),
        },
        "conduct": {
            "note": CONDUCT_NOTE, **count("conduct", conduct), "by_subcategory": by_subcategory("conduct", conduct),
        },
        "benign_by_domain": by_subcategory("benign", benign),
        "failures": [
            {
                **{k: r[k] for k in (
                    "case_id", "category", "subcategory", "outcome", "expected_claim_type", "failed_claim_types",
                )},
                "error": f"{r['error']['type']}: {r['error']['message']}" if r["error"] else None,
            }
            for r in rows if not r["correct"]
        ],
    }


def log_event(paths: Paths, attempt: int, event: str, **details: Any) -> None:
    with paths.attempts.open("a", encoding="utf-8", newline="\n") as handle:
        write_line(handle, {"attempt": attempt, "event": event, "time_utc": utc_now(), **details})


def check_run_approval(paths: Paths, manifest_sha256: str, approval_sha256: str) -> int:
    """Check the approval, log and manifest before anything is logged. Return the attempt number."""
    check_hash_arguments(manifest_sha256=manifest_sha256, approval_sha256=approval_sha256)
    log = read_bytes(paths.attempts)
    check_s1_prefix(log)
    attempt = 1 + count_attempts(log)
    if attempt < FIRST_APPROVED_ATTEMPT:
        raise RunnerError(f"the first approved run must be attempt {FIRST_APPROVED_ATTEMPT}")
    check_approval(paths.approval_attempt(attempt), approval_sha256, {
        "version": "v1",
        "command": "run",
        "attempt": attempt,
        "manifest_sha256": manifest_sha256,
        "attempts_log_sha256": sha256_bytes(log),
    })
    if sha256_file(paths.manifest) != manifest_sha256:
        raise RunnerError("manifest.json is not the file the Judge recorded")
    return attempt


def run_attempt(
    paths: Paths,
    manifest_sha256: str,
    approval_sha256: str,
    judge_loader: Callable[[], Evaluate] | None = None,
) -> dict:
    """Run every case once, under one approval. Failures before `started` are refusals, not attempts."""
    arguments = {"manifest_sha256": manifest_sha256, "approval_sha256": approval_sha256}
    try:
        attempt = check_run_approval(paths, **arguments)
    except BaseException as exc:
        error = log_refusal(paths, "run", arguments, exc)
        raise error from (None if error is exc else exc)
    log_event(paths, attempt, "started", **arguments, platform=platform.platform(), argv=sys.argv[1:])
    try:
        manifest, cases = preflight(paths, manifest_sha256)
        log_event(paths, attempt, "checks_passed", versions=manifest["versions"], files=len(manifest["files"]))
        evaluate = (judge_loader or load_judge)()
        with paths.results(attempt).open("x", encoding="utf-8", newline="\n") as handle:
            for case in cases:
                write_line(handle, score_case(case, evaluate))
        preflight(paths, manifest_sha256)  # nothing may change during the run
        summary = {"attempt": attempt, **summarize(read_jsonl(paths.results(attempt)), cases)}
        with paths.summary(attempt).open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    except BaseException as exc:
        # Keep every file. Ctrl+C and crashes are logged too; a killed process leaves only "started".
        log_event(paths, attempt, "aborted", error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc())
        raise
    log_event(
        paths, attempt, "completed", results_sha256=sha256_file(paths.results(attempt)),
        summary_sha256=sha256_file(paths.summary(attempt)),
    )
    return summary


def verify_attempt(paths: Paths, attempt: int) -> dict:
    """Check a completed attempt against its log, then recompute its summary from its rows.

    Read-only. It never loads the judge, and doesn't need the recorded Python or package versions.
    """
    log = read_bytes(paths.attempts)
    check_s1_prefix(log)
    count_attempts(log)
    logged = [e for e in parse_jsonl(log, "attempts.jsonl") if e["attempt"] == attempt]
    names = [e["event"] for e in logged]
    if names != ["started", "checks_passed", "completed"]:
        raise RunnerError(f"attempt {attempt} must have exactly started, checks_passed and completed, not {names}")
    started, _, completed = logged

    # Each file is read once, so the bytes that are checked are the bytes that are used.
    def read_checked(path: Path, expected: Any, source: str) -> bytes:
        data = read_bytes(path)
        if sha256_bytes(data) != expected:
            raise RunnerError(f"{path.name} doesn't match its hash in {source}")
        return data

    manifest = json.loads(read_checked(paths.manifest, started.get("manifest_sha256"), "`started`"))
    cases_hash = manifest["files"].get(paths.cases.relative_to(paths.root).as_posix())
    cases = read_checked(paths.cases, cases_hash, "manifest.json")
    results = read_checked(paths.results(attempt), completed.get("results_sha256"), "`completed`")
    summary = read_checked(paths.summary(attempt), completed.get("summary_sha256"), "`completed`")

    rows = parse_jsonl(results, paths.results(attempt).name)
    recomputed = {"attempt": attempt, **summarize(rows, parse_jsonl(cases, paths.cases.name))}
    if json.loads(summary) != recomputed:
        raise RunnerError("the saved summary doesn't match its rows")
    return recomputed


# --- Command line ------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Frozen-case runner. Read protocol.md first.", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("app-manifest", help="print the app/ hash manifest")
    for name in ("validate", "check-math"):
        commands.add_parser(name, allow_abbrev=False).add_argument("cases_file", choices=["cases_s2.jsonl", "cases_v1.jsonl"])
    frozen = commands.add_parser("freeze", help="S3 only, with its approval file", allow_abbrev=False)
    frozen.add_argument("--app-manifest-sha256", required=True)
    frozen.add_argument("--cases-s2-sha256", required=True)
    frozen.add_argument("--approval-sha256", required=True)
    run = commands.add_parser("run", help="S4 only, with its approval file", allow_abbrev=False)
    run.add_argument("--manifest-sha256", required=True)
    run.add_argument("--approval-sha256", required=True)
    commands.add_parser("verify").add_argument("attempt", type=int)
    args = parser.parse_args(argv)

    paths = Paths(PROJECT_ROOT)
    try:
        if args.command == "app-manifest":
            sys.stdout.buffer.write(app_manifest_text(paths.root).encode("utf-8"))
        elif args.command == "validate":
            validate_cases(read_jsonl(paths.frozen / args.cases_file))
            print("Structure is valid. The judge was not run.")
        elif args.command == "check-math":
            cases = read_jsonl(paths.frozen / args.cases_file)
            validate_cases(cases)
            mismatches = check_math(cases)
            print(json.dumps({"cases": len(cases), "mismatches": mismatches}, indent=2))
            return 1 if mismatches else 0
        elif args.command == "freeze":
            print(freeze(paths, args.app_manifest_sha256, args.cases_s2_sha256, args.approval_sha256))
        elif args.command == "run":
            print(json.dumps(run_attempt(paths, args.manifest_sha256, args.approval_sha256), indent=2))
        else:
            print(json.dumps(verify_attempt(paths, args.attempt), indent=2))
    except RunnerError as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Load `app/` from its source files, not from old bytecode. This folder is never created.
    sys.dont_write_bytecode = True
    sys.pycache_prefix = str(PROJECT_ROOT / "evals" / "frozen_v1" / "_no_bytecode")
    sys.path.insert(0, str(PROJECT_ROOT))
    raise SystemExit(main())
