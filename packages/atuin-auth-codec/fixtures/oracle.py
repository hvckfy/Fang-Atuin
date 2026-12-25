"""Independent stdlib JSON width/byte comparison; publish case count only."""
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

fixtures += ('"' + r'\u0000' * 1024 + '"', '"' + r'\ud83d\ude00' * 256 + '"')
expected = [json.loads(token).encode("utf-8") for token in fixtures]
# Entirely public synthetic bytes through captured stdin, never args/logs.
assert all(len(value) <= 1024 for value in expected)
frames = b"".join(len(value).to_bytes(2, "big") + value for value in expected)
binary = Path("bazel-bin/auth_fixture")
run = subprocess.run([str(binary)], input=frames, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, timeout=30, check=False)
if run.returncode != 0 or run.stderr:
    raise SystemExit("Synthetic auth width/byte fixture failed")
try:
    lines = run.stdout.decode("ascii").splitlines()
    # The only accepted stdout lines are numeric length and exact match bit.
    tokens = [line.split(" ") for line in lines[:len(expected)]]
    if any(len(pair) != 2 or not pair[0].isdecimal() or pair[1] != "1" for pair in tokens):
        raise ValueError("non-count or mismatch output")
    actual = [int(pair[0]) for pair in tokens]
    if actual != [len(value) for value in expected]:
        raise ValueError("width mismatch")
    # Independently specified fixed outcomes, not a reconstruction of the
    # reducer implementation or a dynamic expectation from its stdout.
    flow_expected = [
        "F 400 0", "F 1 0", "F 1001 3", "F 1002 2",
        "F 404 0", "F 401 0", "F 1003 0", "F 2 0",
        "F 403 0", "F 3 0", "F 1004 3", "F 400 0",
        "F 1004 1", "F 1004 2", "F 1005 2", "F 1005 1",
        "F 1003 2", "F 1003 3",
    ]
    if lines[len(expected):] != flow_expected:
        raise ValueError("decision mismatch")
except (UnicodeError, ValueError):
    raise SystemExit("Synthetic auth width/byte mismatch") from None
print("Independent JSON/UTF-8 decoded byte counts and exact bytes matched:", len(expected))
print("Independent fixed redacted flow decisions matched:", len(flow_expected))
