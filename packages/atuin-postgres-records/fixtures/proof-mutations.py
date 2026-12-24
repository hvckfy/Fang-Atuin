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
]

equivalent=(b"{ (1 <= maximum && maximum <= 100) && requested <= maximum }", b"{ (maximum >= 1 && maximum <= 100) && maximum >= requested }")

def replace_one(data,old,new):
    if old==new or data.count(old)!=1:
        raise AssertionError("ambiguous semantic mutation anchor")
    return data.replace(old,new,1)

def build(negative=False):
    args=command[:-1]+(["--keep_going"] if negative else [])+command[-1:]
    run=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1200)
    print(run.stdout,flush=True)
    return run

def require_rejection(run,name):
    diagnostic=r"^error: \x60policy-"+re.escape(name)+r"\x60 has goals that its tactic doesn't prove\n[ ]+--> src/policy\.rt:\d+:\d+$"
    matches=re.findall(diagnostic,run.stdout,re.MULTILINE)
    errors=re.findall(r"^error: .*",run.stdout,re.MULTILINE)
    if run.returncode!=1 or not matches or len(matches)!=len(errors):
        raise AssertionError("missing exact semantic proof rejection for "+name)
    action_errors=list(re.finditer(r"^ERROR: .*",run.stdout,re.MULTILINE))
    owners=set()
    for i,error in enumerate(action_errors):
        if error.group()=="ERROR: Build did NOT complete successfully":
            continue
        owner=re.search(r"Checking the theorem of (//:"+re.escape(library)+r"(?:\.tests)?) failed: .*"
            r"error executing RattleTheorem command \(from _library rule target \1\)",error.group())
        end=action_errors[i+1].start() if i+1<len(action_errors) else len(run.stdout)
        if not owner or not re.search(diagnostic,run.stdout[error.end():end],re.MULTILINE):
            raise AssertionError("unattributed theorem/action rejection for "+name)
        owners.add(owner.group(1))
    if owners!={"//:"+library,"//:"+library+".tests"}:
        raise AssertionError("both actual production and test theorem owners must reject "+name)

try:
    source.write_bytes(replace_one(original,*equivalent))
    if build().returncode!=0:
        raise AssertionError("equivalent page bound did not prove")
    print("Equivalent page bound accepted",flush=True)
    source.write_bytes(original)
    for name,old,new in cases:
        source.write_bytes(replace_one(original,old,new))
        print(f"Checking {name}: {old!r} -> {new!r}",flush=True)
        require_rejection(build(negative=True),name)
        print(f"Both production and test theorem reject {name}: {new!r}",flush=True)
        source.write_bytes(original)
    if build().returncode!=0 or source.read_bytes()!=original:
        raise AssertionError("restored original bounds did not prove")
    print("Restored original bounds accepted",flush=True)
finally:
    source.write_bytes(original)
