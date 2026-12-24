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
    },
    {
        "id": "01234567-89ab-cdef-0123-456789abcdef",
        "idx": 7,
        "host": {"id": "ffffffff-ffff-ffff-ffff-ffffffffffff", "name": ""},
        "timestamp": 0,
        "version": "X",
        "tag": "history",
        "data": {"data": "", "content_encryption_key": ""},
    },
]
assert seen == expected
assert all(type(item["idx"]) is int and type(item["timestamp"]) is int for item in seen)
print("Independent exact synthetic record JSON and integer witness passed")
