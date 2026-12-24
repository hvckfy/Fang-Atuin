"""Hosted exact semantic rejection controls; never accept an unrelated failed build."""
import os
import re
import subprocess
from pathlib import Path

source=Path("src/policy.rt")
original=source.read_bytes()
library="atuin_record_codec"
command=["bazel","build","--color=no","--curses=no","--sandbox_default_allow_network=false",
         "--override_module=rattle="+os.environ["RATTLE_WORKSPACE"],"//:"+library]

cases = [
    ("document_bytes", b"{ size <= 65536 }", b"{ size < 65536 }"),
    ("document_bytes", b"{ size <= 65536 }", b"{ size <= 65537 }"),
    ("record_count", b"{ count <= 128 }", b"{ count < 128 }"),
    ("record_count", b"{ count <= 128 }", b"{ count <= 129 }"),
    ("field_bytes", b"{ size <= limit }", b"{ size < limit }"),
    ("profile_document_bytes", b"{ (2 <= limit && limit <= 1048576) && size <= limit }", b"{ (1 <= limit && limit <= 1048576) && size <= limit }"),
    ("profile_document_bytes", b"{ (2 <= limit && limit <= 1048576) && size <= limit }", b"{ (2 <= limit && limit <= 1048577) && size <= limit }"),
    ("profile_document_bytes", b"{ (2 <= limit && limit <= 1048576) && size <= limit }", b"{ (2 <= limit && limit <= 1048576) && size < limit }"),
]

equivalent=(b"{ (2 <= limit && limit <= 1048576) && size <= limit }", b"{ (limit >= 2 && limit <= 1048576) && limit >= size }")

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
