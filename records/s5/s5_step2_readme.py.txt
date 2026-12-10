"""S5 step 2: the README changes in the "S4 review", section 5, taken from the verdict's bytes by script.
Standard library only. Usage: s5_step2_readme.py <project root> <judge_verdict.md>"""
import hashlib
import re
import sys
from pathlib import Path

root, verdict_path = Path(sys.argv[1]), Path(sys.argv[2])


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


v = verdict_path.read_bytes()
assert len(v) == 130776 and sha(v) == "9df15d747f2fa733ad3b6cc1167584c3cb98716263f40f6f306013f1dfb030d3"
review = v[110692:130776].decode("utf-8")
assert review.startswith("\n## S4 review\n")
section5 = review[review.index("\n### 5. Exact wording\n"): review.index("\n### 6. S5:")]

# The replacement block: between the ````markdown fence and the closing ```` fence.
start = section5.index("\n````markdown\n") + len("\n````markdown\n")
end = section5.index("\n````\n", start)
block = section5[start:end]
assert block.startswith("### Frozen cases (v1)\n") and block.endswith("the protocol lists the only calls allowed at each stage.")
assert section5.count("````markdown") == 1

# The two Limits additions: the backtick-quoted lines.
bullet = re.findall(r"add this as the last bullet: `(.+)`$", section5, re.M)
para = re.findall(r"^  `(\*\*Accurate amounts can be rejected\.\*\*.+)`$", section5, re.M)
assert len(bullet) == 1 and len(para) == 1, (bullet, para)
bullet, para = bullet[0], para[0]
assert bullet.startswith("- In the frozen cases,")

path = root / "README.md"
before = path.read_bytes()
assert sha(before) == "f61883123f7f0bbf8d7c7cd4809ea37eb9538da2b24fa9902958420b9d616892"
text = before.decode("utf-8")
assert "\r" not in text

# 1. Replace from "### Frozen cases: no results" through "The log is [attempts.jsonl](evals/frozen_v1/attempts.jsonl)."
a = text.index("### Frozen cases: no results\n")
end_marker = "The log is [attempts.jsonl](evals/frozen_v1/attempts.jsonl)."
b = text.index(end_marker) + len(end_marker)
assert text.count("### Frozen cases: no results") == 1 and text.count(end_marker) == 1 and a < b
removed = text[a:b]
text = text[:a] + block + text[b:]

# 2. Last bullet of "Known judge misses".
anchor = "- A date passes if it's the issue, due or as-of date, even when the reply uses it for the wrong one.\n"
assert text.count(anchor) == 1
known = text[text.index("**Known judge misses.**"):]
assert known.index(anchor) < known.index("\n\n"), "the anchor must be the last bullet of that list"
text = text.replace(anchor, anchor + bullet + "\n")

# 3. The paragraph directly after "**There are no conduct checks.** ... both pass."
conduct = "**There are no conduct checks.** Threats, abuse and deception aren't detected. Lawsuit and police\nthreats both pass.\n"
assert text.count(conduct) == 1
text = text.replace(conduct, conduct + "\n" + para + "\n")

path.write_bytes(text.encode("utf-8"))
after = path.read_bytes()
print("README.md", len(before), sha(before), "->", len(after), sha(after))
print("removed block:")
print(removed)
