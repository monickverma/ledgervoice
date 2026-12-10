"""Check file integrity and syntax, then print every project file's SHA-256. Runs no project code.

    python -I -B records/check_files.py

It exits with code 1 if any check fails. `records/s1/` (saved output) and cache folders are left out
of the file list.
"""

import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOP = Path("C:/Users/KIIT/internships/agent-loop/peakflo")
EXPECTED = {
    "evals/baseline_v1/README.md": "00fcb1968b20a69252731c0193529d2f65b3668908477ea8d047fe5b4dba8330",
    "evals/baseline_v1/benchmarks_before.json": "c4f6522f01e82445857e76e809889a84a42d21cea115bfa41398334e7ea3a64e",
    "evals/baseline_v1/capture_rows.py": "7e132d000ac1aa84a1d421a0a31a83172bb86881b34e75aa6f3b6effa2cab5e4",
    "evals/baseline_v1/dev34_rows.jsonl": "16992dc81d9314f10cf5dd0b3dd4ba04df3a8c98ced2fd1cabf42d73c0d2722f",
    "evals/baseline_v1/project_manifest_before.sha256": "463727fcad01dce12e5d1052f8b906c4f414f3990f228fb8df4b38414a446d5f",
    "evals/baseline_v1/pytest_before.txt": "7eea727f61c0c83f9a84d01575e4e60227739093ea311577864e2e48375b75a3",
    "evals/baseline_v1/simulation_rows.jsonl": "e018298e199a53725c044560eb28b74da5206ee40b20b21086f8fa47bca46bfe",
    "evals/baseline_v1/summary.json": "08c424a873aa721e7426fef6974a963afbbe00eabe252605697a78e6ab2d492d",
    "evals/baseline_v1/template400_rows.jsonl": "acc28f1c577ddc12bfd6d0509649ef3baafddd7483de94838292000c1a15fc71",
    "data/ar_judge_dataset.jsonl": "1cd0169a6c0d8ff2b6080b3d31daf8090f94a72e847b39874f85575e55538e5f",
    "data/ar_ledger.db": "59844ddfbffb09b0571fc5c3aa44fd29e56be8841a83be17ceb9970bd7be584e",
}
S1_PREFIX = "c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d"
PLAN_BODY = "48f99231b04992e54670de672737b5136c4e4638795f37efa15ab5989df5cbd4"
REVIEW = "e40c043e94b952847e29cf68598301dd432bb64eeeafaf9f1e4daabce23f83d1"
# (name, first byte, end byte, SHA-256). Records added after these bytes don't change the result.
VERDICT_BYTES = [
    ("verdict up to the S1 review", 0, 29012, "b6ad81e93be4430afaf4b6ceeb70ad765eb9b557a569925188c81f5cd3817603"),
    ("S1 review", 29012, 51909, "8be4685e869ba9936cd28511439000e4404c3dd7753d0f36c27413052110649a"),
    ("verdict up to the F6 clarification", 0, 51909, "9a03b2ed8d6b35f9617adba85467cc76c888b93f99486d9ebb833f3bbc1cd2a2"),
    ("F6 clarification", 51909, 57500, "dd76d35d1fae14f95ec03824b9715d90eb0aa55696b7a69ad9a1aed3d44c6b93"),
    ("verdict including the F6 clarification", 0, 57500, "f23c3c88ba6c8a304e4ef930a8aeeb3a493af428be6ecc13cefa580ee51c6761"),
    ("verdict including S1 review 2", 0, 76956, "36a81e38e0911304af6c64298ff14fed8696cbfa7e308f59a67f5397fe89851e"),
    ("verdict including the S2 review", 0, 93028, "634da661e7b57e090f0bbd2ccd857c2e9d1402df68d65b6b042ea449f90ae9cf"),
    ("verdict including the S4 step 1 clarification", 0, 110692, "66eb0e0a670e89a035dd67262c99eb694f46d6b500ce6c3b327c4a64120b8535"),
    ("verdict including the S4 review", 0, 130776, "9df15d747f2fa733ad3b6cc1167584c3cb98716263f40f6f306013f1dfb030d3"),
]
# Locked at S1 approval ("S1 review 2", section 4).
LOCKED = {
    "evals/frozen_v1/app_manifest_s1.sha256": "97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5",
    "evals/frozen_v1/brief.md": "3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d",
    "evals/frozen_v1/protocol.md": "822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d",
    "evals/frozen_v1/runner.py": "c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c",
}
# Fixed at S2 approval and the S3 freeze ("S2 review", sections 3 and 4).
S3_FILES = {
    "evals/frozen_v1/cases_s2.jsonl": "9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7",
    "evals/frozen_v1/cases_v1.jsonl": "4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0",
    "evals/frozen_v1/s3_changes.jsonl": "3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636",
    "evals/frozen_v1/approval_freeze.json": "8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a",
}
# Recorded at S3 approval and published for attempt 2 ("S3 review", sections 2 and 3).
S4_FILES = {
    "evals/frozen_v1/manifest.json": "6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953",
    "evals/frozen_v1/approval_attempt_2.json": "cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802",
}
# Recorded at S4 approval ("S4 review", sections 1 and 6).
S5_FILES = {
    "evals/frozen_v1/attempts.jsonl": "95ff67f578429b70eb6e0494f600d1a9f3a93a17165406ad026e563addfd184c",
    "evals/frozen_v1/results_attempt_2.jsonl": "a5f9f8960a8e84d89f78a7a3af7fad82043232d0a7a1ab27e6ff8a4511b30465",
    "evals/frozen_v1/summary_attempt_2.json": "12159eb14a90f97ae4ab4903eb8b7bb686fef7cd34f745b6082015fd878e9a31",
    "records/s4/S4_REPORT.md": "58161f405f248a208434f1ceeb4ab54804802f26c1d5f0de8982489f72233cf8",
}
RULING = "76e2379a8e8d756f670440c968e0a39897fde09adff0c7d68a5ba3d3b464675c"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    failed = []

    def check(name: str, ok: bool) -> None:
        print("OK  " if ok else "FAIL", name)
        if not ok:
            failed.append(name)

    for name, expected in EXPECTED.items():
        check(name, sha((ROOT / name).read_bytes()) == expected)
    extra = {p.relative_to(ROOT).as_posix() for p in (ROOT / "evals/baseline_v1").rglob("*") if p.is_file()} - set(EXPECTED)
    check("no extra files in evals/baseline_v1", not extra)

    log = (ROOT / "evals/frozen_v1/attempts.jsonl").read_bytes()
    check(f"attempts.jsonl: first 1081 bytes match the S1 prefix (length now {len(log)})", sha(log[:1081]) == S1_PREFIX)
    after = log[1081:].decode("utf-8").splitlines()
    events = [json.loads(line) for line in after]
    check(
        f"attempts.jsonl: after the S1 prefix, exactly the attempt-2 events started, checks_passed, completed: "
        f"{[(e.get('attempt'), e.get('event')) for e in events]}",
        log[1081:].endswith(b"\n")
        and [(e.get("attempt"), e.get("event")) for e in events]
        == [(2, "started"), (2, "checks_passed"), (2, "completed")],
    )
    completed = events[-1] if events else {}
    for name, key in (("results_attempt_2.jsonl", "results_sha256"), ("summary_attempt_2.json", "summary_sha256")):
        target = ROOT / "evals/frozen_v1" / name
        check(
            f"{name} matches {key} in completed",
            target.is_file() and key in completed and sha(target.read_bytes()) == completed[key],
        )
    present = sorted(p.name for p in (ROOT / "evals/frozen_v1").iterdir() if p.name != "__pycache__")
    check(
        f"evals/frozen_v1 has only the S3 files plus attempt 2's approval, results and summary, with no refusal file: {present}",
        present == [
            "app_manifest_s1.sha256", "approval_attempt_2.json", "approval_freeze.json", "attempts.jsonl", "brief.md",
            "cases_s2.jsonl", "cases_v1.jsonl", "manifest.json", "protocol.md", "results_attempt_2.jsonl", "runner.py",
            "s3_changes.jsonl", "summary_attempt_2.json",
        ],
    )
    # Exact hashes of the locked files.
    for name, expected in LOCKED.items():
        check(f"locked file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
    for name, expected in S3_FILES.items():
        check(f"S3 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
    for name, expected in S4_FILES.items():
        check(f"S4 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
    for name, expected in S5_FILES.items():
        check(f"S5 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)

    plan = (LOOP / "architect_plan.md").read_bytes()
    verdict = (LOOP / "judge_verdict.md").read_bytes()
    check("approved plan body", sha(plan[: plan.index(b"## Status\n")]) == PLAN_BODY)
    review = verdict[verdict.index(b"## Upgrade review\n") : verdict.index(b"## Plan v2 decision\n")]
    check("binding review", sha(review) == REVIEW)
    ruling = verdict[verdict.index(b"\n## S1 blocker ruling") : 29012]
    check("S1 blocker ruling", sha(ruling) == RULING)
    for name, start, end, expected in VERDICT_BYTES:
        check(f"{name} (bytes {start} to {end})", sha(verdict[start:end]) == expected)
    print(f"INFO bytes in the verdict after the S4 review: {len(verdict) - 130776}")

    files = [
        p for p in sorted(ROOT.rglob("*"))
        if p.is_file()
        and not re.search(r"__pycache__|\.pytest_cache|\.venv|node_modules", p.relative_to(ROOT).as_posix())
        and not p.relative_to(ROOT).as_posix().startswith("records/s1/")
    ]
    for path in files:
        if path.suffix == ".py":
            try:
                ast.parse(path.read_bytes())
            except SyntaxError as exc:
                check(f"Python syntax: {path.relative_to(ROOT).as_posix()}: {exc}", False)
    check("Python syntax of every .py file", not any(name.startswith("Python syntax:") for name in failed))

    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "ui.js"
        script.write_text(html[html.index("<script>") + 8 : html.rindex("</script>")], encoding="utf-8")
        node = subprocess.run(["node", "--check", str(script)], check=False)
    check(f"UI script syntax (node --check exit code {node.returncode})", node.returncode == 0)
    missing = set(re.findall(r'getElementById\("([^"]+)"\)', html)) - set(re.findall(r'id="([^"]+)"', html))
    check(f"every element ID used by the UI script exists {sorted(missing)}", not missing)

    print("\nSHA-256 of every project file")
    for path in files:
        print(f"{sha(path.read_bytes())}  {path.relative_to(ROOT).as_posix()}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
