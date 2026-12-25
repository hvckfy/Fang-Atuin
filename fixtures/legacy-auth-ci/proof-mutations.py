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


FLOW_REQUIRED = "//:legacy_auth_fixture.crate"
FLOW_OWNERS = {FLOW_REQUIRED,"//:legacy_auth_fixture.tests"}
FLOW_END = "ERROR: Build did NOT complete successfully"
FLOW_SUCCESS = re.compile(r"INFO: Build completed successfully, \d+ total actions?")
FLOW_ACTION = re.compile(
    r"ERROR: \S+/BUILD\.bazel:[1-9]\d*:[1-9]\d*: Checking the theorem of "
    r"(//:legacy_auth_fixture(?:\.crate|\.tests)) failed: \(Exit 1\): rattle failed: "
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
    r"From (?:Checking the [\w-]+ of|Running the [\w-]+ step of|Testing) \S+:)|"
    r"Target \S+ up-to-date:|  bazel-bin/\S+")
FLOW_HINT = "Use --sandbox_debug to see verbose messages from the sandbox and retain the sandbox build root for debugging"
FLOW_FAILURE_SUMMARY = {"Target //:legacy_auth_fixture.crate failed to build",
                        "Use --verbose_failures to see the command lines of failed build steps."}


def flow_ordinary(line):
    return FLOW_ORDINARY.fullmatch(line) and not FLOW_STRANGE.search(line)


def require_rejection(run, name, source):
    """Require the actual fixture library theorem and any reported additional
    test owner to reject the exact named scalar; no extra error/footer."""
    def wrong(message):
        raise AssertionError("not exact fixture theorem rejection for " + name + ": " + message)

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
                    or not re.fullmatch(r" +\| \^", lines[i + 4])):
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
            if FLOW_REQUIRED not in seen or not seen.issubset(FLOW_OWNERS) or any(rest.strip() for rest in lines[i:]):
                wrong("wrong terminal summary or owners")
            return sorted(seen)
        elif line in FLOW_FAILURE_SUMMARY:
            if FLOW_REQUIRED not in seen or not seen.issubset(FLOW_OWNERS):
                wrong("premature failure summary")
        elif not flow_ordinary(line):
            wrong("unattributed output")
    wrong("missing final build failure")



# Classification is deliberately separate from the acceptance grammar.
# Unknown positive output still fails the proof run. Only these static
# families and bounded line counts can cross into the hosted public log;
# never include output text, paths, argv, environment values or hashes.
POSITIVE_STAGES={"clean","equivalent","restored"}
DIAGNOSTIC_LIMIT=256
DIAGNOSTIC_FAMILIES=frozenset((
    "oversize","control-byte","ordinary-strange-guard","ordinary-trailing-space",
    "progress-compiling-exact","progress-linking-exact","progress-compiling-other",
    "progress-linking-other","progress-genrule","progress-check","progress-running",
    "progress-other","openssl-provider-from-exact","openssl-installvars-keys-exact",
    "openssl-installvars-uninitialized","openssl-installvars-assignment",
    "info-from-compile","info-from-link","info-from-other","info-processes",
    "info-analyzed","info-found","info-elapsed","info-repository","info-other",
    "bazel-extract-exact","bazel-start","repo-mapping","loading","analyzing",
    "target-status","indented-output","warning","debug","error","strange-other","unknown",
))
DIAG_PROGRESS_PREFIX=re.compile(r"^\[[\d,]+ / [\d,]+\] (?:\d+ / \d+ tests?; )?(?:\[\w+\] )?")
DIAG_PROGRESS_TAIL=(
    r"\S+(?: \[for tool\])?(?:; Downloading \S+(?:, [\d.]+ [KMG]?i?B(?: / [\d.]+ [KMG]?i?B)?)?)?"
    r"(?:; \d+s(?: [a-z]+(?:-[a-z]+)*(?:, [a-z]+(?:-[a-z]+)*)*)?)?(?: \.\.\. \(\d+ actions?(?:, \d+)? running\))?")
DIAG_OPENSSL_ASSIGNMENT=re.compile(
    r"DEBUG: (?:APPLINKDIR|BINDIR|CMAKECONFIGDIR|COMMENT|ENGINESDIR|INCLUDEDIR|LDLIBS|LIBDIR|"
    r"MODULESDIR|PKGCONFIGDIR|PREFIX|VERSION|libdir) = .+")
DIAG_OPENSSL_KEYS=(
    "DEBUG: all keys: APPLINKDIR, BINDIR, CMAKECONFIGDIR, COMMENT, ENGINESDIR, "
    "INCLUDEDIR, LDLIBS, LIBDIR, MODULESDIR, PKGCONFIGDIR, PREFIX, VERSION, libdir")


def refused_shape(line):
    if len(line)>4096: return "oversize"
    if any((ord(char)<32 and char!="\t") or ord(char)==127 for char in line):
        return "control-byte"
    if FLOW_ORDINARY.fullmatch(line) and FLOW_STRANGE.search(line):
        return "ordinary-strange-guard"
    if line!=line.rstrip() and flow_ordinary(line.rstrip()):
        return "ordinary-trailing-space"
    progress=DIAG_PROGRESS_PREFIX.match(line)
    if progress:
        tail=line[progress.end():]
        for word,exact,other in (("Compiling","progress-compiling-exact","progress-compiling-other"),
                                 ("Linking","progress-linking-exact","progress-linking-other")):
            if re.fullmatch(word+" "+DIAG_PROGRESS_TAIL,tail):return exact
            if tail.startswith(word+" "):return other
        for prefix,family in (("Executing genrule ","progress-genrule"),
                              ("Checking the ","progress-check"),("Running the ","progress-running")):
            if tail.startswith(prefix):return family
        return "progress-other"
    if line=="INFO: From Executing genrule @@fang_openssl_backend+//:build_private_provider:":
        return "openssl-provider-from-exact"
    if line==DIAG_OPENSSL_KEYS:return "openssl-installvars-keys-exact"
    if DIAG_OPENSSL_ASSIGNMENT.fullmatch(line):
        if re.search(r"Use of uninitialized value .+ at \.\./openssl-3\.5\.10/util/mkinstallvars\.pl line (?:57|75|91)\.$",line):
            return "openssl-installvars-uninitialized"
        return "openssl-installvars-assignment"
    if re.fullmatch(r"INFO: From Compiling \S+:",line):return "info-from-compile"
    if re.fullmatch(r"INFO: From Linking \S+:",line):return "info-from-link"
    if line=="Extracting Bazel installation...":return "bazel-extract-exact"
    prefixes=(("INFO: From ","info-from-other"),("INFO: Analyzed ","info-analyzed"),
              ("INFO: Found ","info-found"),("INFO: Elapsed time: ","info-elapsed"),
              ("INFO: Repository ","info-repository"),("Starting local Bazel server ","bazel-start"),
              ("Computing main repo mapping:","repo-mapping"),("Loading:","loading"),("Analyzing:","analyzing"),
              ("Target ","target-status"),("WARNING:","warning"),("DEBUG:","debug"),("ERROR:","error"))
    if re.match(r"^INFO: \d+ process",line):return "info-processes"
    for prefix,family in prefixes:
        if line.startswith(prefix):return family
    if line.startswith("INFO:"):return "info-other"
    if line[:1].isspace():return "indented-output"
    if FLOW_STRANGE.search(line):return "strange-other"
    return "unknown"


def positive_refusal(name,rejected):
    stage=name if name in POSITIVE_STAGES else "other"
    counts={}
    for line in rejected[:DIAGNOSTIC_LIMIT]:
        family=refused_shape(line)
        if family not in DIAGNOSTIC_FAMILIES:family="unknown"
        counts[family]=counts.get(family,0)+1
    total=(str(DIAGNOSTIC_LIMIT)+"+" if len(rejected)>DIAGNOSTIC_LIMIT else str(len(rejected)))
    shape=",".join(family+":"+str(counts[family]) for family in sorted(counts))
    # No field below is a substring copied from the raw build log.
    return "FANG_AUTH_PROOF_POSITIVE_REFUSED stage="+stage+" rejected="+total+" shapes="+shape


def require_success(run, name):
    if run.returncode != 0:
        raise SystemExit("positive fixture theorem failed: "+name)
    lines=run.stdout.splitlines()
    terminals=[i for i,line in enumerate(lines) if FLOW_SUCCESS.fullmatch(line)]
    if len(terminals)!=1 or any(rest.strip() for rest in lines[terminals[0]+1:]):
        raise SystemExit("wrong exact positive fixture theorem footer")
    rejected=[line for i,line in enumerate(lines) if i!=terminals[0] and not flow_ordinary(line)]
    if rejected:
        raise SystemExit(positive_refusal(name,rejected))


def diagnostic_controls():
    from types import SimpleNamespace
    marker="PRIVATE_SYNTHETIC_CANARY_NEVERSHARE"
    footer="INFO: Build completed successfully, 1 total action"
    # All lines are deliberately refused by the existing positive parser;
    # expected receipt values are independently fixed static families.
    cases=(
        ("[311 / 319] [Scann] Compiling /tmp/"+marker+".c ... (2 actions, 0 running)","progress-compiling-exact"),
        ("[1 / 9] Linking /tmp/"+marker+"; 1s processwrapper-sandbox","progress-linking-exact"),
        ("INFO: From Executing genrule @@fang_openssl_backend+//:build_private_provider:","openssl-provider-from-exact"),
        ("DEBUG: PREFIX = /tmp/"+marker+" => PREFIX = /opt/"+marker,"openssl-installvars-assignment"),
        ("DEBUG: LIBDIR = "+marker+" => Use of uninitialized value in print at ../openssl-3.5.10/util/mkinstallvars.pl line 91.","openssl-installvars-uninitialized"),
        (DIAG_OPENSSL_KEYS,"openssl-installvars-keys-exact"),
        ("Extracting Bazel installation...","bazel-extract-exact"),
        ("WARNING: "+marker,"warning"),("ERROR: "+marker,"error"),
        ("Target //:panic up-to-date:","ordinary-strange-guard"),
        ("INFO: Found 1 target... ","ordinary-trailing-space"),
        ("\x1b[31m"+marker,"control-byte"),("opaque:"+marker,"unknown"),
        (marker*300,"oversize"),
    )
    for line,family in cases:
        exact="FANG_AUTH_PROOF_POSITIVE_REFUSED stage=clean rejected=1 shapes="+family+":1"
        try:
            require_success(SimpleNamespace(returncode=0,stdout=line+"\n"+footer),"clean")
        except SystemExit as failure:
            receipt=str(failure)
            if receipt!=exact or marker in receipt:
                raise AssertionError("positive log diagnostic privacy/shape control refused") from None
        else:
            raise AssertionError("positive log diagnostic accepted refused input")
    bounded=positive_refusal(marker,["opaque:"+marker]*(DIAGNOSTIC_LIMIT+33))
    if bounded!="FANG_AUTH_PROOF_POSITIVE_REFUSED stage=other rejected=256+ shapes=unknown:256" or marker in bounded:
        raise AssertionError("positive log diagnostic bound/privacy control refused")
    return len(cases)+1


def raw_controls(source):
    from types import SimpleNamespace
    line,declaration=next((i,line) for i,line in enumerate(source.splitlines(),1)
                          if line.startswith("pub(super) fn may_touch("))
    name="may_touch"
    diagnostic=["error: "+chr(96)+"policy-"+name+chr(96)+" has goals that its tactic doesn't prove",
               f"  --> src/policy.rt:{line}:1","  |",f"{line} | {declaration}","  | ^",
               "    note: synthetic declared proof goal","found 1 error"]
    def action(owner):
        return f"ERROR: /synthetic/BUILD.bazel:1:1: Checking the theorem of {owner} failed: (Exit 1): rattle failed: error executing RattleTheorem command (from _library rule target {owner}) synthetic"
    rows=[action(FLOW_REQUIRED),*diagnostic,FLOW_END]
    require_rejection(SimpleNamespace(returncode=1,stdout="\n".join(rows)),name,source)
    double=rows[:-1]+[action("//:legacy_auth_fixture.tests"),*diagnostic,FLOW_END]
    require_rejection(SimpleNamespace(returncode=1,stdout="\n".join(double)),name,source)
    bad=[rows[:-1],["[1 / 9] error: unrelated",*rows],rows[:-1]+["found 2 errors",FLOW_END],
         rows[:-1]+[FLOW_END,"unexpected"],[action("//:wrong"),*diagnostic,FLOW_END],
         [rows[0],diagnostic[0],f"  --> src/policy.rt:{line+1}:1",*diagnostic[2:],FLOW_END],
         [rows[0],*diagnostic[:-1],"found 2 errors",FLOW_END],
         rows[:-1]+[rows[0],*diagnostic,FLOW_END],
         [rows[0],*diagnostic[:-1],"    fatal: unrelated",diagnostic[-1],FLOW_END],
         [rows[0],*diagnostic[:-1],"[3 / 9] found 2 errors",diagnostic[-1],FLOW_END],
         [rows[0],diagnostic[0],f"  --> src/policy.rt:{line}:2",*diagnostic[2:],FLOW_END],
         [rows[0],*diagnostic[:4],"  |  ^",*diagnostic[5:],FLOW_END],
         [rows[0],*diagnostic[:4],"  | ^^",*diagnostic[5:],FLOW_END],
         ["INFO: Build completed successfully, 1 total action",*rows],
         [rows[0],*diagnostic[:-1],"INFO: Build completed successfully, 1 total action",diagnostic[-1],FLOW_END],
         [*rows,"INFO: Build completed successfully, 1 total action"]]
    for value in bad:
        try:require_rejection(SimpleNamespace(returncode=1,stdout="\n".join(value)),name,source)
        except AssertionError:continue
        raise AssertionError("corrupt fixture theorem log accepted")
    require_success(SimpleNamespace(returncode=0,stdout="INFO: Build completed successfully, 1 total action\n"),"synthetic positive")
    good="INFO: Build completed successfully, 1 total action"
    for code,output in ((0,good+"\n"+good),(0,""),(1,good),
                        (0,good+"\nINFO: Found 1 target."),
                        (0,"[1 / 9] error: unrelated\n"+good)):
        try:require_success(SimpleNamespace(returncode=code,stdout=output),"synthetic corruption")
        except SystemExit:continue
        raise AssertionError("corrupt positive fixture theorem log accepted")
    if len(bad)!=16:raise AssertionError("wrong exact negative log fixture count")
    print("Fixture theorem log controls: three positive patterns, sixteen negative-log corruptions and five positive-log corruptions",flush=True)
    diagnostics=diagnostic_controls()
    print("Positive theorem log diagnostics: "+str(diagnostics)+" exact privacy/shape controls passed",flush=True)


def check(work, name, theorem=None):
    run = subprocess.run(["bazel", "build", *OPTIONS, "//:legacy_auth_fixture.crate"],
                         cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, timeout=1200)
    if theorem is None:
        require_success(run,name)
        print(name + ": check passed", flush=True)
        return
    owners=require_rejection(run,theorem,(work/"src/policy.rt").read_text(encoding="utf-8"))
    print(name + ": exact fixture theorem rejected by "+str(len(owners))+" owner(s)", flush=True)

def main():
    with tempfile.TemporaryDirectory() as temp:
        # Reproduce the exact fixture-relative first-party override in the
        # disposable mutation root. Include only the reviewed tracked codec
        # inputs: do not copy ignored Bazel symlinks, caches or secret files.
        base = Path(temp)
        work = base / "fixtures" / "legacy-auth-ci"
        work.mkdir(parents=True)
        codec = ROOT.parent.parent / "packages" / "atuin-auth-codec"
        peer = base / "packages" / "atuin-auth-codec"
        peer.mkdir(parents=True)
        for f in (".bazelversion", "MODULE.bazel", "BUILD.bazel"):
            require_regular = codec / f
            if not require_regular.is_file() or require_regular.is_symlink():
                raise SystemExit("codec source prerequisite refused")
            shutil.copyfile(require_regular, peer / f)
        for folder in ("src", "proofs", "tests"):
            source = codec / folder
            if source.is_symlink() or any(p.is_symlink() for p in source.rglob("*")):
                raise SystemExit("codec source alias refused")
            shutil.copytree(source, peer / folder)
        for f in (".bazelversion", ".bazelrc", "MODULE.bazel", "BUILD.bazel"):
            shutil.copyfile(ROOT / f, work / f)
        for d in ("src", "proofs"):
            shutil.copytree(ROOT / d, work / d)
        path = work / "src/policy.rt"
        original = path.read_text(encoding="utf-8")
        raw_controls(original)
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
