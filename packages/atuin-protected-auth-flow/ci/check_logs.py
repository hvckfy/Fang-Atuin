"""Strict source-bound hosted native/AnTT diagnostics admission."""
import re

RAN = r"(?:action cache hit|disk cache hit|remote cache hit|internal|local|worker|(?:processwrapper|linux|darwin)-sandbox)"
PROCESSES = rf"INFO: \d+ process(?:es)?(?:: \d+ {RAN}(?:, \d+ {RAN})*)?\."

# The runner prints one line for each test, and at the end how many passed and failed.
REPORT = re.compile(r"^=+ Test output for //:protected_flow_test:\n(.*?)^=+\n", re.MULTILINE | re.DOTALL)
RESULT = re.compile(r"(?:ok {6}(atuin_protected_auth_flow::\S+)|FAILED  (atuin_protected_auth_flow::\S+): panicked)")
SUMMARY = re.compile(r"(\d+) passed, (\d+) failed")
# What Bazel prints after the report of a run, whole: nothing may stand between these lines or follow them. The target's
# result goes to standard output and the counts to standard error, so it stands after both counts or before them.
FOUND = (r"INFO: Found 1 test target\.\.\.\nTarget //:protected_flow_test up-to-date:\n  bazel-bin/protected_flow_test\.sh\n"
         r"INFO: Elapsed time: [\d.]+s, Critical Path: [\d.]+s\n")
TOO_BIG = (r"(?:There were tests whose specified size is too big\. Use the --test_verbose_timeout_warnings command line option "
           r"to see which ones these are\.\n)?")
BUILT = {True: PROCESSES + r"\nINFO: Build completed, 1 test FAILED, \d+ total actions?\n",
         False: PROCESSES + r"\nINFO: Build completed successfully, \d+ total actions?\n"}
TOLD = {True: r"//:protected_flow_test +FAILED in [\d.]+s\n  /\S+/testlogs/protected_flow_test/test\.log\n\nExecuted 1 out of 1 test: 1 fails locally\.\n" + TOO_BIG,
        False: r"//:protected_flow_test +PASSED in [\d.]+s\n\nExecuted 1 out of 1 test: 1 test passes\.\n" + TOO_BIG}
# Pinned Bazel 9.3.1 observed variants. The one optional completion row
# occurs only between Found and Target (Atuin job 160188599473); its
# canonical positive completed count must equal the actual build footer.
# The two literal empty INFO separators occurred only in the build-first
# order after the build footer and after the test result/size note
# (Atuin job 160074378177, Fang job 160076553671). The existing reverse
# order is observed in Fang job 159901949792. No generic INFO acceptance.
FOUND_LINE = r"INFO: Found 1 test target\.\.\.\n"
COMPLETE = r"(?:\[(?P<complete>[1-9][0-9]{0,19}) / (?P=complete)\] 1 / 1 tests; no actions running\n)?"
SUCCESS_FOUND = FOUND.replace(FOUND_LINE, FOUND_LINE + COMPLETE, 1)
EMPTY_INFO = r"(?:INFO: \n)?"
SUCCESS_FORWARD = BUILT[False] + EMPTY_INFO + TOLD[False] + EMPTY_INFO
AFTER = {
    True: re.compile(rf"{FOUND}(?:{BUILT[True]}{TOLD[True]}|{TOLD[True]}{BUILT[True]})\n?"),
    False: re.compile(rf"{SUCCESS_FOUND}(?:{SUCCESS_FORWARD}|{TOLD[False]}{BUILT[False]})\n?"),
}
# A diagnostic of the compiler: its message, the place, the line of the source there, and a mark below it. Notes follow,
# each indented, up to an empty line.
PLACE = re.compile(r" +--> (\S+?):([1-9][0-9]*):([1-9][0-9]*)")
BAR, EXCERPT, MARK = re.compile(r" +\|"), re.compile(r" *(\d+) \| ?(.*)"), re.compile(r" +\| \^")
NOTE = re.compile(r" {4,}\S.*")
ACTION = re.compile(
    r"ERROR: \S+/BUILD\.bazel:[1-9][0-9]*:[1-9][0-9]*: Checking the theorem of (//:atuin_protected_auth_flow(?:\.tests)?) failed: \(Exit 1\): rattle failed: "
    r"error executing RattleTheorem command \(from _library rule target \1\) .*")
OWNERS = ("//:atuin_protected_auth_flow", "//:atuin_protected_auth_flow.tests")
END = "ERROR: Build did NOT complete successfully"
FOOTER = re.compile(r"found ([1-9][0-9]*) (?:error|errors)")
HINT = "Use --sandbox_debug to see verbose messages from the sandbox and retain the sandbox build root for debugging"
# The compiler itself says when memory is short.
MEMORY = re.compile(r"antt: memory is short, so some of the \d+ jobs wait at times: \d+ MiB are left to take\. Under `ulimit -v` or "
                    r"`ulimit -d` each job's stack counts as 1 GiB")
# A line of Bazel's progress: how many actions and tests, then one action by the message of its kind and how it stands, or
# how many run.
TARGETS = r"\d+ targets?(?: and \d+ aspects?)?"
PROGRESS = re.compile(
    r"\[[\d,]+ / [\d,]+\] (?:\d+ / \d+ tests?; )?(?:no actions running|checking cached actions|\d+ actions?(?:, \d+)? running|(?:\[\w+\] )?"
    r"(?:Checking the [\w-]+ of|Running the [\w-]+ step of|Testing|RattlePublish|Action|BazelWorkspaceStatusAction|runfiles for|Checking the antt library|Copying|Creating symlink"
    r"|Creating (?:source manifest|runfiles tree)(?: for)?|Writing (?:file|script|repo mapping manifest for)|Executing genrule"
    r"|Symlink\w*|SolibSymlink) \S+(?: \[for tool\])?(?:; Downloading \S+(?:, [\d.]+ [KMG]?i?B(?: / [\d.]+ [KMG]?i?B)?)?)?"
    r"(?:; \d+s(?: [a-z]+(?:-[a-z]+)*(?:, [a-z]+(?:-[a-z]+)*)*)?)?(?: \.\.\. \(\d+ actions?(?:, \d+)? running\))?)")
# A word of trouble anywhere in a line that Bazel prints outside the output of an action or a test. Its count of actions
# that ran without a sandbox, "6 internal", is none.
BROKEN = re.compile(r"(?i)\b(?:fatal|errors?|fail(?:s|ed|ures?)?|panic(?:s|ked)?|thread '|crash(?:es|ed)?|killed|segmentation|"
                    r"traceback|stack overflow|out of memory|\w+error|signal \d+|sig[a-z]{3,4}|time(?:d )?out|terminated|abort\w*|internal (?:compiler )?error|dumped core)\b"
                    r"|^\s*found \d+ errors?|^\s*internal\b|overflowed its stack")
# Every kind of line that Bazel prints before a report or a trial and between the outputs of the actions. A line of any
# other kind refuses the run, and so does one with a word of trouble.
ORDINARY = re.compile(
    rf"\s*|{PROGRESS.pattern}|{MEMORY.pattern}|{PROCESSES}|Computing main repo mapping: (?:Fetching .*)?|Loading: (?:\d+ packages? loaded)?"
    rf"| {{4}}(?:currently loading: |Fetching ).*|Analyzing: (?:target \S+|\d+ targets) \(\d+ packages? loaded(?:, {TARGETS} configured)?\)"
    r"|Starting local Bazel server \([\d.]+\) and connecting to it\.\.\."
    rf"|INFO: (?:|Invocation ID: [\da-f-]{{36}}|Analyzed (?:target \S+|\d+ targets) \(\d+ packages? loaded, {TARGETS} configured\)\."
    r"|Found \d+ (?:test )?targets?\.\.\.|Elapsed time: [\d.]+s, Critical Path: [\d.]+s|Build completed successfully, \d+ total actions?"
    r"|From (?:Checking the [\w-]+ of|Running the [\w-]+ step of|Testing) \S+:)|Target \S+ up-to-date:|  bazel-bin/\S+")
# Two lines more in the summary of a build that proofs refused.
FAILED_BUILD = re.compile(r"Target //:atuin_protected_auth_flow failed to build|Use --verbose_failures to see the command lines of failed build steps\.")
# The pinned FailsAt renderer puts a backtick immediately after its
# in-line phrase. Rattle's generated/answers.rt note rendering trims
# each wrapped line. Actual Atuin job 160701209913 (both theorem owners)
# has the precise 67-byte lead below, with the displayed term on the
# next rendered note line. Do not ignore a bare/general failure word.
PHRASES = re.compile(r"\bthe goal fails, where it asks for (?=`)|\bIt did not look into ")
RENDERED_NOTE = "      -- "
WRAPPED_GOAL_LEAD = RENDERED_NOTE + "The hypotheses hold, and the goal fails, where it asks for"
# AnTT grind/told.rs tactic(ground) emits exactly these two tactic names;
# GoalFails writes ticked(tactic), a colon, then the named reason.
GOAL_REASON = re.compile(r"      -- `(?:grind|grind_qf)`: the goal does not follow(?:[ .].*)?")
# The pinned report.rs laid_out_spelling places advice before the main
# clause with an em dash where both fit. Actual job160706556741 both
# owners have exactly this 129-byte preceding line (SHA-256 cb72742f…
# independently reconstructed from the public pinned source). Only this
# exact additional source-rendered variant is admitted; arbitrary prefixes
# or arbitrary advice are not reasons.
ADVICE_FIRST_GOAL_REASON = (
    RENDERED_NOTE + "change the statement, or bring in a hypothesis that rules out the values shown"
    " — `grind_qf`: the goal does not follow."
)


def goal_reason(line):
    return line==ADVICE_FIRST_GOAL_REASON or GOAL_REASON.fullmatch(line) is not None
# Elsewhere in a note a word of trouble, of more kinds than above, refuses the run, and so does a note that starts as a
# message of its own. A part of a longer name is not such a word.
INNER = re.compile(r"(?i)(?<![\w.-])(?:fatal|\w*errors?|fail(?:s|ed|ures?|ing)?|panic\w*|crash\w*|killed|segfault|segmentation|traceback|overflow(?:ed)?"
                   r"|out of memory|\w*OutOfMemory\w*|signal|sig[a-z]{3,4}|time(?:d )?-?out|terminated|abort\w*|internal|dumped|\w*exception|unexpected"
                   r"|warning|did not|cannot|could not|unable)(?![\w.-]*\w)|(?:Error|Exception):|^\s*(?:info|debug|thread|rattle|antt|bazel|java)\b[^`]{0,3}[:']")

def unusual(lines):
    """The lines that Bazel does not print in a run without trouble."""
    return [line for line in lines if not ORDINARY.fullmatch(line) or BROKEN.search(line)]


def ordinary_note(line):
    return NOTE.fullmatch(line) is not None and INNER.search(PHRASES.sub("",line)) is None


def wrapped_goal_note(lines, number, begin):
    """Admit only the pinned wrapped lead inside one real renderer note."""
    if lines[number]!=WRAPPED_GOAL_LEAD or number<=begin or number+1>=len(lines):
        return False
    # The source puts a backtick immediately before the displayed term;
    # answers.rt adds the same -- prefix to each trimmed reason line.
    following=lines[number+1]
    if (not following.startswith(RENDERED_NOTE+"`") or
            not re.search(r"[^`\s]",following[len(RENDERED_NOTE)+1:]) or not ordinary_note(following)):
        return False
    # This is not a standalone diagnostic message. The preceding
    # contiguous compiler reason must contain the actual failing-goal
    # wording. A repeated lead in the same reason block is not valid.
    earlier=number-1
    witnessed=False
    while earlier>=begin and lines[earlier].startswith(RENDERED_NOTE):
        if number-earlier>32 or lines[earlier]==WRAPPED_GOAL_LEAD or not ordinary_note(lines[earlier]):
            return False
        witnessed|=goal_reason(lines[earlier])
        earlier-=1
    return witnessed


def diagnostics(lines, whose, wrong, read):
    """The refusals that a theorem action or the quick trial prints: [(message, path, line)] and how many lines they
    take. No two are alike, each shows the line of the source at its place, and the compiler's count of them ends them."""
    def place_of(shown):
        """The place of a diagnostic, if these four lines are what the compiler prints there."""
        found = [pattern.fullmatch(line) for pattern, line in zip((PLACE, BAR, EXCERPT, MARK), shown)]
        if len(found) != 4 or not all(found):
            return None
        path, line = found[0][1], int(found[0][2])
        column = int(found[0][3])
        if line <= 0 or column != 1:
            return None
        try:
            source = read(path).splitlines()[line - 1]
        except (IndexError, KeyError, OSError):
            return None
        return (path, line, column) if found[2].groups() == (str(line), source) and column <= len(source) else None

    errors, number = [], 0
    while number < len(lines):
        line = lines[number]
        counted = FOOTER.fullmatch(line)
        if counted:
            if not errors or len(errors) != int(counted[1]) or len(set(errors)) != len(errors) or line != f"found {len(errors)} error" + ("" if len(errors) == 1 else "s"):
                raise wrong(f"{whose} reports {line}, with {len(errors)} at a place in a source")
            return errors, number + 1
        number += 1
        if line.startswith("error: "):
            place = place_of(lines[number:number + 4])
            if not place:
                raise wrong(f"{whose} reports an error without its place in a source: {line}")
            errors.append((line.removeprefix("error: "), *place))
            number += 4
            note_begin=number
            while number < len(lines) and (ordinary_note(lines[number]) or
                    wrapped_goal_note(lines,number,note_begin)):
                number += 1
            if number < len(lines) and lines[number].strip():
                raise wrong(f"unexpected output of {whose}: {lines[number]}")
        elif line.strip() and line != HINT and not MEMORY.fullmatch(line) and (not PROGRESS.fullmatch(line) or BROKEN.search(line)):
            raise wrong(f"unexpected output of {whose}: {line}")
    raise wrong("the output has no end")


def refusals(run, name, read):
    """The diagnostics of each theorem action in a build that proofs refused: {owner: [(message, path, line)]}.

    The output is read whole. Each of the two actions fails once, with exit
    code 1. Its diagnostics follow, no two alike, and then its count of them,
    which must be right. The build fails once, at the end. Any other error, a
    crash, or a diagnostic outside an action's own output refuses the run.
    `read` gives the text of a source as the build had it.
    """
    def wrong(what):
        return AssertionError(f"no targeted proof rejection for {name}: {what}")

    if not run.stdout.endswith("\n") or NATIVE_NON_LF_CONTROL.search(run.stdout):
        raise wrong("noncanonical output records")
    lines, found, number = run.stdout[:-1].split("\n"), {}, 0
    if run.returncode != 1:
        raise wrong(f"exit code {run.returncode}")
    while number < len(lines):
        line, number = lines[number], number + 1
        failed = ACTION.fullmatch(line)
        if failed and failed[1] not in found:
            found[failed[1]], taken = diagnostics(lines[number:], failed[1], wrong, read)
            number += taken
        elif line == END:
            if sorted(found) != sorted(OWNERS) or any(rest.strip() for rest in lines[number:]):
                raise wrong(f"both production and test theorem must reject it, and nothing after them: {sorted(found)}")
            return found
        elif line.startswith("INFO: Build completed successfully") or (not FAILED_BUILD.fullmatch(line) and unusual([line])):
            raise wrong(f"unattributed or repeated: {line}")
    raise wrong("the output has no end")



# Native output is a captured UTF-8 LF record stream, not splitlines()
# text with implicit CR/VT/FF/NEL or Unicode line-separator normalization.
NATIVE_NON_LF_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029]")


def require_native(run, names):
    if run.returncode != 0:
        raise AssertionError("native target status")
    text = run.stdout
    if not text.endswith("\n") or NATIVE_NON_LF_CONTROL.search(text):
        raise AssertionError("native output is not exact LF records")
    reports = list(REPORT.finditer(text))
    if len(reports) != 1:
        raise AssertionError("native exact report count")
    report = reports[0]
    prefix = text[:report.start()].split("\n")
    if any(line.startswith("INFO: Build completed successfully") for line in prefix):
        raise AssertionError("native success terminal before report")
    if unusual(prefix):
        raise AssertionError("native unexpected prefix")
    terminal = text[report.end():]
    matched = AFTER[False].fullmatch(terminal)
    if matched is None:
        raise AssertionError("native strict terminal")
    if (matched["complete"] is not None and
            re.findall(r"(?m)^INFO: Build completed successfully, ([1-9][0-9]{0,19}) total actions?\n",
                       terminal) != [matched["complete"]]):
        raise AssertionError("wrong completed native test action count")
    if not report[1].endswith("\n"):
        raise AssertionError("native report lacks final LF")
    lines = report[1][:-1].split("\n")
    if not lines or lines[-1] != f"{len(names)} passed, 0 failed":
        raise AssertionError("native exact summary")
    actual = []
    for line in lines[:-1]:
        m = RESULT.fullmatch(line)
        if not m or not m[1]:
            raise AssertionError("native unexpected test output")
        actual.append(m[1])
    if len(actual) != len(names) or set(actual) != set(names):
        raise AssertionError("native exact test names")
    return actual


def expected_declaration(source, function):
    decl = [(i, line) for i, line in enumerate(source.splitlines(), 1)
            if re.match(r"^pub\(super\) fn " + function + r"\b", line)]
    if len(decl) != 1:
        raise AssertionError("wrong proof declaration anchor")
    return decl[0]


def require_mutation(run, function, source):
    line, _ = expected_declaration(source, function)
    want = ("`policy-" + function + "` has goals that its tactic doesn't prove", "src/policy.rt", line)
    def read(path):
        if path != "src/policy.rt":
            raise KeyError(path)
        return source
    result = refusals(run, function, read)
    if set(result) != set(OWNERS) or any(len(errors) != 1 or errors[0][:3] != want
            or errors[0][3] != 1
            for errors in result.values()):
        raise AssertionError("wrong exact dual-owner goal")
    return {owner: {"goal": want[0], "path": want[1], "line": line, "column": result[owner][0][3], "footer": 1}
            for owner in sorted(result)}


def native_controls(run, names):
    from types import SimpleNamespace
    text = run.stdout
    marker = "ok      " + names[0]
    report = REPORT.search(text)
    assert report is not None
    transforms = (
        text.replace(marker + "\n", "", 1),
        text.replace(marker, marker + "\n" + marker, 1),
        text.replace(marker, marker + " unexpected", 1),
        text.replace(f"{len(names)} passed, 0 failed", f"{len(names)-1} passed, 0 failed", 1),
        text.replace(f"{len(names)} passed, 0 failed", f"{len(names)} passed, 1 failed", 1),
        "[1 / 9] ERROR: unrelated\n" + text,
        "INFO: fatal unexpected\n" + text,
        text + "INFO: fatal unrelated\n",
        text.replace("\n", "\r\n", 1),
        text[:report.end()] + "found nope errors\n" + text[report.end():],
        text[:report.start()] + report[0] + text[report.start():],
    )
    for changed in transforms:
        if changed == text:
            raise AssertionError("native no-op control")
        try:
            require_native(SimpleNamespace(returncode=0, stdout=changed), names)
        except AssertionError:
            pass
        else:
            raise AssertionError("native corrupted log accepted")
    return len(transforms) + native_terminal_controls(run, names) + native_line_controls(run, names)


def native_line_controls(run, names):
    """Refuse an earlier success footer and non-LF report records in the actual native log."""
    from types import SimpleNamespace
    text = run.stdout
    report = REPORT.search(text)
    assert report is not None
    footer = re.findall(r"(?m)^INFO: Build completed successfully, [0-9]+ total actions?\n", text[report.end():])
    if len(footer) != 1:
        raise AssertionError("wrong actual native success footer anchor")
    first, separator, _ = report[1].partition("\n")
    if separator != "\n" or not first.startswith("ok      "):
        raise AssertionError("wrong actual interior native row anchor")
    offset = report.start(1) + len(first)
    if text[offset:offset+1] != "\n":
        raise AssertionError("wrong actual native LF anchor")
    non_lf = ("\r", "\v", "\f", "\x1c", "\x1d", "\x1e", "\x85",
              "\u2028", "\u2029", "\x00", "\t", "\x1b", "\x7f", "\x80", "\r\n")
    corruptions = [
        (text[:offset] + char + text[offset+1:], "native output is not exact LF records")
        for char in non_lf
    ]
    corruptions += [
        (text[:report.start()] + footer[0] + text[report.start():], "native success terminal before report"),
        (text[:report.start()] + "\v\n" + text[report.start():], "native output is not exact LF records"),
        (text.rstrip("\n"), "native output is not exact LF records"),
    ]
    if len(corruptions) != 18 or len({bad for bad, _ in corruptions}) != 18:
        raise AssertionError("wrong native line control inventory")
    for bad, reason in corruptions:
        if bad == text:
            raise AssertionError("native line control no-op")
        try:
            require_native(SimpleNamespace(returncode=0, stdout=bad), names)
        except AssertionError as error:
            if str(error) != reason:
                raise AssertionError("wrong native line corruption refusal") from None
        else:
            raise AssertionError("corrupt actual native LF/success framing accepted")
    return len(corruptions)


def native_terminal_controls(run, names):
    """Project exact historical terminal envelopes onto the actual exact-name report."""
    from types import SimpleNamespace
    report = REPORT.search(run.stdout)
    assert report is not None
    prefix = report[0]
    found = "INFO: Found 1 test target...\n"
    target = "Target //:protected_flow_test up-to-date:\n"
    lead = found + target + "  bazel-bin/protected_flow_test.sh\nINFO: Elapsed time: 203.303s, Critical Path: 158.25s\n"
    build = ("INFO: 78 processes: 49 disk cache hit, 6 internal, 24 processwrapper-sandbox.\n"
             "INFO: Build completed successfully, 78 total actions\n")
    result = "//:protected_flow_test     PASSED in 0.3s\n\nExecuted 1 out of 1 test: 1 test passes.\n"
    size_note = ("There were tests whose specified size is too big. Use the --test_verbose_timeout_warnings "
                 "command line option to see which ones these are.\n")
    empty_info = "INFO: \n"
    complete = "[78 / 78] 1 / 1 tests; no actions running\n"
    basic = prefix + lead + build + result
    observed = prefix + lead + build + empty_info + result + size_note + empty_info
    progress = prefix + lead.replace(found, found + complete, 1) + build + empty_info + result + size_note + empty_info
    positives = (
        basic,
        prefix + lead + result + size_note + build,
        observed,
        prefix + lead + build + empty_info + result,
        prefix + lead + build + result + empty_info,
        progress,
    )
    for accepted in positives:
        require_native(SimpleNamespace(returncode=0, stdout=accepted), names)
    corruptions = (
        observed.replace(empty_info, "INFO: unexpected failure\n", 1),
        observed.removesuffix(empty_info) + "INFO: unexpected failure\n",
        observed.replace(empty_info, empty_info + empty_info, 1),
        observed + empty_info,
        observed.replace(empty_info, "INFO:\n", 1),
        observed.replace(empty_info, "[8 / 9] INFO: \n", 1),
        observed.replace(empty_info, "INFO:  \n", 1),
        prefix + empty_info + lead + build + result,
        progress.replace("[78 / 78]", "[77 / 77]", 1),
        progress.replace("[78 / 78]", "[78 / 77]", 1),
        progress.replace("[78 / 78]", "[0 / 0]", 1),
        progress.replace("[78 / 78]", "[078 / 078]", 1),
        progress.replace("[78 / 78]", "[\u0667\u0668 / \u0667\u0668]", 1),
        progress.replace("1 / 1 tests; no actions running", "0 / 1 tests; no actions running", 1),
        progress.replace("1 / 1 tests; no actions running", "1 / 2 tests; no actions running", 1),
        progress.replace("no actions running", "1 action running", 1),
        progress.replace("no actions running", "fatal: unexpected failure", 1),
        progress.replace(complete, complete.rstrip("\n") + " \n", 1),
        progress.replace(complete, " " + complete, 1),
        progress.replace(complete, complete * 2, 1),
        progress.replace(found + complete, complete + found, 1),
        basic.replace(target, target + complete, 1),
        progress.replace("78 total actions", "77 total actions", 1),
        progress.replace("78 total actions", "078 total actions", 1),
    )
    if len(corruptions) != 24 or len(set(corruptions)) != 24 or set(corruptions).intersection(positives):
        raise AssertionError("wrong native historical terminal control inventory")
    for corrupt in corruptions:
        try:
            require_native(SimpleNamespace(returncode=0, stdout=corrupt), names)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt historical native terminal accepted")
    try:
        require_native(SimpleNamespace(returncode=1, stdout=basic), names)
    except AssertionError:
        pass
    else:
        raise AssertionError("historical native terminal admitted wrong exit")
    return len(corruptions) + 1


def mutation_controls(run, function, source):
    from types import SimpleNamespace
    text = run.stdout
    goal = "error: " + "`policy-" + function + "` has goals that its tactic doesn't prove"
    line, _ = expected_declaration(source, function)
    marker = "found 1 error"
    transforms = (
        text.replace(goal, "error: unrelated", 1),
        text.replace(goal, goal + "\nerror: unrelated", 1),
        text.replace(marker, "found 2 errors", 1),
        text.replace(marker, "found nope errors", 1),
        text.replace(marker, "found 01 error", 1),
        text.replace(marker, "found 1 errors", 1),
        text.replace(marker, "[1 / 9] error: unrelated\n" + marker, 1),
        text.replace(marker, "[1 / 9] found 2 errors\n" + marker, 1),
        text.replace(marker, "INFO: fatal unrelated\n" + marker, 1),
        text.replace(marker, "found 0 errors\n" + marker, 1),
        text.replace("//:atuin_protected_auth_flow.tests failed:", "//:atuin_protected_auth_flow failed:", 1),
        text.replace("src/policy.rt:", "src/lib.rt:", 1),
        text.replace(f"src/policy.rt:{line}:1", f"src/policy.rt:{line}:2", 1),
        text.replace(f"src/policy.rt:{line}:1", f"src/policy.rt:0{line}:1", 1),
        text.replace(f"src/policy.rt:{line}:1", f"src/policy.rt:{line}:01", 1),
        text.replace("| ^\n", "|  ^\n", 1),
        text + "INFO: fatal unrelated\n",
        text.replace(END, END + "\n" + END, 1),
        text.replace("\n", "\r\n", 1),
    )
    for index, changed in enumerate(transforms, 1):
        if changed == text:
            raise AssertionError("mutation no-op log control " + str(index))
        try:
            require_mutation(SimpleNamespace(returncode=1, stdout=changed), function, source)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupted dual-owner log accepted " + str(index))
    return len(transforms) + wrapped_goal_controls(run,function,source)


def wrapped_goal_controls(run,function,source):
    """Corrupt the actual wrapped note without changing the owner/goal."""
    from types import SimpleNamespace
    lines=run.stdout[:-1].split("\n")
    anchors=[i for i,line in enumerate(lines) if line==WRAPPED_GOAL_LEAD]
    if not anchors:
        return 0
    # Source-bound refusal has already passed require_mutation. For
    # each actual lead, test focused corruption at that exact occurrence.
    checked=0
    for number in anchors:
        start=number-1
        while start>=0 and lines[start].startswith(RENDERED_NOTE):
            start-=1
        prior=lines[start+1:number]
        if (not prior or not wrapped_goal_note(lines,number,start+1) or
                number+1>=len(lines)):
            raise AssertionError("wrong actual wrapped goal anchor")
        following=lines[number+1]
        bad_context=[line.replace("the goal does not follow","the statement is known") for line in prior]
        wrong_tactic=[re.sub(r"`(?:grind|grind_qf)`(?=: the goal does not follow)",
                      "`unrelated`",line,count=1) if goal_reason(line) else line for line in prior]
        wrong_prefix=[RENDERED_NOTE+"context "+line[len(RENDERED_NOTE):]
                      if goal_reason(line) else line for line in prior]
        if any(value==prior for value in (bad_context,wrong_tactic,wrong_prefix)):
            raise AssertionError("missing actual wrapped goal context control")
        def changed(before=None,lead=None,after=None):
            return "\n".join(lines[:start+1]+(prior if before is None else before)+
                ([WRAPPED_GOAL_LEAD] if lead is None else lead)+
                ([following] if after is None else after)+lines[number+2:])+"\n"
        owner_index=next((i for i in range(number-1,-1,-1) if ACTION.fullmatch(lines[i])),None)
        if owner_index is None:
            raise AssertionError("wrapped goal control lacks actual owner")
        outside="\n".join(lines[:owner_index]+[WRAPPED_GOAL_LEAD]+lines[owner_index:])+"\n"
        variants=(
            changed(lead=[WRAPPED_GOAL_LEAD+" "]),
            changed(lead=[WRAPPED_GOAL_LEAD[:-1]]),
            changed(lead=[WRAPPED_GOAL_LEAD+" unrelated"]),
            changed(lead=[WRAPPED_GOAL_LEAD[1:]]),
            changed(lead=[WRAPPED_GOAL_LEAD,WRAPPED_GOAL_LEAD]),
            changed(after=[RENDERED_NOTE+"unrelated term"]),
            changed(after=[RENDERED_NOTE+"`"]),
            changed(after=[RENDERED_NOTE+"``"]),
            changed(after=[RENDERED_NOTE+"`fatal unrelated"]),
            changed(before=bad_context),
            changed(before=wrong_tactic),
            changed(before=wrong_prefix),
            changed(lead=[WRAPPED_GOAL_LEAD.replace("The hypotheses","the hypotheses")]),
            outside,
        )
        expected=14
        if ADVICE_FIRST_GOAL_REASON in prior:
            # Preserve the actual named goal and substantive continuation;
            # change only the source-pinned advice-first context.
            for changed_advice in (
                    ADVICE_FIRST_GOAL_REASON.replace("rules out","shows"),
                    ADVICE_FIRST_GOAL_REASON.replace(" — "," - "),
                    ADVICE_FIRST_GOAL_REASON.replace("change the statement","Change the statement"),
                    ADVICE_FIRST_GOAL_REASON.removesuffix(".")):
                altered=[changed_advice if line==ADVICE_FIRST_GOAL_REASON else line for line in prior]
                if altered==prior:
                    raise AssertionError("advice-first corruption no-op")
                variants+=(changed(before=altered),)
                expected+=1
        if len(variants)!=expected or len(set(variants))!=expected or run.stdout in variants:
            raise AssertionError("wrong wrapped goal corruption inventory")
        for bad in variants:
            try:
                require_mutation(SimpleNamespace(returncode=1,stdout=bad),function,source)
            except AssertionError:
                pass
            else:
                raise AssertionError("corrupt actual wrapped goal note accepted")
        checked+=len(variants)
    return checked


# One fixed previous rejected row, independently identified by actual
# job 160693939573 and artifact 17922750207 (ordinary+test theorems).
# Its meaning has NOT been established. These names are a finite public
# vocabulary from the pinned AnTT told.rs/omega.rs diagnostic renderers
# and this package's synthetic scalar policy source. Output only ordinal
# IDs, never an arbitrary token, term, path or reconstructed message.
LOCKED_DIAGNOSTIC_ANCHOR_SHA256 = "0a055183f1c417aa08a957464e099b09fc5c63349fbec4e9787de25763c58f81"
RENDERER_PUBLIC_VOCABULARY = (
    "The", "the", "hypotheses", "hold", "and", "goal", "fail", "fails",
    "failed", "failure", "failures", "error", "errors", "fatal", "at",
    "where", "it", "asks", "for", "does", "not", "follow", "as", "is",
    "posed", "here", "nothing", "but", "type", "known", "of", "grind",
    "grind_qf", "omega", "As", "far", "they", "tell", "By", "facts",
    "that", "had", "used", "All", "holds", "read", "from", "what",
    "part", "true", "false", "True", "False", "result", "exact", "in_tx",
    "same_lease", "account_locked", "same_scope", "same_verifier",
    "same_epoch", "same_revision", "active_config", "more", "terms",
    "values", "change", "statement", "or", "bring", "in", "a",
    "hypothesis", "makes", "rules", "out", "shown", "which", "be",
    "may", "proof", "found", "no", "on", "its", "own", "It", "did",
    "look", "into", "named", "at_zero", "every", "atom", "atoms",
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "-", "`", ",",
    ".", ":", ";", "=", "(", ")", "[", "]", "{", "}", "<", ">",
    "&", "|", "!", "≡", "→", "λ", "_", "'", "\"",
)
RENDERER_PUBLIC_PHRASES = (
    "the goal fails", "the goal fails, where it asks for ",
    "the goal does not follow", "The hypotheses hold, and ",
    "All of that holds, and ", "As far as they tell, ",
    "By the facts that it had used, ", "It did not look into ",
    "it fails", "the part fails", "more terms",
)


def renderer_projection(line):
    """Finite safe vocabulary projection, not a proof/log admission parser."""
    import hashlib

    encoded=line.encode("utf-8")
    if len(encoded)>256 or "\n" in line or NATIVE_NON_LF_CONTROL.search(line):
        return None
    pieces=re.findall(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+| +|[^ ]",line)
    if len(pieces)>128 or "".join(pieces)!=line:
        return None
    tokens=[]
    for piece in pieces:
        if piece and set(piece)=={" "}:
            tokens.append({"spaces":len(piece)})
        elif piece in RENDERER_PUBLIC_VOCABULARY:
            tokens.append({"id":RENDERER_PUBLIC_VOCABULARY.index(piece)+1})
        else:
            raw=piece.encode("utf-8")
            tokens.append({"unknown_bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()})
    return {"bytes":len(encoded),"sha256":hashlib.sha256(encoded).hexdigest(),
            "public_phrase_ids":[i+1 for i,value in enumerate(RENDERER_PUBLIC_PHRASES) if value in line],
            "tokens":tokens}


# Diagnostic projection only. Never return an unknown message, path, source
# excerpt, command, argument, exception string, or note text. The strict
# parsers above have no new accepted branches. This receipt is produced
# only on an actual validator/control rejection.
def mutation_failure_shape(run, function, source, error):
    import hashlib
    from collections import Counter

    try:
        declaration, _ = expected_declaration(source, function)
    except AssertionError:
        declaration = 0
    want = "error: " + chr(96) + "policy-" + function + chr(96) + " has goals that its tactic doesn't prove"
    actual = run.stdout
    if isinstance(actual, bytes):
        try:
            text = actual.decode("utf-8", errors="strict")
            utf8 = True
        except UnicodeError:
            text = actual.decode("utf-8", errors="replace")
            utf8 = False
    else:
        text, utf8 = actual, True

    # Inspect at most the first 512 LF records. Counts indicate truncation;
    # outside-the-budget information never becomes a new acceptance rule.
    original = source.splitlines()
    record_count = text.count("\n") + 1
    lines = text.split("\n", 512)[:512]
    kinds = Counter()
    frames = []
    trouble = (
        ("failure", r"\b(?:error|errors|fail|fails|failed|failure|failures|fatal)\b"),
        ("not-proved", r"\b(?:cannot|could not|unable|did not|unexpected)\b"),
        ("runtime", r"\b(?:panic\w*|crash\w*|killed|segfault|segmentation|traceback|exception|internal|abort\w*)\b"),
        ("resource", r"\b(?:overflow\w*|out of memory|timed? out|timeout|signal|terminated)\b"),
        ("warning", r"\bwarning\b"),
    )

    def classify(line):
        action=ACTION.fullmatch(line)
        if action:
            return ("owner-action", {"owner":"ordinary" if action[1]==OWNERS[0] else "tests"})
        if line == END:
            return ("negative-terminal", {})
        if line.startswith("INFO: Build completed successfully"):
            return ("positive-terminal", {})
        if line.startswith("error: "):
            return ("named-goal" if line==want else "other-error", {})
        place=PLACE.fullmatch(line)
        if place:
            valid=place[1]=="src/policy.rt" and len(place[2])<=4 and len(place[3])<=4
            row,col=(int(place[2]),int(place[3])) if valid else (0,0)
            valid=valid and 1<=row<=len(original) and 1<=col<=len(original[row-1])+1
            return ("place", {"selected_path":place[1]=="src/policy.rt",
                "line":row if valid else 0,"column":col if valid else 0,
                "exact_declaration":valid and row==declaration and col==1})
        excerpt=EXCERPT.fullmatch(line)
        if excerpt:
            row=int(excerpt[1]) if len(excerpt[1])<=4 else 0
            return ("excerpt", {"selected_line":row if 1<=row<=len(original) else 0,
                "exact_source":1<=row<=len(original) and excerpt[2]==original[row-1]})
        if MARK.fullmatch(line):
            return ("exact-caret", {})
        if BAR.fullmatch(line):
            return ("bar", {})
        count=FOOTER.fullmatch(line)
        if count:
            number=int(count[1]) if len(count[1])<=4 else 0
            return ("footer", {"count":number,"canonical_singular":line=="found 1 error"})
        if not line.strip():
            return ("blank", {})
        if line==HINT or MEMORY.fullmatch(line):
            return ("known-compiler-hint", {})
        if FAILED_BUILD.fullmatch(line):
            return ("expected-failed-build-summary", {})
        if ORDINARY.fullmatch(line):
            return ("ordinary-with-marker" if BROKEN.search(line) else "ordinary", {})
        if NOTE.fullmatch(line):
            cleaned=PHRASES.sub("",line)
            return ("note-forbidden" if INNER.search(cleaned) else "note-shape",
                {"known_goal_phrase":"the goal fails, where it asks for " in line,
                 "known_unexamined_phrase":"It did not look into " in line,
                 "trouble_classes":[name for name,pattern in trouble if re.search(pattern,cleaned,re.IGNORECASE)]})
        return ("unclassified", {"diagnostic_marker":bool(BROKEN.search(line)),
                                    "inner_marker":bool(INNER.search(PHRASES.sub("",line)))})

    for number,line in enumerate(lines,1):
        category, data=classify(line) if len(line)<=8192 else ("record-too-long", {})
        kinds[category]+=1
        # The sequence preserves the frame boundary and unknown line
        # identity without disclosing any verbatim line.
        frames.append({"record":number,"category":category,"bytes":len(line.encode("utf-8")),
            "indent":len(line)-len(line.lstrip(" ")),"sha256":hashlib.sha256(line.encode("utf-8")).hexdigest(),
            **data})

    message=str(error)
    control=re.fullmatch(r"(mutation no-op log control|corrupted dual-owner log accepted) ([1-9][0-9]{0,2})",message)
    predicate, anchor = "unclassified-predicate", None
    if control:
        predicate="control-no-op" if control[1]=="mutation no-op log control" else "control-accepted"
    elif message=="wrong exact dual-owner goal":
        predicate="wrong-exact-goal"
    elif message=="wrong proof declaration anchor":
        predicate="wrong-declaration-anchor"
    else:
        prefix="no targeted proof rejection for "+function+": "
        if message.startswith(prefix):
            rest=message[len(prefix):]
            mappings=(("exit code ","compiler-status"),("noncanonical output records","noncanonical-records"),
                      ("both production and test theorem must reject it, and nothing after them: ","owner-or-terminal-count"),
                      ("unattributed or repeated: ","unattributed-line"),
                      ("the output has no end","missing-terminal"))
            for start, label in mappings:
                if rest.startswith(start):
                    predicate=label
                    if label=="unattributed-line":
                        anchor=rest[len(start):]
                    break
            for owner in OWNERS:
                if rest.startswith(owner+" reports an error without its place in a source: "):
                    predicate="diagnostic-place"
                    anchor=rest[len(owner+" reports an error without its place in a source: "):]
                elif rest.startswith(owner+" reports "):
                    predicate="diagnostic-count"
                elif rest.startswith("unexpected output of "+owner+": "):
                    predicate="diagnostic-interior"
                    anchor=rest[len("unexpected output of "+owner+": "):]
    anchors=[i for i,line in enumerate(lines,1) if anchor is not None and line==anchor][:4]
    # Project ONE exact historical rejected note, even if its identical
    # bytes appeared in both owner actions. Unknown/new anchors receive
    # only the original V1.2 record shape and digest. No accepted branch
    # or error category uses this projection.
    renderer=None
    if (function=="locked" and predicate=="diagnostic-interior" and anchors and
            utf8 and anchor is not None and len(anchor.encode("utf-8"))==67 and
            NOTE.fullmatch(anchor) and INNER.search(PHRASES.sub("",anchor)) and
            hashlib.sha256(anchor.encode("utf-8")).hexdigest()==LOCKED_DIAGNOSTIC_ANCHOR_SHA256):
        renderer=renderer_projection(anchor)
        # Bounded fixed booleans only. If a future run has the same
        # lead but refuses its adjacent frame, retain the exact reason
        # shape without exposing the displayed counterexample term.
        contexts=[]
        for index in anchors:
            number=index-1
            earlier=number-1
            prior=[]
            while earlier>=0 and len(prior)<32 and lines[earlier].startswith(RENDERED_NOTE):
                prior.append(lines[earlier])
                earlier-=1
            following=lines[number+1] if number+1<len(lines) else ""
            contexts.append({"record":index,"prior_rendered_lines":len(prior),
                "prior_named_goal":any(goal_reason(line) for line in prior),
                "prior_advice_first":ADVICE_FIRST_GOAL_REASON in prior,
                "prior_reason_phrase":any("the goal does not follow" in line for line in prior),
                "prior_ordinary":all(ordinary_note(line) for line in prior),
                "following_rendered":following.startswith(RENDERED_NOTE),
                "following_backtick":following.startswith(RENDERED_NOTE+"`"),
                "following_substantive":bool(re.search(r"[^`\s]",following[len(RENDERED_NOTE)+1:])),
                "following_ordinary":ordinary_note(following)})
        if renderer is not None:
            renderer["contexts"]=contexts
    return {"predicate":predicate,"control_index":int(control[2]) if control else 0,
            "anchor_records":anchors,"locked_renderer_projection":renderer,
            "returncode":run.returncode,"utf8":utf8,"ends_lf":text.endswith("\n"),
            "non_lf_control":bool(NATIVE_NON_LF_CONTROL.search(text)),
            "record_count":record_count,"retained_records":len(lines),"exact_declaration_line":declaration,
            "category_counts":dict(sorted(kinds.items())),"records":frames}


def mutation_reporter_controls(run, function, source):
    import json
    from types import SimpleNamespace
    canary="PRIVATE_SYNTHETIC_PROJECTION_CANARY"
    prefix="no targeted proof rejection for "+function+": unattributed or repeated: "
    shape=mutation_failure_shape(SimpleNamespace(returncode=1,stdout=canary+"\n"),function,source,
                                 AssertionError(prefix+canary))
    if shape["predicate"]!="unattributed-line" or shape["anchor_records"]!=[1] or canary in json.dumps(shape):
        raise AssertionError("wrong private mutation diagnostic projection")
    for message,predicate,index in (("mutation no-op log control 4","control-no-op",4),
              ("corrupted dual-owner log accepted 8","control-accepted",8),
              (canary,"unclassified-predicate",0)):
        result=mutation_failure_shape(run,function,source,AssertionError(message))
        if (result["predicate"],result["control_index"])!=(predicate,index) or canary in json.dumps(result):
            raise AssertionError("wrong private mutation predicate projection")
    # These are data-only controls hosted on each real accepted mutation.
    # The unknown canary must be represented by its byte count and hash,
    # never shown. Public vocabulary IDs are precise and spaces preserved.
    projected_line="      -- The hypotheses hold, and the goal fails at `"+canary+"` = `false`"
    projected=renderer_projection(projected_line)
    unknown={"unknown_bytes":len(canary),"sha256":__import__("hashlib").sha256(canary.encode("ascii")).hexdigest()}
    if (projected is None or projected["tokens"][:3]!=[{"spaces":6},
            {"id":RENDERER_PUBLIC_VOCABULARY.index("-")+1},
            {"id":RENDERER_PUBLIC_VOCABULARY.index("-")+1}] or
            projected["public_phrase_ids"]!=[1,4] or
            projected["tokens"].count(unknown)!=1 or canary in json.dumps(projected)):
        raise AssertionError("wrong fixed renderer vocabulary projection")
    unrelated="      -- the goal failed at "+canary
    result=mutation_failure_shape(SimpleNamespace(returncode=1,stdout=unrelated+"\n"),"locked",source,
        AssertionError("no targeted proof rejection for locked: unexpected output of "+OWNERS[0]+": "+unrelated))
    if (result["predicate"]!="diagnostic-interior" or result["anchor_records"]!=[1] or
            result["locked_renderer_projection"] is not None or canary in json.dumps(result)):
        raise AssertionError("new renderer note was exposed")
    for over_budget in ("a"*257, ";"*129, "x\r", "x\n", "x\x00"):
        if renderer_projection(over_budget) is not None:
            raise AssertionError("renderer projection accepted noncanonical or oversized input")
    if shape["locked_renderer_projection"] is not None:
        raise AssertionError("unattributed renderer projection")
    # Independent finite renderer shapes exercise the exact source
    # delimiter, not a synthetic passing theorem receipt. Actual wrapped
    # note controls above still run on both real theorem owner logs.
    prior=RENDERED_NOTE+"`grind`: the goal does not follow"
    term=RENDERED_NOTE+"`same_scope` = `false`"
    full=WRAPPED_GOAL_LEAD+" `same_scope`"
    if (not ordinary_note(full) or ordinary_note(WRAPPED_GOAL_LEAD) or
            not wrapped_goal_note([prior,WRAPPED_GOAL_LEAD,term],1,0) or
            not wrapped_goal_note([ADVICE_FIRST_GOAL_REASON,WRAPPED_GOAL_LEAD,term],1,0)):
        raise AssertionError("wrong pinned wrapped/inline renderer positive shape")
    # The actual advice-first context is exact public renderer text.
    if __import__("hashlib").sha256(ADVICE_FIRST_GOAL_REASON.encode("utf-8")).hexdigest()!=(
            "cb72742f9291fadd058de9331ac12be2e27774f743c891d42384c98dd4cbcd58"):
        raise AssertionError("wrong actual advice-first source identity")
    shapes=(
        ([prior,WRAPPED_GOAL_LEAD],1,0),
        ([WRAPPED_GOAL_LEAD,term],0,0),
        ([prior,WRAPPED_GOAL_LEAD,RENDERED_NOTE+"`"],1,0),
        ([prior,WRAPPED_GOAL_LEAD,RENDERED_NOTE+"``"],1,0),
        ([RENDERED_NOTE+"note "+prior[len(RENDERED_NOTE):],WRAPPED_GOAL_LEAD,term],1,0),
        ([RENDERED_NOTE+"`unrelated`: the goal does not follow",WRAPPED_GOAL_LEAD,term],1,0),
        ([RENDERED_NOTE+"`grind`: the goal does not following",WRAPPED_GOAL_LEAD,term],1,0),
        ([prior,WRAPPED_GOAL_LEAD,RENDERED_NOTE+"not a term"],1,0),
        ([prior,WRAPPED_GOAL_LEAD,RENDERED_NOTE+"`fatal"],1,0),
        ([prior,WRAPPED_GOAL_LEAD+" ",term],1,0),
        ([prior,WRAPPED_GOAL_LEAD,term],1,1),
        ([prior,WRAPPED_GOAL_LEAD,WRAPPED_GOAL_LEAD,term],2,0),
        ([prior]+[RENDERED_NOTE+"value"]*32+[WRAPPED_GOAL_LEAD,term],33,0),
        ([ADVICE_FIRST_GOAL_REASON.replace("rules out","shows"),WRAPPED_GOAL_LEAD,term],1,0),
        ([ADVICE_FIRST_GOAL_REASON.replace(" — "," - "),WRAPPED_GOAL_LEAD,term],1,0),
        ([ADVICE_FIRST_GOAL_REASON.replace("change the statement","Change the statement"),WRAPPED_GOAL_LEAD,term],1,0),
        ([ADVICE_FIRST_GOAL_REASON.removesuffix("."),WRAPPED_GOAL_LEAD,term],1,0),
        ([ADVICE_FIRST_GOAL_REASON.replace("`grind_qf`","`unrelated`"),WRAPPED_GOAL_LEAD,term],1,0),
    )
    if any(wrapped_goal_note(rows,index,begin) for rows,index,begin in shapes):
        raise AssertionError("corrupt finite wrapped renderer shape accepted")
    if any(ordinary_note(WRAPPED_GOAL_LEAD+suffix) for suffix in (" "," unrelated"," fatal")):
        raise AssertionError("invalid inline FailsAt delimiter accepted")
    return 35
