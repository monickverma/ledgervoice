# Protocol for the 48 cases (v1)

Written in S1, before any case exists. It follows approved plan v2, the Judge's changes J1-J14 and
a-d, and the S1 blocker ruling. If this file disagrees with them, stop and ask; they take precedence.

## Attempt 1

> Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, before the judge was loaded or any case was read. It scored nothing, and its log is published.

Use this only while the S1 prefix is intact and no evidence contradicts it. The **S1 prefix** is the
first 1081 bytes of `attempts.jsonl`. Their SHA-256 must always be
`c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d`. Running that command in S1 broke
the stage order. Its original exit code and output were not captured.

Never edit, move, rename, replace or delete `attempts.jsonl`. Only an approved `run` may add to it.
Publish the whole file. If there's any sign of another v1 run, a score, or a case written before S2,
stop and ask for a new ruling.

## Stages

Each stage ends with a report and a stop. Continue only after the Judge's approval is passed on.
Silence isn't approval.

| Stage | Work | Commands allowed on the real runner |
|---|---|---|
| S1 | Code, text corrections, brief, protocol, runner tested on dummy rows. **No cases.** | `app-manifest` |
| S2 | Write the cases and labels. Keep `cases_s2.jsonl` and its hash. No scoring, and no freezing. | also `validate`, `check-math` |
| S3 | Make any logged fixes, then freeze. Don't run the cases. | also one `freeze`, after its approval is published |
| S4 | Run the cases. Don't put results in any documentation. | one `run`, after its approval is published; `verify 2` after a completed run |
| S5 | Documentation, full tests and benchmark. | none of its own |

"Also" means in addition to the S1 commands. Nothing else is allowed, including `--help` and trial
calls. Don't call `freeze`, `run_attempt`, `score_case` or `load_judge` directly on the real folder
or real cases. Command-line tests must use a copied runner in a temporary project. If a `freeze` or
`run` call fails, stop and report it. A retry needs the Judge's approval.

**Lock.** The `app/` lock starts when the Judge approves S1 and records the hashes: relative paths,
raw bytes, no `__pycache__`. An `app/` change after that retires v1 as "not frozen". Keep and publish
v1 and all its attempts. A replacement needs a new version, new cases and Judge approval.

After S1 approval, the brief, protocol and runner can change only with the Judge's written approval
before the freeze, and never after it.

**Before S4,** no `app.judge` code or copied pattern may run on a case. The ledger-math cross-check
(`check-math`) is allowed. Report every mismatch, and never relabel a case without reporting it.

**S3 fixes.** Keep `cases_s2.jsonl` unchanged. Copy it to `cases_v1.jsonl` and make fixes only there.
For each fix, add one line to `s3_changes.jsonl` with only `case_id`, `kind` (`rule`, `label`,
`fixture` or `clarity`) and `reason`. Leave that file empty if there are no fixes. Never change a case
because of its difficulty or the result you expect. Cases can't be added, removed or reordered. The
runner checks that the changed cases match the logged ones. It can't check the reasons.

Tests, benchmarks and the UI never score these cases. Never tune the judge on them.

## Approval files

The Judge publishes each file's exact contents and SHA-256 in the verdict: the freeze approval with
S2 approval, and the attempt-2 approval with S3 approval. Copy them exactly into
`evals/frozen_v1/`. Never create one earlier or generate one. A rerun needs a new ruling and a new
file. These files prevent mistakes, not forgery. The approval itself is the record in the verdict,
and the Judge compares it with the files used.

The bytes must be exactly
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"` in UTF-8, with
exactly these fields:

- `approval_freeze.json`: `version` "v1", `command` "freeze", `app_manifest_sha256`,
  `cases_s2_sha256`, `attempts_log_sha256`
- `approval_attempt_N.json`: `version` "v1", `command` "run", `attempt` (the integer N),
  `manifest_sha256`, `attempts_log_sha256` (the whole log just before attempt N)

## Strict JSON lines

The runner reads the cases, change log, attempt log and results strictly. A key repeated in the same
object, at any depth, is an error. So is any number that isn't finite: `NaN`, `Infinity`, `-Infinity`,
or an overflow such as `1e999`. Case validation also checks the loaded cases for non-finite numbers
anywhere. In `freeze`, these errors are refusals.

## Freeze (S3)

`app_manifest_s1.sha256` must be the exact `app-manifest` output that the Judge records at S1.
It's saved only after S1 is approved. `freeze` checks, in this order:

1. Every hash argument is 64 lowercase hex characters.
2. `attempts.jsonl` is exactly the 1081-byte S1 prefix.
3. `approval_freeze.json` has the exact bytes, and matches its hash, the arguments and the log.
4. There is no `manifest.json`, `results_attempt_*` or `summary_attempt_*`.
5. The saved app manifest matches its hash and the current `app/` files. `cases_s2.jsonl` matches its hash.
6. The cases are valid, the hand calculations match the ledger math, and every change is logged.

It then creates `manifest.json`, which must not already exist. The manifest records:
- versions of Python (and its implementation), pydantic and pydantic-core
- hashes of every `app/` file, the brief, the protocol, the runner, the app manifest, both case
  files, the change log and `approval_freeze.json`
- hashes of each case and of its invoice, policy and as-of date
- the S1 prefix's length and hash, and which cases changed in S3

Any error in `freeze` is a refusal.

## Run (S4)

Attempt N is 1 plus the number of `started` events, and must be at least 2. The S4 run is attempt 2.

1. **Before `started`:** check the hash arguments, the S1 prefix, every log line, N, the approval (N,
   the manifest hash and the whole-log hash), and that `manifest.json` exists and matches its hash.
   A failure here is a refusal and doesn't use an attempt number.
2. Log `started` with the approval hash. **From here, any failure counts as an attempt.**
3. Check everything in the manifest: file, case and fixture hashes, versions and the S1 prefix. The
   cases must also be valid. Log `checks_passed`.
4. Only now load the judge. The runner ignores old bytecode and checks that the judge came from this
   project. It calls `ARFaithfulnessJudge.evaluate` directly, with each case's own invoice, policy
   and date, plus a calculation made from them. It never opens the project database.
5. Create `results_attempt_N.jsonl`, which must not already exist. Flush each row to disk.
6. Repeat step 3's checks, but don't log `checks_passed` again. Then recompute the totals from the
   saved rows, create `summary_attempt_N.json`, and log `completed` with both files' hashes.

If judging a case raises an error, its row is recorded as an incorrect error and the run continues.
An abort or crash stops the run. The runner logs `aborted` where it can; a killed process may leave only
`started`. Keep every file, stop and report it. Publish every attempt.

`verify N` makes these checks in order, and stops at the first failure:

1. The S1 prefix is intact, and every log line is valid.
2. Attempt N's events are exactly `started`, `checks_passed` and `completed`, in that order.
3. `manifest.json` matches `manifest_sha256` in `started`, and `cases_v1.jsonl` matches its hash in
   the manifest.
4. The results and summary files match their hashes in `completed`.
5. The summary recomputed from the saved rows is the same as the saved one.

It's read-only. It never loads the judge, doesn't need the recorded Python or package versions, and
doesn't log refusals. Report every `verify` call and its exit code, including failures.

## Refusals

A failed check before `started`, or any error in `freeze`, adds one flushed line to the append-only
`refusals.jsonl`: time, command, arguments and reason. A refusal doesn't change `attempts.jsonl`,
load the judge or use an attempt number. On the command line, it exits with code 1. Argument-parser
errors exit with code 2 and write nothing. If `refusals.jsonl` exists, publish it. Report every refusal.

## Outcomes

| Label | What happened | Outcome | Correct? |
|---|---|---|---|
| FAIL | rejected, and the expected claim type has a failed critical claim | `right_reason_block` | yes |
| FAIL | rejected for any other reason | `other_reason_block` | no; not a catch |
| FAIL | passed | `miss` | no |
| PASS | passed | `pass` | yes |
| PASS | rejected | `false_alarm` | no |
| any | an error | `error` | no |

Only the claim **type** is compared. A `right_reason_block` doesn't show that the judge found the
wrong words, and other claim types may also have failed. Each row therefore keeps the full verdict
except its timing, every claim and all failed claim types. The expected claim types are set before S4.

## Reporting

- Require 48 unique rows in case order. Check each row against its case, and recompute every total.
- Report grounding, policy and conduct separately, and benign results by domain. Report
  right-reason blocks, other-reason blocks, misses and errors separately. Count benign errors
  separately from false alarms.
- List every row that isn't correct. Publish every row, attempt and refusal.
- **Right-reason blocks:** for each one, the S4 report must show every failed claim of the expected
  type beside `label_reason`, and say whether it's about the planted error. This never changes an
  outcome or total. Wherever a right-reason count is published, add this exact sentence and follow
  "Publishing right-reason counts" below:

  > The expected claim type failed; this doesn't show that the judge found the wrong words.

- Don't give a pass mark, combined headline number or Brier score.
- **Policy:** say that these cases exclude the completed-action wording several judge patterns
  target, so the counts don't describe that wording.
- **Conduct:** report an absent capability, not detector performance. The judge has no conduct
  checks, so a conduct case has no expected claim type, and a block can only be for another reason.

## Publishing right-reason counts

The sentence is:

> The expected claim type failed; this doesn't show that the judge found the wrong words.

`summarize()` always writes it into the summary as `right_reason_note`, even when every count is 0.
`verify` checks it by recomputing the summary.

**What counts:** any number, fraction, percentage, chart or stated total of `right_reason_block` outcomes, including 0. This also covers any number that includes them under another name, such as "caught" or "correct". It applies to the 48-case results in project files, the README, the UI, reports, saved command output, application materials and messages to anyone outside this review.

**Where the sentence goes:**
- **Summary file, and full copies or saved output of it:** `right_reason_note` is enough. An excerpt or rewritten version must include the sentence.
- **Everywhere else:** put the exact sentence directly before or after the sentence, table, list or chart with the count, in the same section. A link, footnote or tooltip isn't enough. One copy can cover several counts only if they're together in the same table, list or chart.
- **Per-case rows:** one row isn't a count. `results_attempt_N.jsonl` stays unchanged and doesn't need the note. If rows with the `right_reason_block` outcome, or a list of those cases, are shown anywhere else, put the sentence directly before or after that table or list. This applies even if no count is given, and includes the S4 report's list. If text links to the results file, put the sentence beside the link.
- **Not covered:** definitions, code, and tests on dummy rows or stub results.

The sentence doesn't replace the other required wording or allow any result claim before S4 is approved.

## Wording

Use this only if this protocol is followed:

> 48 cases written by a builder who knew the judge code and earlier results. Code was locked before the cases were written; cases were frozen before scoring. All run attempts, results and errors are published. These are descriptive counts, not an independent test or an estimate of real-call performance.

Don't make any result claim before S4 is approved. Put the attempt-1 statement next to this wording wherever
results appear. After S4 is approved, also add the next statement, but only if attempt 2 completed,
`verify 2` passed, all 48 rows are present, and the log has exactly two `started` events:

> v1 has two logged attempts. Attempt 2 was the S4 run. It recorded a result or error for all 48 cases, and every row is published.

If attempt 2 aborts, or any other attempt starts, don't use that statement. Ask the Judge for new
wording. Never describe v1 as having one run or only one attempt, or attempt 2 as the first run, even
if attempt 2 scores every case. Apart from the required "not an independent test", don't call the cases
non-circular, unseen, blind, independent, held-out or out-of-distribution, or say they show generalization.

## Command records and real-judge use

Every report after the S1 blocker ruling must include:

- **Every command that ran project code, tests or the runner:** the exact command, folder, UTC start
  time and real exit code, plus the paths and SHA-256s of the saved stdout and stderr. Don't discard
  output, or use a pipe that could hide the exit code. If any of this is missing for an earlier
  command, say "not captured". Don't rerun it or guess. `records/record_command.py` saves all of this.
- **The run history:** all `evals/frozen_v1/` files and hashes, every log event, the S1 prefix check,
  all refusals and approvals used (or "none"), and every `freeze` or `run` call.
- **Real-judge use:** every use on text outside the existing suites, or "none".

Until S4, use the real judge only in the existing project tests, the J1 development, template and
simulation comparisons, the benchmark, and the runner's one-row interface test. Don't make any
more ad-hoc probes. Report any judge text added to the tests.

The real judge was used on ad-hoc text before S2, outside J9's listed checks:

- **Before the plan v2 order:** 4 probe texts. The first try stopped with an import error before any text was evaluated. The second try ran on the original code, and all four texts were evaluated. The first try's exit code wasn't captured.
- **During the U1 work in S1:** 16 orchestrator turns and 21 direct judge calls, all run three times.
  The Judge ruled that this was a process deviation.
- **During the S1 README work:** 9 known-miss probes, run once. The Judge ruled that this replay was a
  process deviation.

The builder found the first two groups only after the S1 blocker ruling, while preparing the S1
report. The first group's failed try was missing from report v2, and the master found it afterwards.
S1_REPORT_v3.md lists the builder's probes. None of them is an evaluation result or a v1 case, and
the 9 known-miss probes must not change `app/`.

**Don't copy or paraphrase** any of these: the 34 development cases; the 400 template cases and their templates; the simulations; the text in any project test, including its dummy rows; the verdict's examples; any utterance or reply text from an ad-hoc judge or orchestrator probe before S2, including failed tries, and every reply or worker summary those probes produced; or any line in `records/s1/reviewer_exclusions.jsonl`, or any reply produced from it. S1_REPORT_v3.md lists the builder's probes.
