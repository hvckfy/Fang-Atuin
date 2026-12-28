"""Hosted exact semantic controls in a disposable committed source snapshot."""
import argparse
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LIBRARY = "fang_atuin_core"
# Include all local_path_override roots, even when the mutated target
# only uses the HTTP core. Bazel resolves the full module graph first.
INPUTS = (".bazelversion", ".bazelrc", "BUILD.bazel", "MODULE.bazel", "src", "cmd", "proofs",
          "packages/atuin-auth-codec", "packages/atuin-record-codec", "packages/atuin-postgres-records",
          "packages/atuin-record-http-response", "packages/atuin-native-migrations")
CASES = (
    ("prefix_size", "{ size == 0 || (2 <= size && size <= 128) }",
     "{ size == 0 || (2 <= size && size < 128) }"),
    ("prefix_size", "{ size == 0 || (2 <= size && size <= 128) }",
     "{ size == 0 || (1 <= size && size <= 128) }"),
    ("separator", "{ byte == 47 }", "{ byte == 46 }"),
    ("literal_byte", "(65 <= byte && byte <= 90)", "(65 <= byte && byte <= 91)"),
    ("literal_byte", "|| byte == 45 || byte == 95", "|| byte == 45 || byte == 94"),
    ("segment_size", "{ 1 <= size && size <= 32 }", "{ 0 <= size && size <= 32 }"),
    ("segment_size", "{ 1 <= size && size <= 32 }", "{ 1 <= size && size <= 33 }"),
    ("segment_count", "{ 1 <= count && count <= 8 }", "{ 1 <= count && count <= 9 }"),
)
EQUIVALENT = ("{ 1 <= count && count <= 8 }", "{ count >= 1 && count <= 8 }")


def replace_one(source, old, new):
    if old == new or source.count(old) != 1:
        raise AssertionError("ambiguous semantic mutation anchor")
    return source.replace(old, new, 1)


def build(directory, negative=False):
    flags = ["--keep_going"] if negative else []
    command = [
        "bazel", "build", *flags, "--color=no", "--curses=no",
        "--sandbox_default_allow_network=false",
        "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
        "//:" + LIBRARY,
    ]
    completed = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, timeout=1200)
    print(completed.stdout, flush=True)
    return completed


def native(directory):
    command = [
        "bazel", "test", "--color=no", "--curses=no", "--test_output=all",
        "--sandbox_default_allow_network=false",
        "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
        "//:health_test",
    ]
    completed = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, timeout=1200)
    print(completed.stdout, flush=True)
    if completed.returncode != 0:
        raise AssertionError("native equivalent/restored control failed")


def require_rejection(run, name):
    diagnostic = (r"^error: \x60path_policy-" + re.escape(name) + r"\x60"
                  + r" has goals that its tactic doesn't prove\n[ ]+--> src/path_policy\.rt:\d+:\d+$")
    stdout = run.stdout
    matches = list(re.finditer(diagnostic, stdout, re.MULTILINE))
    action_errors = list(re.finditer(r"^ERROR: .*", stdout, re.MULTILINE))
    footer = "ERROR: Build did NOT complete successfully"
    if (run.returncode != 1 or not matches or len(action_errors) != 3
            or action_errors[-1].group() != footer
            or any(error.group() == footer for error in action_errors[:-1])
            or stdout[action_errors[-1].end():].strip()):
        raise AssertionError("missing exact terminal intended build failure for " + name)

    # Every error-like compiler/action header must be one of the known
    # semantic diagnostics, the two exact theorem actions, or the terminal
    # failure footer. Neither FATAL/panic nor unrelated/trailing errors
    # are acceptable even if both expected goals also appear.
    headers = list(re.finditer(
        r"^[ \t]*(?:error(?:\[[^\r\n]*\])?:|fatal\b|panic(?:ked)?\b|thread [^\r\n]* panicked\b)[^\r\n]*$",
        stdout, re.MULTILINE | re.IGNORECASE))
    allowed = {match.start() for match in matches} | {error.start() for error in action_errors}
    if {header.start() for header in headers} != allowed:
        raise AssertionError("unrecognized compiler or fatal diagnostic for " + name)

    owners = {}
    for i, error in enumerate(action_errors[:-1]):
        owner = re.search(
            r"Checking the theorem of (//:" + re.escape(LIBRARY) + r"(?:\.tests)?) "
            r"failed: \(Exit 1\): rattle failed: error executing RattleTheorem command "
            r"\(from _library rule target \1\)",
            error.group())
        end = action_errors[i + 1].start()
        block = stdout[error.end():end]
        attributed = re.findall(diagnostic, block, re.MULTILINE)
        if not owner or not attributed or owner.group(1) in owners:
            raise AssertionError("unattributed, repeated or wrong-exit theorem/action rejection for " + name)
        owners[owner.group(1)] = len(attributed)
    if set(owners) != {"//:" + LIBRARY, "//:" + LIBRARY + ".tests"} or sum(owners.values()) != len(matches):
        raise AssertionError("both actual theorem owners must reject " + name)


def check_diagnostic_fixtures():
    """Finite parser controls; no claim that these are hosted diagnostics."""
    from types import SimpleNamespace

    name = "prefix_size"
    footer = "ERROR: Build did NOT complete successfully\n"
    diag = ("error: \x60path_policy-prefix_size\x60 has goals that its tactic doesn't prove\n"
            " --> src/path_policy.rt:8:1\nfound 1 error\n")

    def block(owner):
        return ("ERROR: BUILD.bazel:3:15: Checking the theorem of " + owner +
                " failed: (Exit 1): rattle failed: error executing RattleTheorem command "
                "(from _library rule target " + owner + ") rattle theorem\n" + diag)

    production = block("//:" + LIBRARY)
    tests = block("//:" + LIBRARY + ".tests")
    good = production + tests + footer
    require_rejection(SimpleNamespace(returncode=1, stdout=good), name)
    require_rejection(SimpleNamespace(returncode=1, stdout=tests + production + footer + "\n"), name)

    def rejected(text, status=1):
        try:
            require_rejection(SimpleNamespace(returncode=status, stdout=text), name)
        except AssertionError:
            return
        raise AssertionError("malformed semantic diagnostic fixture accepted")

    rejected(good, status=0)
    rejected(good, status=2)
    rejected(production + tests)
    rejected(production + footer + tests)
    rejected(good + footer)
    rejected(good + "INFO: unexpected trailing output\n")
    rejected(good + diag)
    rejected(good + "ERROR: unexpected trailing action\n")
    rejected(good + "FATAL: unexpected trailing failure\n")
    rejected("FATAL: unrelated failure\n" + good)
    rejected("error[E0000]: unrelated compiler failure\n" + good)
    rejected("Error: unrelated diagnostic\n" + good)
    rejected(diag + good)
    rejected(production + footer)
    rejected(production + production + footer)
    rejected(production + tests.replace("(Exit 1)", "(Exit 2)") + footer)
    rejected(production.replace("RattleTheorem", "RattleTyping") + tests + footer)
    rejected(production.replace("from _library rule target //:" + LIBRARY,
                                "from _library rule target //:unrelated") + tests + footer)
    rejected(production.replace("src/path_policy.rt", "src/unrelated.rt") + tests + footer)
    rejected(production.replace("path_policy-prefix_size", "path_policy-segment_size") + tests + footer)
    rejected(production + "error: unexpected compiler failure\n" + tests + footer)
    print("Finite semantic diagnostic parser controls passed; no actual theorem action was run", flush=True)


def main():
    snapshot = subprocess.check_output(
        ["git", "archive", "HEAD", "--", *INPUTS], cwd=ROOT, timeout=60)
    with tempfile.TemporaryDirectory(prefix="atuin-mount-prefix-proof-") as directory:
        root = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(snapshot), mode="r:") as archive:
            archive.extractall(root, filter="data")
        work = root
        source = work / "src/path_policy.rt"
        original = source.read_bytes().decode("utf-8")
        try:
            source.write_bytes(replace_one(original, *EQUIVALENT).encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("equivalent mount prefix guard did not prove")
            native(work)
            print("Equivalent mount prefix guard and native tests accepted", flush=True)
            source.write_bytes(original.encode("utf-8"))
            for name, old, new in CASES:
                source.write_bytes(replace_one(original, old, new).encode("utf-8"))
                require_rejection(build(work, negative=True), name)
                print("Both production and test theorem reject " + name, flush=True)
                source.write_bytes(original.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("restored original bounds did not prove")
            native(work)
            print("Restored original bounds and native tests accepted", flush=True)
        finally:
            source.write_bytes(original.encode("utf-8"))
            subprocess.run(["bazel", "shutdown"], cwd=work, check=False, timeout=60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    if args.self_check:
        check_diagnostic_fixtures()
    else:
        main()
