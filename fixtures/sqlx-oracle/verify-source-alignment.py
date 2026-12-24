"""Read-only source alignment for the pinned upstream CI-only SQLx oracle.

No database, SQL execution or generic migration parser. Actual reference
execution is separately performed by the temporary upstream Rust test.
"""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import tomllib
import zlib

HERE = Path(__file__).resolve().parent
ATUIN_PIN = "d57805f70157da858c3d7fb6644315cc7720f1dc"
APP_SOURCE_BASE = "3cd04b2d5db94cced0ce89fdf4ab6c02ffd6016d"
LEDGER_BLOB = "8018bf3b1aa21b74f4c0b4897da3b6f327d71f05"
NATIVE_BLOB = "82a47722a3eb7457fc4aa6ad07747c5f24101f14"
CARGO_LOCK_BLOB = "7983c1aa0fb8550a230fd73a9fa1d85e6ef82b4c"
SQLX_CRATES = {
    "sqlx": "edb1dddfbdfe5fb99dba0541a87b2edb8adbd59e45815db22d32d4fbbb8813dd",
    "sqlx-core": "c08f9787cc5aff062567dea2205f8ae37a617b04342633ab4f74944858ea6072",
    "sqlx-postgres": "b0e9e02f764a1fe640eeefc8eb33eeddd274204654ec9f2db8ff851a1dee2364",
}
MIGRATIONS = "crates/atuin-server/src/db/postgres/migrations"
SCHEMA = "packages/atuin-postgres-schema"
TAGS = {
    "CREATE TABLE", "CREATE INDEX", "CREATE FUNCTION", "CREATE TRIGGER",
    "ALTER TABLE", "CREATE TYPE", "DROP TABLE", "DROP TRIGGER", "DROP FUNCTION",
}

def git_head(path):
    return subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "HEAD"], timeout=10,
        text=True,
    ).strip()

def native_ledger(path):
    # This is deliberately tied to the exact current app declaration shape,
    # not a general Rattle source parser. Refuse an unreviewed representation.
    source = path.read_text(encoding="utf-8")
    match = re.search(
        r"pub\(super\) const EXPECTED: \[\(i64, \[u8; 48\]\); 22\] = \[\n(.*)\n\];",
        source, re.DOTALL,
    )
    assert match is not None, "native ledger representation changed"
    rows = []
    for line in match.group(1).splitlines():
        row = re.fullmatch(r"\s*\(([0-9]+), \[([^\]]+)\]\),", line)
        assert row is not None, "unexpected native ledger row"
        values = row.group(2).split(", ")
        assert len(values) == 48
        assert all(re.fullmatch(r"0x[0-9a-f]{2}", value) for value in values)
        rows.append((int(row.group(1)), bytes(int(value, 16) for value in values).hex()))
    assert len(rows) == 22
    return rows

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def check(reference, application, expected_head):
    assert git_head(reference) == ATUIN_PIN
    assert git_head(application) == expected_head
    assert blob((reference / "Cargo.lock").read_bytes()) == CARGO_LOCK_BLOB
    toolchain = tomllib.loads((reference / "rust-toolchain.toml").read_text(encoding="utf-8"))
    assert toolchain["toolchain"]["channel"] == "1.98.0"
    lock = tomllib.loads((reference / "Cargo.lock").read_text(encoding="utf-8"))
    for name, checksum in SQLX_CRATES.items():
        packages = [p for p in lock["package"] if p["name"] == name]
        assert len(packages) == 1
        assert packages[0]["version"] == "0.9.1"
        assert packages[0]["source"] == "registry+https://github.com/rust-lang/crates.io-index"
        assert packages[0]["checksum"] == checksum
    assert 0x3d32ad9e * zlib.crc32(b"fang_oracle_lock") == 754453546011436266
    source_path = reference / MIGRATIONS
    schema = application / SCHEMA
    assert blob((schema / "fixtures/upstream-ledger.json").read_bytes()) == LEDGER_BLOB
    assert blob((schema / "src/ledger.rt").read_bytes()) == NATIVE_BLOB
    ledger = json.loads((schema / "fixtures/upstream-ledger.json").read_text(
        encoding="utf-8"))
    witness = json.loads((HERE / "atuin-v1829-span-witness.json").read_text(
        encoding="utf-8"))
    assert ledger["commit"] == witness["upstream"]["commit"] == ATUIN_PIN
    assert witness["base"] == APP_SOURCE_BASE
    assert ledger["version"] == witness["upstream"]["tag"] == "v18.29.0"
    assert ledger["sqlx"] == witness["sqlx_version"] == "0.9.1"
    assert ledger["checksum"] == "sha384"
    entries = ledger["migrations"]
    assert len(entries) == len(witness["files"]) == witness["file_count"] == 22
    assert native_ledger(schema / "src/ledger.rt") == [
        (entry["version"], entry["sha384"]) for entry in entries
    ]
    assert [entry["filename"] for entry in entries] == sorted(
        p.name for p in source_path.glob("*.sql") if p.is_file()
    )
    total = span_count = max_source = max_span = previous = 0
    for entry, layout in zip(entries, witness["files"]):
        version = entry["version"]
        assert version == layout["version"] > previous
        previous = version
        filename = entry["filename"]
        filename_match = re.fullmatch(r"([0-9]+)_(.+)\.sql", filename)
        assert filename_match is not None
        assert int(filename_match.group(1)) == version
        assert filename_match.group(2).replace("_", " ") == entry["description"]
        data = (source_path / filename).read_bytes()
        assert 1 <= len(data) <= 65536
        assert data.decode("utf-8").encode("utf-8") == data
        assert b"\0" not in data and not data.startswith(b"-- no-transaction")
        assert hashlib.sha384(data).hexdigest() == entry["sha384"]
        assert blob(data) == entry["blob"]
        max_source = max(max_source, len(data))
        total += len(data)
        cursor = 0
        spans = layout["spans"]
        assert 1 <= len(spans) <= 64
        for span in spans:
            start, end = span["start"], span["end"]
            assert cursor == start < end <= len(data)
            fragment = data[start:end]
            assert fragment.decode("utf-8").encode("utf-8") == fragment
            assert hashlib.sha384(fragment).hexdigest() == span["sha384"]
            # The exact expected command is source-reviewed metadata, not
            # inferred by this verifier; actual server evidence is pending.
            assert span["expected_command"] in TAGS
            cursor = end
            max_span = max(max_span, len(fragment))
            span_count += 1
        assert cursor == len(data)
    assert total == witness["total_source_bytes"] == 9000
    assert span_count == witness["span_count"] == 35
    assert max_source == witness["max_source_bytes"] == 1512
    assert max_span == witness["max_span_bytes"] == 940
    matrix = witness["historical_prefixes"]
    assert [row["prefix"] for row in matrix] == [3, 9, 13, 19, 21]
    for row in matrix:
        assert row["version"] == entries[row["prefix"] - 1]["version"]
    print("Aligned 22 native ledger entries, whole source IDs/SHA-384 and 35 "
          "reviewed ranges; exact historical prefix selection checked. "
          "No execution or command-tag verification.")

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: verify-source-alignment.py REFERENCE_CHECKOUT APP_CHECKOUT EXPECTED_HEAD")
    check(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
