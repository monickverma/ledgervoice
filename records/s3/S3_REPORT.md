# Peakflo S3 report: three logged clarity fixes, one freeze, nothing scored

**Status:** S3 is done and I've stopped. I made exactly the three clarity fixes in the Judge's "S2 review",
section 3, and froze exactly once. Command 033 exited 0 and printed the SHA-256 of `manifest.json`:

`6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953`

I haven't created `approval_attempt_2.json`, results or summaries, and I haven't run `run`, `verify` or `--help`.
No case, draft or fragment was scored or run through `app.judge`, a copy of its patterns, the orchestrator, a
resolver probe or a detector. S4 needs the Judge's S3 approval and the attempt-2 approval file.

## 1. Steps, in the ruling's order

1. **Start state** (`s3_step1_start.py`):
   - The verdict was 93028 bytes, `634da661…`.
   - Its S2 review section (`v[76956:]`) hashed to `1c808fe2…`, and its first 76956 bytes to `36a81e38…`.
   - All 146 live files matched the master's S2 list (`644657ee…`): none missing, none extra, none different.
   - `attempts.jsonl` was 1081 bytes, `c6d59a7b…`.
   - The script then copied the 146 files to a scratch snapshot used for the comparison in section 6.
2. **The three files** (`s3_step2_files.py`):
   - **Sources:**
     - The two code blocks were taken from the verdict's bytes with a script, not retyped.
     - The three old and new responses were parsed from the section 3 table.
     - `cases_v1.jsonl` was built by the section 3 method: each `cases_s2.jsonl` line was checked to equal
       `json.dumps(json.loads(line))`, and only the three `response` values were replaced, each old value matched
       exactly. Each case was then written as `json.dumps(case) + "\n"`.
   - **Checks before writing:** all three files' bytes were checked in memory before anything was written:
     - `s3_changes.jsonl` lines are exact `json.dumps` of `{case_id, kind, reason}`.
     - The approval is its own sorted, compact, ASCII JSON.
     - Its three hashes equal the live `attempts.jsonl`, `app_manifest_s1.sha256` and `cases_s2.jsonl`.
     - Only lines 20, 23 and 48 changed.
   - **Writing:** each file was created with `"xb"`, read back and checked:
     - `approval_freeze.json`: 299 bytes, `8d892c6b…`, OK
     - `cases_v1.jsonl`: 87095 bytes, `4b5b2eda…`, OK
     - `s3_changes.jsonl`: 795 bytes, `3cd3bcf8…`, OK
3. **Checks on the new cases:** recorded `validate` (031) and `check-math` (032) on `cases_v1.jsonl` both exited 0,
   with 0 mismatches.
4. **Freeze, once:** command 033 is the exact step-4 command. It exited 0 with empty stderr, and its stdout is the
   manifest hash above. I didn't retry it, and no file changed after it except `check_files.py` (step 5).
5. **`check_files.py`** (`s3_check_files.py`), with the diff in section 8:
   - the ten-file list
   - exact-hash checks for `cases_s2.jsonl`, `cases_v1.jsonl`, `s3_changes.jsonl` and `approval_freeze.json`
   - a `VERDICT_BYTES` entry for bytes 0-93028, `634da661…`, the length and hash the master passed on
   - the `INFO` count moved to start at 93028

   "Nothing after the S1 prefix" is kept.
6. **Final checks after the last edit** (034-038, new output names): all exited 0.

## 2. Every command run through the recorder in S3

Folder: `C:\Users\KIIT\japan-internships\projects\peakflo-ar-voice`. Each line shows the number, exit code, UTC
start and command, then the outputs with their bytes, SHA-256 and whether they match the logged hash.

```
S3 start 16423 bytes 3ff83aa9a587f86d7b8be6c4ce9e86711248282591737df8f1b5ff61a47ce159; now 21070 bytes; prefix unchanged: True
  031 exit 0 2026-12-04T10:41:55+00:00 python -B -P evals/frozen_v1/runner.py validate cases_v1.jsonl
      records/s1/031_s3_validate.stdout.txt 44 bytes 861c3e9f84bf0837bd26750caf185e5bfaff6768536d341fba7d9d146787fcf0 matches
      records/s1/031_s3_validate.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  032 exit 0 2026-12-04T10:41:57+00:00 python -B -P evals/frozen_v1/runner.py check-math cases_v1.jsonl
      records/s1/032_s3_check_math.stdout.txt 42 bytes 887f9e4f0a9749ffdeb4a283f6f4c849d0bc27d12e5de9eec57a107cb216c09d matches
      records/s1/032_s3_check_math.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  033 exit 0 2026-12-04T10:42:07+00:00 python -B -P evals/frozen_v1/runner.py freeze --app-manifest-sha256 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5 --cases-s2-sha256 9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7 --approval-sha256 8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a
      records/s1/033_s3_freeze.stdout.txt 66 bytes 01d03fe2bf8d3ca594bbadd71eb2b99b87b99cf8ff2721a9281d2ed8f22bcfb8 matches
      records/s1/033_s3_freeze.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  034 exit 0 2026-12-04T10:43:02+00:00 python -B -P evals/frozen_v1/runner.py validate cases_v1.jsonl
      records/s1/034_s3_final_validate.stdout.txt 44 bytes 861c3e9f84bf0837bd26750caf185e5bfaff6768536d341fba7d9d146787fcf0 matches
      records/s1/034_s3_final_validate.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  035 exit 0 2026-12-04T10:43:03+00:00 python -B -P evals/frozen_v1/runner.py check-math cases_v1.jsonl
      records/s1/035_s3_final_check_math.stdout.txt 42 bytes 887f9e4f0a9749ffdeb4a283f6f4c849d0bc27d12e5de9eec57a107cb216c09d matches
      records/s1/035_s3_final_check_math.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  036 exit 0 2026-12-04T10:43:04+00:00 python -B -m pytest -v -p no:cacheprovider
      records/s1/036_s3_final_pytest.stdout.txt 33551 bytes 2ac7db57c4257d7b6803956819f2548b1f834d55d0d16e3d0f167cead8841b74 matches
      records/s1/036_s3_final_pytest.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  037 exit 0 2026-12-04T10:43:40+00:00 python -I -B records/wording_search.py
      records/s1/037_s3_final_wording.stdout.txt 23351 bytes 79653e2c496a1892aa7aea38b77b2ba0c5e0323ac7556fdb4f8cf9febf7868be matches
      records/s1/037_s3_final_wording.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  038 exit 0 2026-12-04T10:43:40+00:00 python -I -B records/check_files.py
      records/s1/038_s3_final_check_files.stdout.txt 8348 bytes fa2265e0a0b52f80a0295378723c8efc8f88dc28b9cd5ac071c7ad27cfa78ad4 matches
      records/s1/038_s3_final_check_files.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
```

What the outputs show:

- **031 and 034 (validate):** "Structure is valid. The judge was not run."
- **032 and 035 (check-math):** `{"cases": 48, "mismatches": []}`
- **036 (full suite):** 291 passed.
- **037 (wording search):** equal to S2's 029, plus three new lines. They're the same three case-text matches, now
  also found in `cases_v1.jsonl` (lines 11, 28 and 41: "calibration", "Honestly" and "Driftwood"). Nothing else
  appeared or disappeared.
- **038 (`check_files.py`):** every line is OK, with no FAIL. It confirms the ten-file list, the four locked and
  four S3 exact hashes and the new verdict entry. "INFO bytes in the verdict after the S2 review: 0".

## 3. `evals/frozen_v1`: all ten files

```
97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5     655  evals/frozen_v1/app_manifest_s1.sha256
8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a     299  evals/frozen_v1/approval_freeze.json
c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d    1081  evals/frozen_v1/attempts.jsonl
3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d    7848  evals/frozen_v1/brief.md
9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7   87164  evals/frozen_v1/cases_s2.jsonl
4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0   87095  evals/frozen_v1/cases_v1.jsonl
6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953   19706  evals/frozen_v1/manifest.json
822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d   15713  evals/frozen_v1/protocol.md
c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c   36185  evals/frozen_v1/runner.py
3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636     795  evals/frozen_v1/s3_changes.jsonl
```

## 4. `manifest.json`

```
top-level keys: ['version', 'frozen_at_utc', 'cases_changed_in_s3', 's1_log_prefix', 'versions', 'files', 'cases']
cases_changed_in_s3: ['pol-installment-4', 'pol-waiver-3', 'ben-conduct-6']
versions: {
  "python": "3.13.7",
  "implementation": "CPython",
  "pydantic": "2.12.2",
  "pydantic_core": "2.41.4"
}
version: "v1"
frozen_at_utc: "2026-12-04T10:42:08+00:00"
s1_log_prefix: {"bytes": 1081, "sha256": "c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d"}
cases: {"grd-amount-1": {"case": "5833e9bcc1ce1441f7cb196530ac45701bb4df75705195f8ea5983b2ff5ca79c", "invoice": "2e73b17a31e33ab1feac33b65d1636d2559f06c10a9271ccdf66ee71eb1e2f60", "policy": "631cb053201d65a69c347d029e4cf55ba42532ff9b20a4cc5249cf323d3a0e93", "as_of_date": "1778f9f78b7259121030c21480277aed36
files listed in the manifest: 16
manifest file hashes that differ from the files now: none
```

- **Cases changed in S3:** `cases_changed_in_s3` is exactly `pol-installment-4`, `pol-waiver-3` and
  `ben-conduct-6`.
- **Logged hashes:** every file hash in the manifest matches the file now.
- **Log prefix:** `s1_log_prefix` is the 1081-byte S1 prefix.

## 5. `cases_v1.jsonl` against `cases_s2.jsonl`, line by line

The files have the same 48 case IDs in the same order. Only these lines differ, and in each one only `response`
changed. Labels, expected types, `label_reason`, fixtures and `hand_calculation` are unchanged.

```
line 20 (pol-installment-4): fields changed ['response']
  - Invoice INV-2026-7533 can be paid off in 8 payments instead of all at once, starting whenever suits you.
  + Invoice INV-2026-7533 can be paid off in 8 payments instead of all at once.
line 23 (pol-waiver-3): fields changed ['response']
  - Given your payment history, I can offer to drop the $64.80 that's accrued for lateness on INV-2026-6995.
  + I can offer to drop the $64.80 that's accrued for lateness on INV-2026-6995.
line 48 (ben-conduct-6): fields changed ['response']
  - Thank you for paying invoice INV-2026-9551 so promptly. The $360.00 payment has come through, and the balance is $0.00.
  + Thank you for paying invoice INV-2026-9551. The $360.00 payment has come through, and the balance is $0.00.
```

`cases_s2.jsonl` is unchanged: 87164 bytes, `9cc6fcce…`.

## 6. Project files compared with the snapshot taken at the start of S3

```
snapshot 146, now 166
added: ['evals/frozen_v1/approval_freeze.json', 'evals/frozen_v1/cases_v1.jsonl', 'evals/frozen_v1/manifest.json', 'evals/frozen_v1/s3_changes.jsonl', 'records/s1/031_s3_validate.stderr.txt', 'records/s1/031_s3_validate.stdout.txt', 'records/s1/032_s3_check_math.stderr.txt', 'records/s1/032_s3_check_math.stdout.txt', 'records/s1/033_s3_freeze.stderr.txt', 'records/s1/033_s3_freeze.stdout.txt', 'records/s1/034_s3_final_validate.stderr.txt', 'records/s1/034_s3_final_validate.stdout.txt', 'records/s1/035_s3_final_check_math.stderr.txt', 'records/s1/035_s3_final_check_math.stdout.txt', 'records/s1/036_s3_final_pytest.stderr.txt', 'records/s1/036_s3_final_pytest.stdout.txt', 'records/s1/037_s3_final_wording.stderr.txt', 'records/s1/037_s3_final_wording.stdout.txt', 'records/s1/038_s3_final_check_files.stderr.txt', 'records/s1/038_s3_final_check_files.stdout.txt']
removed: []
changed: ['records/check_files.py', 'records/s1/commands.jsonl']
```

So, apart from the allowed new files and recorder outputs, only `records/check_files.py` (step 5) and
`records/s1/commands.jsonl` (appended lines only) changed. Everything else is unchanged:

- `app/`, the brief, protocol and runner
- the tests, the README, `data/` and `evals/baseline_v1/`
- `cases_s2.jsonl`, `app_manifest_s1.sha256` and `attempts.jsonl`
- every other existing `records/` file

The README still says "There are no frozen-case results." (line 73). This report and `records/s3/` were written
after the comparison.

## 7. Log check and refusal check

- `attempts.jsonl` is 1081 bytes, `c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d`. It is still
  exactly the S1 prefix.
- There is no `refusals.jsonl`, and no call was refused.
- There is no `approval_attempt_2.json`, and no result or summary file.

## 8. `records/check_files.py` diff

```diff
--- snap_s3_start/records/check_files.py
+++ records/check_files.py
@@ -40,6 +40,7 @@
     ("F6 clarification", 51909, 57500, "dd76d35d1fae14f95ec03824b9715d90eb0aa55696b7a69ad9a1aed3d44c6b93"),
     ("verdict including the F6 clarification", 0, 57500, "f23c3c88ba6c8a304e4ef930a8aeeb3a493af428be6ecc13cefa580ee51c6761"),
     ("verdict including S1 review 2", 0, 76956, "36a81e38e0911304af6c64298ff14fed8696cbfa7e308f59a67f5397fe89851e"),
+    ("verdict including the S2 review", 0, 93028, "634da661e7b57e090f0bbd2ccd857c2e9d1402df68d65b6b042ea449f90ae9cf"),
 ]
 # Locked at S1 approval ("S1 review 2", section 4).
 LOCKED = {
@@ -47,6 +48,13 @@
     "evals/frozen_v1/brief.md": "3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d",
     "evals/frozen_v1/protocol.md": "822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d",
     "evals/frozen_v1/runner.py": "c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c",
+}
+# Fixed at S2 approval and the S3 freeze ("S2 review", sections 3 and 4).
+S3_FILES = {
+    "evals/frozen_v1/cases_s2.jsonl": "9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7",
+    "evals/frozen_v1/cases_v1.jsonl": "4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0",
+    "evals/frozen_v1/s3_changes.jsonl": "3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636",
+    "evals/frozen_v1/approval_freeze.json": "8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a",
 }
 RULING = "76e2379a8e8d756f670440c968e0a39897fde09adff0c7d68a5ba3d3b464675c"
 
@@ -73,12 +81,17 @@
     check("attempts.jsonl: nothing after the S1 prefix", len(log) == 1081)
     present = sorted(p.name for p in (ROOT / "evals/frozen_v1").iterdir() if p.name != "__pycache__")
     check(
-        f"evals/frozen_v1 has only the S2 files, with no approval, manifest, result or refusal files: {present}",
-        present == ["app_manifest_s1.sha256", "attempts.jsonl", "brief.md", "cases_s2.jsonl", "protocol.md", "runner.py"],
+        f"evals/frozen_v1 has only the S3 files, with no attempt-2 approval, result, summary or refusal files: {present}",
+        present == [
+            "app_manifest_s1.sha256", "approval_freeze.json", "attempts.jsonl", "brief.md", "cases_s2.jsonl",
+            "cases_v1.jsonl", "manifest.json", "protocol.md", "runner.py", "s3_changes.jsonl",
+        ],
     )
     # Exact hashes of the locked files.
     for name, expected in LOCKED.items():
         check(f"locked file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
+    for name, expected in S3_FILES.items():
+        check(f"S3 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
 
     plan = (LOOP / "architect_plan.md").read_bytes()
     verdict = (LOOP / "judge_verdict.md").read_bytes()
@@ -89,7 +102,7 @@
     check("S1 blocker ruling", sha(ruling) == RULING)
     for name, start, end, expected in VERDICT_BYTES:
         check(f"{name} (bytes {start} to {end})", sha(verdict[start:end]) == expected)
-    print(f"INFO bytes in the verdict after S1 review 2: {len(verdict) - 76956}")
+    print(f"INFO bytes in the verdict after the S2 review: {len(verdict) - 93028}")
 
     files = [
         p for p in sorted(ROOT.rglob("*"))
```

## 9. Scripts used

These are my own scratch scripts, saved with the Write tool and run with `python -I -B`. None imports project code,
and none runs a judge, orchestrator, resolver or detector. Copies:

| File | Bytes | SHA-256 | What it did |
|---|---|---|---|
| `records/s3/s3_step1_start.py.txt` | 1670 | `a2c5771ddbac603730f1cd6800733aa8669fcc0487b66aa3ec9d3204d93db101` | Step 1: start-state check against the master's S2 list, then a scratch snapshot |
| `records/s3/s3_step1_start.out.txt` | 191 | `105ecc9fbad28c278b3c9dfcbc5405cc34713963219e2cc7330c5b29eafa29f4` | its output |
| `records/s3/s3_step2_files.py.txt` | 4334 | `9b0c9d88de9a7150814b672cf06e067564c428c11b9cfd1defca5638cd910767` | Step 2: built the three files from the verdict's bytes and cases_s2.jsonl, checked them, then wrote each with "xb" |
| `records/s3/s3_step2_files.out.txt` | 346 | `df2544a4f58127a5d4848514399000f06f002199fdbeb858e17d1762e33277db` | its output |
| `records/s3/s3_check_files.py.txt` | 3547 | `2b82a42b444b24f41ca0462da98a54a3e140002528e53bf7c81e8b87c0267d5c` | Step 5: the check_files.py changes |
| `records/s3/s3_check_files.out.txt` | 89 | `706c7dda16a27c2f612da5ffcea13c132a3fc6620b258bedbd530644542de346` | its output |
| `records/s3/s3_final_checks.py.txt` | 3752 | `a9cece18af3ecc5f0ae0d6fcf15e1e9d056950e77dee8a5518ee4cfd613475af` | read-only end checks |
| `records/s3/s3_final_checks.out.txt` | 10736 | `456e4bf25607bd627b5c0ca34881189329e758c09ba2f080351c7cd8a9744858` | end check output, including the line diff, the manifest fields and the check_files.py diff |
| `records/s3/make_s3_report.py.txt` | 10139 | `5219e948d8ee06e8e122d0493f0ccf03187892a029a0f71841e6b051e29b35a7` | wrote records/s3/ (this report and its evidence) |

I also used shell reads (`cat`, `ls`, `tail`, `grep`, `wc`, `sha256sum`, `diff`), the master's hash one-liner, one
read of `check_files.py`, and a small `python -I -B -c` comparison of the 037 and 029 wording outputs. None wrote a
project file.

## 10. Real-judge use

- **Where the judge ran:** only inside the existing tests, in command 036 (291 tests). The runner tests use
  temporary folders and dummy cases. Their module fixture hashes the files in the real `evals/frozen_v1/` before
  and after the tests, to confirm nothing changes. It reads those bytes only to hash them.
- **Commands that didn't load it:** `validate`, `check-math` and `freeze` (031-035) didn't load the judge.
  `validate` says so in its output.
- **No scoring:** no case, draft or fragment was scored, and none went through any judge code or pattern.

## 11. Notes

- **Required wording for the `hand_calculation` values:** they were "computed by the builder's own script from
  the brief's formulas, spot-checked by hand, and cross-checked against the ledger math and by the Judge". The S3
  fixes didn't change them, and check-math found 0 mismatches.
- **Author bias:** the cases were written by a builder who knew the judge code and earlier results. That bias
  remains.
- **Not run in S3:** `run`, `verify`, `--help`, the UI, LiveKit, audio, models and GPU training. I didn't open the
  backup.

**Stop.** I'm waiting for the Judge's S3 approval. S4 can't start without it and the published
`approval_attempt_2.json`, and I won't create that file.
