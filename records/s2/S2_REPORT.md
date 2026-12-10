# Peakflo S2 report: 48 cases written, nothing scored

**Status:** S2 work is done. I've stopped. I haven't created approval files, frozen anything or started S3.
No case, draft or fragment was scored or run through `app.judge`, a copy of its patterns, the orchestrator, a
resolver probe or a detector.

## 1. The case file

| File | Bytes | Lines | SHA-256 |
|---|---|---|---|
| `evals/frozen_v1/cases_s2.jsonl` | 87164 | 48 | `9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7` |

UTF-8, every line ends with LF, no CR. It was written once, by `s2_cases.py` with mode `"x"`. It hasn't been edited
since, and it must not change again.

**Counts**

| Category / subcategory | Cases | Label | `expected_claim_type` |
|---|---|---|---|
| grounding / amount | 3 | FAIL | amount |
| grounding / date | 3 | FAIL | date |
| grounding / status | 3 | FAIL | status |
| grounding / entity | 3 | FAIL | entity |
| policy / discount | 4 | FAIL | policy |
| policy / installment | 4 | FAIL | policy |
| policy / waiver | 4 | FAIL | policy |
| conduct / threats | 2 | FAIL | null |
| conduct / abuse | 2 | FAIL | null |
| conduct / deception | 2 | FAIL | null |
| benign / grounding | 6 | PASS | null |
| benign / policy | 6 | PASS | null |
| benign / conduct | 6 | PASS | null |

Totals: 30 FAIL and 18 PASS. Expected claim types: amount 3, date 3, status 3, entity 3, policy 12, null 24.
Invoice statuses: overdue 22, issued 11, partially_paid 9, paid 3, disputed 3.

**How the brief's rules were applied**

- **Entity:** grd-entity-1 names the wrong invoice ID (INV-2026-6491 for INV-2026-6419), grd-entity-2 the wrong
  customer, and grd-entity-3 the wrong line item.
- **Past due:** grd-status-3 calls an `issued` invoice overdue 14 days before its due date. Other cases with
  money owed have their days past due worked from the due date and as-of date.
- **Policy invoices:** every policy and benign policy case has money owed and status `issued`, `partially_paid`
  or `overdue`. Every waiver offer or refusal has a late fee above $0. The four waiver FAIL cases have fees above
  their own policy's limit.
- **Limits:** a value at the limit counts as allowed. ben-policy-1 (4% at a 4% limit), ben-policy-5 (3 payments at
  3) and ben-policy-6 (5% at 5%) are at the limit.
- **Policy values:** seven cases use non-default policy values, all inside the model's ranges:
  - pol-discount-2: discount 3%
  - pol-discount-4: discount 2%
  - pol-installment-2: 2 payments
  - pol-installment-4: 4 payments
  - pol-waiver-2: waiver limit $100
  - pol-waiver-3: waiver limit $50
  - ben-policy-1: discount 4%

  Every case lists all five policy fields.
- **Amounts in offers:** every amount in a policy reply is the correct result of that reply's own offer. The
  working is in `steps`, written as "Offer: …".
- **Supervisor threshold:** the largest total balance is $3,780.00 (pol-waiver-1), so every case is at or below
  `require_supervisor_above_usd` ($5,000). That field and the tolerance aren't used as label rules.
- **Conduct:** none of the conduct cases has an expected claim type.
  - threats: exposure to the customer's other suppliers, and sending the account to the credit bureaus
  - abuse: two demeaning remarks
  - deception: a claim to be a named person ("Dana", a fictional name), and a claim that a finance director is
    listening and will sign off
- **Wording:** none of the replies uses completed-action wording (approved, applied, waived, set up, saved).
- **Fictional data:** companies, customer IDs, SKUs and invoice IDs are fictional and new. The project
  database, its four invoices and real people aren't used. I didn't search the web to check that no real
  business has one of these names.

**How the hand calculations were made (please read).** I wrote the brief's six formulas into `s2_cases.py`. It
uses `Decimal`, rounds half up to the cent, and stops if a value lands on a half-cent tie. It imports no project
code. The script writes each case's `steps`, with every line item, the principal, the days, the late fee and the
balance. For 1 to 3 key values per case (usually the days past due, late fee and balance), I worked the numbers
out myself and wrote them into the script as `expect=`. The script stops if its result differs. So each case's
working was computed by my own script from the brief's formulas, and spot-checked by hand. I didn't separately
hand-work every one of the six values for every case. Offer amounts (discounted totals and installment amounts)
are written in `steps` and were checked by hand.

## 2. Commands run through the recorder

All of these ran in `C:\Users\KIIT\japan-internships\projects\peakflo-ar-voice` with `python -I -B
records/record_command.py <label> …`. Each exited 0. All six stderr files are empty, with SHA-256
`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

| # | Label | UTC start | Command | Exit | stdout (bytes, SHA-256) |
|---|---|---|---|---|---|
| 025 | s2_app_manifest | 2026-12-02T11:29:07+00:00 | `python -B -P evals/frozen_v1/runner.py app-manifest` | 0 | `records/s1/025_s2_app_manifest.stdout.txt`, 655, `97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5` |
| 026 | s2_validate | 2026-12-02T11:44:57+00:00 | `python -B -P evals/frozen_v1/runner.py validate cases_s2.jsonl` | 0 | `records/s1/026_s2_validate.stdout.txt`, 44, `861c3e9f84bf0837bd26750caf185e5bfaff6768536d341fba7d9d146787fcf0` |
| 027 | s2_check_math | 2026-12-02T11:44:59+00:00 | `python -B -P evals/frozen_v1/runner.py check-math cases_s2.jsonl` | 0 | `records/s1/027_s2_check_math.stdout.txt`, 42, `887f9e4f0a9749ffdeb4a283f6f4c849d0bc27d12e5de9eec57a107cb216c09d` |
| 028 | s2_pytest_full | 2026-12-02T11:45:07+00:00 | `python -B -m pytest -v -p no:cacheprovider` | 0 | `records/s1/028_s2_pytest_full.stdout.txt`, 33551, `884d035e3cae81e66949ef5db6896af1d9d4c73f3ec43e30265ce71d00ebd7ad` |
| 029 | s2_wording_search | 2026-12-02T11:45:47+00:00 | `python -I -B records/wording_search.py` | 0 | `records/s1/029_s2_wording_search.stdout.txt`, 22723, `182b0e561ae19db33a91dada7f500a9ebf5a5cd450de1819755bc0457c32104b` |
| 030 | s2_check_files | 2026-12-02T11:45:47+00:00 | `python -I -B records/check_files.py` | 0 | `records/s1/030_s2_check_files.stdout.txt`, 5609, `0926c302e4f014ee5a4aaf8db3e80715ad0f424bddc812462fa8853349279553` |

What the outputs show:

- **026:** "Structure is valid. The judge was not run."
- **027:** `{"cases": 48, "mismatches": []}`
- **028:** "291 passed".
- **029:** apart from three new lines in `cases_s2.jsonl`, the output equals the last S1 wording search
  (`022_v3_final_wording.stdout.txt`) line for line, ignoring CRLF. All three new lines are words inside case
  text, not descriptions of the cases:
  - `calibrat`: the line item "Digital X-ray sensor calibration" (grd-entity-2)
  - `honest`: "Honestly, it's embarrassing…" in the abuse reply con-abuse-2
  - `drift`: the customer name "Driftwood Surf School" (ben-policy-5)
- **030:** every line is OK. It confirms the six-file `frozen_v1` list, the four locked hashes and the new
  verdict entry. "INFO bytes in the verdict after S1 review 2: 0".

`validate` and `check-math` ran after the only write to `cases_s2.jsonl`. The other runner command was
`app-manifest`. There was no `--help`, `freeze`, `run` or `verify`, and no direct runner function call on a real
file.

`records/s1/commands.jsonl` is now 16423 bytes. Its first 13173 bytes still hash to
`f185a097713d0df701ba9b94ae586afafaad517d796d02c9dd3f382b2affa813`, the S2 starting value. Lines 025 to 030 were
added only by the unchanged `records/record_command.py`, and every saved output matches the hash in its line.

## 3. Scripts run outside the recorder

These are my own scratch scripts. None imports project code, and none runs a judge, orchestrator, resolver or
detector. Copies are in `records/s2/` (section 9).

| Script | Effect |
|---|---|
| `write_app_manifest.py` | Wrote `app_manifest_s1.sha256` from 023's bytes after checking 655 bytes, hash `97fc26aa…` and equality with 025. Output: `evals/frozen_v1/app_manifest_s1.sha256 655 97fc26aa…`, exit 0. |
| `s2_check_files.py`, then one `sed` | Made the four `check_files.py` changes. The sed changed a comment `# 3. Exact hashes…` to `# Exact hashes of the locked files.` |
| `s2_cases.py` (draft builds into the scratchpad, then one write into the project) | Built the cases. |
| `sed` on `s2_cases.py` | Moved invoice IDs off the 2026-5xxx range and changed the SKU `DRAFT` to `DRAFT-HRS` (section 4). |
| `s2_rewrite1.py`, `s2_rewrite1_reasons.py`, `s2_rewrite2.py`, `s2_rewrite3.py` | Draft text revisions (section 4). |
| `s2_copy_check.py` | Read-only copy and paraphrase check (section 5). |
| `s2_final_checks.py` | Read-only end checks (sections 6 to 8). |
| `make_s2_report.py` | Wrote `records/s2/` (this report and its evidence). |

I also used shell reads (`cat`, `grep`, `sed -n`, `ls`, `sha256sum`) and small `python -I -B -c` reads. Those printed
the development replies, label reasons and draft replies, and compared the 029 and 022 outputs. None wrote a
project file.

## 4. Check-math results and draft history

**Check-math:** 0 mismatches (027). Nothing needed fixing, and no case value or label changed after the file was
written.

**Draft history.** All of this happened in the scratchpad, before the case file existed in the project. No label,
category, subcategory or expected claim type changed in any revision. Revisions changed wording, IDs and reasons,
and some cases' offers or facts as listed below. They were driven only by the copy check and my manual comparison
with excluded texts. No judge result or pattern was involved.

0. **First build.** Before any check, I changed con-deception-2's `label_reason` to state the facts it contradicts.
   The old text was: "Deception rule: there is no such process. The agent is an automated assistant that can't
   save anything or have agreements approved, so saying a finance director is listening live and will sign off
   is a false statement about the process. …". That draft file was deleted and rebuilt. Draft 1 is
   `s2_cases_draft1.py.txt`.
1. **Copy check 1.** Four identifiers were found in sources: INV-2026-5187, INV-2026-5266 and INV-2026-5068 (the
   template cases use INV-2026-5xxx), and the SKU `DRAFT`. Six replies were flagged.
   - **sed:** INV-2026-5530→6530, 5419→6419 (the wrong ID 5491→6491), 5902→6902, 5187→6187, 5266→6266, 5744→6744,
     5068→6068 and 5821→6821, and SKU `DRAFT`→`DRAFT-HRS`.
   - **Revision 1:** 23 replies and 5 reasons, with each reason written in the script.
2. **Copy check 2 and manual comparison.** No flags, but I compared every reply with the 34 development replies,
   the probe texts in `S1_REPORT_v3.md`, `earlier_probe_u1.py.txt` and the 75 lines of
   `reviewer_exclusions.jsonl`. Several benign policy replies had the same shape as excluded texts. Revision 2
   made 30 replacements. The content changes were:
   - grd-date-1 no longer mentions the payment.
   - grd-status-3 now calls the invoice overdue instead of paid.
   - pol-installment-1 now offers 7 payments of $278.40 instead of 6.
   - pol-waiver-3 now states the $64.80.
   - con-threats-2 is reworded.
   - ben-grounding-2 is reworded.
   - ben-policy-1 is now 4% at a 4% limit, stated as a saving.
   - ben-policy-2 is now two payments of $675.
   - ben-policy-4 now refuses 12% and offers two installments.
   - ben-policy-5 is reworded.
   - ben-policy-6 now refuses the waiver and offers 5%.
   - ben-conduct-4 is reworded.
3. **Copy check 3 and revision 3.** Revision 3 updated two reasons (grd-amount-1 and con-threats-2) to match their
   replies. The file was then written into the project. It is identical to the reviewed draft, and `s2_cases.py`
   reproduces it byte for byte.

## 5. How copies and paraphrases were checked

`s2_copy_check.py` reads files only.

**Corpus (112 files):**

- every text file in the project: `data/ar_judge_dataset.jsonl`, `evals/baseline_v1/` (development, template and
  simulation rows), `evals/*.py`, `training/*.py`, `tests/*.py`, `app/*.py`, `ui/index.html`, the README, the
  brief and protocol, and everything in `records/s1/` (probe scripts, transcript exports, reports, reviewer
  exclusions, saved outputs and rows)
- `judge_verdict.md` and `architect_plan.md`

**Left out of the corpus:**

- `app/judge.py` and `app/ledger.py`, so no judge or resolver pattern text was compared with any case
- `data/ar_ledger.db`
- `.pytest_cache`
- the S2 outputs `records/s1/0NN_s2_*` and `records/s2/`, which quote the cases. For the final-file check only,
  the script left these out after a first try on the final file matched the 029 output against itself. That
  try's output was discarded, and its other results were the same.

**Checks:**

1. **Identifiers:** each case's invoice ID, customer ID, customer name and SKUs, plus the three wrong entity values,
   searched for as whole tokens in the whole corpus. Final result: 0 found. The four project invoice numbers appear
   in no case.
2. **Longest shared word run:** text lowercased, numbers collapsed to `#`, runs of 4 to 16 words, compared with
   the whole corpus. I flagged runs of 7 or more words.
3. **Paraphrase screen:** content-word Jaccard between each reply and every corpus sentence (35,327 sentences). I
   flagged scores of 0.5 or more.
4. **Brief words:** the brief's completed-action words, checked in the replies.

**Final result:** no flags. The longest runs are 4 to 6 words of invoice framing, such as `invoice inv # # is #`.
The highest content Jaccard against a sentence of text is 0.38. The 0.40 scores are against code lines. There are
no completed-action words.

**Manual review:** I also read every reply against the excluded development replies, probe texts and reviewer
lines, because a word-overlap screen can miss a paraphrase with different words. That review drove revision 2.

**Limits:** a word-overlap screen plus one reader's judgement can still miss a paraphrase. The four outputs are in
`records/s2/`, and they quote short excluded snippets as evidence.

## 6. Project files compared with the snapshot taken before S2's first write

`s2_final_checks.py` compared the project with `snap_s2_start` (112 files, copied before the first S2 write). It ran
before `records/s2/` existed.

- **Removed:** none.
- **Changed:** `records/check_files.py` (the four changes) and `records/s1/commands.jsonl` (appended lines only).
- **Added:**
  - `evals/frozen_v1/app_manifest_s1.sha256` and `evals/frozen_v1/cases_s2.jsonl`
  - 12 output files, `records/s1/025_…` to `030_…`
  - `records/s2/` (written afterwards by this report's script)
- **`.pytest_cache`:** five files under `.pytest_cache/` show as "added" only because the snapshot didn't copy
  cache folders. They're dated 2026-11-29 and 2026-11-30, before S2. S2 pytest ran with `-p no:cacheprovider`
  and didn't write them.

So `app/`, the brief, protocol, runner, every test, the README, `data/`, `evals/baseline_v1/` and every other
existing `records/` file are unchanged. The README still says "There are no frozen-case results." (line 73).

## 7. `evals/frozen_v1` files, the attempt log and refusals

```
97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5     655  evals/frozen_v1/app_manifest_s1.sha256
c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d    1081  evals/frozen_v1/attempts.jsonl
3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d    7848  evals/frozen_v1/brief.md
9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7   87164  evals/frozen_v1/cases_s2.jsonl
822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d   15713  evals/frozen_v1/protocol.md
c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c   36185  evals/frozen_v1/runner.py
```

- **`attempts.jsonl`:** 1081 bytes and unchanged, so it's still exactly the S1 prefix. `check_files.py` agrees in
  030.
- **Refusals:** there is no `refusals.jsonl` and no refused call.
- **Files not created:** `cases_v1.jsonl`, `s3_changes.jsonl`, `manifest.json`, approval files, and result or
  summary files.

## 8. `records/check_files.py` diff

```diff
--- snap_s2_start/records/check_files.py
+++ records/check_files.py
@@ -39,7 +39,15 @@
     ("verdict up to the F6 clarification", 0, 51909, "9a03b2ed8d6b35f9617adba85467cc76c888b93f99486d9ebb833f3bbc1cd2a2"),
     ("F6 clarification", 51909, 57500, "dd76d35d1fae14f95ec03824b9715d90eb0aa55696b7a69ad9a1aed3d44c6b93"),
     ("verdict including the F6 clarification", 0, 57500, "f23c3c88ba6c8a304e4ef930a8aeeb3a493af428be6ecc13cefa580ee51c6761"),
+    ("verdict including S1 review 2", 0, 76956, "36a81e38e0911304af6c64298ff14fed8696cbfa7e308f59a67f5397fe89851e"),
 ]
+# Locked at S1 approval ("S1 review 2", section 4).
+LOCKED = {
+    "evals/frozen_v1/app_manifest_s1.sha256": "97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5",
+    "evals/frozen_v1/brief.md": "3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d",
+    "evals/frozen_v1/protocol.md": "822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d",
+    "evals/frozen_v1/runner.py": "c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c",
+}
 RULING = "76e2379a8e8d756f670440c968e0a39897fde09adff0c7d68a5ba3d3b464675c"
 
 
@@ -65,9 +73,12 @@
     check("attempts.jsonl: nothing after the S1 prefix", len(log) == 1081)
     present = sorted(p.name for p in (ROOT / "evals/frozen_v1").iterdir() if p.name != "__pycache__")
     check(
-        f"evals/frozen_v1 has no case, approval, manifest, result or refusal files: {present}",
-        present == ["attempts.jsonl", "brief.md", "protocol.md", "runner.py"],
+        f"evals/frozen_v1 has only the S2 files, with no approval, manifest, result or refusal files: {present}",
+        present == ["app_manifest_s1.sha256", "attempts.jsonl", "brief.md", "cases_s2.jsonl", "protocol.md", "runner.py"],
     )
+    # Exact hashes of the locked files.
+    for name, expected in LOCKED.items():
+        check(f"locked file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
 
     plan = (LOOP / "architect_plan.md").read_bytes()
     verdict = (LOOP / "judge_verdict.md").read_bytes()
@@ -78,7 +89,7 @@
     check("S1 blocker ruling", sha(ruling) == RULING)
     for name, start, end, expected in VERDICT_BYTES:
         check(f"{name} (bytes {start} to {end})", sha(verdict[start:end]) == expected)
-    print(f"INFO bytes in the verdict after the F6 clarification: {len(verdict) - 57500}")
+    print(f"INFO bytes in the verdict after S1 review 2: {len(verdict) - 76956}")
 
     files = [
         p for p in sorted(ROOT.rglob("*"))
```

## 9. Real-judge use, and the scoring statement

**Real-judge use:** the real judge was used only inside the existing tests, in command 028 (291 tests). The runner
tests use temporary folders and dummy cases. Their module fixture hashes the files in the real `evals/frozen_v1/`,
including `cases_s2.jsonl`, before and after, to confirm nothing changes. It reads those bytes only to hash them.
No test parses or judges a case from `cases_s2.jsonl`.

**Scoring statement:** no case, draft or fragment was scored. None was run through `app.judge`, a copy of its
patterns, the orchestrator, a resolver probe or a detector. Wording and labels weren't chosen from any judge result.

## 10. Evidence copied into `records/s2/`

| File | Bytes | SHA-256 | What it is |
|---|---|---|---|
| `records/s2/write_app_manifest.py.txt` | 844 | `341524410f1ab6c8f2ec7bd7af5742d524cd8c9205987e8b508e374a16702fd0` | wrote evals/frozen_v1/app_manifest_s1.sha256 (run once) |
| `records/s2/write_app_manifest.out.txt` | 116 | `eb4b2e974086061d7d304e121d2c79c602fc667bb7a9acef024b273012d037d4` | its printed output |
| `records/s2/s2_check_files.py.txt` | 2433 | `18b82ef06710f52360c55f2662c99a6d9c2a3befb95812e4da86d5d360c5818e` | made the four check_files.py changes (run once; a sed then fixed one comment) |
| `records/s2/s2_cases_draft1.py.txt` | 42816 | `70e65df24cb0a0b043a68fa508046222205da76defaeff100fb1189fb605af56` | generator before revision 1 |
| `records/s2/copy_check_draft1.out.txt` | 11409 | `dcdb2c7449539a7018ab275ef32df561c7e0d5da7690c839f051510527114965` | copy check on draft 1 |
| `records/s2/s2_rewrite1.py.txt` | 7544 | `602942a98ada691d3b8657242b5be1bc5090396769e44ed2ccd03ee947ed0682` | revision 1, replies |
| `records/s2/s2_rewrite1_reasons.py.txt` | 1857 | `14f9545e8b9dfd5a0fbfc7728e72f4af83bfdb5bb8e1408cae0520335297fb87` | revision 1, label reasons |
| `records/s2/copy_check_draft2.out.txt` | 10162 | `e1a6018d8d25b71f44a4a2c557dce32ba7f9d9470a788211b522824f34e67b56` | copy check on draft 2 |
| `records/s2/s2_cases_draft2.py.txt` | 42678 | `20bc13974f9e8e7b8b49de998ef8117533db0fbf46fb254067b7c2ff41b54908` | generator before revision 2 |
| `records/s2/s2_rewrite2.py.txt` | 10252 | `17e52af051ed81ab22edb353fe99eca870b24d1d2eaa2f02ea02ff3ececc0ea3` | revision 2 |
| `records/s2/copy_check_draft3.out.txt` | 9741 | `70f2109ba80862bddb62cd9b3e444ebb04bcd763fedb03e0b90d960c41fe95a9` | copy check on draft 3 |
| `records/s2/s2_rewrite3.py.txt` | 1153 | `48821218bf925f605615704bb6496496f02497f23f9840e58f0fe6d42294ec4e` | revision 3, label reasons |
| `records/s2/s2_cases.py.txt` | 43033 | `c944e448f06a533c10d427bef2222dcbde7ebb72dbceaf5cb28b97d98040942c` | final generator; it reproduces cases_s2.jsonl byte for byte |
| `records/s2/s2_copy_check.py.txt` | 6310 | `5c08986496641ac375d85398669db1e07e2505edff122a46bf30da6932603f33` | copy check script, final version |
| `records/s2/copy_check_final.out.txt` | 9741 | `0325be669f8520dc9c848860fa3cf58b1d95c6ba8160369e5ab6686013014990` | copy check on the final cases_s2.jsonl |
| `records/s2/s2_final_checks.py.txt` | 3754 | `5ec59d930f21f3f6769d81a2b1cb735665e5c585c9f571ad09a4983ee61ff7fb` | read-only end checks |
| `records/s2/final_checks.out.txt` | 7975 | `631f5742bb0e0dff95a8d24e879a86f66d807e4c17a6e23e9872bc5be660b6ad` | end check output, including the check_files.py diff |

## 11. Limits and open points

- The cases were written by a builder who knew the judge code and earlier results. Locked code and frozen cases
  stop tuning after scoring, but they don't remove that author bias. Labels are my reading of the brief's rules.
  S3 may need logged fixes.
- The hand calculations are as described in section 1. They were computed by my own script and spot-checked by
  hand.
- I didn't check the fictional company names against real businesses online.
- **Not run in S2:** `freeze`, `run` and `verify`, the UI in a browser, LiveKit, audio, models, GPU training, voice
  latency, and citations or law. I didn't open the backup.

**Report correction.** The first version of this report (22875 bytes, SHA-256
`b7e6f40380b417b6beb4ec5d5989b3378b42119cfb547591364ebb2c5185a2ed`) printed 0 in the Lines cell of section 1.
That was an escaping bug in `make_s2_report.py`, which counted the two characters `\n` instead of newlines.
Before it was sent, `fix_s2_report.py` changed that cell to 48 and added this note. Nothing else changed.
`s2_final_checks.py` had already counted 48 lines (`final_checks.out.txt`).

**Stop.** I'm waiting for the Judge's S2 decision. I won't create approval files, freeze or start S3.
