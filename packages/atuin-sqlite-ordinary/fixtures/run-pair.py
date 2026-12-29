"""Run precisely two ordinary synthetic fixtures in distinct private directories.

CI-only: invoke in the pinned hosted workflow; no application database paths.
Keep the engine diagnostic separate from the unchanged logical byte receipt.
"""
import hashlib
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import sys
import tempfile
import time

MAX_OUTPUT = 4096
TIMEOUT = 90
ENGINE = re.compile(
    rb"SQLITE_ENGINE ([0-9]+\.[0-9]+\.[0-9]+(?:\.[0-9]+)?)\|([0-9A-Za-z .:+_-]{1,160})"
)


class FixtureError(Exception):
    """Fixed, non-sensitive receipt or fixture failures."""


def executable(path):
    resolved = Path(path).resolve(strict=True)
    if not resolved.is_file() or not os.access(resolved, os.X_OK):
        raise FixtureError("fixture executable unavailable")
    return resolved


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run_fixture(program, directory):
    database = directory / "fixture.db"
    if stat.S_IMODE(directory.stat().st_mode) != 0o700 or database.exists():
        raise FixtureError("fixture requires a new private directory")

    # Each fixture creates its absent file exclusively; no preexisting DB is
    # opened. Only these programs receive a DB path, and both are local.
    with subprocess.Popen(
        [str(program), str(database)],
        cwd=directory,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        stdout = bytearray()
        stderr = bytearray()
        deadline = time.monotonic() + TIMEOUT
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ, stdout)
                selector.register(process.stderr, selectors.EVENT_READ, stderr)
                while selector.get_map():
                    remain = deadline - time.monotonic()
                    if remain <= 0:
                        raise FixtureError("ordinary fixture timed out")
                    events = selector.select(remain)
                    if not events:
                        raise FixtureError("ordinary fixture timed out")
                    for key, _ in events:
                        result = key.data
                        part = os.read(key.fd, min(4096, MAX_OUTPUT - len(result) + 1))
                        if not part:
                            selector.unregister(key.fileobj)
                            continue
                        result.extend(part)
                        if len(result) > MAX_OUTPUT:
                            raise FixtureError("ordinary fixture output too large")
            if process.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                raise FixtureError("ordinary fixture failed")
        finally:
            # Both source fixtures are single-process. Reap before deleting
            # their caller-owned directory and any SQLite side files.
            if process.poll() is None:
                process.kill()
                process.wait()

    if not stdout:
        raise FixtureError("ordinary fixture produced no receipt")
    raw = bytes(stdout)
    header, separator, logical = raw.partition(b"\n")
    engine = ENGINE.fullmatch(header)
    if not separator or engine is None or not logical:
        raise FixtureError("invalid ordinary engine header")
    return raw, logical, engine.group(1).decode("ascii")


def main():
    if len(sys.argv) != 3:
        raise FixtureError("expected native and reference executables")
    native, reference = (executable(arg) for arg in sys.argv[1:])
    if native == reference:
        raise FixtureError("ordinary fixtures must be different executables")
    native_hash, reference_hash = digest(native), digest(reference)
    if native_hash == reference_hash:
        raise FixtureError("ordinary fixtures must contain different executables")
    fixtures = Path(__file__).resolve().parent

    # These directories are siblings under a new runner-owned root (0700).
    # All receipts and SQLite side files are removed by this exact scope,
    # including on errors. No caller-supplied path or glob is cleaned up.
    with tempfile.TemporaryDirectory(prefix="ordinary-sqlite-", dir=os.environ["RUNNER_TEMP"]) as temporary:
        root = Path(temporary)
        native_dir = root / "native"
        reference_dir = root / "reference"
        native_dir.mkdir(mode=0o700)
        reference_dir.mkdir(mode=0o700)
        print("Running native ordinary fixture.", flush=True)
        native_raw, native_logical, native_version = run_fixture(native, native_dir)
        print("Running reference ordinary fixture.", flush=True)
        reference_raw, reference_logical, _ = run_fixture(reference, reference_dir)
        # Native library pins this version. The stock version is diagnostic,
        # not required to equal native; nothing here asserts engine parity.
        if native_version != "3.55.0":
            raise FixtureError("unexpected native SQLite engine version")
        native_receipt = root / "native.txt"
        reference_receipt = root / "reference.txt"
        native_receipt.write_bytes(native_logical)
        reference_receipt.write_bytes(reference_logical)
        subprocess.run(
            [sys.executable, "-I", str(fixtures / "compare_receipts.py"),
             str(native_receipt), str(reference_receipt)],
            check=True,
            timeout=10,
        )
        if digest(native) != native_hash or digest(reference) != reference_hash:
            raise FixtureError("ordinary executable changed during execution")
        # Only after exact logical comparison and strict header validation:
        # record the complete bounded outputs in the ordinary job log.
        print("Native executable SHA-256:", native_hash, flush=True)
        print(native_raw.decode("ascii"), end="", flush=True)
        print("Reference executable SHA-256:", reference_hash, flush=True)
        print(reference_raw.decode("ascii"), end="", flush=True)
    print("Both owned ordinary database directories removed.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except FixtureError as err:
        # Only the fixed FixtureError messages above; never replay child stderr.
        raise SystemExit(str(err)) from None
    except (OSError, ValueError, subprocess.SubprocessError, KeyError):
        raise SystemExit("ordinary selected SQLite execution refused") from None
