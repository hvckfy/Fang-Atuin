"""Stdlib semantic witness for synthetic status and decoded query profiles.

No actual HTTP extraction, database authority or capability is exercised.
"""
import json
import subprocess
from urllib.parse import parse_qs
from uuid import UUID


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise AssertionError("duplicate JSON object name")
        out[key] = value
    return out


def run(mode):
    raw = subprocess.check_output(["./bazel-bin/status_query_fixture", mode], timeout=30)
    assert 2 <= len(raw) <= 1048576
    return len(raw), json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)


_, status = run("status")
expected = {"hosts": {
    "00000000-0000-0000-0000-000000000001": {"": 0, "History": 7},
    "00000000-0000-0000-0000-000000000002": {"history": 9007199254740993,
                                               'z\n"\\é': 9223372036854775807},
}}
assert status == expected
assert all(type(i) is int for tags in status["hosts"].values() for i in tags.values())

size, large = run("large")
assert 65536 < size <= 1048576
assert large == {"hosts": {f"00000000-0000-0000-0000-{i:012x}": {"\x01"*1024: i}
                           for i in range(128)}}
assert all(type(i) is int for tags in large["hosts"].values() for i in tags.values())

for mode, encoded in (
    ("query-max", "host=urn%3Auuid%3A00000000-0000-0000-0000-000000000001&tag=Old+%2B+%252F+%E2%98%83&start=0009223372036854775807&count=00100"),
    ("query-absent", "host=%7B00000000-0000-0000-0000-000000000002%7D&tag=&count=0"),
):
    # Independently derive the typed expected semantics from representative
    # form encoding. The Rattle fixture receives the already-decoded pairs;
    # neither fixture claims to implement the HTTP extraction/percent parser.
    pairs = parse_qs(encoded, keep_blank_values=True, strict_parsing=True)
    expected = {"host": str(UUID(pairs["host"][0])), "tag": pairs["tag"][0],
                "count": int(pairs["count"][0]),
                "start": int(pairs["start"][0]) if "start" in pairs else None}
    _, got = run(mode)
    assert got == expected
    assert type(got["count"]) is int
    assert got["start"] is None or type(got["start"]) is int

_, refusals = run("refusals")
assert refusals == {str(i): True for i in range(5)}
print("Independent nested status, exact integers, 128 escaped keys and decoded query profiles passed")
