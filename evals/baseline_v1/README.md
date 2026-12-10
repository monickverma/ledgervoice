# Baseline v1 (before the plan v2 upgrade)

Saved on 2026-12-01, before any plan v2 edit. Never overwrite these files or use them for tuning.

- `project_manifest_before.sha256`: one `<sha256>  <path>` line for each of the 21 project files. It skips `.venv`, `node_modules`, `__pycache__` and `.pytest_cache`. This file's SHA-256 is `463727fcad01dce12e5d1052f8b906c4f414f3990f228fb8df4b38414a446d5f`, the same as the backup manifest.
- `dev34_rows.jsonl`: the 34 cases used to tune the judge. They are not independent results.
- `template400_rows.jsonl`: the 400 template cases from `data/ar_judge_dataset.jsonl`. The dataset was not regenerated.
- `simulation_rows.jsonl`: the 8 caller simulations, with each full request and response. `disputed_invoice_freeze` uses the reworded input. Its original wording failed at transcript step T220 and is not in this baseline.
- `summary.json`: counts and environment from the capture run.
- `pytest_before.txt` and `benchmarks_before.json`: output from `python -B -m pytest -v -p no:cacheprovider` and `python -B -m evals.run_benchmarks`. The benchmark labels are the old ones, including "OOD" and "non-circular"; they are kept as a record and are not claims.
- `capture_rows.py`: the capture script.

Everything ran in a scratch copy with the same hashes as the project. Neither copy changed during the runs. Call IDs, latencies and measured times vary from run to run.
