"""Strict original and new native readiness test inventory. Hosted CI only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
SHARED=runpy.run_path(str(HERE.parents[1]/"atuin-protected-auth-schema/fixtures/proof-mutations.py"))
FLOW_PROCESSES=SHARED["FLOW_PROCESSES"]
flow_ordinary=SHARED["flow_ordinary"]

FLOW_NATIVE_TESTS = (
    "atuin_native_migrations::exact_supported_start_and_target_profile",
    "atuin_native_migrations::entire_immutable_manifest_admission_even_for_initial_three",
    "atuin_native_migrations::exact_final_readiness_report_and_fixed_noop_plan",
    "atuin_native_migrations::separate_protected_final_readiness_plan_preserves_stock_checks",
)

def check_flow_native_output(run):
    """One exact native report with all pinned tests and exact terminal."""
    reports = list(re.finditer(r"(?ms)^=+ Test output for //:migration_test:\n(.*?)^=+\n", run.stdout))
    if run.returncode != 0 or len(reports) != 1:
        raise AssertionError("no one complete native flow test report")
    report = reports[0]
    rows = report[1].splitlines()
    if not rows or rows[-1] != f"{len(FLOW_NATIVE_TESTS)} passed, 0 failed":
        raise AssertionError("wrong native flow test count")
    names = [re.fullmatch(r"ok {6}(atuin_native_migrations::\w+)", row) for row in rows[:-1]]
    if any(not match for match in names) or sorted(match[1] for match in names) != sorted(FLOW_NATIVE_TESTS):
        raise AssertionError("missing, repeated, failed or unexpected native flow test")
    if any(not flow_ordinary(line) for line in run.stdout[:report.start()].splitlines()):
        raise AssertionError("unrelated native build output")
    counts = FLOW_PROCESSES + r"\nINFO: Build completed successfully, \d+ total actions?\n"
    result = (r"//:migration_test +PASSED in [\d.]+s\n\nExecuted 1 out of 1 test: 1 test passes\.\n"
              r"(?:There were tests whose specified size is too big\. Use the --test_verbose_timeout_warnings "
              r"command line option to see which ones these are\.\n)?")
    # Actual Bazel 9.3.1 may report its final completed progress exactly
    # here, between the Found and Target lines (run 51815023075). Admit
    # one exact canonical positive N/N line for the one completed test,
    # then bind N to the actual successful build-action count below.
    prefix = (r"INFO: Found 1 test target\.\.\.\n"
              r"(?:\[(?P<complete>[1-9][0-9]{0,19}) / (?P=complete)\] 1 / 1 tests; no actions running\n)?"
              r"Target //:migration_test up-to-date:\n  bazel-bin/migration_test\.sh\n"
              r"INFO: Elapsed time: [\d.]+s, Critical Path: [\d.]+s\n")
    # Bazel 9.3.1 can emit a literal empty "INFO: " separator both
    # after its successful build count and after the test result/size note.
    # Admit only those two empty lines at their observed forward-order
    # locations, once each. No additional text or progress-prefixed line
    # beyond the exact completion location above is permitted.
    empty_info = r"(?:INFO: \n)?"
    forward = counts + empty_info + result + empty_info
    terminal = run.stdout[report.end():]
    matched = re.fullmatch(prefix + "(?:" + forward + "|" + result + counts + ")\n?", terminal)
    if matched is None:
        raise AssertionError("wrong terminal native test summaries")
    if (matched["complete"] is not None and
            re.findall(r"(?m)^INFO: Build completed successfully, ([1-9][0-9]{0,19}) total actions?\n",
                       terminal) != [matched["complete"]]):
        raise AssertionError("wrong completed native test action count")


def flow_native_log_controls():
    rows = ["ok      " + name for name in FLOW_NATIVE_TESTS]
    marker = "==================== Test output for //:migration_test:\n"
    report = marker + "\n".join(rows) + "\n4 passed, 0 failed\n====================\n"
    lead = ("INFO: Found 1 test target...\nTarget //:migration_test up-to-date:\n"
            "  bazel-bin/migration_test.sh\nINFO: Elapsed time: 1.0s, Critical Path: 0.1s\n")
    counts = "INFO: 1 process: 1 internal.\nINFO: Build completed successfully, 1 total actions\n"
    result = "//:migration_test     PASSED in 0.1s\n\nExecuted 1 out of 1 test: 1 test passes.\n"
    good = report + lead + counts + result
    check_flow_native_output(SimpleNamespace(returncode=0, stdout=good))
    check_flow_native_output(SimpleNamespace(returncode=0, stdout=report + lead + result + counts))
    empty_info = "INFO: \n"
    size_note = ("There were tests whose specified size is too big. Use the --test_verbose_timeout_warnings "
                 "command line option to see which ones these are.\n")
    # Exact observed pinned Bazel terminal formatting, projected to the
    # public fixture names and numeric count/time fields.
    observed = report + lead + counts + empty_info + result + size_note + empty_info
    check_flow_native_output(SimpleNamespace(returncode=0, stdout=observed))
    check_flow_native_output(SimpleNamespace(returncode=0, stdout=report + lead + counts + empty_info + result))
    check_flow_native_output(SimpleNamespace(returncode=0, stdout=report + lead + counts + result + empty_info))
    found = "INFO: Found 1 test target...\n"
    complete = "[78 / 78] 1 / 1 tests; no actions running\n"
    actual_counts = ("INFO: 78 processes: 49 disk cache hit, 6 internal, 24 processwrapper-sandbox.\n"
                     "INFO: Build completed successfully, 78 total actions\n")
    # Observe the pinned Bazel terminal shape after native success (only timing
    # fields projected). The previous successful terminal without this
    # progress row must remain accepted in both original orders.
    observed_progress = (report + lead.replace(found, found + complete, 1)
                         + actual_counts + empty_info + result + size_note + empty_info)
    check_flow_native_output(SimpleNamespace(returncode=0, stdout=observed_progress))
    extra = "ok      atuin_native_migrations::undeclared_fixture\n"
    bad = [
        good.replace(rows[0] + "\n", "", 1),
        good.replace("4 passed", extra + "4 passed", 1),
        good.replace("4 passed", extra + "5 passed", 1),
        good.replace(rows[0], rows[1], 1),
        good.replace(rows[0] + "\n", extra, 1),
        good.replace("4 passed, 0 failed", "3 passed, 1 failed", 1),
        good.replace(rows[0], rows[0].replace("ok      ", "FAILED  "), 1),
        "[8 / 9] fatal: unexpected failure\n" + good,
        good + "fatal: unexpected failure\n",
        report + good,
        good.replace("//:migration_test     PASSED", "//:wrong_test     PASSED", 1),
        observed.replace(empty_info, "INFO: unexpected failure\n", 1),
        observed.removesuffix(empty_info) + "INFO: unexpected failure\n",
        observed.replace(empty_info, empty_info + empty_info, 1),
        observed + empty_info,
        observed.replace(empty_info, "INFO:\n", 1),
        observed.replace(empty_info, "[8 / 9] INFO: \n", 1),
        observed.replace(empty_info, "INFO:  \n", 1),
        report + empty_info + lead + counts + result,
        observed_progress.replace("[78 / 78]", "[77 / 77]", 1),
        observed_progress.replace("[78 / 78]", "[78 / 77]", 1),
        observed_progress.replace("[78 / 78]", "[0 / 0]", 1),
        observed_progress.replace("[78 / 78]", "[078 / 078]", 1),
        observed_progress.replace("[78 / 78]", "[\u0667\u0668 / \u0667\u0668]", 1),
        observed_progress.replace("1 / 1 tests; no actions running", "0 / 1 tests; no actions running", 1),
        observed_progress.replace("1 / 1 tests; no actions running", "1 / 2 tests; no actions running", 1),
        observed_progress.replace("no actions running", "1 action running", 1),
        observed_progress.replace("no actions running", "fatal: unexpected failure", 1),
        observed_progress.replace(complete, complete.rstrip("\n") + " \n", 1),
        observed_progress.replace(complete, " " + complete, 1),
        observed_progress.replace(complete, complete * 2, 1),
        observed_progress.replace(found + complete, complete + found, 1),
        good.replace("Target //:migration_test up-to-date:\n", "Target //:migration_test up-to-date:\n" + complete, 1),
        observed_progress.replace("78 total actions", "77 total actions", 1),
        observed_progress.replace("78 total actions", "078 total actions", 1),
    ]
    for corrupt in bad:
        try:
            check_flow_native_output(SimpleNamespace(returncode=0, stdout=corrupt))
        except AssertionError:
            continue
        raise AssertionError("corrupt native flow report accepted")
    try:
        check_flow_native_output(SimpleNamespace(returncode=1, stdout=good))
    except AssertionError:
        pass
    else:
        raise AssertionError("wrong native flow exit accepted")
    if len(bad) + 1 != 36:
        raise AssertionError("wrong exact native flow control inventory")
    print("Flow parser rejected 36 corrupt native output/count/exit controls", flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--log",type=Path);parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    source=(HERE.parent/"src/lib.rt").read_text(encoding="utf-8")
    names=["atuin_native_migrations::"+v for v in re.findall(r"(?m)^#\[test\]\s+fn (\w+)\(",source)]
    if len(names)!=4 or sorted(names)!=sorted(FLOW_NATIVE_TESTS):raise AssertionError("wrong exact native source test roster")
    if args.self_test:
        if args.log is not None or args.out is not None:raise AssertionError("separate finite fixture mode")
        flow_native_log_controls()
    else:
        if args.log is None or args.out is None:raise AssertionError("missing actual native log/output")
        data=args.log.read_bytes()
        check_flow_native_output(SimpleNamespace(returncode=0,stdout=data.decode("utf-8")))
        args.out.write_text(json.dumps({"tests":list(FLOW_NATIVE_TESTS),"raw_log_sha256":hashlib.sha256(data).hexdigest(),
            "passed":4},indent=2,sort_keys=True)+"\n",encoding="ascii")
        print("Exact four original and protected native readiness tests passed",flush=True)
