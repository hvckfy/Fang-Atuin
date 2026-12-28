"""Read-only actual source/physical graph identity on isolated hosted CI."""
import collections
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess

PIN = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
COMPILER = "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"
RATTLE = "external/rattle+/"
CALLS = "external/rattle++call_table+call_table/src/"
FANG_PIN="64b344032e96686cedd2f38d7e6056feeba48cab"
LOCAL = "external/atuin_record_codec+/"
FANG_ROLES={"fang":"",**{x:"packages/"+x.replace("_","-")+"/" for x in (
    "fang_uuid","fang_api_auth","fang_crypto","fang_session","fang_session_store","fang_postgres",
    "fang_postgres_secure","fang_tls_openssl","fang_openssl_backend")}}
SETUP = "external/bazel_tools/tools/genrule/genrule-setup.sh"
SAFE_SOURCE = re.compile(r"[A-Za-z0-9_.+/-]+")
CAP = 128 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def regular(path, cap=CAP):
    # The caller admits canonical source roots/aliases; the final regular
    # leaf is descriptor-bound and cannot be a FIFO or symlink substitute.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and first.st_size <= cap, "wrong regular source type or cap")
        data = stream.read(cap + 1)
        final = os.fstat(stream.fileno())
    now = path.stat(follow_symlinks=False)
    def stamp(x):
        return x.st_dev, x.st_ino, x.st_size, x.st_mode, x.st_ctime_ns, x.st_mtime_ns
    require(len(data) == first.st_size and stamp(first) == stamp(final) == stamp(now),
            "source changed during physical read")
    return data, first


def git(root, *args, cap=128*1024*1024):
    result = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=60, check=False)
    require(result.returncode == 0 and not result.stderr and len(result.stdout)<=cap,
            "wrong exact Git source transaction")
    return result.stdout


def tree(root, head, *pathspec, directories=False):
    args = ["ls-tree", "-r", "-z", "--full-tree"]
    if directories:
        args.append("-t")
    data = git(root, *args, head, "--", *pathspec)
    require(data.endswith(b"\0"), "empty exact Git source inventory")
    rows = {}
    for value in data[:-1].split(b"\0"):
        meta, name = value.split(b"\t", 1)
        mode, role, digest = meta.decode("ascii").split(" ")
        name = name.decode("utf-8", errors="surrogateescape" if directories else "strict")
        require(name not in rows and re.fullmatch(r"[a-f0-9]{40}", digest) and
                ((mode,role) in (("100644","blob"),("100755","blob"),("120000","blob"),("040000","tree"))
                or (directories and (mode,role)==("160000","commit"))),
                "wrong exact Git source row")
        rows[name] = (mode, role, digest)
    return rows


def tracked_regular(root, rows, relative):
    # Pin every symlink component by its own Git blob, not merely the
    # same final bytes at an arbitrary target. The original Rattle source
    # intentionally has directory links (antt) and leaf links (std).
    require(SAFE_SOURCE.fullmatch(relative) and not relative.startswith("/") and
            ".." not in relative.split("/"), "wrong selected pinned source path")
    pending = collections.deque(relative.split("/"))
    done, links = [], []
    while pending:
        part = pending.popleft()
        if part in ("", "."):
            continue
        if part == "..":
            require(bool(done), "pinned source link escapes repository")
            done.pop()
            continue
        logical = "/".join([*done, part])
        path = root / logical
        require(logical in rows, "pinned source path absent from exact Git tree")
        mode, role, expected = rows[logical]
        observed = path.lstat()
        if stat.S_ISLNK(observed.st_mode):
            require(mode == "120000" and role == "blob" and len(links)<16,
                    "wrong selected pinned symlink kind or depth")
            target = os.readlink(path)
            require(target and not target.startswith("/") and "\x00" not in target
                    and blob(os.fsencode(target)) == expected, "wrong selected pinned symlink bytes")
            require(logical not in links, "pinned source symlink cycle")
            links.append(logical)
            pending.extendleft(reversed(target.split("/")))
        elif stat.S_ISDIR(observed.st_mode):
            require(role == "tree" and mode == "040000", "wrong selected pinned directory")
            done.append(part)
        else:
            require(not pending and role=="blob" and mode in ("100644","100755"),
                    "wrong selected pinned regular leaf")
            data, st = regular(path)
            require(blob(data) == expected and bool(st.st_mode & stat.S_IXUSR)==(mode=="100755"),
                    "wrong exact selected pinned regular bytes or mode")
            return path, data, {"blob":expected, "link_hops":len(links)}
    raise AssertionError("pinned source did not resolve to a regular leaf")


def root_from_setup():
    require(os.environ.get("RATTLE_COMMIT") == PIN and not os.environ.get("X86_MODEL"),
            "wrong exact setup Rattle commit or override")
    work = Path(os.environ["RATTLE_WORKSPACE"])
    require(work.is_absolute(), "wrong pinned workspace form")
    work = work.resolve(strict=True)
    root = work.parent
    require(work.name == "rattle" and git(root, "rev-parse", "HEAD") == (PIN+"\n").encode()
            and git(root, "rev-parse", "--show-toplevel") == (str(root)+"\n").encode()
            and git(root, "diff", "--exit-code", "HEAD", "--") == b"",
            "wrong exact clean upstream source")
    compiler, _ = regular(work/"build/rattle")
    require(sha(compiler)==COMPILER, "wrong installed compiler bytes")
    return work, root, tree(root,PIN,directories=True)


def observed_file(path):
    resolved = path.resolve(strict=True)
    data, st = regular(resolved)
    return resolved, data, st



def generated_calls(upstream):
    workspace,root,pins=upstream
    # Implement the exact pinned model.bzl and call_table.bzl transform
    # without running an external generator. All 20 locked source bytes
    # are checked before the literal module renaming and 7 generated Libs.
    lock_path="rattle/logic/linux/table/model.lock"
    lock=tracked_regular(root,pins,lock_path)[1]
    require(blob(lock)=="ddc79136cfb13b2b9c6a7886c9d2b7b4c3918417","wrong exact call-table lock")
    for path,wanted in (("rattle/logic/linux/table/model.bzl","b48dbd0bbdad27658b4b3d5177001c4700fee981"),
        ("rattle/logic/linux/table/call_table.bzl","533bee6be36edb01bd5fcaeb80891ab3284b5186")):
        require(blob(tracked_regular(root,pins,path)[1])==wanted,"wrong exact call-table generator")
    model=workspace.parent/"x86-model"
    require(model.is_dir() and not model.is_symlink(),"wrong actual model source root")
    records,children={},{}
    rows=lock.decode("ascii").splitlines()
    require(len(rows)==20,"wrong locked model source count")
    for row in rows:
        digest,sep,path=row.partition("  ")
        require(sep and re.fullmatch(r"[0-9a-f]{64}",digest) and SAFE_SOURCE.fullmatch(path)
                and ".." not in path.split("/") and path.count("/")>=3,"wrong locked model source row")
        actual=model/path
        require(actual.resolve(strict=True).is_relative_to(model.resolve(strict=True)),"model input escaped exact root")
        text=regular(actual.resolve(strict=True))[0].decode("utf-8")
        if text.startswith("-- Copyright "):
            lines=text.split("\n")
            for index,line in enumerate(lines):
                if line.startswith(("-- SPDX-License-Identifier: ","-- Modified by ")):
                    text="\n".join(lines[index+1:])
                    break
                if not line.startswith("--"):
                    break
        require(sha(text.encode())==digest,"wrong exact locked model source bytes")
        for theirs in ("X86","X86User"):
            pieces=text.split(theirs+".")
            out=[pieces[0]]
            for before,after in zip(pieces,pieces[1:]):
                is_path=after[:1].isupper() and not (before[-1:].isalnum() or before.endswith("_"))
                out.append(("RattleCallTable" if is_path else theirs)+"."+after)
            text="".join(out)
        relative=path.split("/",3)[3]
        require(relative not in records and relative.endswith(".antt"),"wrong unique generated model path")
        records[relative]=text.encode()
        parent=""
        for part in relative.removesuffix(".antt").split("/"):
            children.setdefault(parent,{})["pub mod "+part+"\n"]=None
            parent=parent+"/"+part if parent else part
    for parent,lines in children.items():
        if parent+".antt" not in records:
            name=(parent+"/" if parent else "")+"Lib.antt"
            require(name not in records,"competing generated call-table module")
            records[name]="".join(lines).encode()
    require(len(records)==27,"wrong actual generated call-table inventory")
    return {path:sha(data) for path,data in records.items()}


def fang_source(root):
    require(root==root.resolve(strict=True) and root.is_dir() and
            git(root,"rev-parse","HEAD")==(FANG_PIN+"\n").encode() and
            git(root,"rev-parse","HEAD^{tree}")==b"afab61401eed1dc624b88c1bac5f40391b0ddc0d\n" and
            git(root,"diff","--exit-code","HEAD","--")==b"","wrong exact clean Fang pin")
    return root,tree(root,FANG_PIN,directories=True)


def physical(work, report, execution, install, upstream, call_table, fang, codec_rows):
    workspace, root, pinned = upstream
    fang_root,fang_pins=fang
    directory = report["directory"]
    actual_compiler, data, mode = observed_file(execution / directory / RATTLE / "rattle")
    require(sha(data)==COMPILER and mode.st_mode & stat.S_IXUSR,
            "wrong actual configured compiler bytes")
    # Selected proof, compiler, declared source, test launcher and checked
    # logic inputs only. The Rustc image's separate exact source/shims,
    # archives and dynamic-provider bytes are checked by the pinned
    # conditional graph/materializer; don't claim every toolchain byte.
    relevant={"RattleInterface","RattleBodies","RattleContracts","RattleTheorem","RattleTyping",
        "RattleTestList","RattleLogic","RattleVerdict","RattleShims","Action"}
    selected={name for row in report["records"].values()
              if row["mnemonic"] in relevant or row["output"]==directory+"/"+RATTLE+"rattle"
              for name in row["inputs"] if not name.startswith("bazel-out/")}
    require(bool(selected), "empty actual selected source inventory")
    rows, seen_calls = {}, set()
    for name in sorted(selected):
        require(SAFE_SOURCE.fullmatch(name) and not name.startswith("/") and
                ".." not in name.split("/"),"wrong physical graph source path")
        actual,data,observed=observed_file(execution/name)
        result={"sha256":sha(data),"bytes":len(data)}
        if name==RATTLE+"build/rattle":
            expected,want=workspace/"build/rattle",regular(workspace/"build/rattle")[0]
            require(sha(want)==COMPILER and sha(data)==COMPILER,"wrong compiler source bytes")
        elif name.startswith(RATTLE):
            expected,want,pin=tracked_regular(root,pinned,"rattle/"+name.removeprefix(RATTLE))
            result.update(pin)
        elif name.startswith(CALLS):
            relative=name.removeprefix(CALLS)
            require(relative in call_table and result["sha256"]==call_table[relative]
                    and not (observed.st_mode & stat.S_IXUSR),"wrong generated call-table bytes")
            seen_calls.add(relative)
            result["kind"]="generated-pinned-call-table"
            rows[name]=result
            continue
        elif name==SETUP:
            expected=install/"embedded_tools"/"tools"/"genrule"/"genrule-setup.sh"
            want=regular(expected.resolve(strict=True))[0]
        elif name.startswith(LOCAL):
            relative=name.removeprefix(LOCAL)
            require(relative in codec_rows,"wrong external codec source inventory")
            expected=work.parent/"atuin-record-codec"/relative
            want=regular(expected)[0]
            require(blob(want)==codec_rows[relative][2] and actual.samefile(expected),"wrong actual exact codec source owner")
        elif name.startswith("external/"):
            repo,sep,relative=name.removeprefix("external/").partition("/")
            require(sep and repo.endswith("+") and repo[:-1] in FANG_ROLES,"unknown external selected proof source")
            expected,want,pin=tracked_regular(fang_root,fang_pins,FANG_ROLES[repo[:-1]]+relative)
            require(actual.samefile(expected),"wrong actual pinned local Fang module override")
            result.update(pin)
        else:
            allowed={"src/catalog.rt","src/decode.rt","src/lib.rt","src/policy.rt","src/run.rt","src/run/hosted.rt",
                "src/tests.rt","tests/backend.rt","tests/negative_forge.rt","proofs/Lib.antt"}
            require(name in allowed,"unexpected physical package input")
            expected=work/name
            want=regular(expected)[0]
            require(actual.samefile(expected),"wrong actual local package source owner")
        require(data==want,"actual graph source bytes differ from selected owner")
        result["same_file"]=actual.samefile(expected)
        rows[name]=result
    require(seen_calls==set(call_table),"wrong actual generated call-table inventory")
    return {"selected_sources":rows,"compiler_sha256":sha(regular(actual_compiler)[0]),"source_count":len(rows)}
