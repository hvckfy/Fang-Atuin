"""Hosted-only static comparison of the embedded migration source/digest/tag
manifest against the actual immutable upstream checkout and reviewed witnesses.
No SQL is executed by this checker.
"""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

repo = Path(sys.argv[1])
reference = Path(sys.argv[2])
ledger = json.loads((repo / "packages/atuin-postgres-schema/fixtures/upstream-ledger.json").read_text())
witness = json.loads((repo / "fixtures/sqlx-oracle/atuin-v1829-span-witness.json").read_text())
source = (repo / "packages/atuin-native-migrations/src/sources.rt").read_text(encoding="utf-8")
prefix = reference / "crates/atuin-server/src/db/postgres/migrations"
tag_names = {"CREATE TABLE":"CreateTable","CREATE INDEX":"CreateIndex","ALTER TABLE":"AlterTable",
             "CREATE FUNCTION":"CreateFunction","CREATE TRIGGER":"CreateTrigger","CREATE TYPE":"CreateType",
             "DROP TABLE":"DropTable","DROP TRIGGER":"DropTrigger","DROP FUNCTION":"DropFunction"}

def unique(pattern):
    found = re.findall(pattern, source, re.MULTILINE)
    assert len(found) == 1, pattern
    return found[0]

def digest(text):
    return bytes(int(token, 16) for token in text.split(", "))

assert ledger["commit"] == witness["upstream"]["commit"] == "d57805f70157da858c3d7fb6644315cc7720f1dc"
assert len(ledger["migrations"]) == len(witness["files"]) == 22
assert sorted(x.name for x in prefix.glob("*.sql")) == sorted(x["filename"] for x in ledger["migrations"])
assert len(re.findall(r"^const SOURCE_[0-9]{2}: ", source, re.MULTILINE)) == 22
assert len(re.findall(r"^const COMMANDS_[0-9]{2}: ", source, re.MULTILINE)) == 22
assert len(re.findall(r"^\s+ReviewedMigration \{ version: ", source, re.MULTILINE)) == 22
assert len(re.findall(r"^\s+Span \{ start: ", source, re.MULTILINE)) == 35
total = count = 0
for i, (entry, layout) in enumerate(zip(ledger["migrations"], witness["files"]), 1):
    number = f"{i:02}"
    original = (prefix / entry["filename"]).read_bytes()
    assert entry["version"] == layout["version"]
    assert hashlib.sha1(f"blob {len(original)}\0".encode() + original).hexdigest() == entry["blob"]
    assert hashlib.sha384(original).hexdigest() == entry["sha384"]
    literal = unique(r"^const SOURCE_" + number + r': &\[u8\] = (b".*");$')
    assert ast.literal_eval(literal) == original
    commands = unique(r"^const COMMANDS_" + number + r": &\[DdlCommand\] = &\[(.*)\];$")
    assert commands.split(", ") == ["DdlCommand::" + tag_names[s["expected_command"]] for s in layout["spans"]]
    block = unique(r"(?s)^            spans_" + number + r": \[\n(.*?)\n            \],$")
    found = re.findall(r"^                Span \{ start: ([0-9]+), end: ([0-9]+), digest: Digest384::from_bytes\(\[([^\]]+)\]\) \},$", block, re.MULTILINE)
    assert len(found) == len(layout["spans"])
    cursor = 0
    for (start, end, value), expected in zip(found, layout["spans"]):
        start, end = int(start), int(end)
        assert start == cursor == expected["start"] and end == expected["end"] and start < end <= len(original)
        expected_digest = hashlib.sha384(original[start:end]).digest()
        assert expected_digest.hex() == expected["sha384"] and digest(value) == expected_digest
        cursor = end
        count += 1
    assert cursor == len(original)
    pattern = r"^            ReviewedMigration \{ version: " + str(entry["version"]) + r', description: ("[^"]+"), source: SOURCE_' + number + r", digest: Digest384::from_bytes\(\[([^\]]+)\]\), spans: &self.spans_" + number + r", commands: COMMANDS_" + number + r" \},$"
    description, full = unique(pattern)
    assert json.loads(description) == entry["description"] and digest(full).hex() == entry["sha384"]
    total += len(original)
assert total == witness["total_source_bytes"] == 9000 and count == witness["span_count"] == 35
print("Exact embedded source/Git/SHA-384/description/35 span and reviewed command constants: 22 files, 9000 bytes")
