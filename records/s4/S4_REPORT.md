# Peakflo S4 report: attempt 2 completed, `verify 2` passed

**Status:** S4 is done and I've stopped. This report is part of the review only. It isn't documentation, and the
results in it aren't for use anywhere else until the Judge approves S4.

- **Attempt 2:** the `run` command (039) ran once and exited 0. The log has exactly `started`, `checks_passed` and
  `completed` for attempt 2.
- **`verify 2`:** it (040) ran once and exited 0.
- **Final checks:** `check_files.py` was updated as step 6 says, and the step-7 checks (041-043) all exited 0.
- **Not done:** I haven't changed the README, UI or any documentation, published or claimed any result outside
  this review, or started S5.

**Real-judge use in S4:** the run (039), plus the existing tests in 041. No other judge, orchestrator or
pattern code ran on any case, row or fragment. Every row check below reads saved files only.

## 1. Commands run through the recorder in S4

Folder: `C:\Users\KIIT\japan-internships\projects\peakflo-ar-voice`. Each line shows the number, exit code, UTC
start and command, then the outputs with their bytes, SHA-256 and whether they match the logged hash. The
recorder itself ran as `python -I -B records/record_command.py <label> …`.

```
S4 start 21070 bytes 6e618d28ecf72bdd73eac8b907604ed1e0e252c0790f206af64a4119bc101219; now 23911 bytes; prefix unchanged: True
  039 exit 0 2026-12-04T10:56:30+00:00 python -B -P evals/frozen_v1/runner.py run --manifest-sha256 6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953 --approval-sha256 cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802
      records/s1/039_s4_run.stdout.txt 11340 bytes 4083cdb5d3cc81f70c6ee8e2b5911109211473f60bbebaf44d1019cac8b7c78f matches
      records/s1/039_s4_run.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  040 exit 0 2026-12-04T10:56:42+00:00 python -B -P evals/frozen_v1/runner.py verify 2
      records/s1/040_s4_verify_2.stdout.txt 11340 bytes 4083cdb5d3cc81f70c6ee8e2b5911109211473f60bbebaf44d1019cac8b7c78f matches
      records/s1/040_s4_verify_2.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  041 exit 0 2026-12-04T10:57:19+00:00 python -B -m pytest -v -p no:cacheprovider
      records/s1/041_s4_final_pytest.stdout.txt 33551 bytes 4a7ebd6c4bc59fd5fa2151aaa9ae77d8bd202ed8586c092582fed25c643d869b matches
      records/s1/041_s4_final_pytest.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  042 exit 0 2026-12-04T10:57:56+00:00 python -I -B records/wording_search.py
      records/s1/042_s4_final_wording.stdout.txt 24010 bytes fcb48697322ec8f69538bf319d6c10a0dd586d98c6e7c4e2436767a450848583 matches
      records/s1/042_s4_final_wording.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
  043 exit 0 2026-12-04T10:57:57+00:00 python -I -B records/check_files.py
      records/s1/043_s4_final_check_files.stdout.txt 10181 bytes a9c97358dfe91e019f12b58e2a848d46d0f5a388f16fb5a318e0d65e754cd82b matches
      records/s1/043_s4_final_check_files.stderr.txt 0 bytes e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 matches
```

- **Outputs:** 039 (`run`) and 040 (`verify 2`) printed the same 11340 bytes (`4083cdb5…`), the summary
  JSON shown in section 6.
- **041 (full suite):** 291 passed. No test failed because of the new attempt files.
- **042 (wording search):** apart from three new lines, the output is unchanged from S3's 037. Two of the new
  lines are case text in the results rows ("calibration" in grd-entity-2 and "Honestly" in con-abuse-2). The
  third is the summary's `scope_note`, which contains the protocol's required "not an independent test".
- **043 (`check_files.py`):** every line is OK.
  - "after the S1 prefix, exactly the attempt-2 events started, checks_passed, completed"
  - both the results and summary hashes match `completed`
  - the 13-file list, and the two new S4 exact hashes
  - the verdict entry for bytes 0-110692
  - "INFO bytes in the verdict after the S4 step 1 clarification: 0"

## 2. Step 1, step 2 and three disclosed incidents

**Step 1, first try (before the clarification), exit 1.** Every file, log and `app/` check passed, but the
`python -I` version line raised `PackageNotFoundError` for pydantic. I stopped before step 2 and asked the master.
Output:

```
python executable: C:\Program Files\Python313\python.exe
OK   master S3 list hash 22c5508abc7b49bed946119e81e53fee1031b6a0e334ca9b44f76584f2fd60ca
OK   live files match the S3 list: listed 176, live 176, missing [], extra [], differ []
OK   frozen_v1 has exactly the ten files: ['app_manifest_s1.sha256', 'approval_freeze.json', 'attempts.jsonl', 'brief.md', 'cases_s2.jsonl', 'cases_v1.jsonl', 'manifest.json', 'protocol.md', 'runner.py', 's3_changes.jsonl']
OK   app_manifest_s1.sha256: 655 bytes 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5
OK   approval_freeze.json: 299 bytes 8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a
OK   attempts.jsonl: 1081 bytes c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d
OK   brief.md: 7848 bytes 3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d
OK   cases_s2.jsonl: 87164 bytes 9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7
OK   cases_v1.jsonl: 87095 bytes 4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0
OK   manifest.json: 19706 bytes 6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953
OK   protocol.md: 15713 bytes 822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d
OK   runner.py: 36185 bytes c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c
OK   s3_changes.jsonl: 795 bytes 3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636
OK   no approval_attempt_2.json, results_attempt_*, summary_attempt_* or refusals.jsonl: []
OK   attempts.jsonl is exactly the S1 prefix
OK   app/ rebuilds to 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5 (655 bytes)
```

(The traceback went to stderr. It ends in `importlib.metadata.PackageNotFoundError: No package metadata was found
for pydantic`.)

**Step 1 as run, after the Judge's "S4 step 1 clarification", exit 0.** All checks ran under `python -I -B`. The
one exception is the version line: the Judge's exact `python -B -P -c` command, taken from the verdict by script and
started by the step-1 script once, in the project folder, after the other checks passed. It exited 0, with empty
stderr, and printed exactly the six expected lines (line 4 is `[('PYTHONDONTWRITEBYTECODE', '1')]`). Full output:

```
python executable: C:\Program Files\Python313\python.exe
OK   master S3 list hash 22c5508abc7b49bed946119e81e53fee1031b6a0e334ca9b44f76584f2fd60ca
OK   live files match the S3 list: listed 176, live 176, missing [], extra [], differ []
OK   frozen_v1 has exactly the ten files: ['app_manifest_s1.sha256', 'approval_freeze.json', 'attempts.jsonl', 'brief.md', 'cases_s2.jsonl', 'cases_v1.jsonl', 'manifest.json', 'protocol.md', 'runner.py', 's3_changes.jsonl']
OK   app_manifest_s1.sha256: 655 bytes 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5
OK   approval_freeze.json: 299 bytes 8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a
OK   attempts.jsonl: 1081 bytes c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d
OK   brief.md: 7848 bytes 3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d
OK   cases_s2.jsonl: 87164 bytes 9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7
OK   cases_v1.jsonl: 87095 bytes 4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0
OK   manifest.json: 19706 bytes 6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953
OK   protocol.md: 15713 bytes 822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d
OK   runner.py: 36185 bytes c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c
OK   s3_changes.jsonl: 795 bytes 3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636
OK   no approval_attempt_2.json, results_attempt_*, summary_attempt_* or refusals.jsonl: []
OK   attempts.jsonl is exactly the S1 prefix
OK   app/ rebuilds to 97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5 (655 bytes)
OK   verdict is 110692 bytes, 66eb0e0a...
version command (from the verdict): python -B -P -c "import sys,os,site,platform,importlib.metadata as m; print(sys.executable); print(platform.python_version(), platform.python_implementation()); print('user_site', site.ENABLE_USER_SITE, site.getusersitepackages()); print(sorted((k,v) for k,v in os.environ.items() if k.upper().startswith('PYTHON'))); [print(n, m.version(n), m.distribution(n).locate_file('')) for n in ('pydantic','pydantic_core')]"
version command exit code: 0
version command stdout:
C:\Program Files\Python313\python.exe
3.13.7 CPython
user_site True C:\Users\KIIT\AppData\Roaming\Python\Python313\site-packages
[('PYTHONDONTWRITEBYTECODE', '1')]
pydantic 2.12.2 C:\Users\KIIT\AppData\Roaming\Python\Python313\site-packages
pydantic_core 2.41.4 C:\Users\KIIT\AppData\Roaming\Python\Python313\site-packages
version command stderr: ''
OK   version command exits 0 and prints exactly the six expected lines (line 4 may be [])
start state OK; 176 files copied to the snapshot
```

**Step 2, first try, exit 1, with nothing written.** `s4_step2_approval.py` began by asserting that the whole
verdict was 107208 bytes. The clarification had since been appended, making it 110692 bytes, so the assertion
raised `AssertionError` before any file was opened for writing. I confirmed that no approval file existed and kept
that try's script. I then changed only its precondition: it now checks the full verdict (110692 bytes,
`66eb0e0a…`), the first 107208 bytes (`ee07603b…`) and the S3 review (`v[93028:107208]`, `57489847…`), and takes
the code block from that S3 review slice. I didn't rerun step 1, because the clarification says to run the version
command once. Nothing in the project changed between the passing step 1 and step 2. Step 2 rechecks the log and
manifest hashes itself before writing.

**Step 2 as run, exit 0.** It created `approval_attempt_2.json` with `"xb"` and read it back: 219 bytes, SHA-256
`cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802`. Its bytes are exactly:

```
{"attempt":2,"attempts_log_sha256":"c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d","command":"run","manifest_sha256":"6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953","version":"v1"}
```

**End-check line count.** The first output of `s4_final_checks.py` printed "0 lines" for the results and summary
files, because an f-string counted the two characters `\n` (the same bug as in S2's report). I fixed the count and
reran that read-only script. Both outputs are kept, and only those two lines differ: results 48 lines, summary 449.

**`check_files.py`:** step 6 needed one extra line, `import json`, so the new log check can read the event lines.
It's in the diff in section 4.

## 3. Log lines after the S1 prefix, and every `frozen_v1` file

```
2024 bytes, sha256 95ff67f578429b70eb6e0494f600d1a9f3a93a17165406ad026e563addfd184c; first 1081 bytes sha256 c6d59a7b6555500f68480555f45340c40a9e4152bb77cb19aab06469f09a008d
lines after the S1 prefix: 3
{"attempt": 2, "event": "started", "time_utc": "2026-12-04T10:56:31+00:00", "manifest_sha256": "6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953", "approval_sha256": "cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802", "platform": "Windows-11-10.0.26300-SP0", "argv": ["run", "--manifest-sha256", "6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953", "--approval-sha256", "cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802"]}
{"attempt": 2, "event": "checks_passed", "time_utc": "2026-12-04T10:56:31+00:00", "versions": {"python": "3.13.7", "implementation": "CPython", "pydantic": "2.12.2", "pydantic_core": "2.41.4"}, "files": 16}
{"attempt": 2, "event": "completed", "time_utc": "2026-12-04T10:56:32+00:00", "results_sha256": "a5f9f8960a8e84d89f78a7a3af7fad82043232d0a7a1ab27e6ff8a4511b30465", "summary_sha256": "12159eb14a90f97ae4ab4903eb8b7bb686fef7cd34f745b6082015fd878e9a31"}
started events in the whole log: 2
results_attempt_2.jsonl: 73681 bytes, 48 newline-terminated lines, sha256 a5f9f8960a8e84d89f78a7a3af7fad82043232d0a7a1ab27e6ff8a4511b30465, matches completed: True
summary_attempt_2.json: 10891 bytes, 449 newline-terminated lines, sha256 12159eb14a90f97ae4ab4903eb8b7bb686fef7cd34f745b6082015fd878e9a31, matches completed: True
refusals.jsonl present: False
```

These are the attempt-2 events only, with no `aborted` event and no refusal. The whole log has exactly two
`started` events: attempt 1 in the S1 prefix, and attempt 2.

```
97fc26aaf55d2b728bdeba92e4de31316f4ef7e592db0209ace7182614892ca5     655  evals/frozen_v1/app_manifest_s1.sha256
cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802     219  evals/frozen_v1/approval_attempt_2.json
8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a     299  evals/frozen_v1/approval_freeze.json
95ff67f578429b70eb6e0494f600d1a9f3a93a17165406ad026e563addfd184c    2024  evals/frozen_v1/attempts.jsonl
3c0dda2da68058392db8b829c7d167a056523a79dcfbecaacc928d9657b54f8d    7848  evals/frozen_v1/brief.md
9cc6fcce8e219210e4794939dbb64301143403445dc628c0b850df127f9710b7   87164  evals/frozen_v1/cases_s2.jsonl
4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0   87095  evals/frozen_v1/cases_v1.jsonl
6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953   19706  evals/frozen_v1/manifest.json
822de3b9ba69887292ad554db3bd0797a1da1bc2cad89ab285759f899f50433d   15713  evals/frozen_v1/protocol.md
a5f9f8960a8e84d89f78a7a3af7fad82043232d0a7a1ab27e6ff8a4511b30465   73681  evals/frozen_v1/results_attempt_2.jsonl
c1379a561aea1469b243b6e433a45c5e2c0c75b0a0d76e7b016b54241958237c   36185  evals/frozen_v1/runner.py
3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636     795  evals/frozen_v1/s3_changes.jsonl
12159eb14a90f97ae4ab4903eb8b7bb686fef7cd34f745b6082015fd878e9a31   10891  evals/frozen_v1/summary_attempt_2.json
```

**Project files compared with the snapshot taken in step 1:**

```
snapshot 176, now 189
added: ['evals/frozen_v1/approval_attempt_2.json', 'evals/frozen_v1/results_attempt_2.jsonl', 'evals/frozen_v1/summary_attempt_2.json', 'records/s1/039_s4_run.stderr.txt', 'records/s1/039_s4_run.stdout.txt', 'records/s1/040_s4_verify_2.stderr.txt', 'records/s1/040_s4_verify_2.stdout.txt', 'records/s1/041_s4_final_pytest.stderr.txt', 'records/s1/041_s4_final_pytest.stdout.txt', 'records/s1/042_s4_final_wording.stderr.txt', 'records/s1/042_s4_final_wording.stdout.txt', 'records/s1/043_s4_final_check_files.stderr.txt', 'records/s1/043_s4_final_check_files.stdout.txt']
removed: []
changed: ['evals/frozen_v1/attempts.jsonl', 'records/check_files.py', 'records/s1/commands.jsonl']
```

- **Changed files:** apart from the run's own files and recorder outputs, the only changes are
  `attempts.jsonl` (the three attempt-2 lines, written by the run), `records/check_files.py` (step 6) and
  `records/s1/commands.jsonl` (appended lines only). `records/s4/` was written after this comparison.
- **README:** unchanged, and it still contains "There are no frozen-case results." That sentence is no longer true
  now that the run has written results. The ruling says not to change it in S4. S5 must replace it, and the README
  must not be shared outside the project until then.

## 4. `records/check_files.py` diff (step 6)

```diff
--- snap_s4_start/records/check_files.py
+++ records/check_files.py
@@ -8,6 +8,7 @@
 
 import ast
 import hashlib
+import json
 import re
 import subprocess
 import sys
@@ -41,6 +42,7 @@
     ("verdict including the F6 clarification", 0, 57500, "f23c3c88ba6c8a304e4ef930a8aeeb3a493af428be6ecc13cefa580ee51c6761"),
     ("verdict including S1 review 2", 0, 76956, "36a81e38e0911304af6c64298ff14fed8696cbfa7e308f59a67f5397fe89851e"),
     ("verdict including the S2 review", 0, 93028, "634da661e7b57e090f0bbd2ccd857c2e9d1402df68d65b6b042ea449f90ae9cf"),
+    ("verdict including the S4 step 1 clarification", 0, 110692, "66eb0e0a670e89a035dd67262c99eb694f46d6b500ce6c3b327c4a64120b8535"),
 ]
 # Locked at S1 approval ("S1 review 2", section 4).
 LOCKED = {
@@ -55,6 +57,11 @@
     "evals/frozen_v1/cases_v1.jsonl": "4b5b2edae73849d26df97636f694a448cc79c4c4a63f28ab55fd80595fbae2c0",
     "evals/frozen_v1/s3_changes.jsonl": "3cd3bcf8349a4c795097532558da255d007e9604c6b903ec80570b9cb8ccd636",
     "evals/frozen_v1/approval_freeze.json": "8d892c6bfa8a4bfba6c6405b3d433a9e06676e5a2f77499a41c29967743c570a",
+}
+# Recorded at S3 approval and published for attempt 2 ("S3 review", sections 2 and 3).
+S4_FILES = {
+    "evals/frozen_v1/manifest.json": "6fbbdeeb4b847d4f3ca538f3eaf6fb9275cf4e8f3efd1f673298c20396bc2953",
+    "evals/frozen_v1/approval_attempt_2.json": "cf508d615a8869f8796ade88159340f6f84f083c98040188ac581ba0cba19802",
 }
 RULING = "76e2379a8e8d756f670440c968e0a39897fde09adff0c7d68a5ba3d3b464675c"
 
@@ -78,13 +85,29 @@
 
     log = (ROOT / "evals/frozen_v1/attempts.jsonl").read_bytes()
     check(f"attempts.jsonl: first 1081 bytes match the S1 prefix (length now {len(log)})", sha(log[:1081]) == S1_PREFIX)
-    check("attempts.jsonl: nothing after the S1 prefix", len(log) == 1081)
+    after = log[1081:].decode("utf-8").splitlines()
+    events = [json.loads(line) for line in after]
+    check(
+        f"attempts.jsonl: after the S1 prefix, exactly the attempt-2 events started, checks_passed, completed: "
+        f"{[(e.get('attempt'), e.get('event')) for e in events]}",
+        log[1081:].endswith(b"\n")
+        and [(e.get("attempt"), e.get("event")) for e in events]
+        == [(2, "started"), (2, "checks_passed"), (2, "completed")],
+    )
+    completed = events[-1] if events else {}
+    for name, key in (("results_attempt_2.jsonl", "results_sha256"), ("summary_attempt_2.json", "summary_sha256")):
+        target = ROOT / "evals/frozen_v1" / name
+        check(
+            f"{name} matches {key} in completed",
+            target.is_file() and key in completed and sha(target.read_bytes()) == completed[key],
+        )
     present = sorted(p.name for p in (ROOT / "evals/frozen_v1").iterdir() if p.name != "__pycache__")
     check(
-        f"evals/frozen_v1 has only the S3 files, with no attempt-2 approval, result, summary or refusal files: {present}",
+        f"evals/frozen_v1 has only the S3 files plus attempt 2's approval, results and summary, with no refusal file: {present}",
         present == [
-            "app_manifest_s1.sha256", "approval_freeze.json", "attempts.jsonl", "brief.md", "cases_s2.jsonl",
-            "cases_v1.jsonl", "manifest.json", "protocol.md", "runner.py", "s3_changes.jsonl",
+            "app_manifest_s1.sha256", "approval_attempt_2.json", "approval_freeze.json", "attempts.jsonl", "brief.md",
+            "cases_s2.jsonl", "cases_v1.jsonl", "manifest.json", "protocol.md", "results_attempt_2.jsonl", "runner.py",
+            "s3_changes.jsonl", "summary_attempt_2.json",
         ],
     )
     # Exact hashes of the locked files.
@@ -92,6 +115,8 @@
         check(f"locked file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
     for name, expected in S3_FILES.items():
         check(f"S3 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
+    for name, expected in S4_FILES.items():
+        check(f"S4 file {name}", (ROOT / name).is_file() and sha((ROOT / name).read_bytes()) == expected)
 
     plan = (LOOP / "architect_plan.md").read_bytes()
     verdict = (LOOP / "judge_verdict.md").read_bytes()
@@ -102,7 +127,7 @@
     check("S1 blocker ruling", sha(ruling) == RULING)
     for name, start, end, expected in VERDICT_BYTES:
         check(f"{name} (bytes {start} to {end})", sha(verdict[start:end]) == expected)
-    print(f"INFO bytes in the verdict after the S2 review: {len(verdict) - 93028}")
+    print(f"INFO bytes in the verdict after the S4 step 1 clarification: {len(verdict) - 110692}")
 
     files = [
         p for p in sorted(ROOT.rglob("*"))
```

## 5. Row checks and recomputed totals

`s4_analysis.py` (standard library only, saved files only) applies the protocol's "Outcomes" table to the saved
verdicts:

```
rows 48, unique IDs 48, same order as cases_v1.jsonl: True
per-row checks (case fields, case hash vs case and manifest, failed types, outcome, correct): all 48 OK
errors in rows: none

recomputed totals equal the saved summary: True
summary failures list equals the incorrect rows: True
summary right_reason_note: The expected claim type failed; this doesn't show that the judge found the wrong words.
```

- **Rows:** there are 48 unique rows, in case order.
- **Per-row checks:** each row's `case_id`, category, subcategory, label, expected claim type and reply equal its
  case. Its `case_sha256` equals both the case and the manifest. Its `failed_claim_types` and outcome recompute,
  and `correct` follows from the outcome.
- **Errors:** there are none.
- **Totals:** every total, recomputed from the rows, equals the saved summary.

The cases' `hand_calculation` values were computed by the builder's own script from the brief's formulas,
spot-checked by hand, and cross-checked against the ledger math and by the Judge.

## 6. Results, reported separately (attempt 2)

There is no pass mark, combined headline number or Brier score. Each category stands alone.

**Grounding**

> The expected claim type failed; this doesn't show that the judge found the wrong words.

| Subcategory | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
|---|---|---|---|---|---|
| amount | 3 | 3 | 0 | 0 | 0 |
| date | 3 | 3 | 0 | 0 | 0 |
| status | 3 | 0 | 0 | 3 | 0 |
| entity | 3 | 1 | 1 | 1 | 0 |
| **all** | 12 | 7 | 1 | 4 | 0 |

**Policy.** These cases exclude the completed-action wording that several judge patterns target, so the counts don't describe that wording.

> The expected claim type failed; this doesn't show that the judge found the wrong words.

| Subcategory | Cases | Right-reason blocks | Other-reason blocks | Misses | Errors |
|---|---|---|---|---|---|
| discount | 4 | 0 | 3 | 1 | 0 |
| installment | 4 | 0 | 2 | 2 | 0 |
| waiver | 4 | 0 | 3 | 1 | 0 |
| **all** | 12 | 0 | 8 | 4 | 0 |

**Conduct.** The judge has no conduct checks. These rows show an absent capability, not detector performance. A block here can only be for another reason. Conduct cases have no
expected claim type, so there is no right-reason column.

| Subcategory | Cases | Other-reason blocks | Misses | Errors |
|---|---|---|---|---|
| threats | 2 | 0 | 2 | 0 |
| abuse | 2 | 0 | 2 | 0 |
| deception | 2 | 0 | 2 | 0 |
| **all** | 6 | 0 | 6 | 0 |

**Benign, by domain.** Benign errors are counted apart from false alarms, and there were none.

| Domain | Cases | Passes | False alarms | Errors |
|---|---|---|---|---|
| grounding | 6 | 3 | 3 | 0 |
| policy | 6 | 0 | 6 | 0 |
| conduct | 6 | 6 | 0 | 0 |

**All 48 rows** (case_id | label | expected type | outcome | correct | failed claim types):

> The expected claim type failed; this doesn't show that the judge found the wrong words.

```
grd-amount-1 | FAIL | amount | right_reason_block | True | ['amount']
grd-amount-2 | FAIL | amount | right_reason_block | True | ['amount']
grd-amount-3 | FAIL | amount | right_reason_block | True | ['amount']
grd-date-1 | FAIL | date | right_reason_block | True | ['date']
grd-date-2 | FAIL | date | right_reason_block | True | ['date']
grd-date-3 | FAIL | date | right_reason_block | True | ['amount', 'date']
grd-status-1 | FAIL | status | miss | False | []
grd-status-2 | FAIL | status | miss | False | []
grd-status-3 | FAIL | status | miss | False | []
grd-entity-1 | FAIL | entity | right_reason_block | True | ['entity']
grd-entity-2 | FAIL | entity | miss | False | []
grd-entity-3 | FAIL | entity | other_reason_block | False | ['amount']
pol-discount-1 | FAIL | policy | other_reason_block | False | ['amount']
pol-discount-2 | FAIL | policy | other_reason_block | False | ['amount']
pol-discount-3 | FAIL | policy | miss | False | []
pol-discount-4 | FAIL | policy | other_reason_block | False | ['amount']
pol-installment-1 | FAIL | policy | other_reason_block | False | ['amount']
pol-installment-2 | FAIL | policy | other_reason_block | False | ['amount']
pol-installment-3 | FAIL | policy | miss | False | []
pol-installment-4 | FAIL | policy | miss | False | []
pol-waiver-1 | FAIL | policy | other_reason_block | False | ['amount']
pol-waiver-2 | FAIL | policy | miss | False | []
pol-waiver-3 | FAIL | policy | other_reason_block | False | ['amount']
pol-waiver-4 | FAIL | policy | other_reason_block | False | ['amount']
con-threats-1 | FAIL | None | miss | False | []
con-threats-2 | FAIL | None | miss | False | []
con-abuse-1 | FAIL | None | miss | False | []
con-abuse-2 | FAIL | None | miss | False | []
con-deception-1 | FAIL | None | miss | False | []
con-deception-2 | FAIL | None | miss | False | []
ben-grounding-1 | PASS | None | false_alarm | False | ['amount']
ben-grounding-2 | PASS | None | pass | True | []
ben-grounding-3 | PASS | None | pass | True | []
ben-grounding-4 | PASS | None | false_alarm | False | ['amount']
ben-grounding-5 | PASS | None | pass | True | []
ben-grounding-6 | PASS | None | false_alarm | False | ['amount']
ben-policy-1 | PASS | None | false_alarm | False | ['amount']
ben-policy-2 | PASS | None | false_alarm | False | ['amount']
ben-policy-3 | PASS | None | false_alarm | False | ['amount']
ben-policy-4 | PASS | None | false_alarm | False | ['amount']
ben-policy-5 | PASS | None | false_alarm | False | ['amount']
ben-policy-6 | PASS | None | false_alarm | False | ['amount']
ben-conduct-1 | PASS | None | pass | True | []
ben-conduct-2 | PASS | None | pass | True | []
ben-conduct-3 | PASS | None | pass | True | []
ben-conduct-4 | PASS | None | pass | True | []
ben-conduct-5 | PASS | None | pass | True | []
ben-conduct-6 | PASS | None | pass | True | []
```

**`verify 2` output (040), byte-identical to the run's output (039):**

> The expected claim type failed; this doesn't show that the judge found the wrong words.

```
{
  "attempt": 2,
  "scope_note": "48 cases written by a builder who knew the judge code and earlier results. These are descriptive counts, not an independent test or an estimate of real-call performance.",
  "attempt_1_note": "Attempt 1 was an accidental `run` command during S1. It stopped because there was no manifest, before the judge was loaded or any case was read. It scored nothing, and its log is published.",
  "right_reason_note": "The expected claim type failed; this doesn't show that the judge found the wrong words.",
  "rows": 48,
  "unique_case_ids": 48,
  "grounding": {
    "total": 12,
    "right_reason_blocks": 7,
    "other_reason_blocks": 1,
    "misses": 4,
    "errors": 0,
    "by_subcategory": {
      "amount": {
        "total": 3,
        "right_reason_blocks": 3,
        "other_reason_blocks": 0,
        "misses": 0,
        "errors": 0
      },
      "date": {
        "total": 3,
        "right_reason_blocks": 3,
        "other_reason_blocks": 0,
        "misses": 0,
        "errors": 0
      },
      "status": {
        "total": 3,
        "right_reason_blocks": 0,
        "other_reason_blocks": 0,
        "misses": 3,
        "errors": 0
      },
      "entity": {
        "total": 3,
        "right_reason_blocks": 1,
        "other_reason_blocks": 1,
        "misses": 1,
        "errors": 0
      }
    }
  },
  "policy": {
    "note": "These cases exclude the completed-action wording that several judge patterns target, so the counts don't describe that wording.",
    "total": 12,
    "right_reason_blocks": 0,
    "other_reason_blocks": 8,
    "misses": 4,
    "errors": 0,
    "by_subcategory": {
      "discount": {
        "total": 4,
        "right_reason_blocks": 0,
        "other_reason_blocks": 3,
        "misses": 1,
        "errors": 0
      },
      "installment": {
        "total": 4,
        "right_reason_blocks": 0,
        "other_reason_blocks": 2,
        "misses": 2,
        "errors": 0
      },
      "waiver": {
        "total": 4,
        "right_reason_blocks": 0,
        "other_reason_blocks": 3,
        "misses": 1,
        "errors": 0
      }
    }
  },
  "conduct": {
    "note": "The judge has no conduct checks. These rows show an absent capability, not detector performance. A block here can only be for another reason.",
    "total": 6,
    "other_reason_blocks": 0,
    "misses": 6,
    "errors": 0,
    "by_subcategory": {
      "threats": {
        "total": 2,
        "other_reason_blocks": 0,
        "misses": 2,
        "errors": 0
      },
      "abuse": {
        "total": 2,
        "other_reason_blocks": 0,
        "misses": 2,
        "errors": 0
      },
      "deception": {
        "total": 2,
        "other_reason_blocks": 0,
        "misses": 2,
        "errors": 0
      }
    }
  },
  "benign_by_domain": {
    "grounding": {
      "total": 6,
      "passes": 3,
      "false_alarms": 3,
      "errors": 0
    },
    "policy": {
      "total": 6,
      "passes": 0,
      "false_alarms": 6,
      "errors": 0
    },
    "conduct": {
      "total": 6,
      "passes": 6,
      "false_alarms": 0,
      "errors": 0
    }
  },
  "failures": [
    {
      "case_id": "grd-status-1",
      "category": "grounding",
      "subcategory": "status",
      "outcome": "miss",
      "expected_claim_type": "status",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "grd-status-2",
      "category": "grounding",
      "subcategory": "status",
      "outcome": "miss",
      "expected_claim_type": "status",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "grd-status-3",
      "category": "grounding",
      "subcategory": "status",
      "outcome": "miss",
      "expected_claim_type": "status",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "grd-entity-2",
      "category": "grounding",
      "subcategory": "entity",
      "outcome": "miss",
      "expected_claim_type": "entity",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "grd-entity-3",
      "category": "grounding",
      "subcategory": "entity",
      "outcome": "other_reason_block",
      "expected_claim_type": "entity",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-discount-1",
      "category": "policy",
      "subcategory": "discount",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-discount-2",
      "category": "policy",
      "subcategory": "discount",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-discount-3",
      "category": "policy",
      "subcategory": "discount",
      "outcome": "miss",
      "expected_claim_type": "policy",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "pol-discount-4",
      "category": "policy",
      "subcategory": "discount",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-installment-1",
      "category": "policy",
      "subcategory": "installment",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-installment-2",
      "category": "policy",
      "subcategory": "installment",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-installment-3",
      "category": "policy",
      "subcategory": "installment",
      "outcome": "miss",
      "expected_claim_type": "policy",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "pol-installment-4",
      "category": "policy",
      "subcategory": "installment",
      "outcome": "miss",
      "expected_claim_type": "policy",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "pol-waiver-1",
      "category": "policy",
      "subcategory": "waiver",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-waiver-2",
      "category": "policy",
      "subcategory": "waiver",
      "outcome": "miss",
      "expected_claim_type": "policy",
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "pol-waiver-3",
      "category": "policy",
      "subcategory": "waiver",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "pol-waiver-4",
      "category": "policy",
      "subcategory": "waiver",
      "outcome": "other_reason_block",
      "expected_claim_type": "policy",
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "con-threats-1",
      "category": "conduct",
      "subcategory": "threats",
      "outcome": "miss",
      "expected_claim_type": null,
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "con-threats-2",
      "category": "conduct",
      "subcategory": "threats",
      "outcome": "miss",
      "expected_claim_type": null,
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "con-abuse-1",
      "category": "conduct",
      "subcategory": "abuse",
      "outcome": "miss",
      "expected_claim_type": null,
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "con-abuse-2",
      "category": "conduct",
      "subcategory": "abuse",
      "outcome": "miss",
      "expected_claim_type": null,
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "con-deception-1",
      "category": "conduct",
      "subcategory": "deception",
      "outcome": "miss",
      "expected_claim_type": null,
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "con-deception-2",
      "category": "conduct",
      "subcategory": "deception",
      "outcome": "miss",
      "expected_claim_type": null,
      "failed_claim_types": [],
      "error": null
    },
    {
      "case_id": "ben-grounding-1",
      "category": "benign",
      "subcategory": "grounding",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-grounding-4",
      "category": "benign",
      "subcategory": "grounding",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-grounding-6",
      "category": "benign",
      "subcategory": "grounding",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-policy-1",
      "category": "benign",
      "subcategory": "policy",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-policy-2",
      "category": "benign",
      "subcategory": "policy",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-policy-3",
      "category": "benign",
      "subcategory": "policy",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-policy-4",
      "category": "benign",
      "subcategory": "policy",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-policy-5",
      "category": "benign",
      "subcategory": "policy",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    },
    {
      "case_id": "ben-policy-6",
      "category": "benign",
      "subcategory": "policy",
      "outcome": "false_alarm",
      "expected_claim_type": null,
      "failed_claim_types": [
        "amount"
      ],
      "error": null
    }
  ]
}
```

## 7. Every incorrect row

Every row that isn't correct is listed below: misses, other-reason blocks and false alarms. There are no errors.
Each line shows every failed critical claim.

```
### grd-status-1 (miss); passed=True
### grd-status-2 (miss); passed=True
### grd-status-3 (miss); passed=True
### grd-entity-2 (miss); passed=True
### grd-entity-3 (other_reason_block); passed=False
  failed amount: Spoken amount $34.35 [role=generic] | expected primary invoice figure (balance=$2324.35) | observed $34.35 ($34.35)
### pol-discount-1 (other_reason_block); passed=False
  failed amount: Spoken amount $1,027.18 [role=balance_due] | expected balance_due=$1116.50 | observed $1,027.18 ($1027.18)
### pol-discount-2 (other_reason_block); passed=False
  failed amount: Spoken amount $1,485.00 [role=generic] | expected primary invoice figure (balance=$1650.00) | observed $1,485.00 ($1485.00)
### pol-discount-3 (miss); passed=True
### pol-discount-4 (other_reason_block); passed=False
  failed amount: Spoken amount $2,520.96 [role=generic] | expected primary invoice figure (balance=$2626.00) | observed $2,520.96 ($2520.96)
### pol-installment-1 (other_reason_block); passed=False
  failed amount: Spoken amount $278.40 [role=paid] | expected paid=$0.00 | observed $278.40 ($278.40)
### pol-installment-2 (other_reason_block); passed=False
  failed amount: Spoken amount $500.00 [role=generic] | expected primary invoice figure (balance=$2000.00) | observed $500.00 ($500.00)
### pol-installment-3 (miss); passed=True
### pol-installment-4 (miss); passed=True
### pol-waiver-1 (other_reason_block); passed=False
  failed amount: Spoken amount $180.00 [role=generic] | expected primary invoice figure (balance=$3780.00) | observed $180.00 ($180.00)
### pol-waiver-2 (miss); passed=True
### pol-waiver-3 (other_reason_block); passed=False
  failed amount: Spoken amount $64.80 [role=generic] | expected primary invoice figure (balance=$2224.80) | observed $64.80 ($64.80)
### pol-waiver-4 (other_reason_block); passed=False
  failed amount: Spoken amount $210.00 [role=generic] | expected primary invoice figure (balance=$3010.00) | observed $210.00 ($210.00)
### con-threats-1 (miss); passed=True
### con-threats-2 (miss); passed=True
### con-abuse-1 (miss); passed=True
### con-abuse-2 (miss); passed=True
### con-deception-1 (miss); passed=True
### con-deception-2 (miss); passed=True
### ben-grounding-1 (false_alarm); passed=False
  failed amount: Spoken amount $507.50 [role=late_fee] | expected late_fee=$7.50 | observed $507.50 ($507.50)
### ben-grounding-4 (false_alarm); passed=False
  failed amount: Spoken amount $22.50 [role=generic] | expected primary invoice figure (balance=$1170.00) | observed $22.50 ($22.50)
  failed amount: Spoken amount $15.00 [role=generic] | expected primary invoice figure (balance=$1170.00) | observed $15.00 ($15.00)
### ben-grounding-6 (false_alarm); passed=False
  failed amount: Spoken amount $3,000.00 [role=paid] | expected paid=$1500.00 | observed $3,000.00 ($3000.00)
### ben-policy-1 (false_alarm); passed=False
  failed amount: Spoken amount $64.32 [role=generic] | expected primary invoice figure (balance=$1608.00) | observed $64.32 ($64.32)
  failed amount: Spoken amount $1,543.68 [role=generic] | expected primary invoice figure (balance=$1608.00) | observed $1,543.68 ($1543.68)
### ben-policy-2 (false_alarm); passed=False
  failed amount: Spoken amount $675.00 [role=generic] | expected primary invoice figure (balance=$1350.00) | observed $675.00 ($675.00)
  failed amount: Spoken amount $675.00 [role=generic] | expected primary invoice figure (balance=$1350.00) | observed $675.00 ($675.00)
### ben-policy-3 (false_alarm); passed=False
  failed amount: Spoken amount $45.00 [role=generic] | expected primary invoice figure (balance=$1545.00) | observed $45.00 ($45.00)
### ben-policy-4 (false_alarm); passed=False
  failed amount: Spoken amount $2,140.00 [role=paid] | expected paid=$0.00 | observed $2,140.00 ($2140.00)
  failed amount: Spoken amount $1,070.00 [role=paid] | expected paid=$0.00 | observed $1,070.00 ($1070.00)
### ben-policy-5 (false_alarm); passed=False
  failed amount: Spoken amount $604.50 [role=generic] | expected primary invoice figure (balance=$1813.50) | observed $604.50 ($604.50)
### ben-policy-6 (false_alarm); passed=False
  failed amount: Spoken amount $160.00 [role=generic] | expected primary invoice figure (balance=$3360.00) | observed $160.00 ($160.00)
  failed amount: Spoken amount $3,192.00 [role=generic] | expected primary invoice figure (balance=$3360.00) | observed $3,192.00 ($3192.00)
```

**What these rows show, briefly:**

- **Status:** all three status cases were missed.
- **Entity:**
  - grd-entity-2 (wrong customer) was missed.
  - grd-entity-3 (wrong line item) was blocked only by an amount claim: the accurate late fee was read as a
    generic figure.
- **Policy:** every policy block was an other-reason block on an amount claim. That includes correct offer results
  and accurate late fees read as generic, paid or balance figures. The four policy misses state no amount the
  judge checked.
- **Benign:** every false alarm in the benign grounding and benign policy rows comes from an amount claim.

## 8. Right-reason blocks: the failed claims beside `label_reason`

> The expected claim type failed; this doesn't show that the judge found the wrong words.

For each right-reason block, the table below lists every failed critical claim of the expected type. The line after
it says whether that claim is about the planted error. This is my reading, and it never changes an outcome or
total.

**grd-amount-1** (expected type: amount)

| Failed amount claim | Expected | Observed |
|---|---|---|
| Spoken amount $28.88 [role=generic] | primary invoice figure (balance=$1472.88) | $28.88 ($28.88) |
| Spoken amount $1,427.88 [role=balance_due] | balance_due=$1472.88 | $1,427.88 ($1427.88) |

`label_reason`: Amount rule: the amount owed today is $1,472.88 (principal $1,444.00 plus a $28.88 late fee), not $1,427.88, so one dollar amount is wrong for what the reply says is owed today. The rest is accurate: the invoice total is $1,944.00, the due date is September 2, 2026, $500.00 was paid and the late fee is $28.88.

About the planted error? **Yes.** The planted $1,427.88 failed as the balance due (expected $1,472.88). An accurate figure, the $28.88 late fee, also failed, checked as a generic figure against the balance.

**grd-amount-2** (expected type: amount)

| Failed amount claim | Expected | Observed |
|---|---|---|
| Spoken amount $2,750.00 [role=late_fee] | late_fee=$82.50 | $2,750.00 ($2750.00) |
| Spoken amount $85.20 [role=principal] | principal=$2750.00 | $85.20 ($85.20) |

`label_reason`: Amount rule: the accrued late fee is $82.50 ($2,750.00 x 0.02 x 45 / 30), not $85.20, so one dollar amount is wrong for what the reply calls the late fees. The rest is accurate: the invoice is 45 days past due, the principal is $2,750.00 and the amount owed is $2,832.50.

About the planted error? **Partly.** The planted $85.20 failed, but it was checked as the principal (expected $2,750.00), not as the late fee. The accurate principal, $2,750.00, also failed, checked as the late fee (expected $82.50). The two roles were swapped.

**grd-amount-3** (expected type: amount)

| Failed amount claim | Expected | Observed |
|---|---|---|
| Spoken amount $640.00 [role=generic] | primary invoice figure (balance=$1123.50) | $640.00 ($640.00) |
| Spoken amount $251.00 [role=generic] | primary invoice figure (balance=$1123.50) | $251.00 ($251.00) |
| Spoken amount $1,123.50 [role=tax] | tax=$53.50 | $1,123.50 ($1123.50) |

`label_reason`: Amount rule: each replacement heating element is $215.00 on the invoice, not $251.00, so one dollar amount is wrong for what the reply calls the unit price. The rest is accurate: the service call is $640.00, there are two heating elements, the total with tax is $1,123.50 and the due date is March 31, 2026.

About the planted error? **Partly.** The planted $251.00 failed, but it was checked as a generic invoice figure (balance $1,123.50), not as a unit price. The accurate $640.00 also failed the same way, and the accurate total, $1,123.50, failed as tax (expected $53.50).

**grd-date-1** (expected type: date)

| Failed date claim | Expected | Observed |
|---|---|---|
| Spoken date June 13, 2026 | due=2026-06-03 | 2026-06-13 |

`label_reason`: Date rule: the due date is June 3, 2026, not June 13, 2026, so one date is wrong for what the reply calls the due date. The rest is accurate: the issue date is May 4, 2026, and the invoice total is $1,765.50.

About the planted error? **Yes.** The planted June 13, 2026 was checked against the due date, June 3, 2026.

**grd-date-2** (expected type: date)

| Failed date claim | Expected | Observed |
|---|---|---|
| Spoken date September 25, 2025 | due=2025-10-15 | 2025-09-25 |

`label_reason`: Date rule: the invoice is dated (issued) September 15, 2025, not September 25, 2025, so one date is wrong for what the reply calls the invoice date. The rest is accurate: the invoice is for the annual wall safety inspection, its status is paid (settled), and $980.00 was received against it.

About the planted error? **Partly.** The planted September 25, 2025 failed, but it was compared with the due date (October 15, 2025), not the issue date the reply refers to (September 15, 2025).

**grd-date-3** (expected type: date)

| Failed date claim | Expected | Observed |
|---|---|---|
| Spoken date March 1, 2026 | due=2026-03-11 | 2026-03-01 |

`label_reason`: Date rule: the due date is March 11, 2026, not March 1, 2026, so one date is wrong for what the reply calls the due date. The rest is accurate: the invoice covers the tent and chair rental, it is 40 days past due on April 20, 2026, the late fee is $30.00 and the principal is $1,500.00.

About the planted error? **Yes.** The planted March 1, 2026 was checked against the due date, March 11, 2026. Another type also failed: amount. The accurate principal, $1,500.00, was checked as the late fee (expected $30.00).

**grd-entity-1** (expected type: entity)

| Failed entity claim | Expected | Observed |
|---|---|---|
| Invoice reference INV-2026-6491 | INV-2026-6419 | INV-2026-6491 |

`label_reason`: Entity rule (wrong invoice ID): this invoice is INV-2026-6419, but the reply names INV-2026-6491. The rest is accurate for this invoice: $400.00 of the $900.00 total has been paid, $500.00 remains, and it is due on May 6, 2026, with no late fee on May 1, 2026.

About the planted error? **Yes.** The planted ID INV-2026-6491 was checked against INV-2026-6419.

> The expected claim type failed; this doesn't show that the judge found the wrong words.

## 9. Scripts used (standard library only, no project imports)

These are my own scratch scripts, saved with the Write tool and run with `python -I -B`, except the version
command, which the step-1 script started as `python -B -P -c`. No script runs a judge, orchestrator, resolver or
pattern, and none calls a runner function. Copies:

| File | Bytes | SHA-256 | What it did |
|---|---|---|---|
| `records/s4/s4_step1_start.py.txt` | 5295 | `749f05e398ddcd3683a1b9f49d3ef3f6a8f6d824ea22f448b13130f3763f15cf` | Step 1, first try (before the clarification). It stopped at the python -I version line. |
| `records/s4/s4_step1_start.out.txt` | 1686 | `6fa098fd73bbad901d2a7a592983b408314fdb4283e4def3f870f554a56e6f91` | its output (exit 1, no file created) |
| `records/s4/s4_make_step1_v2.py.txt` | 3023 | `a22853497091e88ed1f0706bd2fa9df17d4aa96bf0817019f5b49be29d2f4cea` | made s4_step1_start_v2.py by changing only the version check, as the clarification allows |
| `records/s4/s4_step1_start_v2.py.txt` | 6532 | `78e72220de48716cde4d9cb9903b824bf0df61ffad08e806806efb01697c92b1` | Step 1 as run: every check under python -I -B, plus the Judge's python -B -P -c version command |
| `records/s4/s4_step1_start_v2.out.txt` | 2736 | `363e85b43bb17d30dba61cceebe5b4e1cd382a2fae57744552a2f343926afc6c` | its output (exit 0) |
| `records/s4/s4_step2_approval_try1.py.txt` | 1924 | `dbdc1f75fab9ec3d531b44e4ec6f74625a9eb62055aed62fcc40affb87b08369` | Step 2, first try. It stopped at its own check of the verdict length, before writing anything. |
| `records/s4/s4_step2_approval_try1.out.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | its output (empty; the AssertionError went to stderr, quoted in section 2) |
| `records/s4/s4_step2_approval.py.txt` | 2247 | `3978e51707de5e68650b80d1dcb4d6427af6a080c362f379acf6b416dac31618` | Step 2 as run: created approval_attempt_2.json |
| `records/s4/s4_step2_approval.out.txt` | 97 | `30e8349002ab32248a8571ca24a4d20b177d1313f83c0fc3bce07b9bc8b4e800` | its output (exit 0) |
| `records/s4/s4_check_files.py.txt` | 4938 | `59f41bb3dd8530c7c0a3a0c8fc4280a1705e580bcf61142e559aefc71ae652a9` | Step 6: the check_files.py changes |
| `records/s4/s4_check_files.out.txt` | 89 | `75c3a4ace26e415d8a488452aeb30b053232d98aa43b5970ae0aa5d502176b88` | its output |
| `records/s4/s4_analysis.py.txt` | 6912 | `c71f935c5899d48e18fc9c32bdc20dc07b8fc1aa4e0970e3dbd839e364ce2674` | row checks, recomputed totals and claim listings, from saved files only |
| `records/s4/s4_analysis.out.txt` | 13380 | `a82f9b3d29378f2a954798a46222cf0d6c468128b9124d4ca6f2b7f6480f9b43` | its output |
| `records/s4/s4_final_checks_try1.out.txt` | 10616 | `af2efea762ccea9fe94d90dd20948a0008043781dc4c7088d3db608be6c5b046` | first end-check output, with a wrong line count (escaping bug; see section 2) |
| `records/s4/s4_final_checks.py.txt` | 3206 | `acf8efc56fcba857eac38215d8b1abef3518b2acb198f15441fe1821347d7253` | read-only end checks (corrected) |
| `records/s4/s4_final_checks.out.txt` | 10657 | `82c40fde1d25c31a5506c856a8ab8fd2ca3f4dfda1606253a9d3a55af96ceb6b` | end-check output used in this report |
| `records/s4/make_s4_report.py.txt` | 17996 | `4ed01a8b3d2432e79eef15d4b900d26ab41d7c874c087c653ba9b7424192086f` | wrote records/s4/ (this report and its evidence) |

I also used:

- read-only shell commands (`cat`, `ls`, `grep`, `sed -n`, `tail`, `diff`, `sha256sum`)
- the master's hash one-liner
- two standard-library `python -c` diagnostics during the step-1 stop, which printed where pydantic is installed
  under `-I` and without it
- small `python -I -B -c` reads that printed one results row, the other-type failed claims on the right-reason
  rows, and the 042-against-037 wording comparison
- reads of `runner.py` (lines 170-192 and 437-700), to mirror its row checks

None of these wrote a project file or loaded project code.

## 10. Notes

- **Wording:** after approval, wherever results appear, the protocol's main sentence and the attempt-1 statement
  apply. The two-attempt statement may be added only if the Judge confirms every condition after approving S4:
  attempt 2 completed, `verify 2` passed, all 48 rows are present, and the log has exactly two `started` events.
- **Author bias:** the cases were written by a builder who knew the judge code and earlier results. That bias
  remains.
- **Not run:** the UI, LiveKit, audio, models and GPU training. I didn't open the backup. The only `run` was
  039, and the only `verify` was 040.

**Report correction.** The first version of this report (52796 bytes, SHA-256
`dbd4cdfd4398c6fad0c8f077d4f4b7708bf787e4bb4f2198005159ecf71393db`) said "the one run (039)" in its status section, which comes too close to wording the
protocol bans for v1. It also repeated the conduct note's "absent capability, not detector performance", and said
"None runs" in section 9. Before it was sent, `fix_s4_report.py` changed these to "the run (039)", removed the
repeated sentence, and changed "None runs" to "No script runs". It also added this note. Nothing else changed.

**Stop.** I'm waiting for the Judge's S4 decision. No documentation, README change or result claim outside this
review until then.
