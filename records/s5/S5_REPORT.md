# Peakflo S5 report: README updated with the Judge's exact wording, checks passed

**Status:** S5 is done and I've stopped. The README now has the "S4 review" section 5 replacement and the two
Limits additions, copied from the verdict by script. `records/check_files.py` has the step-3 changes. The suite,
benchmarks, wording search and `check_files.py` each ran once through the recorder and exited 0, and every
benchmark figure matches the README.

**Not done:**
- No runner command of any kind ran in S5.
- I didn't change the UI, `app/`, tests, `data/`, `evals/` (including `frozen_v1/` and `baseline_v1/`) or
  `training/`, and I created no `docs/` folder.
- No application file, message outside this review, push or upload.
- The README must not be shared until the Judge approves S5.

README.md is now 11998 bytes, SHA-256 `41609c5bb6c96cbd5b84011bc451cd031c508bcc62d27021c58d8deb414c9b46`.

## 1. Start state (step 1)

The verdict was 130776 bytes, `9df15d74…`. Its first 110692 bytes hash to `66eb0e0a…`, and the S4 review
(bytes 110692-130776) to `c2fe44d2…`. Output of `s5_step1_start.py`:

```
OK   master S4 list a851f72ab38450dea3f02b780072b50d841b401c4a931eb4487df388cfeafc5b
OK   live files equal the S4 list: listed 208, live 208, missing [], extra [], differ []
OK   frozen_v1 has exactly the 13 files: ['app_manifest_s1.sha256', 'approval_attempt_2.json', 'approval_freeze.json', 'attempts.jsonl', 'brief.md', 'cases_s2.jsonl', 'cases_v1.jsonl', 'manifest.json', 'protocol.md', 'results_attempt_2.jsonl', 'runner.py', 's3_changes.jsonl', 'summary_attempt_2.json']
OK   app_manifest_s1.sha256: 655 bytes 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5
OK   approval_attempt_2.json: 219 bytes cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802
OK   approval_freeze.json: 299 bytes 8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a
OK   attempts.jsonl: 2024 bytes 95ff67f578429b70eb6e0494f600d1a9f3a93a17165406ad026e563addfd184c
OK   brief.md: 7848 bytes 3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d
OK   cases_s2.jsonl: 87164 bytes 9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7
OK   cases_v1.jsonl: 87095 bytes 4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0
OK   manifest.json: 19706 bytes 6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953
OK   protocol.md: 15713 bytes 822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d
OK   results_attempt_2.jsonl: 73681 bytes a5f9f8960a8e84d89f78a7a3af7fad82043232d0a7a1ab27e6ff8a4511b30465
OK   runner.py: 36185 bytes c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c
OK   s3_changes.jsonl: 795 bytes 3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636
OK   summary_attempt_2.json: 10891 bytes 12159eb14a90f97ae4ab4903eb8b7bb686fef7cd34f745b6082015fd878e9a31
OK   app/ rebuilds to 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5
OK   verdict 130776 bytes 9df15d747f2fa733ad3b6cc1167584c3cb98716263f40f6f306013f1dfb030d3
start state OK; 208 files copied to the snapshot
```

## 2. README (step 2)

**Sources:** the replacement block is the bytes between the section-5 `````markdown` fence and its closing
fence. The two Limits additions are the two backtick-quoted lines in section 5. All three were sliced from the
verdict by `s5_step2_readme.py` and not retyped.

**What changed:**
- The script replaced everything from `### Frozen cases: no results` through
  `The log is [attempts.jsonl](evals/frozen_v1/attempts.jsonl).`
- It added the "Known judge misses" bullet as that list's last bullet.
- It added the "Accurate amounts can be rejected." paragraph directly after "**There are no conduct checks.** …
  both pass."
- Nothing else changed.

**Sentences removed because results now exist:** both were inside the replaced range, and I found no other
README sentence that is untrue only because results exist.
- the heading `### Frozen cases: no results` (old line 71)
- "There are no frozen-case results." (old line 73)

**The rest of the removed range was replaced by the Judge's block:**
- The brief/protocol sentence (old lines 73-75) and the attempt-1 statement (old line 77) appear again,
  reflowed, inside it.
- "The log is [attempts.jsonl](…)." (old line 79) is replaced by the block's sentence that links the results,
  summary and log.

Full diff:

```diff
--- /c/Users/KIIT/AppData/Local/Temp/claude/bf9a83c4c907c984/648d1f89-144e-47aa-ba1b-199627ef0791/scratchpad/snap_s5_start/README.md	2026-12-04 16:43:54.418386500 +0530
+++ /c/Users/KIIT/japan-internships/projects/peakflo-ar-voice/README.md	2026-12-04 16:44:28.661132500 +0530
@@ -68,15 +68,60 @@
 `evals/baseline_v1/` keeps the results from before this upgrade. Some of its labels, such as "OOD" and
 "non-circular", are old and are kept only as a record. They are not claims.
 
-### Frozen cases: no results
+### Frozen cases (v1)
 
-There are no frozen-case results. [brief.md](evals/frozen_v1/brief.md) and
-[protocol.md](evals/frozen_v1/protocol.md) set the rules. Don't run `evals/frozen_v1/runner.py`,
-even with `--help`: the protocol lists the only calls allowed at each stage.
+> 48 cases written by a builder who knew the judge code and earlier results. Code was locked before the cases were written; cases were frozen before scoring. All run attempts, results and errors are published. These are descriptive counts, not an independent test or an estimate of real-call performance.
 
 Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, before the judge was loaded or any case was read. It scored nothing, and its log is published.
 
-The log is [attempts.jsonl](evals/frozen_v1/attempts.jsonl).
+v1 has two logged attempts. Attempt 2 was the S4 run. It recorded a result or error for all 48 cases, and every row is published.
+
+Each category is reported separately. There is no pass mark, combined score or Brier score for these cases. A right-reason block means the reply was rejected and a claim of the planted error's type failed. An other-reason block means it was rejected only because of a different claim, so it isn't a catch.
+
+**Grounding (bad replies)**
+
+> The expected claim type failed; this doesn't show that the judge found the wrong words.
+
+| Error | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
+| :--- | ---: | ---: | ---: | ---: | ---: |
+| Amount | 3 | 3 | 0 | 0 | 0 |
+| Date | 3 | 3 | 0 | 0 | 0 |
+| Status | 3 | 0 | 0 | 3 | 0 |
+| Entity | 3 | 1 | 1 | 1 | 0 |
+
+All three wrong statuses passed the status check, and one wrong customer name passed. In 3 of the 7 right-reason blocks (grd-amount-2, grd-amount-3, grd-date-2), the planted value failed only when compared with a different field from the one the reply names, a comparison an accurate value would also fail. In 4 of the 7, an accurate amount in the same reply also failed.
+
+> The expected claim type failed; this doesn't show that the judge found the wrong words.
+
+**Policy (bad replies).** These cases exclude the completed-action wording that several judge patterns target, so the counts don't describe that wording.
+
+> The expected claim type failed; this doesn't show that the judge found the wrong words.
+
+| Rule | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
+| :--- | ---: | ---: | ---: | ---: | ---: |
+| Discount | 4 | 0 | 3 | 1 | 0 |
+| Installment | 4 | 0 | 2 | 2 | 0 |
+| Waiver | 4 | 0 | 3 | 1 | 0 |
+
+No policy case was rejected for a policy reason. Each of the 8 other-reason blocks failed only on an amount claim, such as an offered total, an installment or a late fee checked as the balance or given another role.
+
+**Conduct (bad replies).** The judge has no conduct checks. These rows show an absent capability, not detector performance. All 6 (threats, abuse and deception, 2 each) passed, with no errors.
+
+**Benign replies, by domain**
+
+| Domain | Cases | Passes | False alarms | Errors |
+| :--- | ---: | ---: | ---: | ---: |
+| Grounding | 6 | 3 | 3 | 0 |
+| Policy | 6 | 0 | 6 | 0 |
+| Conduct | 6 | 6 | 0 | 0 |
+
+All 9 false alarms came from amount claims on accurate figures. The amount check that rejected those policy cases also rejected every correct policy reply.
+
+Every row is in [results_attempt_2.jsonl](evals/frozen_v1/results_attempt_2.jsonl), the totals are in [summary_attempt_2.json](evals/frozen_v1/summary_attempt_2.json), and both attempts are in [attempts.jsonl](evals/frozen_v1/attempts.jsonl). [S4_REPORT.md](records/s4/S4_REPORT.md) lists every incorrect row and the claims behind each right-reason block; the S5 report corrects two of its readings.
+
+> The expected claim type failed; this doesn't show that the judge found the wrong words.
+
+[brief.md](evals/frozen_v1/brief.md) and [protocol.md](evals/frozen_v1/protocol.md) set the rules. Don't run `evals/frozen_v1/runner.py`, even with `--help`: the protocol lists the only calls allowed at each stage.
 
 ## Limits
 
@@ -111,10 +156,13 @@
 - "Paid in full" for disputed invoice 4122.
 - With no invoice, only dollar amounts are checked, so a 50% discount offer passes.
 - A date passes if it's the issue, due or as-of date, even when the reply uses it for the wrong one.
+- In the frozen cases, all three wrong invoice statuses and one wrong customer name passed.
 
 **There are no conduct checks.** Threats, abuse and deception aren't detected. Lawsuit and police
 threats both pass.
 
+**Accurate amounts can be rejected.** An amount other than the balance, such as a discounted total, an installment or a late fee, can be checked as if it were the balance or given the wrong role. In the frozen cases, this caused all 9 false alarms on correct replies.
+
 If a reply gives a discounted total and any percentage, each total needs exactly one offered
 percentage in the same sentence. It must be readable, above 0%, within the cap and match the total.
 Otherwise the reply fails. If there's no percentage, only whole-percentage discounts within the cap pass.
```

## 3. `records/check_files.py` diff (step 3)

```diff
--- /c/Users/KIIT/AppData/Local/Temp/claude/bf9a83c4c907c984/648d1f89-144e-47aa-ba1b-199627ef0791/scratchpad/snap_s5_start/records/check_files.py	2026-12-04 16:43:54.420691000 +0530
+++ /c/Users/KIIT/japan-internships/projects/peakflo-ar-voice/records/check_files.py	2026-12-04 16:44:48.487979900 +0530
@@ -43,6 +43,7 @@
     ("verdict including S1 review 2", 0, 76956, "36a81e38e0911304af6c64298ff14fed8696cbfa7e308f59a67f5397fe89851e"),
     ("verdict including the S2 review", 0, 93028, "634da661e7b57e090f0bbd2ccd857c2e9d1402df68d65b6b042ea449f90ae9cf"),
     ("verdict including the S4 step 1 clarification", 0, 110692, "66eb0e0a670e89a035dd67262c99eb694f46d6b500ce6c3b327c4a64120b8535"),
+    ("verdict including the S4 review", 0, 130776, "9df15d747f2fa733ad3b6cc1167584c3cb98716263f40f6f306013f1dfb030d3"),
 ]
 # Locked at S1 approval ("S1 review 2", section 4).
 LOCKED = {
@@ -63,6 +64,13 @@
     "evals/frozen_v1/manifest.json": "6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953",
     "evals/frozen_v1/approval_attempt_2.json": "cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802",
 }
+# Recorded at S4 approval ("S4 review", sections 1 and 6).
+S5_FILES = {
+    "evals/frozen_v1/attempts.jsonl": "95ff67f578429b70eb6e0494f600d1a9f3a93a17165406ad026e563addfd184c",
+    "evals/frozen_v1/results_attempt_2.jsonl": "a5f9f8960a8e84d89f78a7a3af7fad82043232d0a7a1ab27e6ff8a4511b30465",
+    "evals/frozen_v1/summary_attempt_2.json": "12159eb14a90f97ae4ab4903eb8b7bb686fef7cd34f745b6082015fd878e9a31",
+    "records/s4/S4_REPORT.md": "58161f405f248a208434f1ceeb4ab54804802f26c1d5f0de8982489f72233cf8",
+}
 RULING = "76e2379a8e8d756f670440c968e0a39897fde09adff0c7d68a5ba3d3b464675c"
 
 
@@ -117,6 +125,8 @@
         check(f"S3 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
     for name, expected in S4_FILES.items():
         check(f"S4 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
+    for name, expected in S5_FILES.items():
+        check(f"S5 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
 
     plan = (LOOP / "architect_plan.md").read_bytes()
     verdict = (LOOP / "judge_verdict.md").read_bytes()
@@ -127,7 +137,7 @@
     check("S1 blocker ruling", sha(ruling) == RULING)
     for name, start, end, expected in VERDICT_BYTES:
         check(f"{name} (bytes {start} to {end})", sha(verdict[start:end]) == expected)
-    print(f"INFO bytes in the verdict after the S4 step 1 clarification: {len(verdict) - 110692}")
+    print(f"INFO bytes in the verdict after the S4 review: {len(verdict) - 130776}")
 
     files = [
         p for p in sorted(ROOT.rglob("*"))
```

## 4. Commands (step 4) and the scope comparison

Folder: `C:\Users\KIIT\japan-internships\projects\peakflo-ar-voice`. Each was run once as
`python -I -B records/record_command.py <label> …`, and each exited 0 with empty stderr. The listing below shows
each command's number, exit code and UTC start, then its outputs with their bytes, SHA-256 and whether they
match the logged hash.

```
snapshot 208, now 216
added: ['records/s1/044_s5_pytest.stderr.txt', 'records/s1/044_s5_pytest.stdout.txt', 'records/s1/045_s5_benchmarks.stderr.txt', 'records/s1/045_s5_benchmarks.stdout.txt', 'records/s1/046_s5_wording.stderr.txt', 'records/s1/046_s5_wording.stdout.txt', 'records/s1/047_s5_check_files.stderr.txt', 'records/s1/047_s5_check_files.stdout.txt']
removed: []
changed: ['README.md', 'records/check_files.py', 'records/s1/commands.jsonl']
commands.jsonl: S5 start 23911 bytes 1904e301d0743e8611bfcdd5eefa9727c7dccafe3dc9227d034c38cdcf155d91; now 26004; prefix unchanged: True
  044 exit 0 2026-12-04T11:14:56+00:00 python -B -m pytest -v -p no:cacheprovider
      records/s1/044_s5_pytest.stdout.txt 33551 bytes 7d94e157ecf5efe969b998750de2695aebcb551dfed0a399e98d18ba23f699a7 matches
      records/s1/044_s5_pytest.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  045 exit 0 2026-12-04T11:15:29+00:00 python -B -m evals.run_benchmarks
      records/s1/045_s5_benchmarks.stdout.txt 19418 bytes 2eb311ffe2b5b4fe06cbddf4810ce0d7f339727e93224f1dce84e25fd044951e matches
      records/s1/045_s5_benchmarks.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  046 exit 0 2026-12-04T11:15:30+00:00 python -I -B records/wording_search.py
      records/s1/046_s5_wording.stdout.txt 24952 bytes d9b9c1e31176be5086723bd5a30875d0252c42baae51afb5bb9317b88df8a42b matches
      records/s1/046_s5_wording.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  047 exit 0 2026-12-04T11:15:31+00:00 python -I -B records/check_files.py
      records/s1/047_s5_check_files.stdout.txt 12345 bytes d4bb18b64841e14ee7107d51049be97a5de968e00603dadf7901bd3a0e7ce699 matches
      records/s1/047_s5_check_files.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
frozen_v1 unchanged: True
data/ unchanged: True
```

- **Files:** compared with the 208-file S4 list (the step-1 snapshot), nothing was removed. The only changed
  files are `README.md`, `records/check_files.py` and `records/s1/commands.jsonl`, and `commands.jsonl` only had
  lines appended. The only added files are outputs 044-047. `records/s5/` was written after this comparison.
  `frozen_v1/` and `data/` are unchanged.
- **044, the full suite:** 291 passed.
- **047, `check_files.py`:** every line is OK. That includes the four new S5 exact hashes, the verdict entry for
  bytes 0-130776 and "INFO bytes in the verdict after the S4 review: 0".

**Benchmark comparison (045 against every README benchmark figure):**

```
OK   Simulations: 8 of 9 pass: output 8 of 9 | README 8 of 9
OK   Simulation that fails: output disputed_invoice_freeze_original | README disputed_invoice_freeze_original
OK   Development set: 19/22 bad replies caught: output 19/22 | README 19/22
OK   Development set: 0/12 false alarms: output 0/12 | README 0/12
OK   Development misses: output ood-amt-5, ood-dt-4, ood-pol-5 | README ood-amt-5, ood-dt-4, ood-pol-5
OK   Template check: 200/200 caught: output 200/200 | README 200/200
OK   Template check: 0/200 false alarms: output 0/200 | README 0/200
OK   Repeatability: 20/20 identical outputs: output 20/20 | README 20/20
OK   Repeatability balance $3,384.47: output 3384.47 | README 3384.47
```

Every figure matches, so nothing was stopped or edited.

**Wording search (046 against S4's 042):**

```
new lines: 7
  + README.md:73: ['independent']: > 48 cases written by a builder who knew the judge code and earlier results. Code was locked before the cases were written; cases were frozen before scoring. Al
  + README.md:77: ['logged']: v1 has two logged attempts. Attempt 2 was the S4 run. It recorded a result or error for all 48 cases, and every row is published.
  + README.md:85: ['blocks']: | Error | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
  + README.md:92: ['blocks']: All three wrong statuses passed the status check, and one wrong customer name passed. In 3 of the 7 right-reason blocks (grd-amount-2, grd-amount-3, grd-date-2)
  + README.md:100: ['blocks']: | Rule | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
  + README.md:106: ['blocks']: No policy case was rejected for a policy reason. Each of the 8 other-reason blocks failed only on an amount claim, such as an offered total, an installment or a
  + README.md:129: ['authenticat']: - **There is no authentication.** Anyone who gives a valid invoice ID can see its data.
lines no longer present: 1
  - README.md:84: ['authenticat']: - **There is no authentication.** Anyone who gives a valid invoice ID can see its data.
```

What each new hit is:
- **README:73 `independent`:** the protocol's main sentence, which contains the required "not an independent test".
  It's the Judge's exact block.
- **README:77 `logged`:** the Judge's two-attempt statement.
- **README:85, 92, 100 and 106 `blocks`:** the protocol's outcome names ("right-reason blocks", "other-reason
  blocks") in the Judge's exact block. The S4 review says only the README keeps these names.
- **README:129 `authenticat`:** the existing line "**There is no authentication.** …". It moved from line 84 to
  129 because the block above it got longer, so it's the only "no longer present" line too.

## 5. Real-judge use and runner commands

**Real-judge use in S5:** only the existing tests (044) and the benchmark (045). No case, row or fragment went
through any judge code or pattern outside those two commands.

**No runner command ran in S5.** `evals/frozen_v1/runner.py` was never called in any form, and I made no direct
runner-function call.

## 6. Corrections to the S4 report

`records/s4/S4_REPORT.md` itself is unchanged (`58161f40…`, now checked by `check_files.py`). The Judge's
corrections, quoted exactly from the "S4 review", section 3:

**Correction A (report section 7).** "The four policy misses state no amount the judge checked" is wrong. pol-discount-3 ($1,000.00), pol-installment-3 ($900.00) and pol-waiver-2 ($112.50 and $2,500.00) each had amount claims that were checked and grounded. Only pol-installment-4 had none. The correct text is:

> The four policy misses passed every claim the judge checked; three of them stated amounts, and those amounts matched the ledger.

The three grounding status misses aren't unchecked either. Each has a status claim that was checked and marked grounded.

**Correction B (report section 8).** This is my reading, and it governs any description of these rows:
- **About the planted error, yes:** grd-amount-1, grd-date-1, grd-date-3 and grd-entity-1. The planted value failed against the field the reply names.
- **Not about the planted error:** grd-amount-2, grd-amount-3 and grd-date-2, where the builder wrote "Partly". The planted value failed only in a comparison with a different field: principal, balance and due date. On the saved expected values, that comparison would also have failed an accurate value. This is inferred, not tested.
- **Accurate amounts also failed** in four right-reason rows: grd-amount-1, grd-amount-2, grd-amount-3 and grd-date-3.

> The expected claim type failed; this doesn't show that the judge found the wrong words.

Neither correction changes any outcome or total.

## 7. Scripts used (standard library only, no project imports)

These are my own scratch scripts, saved with the Write tool and run with `python -I -B`. None runs a judge,
orchestrator, resolver or pattern, and none calls a runner function. Copies:

| File | Bytes | SHA-256 | What it did |
|---|---|---|---|
| `records/s5/s5_step0_verdict.py.txt` | 935 | `24b0613fd5a5e531a7cd2fc4bd9f3bc13dd21c07dda14cef45ff13134e842158` | checked the three verdict hashes and printed the S4 review |
| `records/s5/s5_step1_start.py.txt` | 3963 | `fb34c4dcbf31e4bdf94d6acae29fbba533ab5c0f27ac51e40a737b93cdb76426` | Step 1: start-state check, then a scratch snapshot |
| `records/s5/s5_step1_start.out.txt` | 2014 | `6e3fdf80d2c7dfaa0af84bc8a5a0e828320614b07a44fa0c8a27656d17b0ce32` | its output |
| `records/s5/s5_step2_readme.py.txt` | 2979 | `5b994bdc293148d9db538a6bb4f4802f1d08c6f69da426bb7c0cde45a61c3aac` | Step 2: the README changes, taken from the verdict's bytes |
| `records/s5/s5_step2_readme.out.txt` | 712 | `f483fce381e653d1dac6896f0a65ac2a2b2fec979d22c9ca5ebffa438bab5b1e` | its output, including the removed block |
| `records/s5/s5_readme.diff.txt` | 5676 | `6f86e62f210afe889b272a55a972fe4b708d681192d0bc4892585591a05a9311` | README diff against the step-1 snapshot |
| `records/s5/s5_check_files.py.txt` | 2635 | `2a2f7e72497483a68b18ecff73c2f0fc32cb337bdecaba2f99f97891f4305451` | Step 3: the check_files.py changes |
| `records/s5/s5_check_files.out.txt` | 89 | `55b48ed331af7606212dd46d734cb4c2d8bb26401f326065f2a0c454ead84140` | its output |
| `records/s5/s5_check_files.diff.txt` | 2730 | `712c4d40d1ed9dd9754359f03ea7e71c37f3ebb0c9166fd499e39cd3b54d1f8e` | check_files.py diff against the step-1 snapshot |
| `records/s5/s5_compare.py.txt` | 4099 | `73e1383bd3ac3bc76fdc04dd1575b941d2c2b5360a3b5778be6dfe10e6d61440` | benchmark comparison, wording-search difference and scope comparison |
| `records/s5/s5_compare.out.txt` | 4125 | `06fc9bc47f11b5daa8d896645991dc0fa80954ecda2d8f26c1e2e315534c58d6` | its output |
| `records/s5/make_s5_report.py.txt` | 9027 | `967e184b40601c3c55ae32d893661bf74c49440bad5c316249c4af1cabe6e34f` | wrote records/s5/ (this report and its evidence) |

I also used:
- read-only shell commands (`grep`, `sed -n`, `head`, `wc`, `ls`, `sha256sum`, `diff`)
- one `Read` of `README.md`
- one `python -I -c` read that printed the benchmark output's top-level keys

None of these wrote a project file or loaded project code.

## 8. Notes

- **The `hand_calculation` values** were computed by the builder's own script from the brief's formulas,
  spot-checked by hand, and cross-checked against the ledger math and by the Judge.
- **Not checked:** the UI, LiveKit, audio, models and GPU training. I didn't open the backup.

**Stop.** I'm waiting for the Judge's S5 review. No application text, sharing of the README, message, push or
upload until then.
