"""Independent stdlib JSON semantic witness for the synthetic record fixture."""

import json
import subprocess

raw = subprocess.check_output(["./bazel-bin/record_fixture"], timeout=10)
assert len(raw) <= 65536
seen = json.loads(raw.decode("utf-8"))
expected = [
    {
        "id": "00000000-0000-0000-0000-000000000001",
        "idx": 9007199254740993,
        "host": {"id": "00000000-0000-0000-0000-000000000002", "name": ""},
        "timestamp": 9223372036854775807,
        "version": "V99-é",
        "tag": "Packfile-☃",
        "data": {
            "data": 'opaque\n"token',
            "content_encryption_key": '{"wpk":"A","kid":"B"}',
        },
    }
]
assert seen == expected
assert type(seen[0]["idx"]) is int and type(seen[0]["timestamp"]) is int
print("Independent exact synthetic record JSON and integer witness passed")
