"""Isolate and reject exact theorem defects in the disposable fixture only."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parent
OPTIONS = ["--color=no", "--curses=no", "--keep_going",
           "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
           "--@fang_openssl_backend//:mode=" + os.environ["MODE"],
           "--sandbox_default_allow_network=false"]
GUARD = "{ (((identity && tls) && role_ok) && marker) && idle }"
HEX = "{ (byte >= 48 && byte <= 57) || (byte >= 97 && byte <= 102) }"
CASES = [
    ("equivalent", GUARD, "{ identity && (tls && (role_ok && (marker && idle))) }", None),
    ("identity", GUARD, "{ ((tls && role_ok) && marker) && idle }", "may_touch"),
    ("tls", GUARD, "{ ((identity && role_ok) && marker) && idle }", "may_touch"),
    ("role", GUARD, "{ ((identity && tls) && marker) && idle }", "may_touch"),
    ("marker", GUARD, "{ ((identity && tls) && role_ok) && idle }", "may_touch"),
    ("idle", GUARD, "{ ((identity && tls) && role_ok) && marker }", "may_touch"),
    ("hex-digit-boundary", HEX, "{ (byte >= 47 && byte <= 57) || (byte >= 97 && byte <= 102) }", "fixed_hex_byte"),
    ("hex-letter-boundary", HEX, "{ (byte >= 48 && byte <= 57) || (byte >= 97 && byte <= 103) }", "fixed_hex_byte"),
]


def check(work, name, theorem=None):
    run = subprocess.run(["bazel", "build", *OPTIONS, "//:legacy_auth_fixture.crate"],
                         cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, timeout=1200)
    if theorem is None:
        if run.returncode != 0:
            print(run.stdout, flush=True)
            raise SystemExit("positive fixture theorem failed")
        print(name + ": check passed", flush=True)
        return
    wanted = r"^error: `policy-" + theorem + r"` has goals that its tactic doesn't prove\n[ ]+--> src/policy\.rt:\d+:\d+$"
    matches = re.findall(wanted, run.stdout, re.MULTILINE)
    errors = re.findall(r"^error: .+$", run.stdout, re.MULTILINE)
    actions = [line for line in run.stdout.splitlines() if line.startswith("ERROR: ")
               and line != "ERROR: Build did NOT complete successfully"]
    owner = re.compile(r"Checking the theorem of (//:legacy_auth_fixture(?:\.crate|\.tests)) failed: .*"
                       r"error executing RattleTheorem command \(from _library rule target \1\)")
    actual = [owner.search(line) for line in actions]
    if (run.returncode != 1 or not matches or len(matches) != len(errors)
            or not actions or any(m is None for m in actual)
            or "//:legacy_auth_fixture.crate" not in {m.group(1) for m in actual}):
        print(run.stdout, flush=True)
        raise SystemExit("unattributed semantic rejection: " + name)
    # This dedicated fixture has one required library owner, not a claim of
    # a dual unit-test action unless the additional owner is actually present.
    print(name + ": exact fixture theorem rejected", flush=True)


def main():
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for f in (".bazelversion", ".bazelrc", "MODULE.bazel", "BUILD.bazel"):
            shutil.copyfile(ROOT / f, work / f)
        for d in ("src", "proofs"):
            shutil.copytree(ROOT / d, work / d)
        path = work / "src/policy.rt"
        original = path.read_text(encoding="utf-8")
        check(work, "clean")
        for name, old, new, theorem in CASES:
            if original.count(old) != 1:
                raise SystemExit("missing unique fixture theorem control")
            path.write_text(original.replace(old, new), encoding="utf-8")
            check(work, name, theorem)
        path.write_text(original, encoding="utf-8")
        if path.read_text(encoding="utf-8") != original:
            raise SystemExit("fixture source not restored")
        check(work, "restored")


if __name__ == "__main__":
    main()
