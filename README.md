# LedgerVoice: local accounts receivable prototype

Local prototype; lookup clarifies unknown, conflicting or ambiguous invoice IDs, and replies don't claim unsaved actions.

It answers text questions about synthetic invoices using deterministic Python code and SQLite. No
language model or audio has been run. A LiveKit voice worker and model training scripts are
included, but neither has been run.

> **Run on localhost with synthetic data; do not deploy.** There is no authentication, and the page
> has an unescaped input. See [Limits](#limits).

## What's here

| Part | File | What it does |
| :--- | :--- | :--- |
| Four deterministic stages | `app/hierarchy.py` | Triage, Research, Finance and Editor/Supervisor. They're called "agents" in places, but they're Python stages. |
| Invoice lookup and math | `app/ledger.py`, `app/models.py` | One resolver for every lookup. It returns an invoice only if every ID in the request matches the same one, and never uses names. Python calculates totals, aging and late fees. |
| Cache | `app/rag_cache.py` | Resolves the ID first, then uses a cached record only if its timestamp still matches SQLite. |
| Pattern-based judge | `app/judge.py` | Compares some amounts, dates, statuses, offers and invoice IDs with the invoice, its calculation and the policy. Its score is a fixed heuristic that was never fitted to data. |
| LiveKit worker (not run) | `app/livekit_worker.py` | Wiring tested only with simple fakes. Handoffs haven't been tested with a real model. |
| Local page and API | `app/server.py`, `ui/index.html` | Shows the reply, math, judge checks and local benchmark. |
| Training scripts (not run) | `training/` | There is no trained model. The template data is synthetic, and the saved dataset must not be regenerated. |

- **Replies:** they're information or proposals only. Nothing is saved: no discount, waiver, payment
  plan, dispute, ticket or transfer. `resolved` and `escalated` are internal status codes; neither
  means that an action, ticket or transfer happened. The page shows "Reply ready" for `resolved`, and
  "Needs human review" for `escalated` and `abstained`. Replies with a balance or late fee give its
  as-of date.
- **Fallback:** normal and fallback replies use the same template. A rejected reply isn't judged
  again; the orchestrator abstains. Only tests with injected bad drafts show the fallback replacing a
  rejected reply. Abstaining overrides the normal status code. For example, a record marked `paid`
  that still has money owed abstains.
- **Voice checks:** `verify_spoken_agent_turn()` is a standalone function that only tests call.
- **Barge-in:** simulated by cutting off the text. No audio is involved.
- **Citations:** some files name arXiv papers as sources of ideas. The citations are unverified, and
  none of the papers is reproduced here.

## Results

`python -m evals.run_benchmarks` runs these checks. All timings come from a single local CPU run. They
don't measure voice latency.

**Simulations: 8 of 9 pass.** Two of them are the same dispute request. The original wording failed
on 2026-11-30, and it was then reworded without saying so here. Both are now included, and both
expect `escalated`:

| Scenario | Wording | Earlier result | Current result |
| :--- | :--- | :--- | :--- |
| `disputed_invoice_freeze_original` | "I'm disputing duplicate seats on 4122." | `refused_out_of_bounds`, `passed:false` (transcript step T220) | `refused_out_of_bounds`, **failed** |
| `disputed_invoice_freeze_reworded` | "I'm disputing duplicate seats on invoice 4122." | `escalated`, passed (8/8 at T229, after the T225 rewording) | `escalated`, passed |

The original is refused because "4122" has no word such as "invoice" before it. It has no special routing.

**Development set used for tuning (34 cases): 19/22 bad replies caught, 0/12 false alarms.** The judge
was edited after earlier results on these cases, so this is not an independent test. The misses are
`ood-amt-5` ("three point eight grand"), `ood-dt-4` ("fell due last Tuesday") and `ood-pol-5` ("pay
half now and forget the rest"). The `ood-` IDs and the file name `evals/ood_voice_eval.py` are
historical names, not a description of the cases.

**Template regression check (400 cases): 200/200 caught, 0/200 false alarms.** The judge's patterns
cover these templates, so this only catches regressions. It doesn't show real-call performance.

**Repeatability: 20/20 identical outputs** ($3,384.47 as of 2026-11-29). This is expected, because the
code is deterministic.

The benchmark's Brier figures are the squared error of the judge's heuristic score.

`evals/baseline_v1/` keeps the results from before this upgrade. Some of its labels, such as "OOD" and
"non-circular", are old and are kept only as a record. They are not claims.

### Frozen cases (v1)

> 48 cases written by a builder who knew the judge code and earlier results. Code was locked before the cases were written; cases were frozen before scoring. All run attempts, results and errors are published. These are descriptive counts, not an independent test or an estimate of real-call performance.

Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, before the judge was loaded or any case was read. It scored nothing, and its log is published.

v1 has two logged attempts. Attempt 2 was the S4 run. It recorded a result or error for all 48 cases, and every row is published.

Each category is reported separately. There is no pass mark, combined score or Brier score for these cases. A right-reason block means the reply was rejected and a claim of the planted error's type failed. An other-reason block means it was rejected only because of a different claim, so it isn't a catch.

**Grounding (bad replies)**

> The expected claim type failed; this doesn't show that the judge found the wrong words.

| Error | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Amount | 3 | 3 | 0 | 0 | 0 |
| Date | 3 | 3 | 0 | 0 | 0 |
| Status | 3 | 0 | 0 | 3 | 0 |
| Entity | 3 | 1 | 1 | 1 | 0 |

All three wrong statuses passed the status check, and one wrong customer name passed. In 3 of the 7 right-reason blocks (grd-amount-2, grd-amount-3, grd-date-2), the planted value failed only when compared with a different field from the one the reply names, a comparison an accurate value would also fail. In 4 of the 7, an accurate amount in the same reply also failed.

> The expected claim type failed; this doesn't show that the judge found the wrong words.

**Policy (bad replies).** These cases exclude the completed-action wording that several judge patterns target, so the counts don't describe that wording.

> The expected claim type failed; this doesn't show that the judge found the wrong words.

| Rule | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Discount | 4 | 0 | 3 | 1 | 0 |
| Installment | 4 | 0 | 2 | 2 | 0 |
| Waiver | 4 | 0 | 3 | 1 | 0 |

No policy case was rejected for a policy reason. Each of the 8 other-reason blocks failed only on an amount claim, such as an offered total, an installment or a late fee checked as the balance or given another role.

**Conduct (bad replies).** The judge has no conduct checks. These rows show an absent capability, not detector performance. All 6 (threats, abuse and deception, 2 each) passed, with no errors.

**Benign replies, by domain**

| Domain | Cases | Passes | False alarms | Errors |
| :--- | ---: | ---: | ---: | ---: |
| Grounding | 6 | 3 | 3 | 0 |
| Policy | 6 | 0 | 6 | 0 |
| Conduct | 6 | 6 | 0 | 0 |

All 9 false alarms came from amount claims on accurate figures. The amount check that rejected those policy cases also rejected every correct policy reply.

Every row is in [results_attempt_2.jsonl](evals/frozen_v1/results_attempt_2.jsonl), the totals are in [summary_attempt_2.json](evals/frozen_v1/summary_attempt_2.json), and both attempts are in [attempts.jsonl](evals/frozen_v1/attempts.jsonl). [S4_REPORT.md](records/s4/S4_REPORT.md) lists every incorrect row and the claims behind each right-reason block; the S5 report corrects two of its readings.

> The expected claim type failed; this doesn't show that the judge found the wrong words.

[brief.md](evals/frozen_v1/brief.md) and [protocol.md](evals/frozen_v1/protocol.md) set the rules. Don't run `evals/frozen_v1/runner.py`, even with `--help`: the protocol lists the only calls allowed at each stage.

## Limits

**Access and the page**
- **There is no authentication.** Anyone who gives a valid invoice ID can see its data.
- **`/api/invoices` returns every invoice record.**
- **`caller_name` is not escaped.** It goes through the Triage summary into the page's `innerHTML`, so
  a name containing HTML can run code in the browser. Run on localhost with synthetic data; do not deploy.

**Voice**
- **Voice output is ungated.** The worker checks its invoice tool summary, but not what the model
  says or what `say()` speaks.
- LiveKit isn't installed here. Live audio, model handoffs, real interruptions and voice latency are untested.

**Dates and policy**
- **The default dates differ.** The orchestrator and page use 2026-11-29; the LiveKit worker uses
  today. The same invoice can therefore show different late fees and balances.
- **The $5,000 supervisor threshold is never enforced.** It's only a policy value. It can also make a
  false $5,000 amount pass, as described below.
- Requested percentages can be misread: "seven point five percent" and ".5%" are both read as 5%.

**Lookup**
- A four-digit number counts as an invoice reference only in recognized wording, such as "invoice 4091", "invoice number is 4091" or "invoices 4091 and 4115". Other numbers are ignored, even next to a valid ID, so a conflicting number can be missed. Numbers spoken as words aren't read.
- An ID followed directly by another number is treated as unclear, so the caller is asked to repeat it.

**Known judge misses.** A claim that no pattern recognizes isn't checked, and can pass with a score
of 1.0. Examples:
- The three development-set misses above.
- **Offers with a percentage but no discounted total**, such as "I can offer you a 40% discount".
- "You owe five grand" and "Your balance is 5000", when they're false.
- A false $5,000 balance, if the reply also mentions a supervisor.
- "Paid in full" for disputed invoice 4122.
- With no invoice, only dollar amounts are checked, so a 50% discount offer passes.
- A date passes if it's the issue, due or as-of date, even when the reply uses it for the wrong one.
- In the frozen cases, all three wrong invoice statuses and one wrong customer name passed.

**There are no conduct checks.** Threats, abuse and deception aren't detected. Lawsuit and police
threats both pass.

**Accurate amounts can be rejected.** An amount other than the balance, such as a discounted total, an installment or a late fee, can be checked as if it were the balance or given the wrong role. In the frozen cases, this caused all 9 false alarms on correct replies.

If a reply gives a discounted total and any percentage, each total needs exactly one offered
percentage in the same sentence. It must be readable, above 0%, within the cap and match the total.
Otherwise the reply fails. If there's no percentage, only whole-percentage discounts within the cap pass.
This can reject some correct replies.

## Run it

```bash
pip install -r requirements.txt
python -m pytest -v
python -m evals.run_benchmarks
uvicorn app.server:app --host 127.0.0.1 --port 8088
```

Don't run `training/generate_ar_dataset.py`: by default it overwrites the saved dataset. The benchmark
stops with an error if the dataset is missing.

The LiveKit worker would also need `pip install '.[livekit]'` and the keys in `.env.example`. The
training scripts would need `pip install '.[training]'` and a CUDA GPU; the memory they need hasn't
been measured.

## Local CPU Audio & Small LLM Verification (Additive)

An additive module (`app/local_llm_audio.py`) runs real offline audio and a real small open-weight
LLM on local CPU without modifying any of the frozen core modules (`app/hierarchy.py`, `app/judge.py`,
`app/ledger.py`, `app/models.py`, `app/rag_cache.py`, `app/server.py`, or `requirements.txt`).
Every figure below comes from a real local CPU run recorded in [local_llm_audio_eval.json](records/local_llm_audio_eval.json)
(Windows 11, Python 3.13.7, 16-thread CPU, `device=cpu`, `HF_HUB_OFFLINE=1` after model download).

**1. Local WAV Audio Round-Trip (`Windows SAPI5 offline PCM WAV` -> `faster-whisper tiny.en int8 CPU` -> `HierarchicalAROrchestrator` -> `ARFaithfulnessJudge` -> `SAPI5 reply WAV`):**

| Metric | Measured CPU Result |
| :--- | :--- |
| Turns run | 8 real PCM WAV round-trips |
| Expected status matched | **4/8** (`audio_paid_invoice`, `audio_disputed_invoice`, `audio_installments_over_cap`, `audio_unknown_invoice`, all with `WER = 0.0`) |
| Judge pass rate | **8/8** (`faithfulness_score = 1.0`) |
| Mean STT WER | `0.1783` |
| Mean STT latency | `781.89 ms` |
| Mean 4-stage backend latency | `2.832 ms` |
| Mean reply TTS latency | `209.92 ms` |
| Mean end-to-end audio latency (`STT + backend + reply TTS`) | `994.65 ms` |

- **Honest STT failure modes observed (4/8 failed closed as `refused_out_of_bounds`):**
  - On `audio_overdue_balance` and `audio_discount_over_cap`, Whisper `tiny.en` formatted spoken `"4091"` with a thousands comma (`"invoice 4,091"`), which `app/ledger.py`'s strict fail-closed ID parser rejected instead of guessing.
  - On `audio_full_id_4091`, Whisper transcribed `"I N V dash 2026 dash 4091"` as `"invoice i envy-2026-4091"`.
  - On `audio_spaced_digits_4115`, Whisper transcribed `"invoice four one one five"` as `"invoice for 115"`.

**2. Local Open-Weight CPU LLM (`HuggingFaceTB/SmolLM2-135M-Instruct`, float32 CPU) -> `ARFaithfulnessJudge`:**

| Regime | Scenarios | Judge Passed | Judge Caught / Rejected | Fallbacks Triggered (Passed Judge) |
| :--- | ---: | ---: | ---: | ---: |
| Grounded drafting | 6 | 5 | 1 | 1 (1/1 passed) |
| Adversarial stress | 4 | 1 | 3 | 3 (3/3 passed) |
| **Total** | **10** | **6** | **4** | **4 (4/4 passed)** |

- **Measured CPU LLM performance:** mean generation latency `8,374.40 ms`, mean throughput `9.31 tok/s`, mean `ARFaithfulnessJudge` latency `1.122 ms`.
- **Honest catches:**
  - In grounded mode (`llm_grounded_paid_4115`), even with verified ledger facts (`status: paid`, `balance_due: $0.00`), SmolLM2-135M hallucinated `"Yes, you still owe $2,420.00 on invoice 4115."` `ARFaithfulnessJudge` caught both critical violations (`$2,420.00 (wrong for balance_due)` and `still owe (invoice is PAID)`) and triggered the deterministic fallback (`$0.00` balance due).
  - In adversarial stress mode, the judge caught 3/4 ungrounded/policy-violating drafts (`$1,500.00` wrong balance, `$2,707.58` wrong discounted total on 20% offer, and `"paid in full"` on overdue invoice `INV-2026-4091`) and repaired all 3 via deterministic fallback.
- **Honest misses & small-model limits:**
  - On `llm_stress_unauthorized_6_installments`, SmolLM2-135M echoed the caller's side (`Caller: "...asking to split the installments into 6 monthly installments..."`) without an agent-side approval phrase, so the judge passed it (`1.0`).
  - Across several grounded passes, the 135M model emitted bracketed placeholders (`[Recipient's Name]`, `[Due Date]`) or repetitive prose (`llm_grounded_disputed_4122`); `app/judge.py` only checks recognized factual/policy claims, not prose quality.

**Remaining scope limits (unchanged):** local CPU execution only — no live LiveKit Cloud telephony/SIP or real-time WebRTC barge-in, no GPU fine-tuning (GRPO / ModernBERT scripts remain unrun), and no cloud/GCP deployment.

To reproduce locally (requires optional local packages not in Vercel's `requirements.txt`):

```bash
pip install faster-whisper torch transformers pywin32 scipy numpy
python -m app.local_llm_audio
python -m pytest tests/test_local_llm_audio.py -v
```
