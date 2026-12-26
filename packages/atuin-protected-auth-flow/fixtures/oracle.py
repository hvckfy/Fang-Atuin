"""Finite independent public consumer oracle; hosted only, never a service."""
import pathlib
import resource
import subprocess
import sys
import tempfile

# Fixed scenario code/cleanup pairs from the sequence contract, not decoded
# from implementation source or test stdout. No user/credential data.
EXPECTED = (
    (1, 0), (15, 0), (13, 0), (23, 3), (22, 2),
    (24, 3), (20, 3), (24, 3), (17, 0), (22, 2),
    (22, 1), (2, 0), (11, 0), (23, 0), (22, 2),
    (22, 1), (22, 2), (22, 2), (22, 2), (22, 1),
    (24, 3), (19, 3), (20, 1), (19, 2), (15, 0),
    (23, 2), (23, 2), (23, 2), (23, 2), (20, 2), (19, 2),
    (21, 2), (19, 2), (23, 3), (20, 0), (19, 0), (21, 3),
)
EXPECTED_BYTES = "".join(f"{i} {outcome} {cleanup}\n" for i,(outcome,cleanup) in enumerate(EXPECTED, 1)).encode("ascii")


def validate(status, stdout, stderr):
    if status != 0 or stderr or stdout != EXPECTED_BYTES:
        raise AssertionError("protected public consumer finite oracle refused")


def execute(binary):
    def capped():
        resource.setrlimit(resource.RLIMIT_FSIZE, (8193, 8193))
    with tempfile.TemporaryDirectory(prefix="protected-flow-consumer-") as directory, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.run([str(binary)], cwd=directory, stdin=subprocess.DEVNULL,
            stdout=out, stderr=err, timeout=20, preexec_fn=capped, check=False,
            env={"PATH":"/usr/bin:/bin", "LC_ALL":"C", "LANG":"C", "TZ":"UTC"})
        out.seek(0)
        err.seek(0)
        stdout, stderr = out.read(8193), err.read(8193)
    validate(proc.returncode, stdout, stderr)
    return proc.returncode, stdout, stderr


def controls(status, stdout, stderr):
    validate(status, stdout, stderr)
    rows = stdout.splitlines(keepends=True)
    changes = (
        (status, stdout.replace(b"1 1 0\n", b"1 2 0\n", 1), stderr),
        (status, b"".join(rows[:-1]), stderr),
        (status, stdout + rows[0], stderr),
        (status, rows[1] + rows[0] + b"".join(rows[2:]), stderr),
        (status, stdout[:-1], stderr),
        (status, stdout, b"unrelated\n"),
        (1, stdout, stderr),
    )
    for change in changes:
        if change == (status, stdout, stderr):
            raise AssertionError("consumer output control no-op")
        try:
            validate(*change)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt external oracle accepted")
    return len(changes)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("exact verified consumer executable required")
    binary = pathlib.Path(sys.argv[1]).resolve(strict=True)
    if not binary.is_file():
        raise SystemExit("missing verified consumer executable")
    execute(binary)
    print("37 exact synthetic protected-flow public-consumer outcomes passed")


if __name__ == "__main__":
    main()
