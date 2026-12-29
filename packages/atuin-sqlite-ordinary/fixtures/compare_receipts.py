"""Compare only bounded ordinary synthetic selected-result receipts.

The future reviewed hosted runner must separately prove build/source identity,
successful bounded execution and disposal of both owned databases. This does
not execute either fixture, accept partial output or infer full backend parity.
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
    if len(sys.argv) != 3:
        raise ValueError("expected native and reference receipt paths")
    expected = bounded(Path(__file__).with_name("expected-receipt.txt"))
    native = bounded(sys.argv[1])
    reference = bounded(sys.argv[2])
    if native != expected or reference != expected or native != reference:
        raise ValueError("ordinary receipt mismatch")
    print("Ordinary selected SQLite fixture receipts match.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError):
        raise SystemExit("ordinary selected SQLite comparison refused") from None
