"""Hosted exact semantic rejection controls; never accept an unrelated failed build."""
import os
import re
import subprocess
from pathlib import Path

source=Path("src/policy.rt")
original=source.read_bytes()
library="atuin_postgres_records"
command=["bazel","build","--color=no","--curses=no","--sandbox_default_allow_network=false",
         "--override_module=rattle="+os.environ["RATTLE_WORKSPACE"],"//:"+library]

cases = [
    ("page_count", b"{ count <= 64 }", b"{ count < 64 }"),
    ("page_count", b"{ count <= 64 }", b"{ count <= 65 }"),
    ("series_count", b"{ count <= 128 }", b"{ count < 128 }"),
    ("series_count", b"{ count <= 128 }", b"{ count <= 129 }"),
    ("write_count", b"{ batch <= 128 }", b"{ batch < 128 }"),
    ("write_count", b"{ batch <= 128 }", b"{ batch <= 129 }"),
    ("delete_count_len", b"{ 1 <= size && size <= 20 }", b"{ 0 <= size && size <= 20 }"),
    ("delete_count_len", b"{ 1 <= size && size <= 20 }", b"{ 1 <= size && size < 20 }"),
    ("delete_count_len", b"{ 1 <= size && size <= 20 }", b"{ 1 <= size && size <= 21 }"),
    ("delete_count_prefix", b"{ if leading_zero { size <= 1 } else { true } }", b"{ if leading_zero { size <= 2 } else { true } }"),
    ("delete_count_prefix", b"{ if leading_zero { size <= 1 } else { true } }", b"{ if leading_zero { size <= 1 } else { false } }"),
    ("delete_count_digit", b"{ b'0' <= byte && byte <= b'9' }", b"{ b'/' <= byte && byte <= b'9' }"),
    ("delete_count_digit", b"{ b'0' <= byte && byte <= b'9' }", b"{ b'0' <= byte && byte < b'9' }"),
    ("profile_records", b"{ (1 <= maximum && maximum <= 100) && requested <= maximum }", b"{ (0 <= maximum && maximum <= 100) && requested <= maximum }"),
    ("profile_records", b"{ (1 <= maximum && maximum <= 100) && requested <= maximum }", b"{ (1 <= maximum && maximum <= 101) && requested <= maximum }"),
    ("profile_records", b"{ (1 <= maximum && maximum <= 100) && requested <= maximum }", b"{ (1 <= maximum && maximum <= 100) && requested < maximum }"),
    ("profile_rows", b"{ (actual <= requested && actual == witnessed) && actual <= 100 }", b"{ (actual <= requested && actual <= witnessed) && actual <= 100 }"),
    ("profile_rows", b"{ (actual <= requested && actual == witnessed) && actual <= 100 }", b"{ (actual < requested && actual == witnessed) && actual <= 100 }"),
    ("profile_rows", b"{ (actual <= requested && actual == witnessed) && actual <= 100 }", b"{ (actual <= requested && actual == witnessed) && actual <= 101 }"),
    ("raw_fits", b"if used > limit { return false; }", b"if used >= limit { return false; }"),
    ("raw_fits", b"offered <= limit - used", b"offered < limit - used"),
    ("raw_fits", b"offered <= limit - used", b"offered <= limit - used || offered > limit"),
    ("scoped_timeout_millis", b"{ 1 <= millis && millis <= 60000 }", b"{ 0 <= millis && millis <= 60000 }"),
    ("scoped_timeout_millis", b"{ 1 <= millis && millis <= 60000 }", b"{ 1 < millis && millis <= 60000 }"),
    ("scoped_timeout_millis", b"{ 1 <= millis && millis <= 60000 }", b"{ 1 <= millis && millis < 60000 }"),
    ("scoped_timeout_millis", b"{ 1 <= millis && millis <= 60000 }", b"{ 1 <= millis && millis <= 60001 }"),
    ("write_partition", b"count <= 128 && (inserted as u128 + duplicates as u128) == count as u128", b"count <= 129 && (inserted as u128 + duplicates as u128) == count as u128"),
    ("write_partition", b"count <= 128 && (inserted as u128 + duplicates as u128) == count as u128", b"count < 128 && (inserted as u128 + duplicates as u128) == count as u128"),
    ("write_partition", b"count <= 128 && (inserted as u128 + duplicates as u128) == count as u128", b"count <= 128 && (inserted as u128 + duplicates as u128) <= count as u128"),
    ("write_partition", b"count <= 128 && (inserted as u128 + duplicates as u128) == count as u128", b"count <= 128 && (inserted as u128 + duplicates as u128) >= count as u128"),
]

equivalents=(
    (b"{ (1 <= maximum && maximum <= 100) && requested <= maximum }", b"{ (maximum >= 1 && maximum <= 100) && maximum >= requested }"),
    (b"{ 1 <= millis && millis <= 60000 }", b"{ millis >= 1 && 60000 >= millis }"),
    (b"count <= 128 && (inserted as u128 + duplicates as u128) == count as u128", b"128 >= count && count as u128 == (inserted as u128 + duplicates as u128)"),
)

def replace_one(data,old,new):
    if old==new or data.count(old)!=1:
        raise AssertionError("ambiguous semantic mutation anchor")
    return data.replace(old,new,1)

def build(negative=False):
    args=command[:-1]+(["--keep_going"] if negative else [])+command[-1:]
    run=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1200)
    print(run.stdout,flush=True)
    return run

def require_rejection(run, name):
    diagnostic = (
        r"^error: `policy-" + re.escape(name) + r"`"
        + r" has goals that its tactic doesn't prove\n[ ]+--> src/policy\.rt:([1-9]\d*):([1-9]\d*)$"
    )
    text = run.stdout
    errors = list(re.finditer(r"^error: .*", text, re.MULTILINE))
    matches = list(re.finditer(diagnostic, text, re.MULTILINE))
    if (run.returncode != 1 or len(matches) != 2
            or [item.start() for item in matches] != [item.start() for item in errors]):
        raise AssertionError(f"no targeted production proof rejection for {name}")

    # The exact pinned Bazel/compiler output has two failing RattleTheorem
    # actions, each followed by its own diagnostic block and counted footer,
    # then one terminal build failure. Neither undelimited compiler output
    # nor a crash/other action can stand in for the genuine same-target error.
    action_errors = list(re.finditer(r"^ERROR: .*", text, re.MULTILINE))
    recognized = {item.start() for item in [*errors, *action_errors]}
    if (any(item.start() not in recognized for item in
            re.finditer(r"^[ \t]*(?:\[\s*\d+\s*/\s*\d+\][ \t]*)*error:", text, re.MULTILINE | re.IGNORECASE))
            or re.search(r"^[ \t]*(?:\[\s*\d+\s*/\s*\d+\][ \t]*)*(?:fatal(?:\s+error\b|:)|panic(?:ked)?\b|internal (?:compiler )?error\b"
                         r"|segmentation fault\b|killed\b|traceback \(most recent call last\):"
                         r"|thread .+ panicked at\b|exception in thread\b)",
                         text, re.MULTILINE | re.IGNORECASE)):
        raise AssertionError(f"unrelated compiler or fatal error for {name}")

    terminal = "ERROR: Build did NOT complete successfully"
    terminals = [item for item in action_errors if item.group() == terminal]
    if (len(terminals) != 1 or not action_errors or action_errors[-1] is not terminals[0]
            or text[terminals[0].end():].strip()):
        raise AssertionError(f"missing, repeated or nonfinal terminal build summary for {name}")

    owner_pattern = re.compile(
        r"^ERROR: .*Checking the theorem of (//:atuin_postgres_records(?:\.tests)?) failed: "
        r"\(Exit 1\): rattle failed: error executing RattleTheorem command"
        r" \(from _library rule target \1\)(?: .*)?$"
    )
    footer_pattern = r"^found\b.*\berrors?$"
    owners = {}
    attributed = []
    attributed_footers = []
    for index, error in enumerate(action_errors[:-1]):
        owner = owner_pattern.fullmatch(error.group())
        if not owner:
            raise AssertionError(f"unrelated theorem/action rejection for {name}")
        tag = owner.group(1)
        if tag in owners:
            raise AssertionError(f"repeated theorem/action owner for {name}")
        segment = text[error.end():action_errors[index + 1].start()]
        found = list(re.finditer(diagnostic, segment, re.MULTILINE))
        footers = list(re.finditer(footer_pattern, segment, re.MULTILINE))
        if len(found) != 1:
            raise AssertionError(f"missing or repeated exact owner diagnostic for {name}: {tag}")
        expected_footer = "found 1 error"
        if (len(footers) != 1 or footers[0].group() != expected_footer
                or footers[0].start() < found[-1].end()):
            raise AssertionError(f"missing, miscounted or misplaced diagnostic footer for {name}: {tag}")
        owners[tag] = len(found)
        attributed.extend(error.end() + item.start() for item in found)
        attributed_footers.append(error.end() + footers[0].start())

    if set(owners) != {"//:atuin_postgres_records", "//:atuin_postgres_records.tests"}:
        raise AssertionError(f"both production and test theorem must reject {name}: {sorted(owners)}")
    if (attributed != [item.start() for item in matches] or sum(owners.values()) != len(matches)
            or attributed_footers != [item.start() for item in
                                     re.finditer(footer_pattern, text, re.MULTILINE)]
            or attributed_footers != [item.start() for item in
                                     re.finditer(r"^[ \t]*(?:\[\s*\d+\s*/\s*\d+\][ \t]*)*found\b.*\berrors?\s*$", text, re.MULTILINE | re.IGNORECASE)]):
        raise AssertionError(f"compiler diagnostics or footers escaped recognized action attribution for {name}")


def check_rejection_parser():
    def completed(log,code=1):
        return subprocess.CompletedProcess(args=[],returncode=code,stdout=log)
    owner="//:"+library
    test_owner=owner+".tests"
    diagnostic="error: `policy-scoped_timeout_millis` has goals that its tactic doesn't prove\n  --> src/policy.rt:99:1\n"
    other_locus=diagnostic.replace(":99:1",":100:1")
    footer="ERROR: Build did NOT complete successfully\n"
    def action(target,body=diagnostic,count="found 1 error\n",code=1):
        return ("ERROR: BUILD.bazel:3:15: Checking the theorem of "+target+
                " failed: (Exit "+str(code)+"): rattle failed: error executing RattleTheorem command (from _library rule target "+target+")\n"+body+count)
    production=action(owner)
    tested=action(test_owner)
    valid=production+tested+footer
    require_rejection(completed(valid),"scoped_timeout_millis")
    require_rejection(completed(tested+production+footer),"scoped_timeout_millis")
    require_rejection(completed(action(owner,body=diagnostic+"    | fatal: synthetic source excerpt\n")+tested+footer),"scoped_timeout_millis")
    defects=(
        (0,valid),
        (1,valid.replace(footer,"")),
        (1,valid+footer),
        (1,valid+"INFO: trailing ordinary output\n"),
        (1,production+footer+tested),
        (1,action(owner,code=2)+tested+footer),
        (1,production+production+footer),
        (1,production+footer),
        (1,tested+footer),
        (1,action("//:unrelated")+valid),
        (1,valid+"FATAL: unexpected failure\n"),
        (1,action(owner,body=diagnostic+"[8 / 9] fatal: unexpected failure\n")+tested+footer),
        (1,action(owner,body=diagnostic+"[8 / 9] error: unrelated\n")+tested+footer),
        (1,action(owner,body=diagnostic+"[8 / 9] found 2 errors\n")+tested+footer),
        (1,action(owner,body=diagnostic+"[8 / 9] thread fixture panicked at failure\n")+tested+footer),
        (1,"  Error: unrelated\n"+valid),
        (1,"error: unrelated\n"+valid),
        (1,"panic: compiler crashed\n"+valid),
        (1,"thread 'main' panicked at private message\n"+valid),
        (1,"found 1 error\n"+valid),
        (1,diagnostic+valid),
        (1,valid+"error: unrelated trailing diagnostic\n"),
        (1,valid.replace(diagnostic,"error: wrong theorem\n",1)),
        (1,action(owner,count="")+tested+footer),
        (1,action(owner,count="found 2 errors\n")+tested+footer),
        (1,action(owner,count="found 1 error\nfound 1 error\n")+tested+footer),
        (1,action(owner,count="  found 1 error\n")+tested+footer),
        (1,action(owner,body=diagnostic+other_locus,count="found 2 errors\n")+tested+footer),
        (1,action(owner,body=diagnostic+diagnostic,count="found 2 errors\n")+tested+footer),
        (1,production+other_locus+tested+footer),
    )
    for code,output in defects:
        try:
            require_rejection(completed(output,code),"scoped_timeout_millis")
        except AssertionError:
            continue
        raise AssertionError("finite malformed theorem log accepted")
    require_rejection(completed(valid),"scoped_timeout_millis")
    print("Finite rejection parser attributed two exact counted terminal Exit 1 diagnostics and rejected",len(defects),"malformed logs",flush=True)


def native():
    args=["bazel","test","--color=no","--curses=no","--nocache_test_results","--test_output=all",
          "--sandbox_default_allow_network=false","--override_module=rattle="+os.environ["RATTLE_WORKSPACE"],
          "//:read_test"]
    run=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1200)
    print(run.stdout,flush=True)
    if run.returncode!=0:
        raise AssertionError("uncached native reader test positive failed")


check_rejection_parser()

try:
    for equivalent in equivalents:
        intended=replace_one(original,*equivalent)
        source.write_bytes(intended)
        if source.read_bytes()!=intended:
            raise AssertionError("equivalent source bytes differ before build")
        if build().returncode!=0 or source.read_bytes()!=intended:
            raise AssertionError("equivalent bound did not prove")
        native()
        if source.read_bytes()!=intended:
            raise AssertionError("equivalent source bytes differ after native test")
        print("Equivalent bound and uncached native reader tests accepted",flush=True)
        source.write_bytes(original)
    for name,old,new in cases:
        intended=replace_one(original,old,new)
        source.write_bytes(intended)
        if source.read_bytes()!=intended:
            raise AssertionError("mutated source bytes differ before theorem rejection")
        print(f"Checking {name}: {old!r} -> {new!r}",flush=True)
        require_rejection(build(negative=True),name)
        if source.read_bytes()!=intended:
            raise AssertionError("mutated source bytes differ after theorem rejection")
        print(f"Both production and test theorem reject {name}: {new!r}",flush=True)
        source.write_bytes(original)
    if build().returncode!=0 or source.read_bytes()!=original:
        raise AssertionError("restored original bounds did not prove")
    native()
    if source.read_bytes()!=original:
        raise AssertionError("restored original source bytes differ after native test")
    print("Restored original bounds and uncached native reader tests accepted",flush=True)
finally:
    source.write_bytes(original)
