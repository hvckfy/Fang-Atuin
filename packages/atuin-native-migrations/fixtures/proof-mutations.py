# Adapted from Fang's Apache-2.0 dual-theorem mutation checker; see LICENSE-FANG-FIXTURE.
"""Hosted-only semantic rejection controls for application migration admission.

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
INPUTS = ("packages/atuin-native-migrations",)
CASES = (
    ("admissible", "prefix == 0 || prefix == 3", "prefix == 0 || prefix == 4", "authorize unreviewed prefix"),
    ("admissible", "target == 3 || target == 22", "target == 3 || target == 21", "authorize unreviewed target"),
    ("admissible", ") && (target", ") || (target", "omit initial joint authorization"),
    ("admissible", "prefix == 9 || prefix == 13", "prefix == 10 || prefix == 13", "replace original nine with unreviewed ten"),
    ("admissible", "prefix == 19 || prefix == 21", "prefix == 19 || prefix == 20", "replace original twenty-one with unreviewed twenty"),
    ("admissible", "prefix == 13 || prefix == 19", "prefix == 13 || prefix == 18", "replace original nineteen with unreviewed eighteen"),
    ("admissible", "prefix == 21) && target == 22", "prefix == 21) && target == 3", "allow reverse historical targets"),
    ("admissible", "prefix == 21) && target", "prefix == 21) || target", "omit late joint authorization"),
    ("ready_report", "else { prefix == 22 }", "else { prefix == 21 }", "authorize incomplete observed report"),
    ("ready_report", "else { prefix == 22 }", "else { prefix == 23 }", "authorize future observed report"),
    ("ready_report", "if created { false }", "if created { true }", "authorize a created ledger"),
)
EQUIVALENTS = (
    ("prefix == 0 || prefix == 3", "prefix == 3 || prefix == 0"),
    ("else { prefix == 22 }", "else { 22 == prefix }"),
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
        "//:atuin_native_migrations",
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
            r"Checking the theorem of (//:atuin_native_migrations(?:\.tests)?) failed: .*"
            r"error executing RattleTheorem command \(from _library rule target \1\)",
            error.group(),
        )
        end = action_errors[index + 1].start() if index + 1 < len(action_errors) else len(run.stdout)
        if not owner or not re.search(diagnostic, run.stdout[error.end():end], re.MULTILINE):
            raise AssertionError(f"unattributed theorem/action rejection for {name}")
        owners.add(owner.group(1))
    if owners != {"//:atuin_native_migrations", "//:atuin_native_migrations.tests"}:
        raise AssertionError(f"both production and test theorem must reject {name}: {sorted(owners)}")


def main():
    snapshot = subprocess.check_output(
        ["git", "archive", "HEAD", "--", *INPUTS], cwd=ROOT, timeout=60,
    )
    with tempfile.TemporaryDirectory(prefix="fang-atuin-native-migration-proof-") as directory:
        work = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(snapshot), mode="r:") as archive:
            archive.extractall(work, filter="data")
        work = work / "packages" / "atuin-native-migrations"
        bounds = work / BOUNDS
        original = bounds.read_bytes().decode("utf-8")
        try:
            equivalent = original
            for old, new in EQUIVALENTS:
                equivalent = replace_one(equivalent, old, new)
            bounds.write_bytes(equivalent.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("equivalent guard did not prove")
            print("equivalent migration admission guard accepted", flush=True)
            for name, old, new, description in CASES:
                bounds.write_bytes(replace_one(original, old, new).encode("utf-8"))
                print(f"{name} ({description}): {old!r} -> {new!r}", flush=True)
                require_rejection(build(work, negative=True), name)
                print(f"both production and test theorem reject {name}: {description}", flush=True)
                bounds.write_bytes(original.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("restored original migration admission guards did not prove")
            if bounds.read_bytes() != original.encode("utf-8"):
                raise AssertionError("restored source bytes differ")
            print("restored original migration admission guards accepted", flush=True)
        finally:
            bounds.write_bytes(original.encode("utf-8"))
            subprocess.run(["bazel", "shutdown"], cwd=work, check=False, timeout=60)


if __name__ == "__main__":
    main()
