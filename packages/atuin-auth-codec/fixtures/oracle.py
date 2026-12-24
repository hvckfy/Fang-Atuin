"""Independent stdlib JSON width comparison; publish counts only."""
import json
from pathlib import Path
import subprocess

fixtures = (
    r'""',
    r'"plain"',
    r'"\n\t\b\f\r\/\\\""',
    r'"\u0000\u007f\u0080\u07ff\u0800\ud7ff\ue000\uffff"',
    r'"\ud83d\ude00"',
    '"é☃😀"',
    r'"\uD800\uDC00\uDBFF\uDFFF"',
    r'"x\u0000\u00e9😀"',
)

expected = [len(json.loads(token).encode("utf-8")) for token in fixtures]
binary = Path("bazel-bin/auth_fixture")
run = subprocess.run([str(binary)], stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, timeout=30, check=False)
if run.returncode != 0 or run.stderr:
    raise SystemExit("Synthetic auth width fixture failed")
try:
    lines = run.stdout.decode("ascii").splitlines()
    if any(not line.isdecimal() for line in lines):
        raise ValueError("non-count output")
    actual = [int(line) for line in lines]
    if actual != expected:
        raise ValueError("width mismatch")
except (UnicodeError, ValueError):
    raise SystemExit("Synthetic auth width mismatch") from None
print("Independent JSON/UTF-8 decoded byte counts matched:", len(expected))
