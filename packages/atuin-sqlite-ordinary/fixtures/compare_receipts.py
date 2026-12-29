"""Compare only bounded original or migrated ordinary synthetic receipts.

The hosted runner must separately prove build/source identity, successful
bounded execution and disposal of its owned databases. This does not execute
either fixture, accept partial output or infer full backend parity.
"""
from pathlib import Path
import sys

MAX_RECEIPT_BYTES = 4096


def bounded(path):
    with open(path, "rb") as stream:
        data = stream.read(MAX_RECEIPT_BYTES + 1)
    if not 0 < len(data) <= MAX_RECEIPT_BYTES:
        raise ValueError("wrong ordinary receipt size")
    return data


def main():
    if len(sys.argv) == 3:
        expected_name = "expected-receipt.txt"
        native_path, reference_path = sys.argv[1:]
        label = "Ordinary selected SQLite fixture receipts match."
    elif len(sys.argv) == 4 and sys.argv[1] == "--migrated":
        expected_name = "expected-migrated-receipt.txt"
        native_path, reference_path = sys.argv[2:]
        label = "Ordinary migrated SQLite fixture receipts match."
    else:
        raise ValueError("expected native and reference receipt paths")
    expected = bounded(Path(__file__).with_name(expected_name))
    native = bounded(native_path)
    reference = bounded(reference_path)
    if native != expected or reference != expected or native != reference:
        raise ValueError("ordinary receipt mismatch")
    print(label, flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError):
        raise SystemExit("ordinary selected SQLite comparison refused") from None
