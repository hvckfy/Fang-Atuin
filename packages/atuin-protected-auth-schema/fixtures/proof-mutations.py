"""Hosted exact semantic controls in a disposable committed source snapshot."""
import io
import os
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "packages/atuin-protected-auth-schema"
LIBRARY = "atuin_protected_auth_schema"
FLOW_CASES = (
    ("catalog_width", "{ 9 <= fields && fields <= 9 }", "{ 8 <= fields && fields <= 9 }"),
    ("catalog_width", "{ 9 <= fields && fields <= 9 }", "{ 9 <= fields && fields <= 10 }"),
    ("marker_ok", "{ singleton && version && width && matching && legacy_empty }", "{ version && width && matching && legacy_empty }"),
    ("marker_ok", "{ singleton && version && width && matching && legacy_empty }", "{ singleton && width && matching && legacy_empty }"),
    ("marker_ok", "{ singleton && version && width && matching && legacy_empty }", "{ singleton && version && matching && legacy_empty }"),
    ("marker_ok", "{ singleton && version && width && matching && legacy_empty }", "{ singleton && version && width && legacy_empty }"),
    ("marker_ok", "{ singleton && version && width && matching && legacy_empty }", "{ singleton && version && width && matching }"),
)
FLOW_EQUIVALENTS = (
    ("{ 9 <= fields && fields <= 9 }", "{ fields <= 9 && 9 <= fields }"),
    ("{ singleton && version && width && matching && legacy_empty }", "{ legacy_empty && matching && width && version && singleton }"),
)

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


FLOW_OWNERS = {"//:" + LIBRARY, "//:" + LIBRARY + ".tests"}
FLOW_END = "ERROR: Build did NOT complete successfully"
FLOW_ACTION = re.compile(
    r"ERROR: \S+/BUILD\.bazel:[1-9]\d*:[1-9]\d*: Checking the theorem of "
    r"(//:atuin_protected_auth_schema(?:\.tests)?) failed: \(Exit 1\): rattle failed: "
    r"error executing RattleTheorem command \(from _library rule target \1\) .*")
FLOW_STRANGE = re.compile(
    r"(?i)\b(?:fatal|error(?:s)?|fail(?:ed|ure|ures)?|panic\w*|crash\w*|"
    r"segfault|segmentation|traceback|stack overflow|killed|terminated|"
    r"abort\w*|out of memory|unexpected|sig[a-z]{3,4}|dumped core)\b")
FLOW_NOTE_STRANGE = re.compile(
    r"(?i)\b(?:fatal|error(?:s)?|fail(?:ed|ure|ures)?|panic\w*|crash\w*|segfault|segmentation|"
    r"traceback|stack overflow|killed|terminated|abort\w*|unexpected|"
    r"sig[a-z]{3,4}|dumped core|out of memory)\b")
FLOW_MEMORY = re.compile(
    r"antt: memory is short, so some of the \d+ jobs wait at times: \d+ MiB are left to take\. "
    r"Under `ulimit -v` or `ulimit -d` each job's stack counts as 1 GiB")
FLOW_PROGRESS = re.compile(
    r"\[[\d,]+ / [\d,]+\] (?:\d+ / \d+ tests?; )?(?:no actions running|checking cached actions|"
    r"\d+ actions?(?:, \d+)? running|(?:\[\w+\] )?"
    r"(?:Checking the [\w-]+ of|Running the [\w-]+ step of|Testing|RattlePublish|Action|BazelWorkspaceStatusAction|"
    r"runfiles for|Checking the antt library|Copying|Creating symlink|Creating (?:source manifest|runfiles tree)(?: for)?|"
    r"Writing (?:file|script|repo mapping manifest for)|Executing genrule|Symlink\w*|SolibSymlink) "
    r"\S+(?: \[for tool\])?(?:; Downloading \S+(?:, [\d.]+ [KMG]?i?B(?: / [\d.]+ [KMG]?i?B)?)?)?"
    r"(?:; \d+s(?: [a-z]+(?:-[a-z]+)*(?:, [a-z]+(?:-[a-z]+)*)*)?)?(?: \.\.\. \(\d+ actions?(?:, \d+)? running\))?)")
FLOW_RAN = r"(?:action cache hit|disk cache hit|remote cache hit|internal|local|worker|(?:processwrapper|linux|darwin)-sandbox)"
FLOW_PROCESSES = rf"INFO: \d+ process(?:es)?(?:: \d+ {FLOW_RAN}(?:, \d+ {FLOW_RAN})*)?\."
FLOW_ORDINARY = re.compile(
    rf"\s*|{FLOW_PROGRESS.pattern}|{FLOW_MEMORY.pattern}|{FLOW_PROCESSES}|"
    r"Computing main repo mapping: (?:Fetching .*)?|Loading: (?:\d+ packages? loaded)?|"
    r" {4}(?:currently loading: |Fetching ).*|Analyzing: (?:target \S+|\d+ targets) "
    r"\(\d+ packages? loaded(?:, \d+ targets?(?: and \d+ aspects?)? configured)?\)|"
    r"Starting local Bazel server \([\d.]+\) and connecting to it\.\.\.|"
    r"INFO: (?:|Invocation ID: [\da-f-]{36}|Analyzed (?:target \S+|\d+ targets) "
    r"\(\d+ packages? loaded, \d+ targets?(?: and \d+ aspects?)? configured\)\.|"
    r"Found \d+ (?:test )?targets?\.\.\.|Elapsed time: [\d.]+s, Critical Path: [\d.]+s|"
    r"Build completed successfully, \d+ total actions?|From (?:Checking the [\w-]+ of|Running the [\w-]+ step of|Testing) \S+:)|"
    r"Target \S+ up-to-date:|  bazel-bin/\S+")
FLOW_HINT = "Use --sandbox_debug to see verbose messages from the sandbox and retain the sandbox build root for debugging"
FLOW_FAILURE_SUMMARY = {"Target //:" + LIBRARY + " failed to build",
                        "Use --verbose_failures to see the command lines of failed build steps."}


def flow_ordinary(line):
    return FLOW_ORDINARY.fullmatch(line) and not FLOW_STRANGE.search(line)


def require_flow_rejection(run, name, source):
    """For new scalar guards require actual semantic rejection at the
    exact declaration by both owners; no extra owner, error or footer."""
    def wrong(message):
        raise AssertionError("not exact dual-owner flow rejection for " + name + ": " + message)

    declarations = [(i, line) for i, line in enumerate(source.splitlines(), 1)
                    if re.match(r"^pub\(super\) fn " + re.escape(name) + r"\(", line)]
    if len(declarations) != 1 or run.returncode != 1:
        wrong("declaration or build exit")
    line_number, declaration = declarations[0]
    message = "error: `policy-" + name + "` has goals that its tactic doesn't prove"
    lines, seen, i = run.stdout.splitlines(), set(), 0
    while i < len(lines):
        line = lines[i]
        i += 1
        action = FLOW_ACTION.fullmatch(line)
        if action:
            owner = action[1]
            if owner in seen:
                wrong("repeated owner")
            while i < len(lines) and (not lines[i].strip() or lines[i] == FLOW_HINT or flow_ordinary(lines[i])):
                i += 1
            if (i + 4 >= len(lines) or lines[i] != message
                    or not re.fullmatch(r" +--> src/policy\.rt:" + str(line_number) + r":1", lines[i + 1])
                    or not re.fullmatch(r" +\|", lines[i + 2])
                    or not re.fullmatch(r" *" + str(line_number) + r" \| " + re.escape(declaration), lines[i + 3])
                    or not re.fullmatch(r" +\| +\^+", lines[i + 4])):
                wrong("unexpected semantic diagnostic or source excerpt for " + owner)
            i += 5
            while i < len(lines) and lines[i] != "found 1 error":
                note = lines[i]
                if (note.strip() and not flow_ordinary(note)
                        and (not re.fullmatch(r" {4,}\S.*", note) or FLOW_NOTE_STRANGE.search(note)
                             or re.match(r"^\s*(?:INFO|ERROR|WARNING|DEBUG|FATAL|found \d+)\b", note))):
                    wrong("unattributed note or error for " + owner)
                i += 1
            if i == len(lines):
                wrong("missing exact diagnostic footer")
            i += 1
            seen.add(owner)
        elif line == FLOW_END:
            if seen != FLOW_OWNERS or any(rest.strip() for rest in lines[i:]):
                wrong("wrong terminal summary or owners")
            return
        elif line in FLOW_FAILURE_SUMMARY:
            if seen != FLOW_OWNERS:
                wrong("premature failure summary")
        elif not flow_ordinary(line):
            wrong("unattributed output")
    wrong("missing final build failure")


def flow_log_controls(source):
    """Finite corrupt-output controls for the new parser without fake build
    success. The following hosted negative builds remain the actual evidence."""
    name = "marker_ok"
    line, declaration = next((i, text) for i, text in enumerate(source.splitlines(), 1)
                             if text.startswith("pub(super) fn marker_ok("))
    diagnostic = (f"error: `policy-{name}` has goals that its tactic doesn't prove\n"
                  f" --> src/policy.rt:{line}:1\n  |\n{line} | {declaration}\n  | ^\n"
                  "      goal returns: actual synthetic discrepancy\n\nfound 1 error\n")
    def owner(name):
        return (f"ERROR: /tmp/fixture/BUILD.bazel:3:15: Checking the theorem of {name} failed: (Exit 1): "
                f"rattle failed: error executing RattleTheorem command (from _library rule target {name}) ...\n"
                + diagnostic)
    a, b = owner("//:" + LIBRARY), owner("//:" + LIBRARY + ".tests")
    good = a + b + FLOW_END + "\n"
    require_flow_rejection(SimpleNamespace(returncode=1, stdout=good), name, source)
    bad = [a + FLOW_END + "\n", a + a + b + FLOW_END + "\n",
           good.replace("has goals that its tactic doesn't prove", "has unknown type"),
           good.replace(f":{line}:1", f":{line}:2"),
           good.replace("found 1 error", "found 2 errors", 1),
           good.replace("found 1 error", "found 1 error\nfound 1 error", 1),
           good.replace("      goal returns", "      INFO: fatal: unexpected failure\n      goal returns", 1),
           good.replace("found 1 error", "[8 / 9] fatal: unexpected failure\nfound 1 error", 1),
           "ERROR: unrelated build failure\n" + good,
           good + "fatal: unexpected failure\n",
           good.replace(FLOW_END, "INFO: Build completed successfully")]
    for corrupt in bad:
        try:
            require_flow_rejection(SimpleNamespace(returncode=1, stdout=corrupt), name, source)
        except AssertionError:
            continue
        raise AssertionError("corrupt flow diagnostic accepted")
    try:
        require_flow_rejection(SimpleNamespace(returncode=37, stdout=good), name, source)
    except AssertionError:
        pass
    else:
        raise AssertionError("wrong flow diagnostic exit accepted")
    print("Flow parser rejected 12 corrupt output/exit controls", flush=True)


# Independently pinned inventory, including all four native policy/catalog tests. Do not infer the
# acceptance list/count from the actual source or log alone.
FLOW_NATIVE_TESTS = (
    "atuin_protected_auth_schema::tests::exact_catalog_arity",
    "atuin_protected_auth_schema::tests::exact_marker_admission_conjunction",
    "atuin_protected_auth_schema::catalog_tests::every_catalog_fact_and_wire_shape_is_required",
    "atuin_protected_auth_schema::catalog_tests::exact_version_marker_and_no_legacy_lookup",
)

def check_flow_native_output(run):
    """One exact native report with all pinned tests and exact terminal."""
    reports = list(re.finditer(r"(?ms)^=+ Test output for //:protected_schema_test:\n(.*?)^=+\n", run.stdout))
    if run.returncode != 0 or len(reports) != 1:
        raise AssertionError("no one complete native flow test report")
    report = reports[0]
    rows = report[1].splitlines()
    if not rows or rows[-1] != f"{len(FLOW_NATIVE_TESTS)} passed, 0 failed":
        raise AssertionError("wrong native flow test count")
    names = [re.fullmatch(r"ok {6}(atuin_protected_auth_schema::\w+::\w+)", row) for row in rows[:-1]]
    if any(not match for match in names) or sorted(match[1] for match in names) != sorted(FLOW_NATIVE_TESTS):
        raise AssertionError("missing, repeated, failed or unexpected native flow test")
    if any(not flow_ordinary(line) for line in run.stdout[:report.start()].splitlines()):
        raise AssertionError("unrelated native build output")
    counts = FLOW_PROCESSES + r"\nINFO: Build completed successfully, \d+ total actions?\n"
    result = (r"//:protected_schema_test +PASSED in [\d.]+s\n\nExecuted 1 out of 1 test: 1 test passes\.\n"
              r"(?:There were tests whose specified size is too big\. Use the --test_verbose_timeout_warnings "
              r"command line option to see which ones these are\.\n)?")
    # Actual Bazel 9.3.1 may report its final completed progress exactly
    # here, between the Found and Target lines (run 51815023075). Admit
    # one exact canonical positive N/N line for the one completed test,
    # then bind N to the actual successful build-action count below.
    prefix = (r"INFO: Found 1 test target\.\.\.\n"
              r"(?:\[(?P<complete>[1-9][0-9]{0,19}) / (?P=complete)\] 1 / 1 tests; no actions running\n)?"
              r"Target //:protected_schema_test up-to-date:\n  bazel-bin/protected_schema_test\.sh\n"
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
    marker = "==================== Test output for //:protected_schema_test:\n"
    report = marker + "\n".join(rows) + "\n4 passed, 0 failed\n====================\n"
    lead = ("INFO: Found 1 test target...\nTarget //:protected_schema_test up-to-date:\n"
            "  bazel-bin/protected_schema_test.sh\nINFO: Elapsed time: 1.0s, Critical Path: 0.1s\n")
    counts = "INFO: 1 process: 1 internal.\nINFO: Build completed successfully, 1 total actions\n"
    result = "//:protected_schema_test     PASSED in 0.1s\n\nExecuted 1 out of 1 test: 1 test passes.\n"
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
    extra = "ok      atuin_protected_auth_schema::tests::undeclared_fixture\n"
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
        good.replace("//:protected_schema_test     PASSED", "//:wrong_test     PASSED", 1),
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
        good.replace("Target //:protected_schema_test up-to-date:\n", "Target //:protected_schema_test up-to-date:\n" + complete, 1),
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


def require_flow_native(work):
    """Uncached actual native run, pinned inventory also checked against
    the two original source modules."""
    declared = []
    for module in ("tests", "catalog_tests"):
        source = (work / "src" / (module + ".rt")).read_text(encoding="utf-8")
        declared.extend(LIBRARY + "::" + module + "::" + name
                        for name in re.findall(r"(?m)^#\[test\]\s+fn (\w+)\(", source))
    if (len(FLOW_NATIVE_TESTS) != 4 or len(set(FLOW_NATIVE_TESTS)) != 4
            or sorted(declared) != sorted(FLOW_NATIVE_TESTS)):
        raise AssertionError("wrong pinned native source test inventory")
    run = subprocess.run(
        ["bazel", "test", "--color=no", "--curses=no", "--sandbox_default_allow_network=false",
         "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
         "--nocache_test_results", "--test_output=all", "//:protected_schema_test"],
        cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800)
    print(run.stdout, flush=True)
    check_flow_native_output(run)
    print("All exact pinned native protected-schema tests passed:", len(FLOW_NATIVE_TESTS), flush=True)


def main():
    snapshot = subprocess.check_output(
        ["git","archive","HEAD","--",PACKAGE,"packages/atuin-postgres-schema"],cwd=ROOT.parents[1],timeout=60)
    with tempfile.TemporaryDirectory(prefix="atuin-protected-schema-proof-") as directory:
        root=Path(directory)
        with tarfile.open(fileobj=io.BytesIO(snapshot),mode="r:") as archive:
            archive.extractall(root,filter="data")
        work=root/PACKAGE
        source=work/"src/policy.rt"
        original=source.read_bytes().decode("utf-8")
        release=subprocess.run(["bazel","info","release"],cwd=work,stdout=subprocess.PIPE,
                               text=True,timeout=600,check=True).stdout
        if release!="release 9.3.1\n" or (work/".bazelversion").read_text().strip()!="9.3.1":
            raise AssertionError("wrong pinned Bazel release")
        flow_log_controls(original)
        flow_native_log_controls()
        try:
            require_flow_native(work)
            for old,new in FLOW_EQUIVALENTS:
                source.write_bytes(replace_one(original,old,new).encode("utf-8"))
                if build(work).returncode!=0:raise AssertionError("equivalent checked guard did not prove")
                require_flow_native(work)
                print("Equivalent checked guard accepted",flush=True)
                source.write_bytes(original.encode("utf-8"))
            for name,old,new in FLOW_CASES:
                source.write_bytes(replace_one(original,old,new).encode("utf-8"))
                rejected=build(work,negative=True)
                require_flow_rejection(rejected,name,source.read_text(encoding="utf-8"))
                print("Both production and test theorem reject "+name,flush=True)
                source.write_bytes(original.encode("utf-8"))
            if source.read_bytes()!=original.encode("utf-8"):raise AssertionError("restored source bytes differ")
            if build(work).returncode!=0:raise AssertionError("restored guards did not prove")
            require_flow_native(work)
            if source.read_bytes()!=original.encode("utf-8"):raise AssertionError("positive control changed restored source")
            print("Restored original guards accepted",flush=True)
        finally:
            source.write_bytes(original.encode("utf-8"))
            subprocess.run(["bazel","shutdown"],cwd=work,check=False,timeout=60)

if __name__=="__main__":
    main()
