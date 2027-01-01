"""Isolate and reject exact theorem defects in the disposable fixture only."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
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
# Bazel can print up to two empty INFO lines after the footer of a passing
# build. It prints none after the footer of a failing build.
FLOW_EMPTY_INFO = "INFO: "
FLOW_EMPTY_INFO_LIMIT = 2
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


# The private proof-only workspace can instantiate the optional pinned
# OpenSSL source repository for the first time in isolated mode. The 19-line
# checksum/GPG transcript can also contain one agent notice immediately
# after the first key import (isolated run 53210741756). This is a narrow positive envelope
# exception, not an ordinary/negative log rule and not signature validation
# based on display text. A cached repository may emit no such block.
OPENSSL_SOURCE_REPO="fang_openssl_backend++verified_openssl_source+fang_pinned_openssl_source"
OPENSSL_SHA="809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03"
OPENSSL_PRIMARY="B146647E45A7B33947AB226B2A2C87D161692D40"
OPENSSL_SUBKEY="C46ED3F2CBEFDA1FDAADA44264ED7B1DCCE71CB2"
OPENSSL_SIGNER="OpenSSL <openssl@openssl.org>"
# The exact immutable OpenSSL 3.5.10 detached signature contains a binary
# Sequoia salt notation. Two independent original hosted provenance artifacts
# contain these exact adjacent records, including GnuPG's percent escapes:
# runs 51411002771 / 51432139088, artifacts 17694759428 / 17705540824.
# It is not a new general binary or unknown-status allowance.
OPENSSL_NOTATION_NAME=b"[GNUPG:] NOTATION_NAME salt@notations.sequoia-pgp.org"
OPENSSL_NOTATION_DATA=(b"[GNUPG:] NOTATION_DATA !\xc5%09\xe3\xf8@0\xf1O%0D5\xec*8G"
                      b"\x92\xf6\x94\x88%20\xd2%00*\x8fjt\xce%03\xea\xae\xcbe")
OPENSSL_NOTATION_PAIR=OPENSSL_NOTATION_NAME+b"\n"+OPENSSL_NOTATION_DATA+b"\n"
OPENSSL_STATUS_SHA="f55515e231446334f7f624a25c977cafceb927ed3505fd97c22384afb469295e"
OPENSSL_BAD_STATUS=frozenset((
    "BADSIG","ERRSIG","EXPSIG","EXPKEYSIG","REVKEYSIG","NO_PUBKEY","KEYEXPIRED","SIGEXPIRED",
    "NODATA","BADARMOR","FAILURE","ERROR","UNEXPECTED",
))
OPENSSL_RECEIPT_FILES=frozenset(("source.tar.gz","published.sha256","provenance.txt","pgp-status.txt","BUILD.bazel"))
OPENSSL_SOURCE_REFUSALS=frozenset(("info-exit","info-stdout","info-stderr","output-base","transcript-root",
    "provider-source","repository-root","repository-cleanup","file-shape","file-changed","archive-sha",
    "published-sha","provenance","signature-status","generated-build","provenance-operation"))


class SourceTranscriptRefused(Exception):
    pass


def source_require(condition,kind):
    if not condition:raise SourceTranscriptRefused(kind)


def openssl_transcript(keyring):
    return (
        "source.tar.gz: OK",
        "gpg: keybox '"+str(keyring/"pubring.kbx")+"' created",
        "gpg: key 2A2C87D161692D40: 1 signature not checked due to a missing key",
        "gpg: "+str(keyring/"trustdb.gpg")+": trustdb created",
        'gpg: key 2A2C87D161692D40: public key "OpenSSL <openssl@openssl.org>" imported',
        "gpg: key 216094DFD0CB81EF: 2 signatures not checked due to missing keys",
        'gpg: key 216094DFD0CB81EF: public key "OpenSSL <openssl@openssl.org>" imported',
        "gpg: key D894E2CE8B3D79F5: 13 signatures not checked due to missing keys",
        'gpg: key D894E2CE8B3D79F5: public key "OpenSSL OMC <openssl-omc@openssl.org>" imported',
        "gpg: Total number processed: 3",
        "gpg:               imported: 3",
        "gpg: no ultimately trusted keys found",
        "gpg: Signature made Tue Dec  1 14:25:36 2026 UTC",
        "gpg:                using RSA key "+OPENSSL_SUBKEY,
        'gpg: Good signature from "OpenSSL <openssl@openssl.org>" [unknown]',
        "gpg: WARNING: This key is not certified with a trusted signature!",
        "gpg:          There is no indication that the signature belongs to the owner.",
        "Primary key fingerprint: B146 647E 45A7 B339 47AB  226B 2A2C 87D1 6169 2D40",
        "     Subkey fingerprint: C46E D3F2 CBEF DA1F DAAD  A442 64ED 7B1D CCE7 1CB2",
    )


NO_AGENT_NOTICE="gpg: no gpg-agent running in this session"


def candidate_openssl_source_block(rejected,name,mode):
    if name!="clean" or mode!="isolated" or len(rejected) not in (19,20):
        return None
    start=rejected[0][0]
    if [index for index,_ in rejected]!=list(range(start,start+len(rejected))):
        return None
    lines=[line for _,line in rejected]
    # Fang eb3c0179 uses mktemp -d /tmp/fang-verify.XXXXXXXXXX. Both
    # GnuPG lines must name the same private directory. Neither identifies
    # the configured repository, which we resolve from this workspace below.
    match=re.fullmatch(r"gpg: keybox '(/tmp/fang-verify\.[A-Za-z0-9]{10})/pubring\.kbx' created",lines[1])
    if not match:
        return None
    keyring=Path(match[1])
    expected=openssl_transcript(keyring)
    if len(lines)==20:
        expected=expected[:5]+(NO_AGENT_NOTICE,)+expected[5:]
    if tuple(lines)!=expected:
        return None
    return keyring


def source_file(root,name,limit,digest_only=False):
    source_require(name in OPENSSL_RECEIPT_FILES and root.resolve(strict=True)==root,"file-shape")
    path=root/name
    try:before=path.lstat()
    except OSError:raise SourceTranscriptRefused("file-shape") from None
    stamp=lambda meta:(meta.st_dev,meta.st_ino,meta.st_mode,meta.st_size,meta.st_mtime_ns,meta.st_ctime_ns)
    source_require(stat.S_ISREG(before.st_mode) and not path.is_symlink() and 0<before.st_size<=limit,"file-shape")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        source_require(stamp(os.fstat(stream.fileno()))==stamp(before),"file-changed")
        count=0;sha=hashlib.sha256();parts=[]
        while True:
            data=stream.read(1024*1024)
            if not data:break
            count+=len(data)
            source_require(count<=limit,"file-shape")
            if digest_only:sha.update(data)
            else:parts.append(data)
        source_require(count==before.st_size and stamp(os.fstat(stream.fileno()))==stamp(before)
                       and stamp(path.lstat())==stamp(before),"file-changed")
    return sha.hexdigest() if digest_only else b"".join(parts)


def verify_signature_status(raw):
    # GnuPG percent-escapes ASCII control bytes in the known notation but
    # retains its high bytes. Validate that one exact pair as raw bytes,
    # only between the actual GOODSIG and VALIDSIG rows, before decoding
    # the remaining unchanged status grammar. Never log the notation.
    source_require(raw.endswith(b"\n"),"signature-status")
    rows=raw[:-1].split(b"\n")
    source_require(rows.count(OPENSSL_NOTATION_NAME)==rows.count(OPENSSL_NOTATION_DATA)==1
                   and sum(row.startswith(b"[GNUPG:] NOTATION_") for row in rows)==2,
                   "signature-status")
    index=rows.index(OPENSSL_NOTATION_NAME)
    source_require(0<index and index+2<len(rows) and rows[index+1]==OPENSSL_NOTATION_DATA
                   and rows[index-1].startswith(b"[GNUPG:] GOODSIG ")
                   and rows[index+2].startswith(b"[GNUPG:] VALIDSIG "),"signature-status")
    raw=b"\n".join(rows[:index]+rows[index+2:])+b"\n"
    try:
        text=raw.decode("ascii")
    except UnicodeError:
        raise SourceTranscriptRefused("signature-status") from None
    lines=text.splitlines()
    source_require(bool(lines) and text.endswith("\n")
                   and all(re.fullmatch(r"\[GNUPG:\] [A-Z_]+(?: [ -~]*)?",line) for line in lines),"signature-status")
    records=[line.split() for line in lines]
    source_require(not any(row[1] in OPENSSL_BAD_STATUS for row in records)
                   and sum(row[1]=="NEWSIG" for row in records)<=1,"signature-status")
    good=[row for row in records if row[1]=="GOODSIG"]
    valid=[row for row in records if row[1]=="VALIDSIG"]
    source_require(len(good)==1 and len(good[0])>=4
                   and good[0][2] in (OPENSSL_SUBKEY,OPENSSL_SUBKEY[-16:])
                   and " ".join(good[0][3:])==OPENSSL_SIGNER,"signature-status")
    source_require(len(valid)==1 and len(valid[0])==12 and valid[0][2]==OPENSSL_SUBKEY
                   and valid[0][3]=="2026-12-01" and valid[0][-1]==OPENSSL_PRIMARY
                   and valid[0][4] in ("1796135136","20261201T142536")
                   and re.fullmatch(r"(?:[0-9]{1,20}|[0-9]{8}T[0-9]{6})",valid[0][5])
                   and all(re.fullmatch(r"[0-9]{1,20}",item) for item in valid[0][6:10])
                   and valid[0][8] in ("1","3") and re.fullmatch(r"[0-9A-Fa-f]{2}",valid[0][10]),
                   "signature-status")


def verify_source_metadata(archive_sha,published,provenance,status,build):
    source_require(archive_sha==OPENSSL_SHA,"archive-sha")
    source_require(bool(published.split()) and published.split()[0]==OPENSSL_SHA.encode("ascii"),"published-sha")
    source_require(provenance==("sha256="+OPENSSL_SHA+"\nprimary_fingerprint="+OPENSSL_PRIMARY+"\n").encode("ascii"),
                   "provenance")
    source_require(build==b'exports_files(["source.tar.gz", "provenance.txt", "pgp-status.txt"])\n',"generated-build")
    verify_signature_status(status)


def verify_mutation_openssl_source(work,keyring):
    # The producer's configured source face must be the exact same pinned
    # package bytes already independently validated by the outer source gate.
    # Query the real mutation-work output base, not an untrusted log path.
    command=["bazel","info",*[option for option in OPTIONS if option!="--keep_going"],"output_base"]
    result=subprocess.run(command,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=60)
    source_require(result.returncode==0,"info-exit")
    source_require(re.fullmatch(r"/[A-Za-z0-9._+/-]+\n",result.stdout) is not None
                   and all(part not in ("",".","..") for part in result.stdout.rstrip("\n")[1:].split("/")),"info-stdout")
    source_require(all(flow_ordinary(line) for line in result.stderr.splitlines()),"info-stderr")
    output=Path(result.stdout.rstrip("\n"))
    source_require(output.is_dir() and output.resolve(strict=True)==output and re.fullmatch(r"[0-9a-f]{32}",output.name),
                   "output-base")
    external=output/"external"
    source_require(external.is_dir() and not external.is_symlink(),"output-base")
    configured=external/OPENSSL_SOURCE_REPO
    source_require(re.fullmatch(r"/tmp/fang-verify\.[A-Za-z0-9]{10}",str(keyring)) is not None,
                   "transcript-root")

    # Load the existing exact source checker without writing import caches
    # into the checkout. Its manifest, canonical strip-prefix aliases and
    # all 40 provider package files (including repository rule, pin, verify
    # script, and BUILD selection) are rechecked in this mutation workspace.
    source_path=ROOT/"check-source-faces.py"
    source_require(source_path.is_file() and not source_path.is_symlink(),"provider-source")
    spec=importlib.util.spec_from_file_location("legacy_auth_exact_source_gate",source_path)
    source_require(spec is not None and spec.loader is not None,"provider-source")
    gate=importlib.util.module_from_spec(spec)
    old_cache=sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode=True
        spec.loader.exec_module(gate)
    finally:
        sys.dont_write_bytecode=old_cache
    pins,_=gate.load_pins()
    entries=gate.manifest(pins["provider"]["files"],186)
    prefix="packages/fang-openssl-backend/"
    rows={path[len(prefix):]:value for path,value in entries.items() if path.startswith(prefix)}
    source_require(len(rows)==40,"provider-source")
    try:
        source_require(gate.strip_prefix(external/"fang_openssl_backend+","fang-openssl-backend",rows)==40,"provider-source")
    except gate.Refused:
        raise SourceTranscriptRefused("provider-source") from None
    root=configured.resolve(strict=True)
    source_require(root.is_dir() and configured.samefile(root),"repository-root")
    # The producer's EXIT trap removes the temporary keyring. The repository
    # rule also removes the former in-repository directory.
    for path in (keyring,root/"auth-keyring"):
        source_require(not path.exists() and not path.is_symlink(),"repository-cleanup")
    verify_source_metadata(source_file(root,"source.tar.gz",256*1024*1024,True),
        source_file(root,"published.sha256",4096),source_file(root,"provenance.txt",4096),
        source_file(root,"pgp-status.txt",16384),source_file(root,"BUILD.bazel",4096))


# Diagnose only an already-refused success footer. This never contributes
# acceptance, never logs raw rows, and names only bounded static families.
def positive_footer_refusal(name,lines,terminals):
    stage=name if name in POSITIVE_STAGES else "other"
    exact="0" if not terminals else ("1" if len(terminals)==1 else "2+")
    prefix_count=0
    for line in lines:
        if line.startswith("INFO: Build completed successfully") and not FLOW_SUCCESS.fullmatch(line):
            prefix_count=min(prefix_count+1,DIAGNOSTIC_LIMIT+1)
    def bounded(value):
        return str(value) if value<=DIAGNOSTIC_LIMIT else str(DIAGNOSTIC_LIMIT)+"+"
    if terminals:
        tail=lines[terminals[-1]+1:]
        mode="after-last-exact"
    else:
        # With no exact footer, a fixed-size suffix can classify a possible
        # formatter difference, but is never interpreted as acceptance.
        tail=lines[-8:]
        mode="last-eight"
    shapes={}
    count=0
    for line in tail:
        if not line.strip():continue
        count=min(count+1,DIAGNOSTIC_LIMIT+1)
        if count>DIAGNOSTIC_LIMIT:continue
        if line=="INFO: ":family="info-empty-exact"
        elif line=="INFO:":family="info-empty-no-space"
        elif line.startswith("INFO:") and not line[len("INFO:"):].strip():family="info-empty-other"
        elif FLOW_SUCCESS.fullmatch(line):family="exact-success-footer"
        elif line.startswith("INFO: Build completed successfully"):family="success-prefix-noncanonical"
        else:family=refused_shape(line)
        shapes[family]=shapes.get(family,0)+1
    summary=",".join(family+":"+str(shapes[family]) for family in sorted(shapes)) or "none"
    return ("FANG_AUTH_PROOF_POSITIVE_FOOTER_REFUSED stage="+stage+" exact_footers="+exact
            +" malformed_success_prefix="+bounded(prefix_count)+" tail_mode="+mode
            +" nonblank="+bounded(count)+" shapes="+summary)


def footer_diagnostic_controls():
    from types import SimpleNamespace
    marker="PRIVATE_SYNTHETIC_FOOTER_CANARY_NEVERSHARE"
    footer="INFO: Build completed successfully, 1 total action"
    accepted=("\n\n","\nINFO: \n","\nINFO: \nINFO: \n")
    for ending in accepted:
        require_success(SimpleNamespace(returncode=0,stdout=footer+ending),"equivalent")
    cases=(
        (footer+"\nINFO: \nINFO: \nINFO: \n","1","0","after-last-exact","3","info-empty-exact:3"),
        (footer+"\nINFO: \nINFO: Found 1 target.\n","1","0","after-last-exact","2","info-empty-exact:1,info-found:1"),
        (footer+"\nINFO: \nERROR: "+marker+"\n","1","0","after-last-exact","2","error:1,info-empty-exact:1"),
        (footer+"\nINFO:\n","1","0","after-last-exact","1","info-empty-no-space:1"),
        (footer+"\nINFO:  \n","1","0","after-last-exact","1","info-empty-other:1"),
        (footer+"\n"+footer+"\n","2+","0","after-last-exact","0","none"),
        (footer+" \n","0","1","last-eight","1","success-prefix-noncanonical:1"),
        ("opaque:"+marker+"\n","0","0","last-eight","1","unknown:1"),
        (footer+"\n[1 / 1] no actions running\n","1","0","after-last-exact","1","progress-other:1"),
        (footer+"\nERROR: "+marker+"\n","1","0","after-last-exact","1","error:1"),
        (footer+"\n\x1b[31m"+marker+"\n","1","0","after-last-exact","1","control-byte:1"),
        (footer+"\n"+marker*300+"\n","1","0","after-last-exact","1","oversize:1"),
    )
    for output,exact,malformed,mode,count,shapes in cases:
        expected=("FANG_AUTH_PROOF_POSITIVE_FOOTER_REFUSED stage=equivalent exact_footers="+exact
                  +" malformed_success_prefix="+malformed+" tail_mode="+mode
                  +" nonblank="+count+" shapes="+shapes)
        try:require_success(SimpleNamespace(returncode=0,stdout=output),"equivalent")
        except SystemExit as failure:
            if str(failure)!=expected or marker in str(failure):
                raise AssertionError("positive footer diagnostic privacy/shape control refused") from None
        else:raise AssertionError("corrupt positive footer accepted")
    # Explicit bound and unknown-stage redaction without logging a hash or row.
    large=footer+"\n"+("opaque:"+marker+"\n")*(DIAGNOSTIC_LIMIT+33)
    try:require_success(SimpleNamespace(returncode=0,stdout=large),marker)
    except SystemExit as failure:
        expected=("FANG_AUTH_PROOF_POSITIVE_FOOTER_REFUSED stage=other exact_footers=1"
                  +" malformed_success_prefix=0 tail_mode=after-last-exact nonblank=256+ shapes=unknown:256")
        if str(failure)!=expected or marker in str(failure):
            raise AssertionError("positive footer diagnostic bound control refused") from None
    else:raise AssertionError("oversized positive footer suffix accepted")
    return len(accepted),len(cases)+1


def require_success(run, name, work=None):
    if run.returncode != 0:
        raise SystemExit("positive fixture theorem failed: "+name)
    lines=run.stdout.splitlines()
    terminals=[i for i,line in enumerate(lines) if FLOW_SUCCESS.fullmatch(line)]
    tail=[rest for rest in lines[terminals[0]+1:] if rest.strip()] if len(terminals)==1 else []
    if (len(terminals)!=1 or len(tail)>FLOW_EMPTY_INFO_LIMIT
            or any(rest!=FLOW_EMPTY_INFO for rest in tail)):
        raise SystemExit(positive_footer_refusal(name,lines,terminals))
    rejected=[(i,line) for i,line in enumerate(lines) if i!=terminals[0] and not flow_ordinary(line)]
    if rejected:
        transcript=candidate_openssl_source_block(rejected,name,os.environ["MODE"])
        if transcript is not None and work is not None:
            try:verify_mutation_openssl_source(work,transcript)
            except SourceTranscriptRefused as failure:
                kind=str(failure)
                if kind not in OPENSSL_SOURCE_REFUSALS:kind="provenance-operation"
                raise SystemExit("FANG_AUTH_PINNED_SOURCE_TRANSCRIPT_REFUSED kind="+kind) from None
            except Exception:
                raise SystemExit("FANG_AUTH_PINNED_SOURCE_TRANSCRIPT_REFUSED kind=provenance-operation") from None
            print("Exact isolated pinned OpenSSL source authentication transcript and repository evidence verified",flush=True)
            return
        raise SystemExit(positive_refusal(name,[line for _,line in rejected]))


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


def source_transcript_controls(negative_rows,theorem,source):
    from types import SimpleNamespace
    keyring=Path("/tmp/fang-verify.a1234B5678")
    block=list(openssl_transcript(keyring))
    good=list(enumerate(block,5))
    if candidate_openssl_source_block(good,"clean","isolated")!=keyring or any(flow_ordinary(line) for line in block):
        raise AssertionError("exact isolated source transcript control refused")
    def with_notice(at,notice=NO_AGENT_NOTICE):
        return list(enumerate(block[:at]+[notice]+block[at:],5))
    hosted=with_notice(5)
    if candidate_openssl_source_block(hosted,"clean","isolated")!=keyring or flow_ordinary(NO_AGENT_NOTICE):
        raise AssertionError("isolated source agent notice control differs")
    def replace(position,replacement):
        changed=list(good);changed[position]=(changed[position][0],replacement);return changed
    swapped=list(good)
    swapped[4]=(swapped[4][0],good[5][1])
    swapped[5]=(swapped[5][0],good[4][1])
    gap=list(good);gap[8]=(gap[8][0]+1,gap[8][1])
    variants=(
        (with_notice(6),"clean","isolated"),(with_notice(5,NO_AGENT_NOTICE+" "),"clean","isolated"),
        (hosted,"clean","system"),(hosted,"restored","isolated"),
        (list(enumerate(block[:5]+[NO_AGENT_NOTICE]*2+block[5:],5)),"clean","isolated"),
        (good[:-1],"clean","isolated"),(good+[(24,block[-1])],"clean","isolated"),
        (good+[(index+19,line) for index,line in good],"clean","isolated"),
        (swapped,"clean","isolated"),(gap,"clean","isolated"),
        (replace(0,"source.tar.gz: FAILED"),"clean","isolated"),
        (replace(13,"gpg:                using RSA key "+("0"*40)),"clean","isolated"),
        (replace(17,"Primary key fingerprint: "+("0"*40)),"clean","isolated"),
        (replace(18,"     Subkey fingerprint: "+("0"*40)),"clean","isolated"),
        (replace(3,block[3].replace("a1234B5678","b1234B5678")),"clean","isolated"),
        (replace(1,block[1].replace("/tmp/","/tmp/../tmp/")),"clean","isolated"),
        (replace(1,block[1].replace("fang-verify.","foreign.")),"clean","isolated"),
        (replace(1,block[1].replace("a1234B5678","a1234B56789")),"clean","isolated"),
        (replace(9,block[9]+" PRIVATE_SYNTHETIC_CANARY_NEVERSHARE"),"clean","isolated"),
        (good,"equivalent","isolated"),(good,"restored","isolated"),(good,"clean","system"),
    )
    for rejected,stage,mode in variants:
        if candidate_openssl_source_block(rejected,stage,mode) is not None:
            raise AssertionError("corrupt isolated source transcript accepted")
    # The positive parser cannot accept a synthetic transcript without actual
    # mutation-work repository evidence. The negative parser cannot admit
    # this positive-only block, even with exact display text.
    try:
        require_success(SimpleNamespace(returncode=0,stdout="\n".join(
            block+["INFO: Build completed successfully, 1 total action"])),"clean")
    except SystemExit as failure:
        if not str(failure).startswith("FANG_AUTH_PROOF_POSITIVE_REFUSED stage=clean rejected=19 "):
            raise AssertionError("synthetic source transcript refusal category differs") from None
    else:
        raise AssertionError("source transcript accepted without configured producer evidence")
    try:
        require_rejection(SimpleNamespace(returncode=1,stdout="\n".join(block+negative_rows)),theorem,source)
    except AssertionError:pass
    else:raise AssertionError("isolated source transcript admitted by negative proof parser")
    return len(variants)+2


def source_metadata_controls():
    valid=("[GNUPG:] VALIDSIG "+OPENSSL_SUBKEY+
           " 2026-12-01 1796135136 0 4 0 1 10 00 "+OPENSSL_PRIMARY+"\n")
    considered=("[GNUPG:] KEY_CONSIDERED "+OPENSSL_PRIMARY+" 0\n").encode("ascii")
    # Byte-for-byte original pinned-signature status, not a stand-in ASCII
    # fixture. Both historical exact verifier artifacts have this SHA-256.
    good=(b"[GNUPG:] NEWSIG\n"+considered+
          b"[GNUPG:] SIG_ID 9U5Kdx9X9BocHiYQyl2bz0LXkTo 2026-12-01 1796135136\n"+
          ("[GNUPG:] GOODSIG "+OPENSSL_SUBKEY[-16:]+" "+OPENSSL_SIGNER+"\n").encode("ascii")+
          OPENSSL_NOTATION_PAIR+valid.encode("ascii")+considered+b"[GNUPG:] TRUST_UNDEFINED 0 pgp\n")
    source_require(len(good)==567 and hashlib.sha256(good).hexdigest()==OPENSSL_STATUS_SHA,
                   "signature-status")
    published=(OPENSSL_SHA+"  openssl-3.5.10.tar.gz\n").encode("ascii")
    provenance=("sha256="+OPENSSL_SHA+"\nprimary_fingerprint="+OPENSSL_PRIMARY+"\n").encode("ascii")
    build=b'exports_files(["source.tar.gz", "provenance.txt", "pgp-status.txt"])\n'
    fixture=(OPENSSL_SHA,published,provenance,good,build)
    verify_source_metadata(*fixture)
    verify_signature_status(good.replace(("GOODSIG "+OPENSSL_SUBKEY[-16:]).encode("ascii"),
                                         ("GOODSIG "+OPENSSL_SUBKEY).encode("ascii")))
    verify_signature_status(good.replace(b" 1796135136 ",b" 20261201T142536 "))
    def replace(index,value):
        updated=list(fixture);updated[index]=value;return tuple(updated)
    variants=[
        (replace(0,"0"*64),"archive-sha"),(replace(1,b"0"*64+b"  source.tar.gz\n"),"published-sha"),
        (replace(2,provenance.replace(OPENSSL_PRIMARY.encode("ascii"),b"0"*40)),"provenance"),
        (replace(4,b"exports_files([])\n"),"generated-build"),
        (replace(3,good+valid.encode("ascii")),"signature-status"),
        (replace(3,good.replace(("VALIDSIG "+OPENSSL_SUBKEY).encode("ascii"),b"VALIDSIG "+b"0"*40)),"signature-status"),
        (replace(3,good.replace(OPENSSL_PRIMARY.encode("ascii"),b"0"*40)),"signature-status"),
        (replace(3,good.replace(OPENSSL_SIGNER.encode("ascii"),b"Foreign signer")),"signature-status"),
        (replace(3,good.replace(b" 2026-12-01 ",b" 2026-12-02 ")),"signature-status"),
        (replace(3,good.replace(b" 1796135136 ",b" 1796135137 ")),"signature-status"),
        (replace(3,good.replace(b"[GNUPG:] NEWSIG\n",b"unattributed output\n")),"signature-status"),
        (replace(3,good.replace(b"[GNUPG:] NEWSIG\n",b"[GNUPG:] NEWSIG\n[GNUPG:] NEWSIG\n")),"signature-status"),
        # Only the complete, exact, single adjacent binary notation is exempt
        # from ASCII decoding. Keep missing, repeated, misordered, wrong
        # content, wrong location and unrelated-byte failures separate.
        (replace(3,good.replace(OPENSSL_NOTATION_PAIR,b"")),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_NAME+b"\n",b"")),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_DATA+b"\n",b"")),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_PAIR,OPENSSL_NOTATION_PAIR*2)),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_NAME+b"\n",(OPENSSL_NOTATION_NAME+b"\n")*2)),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_DATA+b"\n",(OPENSSL_NOTATION_DATA+b"\n")*2)),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_PAIR,OPENSSL_NOTATION_DATA+b"\n"+OPENSSL_NOTATION_NAME+b"\n")),"signature-status"),
        (replace(3,OPENSSL_NOTATION_PAIR+good.replace(OPENSSL_NOTATION_PAIR,b"")),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_PAIR,b"")+OPENSSL_NOTATION_PAIR),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_NAME,b"[GNUPG:] NOTATION_NAME foreign@example.invalid")),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_DATA,OPENSSL_NOTATION_DATA.replace(b"\xc5",b"\xc4",1))),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_PAIR,OPENSSL_NOTATION_PAIR+b"[GNUPG:] NOTATION_DATA extra\n")),"signature-status"),
        (replace(3,good.replace(b"TRUST_UNDEFINED 0 pgp",b"TRUST_UNDEFINED 0 pgp\x80")),"signature-status"),
        (replace(3,good.replace(OPENSSL_NOTATION_DATA,OPENSSL_NOTATION_DATA.replace(b"%09",b"%08",1))),"signature-status"),
    ]
    for bad in sorted(OPENSSL_BAD_STATUS):
        variants.append((replace(3,good+("[GNUPG:] "+bad+" synthetic\n").encode("ascii")),"signature-status"))
    for data,want in variants:
        try:verify_source_metadata(*data)
        except SourceTranscriptRefused as failure:
            if str(failure)!=want:raise AssertionError("wrong source metadata control refusal") from None
            continue
        raise AssertionError("corrupt pinned source metadata accepted")
    return len(variants)


def source_file_controls():
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory).resolve()
        value=b"synthetic-pinned-bytes"
        path=root/"source.tar.gz"
        path.write_bytes(value)
        if source_file(root,path.name,128,True)!=hashlib.sha256(value).hexdigest() or source_file(root,path.name,128)!=value:
            raise AssertionError("regular source file control refused")
        def missing():path.unlink()
        def symlink():path.unlink();(root/"other").write_bytes(value);path.symlink_to(root/"other")
        def empty():path.write_bytes(b"")
        def oversized():path.write_bytes(b"x"*129)
        def directory():path.unlink();path.mkdir()
        bad=(missing,symlink,empty,oversized,directory)
        for corrupt in bad:
            if path.is_symlink() or path.is_file():path.unlink()
            elif path.is_dir():path.rmdir()
            path.write_bytes(value)
            corrupt()
            try:source_file(root,path.name,128,True)
            except (SourceTranscriptRefused,OSError):continue
            raise AssertionError("corrupt pinned repository file accepted")
        return len(bad)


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
    endings,footers=footer_diagnostic_controls()
    print("Positive theorem footer diagnostics: "+str(endings)+" accepted endings and "+str(footers)
          +" exact privacy/shape controls passed",flush=True)
    transcript=source_transcript_controls(rows,name,source)
    metadata=source_metadata_controls()
    file_controls=source_file_controls()
    print("Pinned OpenSSL source transcript controls: "+str(transcript)+" transcript/context, "
          +str(metadata)+" metadata and "+str(file_controls)+" regular-file corruptions rejected",flush=True)


def check(work, name, theorem=None):
    run = subprocess.run(["bazel", "build", *OPTIONS, "//:legacy_auth_fixture.crate"],
                         cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, timeout=1200)
    if theorem is None:
        require_success(run,name,work)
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
