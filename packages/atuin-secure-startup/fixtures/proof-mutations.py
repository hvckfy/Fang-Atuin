# Adapted from Fang's Apache-2.0 dual-theorem mutation checker; see packages/atuin-native-migrations/LICENSE-FANG-FIXTURE and repository LICENSE.
"""Hosted-only semantic rejection controls for optional secure startup admission.

Do not infer a semantics failure from a failed build alone. All edits are
isolated in one temporary source snapshot of the exact checked-out commit.
"""
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile


PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE.parents[1]
BOUNDS = Path("src/policy.rt")
CASES = (
    ("bounded_field", "if n == 0 { false } else { n <= maximum }", "if n == 0 { true } else { n <= maximum }", "accept empty configuration"),
    ("bounded_field", "n <= maximum", "n < maximum", "omit exact configuration bound"),
    ("password_bytes", "if n == 0 { false } else { n <= 1024 }", "if n == 0 { true } else { n <= 1024 }", "accept empty password"),
    ("password_bytes", "n <= 1024", "n <= 1025", "accept password overflow sentinel"),
    ("read_fits", "if used > 1025 { return false; }", "if used >= 1025 { return false; }", "omit exact used byte bound"),
    ("read_fits", "reported <= 1025 - used", "reported < 1025 - used", "omit exact read fit"),
    ("read_fits", "reported <= 1025 - used", "reported <= 1025 - used + 1", "accept read overreport"),
    ("may_listen", "if cancelled { false } else { ready }", "if cancelled { true } else { ready }", "allow cancelled startup"),
    ("may_listen", "if cancelled { false } else { ready }", "if cancelled { false } else { true }", "allow refused readiness"),
    ("service_capacity", "{ 1 <= capacity && capacity <= 100 }", "{ 0 <= capacity && capacity <= 100 }", "admit zero service slots"),
    ("service_capacity", "{ 1 <= capacity && capacity <= 100 }", "{ 1 < capacity && capacity <= 100 }", "omit one slot"),
    ("service_capacity", "{ 1 <= capacity && capacity <= 100 }", "{ 1 <= capacity && capacity < 100 }", "omit configured capacity 100"),
    ("service_capacity", "{ 1 <= capacity && capacity <= 100 }", "{ 1 <= capacity && capacity <= 101 }", "admit 101 service slots"),
    ("probe_admitted", "{ ((identity && role_ok) && tls) && idle }", "{ (role_ok && tls) && idle }", "ignore exact identity"),
    ("probe_admitted", "{ ((identity && role_ok) && tls) && idle }", "{ (identity && tls) && idle }", "ignore role admission"),
    ("probe_admitted", "{ ((identity && role_ok) && tls) && idle }", "{ (identity && role_ok) && idle }", "ignore TLS status"),
    ("probe_admitted", "{ ((identity && role_ok) && tls) && idle }", "{ (identity && role_ok) && tls }", "ignore exact Idle"),
    ("stock_witness_profile", "if protected { false } else { true }", "if protected { true } else { true }", "allow protected fallback to stock health"),
    ("stock_witness_profile", "if protected { false } else { true }", "if protected { false } else { false }", "omit absent-profile stock witness"),
)
EQUIVALENTS = (
    ("if n == 0 { false } else { n <= maximum }", "if 0 == n { false } else { n <= maximum }"),
    ("if cancelled { false } else { ready }", "if !cancelled { ready } else { false }"),
    ("{ 1 <= capacity && capacity <= 100 }", "{ capacity <= 100 && 1 <= capacity }"),
    ("{ ((identity && role_ok) && tls) && idle }", "{ identity && (role_ok && (tls && idle)) }"),
    ("if protected { false } else { true }", "if !protected { true } else { false }"),
)



def build(directory, negative=False):
    # The default root build checks the shared library and the independent
    # crate-with-tests. For each planted defect, let both actions finish even
    # if one rejects it first. Positive controls keep the ordinary build.
    flags = ["--keep_going"] if negative else []
    command = [
        "bazel", "build", *flags,
        "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
        "--sandbox_default_allow_network=false", "--color=no", "--curses=no",
        "--@fang_openssl_backend//:mode=" + os.environ["MODE"],
        "//:atuin_secure_startup",
    ]
    completed = subprocess.run(
        command, cwd=directory, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, timeout=1200,
    )
    print(completed.stdout, flush=True)
    return completed


def replace_one(source, old, new):
    if old == new or source.count(old) != 1:
        raise AssertionError(f"mutation anchor {old!r} is not unique")
    return source.replace(old, new, 1)


def require_rejection(run, name):
    diagnostic = (
        r"^error: `policy-" + re.escape(name) + "`"
        + r" has goals that its tactic doesn't prove\n[ ]+--> src/policy\.rt:\d+:\d+$"
    )
    errors = re.findall(r"^error: .*", run.stdout, re.MULTILINE)
    matches = re.findall(diagnostic, run.stdout, re.MULTILINE)
    if run.returncode != 1 or not matches or len(matches) != len(errors):
        raise AssertionError(f"no targeted production proof rejection for {name}")

    # Attribute a matching semantic diagnostic to each actual theorem action.
    # An unrelated Bazel error, compiler crash or failure confined to the
    # generated test crate cannot stand in for the shared library rejection.
    action_errors = list(re.finditer(r"^ERROR: .*", run.stdout, re.MULTILINE))
    owners = set()
    for index, error in enumerate(action_errors):
        if error.group() == "ERROR: Build did NOT complete successfully":
            continue
        owner = re.search(
            r"Checking the theorem of (//:atuin_secure_startup(?:\.tests)?) failed: .*"
            r"error executing RattleTheorem command \(from _library rule target \1\)",
            error.group(),
        )
        end = action_errors[index + 1].start() if index + 1 < len(action_errors) else len(run.stdout)
        if not owner or not re.search(diagnostic, run.stdout[error.end():end], re.MULTILINE):
            raise AssertionError(f"unattributed theorem/action rejection for {name}")
        owners.add(owner.group(1))
    if owners != {"//:atuin_secure_startup", "//:atuin_secure_startup.tests"}:
        raise AssertionError(f"both production and test theorem must reject {name}: {sorted(owners)}")


def main():
    snapshot = subprocess.check_output(
        ["git", "archive", "HEAD"], cwd=ROOT, timeout=60,
    )
    with tempfile.TemporaryDirectory(prefix="fang-atuin-secure-startup-proof-") as directory:
        work = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(snapshot), mode="r:") as archive:
            archive.extractall(work, filter="data")
        work = work / "packages" / "atuin-secure-startup"
        bounds = work / BOUNDS
        original = bounds.read_bytes().decode("utf-8")
        try:
            equivalent = original
            for old, new in EQUIVALENTS:
                equivalent = replace_one(equivalent, old, new)
            bounds.write_bytes(equivalent.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("equivalent guard did not prove")
            print("equivalent secure startup admission guard accepted", flush=True)
            for name, old, new, description in CASES:
                bounds.write_bytes(replace_one(original, old, new).encode("utf-8"))
                print(f"{name} ({description}): {old!r} -> {new!r}", flush=True)
                require_rejection(build(work, negative=True), name)
                print(f"both production and test theorem reject {name}: {description}", flush=True)
                bounds.write_bytes(original.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("restored original secure startup admission guards did not prove")
            if bounds.read_bytes() != original.encode("utf-8"):
                raise AssertionError("restored source bytes differ")
            print("restored original secure startup admission guards accepted", flush=True)
        finally:
            bounds.write_bytes(original.encode("utf-8"))
            subprocess.run(["bazel", "shutdown"], cwd=work, check=False, timeout=60)


if __name__ == "__main__":
    main()
