"""Hosted exact semantic controls in a disposable committed source snapshot."""
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "packages/atuin-record-codec"
LIBRARY = "atuin_record_codec"
CASES = (
    ("status_series", "{ count <= 128 }", "{ count < 128 }"),
    ("status_series", "{ count <= 128 }", "{ count <= 129 }"),
    ("tag_bytes", "{ size <= 1024 }", "{ size <= 1025 }"),
    ("duplicate_series", "{ same_host && same_tag }", "{ same_host || same_tag }"),
    ("byte_before", "{ left < right }", "{ left <= right }"),
    ("query_pairs", "{ count <= 16 }", "{ count <= 17 }"),
    ("add_query_bytes", "if width > 8192 - used", "if width >= 8192 - used"),
    ("uuid_spelling_bytes", "{ size == 32 || size == 36 || size == 38 || size == 45 }",
        "{ size == 32 || size == 36 || size == 39 || size == 45 }"),
    ("decimal_byte", "{ byte >= 48 && byte <= 57 }", "{ byte >= 47 && byte <= 57 }"),
    ("decimal_prefix", "value == 922337203685477580 && digit <= 7",
        "value == 922337203685477580 && digit <= 8"),
    ("decimal_prefix", "digit <= 9 && (value <", "digit <= 8 && (value <"),
    ("pg_counter", "{ value <= 9223372036854775807 }", "{ value <= 9223372036854775808 }"),
    ("page_ceiling", "{ 1 <= maximum && maximum <= 100 }", "{ 0 <= maximum && maximum <= 100 }"),
    ("page_ceiling", "{ 1 <= maximum && maximum <= 100 }", "{ 1 <= maximum && maximum <= 101 }"),
    ("page_count", "{ (1 <= maximum && maximum <= 100) && requested <= maximum }",
        "{ (1 <= maximum && maximum <= 100) && requested < maximum }"),
)
EQUIVALENT = ("if width > 8192 - used", "if 8192 - used < width")
# Bazel 9.3.1 normally removes TestOptions from non-test dependencies.
# Keep the existing negative proof-only builds at their ordinary profile,
# but use exactly one untrimmed profile for native positives and queries.
NATIVE_CONFIG_PROFILE = "explicit-untrimmed-native-v1"
NATIVE_CONFIG_FLAGS = (
    "--trim_test_configuration=false", "--nocache_test_results",
    "--flaky_test_attempts=1", "--runs_per_test=1",
    "--test_sharding_strategy=disabled", "--test_output=all",
)


NATIVE_DOWNLOAD = (
    "--remote_download_regex=^bazel-out/[^/]+/bin/"
    "(record_test(_io)?_harness([.]verdict)?|atuin_record_codec[.]tests[.]test-list|record_test[.]sh)$"
)


def replace_one(source, old, new):
    if old == new or source.count(old) != 1:
        raise AssertionError("ambiguous semantic mutation anchor")
    return source.replace(old, new, 1)


def build(directory, negative=False):
    flags = ["--keep_going"] if negative else list(NATIVE_CONFIG_FLAGS)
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


def native(directory, stage, policy, evidence):
    command = [
        "bazel", "test", "--color=no", "--curses=no", *NATIVE_CONFIG_FLAGS, NATIVE_DOWNLOAD,
        "--sandbox_default_allow_network=false",
        "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
        "//:record_test",
    ]
    completed = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=False, timeout=1200)
    # The same strict exact result and configured test.log are checked
    # below. Keep raw graph/log only in the private CI runner directory.
    if completed.returncode != 0:
        raise AssertionError("native equivalent/restored control failed")
    with tempfile.TemporaryDirectory(prefix="record-query-native-evidence-") as directory_name:
        private = Path(directory_name)
        logfile, graphfile = private/"test.log", private/"graph.json"
        logfile.write_bytes(completed.stdout)
        with graphfile.open("wb") as stream:
            query = subprocess.run([
                "bazel", "aquery", "--color=no", "--curses=no",
                "--sandbox_default_allow_network=false",
                "--override_module=rattle="+os.environ["RATTLE_WORKSPACE"],
                "--output=jsonproto", "--include_commandline=true", "--include_artifacts=true",
                "--include_param_files=true", "--include_file_write_contents=true",
                *NATIVE_CONFIG_FLAGS, "deps(//:record_test)",
            ],cwd=directory,stdout=stream,stderr=subprocess.PIPE,timeout=600)
        if query.returncode != 0:
            raise AssertionError("native equivalent/restored action graph unavailable")
        env=dict(os.environ, RECORD_NATIVE_CONFIG_PROFILE=NATIVE_CONFIG_PROFILE,
                 RECORD_NATIVE_POLICY_SHA256=hashlib.sha256(policy.encode("utf-8")).hexdigest())
        subprocess.run(["python3","-I","fixtures/check-native-query-evidence.py",stage,
                        str(graphfile),str(logfile),str(evidence/("native-"+stage+".json"))],
                       cwd=directory,env=env,check=True,timeout=600)


def require_rejection(run, name):
    diagnostic = (r"^error: \x60status_query_policy-" + re.escape(name) + r"\x60"
                  + r" has goals that its tactic doesn't prove\n[ ]+--> src/status_query_policy\.rt:\d+:\d+$")
    errors = re.findall(r"^error: .*", run.stdout, re.MULTILINE)
    matches = re.findall(diagnostic, run.stdout, re.MULTILINE)
    if run.returncode != 1 or not matches or len(matches) != len(errors):
        raise AssertionError("missing exact semantic proof rejection for " + name)
    action_errors = list(re.finditer(r"^ERROR: .*", run.stdout, re.MULTILINE))
    owners = {}
    for i, error in enumerate(action_errors):
        if error.group() == "ERROR: Build did NOT complete successfully":
            continue
        owner = re.search(
            r"Checking the theorem of (//:" + re.escape(LIBRARY) + r"(?:\.tests)?) failed: .*"
            r"error executing RattleTheorem command \(from _library rule target \1\)",
            error.group())
        end = action_errors[i + 1].start() if i + 1 < len(action_errors) else len(run.stdout)
        attributed = re.findall(diagnostic, run.stdout[error.end():end], re.MULTILINE)
        if not owner or not attributed or owner.group(1) in owners:
            raise AssertionError("unattributed or repeated theorem/action rejection for " + name)
        owners[owner.group(1)] = len(attributed)
    if set(owners) != {"//:" + LIBRARY, "//:" + LIBRARY + ".tests"} or sum(owners.values()) != len(matches):
        raise AssertionError("both actual theorem owners must reject " + name)


def main():
    head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT.parents[1],timeout=60).decode("ascii").strip()
    if head!=os.environ["RECORD_PROOF_HEAD"]:
        raise AssertionError("wrong exact committed mutation snapshot")
    evidence=Path(os.environ["RUNNER_TEMP"])/"status-query-evidence"
    if not evidence.is_dir() or evidence.is_symlink():
        raise AssertionError("missing private sanitized evidence directory")
    snapshot = subprocess.check_output(
        ["git", "archive", "HEAD", "--", PACKAGE], cwd=ROOT.parents[1], timeout=60)
    with tempfile.TemporaryDirectory(prefix="atuin-status-query-proof-") as directory:
        root = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(snapshot), mode="r:") as archive:
            archive.extractall(root, filter="data")
        work = root / PACKAGE
        source = work / "src/status_query_policy.rt"
        original = source.read_bytes().decode("utf-8")
        try:
            source.write_bytes(replace_one(original, *EQUIVALENT).encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("equivalent query byte guard did not prove")
            native(work,"equivalent",replace_one(original,*EQUIVALENT),evidence)
            print("Equivalent query byte guard and native tests accepted", flush=True)
            source.write_bytes(original.encode("utf-8"))
            for name, old, new in CASES:
                source.write_bytes(replace_one(original, old, new).encode("utf-8"))
                require_rejection(build(work, negative=True), name)
                print("Both production and test theorem reject " + name, flush=True)
                source.write_bytes(original.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("restored original bounds did not prove")
            native(work,"restored",original,evidence)
            print("Restored original bounds and native tests accepted", flush=True)
        finally:
            source.write_bytes(original.encode("utf-8"))
            subprocess.run(["bazel", "shutdown"], cwd=work, check=False, timeout=60)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main()
    else:
        raise SystemExit("invalid hosted record-codec check mode")
