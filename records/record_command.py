"""Run one command and save its evidence. There is no pipe, so the exit code is the command's own.

    python -I -B records/record_command.py LABEL COMMAND [ARGUMENT ...]

The command runs in the project folder. Each run creates new stdout and stderr files in `records/s1/`
and adds one line to `records/s1/commands.jsonl`. Nothing is overwritten.
"""

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "records" / "s1"


def main() -> int:
    label, command = sys.argv[1], sys.argv[2:]
    OUT.mkdir(parents=True, exist_ok=True)
    number = 1 + sum(1 for _ in OUT.glob("*.stdout.txt"))
    stdout, stderr = (OUT / f"{number:03d}_{label}.{kind}.txt" for kind in ("stdout", "stderr"))
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    exit_code, error = None, None
    with stdout.open("xb") as out, stderr.open("xb") as err:
        try:
            exit_code = subprocess.run(command, cwd=ROOT, stdout=out, stderr=err, check=False).returncode
        except BaseException as exc:  # record it even if the command couldn't start or was interrupted
            error = f"{type(exc).__name__}: {exc}"
    record = {
        "number": number, "command": command, "folder": str(ROOT), "started_utc": started,
        "exit_code": exit_code, "recorder_error": error,
        **{
            f"{kind}_{field}": value
            for kind, path in (("stdout", stdout), ("stderr", stderr))
            for field, value in (
                ("path", path.relative_to(ROOT).as_posix()),
                ("sha256", hashlib.sha256(path.read_bytes()).hexdigest()),
            )
        },
    }
    with (OUT / "commands.jsonl").open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps(record) + "\n")
        log.flush()
        os.fsync(log.fileno())
    print(json.dumps(record, indent=2))
    return exit_code if exit_code is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
