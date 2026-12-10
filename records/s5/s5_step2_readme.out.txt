README.md 8429 f61883123f7f0bbf8d7c7cd4809ea37eb9538da2b24fa9902958420b9d616892 -> 11998 41609c5bb6c96cbd5b84011bc451cd031c508bcc62d27021c58d8deb414c9b46
removed block:
### Frozen cases: no results

There are no frozen-case results. [brief.md](evals/frozen_v1/brief.md) and
[protocol.md](evals/frozen_v1/protocol.md) set the rules. Don't run `evals/frozen_v1/runner.py`,
even with `--help`: the protocol lists the only calls allowed at each stage.

Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, before the judge was loaded or any case was read. It scored nothing, and its log is published.

The log is [attempts.jsonl](evals/frozen_v1/attempts.jsonl).
