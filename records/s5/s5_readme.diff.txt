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
