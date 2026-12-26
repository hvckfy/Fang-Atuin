"""Independent exact hosted proof/native/consumer gate, no service or benchmark."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
REPO = PACKAGE.parent.parent
PREFIX = "packages/atuin-protected-auth-flow/"
WORKFLOW = ".github/workflows/protected-auth-flow.yml"
ROOT = "atuin_protected_auth_flow"
TEST = "protected_flow_test"
FIXTURE = "protected_flow_fixture"
POLICY = "src/policy.rt"
MAX_GRAPH = 128*1024*1024
MAX_LOG = 64*1024*1024
MAX_STDERR = 16*1024*1024
GRAPH_ARRAYS = ("actions","targets","pathFragments","artifacts","depSetOfFiles")
FIXED = {"PATH":"/usr/bin:/bin", "LC_ALL":"C", "LANG":"C", "TZ":"UTC"}
SOURCE_PATHS = (
    ".bazelversion",".gitignore","BUILD.bazel","MODULE.bazel","README.md","A3-DESIGN.md",
    "src/lib.rt","src/policy.rt","src/tests.rt","proofs/Lib.antt",
    "tests/consumer.rt","tests/forge_flow.rt","tests/reuse_flow.rt",
    "fixtures/oracle.py","ci/ACCEPTANCE.md","ci/mutations.json",
    "ci/check_graph.py","ci/check_hosted.py","ci/check_logs.py","ci/check_negative.py",
    "ci/materialize.py","ci/pins.py","ci/source_identity.py",
)
# Isolated actual external Bzlmod consumer; these literals are part of the
# checked candidate source, no alternate package or prebuilt image.
CONSUMER_MODULE = """module(name = "atuin_protected_auth_flow_consumer")
bazel_dep(name = "rattle")
git_override(
    module_name = "rattle",
    remote = "https://github.com/anthropics/rattle.git",
    commit = "3237c1496bb7566637d2bacf51c67d8c984d4e56",
    strip_prefix = "rattle",
)
bazel_dep(name = "atuin_protected_auth_flow", version = "0.1.0")
local_path_override(module_name = "atuin_protected_auth_flow", path = "..")
"""
CONSUMER_BUILD = """load("@rattle//bazel:rules.bzl", "rattle_binary")

rattle_binary(
    name = "protected_flow_fixture",
    root = "src/main.rt",
    srcs = ["src/main.rt"],
    proofs = [],
    deps = ["@atuin_protected_auth_flow//:atuin_protected_auth_flow", "@rattle//library/std"],
    fallback = False,
)

rattle_binary(
    name = "negative_forge_flow",
    root = "negative/forge_flow.rt",
    srcs = ["negative/forge_flow.rt"],
    proofs = [],
    deps = ["@atuin_protected_auth_flow//:atuin_protected_auth_flow", "@rattle//library/std"],
    fallback = False,
)

rattle_binary(
    name = "negative_reuse_flow",
    root = "negative/reuse_flow.rt",
    srcs = ["negative/reuse_flow.rt"],
    proofs = [],
    deps = ["@atuin_protected_auth_flow//:atuin_protected_auth_flow", "@rattle//library/std"],
    fallback = False,
)
"""
GENERATED = {"MODULE.bazel":CONSUMER_MODULE.encode(),"BUILD.bazel":CONSUMER_BUILD.encode(),
             ".bazelversion":b"9.3.1\n"}
COPIES = {"src/main.rt":"tests/consumer.rt","negative/forge_flow.rt":"tests/forge_flow.rt",
          "negative/reuse_flow.rt":"tests/reuse_flow.rt"}
STAGE = "identity"


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


graph = load("protected_graph", HERE/"check_graph.py")
logs = load("protected_logs", HERE/"check_logs.py")
material = load("protected_material", HERE/"materialize.py")
identity = load("protected_sources", HERE/"source_identity.py")
negative = load("protected_negative", HERE/"check_negative.py")
oracle = load("protected_oracle", PACKAGE/"fixtures"/"oracle.py")


def stage(name):
    global STAGE
    require(re.fullmatch(r"[a-z0-9-]+",name) is not None, "invalid static verification stage")
    STAGE = name
    # Fixed finite names and scenario identifiers only, no raw command/output.
    print("PROTECTED_FLOW_STAGE " + name, flush=True)


def receipt(path, obj):
    require(not path.exists() and not path.is_symlink(), "repeated evidence path")
    path.write_text(json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=True)+"\n",encoding="utf-8")


def labels():
    env = os.environ
    head, base = env.get("ATUIN_HEAD",""), env.get("ATUIN_BASE","")
    require(env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_REPOSITORY","").lower()=="hvckfy/fang-atuin"
            and env.get("GITHUB_EVENT_NAME") in ("pull_request","push","workflow_dispatch"),
            "wrong exact hosted event")
    require(all(re.fullmatch(r"[a-f0-9]{40}",v) and v!="0"*40 for v in (head,base)),
            "wrong exact source head/base")
    require(identity.git(REPO,"rev-parse","HEAD")==(head+"\n").encode()
            and identity.git(REPO,"status","--porcelain","--untracked-files=no")==b"",
            "wrong exact checked-out clean source")
    tree = identity.git(REPO,"rev-parse","HEAD^{tree}").decode("ascii").strip()
    require(re.fullmatch(r"[a-f0-9]{40}",tree) is not None,"wrong actual source tree")
    run, attempt = env.get("GITHUB_RUN_ID",""), env.get("GITHUB_RUN_ATTEMPT","")
    require(all(re.fullmatch(r"[1-9][0-9]{0,20}",x) for x in (run,attempt)),
            "wrong exact hosted run association")
    return {"head":head,"base":base,"tree":tree,"run_id":run,"run_attempt":attempt,
            "event":env["GITHUB_EVENT_NAME"],"rattle":identity.PIN,"bazel":"9.3.1"}


def tracked(info):
    rows = identity.tree(REPO,info["head"],PREFIX.rstrip("/"),WORKFLOW)
    expected = {PREFIX+x for x in SOURCE_PATHS}|{WORKFLOW}
    require(set(rows)==expected and all(x[:2]==("100644","blob") for x in rows.values()),
            "wrong complete checked-in policy source inventory")
    found = {}
    for path in sorted(rows):
        data, mode = identity.regular(REPO/path)
        require(not mode.st_mode & 0o100 and identity.blob(data)==rows[path][2],
                "actual checkout source differs from candidate")
        found[path] = {"mode":"100644","blob":rows[path][2],"sha256":sha(data),"bytes":len(data)}
    return found


def snapshot(work, rows):
    for relative in SOURCE_PATHS:
        src, dst = PACKAGE/relative, work/relative
        data,_ = identity.regular(src)
        require(sha(data)==rows[PREFIX+relative]["sha256"],"checkout source changed while copying")
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_bytes(data)
        dst.chmod(0o644)
    consumer = work/"consumer"
    consumer.mkdir()
    for path, data in GENERATED.items():
        (consumer/path).write_bytes(data)
    for target, source in COPIES.items():
        target = consumer/target
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(identity.regular(work/source)[0])


def snapshot_receipt(work, rows, mutable=None):
    actual = {}
    for relative in SOURCE_PATHS:
        data, mode = identity.regular(work/relative)
        expected = mutable if relative==POLICY and mutable is not None else rows[PREFIX+relative]["sha256"]
        require(sha(data)==expected and not mode.st_mode & 0o100,"wrong isolated policy source bytes")
        actual[relative] = sha(data)
    consumer = work/"consumer"
    for path, data in GENERATED.items():
        require(identity.regular(consumer/path)[0]==data,"wrong generated consumer build identity")
        actual["consumer/"+path] = sha(data)
    for target, source in COPIES.items():
        data,_ = identity.regular(consumer/target)
        require(sha(data)==rows[PREFIX+source]["sha256"],"wrong actual generated consumer source copy")
        actual["consumer/"+target] = sha(data)
    return {"files":actual,"sha256":sha(json.dumps(actual,sort_keys=True,separators=(",",":")).encode())}


def capture(command, work, cap=MAX_LOG, split=False, timeout=3600, env=None):
    # Raw output remains only in bounded anonymous runner files, never
    # uploaded/printed, including unexpected compiler failure details.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        run = subprocess.run(command,cwd=work,stdin=subprocess.DEVNULL,stdout=out,
            stderr=err if split else subprocess.STDOUT,timeout=timeout,check=False,env=env)
        require(0<=out.tell()<=cap and 0<=err.tell()<=MAX_STDERR,"bounded hosted output exceeded")
        out.seek(0)
        err.seek(0)
        return SimpleNamespace(returncode=run.returncode,stdout=out.read(cap+1),stderr=err.read(MAX_STDERR+1))


def bazel(work, command, *args, cap=MAX_LOG, split=False, timeout=3600):
    return capture(["bazel",command,"--override_module=rattle="+os.environ["RATTLE_WORKSPACE"],
        "--sandbox_default_allow_network=false","--color=no","--curses=no",*args],
        work,cap,split,timeout)


def output_shape(run):
    result = {"status":run.returncode,"stdout_bytes":len(run.stdout),"stdout_sha256":sha(run.stdout),
              "stderr_bytes":len(run.stderr),"stderr_sha256":sha(run.stderr)}
    for name in ("stdout","stderr"):
        data = getattr(run,name)
        try:
            text = data.decode("utf-8",errors="strict")
        except UnicodeError:
            result[name+"_utf8"] = False
        else:
            result[name+"_utf8"] = True
            result[name+"_failure_markers"] = sum(bool(logs.BROKEN.search(x)) for x in text.split("\n"))
    return result


def text_run(run):
    require(not run.stderr,"unexpected split compiler stream")
    return SimpleNamespace(returncode=run.returncode,stdout=run.stdout.decode("utf-8",errors="strict"))


def exact_info(work, name):
    run = bazel(work,"info",name,cap=16384,split=True,timeout=600)
    require(run.returncode==0 and run.stdout.count(b"\n")==1 and run.stdout.endswith(b"\n")
            and b"\r" not in run.stdout,"wrong exact Bazel info envelope")
    return run.stdout[:-1].decode("utf-8",errors="strict")


def prepare(work, upstream):
    require(identity.regular(work/".bazelversion")[0]==b"9.3.1\n","wrong Bazel version pin")
    version = capture(["bazel","--version"],work,16384,True,600)
    require(version.returncode==0 and version.stdout==b"bazel 9.3.1\n"
            and exact_info(work,"release")=="release 9.3.1","wrong exact Bazel version")
    require(upstream[0]==Path(os.environ["RATTLE_WORKSPACE"]).resolve(strict=True),"wrong upstream source owner")


def located(work):
    execution = Path(exact_info(work,"execution_root"))
    install = Path(exact_info(work,"install_base"))
    require(execution.is_absolute() and install.is_absolute() and execution.is_dir() and install.is_dir(),
            "missing actual configured Bazel paths")
    return execution,install


def unique_pairs(items):
    result = {}
    for key,value in items:
        require(key not in result,"duplicate actual aquery JSON key")
        result[key] = value
    return result


def nonfinite(_):
    raise AssertionError("nonfinite actual aquery JSON number")


def finite_float(raw):
    value=float(raw)
    require(math.isfinite(value),"nonfinite actual aquery JSON number")
    return value


def query_value(run):
    require(run.returncode==0 and 0<len(run.stdout)<=MAX_GRAPH and len(run.stderr)<=MAX_STDERR,
            "configured aquery failed or exceeded bound")
    diag=run.stderr.decode("utf-8",errors="strict")
    require(not logs.NATIVE_NON_LF_CONTROL.search(diag) and
            not any(logs.BROKEN.search(x) for x in diag.split("\n")),"wrong aquery diagnostic stream")
    value=json.loads(run.stdout.decode("utf-8",errors="strict"),object_pairs_hook=unique_pairs,
                     parse_constant=nonfinite,parse_float=finite_float)
    require(type(value) is dict and all(isinstance(value.get(key),list) and value[key] and
        all(type(row) is dict for row in value[key]) for key in GRAPH_ARRAYS),"wrong aquery JSON envelope")
    return value


def query(work, target, info, evidence, prefix):
    stage("aquery")
    run=bazel(work,"aquery",target,"--include_artifacts","--include_commandline","--include_param_files",
              "--output=jsonproto",cap=MAX_GRAPH,split=True)
    receipt(evidence/(prefix+"-aquery-stdio.json"),dict(info,**output_shape(run)))
    return query_value(run),sha(run.stdout)


def query_controls():
    raw=(json.dumps({k:[{}] for k in GRAPH_ARRAYS},separators=(",",":"))+"\n").encode()
    positive=SimpleNamespace(returncode=0,stdout=raw,stderr=b"INFO: Invocation ID: 5bb286a6-887e-4985-82da-a1634e38c6df\n")
    require(query_value(positive)=={k:[{}] for k in GRAPH_ARRAYS},"wrong framing positive")
    bad=(
        (1,raw,b""),(0,b"",b""),(0,raw+raw,b""),
        (0,b"INFO: unexpected\n"+raw,b""),(0,raw.rstrip()[:-1],b""),
        (0,raw.replace(b'"actions":[{}]',b'"actions":[{}],"actions":[{}]',1),b""),
        (0,raw.replace(b"{}",b'{"x":NaN}',1),b""),(0,raw.replace(b"{}",b'{"x":1e309}',1),b""),
        (0,b"[]",b""),(0,raw.replace(b'"actions":[{}]',b'"actions":[]',1),b""),
        (0,raw.replace(b'"actions":[{}]',b'"actions":[1]',1),b""),
        (0,b"\xff"+raw,b""),(0,raw,b"\xff"),(0,raw,b"INFO: fatal unexpected\n"),
        (0,raw,b"[1 / 9] ERROR: unrelated\n"),(0,raw,b"INFO: \r\n"),(0,raw,b"INFO: \x1b[0m\n"),
    )
    require(len(bad)==len(set(bad))==17,"wrong framing control inventory")
    for status,out,err in bad:
        try:
            query_value(SimpleNamespace(returncode=status,stdout=out,stderr=err))
        except (AssertionError,ValueError,UnicodeError):
            pass
        else:
            raise AssertionError("corrupt actual aquery framing accepted")
    return len(bad)


def graph_receipt(work, mode, evidence, prefix, info, source, controls=False):
    target = ("deps(set(//:"+ROOT+" //:"+TEST+"))") if mode=="native" else "deps(//:"+FIXTURE+")"
    actual,digest=query(work,target,info,evidence,prefix)
    stage("graph-association")
    report=graph.checked(actual,mode)
    report["controls"]=graph.run_controls(actual,mode,report) if controls else []
    report.update(info,raw_graph_sha256=digest,source_sha256=source["sha256"])
    receipt(evidence/(prefix+"-graph.json"),report)
    return report


def proof_paths(report):
    d=report["directory"]
    lib=d+"/"+(ROOT if report["mode"]=="native" else "external/"+ROOT+"+/"+ROOT)
    paths=[lib+x for x in (".rti",".rtc",".rtb",".rtg",".contracts",".theorem",".typing",".tests.theorem")]
    if report["mode"]=="native":
        paths.extend(lib+x for x in (".tests.rti",".tests.rtc",".tests.rtb",".tests.rtg",".tests.contracts",".tests.linked-theorem"))
        paths.extend(d+"/"+x for x in (TEST+".sh",ROOT+".tests.test-list"))
    else:
        paths.extend(d+"/"+FIXTURE+x for x in (".rtb",".rtg",".theorem"))
    # Source graph already selected all mandatory producer families.
    products={x for row in report["records"].values() for x in row["outputs"]}
    require(set(paths)<=products,"materialized proof path absent from actual selected graph")
    return paths


def physical_proofs(work, report):
    d=report["directory"]
    records={}
    for path in proof_paths(report):
        relative=Path(path.removeprefix(d+"/"))
        data,_=material.leaf(work/d/relative.parent,work/"bazel-bin"/relative.parent,relative.name,MAX_GRAPH)
        require(bool(data),"empty required selected proof or compiler output")
        records[path]={"sha256":sha(data),"bytes":len(data)}
    return records


def verify_consumer(path,work,report,approved):
    root,alias=work/report["directory"],work/"bazel-bin"
    require(path==root/FIXTURE and path.is_file() and not path.is_symlink()
            and root.resolve(strict=True)==alias.resolve(strict=True),"wrong verified external executable path")
    data,inode=material.leaf(root,alias,FIXTURE,material.MAX_ELF,executable=True)
    require(data.startswith(b"\x7fELF\x02\x01") and len(data)==approved["bytes"]
            and sha(data)==approved["verdict_sha256"]==approved["published_sha256"]
            and approved["exact_distinct_inodes"] is True and approved["ledger_count"]==0,
            "wrong verified external executable identity")
    return inode,sha(data)


def consumer_controls(path,work,report,approved):
    verified=verify_consumer(path,work,report,approved)
    wrong=dict(approved,published_sha256="0"*64)
    tests=((path.with_name(FIXTURE+".verdict"),approved),(path.with_name("absent-executable"),approved),
           (path,wrong),(path,dict(approved,bytes=approved["bytes"]+1)))
    for candidate,facts in tests:
        try:
            verify_consumer(candidate,work,report,facts)
        except AssertionError:
            pass
        else:
            raise AssertionError("stale external executable accepted")
    require(verify_consumer(path,work,report,approved)==verified,"actual external executable changed")
    return len(tests)


def material_controls(work,report):
    # Plant actual verified bytes at two regular but distinct inodes and a
    # symlink leaf. No mutation to the actual Bazel build or executable.
    d=report["directory"]
    name=graph.OWNER[report["mode"]][0]
    payload,_=material.leaf(work/d,work/"bazel-bin",name,material.MAX_ELF)
    require(bool(payload),"missing real physical control anchor")
    with tempfile.TemporaryDirectory(prefix="protected-flow-material-") as tmp:
        tmp=Path(tmp)
        root,alias=tmp/"root",tmp/"alias"
        root.mkdir()
        (root/"image").write_bytes(payload)
        alias.symlink_to(root,target_is_directory=True)
        require(material.leaf(root,alias,"image",material.MAX_ELF)[0]==payload,"exact alias fixture rejected")
        distinct=tmp/"distinct"
        distinct.mkdir()
        (distinct/"image").write_bytes(payload)
        (root/"linked").symlink_to(root/"image")
        cases=((root,distinct,"image"),(root,alias,"linked"),(root,alias,"missing"))
        for left,right,leaf in cases:
            try:
                material.leaf(left,right,leaf,material.MAX_ELF)
            except AssertionError:
                pass
            else:
                raise AssertionError("corrupt materialized source identity accepted")
        return len(cases)


def publication_stamp(work,report):
    root,alias=work/report["directory"],work/"bazel-bin"
    require(root.resolve(strict=True)==alias.resolve(strict=True),"wrong configured publication alias")
    names=[x for target in graph.OWNER[report["mode"]] for x in (target,target+".verdict")]
    if report["mode"]=="native":
        names.extend((TEST+".sh",ROOT+".tests.test-list"))
    result={}
    for name in names:
        data,inode=material.leaf(root,alias,name,material.MAX_ELF)
        result[name]=(sha(data),inode)
    for target in graph.OWNER[report["mode"]]:
        ledger=root/(target+".verdict.axioms")
        require(not ledger.is_symlink(),"wrong axiom ledger identity")
        if ledger.exists():
            data,inode=material.leaf(root,alias,ledger.name,4096)
            require(data==b"","unexpected axiom ledger")
            result[ledger.name]=(sha(data),inode)
    return result


def materialize(work, mode, report, evidence, prefix, info, upstream, controls):
    d=report["directory"]
    paths=[d+"/"+graph.RATTLE+"/rattle"]+proof_paths(report)
    for v in report["verdicts"]:
        paths.extend((v,v.removesuffix(".verdict")))
    download="--remote_download_regex=^(?:"+"|".join(re.escape(x) for x in sorted(set(paths)))+")$"
    targets=["//:"+x for x in graph.OWNER[mode]]
    if mode=="native":
        targets+=["//:"+ROOT,"//:"+TEST]
    stage("proof-publication")
    build=bazel(work,"build",download,*targets)
    receipt(evidence/(prefix+"-build-stdio.json"),dict(info,**output_shape(build)))
    require(build.returncode==0 and not build.stderr,"actual proof/publication build failed")
    text=build.stdout.decode("utf-8",errors="strict")
    require(len(re.findall(r"(?m)^INFO: Build completed successfully, [0-9]+ total actions?$",text))==1
            and not any(logs.BROKEN.search(x) for x in text.split("\n")),"wrong actual successful build terminal")
    record={}
    stage("materialized-identity")
    execution,install=located(work)
    binding=identity.physical(work,report,execution,install,upstream,graph.pins.CALL_TABLE_SHA256)
    receipt(evidence/(prefix+"-physical-source.json"),dict(info,source_sha256=report["source_sha256"],**binding))
    record["proof_bytes"]=physical_proofs(work,report)
    before=publication_stamp(work,report)
    # This verifies the actual verdict/publication before direct plain IDs.
    record["materialized"]=material.validate(work,report,controls)
    require(publication_stamp(work,report)==before,"verified publication changed during native admission")
    record["physical_controls"]=material_controls(work,report) if controls else 0
    if mode=="native":
        stage("native-execution")
        test=bazel(work,"test",download,"--nocache_test_results","--test_output=all","//:"+TEST)
        receipt(evidence/(prefix+"-native-stdio.json"),dict(info,**output_shape(test)))
        actual=logs.require_native(text_run(test),graph.TEST_NAMES)
        require(publication_stamp(work,report)==before,"verified native publication changed during actual test")
        record["native_test_names"]=sorted(actual)
        record["native_log_controls"]=logs.native_controls(text_run(test),graph.TEST_NAMES) if controls else 0
    if mode=="consumer":
        stage("external-consumer")
        path=work/d/FIXTURE
        approved=record["materialized"][FIXTURE]
        before=verify_consumer(path,work,report,approved)
        actual=oracle.execute(path)
        require(verify_consumer(path,work,report,approved)==before,"external executable changed during oracle")
        record.update(oracle_rows=len(oracle.EXPECTED),oracle_output_sha256=sha(actual[1]),
                      oracle_controls=oracle.controls(*actual) if controls else 0,
                      executable_controls=consumer_controls(path,work,report,approved) if controls else 0)
    record.update(info,stage=prefix,mode=mode,source_sha256=report["source_sha256"],
                  raw_graph_sha256=report["raw_graph_sha256"],build_log_sha256=sha(build.stdout),
                  physical_source_sha256=sha(json.dumps(binding,sort_keys=True,separators=(",",":")).encode()))
    receipt(evidence/(prefix+"-materialized.json"),record)
    return record


def positive(work, evidence, prefix, info, source, upstream, controls=False):
    result={}
    for mode,directory in (("native",work),("consumer",work/"consumer")):
        name=prefix+"-"+mode
        report=graph_receipt(directory,mode,evidence,name,info,source,controls)
        result[mode]=materialize(directory,mode,report,evidence,name,info,upstream,controls)
    return result


def exact_negative_positives(work,evidence,info,rows,baseline):
    directory=work/"consumer"
    execution,_=located(directory)
    receipts=[]
    for name in graph.NEGATIVES:
        stage("negative-graph")
        actual,digest=query(directory,"deps(set(//:"+FIXTURE+" //:negative_"+name+"))",
                            info,evidence,"negative-"+name)
        selected=graph.negative_body(actual,name)
        controls=graph.negative_controls(actual,name,selected)
        require(len(controls)==4,"wrong negative graph control inventory")
        source=directory/"negative"/(name+".rt")
        original=identity.regular(source)[0]
        require(sha(original)==rows[PREFIX+"tests/"+name+".rt"]["sha256"] and
                (execution/"negative"/(name+".rt")).samefile(source),"wrong actual negative source bytes")
        hashes={}
        for path in selected["inputs"]:
            leaf=execution/path
            data,_=identity.regular(leaf.resolve(strict=True))
            hashes[path]=sha(data)
        require(hashes[selected["inputs"][0]]==identity.COMPILER,"wrong actual negative compiler bytes")
        for path,digest_value in hashes.items():
            previous=baseline["consumer"]["proof_bytes"].get(path)
            if previous is not None:
                require(previous["sha256"]==digest_value,"negative compile detached from materialized positive")
        outputs=[execution/p for p in selected["outputs"]]
        require(not any(p.exists() or p.is_symlink() for p in outputs),"stale negative compiler output")
        fixed=negative.repaired(name,original.decode("utf-8",errors="strict")).encode()
        require(fixed!=original,"wrong negative repaired source")
        try:
            stage("negative-compile")
            run=capture(selected["words"],execution,cap=65536,timeout=300,env=FIXED|graph.MALLOC)
            receipt(evidence/("negative-"+name+"-compile-stdio.json"),dict(info,**output_shape(run)))
            require(not any(p.exists() or p.is_symlink() for p in outputs),"negative compiler left output")
            accepted=negative.validate(text_run(run),name,original.decode())
            corrupted=negative.controls(text_run(run),name,original.decode())
            source.write_bytes(fixed)
            require((execution/"negative"/(name+".rt")).samefile(source),"repaired negative source detached")
            stage("negative-repaired-compile")
            repaired=capture(selected["words"],execution,cap=65536,timeout=300,env=FIXED|graph.MALLOC)
            receipt(evidence/("negative-"+name+"-repaired-stdio.json"),dict(info,**output_shape(repaired)))
            require(repaired.returncode==0 and not repaired.stdout and not repaired.stderr,
                    "repaired exact negative fixture did not compile")
            output_hashes={}
            for path,leaf in zip(selected["outputs"],outputs):
                data,_=identity.regular(leaf)
                require(bool(data),"missing repaired negative compiler output")
                output_hashes[path]=sha(data)
            receipts.append(dict(info,name=name,source_sha256=sha(original),raw_graph_sha256=digest,
                body=selected["body"],input_hashes=hashes,diagnostic=accepted,corrupt_controls=corrupted,
                graph_controls=controls,repaired_source_sha256=sha(fixed),repaired_output_sha256=output_hashes))
        finally:
            source.write_bytes(original)
            for path in outputs:
                if path.exists() or path.is_symlink():
                    path.unlink()
        for path,old in hashes.items():
            require(sha(identity.regular((execution/path).resolve(strict=True))[0])==old,
                    "negative compile source or dependency changed")
    require(len(receipts)==2,"wrong negative misuse inventory")
    receipt(evidence/"negative-type-boundaries.json",dict(info,results=receipts))


def mutate(source, row):
    function=row["goal"]
    matches=list(re.finditer(r"(?m)^pub\(super\) fn "+re.escape(function)+r"\(",source))
    require(len(matches)==1,"wrong exact scalar declaration")
    start=matches[0].start()
    next_decl=source.find("\n#[total]\n",start)
    end=len(source) if next_decl<0 else next_decl
    body=re.search(r"(?m)^\{",source[start:end])
    require(body is not None,"missing exact scalar body")
    start+=body.start()
    original=source[start:end]
    old,new=row["old"],row["new"]
    require(old!=new and original.count(old)==1 and source.count(old)==1,
            "wrong exact singleton scalar mutation")
    return source[:start]+original.replace(old,new,1)+source[end:]


def mutations(work,evidence,info,rows,baseline,upstream):
    pristine=identity.regular(work/POLICY)[0]
    plan=json.loads(identity.regular(work/"ci/mutations.json")[0].decode("utf-8"))
    variants,equivalents=plan["variants"],plan["equivalents"]
    declarations=re.findall(r"(?m)^pub\(super\) fn ([a-z0-9_]+)\(",pristine.decode())
    require(plan["schema"]==1 and plan["path"]==POLICY and
            len(variants)==len(declarations)==13 and [r["goal"] for r in variants]==declarations and
            len(equivalents)==2 and len({r["goal"] for r in equivalents})==2,
            "wrong exact scalar mutation inventory")
    for row in variants:
        require(ROOT+"::tests::"+row["named_native"] in graph.TEST_NAMES,"wrong named scalar witness")
    records=[]
    for row in variants:
        name=row["goal"]
        changed=mutate(pristine.decode(),row).encode()
        require(changed!=pristine,"scalar mutation did not change")
        (work/POLICY).write_bytes(changed)
        try:
            source=snapshot_receipt(work,rows,sha(changed))
            report=graph_receipt(work,"native",evidence,"mutation-"+name,info,source)
            # Verify the same actual source/graph/installed compiler before
            # executing the mutated ordinary and native theorem owners.
            execution,install=located(work)
            binding=identity.physical(work,report,execution,install,upstream,graph.pins.CALL_TABLE_SHA256)
            receipt(evidence/("mutation-"+name+"-physical-source.json"),dict(info,source_sha256=source["sha256"],**binding))
            stage("mutation-theorem")
            run=bazel(work,"build","--keep_going","//:"+ROOT)
            receipt(evidence/("mutation-"+name+"-stdio.json"),dict(info,**output_shape(run)))
            stage("mutation-owner-validation")
            try:
                owners=logs.require_mutation(text_run(run),name,changed.decode())
                stage("mutation-log-controls")
                corrupt=logs.mutation_controls(text_run(run),name,changed.decode())
            except Exception as error:
                # The actual failure is still a failure. Only finite
                # safe categories and record identities leave the runner.
                shape=logs.mutation_failure_shape(run,name,changed.decode(),error)
                receipt(evidence/("mutation-"+name+"-failure-shape.json"),
                    dict(info,goal=name,raw_graph_sha256=report["raw_graph_sha256"],
                         actual_log_sha256=sha(run.stdout),failed_stage=STAGE,shape=shape))
                raise AssertionError("strict mutation validation or log control refused") from None
            checks=logs.mutation_reporter_controls(run,name,changed.decode())
            accepted=dict(info,goal=name,source_sha256=sha(changed),raw_graph_sha256=report["raw_graph_sha256"],
                actual_log_sha256=sha(run.stdout),native_witness=row["named_native"],owners=owners,
                corrupt_controls=corrupt,projection_controls=checks)
            # A later refusal cannot erase earlier individually verified
            # dual-owner mutations. Final aggregate remains mandatory.
            receipt(evidence/("mutation-"+name+"-verified.json"),accepted)
            records.append(accepted)
        finally:
            (work/POLICY).write_bytes(pristine)
    require(len(records)==13,"wrong actual dual-owner mutation receipt count")
    receipt(evidence/"mutation-receipts.json",dict(info,results=records))
    for row in equivalents:
        changed=mutate(pristine.decode(),row).encode()
        (work/POLICY).write_bytes(changed)
        try:
            source=snapshot_receipt(work,rows,sha(changed))
            positive(work,evidence,"equivalent-"+row["goal"],info,source,upstream)
        finally:
            (work/POLICY).write_bytes(pristine)
    source=snapshot_receipt(work,rows)
    restored=positive(work,evidence,"restored",info,source,upstream)
    for mode in ("native","consumer"):
        require(baseline[mode]["source_sha256"]==restored[mode]["source_sha256"] and
                baseline[mode]["materialized"]==restored[mode]["materialized"] and
                baseline[mode]["proof_bytes"]==restored[mode]["proof_bytes"],
                "restored exact proof/publication evidence differs")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("part",choices=("positive","mutations"))
    parser.add_argument("evidence",type=Path)
    args=parser.parse_args()
    evidence=args.evidence.resolve()
    evidence.mkdir(parents=True,exist_ok=False)
    info={}
    try:
        info=labels()
        rows=tracked(info)
        receipt(evidence/"source.json",dict(info,files=rows,part=args.part))
        stage("pinned-tools")
        upstream=identity.root_from_setup()
        with tempfile.TemporaryDirectory(prefix="protected-flow-") as tmp:
            work=Path(tmp)
            snapshot(work,rows)
            source=snapshot_receipt(work,rows)
            prepare(work,upstream)
            prepare(work/"consumer",upstream)
            pristine=identity.regular(work/POLICY)[0]
            try:
                if args.part=="positive":
                    receipt(evidence/"aquery-framing-controls.json",dict(info,count=query_controls()))
                baseline=positive(work,evidence,"baseline",info,source,upstream,args.part=="positive")
                if args.part=="positive":
                    exact_negative_positives(work,evidence,info,rows,baseline)
                    require(snapshot_receipt(work,rows)==source,"restored exact consumer source mismatch")
                    # Re-run the exact independently configured consumer
                    # after compile-only misuse/repaired controls.
                    restored=positive(work,evidence,"negative-restored",info,source,upstream)
                    for mode in ("native","consumer"):
                        require(baseline[mode]["proof_bytes"]==restored[mode]["proof_bytes"],
                                "restored compile-only proof output changed")
                        # Controls are stage-local, not part of executable identity.
                        a,b=baseline[mode]["materialized"],restored[mode]["materialized"]
                        require({k:v for k,v in a.items() if k!="native"}=={k:v for k,v in b.items() if k!="native"},
                                "restored compile-only executable changed")
                        if mode=="native":
                            require({k:v for k,v in a["native"].items() if k!="test_list_controls"}==
                                    {k:v for k,v in b["native"].items() if k!="test_list_controls"},
                                    "restored native runner/list identity changed")
                else:
                    mutations(work,evidence,info,rows,baseline,upstream)
                require(snapshot_receipt(work,rows)==source and tracked(info)==rows,
                        "restored candidate source mismatch")
            finally:
                (work/POLICY).write_bytes(pristine)
                for directory in (work/"consumer",work):
                    result=capture(["bazel","shutdown"],directory,cap=16384,timeout=120)
                    require(result.returncode==0,"hosted isolated Bazel cleanup failed")
        receipt(evidence/"complete.json",dict(info,part=args.part,complete=True,scope="pure-protected-flow"))
        print("Exact protected-flow verification complete: "+args.part,flush=True)
    except Exception as error:
        # No raw exception message, traceback, paths, command or environment.
        receipt(evidence/"refused.json",dict(info,part=args.part,stage=STAGE,kind=type(error).__name__))
        raise SystemExit("Protected-flow verification refused at "+STAGE) from None


if __name__=="__main__":
    main()
