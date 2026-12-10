"""Tests for the frozen-case runner, using dummy rows only.

They never read or score the real frozen cases, and every file they change is in a temporary project
folder. From the real `evals/frozen_v1/` folder they use only the runner (imported, or copied for
command-line tests), the attempt log's first 1081 bytes, and file hashes, to check that nothing
changed. A stub with canned verdicts replaces the judge everywhere except in the last test.
"""

from __future__ import annotations

import contextlib
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.models import ARPolicy, AtomicClaim, InvoiceRecord, JudgeVerdict, LineItem
from evals.frozen_v1 import runner
from evals.frozen_v1.runner import COMPOSITION, Paths, RunnerError

REAL = Paths(runner.PROJECT_ROOT)
REAL_LOAD_JUDGE = runner.load_judge
with REAL.attempts.open("rb") as _log:
    S1_PREFIX = _log.read(1081)
ZERO = "0" * 64

INVOICE = InvoiceRecord(
    invoice_id="INV-1900-0001",
    customer_id="DUMMY",
    customer_name="Dummy Customer",
    issue_date="1900-01-01",
    due_date="1900-01-31",
    status="issued",
    line_items=[LineItem(sku="DUMMY", description="Dummy item", quantity=1, unit_price_usd=100.0)],
    last_updated_iso="1900-01-01T00:00:00Z",
).model_dump(mode="json")
HAND_VALUES = {
    "invoice_total_usd": 100.0, "amount_paid_usd": 0.0, "outstanding_principal_usd": 100.0,
    "days_past_due": 0, "accrued_late_fee_usd": 0.0, "total_balance_due_usd": 100.0,
}


def real_frozen_hashes() -> dict[str, str]:
    files = (p for p in REAL.frozen.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return {p.relative_to(REAL.frozen).as_posix(): runner.sha256_file(p) for p in files}


@pytest.fixture(scope="module", autouse=True)
def real_frozen_files_never_change():
    before = real_frozen_hashes()
    yield
    assert real_frozen_hashes() == before


def must_not_load():
    raise AssertionError("the judge was loaded")


@pytest.fixture(autouse=True)
def real_judge_is_never_loaded(monkeypatch):
    monkeypatch.setattr(runner, "load_judge", must_not_load)


def dummy_cases() -> list[dict]:
    """48 placeholder rows. They have the right shape but no accounts receivable content."""
    cases = []
    for (category, subcategory), total in COMPOSITION.items():
        for _ in range(total):
            number = len(cases) + 1
            cases.append({
                "case_id": f"dummy-{number:02d}",
                "category": category,
                "subcategory": subcategory,
                "label": "PASS" if category == "benign" else "FAIL",
                "expected_claim_type": runner.expected_claim_type(category, subcategory),
                "response": f"Dummy placeholder row {chr(64 + number // 26)}{chr(65 + number % 26)}.",
                "label_reason": "dummy",
                "invoice": copy.deepcopy(INVOICE),
                "policy": ARPolicy().model_dump(mode="json"),
                "as_of_date": "1900-01-31",
                "hand_calculation": {"steps": "dummy", "values": dict(HAND_VALUES)},
            })
    return cases


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8", newline="\n")


@pytest.fixture
def paths(tmp_path: Path) -> Paths:
    p = Paths(tmp_path)
    p.frozen.mkdir(parents=True)
    (tmp_path / "app" / "__pycache__").mkdir(parents=True)
    (tmp_path / "app" / "judge.py").write_bytes(b"# dummy\n")
    (tmp_path / "app" / "__pycache__" / "judge.pyc").write_bytes(b"ignored")
    for name in ("brief.md", "protocol.md", "runner.py"):
        (p.frozen / name).write_bytes(b"dummy\n")
    p.app_manifest.write_bytes(runner.app_manifest_text(tmp_path).encode())
    write_jsonl(p.cases_s2, dummy_cases())
    write_jsonl(p.cases, dummy_cases())
    write_jsonl(p.s3_changes, [])
    p.attempts.write_bytes(S1_PREFIX)
    return p


def freeze_fields(p: Paths) -> dict:
    return {
        "version": "v1",
        "command": "freeze",
        "app_manifest_sha256": runner.sha256_file(p.app_manifest),
        "cases_s2_sha256": runner.sha256_file(p.cases_s2),
        "attempts_log_sha256": runner.S1_PREFIX_SHA256,
    }


def run_fields(p: Paths, manifest_hash: str, attempt: object = 2) -> dict:
    return {
        "version": "v1",
        "command": "run",
        "attempt": attempt,
        "manifest_sha256": manifest_hash,
        "attempts_log_sha256": runner.sha256_file(p.attempts) if p.attempts.exists() else ZERO,
    }


def write_file(path: Path, data: bytes) -> str:
    path.write_bytes(data)
    return runner.sha256_bytes(data)


def freeze(p: Paths) -> str:
    fields = freeze_fields(p)
    approval = write_file(p.approval_freeze, runner.approval_bytes(fields))
    return runner.freeze(p, fields["app_manifest_sha256"], fields["cases_s2_sha256"], approval)


def run(p: Paths, manifest_hash: str, attempt: int = 2, loader=must_not_load) -> dict:
    """Write a valid approval for this attempt, then run it."""
    approval = write_file(p.approval_attempt(attempt), runner.approval_bytes(run_fields(p, manifest_hash, attempt)))
    return runner.run_attempt(p, manifest_hash, approval, judge_loader=loader)


@contextlib.contextmanager
def refused(p: Paths, message: str, command: str):
    """The call must add one refusal line and leave the attempt log unchanged."""
    log = p.attempts.read_bytes() if p.attempts.exists() else None
    earlier = runner.read_jsonl(p.refusals) if p.refusals.exists() else []
    with pytest.raises(RunnerError, match=message):
        yield
    assert (p.attempts.read_bytes() if p.attempts.exists() else None) == log
    refusals = runner.read_jsonl(p.refusals)
    assert refusals[:-1] == earlier
    assert set(refusals[-1]) == {"time_utc", "command", "arguments", "reason"}
    assert refusals[-1]["command"] == command and "approval_sha256" in refusals[-1]["arguments"]


def bad_approval_files(fields: dict) -> dict[str, bytes]:
    """Approval files that differ from the exact one in bytes, fields, types or values."""
    good = runner.approval_bytes(fields)
    bad = {
        "indented": (json.dumps(fields, sort_keys=True, indent=1) + "\n").encode(),
        "unsorted": (json.dumps(dict(sorted(fields.items(), reverse=True)), separators=(",", ":")) + "\n").encode(),
        "no newline": good[:-1],
        "extra newline": good + b"\n",
        "CRLF": good[:-1] + b"\r\n",
        "BOM": b"\xef\xbb\xbf" + good,
        "empty": b"",
        "not JSON": b"approved\n",
        "extra field": runner.approval_bytes({**fields, "note": "x"}),
    }
    for name, value in fields.items():
        wrong = 99 if name == "attempt" else ZERO
        bad[f"missing {name}"] = runner.approval_bytes({k: v for k, v in fields.items() if k != name})
        bad[f"wrong {name}"] = runner.approval_bytes({**fields, name: wrong})
        bad[f"null {name}"] = runner.approval_bytes({**fields, name: None})
        bad[f"list {name}"] = runner.approval_bytes({**fields, name: [value]})
    assert good not in bad.values()
    return bad


BAD_HASHES = ["0", "A" * 64, "g" * 64, ZERO + "\n", ZERO[:-1], "", None, 0]
BAD_LOGS = {
    "missing": None,
    "empty": b"",
    "shortened": S1_PREFIX[:-1],
    "changed": S1_PREFIX.replace(b'"aborted"', b'"abortee"', 1),
    "CRLF": S1_PREFIX.replace(b"\n", b"\r\n"),
}


def set_log(p: Paths, data: bytes | None) -> None:
    if data is None:
        p.attempts.unlink()
    else:
        p.attempts.write_bytes(data)


def verdict(passed: bool, *failed_types: str) -> JudgeVerdict:
    return JudgeVerdict(
        passed=passed,
        faithfulness_score=1.0 if passed else 0.0,
        deterministic_checks_passed=passed,
        atomic_claims=[
            AtomicClaim(
                claim_type=t, claim_text="dummy", expected_value="", observed_value="",
                grounded=False, severity="critical",
            )
            for t in failed_types
        ],
        rationale="dummy",
        latency_ms=0.0,
    )


def stub_judge(results: dict[str, object]):
    """Return canned verdicts by case ID. Other rows get a passing verdict."""
    by_response = {c["response"]: results.get(c["case_id"], verdict(True)) for c in dummy_cases()}
    assert len(by_response) == 48

    def evaluate(response, invoice, calculation, policy):
        assert invoice.invoice_id == calculation.invoice_id == "INV-1900-0001"
        result = by_response[response]
        if isinstance(result, BaseException):
            raise result
        return result

    return lambda: evaluate


def events(p: Paths, attempt: int = 2) -> list[str]:
    """Return one attempt's events. The S1 prefix holds attempt 1 and must never change."""
    assert p.attempts.read_bytes()[:1081] == S1_PREFIX
    return [e["event"] for e in runner.read_jsonl(p.attempts) if e["attempt"] == attempt]


def test_real_log_still_starts_with_the_s1_prefix() -> None:
    assert len(S1_PREFIX) == runner.S1_PREFIX_BYTES == 1081
    assert runner.S1_PREFIX_SHA256 == "c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d"
    assert runner.sha256_bytes(S1_PREFIX) == runner.S1_PREFIX_SHA256
    assert runner.count_attempts(S1_PREFIX) == 1


def test_approval_bytes_follow_the_ruling() -> None:
    fields = {"version": "v1", "command": "run", "attempt": 2, "manifest_sha256": "é"}
    assert runner.approval_bytes(fields) == (
        b'{"attempt":2,"command":"run","manifest_sha256":"\\u00e9","version":"v1"}\n'
    )


def test_composition_is_the_planned_48() -> None:
    totals: dict[str, int] = {}
    for (category, _), total in COMPOSITION.items():
        totals[category] = totals.get(category, 0) + total
    assert totals == {"grounding": 12, "policy": 12, "conduct": 6, "benign": 18}
    assert sum(totals.values()) == runner.TOTAL_CASES == 48
    runner.validate_cases(dummy_cases())
    assert runner.check_math(dummy_cases()) == []


@pytest.mark.parametrize(
    "change,message",
    [
        (lambda c: c.pop(), "expected 48 cases, found 47"),
        (lambda c: c[1].update(case_id="dummy-01"), "duplicate case IDs"),
        (lambda c: c[0].update(label="PASS"), "wrong label"),
        (lambda c: c[0].update(expected_claim_type="date"), "expected_claim_type must be 'amount'"),
        (lambda c: c[24].update(expected_claim_type="policy"), "expected_claim_type must be None"),
        (lambda c: c[0].update(subcategory="other"), "unknown category"),
        (lambda c: c[0].update(subcategory="date", expected_claim_type="date"), "wrong category counts"),
        (lambda c: c[0].update(extra=1), "fields differ"),
        (lambda c: c[0].update(response=" "), "empty or not text"),
        (lambda c: c[0]["invoice"].pop("late_fee_rate_monthly"), "the invoice must list every field"),
        (lambda c: c[0]["invoice"]["line_items"][0].pop("tax_rate"), "each line item must list every field"),
        (lambda c: c[0]["policy"].pop("max_auto_discount_pct"), "the policy must list every field"),
        (lambda c: c[0].update(as_of_date="not a date"), "ValueError"),
        (lambda c: c[0]["hand_calculation"].update(steps=""), "needs 'steps' text"),
        (lambda c: c[0]["hand_calculation"]["values"].pop("days_past_due"), "values must be"),
        (lambda c: c[0]["hand_calculation"]["values"].update(days_past_due=float("nan")), "non-finite number"),
        (lambda c: c[0]["hand_calculation"]["values"].update(days_past_due=float("inf")), "non-finite number"),
        (lambda c: c[0]["invoice"]["line_items"][0].update(unit_price_usd=float("inf")), "non-finite number"),
        (lambda c: c[0]["policy"].update(max_auto_discount_pct=float("-inf")), "non-finite number"),
        (lambda c: c[0].update(extra=[{"x": float("nan")}]), "non-finite number"),
    ],
)
def test_bad_case_files_are_rejected(change, message) -> None:
    cases = dummy_cases()
    change(cases)
    with pytest.raises(RunnerError, match=message):
        runner.validate_cases(cases)


def test_math_mismatch_is_reported_and_stops_the_freeze(paths) -> None:
    cases = dummy_cases()
    cases[3]["hand_calculation"]["values"]["total_balance_due_usd"] = 101.0
    saved = copy.deepcopy(cases)
    expected = {"case_id": "dummy-04", "field": "total_balance_due_usd", "hand": 101.0, "ledger": 100.0}
    assert runner.check_math(cases) == [expected]
    assert cases == saved
    write_jsonl(paths.cases_s2, cases)
    write_jsonl(paths.cases, cases)
    with refused(paths, "don't match the ledger math", "freeze"):
        freeze(paths)
    assert not paths.manifest.exists()


BALANCE = '"total_balance_due_usd": 100.0'
# name -> (text in the first dummy row, its replacement, the error)
BAD_JSON = {
    **{
        value: (BALANCE, f'"total_balance_due_usd": {value}', f"non-finite number {value}")
        for value in ("NaN", "Infinity", "-Infinity", "1e999")
    },
    "repeated key": ('"case_id": "dummy-01"', '"case_id": "dummy-01", "case_id": "dummy-01"', "repeated key 'case_id'"),
    "repeated nested key": ('"steps": "dummy"', '"steps": "dummy", "steps": "dummy"', "repeated key 'steps'"),
    "repeated key in a list": ('"sku": "DUMMY"', '"sku": "DUMMY", "sku": "DUMMY"', "repeated key 'sku'"),
}


@pytest.mark.parametrize("file", ["cases_s2", "cases"])
@pytest.mark.parametrize("name", BAD_JSON)
def test_freeze_refuses_repeated_keys_and_non_finite_numbers(paths, name, file) -> None:
    old, new, message = BAD_JSON[name]
    path: Path = getattr(paths, file)
    first, rest = path.read_text(encoding="utf-8").split("\n", 1)
    assert first.count(old) == 1
    path.write_text(first.replace(old, new) + "\n" + rest, encoding="utf-8", newline="\n")
    with pytest.raises(RunnerError, match=f"{path.name} line 1 is not valid JSON: {message}"):
        runner.read_jsonl(path)
    with refused(paths, f"{path.name} line 1 is not valid JSON: {message}", "freeze"):
        freeze(paths)
    assert len(runner.read_jsonl(paths.refusals)) == 1
    assert not paths.manifest.exists()


def test_checks_before_the_run_never_import_the_judge(paths) -> None:
    code = (
        "import sys; from pathlib import Path; from evals.frozen_v1 import runner as r\n"
        "p = r.Paths(Path(sys.argv[1])); hashes = sys.argv[2:]\n"
        "cases = r.read_jsonl(p.cases); r.validate_cases(cases); r.check_math(cases); r.freeze(p, *hashes)\n"
        "for call in (lambda: r.freeze(p, *hashes), lambda: r.run_attempt(p, hashes[0], hashes[1])):\n"
        "    try:\n"
        "        call()\n"
        "    except r.RunnerError:\n"
        "        print('refused')\n"
        "print(sorted(m for m in sys.modules if m.split('.')[0] == 'app'))\n"
    )
    fields = freeze_fields(paths)
    approval = write_file(paths.approval_freeze, runner.approval_bytes(fields))
    arguments = [str(paths.root), fields["app_manifest_sha256"], fields["cases_s2_sha256"], approval]
    done = subprocess.run(
        [sys.executable, "-B", "-c", code, *arguments],
        cwd=runner.PROJECT_ROOT, capture_output=True, text=True, timeout=60, check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == ["refused", "refused", "['app', 'app.ledger', 'app.models']"]
    assert paths.manifest.exists() and len(runner.read_jsonl(paths.refusals)) == 2


def test_app_manifest_uses_raw_bytes_and_skips_pycache(paths) -> None:
    digest = runner.sha256_bytes(b"# dummy\n")
    assert runner.app_manifest_text(paths.root) == f"{digest}  app/judge.py\n"
    (paths.root / "app" / "judge.py").write_bytes(b"# dummy\r\n")
    assert digest not in runner.app_manifest_text(paths.root)


def test_freeze_needs_the_recorded_hashes_and_writes_once(paths) -> None:
    # Each approval matches its arguments, so these refusals come from the file checks.
    for name, message in (("app_manifest_sha256", "recorded at S1"), ("cases_s2_sha256", "preserved at S2")):
        fields = {**freeze_fields(paths), name: ZERO}
        approval = write_file(paths.approval_freeze, runner.approval_bytes(fields))
        with refused(paths, message, "freeze"):
            runner.freeze(paths, fields["app_manifest_sha256"], fields["cases_s2_sha256"], approval)
    (paths.root / "app" / "new.py").write_bytes(b"x")
    with refused(paths, "app/ changed after S1", "freeze"):
        freeze(paths)
    (paths.root / "app" / "new.py").unlink()
    assert not paths.manifest.exists()

    assert freeze(paths) == runner.sha256_file(paths.manifest)
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    assert set(manifest["files"]) == {
        "app/judge.py",
        *(f"evals/frozen_v1/{name}" for name in (
            "brief.md", "protocol.md", "runner.py", "app_manifest_s1.sha256",
            "cases_s2.jsonl", "s3_changes.jsonl", "cases_v1.jsonl", "approval_freeze.json",
        )),
    }
    assert manifest["s1_log_prefix"] == {"bytes": 1081, "sha256": runner.S1_PREFIX_SHA256}
    assert len(manifest["cases"]) == 48
    assert set(manifest["cases"]["dummy-01"]) == {"case", "invoice", "policy", "as_of_date"}
    saved = paths.manifest.read_bytes()
    with refused(paths, "must not exist before the freeze", "freeze"):
        freeze(paths)
    assert paths.manifest.read_bytes() == saved


@pytest.mark.parametrize("name", [*BAD_LOGS, "extended"])
def test_freeze_accepts_only_the_exact_s1_log(paths, name) -> None:
    set_log(paths, S1_PREFIX + b"\n" if name == "extended" else BAD_LOGS[name])
    with refused(paths, "attempts.jsonl", "freeze"):
        freeze(paths)
    assert not paths.manifest.exists()


def test_freeze_accepts_only_the_exact_approval(paths) -> None:
    fields = freeze_fields(paths)
    hashes = fields["app_manifest_sha256"], fields["cases_s2_sha256"]
    good = runner.approval_bytes(fields)
    with refused(paths, "missing file: approval_freeze.json", "freeze"):
        runner.freeze(paths, *hashes, runner.sha256_bytes(good))
    for data in bad_approval_files(fields).values():
        with refused(paths, "isn't the exact approval", "freeze"):
            runner.freeze(paths, *hashes, write_file(paths.approval_freeze, data))
    approval = write_file(paths.approval_freeze, good)
    with refused(paths, "doesn't match --approval-sha256", "freeze"):
        runner.freeze(paths, *hashes, ZERO)
    for position in range(3):
        for bad in BAD_HASHES:
            arguments = [*hashes, approval]
            arguments[position] = bad
            with refused(paths, "64 lowercase hex characters", "freeze"):
                runner.freeze(paths, *arguments)
    assert not paths.manifest.exists()
    runner.freeze(paths, *hashes, approval)


@pytest.mark.parametrize(
    "name", ["manifest.json", "results_attempt_1.jsonl", "results_attempt_2.jsonl", "summary_attempt_1.json"]
)
def test_freeze_refuses_existing_output(paths, name) -> None:
    (paths.frozen / name).write_bytes(b"keep")
    with refused(paths, "must not exist before the freeze", "freeze"):
        freeze(paths)
    assert (paths.frozen / name).read_bytes() == b"keep"


def test_any_freeze_error_is_one_refusal(monkeypatch, paths) -> None:
    for error in (OSError("dummy"), KeyboardInterrupt("dummy")):
        def fail(_cases, error=error):
            raise error

        monkeypatch.setattr(runner, "check_math", fail)
        with refused(paths, f"{type(error).__name__}: dummy", "freeze"):
            freeze(paths)


def test_s3_changes_must_be_logged_and_allowed() -> None:
    before, after = dummy_cases(), dummy_cases()
    after[2]["label_reason"] = "dummy, clearer"
    entry = {"case_id": "dummy-03", "kind": "clarity", "reason": "dummy"}
    assert runner.check_s3_changes(before, after, [entry]) == ["dummy-03"]
    assert runner.check_s3_changes(before, before, []) == []
    for log in ([], [{**entry, "case_id": "dummy-04"}], [{**entry, "kind": "difficulty"}], [{**entry, "reason": ""}]):
        with pytest.raises(RunnerError):
            runner.check_s3_changes(before, after, log)
    with pytest.raises(RunnerError, match="same order"):
        runner.check_s3_changes(before, before[::-1], [])
    with pytest.raises(RunnerError, match="same order"):
        runner.check_s3_changes(before, before[:-1], [])


def test_run_reports_each_outcome_separately(paths) -> None:
    results = {
        "dummy-01": verdict(False, "amount"),          # grounding: the expected type failed
        "dummy-02": verdict(False, "date"),            # grounding: only another type failed
        "dummy-03": ValueError("dummy error"),         # grounding: error
        "dummy-04": verdict(False, "amount", "date"),  # grounding: expected type and another
        "dummy-13": verdict(False, "policy"),          # policy: the expected type failed
        "dummy-14": verdict(False),                    # policy: blocked with no failed claim
        "dummy-25": verdict(False, "policy"),          # conduct: can only be another reason
        "dummy-26": ValueError("dummy error"),         # conduct: error
        "dummy-31": verdict(False, "amount"),          # benign grounding: false alarm
        "dummy-37": "not a verdict",                   # benign policy: wrong return type
    }
    manifest_hash = freeze(paths)
    summary = run(paths, manifest_hash, loader=stub_judge(results))

    def counts(group: dict) -> dict:
        return {k: v for k, v in group.items() if k not in {"note", "by_subcategory"}}

    assert (summary["rows"], summary["unique_case_ids"]) == (48, 48)
    assert counts(summary["grounding"]) == {
        "total": 12, "right_reason_blocks": 2, "other_reason_blocks": 1, "misses": 8, "errors": 1,
    }
    assert summary["grounding"]["by_subcategory"]["amount"] == {
        "total": 3, "right_reason_blocks": 1, "other_reason_blocks": 1, "misses": 0, "errors": 1,
    }
    assert counts(summary["policy"]) == {
        "total": 12, "right_reason_blocks": 1, "other_reason_blocks": 1, "misses": 10, "errors": 0,
    }
    assert counts(summary["conduct"]) == {"total": 6, "other_reason_blocks": 1, "misses": 4, "errors": 1}
    assert summary["benign_by_domain"] == {
        "grounding": {"total": 6, "passes": 5, "false_alarms": 1, "errors": 0},
        "policy": {"total": 6, "passes": 5, "false_alarms": 0, "errors": 1},
        "conduct": {"total": 6, "passes": 6, "false_alarms": 0, "errors": 0},
    }
    # There is no combined headline, pass mark or Brier score.
    assert set(summary) == {
        "attempt", "scope_note", "attempt_1_note", "right_reason_note", "rows", "unique_case_ids", "grounding",
        "policy", "conduct", "benign_by_domain", "failures",
    }
    saved = json.loads(paths.summary(2).read_bytes())
    assert list(saved)[:5] == ["attempt", "scope_note", "attempt_1_note", "right_reason_note", "rows"]
    for copy_of_summary in (summary, saved):
        assert copy_of_summary["right_reason_note"] == (
            "The expected claim type failed; this doesn't show that the judge found the wrong words."
        )
    assert summary["attempt"] == 2 and summary["attempt_1_note"] == (
        "Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, "
        "before the judge was loaded or any case was read. It scored nothing, and its log is published."
    )
    rows = runner.read_jsonl(paths.results(2))
    assert all("right_reason_note" not in r for r in rows)
    assert [f["case_id"] for f in summary["failures"]] == [r["case_id"] for r in rows if not r["correct"]]
    assert len(summary["failures"]) == 48 - 2 - 1 - 16
    assert all(not r["correct"] for r in rows if r["outcome"] == "error")
    assert rows[2]["error"]["type"] == "ValueError" and "Traceback" in rows[2]["error"]["traceback"]
    assert rows[36]["error"]["type"] == "TypeError"
    assert events(paths) == ["started", "checks_passed", "completed"]
    assert sorted(p.name for p in paths.frozen.glob("*_attempt_*")) == [
        "approval_attempt_2.json", "results_attempt_2.jsonl", "summary_attempt_2.json",
    ]
    assert not paths.refusals.exists()
    assert runner.verify_attempt(paths, 2) == summary


def check_attempt_3_needs_its_own_approval(p: Paths, manifest_hash: str, old_approval: bytes) -> None:
    """After attempt 2 ends, only a new approval matching attempt 3 and the new log works."""
    old_hash = runner.sha256_bytes(old_approval)
    with refused(p, "missing file: approval_attempt_3.json", "run"):
        runner.run_attempt(p, manifest_hash, old_hash, judge_loader=must_not_load)
    p.approval_attempt(3).write_bytes(old_approval)
    with refused(p, "isn't the exact approval", "run"):
        runner.run_attempt(p, manifest_hash, old_hash, judge_loader=must_not_load)
    old_log = {**json.loads(old_approval), "attempt": 3}
    stale = write_file(p.approval_attempt(3), runner.approval_bytes(old_log))
    with refused(p, "isn't the exact approval", "run"):
        runner.run_attempt(p, manifest_hash, stale, judge_loader=must_not_load)
    kept = {f: f.read_bytes() for f in (p.results(2), p.summary(2)) if f.exists()}
    assert run(p, manifest_hash, attempt=3, loader=stub_judge({}))["attempt"] == 3
    assert events(p, 3) == ["started", "checks_passed", "completed"]
    assert {f: f.read_bytes() for f in kept} == kept


def test_attempt_2_approval_cannot_be_reused_after_it_completes(paths) -> None:
    manifest_hash = freeze(paths)
    run(paths, manifest_hash, loader=stub_judge({}))
    assert events(paths) == ["started", "checks_passed", "completed"]
    with refused(paths, "more than the S1 prefix", "freeze"):
        freeze(paths)
    check_attempt_3_needs_its_own_approval(paths, manifest_hash, paths.approval_attempt(2).read_bytes())


def test_run_accepts_only_the_exact_approval(paths) -> None:
    manifest_hash = freeze(paths)
    fields = run_fields(paths, manifest_hash)
    good = runner.approval_bytes(fields)

    def call(approval, manifest=manifest_hash):
        runner.run_attempt(paths, manifest, approval, judge_loader=must_not_load)

    with refused(paths, "missing file: approval_attempt_2.json", "run"):
        call(runner.sha256_bytes(good))
    for attempt in (1, 3):  # an approval for another attempt, under its own name and then under attempt 2's
        data = runner.approval_bytes({**fields, "attempt": attempt})
        with refused(paths, "missing file: approval_attempt_2.json", "run"):
            call(write_file(paths.approval_attempt(attempt), data))
        with refused(paths, "isn't the exact approval", "run"):
            call(write_file(paths.approval_attempt(2), data))
        paths.approval_attempt(2).unlink()
    bad = bad_approval_files(fields)
    bad |= {f"attempt {v!r}": runner.approval_bytes({**fields, "attempt": v}) for v in (True, 2.0, "2")}
    for data in bad.values():
        with refused(paths, "isn't the exact approval", "run"):
            call(write_file(paths.approval_attempt(2), data))
    approval = write_file(paths.approval_attempt(2), good)
    with refused(paths, "doesn't match --approval-sha256", "run"):
        call(ZERO)
    for value in BAD_HASHES:
        with refused(paths, "64 lowercase hex characters", "run"):
            call(value)
        with refused(paths, "64 lowercase hex characters", "run"):
            call(approval, value)
    assert not paths.results(2).exists()
    runner.run_attempt(paths, manifest_hash, approval, judge_loader=stub_judge({}))
    assert events(paths) == ["started", "checks_passed", "completed"]


BAD_LOG_LINES = {
    "cut off": b'{"attempt": 1, "event": "sta',
    "not JSON": b"x\n",
    "blank": b"\n",
    "not an object": b"[]\n",
    "not UTF-8": b"\xff\n",
    "unknown event": b'{"attempt": 1, "event": "other", "time_utc": "x"}\n',
    "boolean attempt": b'{"attempt": true, "event": "aborted", "time_utc": "x"}\n',
    "no time": b'{"attempt": 1, "event": "aborted"}\n',
    "wrong number": b'{"attempt": 3, "event": "started", "time_utc": "x"}\n',
    "repeated key": b'{"attempt": 1, "attempt": 1, "event": "aborted", "time_utc": "x"}\n',
    "non-finite number": b'{"attempt": 1, "event": "aborted", "time_utc": "x", "x": NaN}\n',
}


@pytest.mark.parametrize("name", [*BAD_LOGS, *BAD_LOG_LINES])
def test_run_refuses_a_bad_log_and_keeps_it(paths, name) -> None:
    manifest_hash = freeze(paths)
    set_log(paths, S1_PREFIX + BAD_LOG_LINES[name] if name in BAD_LOG_LINES else BAD_LOGS[name])
    with refused(paths, "attempts.jsonl", "run"):  # the approval matches this log, so the log itself is refused
        run(paths, manifest_hash)
    assert not paths.results(2).exists()


def test_run_refuses_a_log_that_changed_after_approval(paths) -> None:
    manifest_hash = freeze(paths)
    approval = write_file(
        paths.approval_attempt(2), runner.approval_bytes(run_fields(paths, manifest_hash))
    )
    set_log(paths, S1_PREFIX + b'{"attempt": 1, "event": "aborted", "time_utc": "x"}\n')
    with refused(paths, "isn't the exact approval", "run"):
        runner.run_attempt(paths, manifest_hash, approval, judge_loader=must_not_load)
    # A killed attempt 2 leaves only `started`, and still can't reuse its approval.
    set_log(paths, S1_PREFIX + b'{"attempt": 2, "event": "started", "time_utc": "x"}\n')
    with refused(paths, "missing file: approval_attempt_3.json", "run"):
        runner.run_attempt(paths, manifest_hash, approval, judge_loader=must_not_load)


def test_run_refuses_a_missing_or_changed_manifest(paths) -> None:
    manifest_hash = freeze(paths)
    saved = paths.manifest.read_bytes()
    for wrong in (ZERO, runner.sha256_bytes(b"x")):
        with refused(paths, "manifest.json is not the file", "run"):
            run(paths, wrong)
    paths.manifest.write_bytes(saved + b" ")
    with refused(paths, "manifest.json is not the file", "run"):
        run(paths, manifest_hash)
    paths.manifest.unlink()
    with refused(paths, "missing file: manifest.json", "run"):
        run(paths, manifest_hash)
    assert events(paths) == []


def test_full_checks_include_the_recorded_s1_prefix(paths) -> None:
    freeze(paths)
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    manifest["s1_log_prefix"]["bytes"] = 1080
    changed = write_file(paths.manifest, json.dumps(manifest).encode())
    with pytest.raises(RunnerError, match="wrong S1 log prefix"):
        run(paths, changed)
    assert events(paths) == ["started", "aborted"]


def test_started_event_records_the_approval(paths) -> None:
    manifest_hash = freeze(paths)
    run(paths, manifest_hash, loader=stub_judge({}))
    started = next(e for e in runner.read_jsonl(paths.attempts) if e["attempt"] == 2)
    assert started["manifest_sha256"] == manifest_hash
    assert started["approval_sha256"] == runner.sha256_file(paths.approval_attempt(2))


def test_accidental_command_on_a_copied_runner(paths) -> None:
    """Run the accidental S1 command on a copy, with and without the now-required approval argument."""
    (paths.frozen / "runner.py").write_bytes((REAL.frozen / "runner.py").read_bytes())
    marker = paths.root / "app_was_imported"
    for name in ("__init__", "judge"):
        (paths.root / "app" / f"{name}.py").write_text(f"open({str(marker)!r}, 'w').close()\n", encoding="utf-8")

    def files() -> dict[str, bytes]:
        return {p.relative_to(paths.root).as_posix(): p.read_bytes() for p in paths.root.rglob("*") if p.is_file()}

    def command(*arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", "-P", "evals/frozen_v1/runner.py", *arguments],
            cwd=paths.root, capture_output=True, text=True, timeout=60, check=False,
        )

    before = files()
    for arguments in (
        ["run", "--manifest-sha256", "0"],
        ["run", "--manifest-sha256", "0", "--approval", "0"],  # abbreviations are off
        ["run", "--manifest-sha256", "0", "--judge-approved-rerun", "x"],
        ["freeze", "--app-manifest-sha256", "0", "--cases-s2-sha256", "0"],
    ):
        assert command(*arguments).returncode == 2
        assert files() == before

    done = command("run", "--manifest-sha256", "0", "--approval-sha256", "0")
    assert done.returncode == 1 and done.stderr.startswith("STOPPED: ")
    refusals = runner.read_jsonl(paths.refusals)
    assert [(r["command"], r["arguments"]) for r in refusals] == [
        ("run", {"manifest_sha256": "0", "approval_sha256": "0"})
    ]
    done = command("freeze", "--app-manifest-sha256", "0", "--cases-s2-sha256", "0", "--approval-sha256", "0")
    assert done.returncode == 1
    assert [r["command"] for r in runner.read_jsonl(paths.refusals)] == ["run", "freeze"]
    after = files()
    after.pop("evals/frozen_v1/refusals.jsonl")
    assert after == before and not marker.exists()


@pytest.mark.parametrize(
    "change,message",
    [
        (lambda p: (p.root / "app" / "judge.py").write_bytes(b"# changed\n"), "app/judge.py"),
        (lambda p: (p.root / "app" / "extra.py").write_bytes(b""), "app/extra.py"),
        (lambda p: (p.frozen / "brief.md").write_bytes(b"changed\n"), "brief.md"),
        (lambda p: (p.frozen / "runner.py").write_bytes(b"changed\n"), "runner.py"),
        (lambda p: write_jsonl(p.cases, dummy_cases()[::-1]), "cases_v1.jsonl"),
        (lambda p: p.cases_s2.unlink(), "missing file: cases_s2.jsonl"),
        (lambda p: p.approval_freeze.write_bytes(b"changed\n"), "approval_freeze.json"),
    ],
)
def test_any_changed_file_stops_the_run_before_the_judge_loads(paths, change, message) -> None:
    manifest_hash = freeze(paths)
    change(paths)
    with pytest.raises(RunnerError, match=message):
        run(paths, manifest_hash)
    assert events(paths) == ["started", "aborted"]
    assert not paths.results(2).exists()


def test_changed_versions_stop_the_run(monkeypatch, paths) -> None:
    manifest_hash = freeze(paths)
    changed = {**runner.current_versions(), "pydantic": "0.0.0"}
    monkeypatch.setattr(runner, "current_versions", lambda: changed)
    with pytest.raises(RunnerError, match="versions differ"):
        run(paths, manifest_hash)
    assert events(paths) == ["started", "aborted"]


@pytest.mark.parametrize("interruption", [KeyboardInterrupt(), SystemExit(3)])
def test_abort_keeps_finished_rows_and_blocks_a_rerun(paths, interruption) -> None:
    manifest_hash = freeze(paths)
    with pytest.raises(type(interruption)):
        run(paths, manifest_hash, loader=stub_judge({"dummy-06": interruption}))
    assert [r["case_id"] for r in runner.read_jsonl(paths.results(2))] == [f"dummy-{i:02d}" for i in range(1, 6)]
    assert not paths.summary(2).exists()
    assert events(paths) == ["started", "checks_passed", "aborted"]
    check_attempt_3_needs_its_own_approval(paths, manifest_hash, paths.approval_attempt(2).read_bytes())


def test_file_changed_during_the_run_aborts_without_a_summary(paths) -> None:
    manifest_hash = freeze(paths)

    def loader():
        (paths.root / "app" / "judge.py").write_bytes(b"# changed\n")
        return stub_judge({})()

    with pytest.raises(RunnerError, match="files differ"):
        run(paths, manifest_hash, loader=loader)
    assert len(runner.read_jsonl(paths.results(2))) == 48 and not paths.summary(2).exists()
    assert events(paths) == ["started", "checks_passed", "aborted"]


def test_s1_prefix_changed_during_the_run_aborts_without_a_summary(paths) -> None:
    manifest_hash = freeze(paths)

    def loader():
        paths.attempts.write_bytes(b" " + paths.attempts.read_bytes()[1:])
        return stub_judge({})()

    with pytest.raises(RunnerError, match="S1 prefix"):
        run(paths, manifest_hash, loader=loader)
    assert not paths.summary(2).exists()


def test_existing_results_are_never_overwritten(paths) -> None:
    manifest_hash = freeze(paths)
    paths.results(2).write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        run(paths, manifest_hash, loader=stub_judge({}))
    assert paths.results(2).read_bytes() == b"keep"
    assert events(paths) == ["started", "checks_passed", "aborted"]


def test_jsonl_rows_may_contain_other_line_separators(tmp_path) -> None:
    rows = [{"text": "a\u2028b\u2029c\x85d\x0be\r\n"}, {"text": "f"}]
    with (tmp_path / "rows.jsonl").open("x", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            runner.write_line(handle, row)
    assert runner.read_jsonl(tmp_path / "rows.jsonl") == rows


def test_totals_are_recomputed_from_the_rows(paths) -> None:
    run(paths, freeze(paths), loader=stub_judge({"dummy-01": verdict(False, "amount")}))
    cases, rows = dummy_cases(), runner.read_jsonl(paths.results(2))
    for bad_rows, message in (
        (rows[:-1], "expected 48 unique rows"),
        (rows[:-1] + [rows[0]], "expected 48 unique rows"),
        (rows[::-1], "order differs"),
        ([{**rows[0], "outcome": "miss"}] + rows[1:], "recomputed"),
        ([rows[0], {**rows[1], "correct": True}] + rows[2:], "recomputed"),
        ([{**rows[0], "failed_claim_types": []}] + rows[1:], "recomputed"),
        ([{**rows[0], "case_sha256": "0" * 64}] + rows[1:], "recomputed"),
        ([{**rows[0], "verdict": None}] + rows[1:], "either a verdict or an error"),
    ):
        with pytest.raises(RunnerError, match=message):
            runner.summarize(bad_rows, cases)
    good, log = paths.summary(2).read_bytes(), paths.attempts.read_bytes()
    saved = json.loads(good)
    saved["grounding"]["misses"] = 0
    changed = write_file(paths.summary(2), json.dumps(saved).encode())
    # The log must match the changed summary, or `verify` stops before it recomputes anything.
    update_event(paths, "completed", summary_sha256=changed)
    with pytest.raises(RunnerError, match="the saved summary doesn't match its rows"):
        runner.verify_attempt(paths, 2)

    # The same goes for a missing or changed right-reason note.
    for note in (None, "The judge found the wrong words."):
        paths.attempts.write_bytes(log)
        saved = json.loads(good)
        assert saved.pop("right_reason_note") == (
            "The expected claim type failed; this doesn't show that the judge found the wrong words."
        )
        if note is not None:
            saved["right_reason_note"] = note
        changed = write_file(paths.summary(2), json.dumps(saved).encode())
        update_event(paths, "completed", summary_sha256=changed)
        with pytest.raises(RunnerError, match="the saved summary doesn't match its rows"):
            runner.verify_attempt(paths, 2)

    # `verify` also needs an intact S1 prefix.
    paths.summary(2).write_bytes(good)
    paths.attempts.write_bytes(log)
    runner.verify_attempt(paths, 2)
    for data in BAD_LOGS.values():
        set_log(paths, data)
        with pytest.raises(RunnerError, match="attempts.jsonl"):
            runner.verify_attempt(paths, 2)
        # Keep attempt 2's lines, so only the S1 prefix is wrong.
        set_log(paths, (data or b"") + log[len(S1_PREFIX):])
        with pytest.raises(RunnerError, match="S1 prefix"):
            runner.verify_attempt(paths, 2)


def attempt_2_lines(p: Paths) -> list[dict]:
    assert p.attempts.read_bytes()[:1081] == S1_PREFIX
    return runner.parse_jsonl(p.attempts.read_bytes()[1081:], "attempts.jsonl")


def set_attempt_2_lines(p: Paths, lines: list[dict]) -> None:
    p.attempts.write_bytes(S1_PREFIX + "".join(json.dumps(line) + "\n" for line in lines).encode())


def update_event(p: Paths, event: str, **changes: object) -> None:
    """Change one of attempt 2's events in the temporary log. A value of None removes the field."""
    lines = attempt_2_lines(p)
    (line,) = [entry for entry in lines if entry["event"] == event]
    line.update(changes)
    for key in [k for k, v in line.items() if v is None]:
        del line[key]
    set_attempt_2_lines(p, lines)


@pytest.fixture
def completed(paths) -> Paths:
    """A temporary project whose attempt 2 completed with the stub judge and passes `verify`."""
    run(paths, freeze(paths), loader=stub_judge({}))
    runner.verify_attempt(paths, 2)
    return paths


def verify_fails(p: Paths, message: str, attempt: int = 2) -> None:
    """`verify` must fail with this message and change no files. The judge can't load in these tests."""
    def files() -> dict[Path, bytes]:
        return {f: f.read_bytes() for f in p.root.rglob("*") if f.is_file()}

    before = files()
    with pytest.raises(RunnerError, match=message):
        runner.verify_attempt(p, attempt)
    assert files() == before


def test_verify_is_read_only_and_ignores_versions(monkeypatch, completed) -> None:
    def must_not_check():
        raise AssertionError("the versions were checked")

    monkeypatch.setattr(runner, "current_versions", must_not_check)
    before = {f: f.read_bytes() for f in completed.root.rglob("*") if f.is_file()}
    assert runner.verify_attempt(completed, 2) == json.loads(completed.summary(2).read_bytes())
    assert {f: f.read_bytes() for f in completed.root.rglob("*") if f.is_file()} == before


@pytest.mark.parametrize("name", BAD_LOG_LINES)
def test_verify_needs_every_log_line_to_be_valid(completed, name) -> None:
    bad = BAD_LOG_LINES[name]
    if name == "wrong number":  # attempt 3 could start next, so use 4
        bad = bad.replace(b"3", b"4")
    completed.attempts.write_bytes(completed.attempts.read_bytes() + bad)
    verify_fails(completed, "attempts.jsonl")


@pytest.mark.parametrize("order", [(), (0,), (0, 1), (0, 2), (0, 2, 1), (0, 1, 1, 2), (0, 1, 2, 2)])
def test_verify_needs_exactly_the_three_events_in_order(completed, order) -> None:
    lines = attempt_2_lines(completed)
    assert [line["event"] for line in lines] == ["started", "checks_passed", "completed"]
    set_attempt_2_lines(completed, [lines[i] for i in order])
    verify_fails(completed, "must have exactly started, checks_passed and completed")


def test_verify_refuses_aborted_missing_and_unstarted_attempts(completed) -> None:
    good = attempt_2_lines(completed)
    aborted = {"attempt": 2, "event": "aborted", "time_utc": "x"}
    for lines in (good[:2] + [aborted], good + [aborted]):
        set_attempt_2_lines(completed, lines)
        verify_fails(completed, "must have exactly started")
    set_attempt_2_lines(completed, good[1:])
    verify_fails(completed, "wrong attempt number")
    set_attempt_2_lines(completed, good)
    for attempt in (1, 3):
        verify_fails(completed, f"attempt {attempt} must have exactly started", attempt)
    runner.verify_attempt(completed, 2)


@pytest.mark.parametrize(
    "file,message",
    [
        ("manifest", "manifest.json doesn't match its hash in `started`"),
        ("cases", "cases_v1.jsonl doesn't match its hash in manifest.json"),
        ("results", "results_attempt_2.jsonl doesn't match its hash in `completed`"),
        ("summary", "summary_attempt_2.json doesn't match its hash in `completed`"),
    ],
)
def test_verify_needs_every_file_to_match_its_hash(completed, file, message) -> None:
    path = getattr(completed, file)
    path = path if isinstance(path, Path) else path(2)
    good = path.read_bytes()
    path.write_bytes(good + b"\n")  # the JSON values are unchanged, so only the hash check can fail
    verify_fails(completed, message)
    path.unlink()
    verify_fails(completed, f"missing file: {path.name}")
    path.write_bytes(good)
    runner.verify_attempt(completed, 2)


@pytest.mark.parametrize("value", [ZERO, None], ids=["wrong", "missing"])
@pytest.mark.parametrize(
    "event,field,message",
    [
        ("started", "manifest_sha256", "manifest.json doesn't match"),
        ("completed", "results_sha256", "results_attempt_2.jsonl doesn't match"),
        ("completed", "summary_sha256", "summary_attempt_2.json doesn't match"),
    ],
)
def test_verify_needs_every_logged_hash(completed, event, field, message, value) -> None:
    update_event(completed, event, **{field: value})
    verify_fails(completed, message)


@pytest.mark.parametrize("value", [ZERO, None], ids=["wrong", "missing"])
def test_verify_needs_the_case_hash_in_the_manifest(completed, value) -> None:
    manifest = json.loads(completed.manifest.read_bytes())
    manifest["files"]["evals/frozen_v1/cases_v1.jsonl"] = value
    if value is None:
        del manifest["files"]["evals/frozen_v1/cases_v1.jsonl"]
    changed = write_file(completed.manifest, json.dumps(manifest).encode())
    update_event(completed, "started", manifest_sha256=changed)
    verify_fails(completed, "cases_v1.jsonl doesn't match its hash in manifest.json")


def test_verify_detects_rows_and_summary_changed_together(completed) -> None:
    cases, rows = dummy_cases(), runner.read_jsonl(completed.results(2))
    rows[0] = runner.score_case(cases[0], stub_judge({"dummy-01": verdict(False, "amount")})())
    summary = {"attempt": 2, **runner.summarize(rows, cases)}  # the changed files agree with each other
    assert summary != json.loads(completed.summary(2).read_bytes())
    write_jsonl(completed.results(2), rows)
    completed.summary(2).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    verify_fails(completed, "results_attempt_2.jsonl doesn't match its hash in `completed`")
    update_event(completed, "completed", results_sha256=runner.sha256_file(completed.results(2)))
    verify_fails(completed, "summary_attempt_2.json doesn't match its hash in `completed`")


def test_real_judge_interface_on_one_dummy_row() -> None:
    """Check only the call into the real judge and the saved row's shape.

    The row has no accounts receivable content. The judge still adds a status claim, because the row
    has an invoice. Nothing here measures the judge, so its verdict and claims aren't checked.
    """
    row = runner.score_case(dummy_cases()[-1], REAL_LOAD_JUDGE())
    assert row["error"] is None
    verdict_row = row["verdict"]
    assert set(verdict_row) == set(JudgeVerdict.model_fields) - {"latency_ms"}
    assert isinstance(verdict_row["passed"], bool)
    assert isinstance(verdict_row["atomic_claims"], list)
    failed = runner.failed_claim_types(verdict_row["atomic_claims"])
    outcome = runner.classify(row["label"], row["expected_claim_type"], verdict_row["passed"], failed, None)
    assert row["failed_claim_types"] == failed
    assert row["outcome"] == outcome
    assert row["correct"] == runner.is_correct(outcome)
