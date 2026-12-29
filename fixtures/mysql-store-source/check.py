"""Read-only finite source fixture for the selected stock MySQL store migrations.

No SQL is executed, no backend connection is opened and no external checkout
is required. The roster includes metadata references to three excluded files.
"""

from copy import deepcopy
from hashlib import sha1, sha384
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DIRECTORY_TREE = "e20d739bd3098f70ca6af6afac884381b7258560"
PROVENANCE = {
    "repository": "atuinsh/atuin",
    "revision": "d57805f70157da858c3d7fb6644315cc7720f1dc",
    "release": "v18.29.0",
    "directory": "crates/atuin-server/src/db/mysql/migrations",
    "gitTree": DIRECTORY_TREE,
    "licenseGit": "d3c903dd6dd194bee0250fad5272c4651659e15f",
    "sqlxVersion": "0.9.1",
    "sqlxRevision": "30f4eae0793ecaafbf6808623c84ff57e8001222",
    "sqlxMigrationChecksumSourceGit": "878139fc6d9a5315c82352bd3697d3f713d3ecf3",
}
ROSTER = [
    ("20231203124112_create-store.sql", 1045),
    ("20240108124830_create-history.sql", 652),
    ("20240108124831_create-sessions.sql", 121),
    ("20240621110730_create-users.sql", 501),
    ("20240702094825_create-store-idx-cache.sql", 268),
    ("20260827000000_drop-store-idx-cache.sql", 38),
]
SPANS = {
    "20231203124112_create-store.sql": [
        ("create_store_table", 0, 975), ("create_record_index", 977, 1043),
    ],
    "20240702094825_create-store-idx-cache.sql": [
        ("create_cache_table", 0, 185), ("create_cache_index", 187, 267),
    ],
    "20260827000000_drop-store-idx-cache.sql": [
        ("drop_cache_table", 0, 37),
    ],
}
WHITESPACE = b" \t\r\n"
BASE_FIELDS = {"name", "mode", "git", "bytes", "scope"}
SPAN_FIELDS = {"label", "start", "end", "sha384"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_bounded(path, maximum):
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    require(len(data) <= maximum, "fixture exceeds byte limit")
    return data


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate JSON member")
        result[key] = value
    return result


def git_object(kind, data):
    header = kind + b" " + str(len(data)).encode("ascii") + b"\0"
    return sha1(header + data, usedforsecurity=False).hexdigest()


def verify(inventory, selected, license_bytes):
    require(isinstance(inventory, dict)
            and set(inventory) == {"schema", "upstream", "files"}
            and type(inventory["schema"]) is int and inventory["schema"] == 1
            and inventory["upstream"] == PROVENANCE, "unexpected manifest format or pin")
    require(git_object(b"blob", license_bytes) == PROVENANCE["licenseGit"],
            "license provenance mismatch")
    require(set(selected) == set(SPANS), "selected byte roster mismatch")
    entries = inventory["files"]
    require(isinstance(entries, list) and len(entries) == len(ROSTER),
            "migration roster length mismatch")

    directory = bytearray()
    for entry, (name, size) in zip(entries, ROSTER):
        included = name in SPANS
        fields = BASE_FIELDS | ({"sha384", "spans"} if included else set())
        require(isinstance(entry, dict) and set(entry) == fields, "migration fields mismatch")
        require(entry["name"] == name and entry["mode"] == "100644"
                and type(entry["bytes"]) is int and entry["bytes"] == size
                and entry["scope"] == ("selected" if included else "metadata-only"),
                "migration roster entry mismatch")
        digest = entry["git"]
        require(isinstance(digest, str) and len(digest) == 40
                and all(c in "0123456789abcdef" for c in digest), "invalid Git blob id")
        directory.extend(b"100644 " + name.encode("ascii") + b"\0" + bytes.fromhex(digest))
        if not included:
            continue
        data = selected[name]
        require(len(data) == size and git_object(b"blob", data) == digest,
                "selected migration bytes differ")
        require(sha384(data).hexdigest() == entry["sha384"], "whole-source SHA-384 mismatch")

        spans = entry["spans"]
        expected = SPANS[name]
        require(isinstance(spans, list) and len(spans) == len(expected),
                "statement span count mismatch")
        cursor = 0
        for span, (label, start, end) in zip(spans, expected):
            require(isinstance(span, dict) and set(span) == SPAN_FIELDS
                    and span["label"] == label
                    and type(span["start"]) is int and span["start"] == start
                    and type(span["end"]) is int and span["end"] == end,
                    "statement span mismatch")
            require(cursor <= start < end <= len(data)
                    and not data[cursor:start].strip(WHITESPACE), "uncovered source bytes")
            statement = data[start:end]
            require(statement.endswith(b";") and sha384(statement).hexdigest() == span["sha384"],
                    "statement source differs")
            cursor = end
        require(not data[cursor:].strip(WHITESPACE), "uncovered trailing source bytes")

    # This reconstructs the published directory tree from all six metadata
    # entries. It does not retrieve the bytes of the three excluded files.
    require(git_object(b"tree", bytes(directory)) == DIRECTORY_TREE,
            "upstream directory metadata mismatch")


def expect_refusal(label, check):
    try:
        check()
    except ValueError:
        return
    raise AssertionError("incorrectly admitted " + label)


def controls(inventory, selected, license_bytes):
    def altered(label, change):
        candidate = deepcopy(inventory)
        change(candidate["files"])
        expect_refusal(label, lambda: verify(candidate, selected, license_bytes))

    def wrong_digest(entries):
        entries[0]["sha384"] = "0" * 96

    def wrong_excluded_blob(entries):
        entries[1]["git"] = "0" * 40

    def wrong_span(entries):
        entries[0]["spans"][0]["end"] -= 1

    def wrongly_selected(entries):
        entries[1]["scope"] = "selected"

    altered("reordered metadata", lambda entries: entries.reverse())
    altered("omitted migration", lambda entries: entries.pop(1))
    altered("changed SHA-384", wrong_digest)
    altered("changed excluded blob ID", wrong_excluded_blob)
    altered("truncated span", wrong_span)
    altered("expanded scope", wrongly_selected)

    changed_bytes = dict(selected)
    name = ROSTER[0][0]
    changed_bytes[name] = selected[name][:-1] + b" "
    expect_refusal("same-length whitespace drift",
                   lambda: verify(inventory, changed_bytes, license_bytes))
    absent = dict(selected)
    del absent[name]
    expect_refusal("omitted selected bytes", lambda: verify(inventory, absent, license_bytes))
    expect_refusal("changed license", lambda: verify(inventory, selected, license_bytes + b"\n"))
    expect_refusal("duplicate manifest key",
                   lambda: json.loads('{"schema":1,"schema":1}', object_pairs_hook=unique_object))


def main():
    inventory = json.loads(read_bounded(ROOT / "inventory.json", 16_384),
                           object_pairs_hook=unique_object)
    # File paths come only from the fixed finite roster, never the manifest.
    selected = {
        name: read_bounded(ROOT / "migrations" / name, size)
        for name, size in ROSTER if name in SPANS
    }
    license_bytes = read_bounded(ROOT / "LICENSE-ATUIN-MIGRATIONS", 4096)
    verify(inventory, selected, license_bytes)
    controls(inventory, selected, license_bytes)
    print("Selected MySQL migration source: 3 files, 5 spans, 1351 bytes;")
    print("directory metadata: 6 entries; 10 refusal controls passed.")
    print("No SQL, live MySQL, SQLx migration engine or application executed.")


if __name__ == "__main__":
    main()
