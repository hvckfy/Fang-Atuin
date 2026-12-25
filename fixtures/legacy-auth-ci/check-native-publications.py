"""Materialize and compare the actual graph-bound conditional executable.

No cache files are fabricated. Only exact selected output names are emitted for
Bazel's anchored download request. Proof metadata is retained before any
synthetic credentials exist.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

COMPILER_SHA="f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"
COMPILER_BYTES=111869920
PROGRAM="legacy_auth_fixture"


class Refused(Exception): pass


def require(ok, category):
    if not ok: raise Refused(category)


# The consumer has its own literal roster so old count-only reports or
# substituted IDs cannot authorize native publication replay.
GRAPH_CONTROL_NAMES=(
    "detached-original-0","detached-original-1","detached-original-2",
    "detached-original-3","detached-original-4","detached-original-5",
    "detached-original-6","detached-original-7","detached-original-8",
    "wrong-fixture-compiler-output","wrong-threads","wrong-typing-final",
    "detached-codec-typing","detached-codec-body","detached-codec-interface",
    "extra-verdict-side","unknown-flag","missing-no-fallback","missing-axiom",
    "wrong-axiom","wrong-foreign-stack","wrong-lib-producer","wrong-proof-environment",
    "wrong-compiler_logic-hash-producer","wrong-stated_logic-hash-producer",
    "wrong-logic-hash-producer","wrong-linux_logic-hash-producer",
    "detached-compiler-logic-original","wrong-checked-hash-shell",
    "wrong-checked-logic-shell","wrong-compiler-shell","detached-conditional-image",
    "wrong-publish-command","wrong-checked-logic-artifact-kind",
)


def require_graph_receipts(report):
    names=report.get("graph_controls")
    require(len(GRAPH_CONTROL_NAMES)==34 and len(set(GRAPH_CONTROL_NAMES))==34
            and type(names) is list and len(names)==34
            and all(type(name) is str for name in names) and len(set(names))==34
            and tuple(names)==GRAPH_CONTROL_NAMES
            and type(report.get("graph_receipt_controls")) is int
            and report["graph_receipt_controls"]==7
            and report.get("graph_control_noop_refused") is True
            and type(report.get("ledger_controls")) is int and report["ledger_controls"]==5
            and isinstance(report.get("ledger_sha256"),str)
            and re.fullmatch(r"[0-9a-f]{64}",report["ledger_sha256"]),
            "missing exact graph/ledger control receipts")


def receipt_controls():
    good={"graph_controls":list(GRAPH_CONTROL_NAMES),"graph_receipt_controls":7,
          "graph_control_noop_refused":True,"ledger_controls":5,"ledger_sha256":"a"*64}
    require_graph_receipts(good)
    names=good["graph_controls"]
    missing=dict(good)
    del missing["graph_controls"]
    bad=(
        missing,dict(good,graph_controls=names[:30]),dict(good,graph_controls=names[:-1]),
        dict(good,graph_controls=names+[names[-1]]),dict(good,graph_controls=names[:-1]+[names[0]]),
        dict(good,graph_controls=[names[1],names[0],*names[2:]]),
        dict(good,graph_controls=names[:-1]+["foreign-graph-control"]),
        dict(good,graph_controls=names[:-1]+[True]),dict(good,graph_receipt_controls=6),
        dict(good,graph_receipt_controls=True),dict(good,graph_control_noop_refused=False),
        dict(good,ledger_controls=4),dict(good,ledger_sha256="b"*63),
    )
    for report in bad:
        try:require_graph_receipts(report)
        except Refused as failure:
            require(str(failure)=="missing exact graph/ledger control receipts",
                    "wrong publication receipt control refusal")
            continue
        raise Refused("corrupt publication graph receipt accepted")
    return len(bad)


def selected(report, head, base, mode, phase):
    require(report.get("head_sha")==head and re.fullmatch(r"[0-9a-f]{40}",head)
            and report.get("base_sha")== (None if base=="-" else base) and (base=="-" or re.fullmatch(r"[0-9a-f]{40}",base))
            and report.get("provider")==mode and mode in ("isolated","system")
            and report.get("phase")==phase and report.get("explicit_no_fallback") is True
            and report.get("approved_foreign_contracts")==11
            and report.get("source_role_count")==16
            and report.get("provider_commit")=="7581a2dce5c1f11293f734afa012fd4e1dd25a6d"
            and report.get("root_codec_commit")=="ce02a2768a4b208c9d12cc2560d5de4d9c35401e"
            and report.get("rattle_commit")=="3237c1496bb7566637d2bacf51c67d8c984d4e56",
            "wrong exact graph/run/provenance association")
    config=report["configuration"]
    require(re.fullmatch(r"[A-Za-z0-9._+~-]+",config) and config not in (".",".."),
            "wrong configured publication directory")
    folder="bazel-out/"+config+"/bin/"
    expected={"compiler":folder+"external/rattle+/rattle",
        "compiler_source":"external/rattle+/build/rattle","image":folder+PROGRAM+"_image",
        "verdict":folder+PROGRAM+".verdict","ledger":folder+PROGRAM+".verdict.axioms",
        "publication":folder+PROGRAM}
    require(report.get("selected_paths")==expected,"wrong graph-bound output paths")
    ids=report["selected_ids"]
    require(set(ids)=={"compiler","image","verdict","ledger","publication"}
            and all(type(x) is int and x>0 for x in ids.values()) and len(set(ids.values()))==5,
            "wrong exact publication role IDs")
    if phase=="verify":
        require_graph_receipts(report)
    return expected


def regex(paths):
    materialized=[paths[x] for x in ("compiler","image","verdict","ledger","publication")]
    return "--remote_download_regex=^("+"|".join(re.escape(x).replace("\\-","-") for x in materialized)+")$"


def open_regular(path, executable, maximum):
    parent=path.parent.resolve(strict=True)
    require(path.parent==parent,"linked selected output parent")
    before=path.lstat()
    require(stat.S_ISREG(before.st_mode) and not path.is_symlink()
            and 0<before.st_size<=maximum and (not executable or bool(before.st_mode&0o111)),
            "wrong selected regular output shape")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        actual=os.fstat(fd)
        stamp=lambda m:(m.st_dev,m.st_ino,m.st_mode,m.st_size,m.st_mtime_ns,m.st_ctime_ns)
        require(stamp(actual)==stamp(before),"selected output changed before read")
        return os.fdopen(fd,"rb"),stamp(actual)
    except BaseException:
        os.close(fd);raise


def stable(stream,path,stamp):
    def item(m):return (m.st_dev,m.st_ino,m.st_mode,m.st_size,m.st_mtime_ns,m.st_ctime_ns)
    require(item(os.fstat(stream.fileno()))==stamp and item(path.lstat())==stamp,
            "selected output changed during read")


def read_info(path,elf=False,maximum=512*1024*1024):
    stream,stamp=open_regular(path,elf,maximum)
    sha=hashlib.sha256();count=0
    with stream:
        first=stream.read(4)
        require(not elf or first==b"\x7fELF","wrong selected ELF output")
        sha.update(first);count+=len(first)
        while True:
            data=stream.read(1024*1024)
            if not data: break
            sha.update(data);count+=len(data)
            require(count<=maximum,"selected output exceeded bound")
        stable(stream,path,stamp)
    require(count==stamp[3],"short selected output read")
    return {"bytes":count,"sha256":sha.hexdigest()}


def same_bytes(a,b):
    one,sa=open_regular(a,True,512*1024*1024)
    try:
        two,sb=open_regular(b,True,512*1024*1024)
        with two:
            require(sa[3]==sb[3],"detached actual publication size")
            count=0;sha=hashlib.sha256()
            while True:
                x=one.read(1024*1024);y=two.read(1024*1024)
                require(x==y,"detached actual publication bytes")
                if not x:break
                if count==0: require(x[:4]==b"\x7fELF","wrong selected ELF bytes")
                sha.update(x);count+=len(x)
            require(count==sa[3],"short byte identity read")
            stable(two,b,sb);stable(one,a,sa)
            return {"bytes":count,"sha256":sha.hexdigest()}
    finally:one.close()


def canonical(path):
    require(path.is_file() and not path.is_symlink(),"missing/linked selected regular leaf")
    resolved=path.parent.resolve(strict=True)/path.name
    require(path.resolve(strict=True)==resolved and path.samefile(resolved),
            "detached selected physical output")
    return resolved


def actual(report,root,build,rattle,head,base,mode):
    paths=selected(report,head,base,mode,"verify")
    logical={k:root/paths[k] for k in ("publication","verdict","compiler","image","ledger")}
    resolved={k:canonical(v) for k,v in logical.items()}
    out=resolved["publication"];verdict=resolved["verdict"]
    compiler=resolved["compiler"];image=resolved["image"];ledger=resolved["ledger"]
    # bazel-bin's public alias is useful only after exact physical identity
    # to the selected configured regular output has been proved.
    alias=build/PROGRAM
    require(alias.is_file() and not alias.is_symlink() and alias.resolve(strict=True)==out and alias.samefile(out),"wrong configured publication alias")
    verdict_alias=build/(PROGRAM+".verdict")
    require(verdict_alias.is_file() and not verdict_alias.is_symlink() and verdict_alias.resolve(strict=True)==verdict and verdict_alias.samefile(verdict),"wrong configured verdict alias")
    ledger_alias=build/(PROGRAM+".verdict.axioms")
    require(ledger_alias.is_file() and not ledger_alias.is_symlink() and ledger_alias.resolve(strict=True)==ledger and ledger_alias.samefile(ledger),"wrong configured ledger alias")
    source=rattle.resolve(strict=True)/"build/rattle"
    declared=root/paths["compiler_source"]
    require(declared.resolve(strict=True)==source and declared.samefile(source),"wrong actual compiler source alias")
    compiled=same_bytes(compiler,source)
    require(compiled=={"bytes":COMPILER_BYTES,"sha256":COMPILER_SHA},"wrong pinned compiler bytes")
    published=same_bytes(out,verdict)
    image_info=read_info(image,True)
    ledger_info=read_info(ledger,False,16384)
    require(ledger_info["sha256"]==report["ledger_sha256"],"detached actual exact ledger bytes")
    require(all(canonical(logical[k])==v for k,v in resolved.items())
            and alias.samefile(out) and verdict_alias.samefile(verdict) and ledger_alias.samefile(ledger),
            "configured output alias changed during actual replay")
    return {"head":head,"base":None if base=="-" else base,"provider":mode,"compiler":compiled,"image":image_info,
            "verdict_and_publication":published,"ledger":ledger_info,
            "selected_ids":report["selected_ids"],"raw_graph_sha256":report["raw_graph_sha256"]}


def controls():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d).resolve();a=root/"a";b=root/"b";c=root/"c"
        good=b"\x7fELFsynthetic publication bytes"
        for p in (a,b):
            p.write_bytes(good);p.chmod(0o700)
        require(same_bytes(a,b)["bytes"]==len(good),"publication positive refused")
        def changed():b.write_bytes(good[:-1]+b"!")
        def missing():b.unlink()
        def symlink():b.unlink();b.symlink_to(a)
        def empty():b.write_bytes(b"")
        def not_exec():b.chmod(0o600)
        def wrong_kind():b.unlink();b.mkdir()
        def wrong_elf():a.write_bytes(b"fake contents");b.write_bytes(b"fake contents")
        for bad in (changed,missing,symlink,empty,not_exec,wrong_kind,wrong_elf):
            if a.exists():a.unlink()
            if b.is_symlink() or b.is_file():b.unlink()
            elif b.is_dir():b.rmdir()
            for p in (a,b):p.write_bytes(good);p.chmod(0o700)
            bad()
            try:same_bytes(a,b)
            except (Refused,OSError):continue
            raise Refused("publication corruption accepted")
    receipts=receipt_controls()
    print("Publication controls: exact positive and seven corruptions rejected; "
          +str(receipts)+" graph/ledger receipt corruptions rejected",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("regex","actual","self-test"))
    parser.add_argument("--report",type=Path);parser.add_argument("--head");parser.add_argument("--base");parser.add_argument("--mode")
    parser.add_argument("--execroot",type=Path);parser.add_argument("--bazel-bin",type=Path)
    parser.add_argument("--rattle",type=Path);parser.add_argument("--receipt",type=Path)
    args=parser.parse_args()
    try:
        if args.phase=="self-test":
            require(all(v is None for k,v in vars(args).items() if k!="phase"),"wrong publication self-test scope")
            controls();return
        require(args.report is not None and args.head is not None and args.base is not None and args.mode is not None,
                "missing publication selector identity")
        raw=args.report.read_bytes()
        require(0<len(raw)<=4*1024*1024,"wrong publication report bound")
        report=json.loads(raw)
        if args.phase=="regex":
            print(regex(selected(report,args.head,args.base,args.mode,"plan")))
        else:
            require(all(getattr(args,x) is not None for x in ("execroot","bazel_bin","rattle","receipt")),
                    "missing configured publication inputs")
            receipt=actual(report,args.execroot.resolve(strict=True),args.bazel_bin,args.rattle,args.head,args.base,args.mode)
            args.receipt.write_text(json.dumps(receipt,sort_keys=True)+"\n",encoding="ascii")
            print("Actual pinned compiler and conditional verdict/publication bytes identical",flush=True)
    except (Refused,OSError,ValueError,TypeError,KeyError,RuntimeError,UnicodeError):
        raise SystemExit("Synthetic auth materialization/provenance refused") from None


if __name__=="__main__":
    main()
