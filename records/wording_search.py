"""List every use of a removed or restricted term. Reads files only; a person must review each match.

    python -I -B records/wording_search.py

It skips `evals/baseline_v1/` (old labels are kept there as a record), `records/` (saved evidence,
and this list of terms), `data/`, the attempt log and cache folders.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIPPED = ("evals/baseline_v1/", "records/", "data/", "evals/frozen_v1/attempts.jsonl")
TERMS = re.compile(
    r"non-circular|\bood|out-of-distribution|generali[sz]|calibrat|caller auth|authenticat|sub-?500|"
    r"<\s*50\s?ms|500\s?ms|un-hacked|zero[- ]drift|drift|zero mocked|llm-as-judge|fine-?tun|tier[ -]?[12]\b|"
    r"4-tier|four-tier|exact jd|paper-backed|research backing|scorecard|honest|final-speech|live verification|"
    r"semantic[ _]eou|vram|unseen|\bblind|held-out|independent|\bsecure|\bblocked|\bblocks\b|real-?time|"
    r"voice-first|tested barge|single run|scored run|first run|only attempt|one attempt|verified|"
    r"ticket|transferr?ing|\blogged",
    re.IGNORECASE,
)


def main() -> int:
    for path in sorted(ROOT.rglob("*")):
        name = path.relative_to(ROOT).as_posix()
        if not path.is_file() or name.startswith(SKIPPED) or re.search(r"__pycache__|\.pytest_cache|\.venv|node_modules", name):
            continue
        for number, line in enumerate(path.read_bytes().decode("utf-8").split("\n"), start=1):
            found = sorted({m.group(0).lower() for m in TERMS.finditer(line)})
            if found:
                print(f"{name}:{number}: {found}: {line.strip()[:160]}".encode("ascii", "backslashreplace").decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
