#!/usr/bin/env python3
"""Exact optional A3 native status owner. GitHub-hosted CI only.

Source snapshots and physical graph/ELF receipts are required; no raw
compiler/SQL/token/credential text leaves the private runner. The
advanced ignored test is admitted only by the actual test-list and
materialized direct native harness. No production route or benchmark.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile
from types import ModuleType,SimpleNamespace

HERE=Path(__file__).resolve().parent
REPO=HERE.parent.parent.parent
ROOT="atuin_protected_record_owner"
NAME="atuin-protected-record-owner"
TEST="protected_record_owner_test"
FIXTURE="status_owner_fixture"
FORGE="tests/negative_forge.rt"
POLICY="src/policy.rt"
PIN="3237c1496bb7566637d2bacf51c67d8c984d4e56"
FANG_PIN="e1edd7c45efb0979cbbcb20b659db88fbc29efbc"
BASE="7cff203ec98ef5c6627e60f16e53ca06e64a5491"
# All other entries, paths and modes must match the reviewed base.
CODEC_DELTA={
    "MODULE.bazel":("7b09c45a4d797e74fa321286641b4a83639ebf19","f49d859419f59303848cacd58f7418af697e5ae9"),
    "README.md":("366619d139af18781795e919100579387e09fe7d","65de0ad488f6051fcbf5ac095b3bfd192088f2e1"),
    "fixtures/check-native-query-evidence.py":("b930b55d8deb19e0f05e8ac752641592665dc4a9","1645d1ace3ab8ec64e670967e281c30695f46a3a"),
    "src/lib.rt":("02998409fc01c2895b7cc2a67f67d56a9208d9e6","b85278cd542e2eacea3ef5cbcb47e5da927ba1e3"),
    "src/status_query.rt":("0da473623f6a4e5008cee664f98451bb4d2aec8e","70f2c1d25852d16972cb68f31d16e512c60077df"),
    "src/tests.rt":("534804cfdfb9b505cf7387312688d4dbe58beb76","83ef4dd6632a1ec0716b366f35f0d247dc19f1e8"),
}
COMPILER="f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"
RUNNER_SHA="cc9234934ca299099b11badacbebc1a77a7721613fcb1aeb4ab3246d301c4ec2"
PINS={"flow_logs":"61f99f6bf31e4f3f6443d7d2f5205a271b9257497bc3bcebf6020724915141d5","specialized_logs":"aa5f1f13e91ed7f8a7d2420801a14a4a59848bbb37a6e47704c202793eda717f",
      "store_hosted":"59d03f3a70096f4565069b15fbd4f21b10c1f685d54032d208987c9cde9b7e40",
      "store_logs":"9ef209855b4e6d308a55e6ded89bc6d10fa5d5b0915ab1b3b454bb958ef5913b",
      "store_material":"f10ff45acec4518174ccfad6e8e51fd36b98e8e4808941c20c3c42f924d36207",
      "shared_material":"2d6b4714139d9f6c0968c1a1f12bd63b134cc72bdc3cf30886879c799761bc49"}
POSITIVE_QUERY="deps(set(//:"+ROOT+" //:"+TEST+" //:"+FIXTURE+"))"
NEGATIVE_QUERY="deps(set(//:"+FIXTURE+" //:negative_forge))"
NIGHTLY_CHANNEL="--@rules_rust//rust/toolchain/channel=nightly"
NIGHTLY_VERSION="nightly/2026-08-15"
NIGHTLY_MODULE_SHA256="9294e2ff2263a3753ae2dfb37c1cf724f181815e3e1cf0bfd93e2fa4570be96b"
FANG_STORE_BAZELRC_SHA256="f67f43de18c792790e5810ea5ad72539c2eb1e4d22ad9d8408e05f3caa4a352f"
FLAGS=("--trim_test_configuration=false","--nocache_test_results","--test_output=all",
       "--flaky_test_attempts=1","--runs_per_test=1","--test_sharding_strategy=disabled")
SAFE_PATH="/usr/local/bin:/usr/bin:/bin"
STAGE="identity"
EVIDENCE=None
GRAPH=PHYSICAL=FANG=UPSTREAM=CALL_TABLE=SHARED=MATERIAL=LOGS=STORE_LOGS=HELPER=LABELS=PART=PROVIDER=ENV=CODEC_ROWS=BUILD_LEDGER=None


def require(ok,reason):
    if not ok:
        raise AssertionError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def stage(value):
    global STAGE
    require(re.fullmatch(r"[a-z0-9-]{1,60}",value) is not None,"wrong fixed stage")
    STAGE=value


def regular(path,maximum):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and 0<info.st_size<=maximum,
            "wrong exact regular source")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        actual=os.fstat(fd)
        require(stat.S_ISREG(actual.st_mode) and (actual.st_dev,actual.st_ino,actual.st_size)==
                (info.st_dev,info.st_ino,info.st_size),"changed opened leaf")
        with os.fdopen(fd,"rb",closefd=False) as read:
            data=read.read(maximum+1)
        final=os.fstat(fd)
        require(len(data)==info.st_size and (actual.st_dev,actual.st_ino,actual.st_size,actual.st_mtime_ns,actual.st_ctime_ns)==
                (final.st_dev,final.st_ino,final.st_size,final.st_mtime_ns,final.st_ctime_ns),
                "changed bounded regular leaf")
        require(path.lstat().st_ino==actual.st_ino,"changed final leaf identity")
        return data,info
    finally:
        os.close(fd)


def fixed_pin_shape(pins,commits,tools):
    keys={"flow_logs","specialized_logs","store_hosted","store_logs","store_material","shared_material"}
    require(type(pins) is dict and set(pins)==keys and
            all(type(value) is str and re.fullmatch(r"[0-9a-f]{64}",value) for value in pins.values()) and
            type(commits) is tuple and len(commits)==3 and
            all(type(value) is str and re.fullmatch(r"[0-9a-f]{40}",value) for value in commits) and
            type(tools) is tuple and len(tools)==2 and
            all(type(value) is str and re.fullmatch(r"[0-9a-f]{64}",value) for value in tools),
            "wrong exact fixed source/tool pin shape")


def fixed_pin_controls():
    commits=(PIN,FANG_PIN,BASE)
    tools=(COMPILER,RUNNER_SHA)
    fixed_pin_shape(PINS,commits,tools)
    missing={key:value for key,value in PINS.items() if key!="store_material"}
    before=PINS["store_material"]
    variants=((missing,commits,tools),(dict(PINS,unknown="0"*64),commits,tools),
        (dict(PINS,store_material=before[:-12]),commits,tools),
        (dict(PINS,store_material=before+"0"),commits,tools),
        (dict(PINS,store_material=before.upper()),commits,tools),
        (dict(PINS,store_material="g"+before[1:]),commits,tools),
        (dict(PINS,store_material=0),commits,tools),
        (PINS,(PIN[:-1],FANG_PIN,BASE),tools),
        (PINS,commits,(COMPILER[:-1],RUNNER_SHA)))
    for pins,changed_commits,changed_tools in variants:
        require((pins,changed_commits,changed_tools)!=(PINS,commits,tools),"no-op fixed source pin control")
        try:
            fixed_pin_shape(pins,changed_commits,changed_tools)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt fixed source pin shape accepted")
    fixed_pin_shape(PINS,commits,tools)
    return len(variants)


def exact_module(name,path,wanted=None):
    raw,_=regular(path,1024*1024)
    if wanted is not None:
        require(type(wanted) is str and re.fullmatch(r"[0-9a-f]{64}",wanted) and sha(raw)==wanted,
                "changed reviewed helper source")
    spec=importlib.util.spec_from_file_location(name,path)
    require(spec is not None and spec.loader is not None,"missing exact module loader")
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def logs_module():
    path=REPO/"packages/atuin-protected-auth-flow/ci/check_logs.py"
    data,_=regular(path,65536)
    require(sha(data)==PINS["flow_logs"],"changed exact reviewed flow logs")
    updated=data.replace(b"atuin_protected_auth_flow",b"atuin_protected_record_owner").replace(b"protected_flow_test",b"protected_record_owner_test")
    require(sha(updated)==PINS["specialized_logs"],"wrong exact log-name specialization")
    obj=ModuleType("native_owner_logs")
    exec(compile(updated,str(path),"exec"),obj.__dict__)
    return obj


def receipt(name,obj):
    require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}\.json",name) is not None,"wrong safe evidence name")
    path=EVIDENCE/name
    data=(json.dumps(obj,sort_keys=True,indent=2)+"\n").encode()
    require(len(data)<=32*1024*1024,"bounded sanitized evidence exceeded")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as file:
        file.write(data)


def capture(argv,work,limit=64*1024*1024,timeout=3600,env=None,separate=False):
    # Bounded concurrent pipes, not a process-wide file-size cap on
    # Bazel's real outputs or compiler proof artifacts. On overflow/
    # timeout the run fails closed without retaining any raw stream.
    import selectors
    import time
    proc=subprocess.Popen(argv,cwd=work,stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if separate else subprocess.STDOUT,
        stdin=subprocess.DEVNULL,env=env)
    data={1:bytearray(),2:bytearray()}
    deadline=time.monotonic()+timeout
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout,selectors.EVENT_READ,1)
            if separate:
                selector.register(proc.stderr,selectors.EVENT_READ,2)
            while selector.get_map():
                remaining=deadline-time.monotonic()
                require(remaining>0,"bounded hosted command timeout")
                for key,_ in selector.select(min(remaining,1)):
                    chunk=os.read(key.fd,65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    data[key.data].extend(chunk)
                    require(len(data[key.data])<=limit,"bounded hosted output exceeded")
        code=proc.wait(timeout=max(1,deadline-time.monotonic()))
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        proc.stdout.close()
        if separate:
            proc.stderr.close()
    return SimpleNamespace(returncode=code,stdout=bytes(data[1]),stderr=bytes(data[2]))


def git(root,*args):
    run=capture(["git","-C",str(root),*args],root,limit=32*1024*1024,timeout=60,env=ENV,separate=True)
    require(run.returncode==0 and not run.stderr,"wrong exact Git identity transaction")
    return run.stdout


def labels():
    require(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and os.environ.get("RUNNER_OS")=="Linux" and
            os.environ.get("GITHUB_ACTIONS")=="true","wrong isolated hosted runner")
    head=os.environ.get("ATUIN_HEAD","")
    base=os.environ.get("ATUIN_BASE","")
    run=os.environ.get("GITHUB_RUN_ID","")
    attempt=os.environ.get("GITHUB_RUN_ATTEMPT","")
    event=os.environ.get("GITHUB_EVENT_NAME")
    require(event in ("pull_request","push","workflow_dispatch") and
            base==(head if event=="workflow_dispatch" else BASE) and
            re.fullmatch(r"[0-9a-f]{40}",head) and
            re.fullmatch(r"[1-9][0-9]{0,19}",run) and re.fullmatch(r"[1-9][0-9]{0,7}",attempt),
            "wrong exact run source identifiers")
    require(git(REPO,"rev-parse","HEAD")==head.encode()+b"\n" and
            git(REPO,"rev-parse",BASE+"^{commit}")==BASE.encode()+b"\n" and
            git(REPO,"merge-base",BASE,head)==BASE.encode()+b"\n" and
            git(REPO,"diff","--exit-code","HEAD","--")==b"","wrong clean actual checkout/base")
    tree=git(REPO,"rev-parse","HEAD^{tree}").decode("ascii").strip()
    require(re.fullmatch(r"[0-9a-f]{40}",tree),"wrong exact Git tree shape")
    return {"head":head,"base":base,"tree":tree,"run_id":run,"run_attempt":attempt,"provider":PROVIDER,"part":PART}


def codec_roster(prior):
    require(len(prior)==19,"wrong codec base roster")
    expected=prior.copy()
    for path,(before,after) in CODEC_DELTA.items():
        require(prior.get(path)==("100644","blob",before),"wrong codec base leaf")
        expected[path]=("100644","blob",after)
    return expected


def check_codec(prior,codec):
    require(codec==codec_roster(prior),"wrong exact candidate codec scope")


def codec_controls(prior,codec):
    check_codec(prior,codec)
    for path in codec:
        bad=codec.copy()
        mode,kind,digest=bad[path]
        for change in (("100755" if mode=="100644" else "100644",kind,digest),
                       (mode,kind,"0"*40),None):
            if change is None:
                del bad[path]
            else:
                bad[path]=change
            try:
                check_codec(prior,bad)
            except AssertionError:
                continue
            raise AssertionError("altered candidate codec roster accepted")


def source_rows(pins):
    require(pins["base"]==BASE and git(REPO,"rev-parse","HEAD:packages/atuin-record-codec")==
            pins["codec_tree"].encode()+b"\n","wrong exact candidate codec tree")
    raw=git(REPO,"ls-tree","-r","-z","--full-tree","HEAD","--","packages/"+NAME,
        "packages/atuin-record-codec")
    require(raw.endswith(b"\0"),"missing committed exact snapshot roster")
    rows={}
    for item in raw[:-1].split(b"\0"):
        meta,path=item.decode("utf-8").split("\t",1)
        mode,kind,digest=meta.split(" ")
        require(mode in ("100644","100755") and kind=="blob" and re.fullmatch(r"[0-9a-f]{40}",digest)
                and re.fullmatch(r"packages/[A-Za-z0-9_.+/-]+",path) and ".." not in path.split("/")
                and path not in rows,"wrong exact source roster")
        value,info=regular(REPO/path,16*1024*1024)
        require(blob(value)==digest and bool(info.st_mode&stat.S_IXUSR)==(mode=="100755"),
                "working source differs from committed identity")
        rows[path]=(mode,kind,digest)
    codec={path.removeprefix("packages/atuin-record-codec/"):row for path,row in rows.items()
           if path.startswith("packages/atuin-record-codec/")}
    prior=git(REPO,"ls-tree","-r","-z","--full-tree",BASE,"--","packages/atuin-record-codec")
    expected={}
    for line in prior[:-1].split(b"\0"):
        meta,path=line.decode("utf-8").split("\t",1)
        expected[path.removeprefix("packages/atuin-record-codec/")]=tuple(meta.split(" "))
    require(prior.endswith(b"\0"),"incomplete base codec roster")
    codec_controls(expected,codec)
    return rows,codec


def snapshot(location,rows):
    for path,(mode,kind,digest) in rows.items():
        data,_=regular(REPO/path,16*1024*1024)
        require(blob(data)==digest,"committed snapshot source changed")
        target=location/path
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open("xb") as file:
            file.write(data)
        target.chmod(0o755 if mode=="100755" else 0o644)
    return location/"packages"/NAME


def snapshot_sha(location,rows,policy=None):
    result=[]
    for path,(mode,kind,digest) in sorted(rows.items()):
        data,info=regular(location/path,16*1024*1024)
        expected=policy if path=="packages/"+NAME+"/"+POLICY and policy is not None else None
        require((sha(data)==expected if expected is not None else blob(data)==digest) and
                bool(info.st_mode&stat.S_IXUSR)==(mode=="100755"),"snapshot changed outside exact selected input")
        result.append((path,mode,sha(data)))
    return sha(json.dumps(result,separators=(",",":")).encode())


def bazel_args(action):
    root,roles=FANG[0],PHYSICAL.FANG_ROLES
    overrides=["--override_module="+name+"="+str(root/relative) for name,relative in roles.items()]
    return ["bazel",action,"--override_module=rattle="+str(UPSTREAM[0]),*overrides,
            "--@fang_openssl_backend//:mode="+PROVIDER,"--sandbox_default_allow_network=false","--strip=never",
            "--color=no","--curses=no",NIGHTLY_CHANNEL,*FLAGS]


def require_nightly_channel(action,argv):
    # The pinned foreign toolchain contains only a nightly configuration.
    # rules_rust 0.74.0 defaults this setting to stable unless selected.
    # Every actual aquery, build and test must use the same fixed channel.
    require(action in ("aquery","build","test") and argv[:2]==["bazel",action] and
        [arg for arg in argv[2:] if "rust/toolchain/channel" in arg]==[NIGHTLY_CHANNEL],
        "wrong exact pinned nightly toolchain selection")


def nightly_channel_controls(work):
    manifest,_=regular(work/"MODULE.bazel",16384)
    reference,_=regular(FANG[0]/"packages/fang-session-store/.bazelrc",256)
    require(sha(manifest)==NIGHTLY_MODULE_SHA256 and
        manifest.count(b'    versions = ["nightly/2026-08-15"],\n')==1 and
        sha(reference)==FANG_STORE_BAZELRC_SHA256 and reference==b"build "+NIGHTLY_CHANNEL.encode("ascii")+b"\n",
        "wrong exact pinned nightly module and proven Fang channel source")
    actions=("aquery","build","test")
    checked={}
    rejected=0
    for action in actions:
        argv=bazel_args(action)
        require_nightly_channel(action,argv)
        selected=argv.index(NIGHTLY_CHANNEL)
        bare=argv[:selected]+argv[selected+1:]
        variants=(bare,argv+[NIGHTLY_CHANNEL],
            bare+[NIGHTLY_CHANNEL.removesuffix("nightly")+"stable"],
            bare+[NIGHTLY_CHANNEL.removesuffix("nightly")+"beta"],
            bare+[NIGHTLY_CHANNEL.removesuffix("nightly")],
            argv+["--@@rules_rust+//rust/toolchain/channel=stable"],
            argv+["--@rules_rust//rust/toolchain/channel"])
        for changed in variants:
            require(changed!=argv,"no-op nightly toolchain control")
            try:
                require_nightly_channel(action,changed)
            except AssertionError:
                rejected+=1
            else:
                raise AssertionError("corrupt nightly toolchain selection accepted")
        require_nightly_channel(action,argv)
        checked[action]=NIGHTLY_CHANNEL
    return {"selected_release":NIGHTLY_VERSION,"root_module_sha256":sha(manifest),
        "pinned_fang_reference_bazelrc_sha256":sha(reference),
        "guarded_commands":checked,"refused_controls":rejected}


def bazel(work,action,*args,split=False):
    argv=[*bazel_args(action),*args]
    require_nightly_channel(action,argv)
    return capture(argv,work,limit=256*1024*1024 if action=="aquery" else 64*1024*1024,
                   timeout=3600,env=ENV,separate=split)


def info(work,key):
    require(key in ("execution_root","install_base","release"),"unknown exact Bazel info key")
    run=capture(["bazel","info",key,"--color=no","--curses=no"],work,limit=65536,timeout=60,env=ENV,separate=True)
    require(run.returncode==0 and run.stdout.count(b"\n")==1 and run.stdout.endswith(b"\n") and
        not any(STORE_LOGS.BROKEN.search(x) for x in run.stderr.decode("utf-8").split("\n")),
        "wrong exact Bazel info response")
    return run.stdout.decode("utf-8").removesuffix("\n")


# Diagnostic projection only. Never copy a matched raw token, raw path,
# URL, argv, free-form source text or exception message into evidence.
# Actual aquery admission remains the existing exact helper below.
AQUERY_DIAG_CAP=128*1024
AQUERY_DIAG_LINES=64
AQUERY_DIAG_LINE_CAP=2048
AQUERY_DIAG_FLAGS={
    "trim-test-configuration":"--trim_test_configuration","cache-test-results":"--nocache_test_results",
    "test-output":"--test_output","flaky-test-attempts":"--flaky_test_attempts",
    "runs-per-test":"--runs_per_test","test-sharding-strategy":"--test_sharding_strategy",
    "override-module":"--override_module","override-repository":"--override_repository",
    "provider-mode":"--@fang_openssl_backend//:mode","sandbox-network":"--sandbox_default_allow_network",
    "strip":"--strip","color":"--color","curses":"--curses",
    "rust-toolchain-channel":"--@rules_rust//rust/toolchain/channel",
    "include-artifacts":"--include_artifacts","include-commandline":"--include_commandline",
    "include-param-files":"--include_param_files","include-file-write":"--include_file_write_contents",
    "output":"--output",
}
AQUERY_DIAG_MODULES={
    "rattle":"rattle","fang":"fang","fang-uuid":"fang_uuid","fang-api-auth":"fang_api_auth",
    "fang-crypto":"fang_crypto","fang-session":"fang_session","fang-session-store":"fang_session_store",
    "fang-postgres":"fang_postgres","fang-postgres-secure":"fang_postgres_secure",
    "fang-tls-openssl":"fang_tls_openssl","fang-openssl-backend":"fang_openssl_backend",
    "atuin-codec":"atuin_record_codec","atuin-owner":ROOT,"rules-cc":"rules_cc","rules-rust":"rules_rust",
    "bazel-skylib":"bazel_skylib","platforms":"platforms","rules-shell":"rules_shell","bazel-tools":"bazel_tools",
    "call-table":"call_table","x86-model":"x86_model",
}
AQUERY_DIAG_TARGETS={
    "root":("//:"+ROOT,"//:"+ROOT+".tests"),
    "native":("//:"+TEST,"//:"+TEST+"_harness","//:"+TEST+"_io_harness",
        "//:"+TEST+"_harness_image","//:"+TEST+"_io_harness_image"),
    "consumer":("//:"+FIXTURE,"//:"+FIXTURE+".crate","//:"+FIXTURE+".tests","//:"+FIXTURE+"_image"),
    "negative":("//:negative_forge","//:negative_forge.crate","//:negative_forge.tests","//:negative_forge_image"),
    "provider-mode":("@fang_openssl_backend//:mode","@@fang_openssl_backend+//:mode"),
}
AQUERY_DIAG_PHRASES={
    "unrecognized-option":("unrecognized option","unrecognised option","unknown option","unrecognized command line option"),
    "invalid-option":("invalid option","error parsing option","invalid value","not a valid option","option requires"),
    "module-resolution":("error computing the main repository mapping","error computing single extension","module resolution","module discovery","error resolving module"),
    "module-not-found":("no such module","unknown module","module not found","not found in the module graph","not in the module graph","not a known module","not declared as a dependency"),
    "module-version":("module version","version conflict","multiple-version override","multiple versions"),
    "module-override":("override_module","override module","module override","local_path_override","git_override"),
    "module-file":("module.bazel","module file"),
    "repository-mapping":("repository mapping","main repository mapping","repository name","no repository visible"),
    "repository-fetch":("error fetching repository","repository rule","repository could not be resolved","external repository","repository not found"),
    "registry":("registry","bazel central registry"),
    "download":("failed to download","error downloading","download failed","downloader","http error"),
    "checksum":("checksum","sha256 mismatch","integrity check","hash mismatch"),
    "network":("connection refused","connection reset","certificate","timed out","unable to connect","unknown host"),
    "no-such-package":("no such package","error loading package","package not found"),
    "no-such-target":("no such target","target not declared in package","target not found"),
    "analysis-failure":("analysis of target","analysis failed","analysis of targets","analysis failure"),
    "load-failure":("failed to load","error loading","build file not found","cannot load","file not found"),
    "visibility":("not visible from","not a visible dependency","visibility error","not visible to"),
    "missing-file":("no such file or directory","does not exist","not found"),
    "query-syntax":("error evaluating query","syntax error","error parsing query","invalid query"),
    "serialization":("failed to serialize","error serializing","could not serialize"),
    "configuration":("configuration error","incompatible target","could not resolve toolchain"),
    "toolchain":("toolchain resolution","toolchain not found","no matching toolchain","toolchain type"),
    "starlark-fail":("error in fail","traceback (most recent call last)","error in rule"),
    "duplicate":("duplicate","are both crates named","already defined","already exists"),
    "foreign-axiom-scope":("adds foreign code to this program","axioms needs a path in it","axioms"+chr(96)+" needs a path in it"),
    "foreign-missing-shims":("a crate below this program calls foreign code",),
    "dependency-unproved":("a proved crate can't depend on","which isn't proved"),
    "dependency-unsliced":("a sliced crate can't depend on","which isn't sliced"),
    "proof-directory":("proofs/ and lemmas/ may have only .antt files",),
    "interrupted":("interrupted","terminated","timed out","timeout"),
}
AQUERY_DIAG_SOURCES={
    "owner-build":("/packages/atuin-protected-record-owner/BUILD.bazel",),
    "owner-module":("/packages/atuin-protected-record-owner/MODULE.bazel",),
    "codec-build":("/atuin_record_codec+/BUILD.bazel","/packages/atuin-record-codec/BUILD.bazel"),
    "codec-module":("/atuin_record_codec+/MODULE.bazel","/packages/atuin-record-codec/MODULE.bazel"),
    "fang-build":("/fang+/BUILD.bazel","/fang-reference/BUILD.bazel"),
    "fang-module":("/fang+/MODULE.bazel","/fang-reference/MODULE.bazel"),
    "rattle-module":("/rattle+/MODULE.bazel","/rattle/MODULE.bazel"),
    "rattle-rules":("/rattle+/bazel/rules.bzl","/rattle/bazel/rules.bzl"),
    "rattle-proofs":("/rattle+/bazel/proofs.bzl","/rattle/bazel/proofs.bzl"),
    "rattle-foreign":("/rattle+/bazel/foreign.bzl","/rattle/bazel/foreign.bzl"),
    "rattle-dev":("/rattle+/bazel/dev.bzl","/rattle/bazel/dev.bzl"),
    "rattle-limits":("/rattle+/bazel/limits.bzl","/rattle/bazel/limits.bzl"),
    "rattle-malloc":("/rattle+/bazel/malloc.bzl","/rattle/bazel/malloc.bzl"),
    "openssl-repository":("/fang_openssl_backend+/source_repository.bzl","/packages/fang-openssl-backend/source_repository.bzl"),
    "rules-rust-rustc":("/rules_rust+/rust/private/rustc.bzl",),
    "rules-rust-binary":("/rules_rust+/rust/private/rust.bzl",),
    "rules-rust-toolchain":("/rules_rust+/rust/toolchain.bzl","/rules_rust+/rust/private/toolchain.bzl"),
    "rules-rust-providers":("/rules_rust+/rust/private/providers.bzl",),
}
for _role,_module in AQUERY_DIAG_MODULES.items():
    if _module.startswith("fang_"):
        for _kind,_filename in (("build","BUILD.bazel"),("module","MODULE.bazel")):
            AQUERY_DIAG_SOURCES[_role+"-"+_kind]=("/"+_module+"+/"+_filename,
                "/packages/"+_module.replace("_","-")+"/"+_filename)
AQUERY_DIAG_FUNCTIONS={"<toplevel>","_above","_add_dev","_among","_antt_files","_binary_impl","_build_whole",
    "_check_axioms","_check_level","_check_names","_check_proofs_folder","_checked","_checked_logic_impl",
    "_collect_deps","_compile","_conditional_binary_impl","_create_rustc_action","_defaults","_dev_impl",
    "_export_files","_for_constants","_fuel_options","_get_linker_inputs","_get_toolchain","_harness","_hints",
    "_hosted_binary_impl","_identifier","_image_root_impl","_imports_impl","_in_package","_level_options","_library_below",
    "_library_impl","_link","_optimize","_processor","_profile","_prove","_prover_action","_publish","_resolve_toolchain",
    "_root","_rule_impl","_run_crate_step","_run_source_step","_run_step","_runtime_options","_rust_binary_impl",
    "_rust_library_impl","_rustc_action","_rustc_compile_action","_shims_impl","_sizes","_test_impl","_verdict",
    "_with_shims","_with_tests","antt_name","axiom_words","compile_shims","contracts_below","crate_name","crate_words",
    "foreign_info","if_io_tests","image_library","is_io_harness","is_library","limits_for","link_image","logic_for",
    "other","prove_and_compile","prove_crate","rattle_binary","rattle_exports","rattle_join","rattle_library",
    "rattle_logic","rattle_test","read_by_contracts","rustc_compile_action","selection"}
AQUERY_DIAG_FRAME=re.compile(r'^[ \t]*File "([^"\r\n]{1,2048})", line ([1-9][0-9]{0,5})(?:, column ([1-9][0-9]{0,5}))?(?:, in ([A-Za-z0-9_.<>]{1,100}))?[ \t]*$')
AQUERY_DIAG_LOCATION=re.compile(r"^(?:ERROR|WARNING|FATAL): ([^:\r\n]{1,2048}):([1-9][0-9]{0,5})(?::([1-9][0-9]{0,5}))?:")
AQUERY_DIAG_GATE={
    "configured conditional aquery failed":"exit-status","bounded aquery output exceeded":"stream-size",
    "unexpected aquery diagnostic control bytes":"stderr-control-bytes","aquery diagnostic failure marker":"stderr-failure-marker",
    "wrong aquery JSON graph envelope":"json-envelope","duplicate aquery JSON key":"duplicate-json-key",
    "nonfinite aquery JSON number":"nonfinite-json","missing actual configured native graph":"configuration-envelope",
}


def diagnostic_source(path):
    roles=[role for role,suffixes in AQUERY_DIAG_SOURCES.items() if any(path.endswith(suffix) for suffix in suffixes)]
    require(len(roles)<=1,"overlapping fixed diagnostic source roles")
    return roles[0] if roles else "other"


def diagnostic_gate(error):
    # Arbitrary exception text never leaves this process.
    if isinstance(error,AssertionError):
        return AQUERY_DIAG_GATE.get(str(error),"other-assertion")
    if isinstance(error,json.JSONDecodeError):
        return "json-decoding"
    if isinstance(error,UnicodeError):
        return "encoding"
    if isinstance(error,(ValueError,TypeError,KeyError,IndexError)):
        return "value-shape"
    return "other"


def fixed_symbol(line,symbol):
    # A complete fixed logical token only; a secret or unrelated label
    # sharing a prefix cannot be emitted, or even classified as that role.
    return re.search(r"(?<![A-Za-z0-9_./+@-])"+re.escape(symbol)+r"(?![A-Za-z0-9_./+@-])",line) is not None


def diagnostic_line(raw,ordinal):
    if len(raw)>AQUERY_DIAG_LINE_CAP:
        return None
    line=raw.decode("utf-8",errors="strict")
    lower=line.lower()
    severity=next((x for x in ("error","fatal","warning","info") if line.startswith(x.upper()+":")),"other")
    categories=sorted(role for role,phrases in AQUERY_DIAG_PHRASES.items() if any(phrase in lower for phrase in phrases))
    options=sorted(role for role,flag in AQUERY_DIAG_FLAGS.items() if fixed_symbol(line,flag))
    modules=sorted(role for role,name in AQUERY_DIAG_MODULES.items()
        if re.search(r"(?<![A-Za-z0-9_.+@:/-])(?:@@?)?"+re.escape(name)+r"\+?(?=//|@|[ \t=:,)'\"/\]]|$)",line))
    targets=sorted(role for role,names in AQUERY_DIAG_TARGETS.items() if any(fixed_symbol(line,name) for name in names))
    source=None
    frame=AQUERY_DIAG_FRAME.fullmatch(line)
    location=AQUERY_DIAG_LOCATION.match(line)
    if frame is not None:
        path,row,col,func=frame.groups()
        source={"role":diagnostic_source(path),"line":int(row),"column":int(col or 0),
                "function":func if func in AQUERY_DIAG_FUNCTIONS else "other","kind":"frame"}
    elif location is not None:
        path,row,col=location.groups()
        source={"role":diagnostic_source(path),"line":int(row),"column":int(col or 0),"kind":"location"}
    known=bool(categories or options or modules or targets or (source and source["role"]!="other"))
    # Every field is an integer, bool, digest, fixed enum or allowlisted
    # logical role. Unknown raw tokens/paths never leave this function.
    return {"ordinal":ordinal,"bytes":len(raw),"sha256":sha(raw),"severity":severity,
        "categories":categories,"option_roles":options,"module_roles":modules,"target_roles":targets,
        "source":source,"known":known}


def aquery_diagnostic(raw):
    require(type(raw) is bytes and len(raw)<=256*1024*1024,"wrong bounded diagnostic stream")
    out={"schema":1,"stderr_bytes":len(raw),"stderr_sha256":sha(raw),"stderr_lf_count":raw.count(b"\n"),
        "profile_bounded":len(raw)<=AQUERY_DIAG_CAP,"utf8":None,"has_control_bytes":None,
        "line_count":None,"examined_lines":0,"omitted_lines":0,"overlong_lines":0,
        "unknown_examined_lines":0,"unknown_examined_sha256":None,"rows":[]}
    if not out["profile_bounded"]:
        return out
    try:
        text=raw.decode("utf-8",errors="strict")
    except UnicodeError:
        out["utf8"]=False
        return out
    out["utf8"]=True
    out["has_control_bytes"]=bool(re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]",text))
    lines=raw.split(b"\n")
    if raw.endswith(b"\n"):
        lines.pop()
    if raw==b"":
        lines=[]
    out["line_count"]=len(lines)
    out["omitted_lines"]=max(0,len(lines)-AQUERY_DIAG_LINES)
    unknown=hashlib.sha256()
    for ordinal,line in enumerate(lines[:AQUERY_DIAG_LINES],1):
        row=diagnostic_line(line,ordinal)
        if row is None:
            out["overlong_lines"]+=1
        else:
            out["rows"].append(row)
        if row is None or not row["known"]:
            unknown.update(len(line).to_bytes(4,"big"))
            unknown.update(line)
            out["unknown_examined_lines"]+=1
        out["examined_lines"]+=1
    out["unknown_examined_sha256"]=unknown.hexdigest()
    return out


def aquery_diagnostic_controls():
    # Synthetic reporter shapes only; no successful compiler/graph
    # admission is inferred. All arbitrary raw canaries must stay private.
    token=b"SYNTHETIC_PRIVATE_A3_DIAGNOSTIC_CANARY"
    examples=(
        (b"ERROR: unrecognized option: --test_output=all "+token+b"\n","unrecognized-option","test-output",None,None),
        (b"ERROR: no such target //:atuin_protected_record_owner "+token+b"\n","no-such-target",None,None,"root"),
        (b"ERROR: module resolution for fang_postgres_secure: "+token+b"\n","module-resolution",None,"fang-postgres-secure",None),
        (b"ERROR: module version not found in registry "+token+b"\n","module-version",None,None,None),
        (b"ERROR: error fetching repository @@fang_tls_openssl+//:build "+token+b"\n","repository-fetch",None,"fang-tls-openssl",None),
        (b"ERROR: failed to download; checksum mismatch "+token+b"\n","checksum",None,None,None),
        (b"ERROR: analysis of target //:status_owner_fixture.crate "+token+b"\n","analysis-failure",None,None,"consumer"),
        (b"ERROR: "+token+b" /tmp/private/url?query=SECRET\n",None,None,None,None),
        (b"ERROR: unknown option --test_output_"+token+b"\n","unrecognized-option",None,None,None),
        (b"ERROR: no such target //:status_owner_fixture_"+token+b"\n","no-such-target",None,None,None),
    )
    count=0
    for raw,category,option,module,target in examples:
        actual=aquery_diagnostic(raw)
        require(actual["stderr_sha256"]==sha(raw) and actual["utf8"] is True and actual["line_count"]==1
                and actual["examined_lines"]==1 and len(actual["rows"])==1,"wrong reporter example framing")
        row=actual["rows"][0]
        if category is None:
            require(not row["categories"] and actual["unknown_examined_lines"]==1,"wrong unknown reporter classification")
        else:
            require(category in row["categories"],"missing exact known reporter category")
        for value,key in ((option,"option_roles"),(module,"module_roles"),(target,"target_roles")):
            require((value is None and not row[key]) or (value is not None and value in row[key]),"wrong exact logical diagnostic role")
        require(token.decode() not in json.dumps(actual) and "SECRET" not in json.dumps(actual),"raw reporter token leaked")
        count+=1
    known=(b'ERROR: /tmp/'+token+b'/packages/atuin-protected-record-owner/BUILD.bazel:20:14: in rule //:'+ROOT.encode()+b': '+token+b'\n'
        b'    File "/tmp/'+token+b'/external/rattle+/bazel/rules.bzl", line 286, column 16, in _conditional_binary_impl\n'
        b'    File "/tmp/'+token+b'/external/rattle+/bazel/rules.bzl", line 282, in '+token+b'\n')
    actual=aquery_diagnostic(known)
    require(actual["rows"][0]["source"]=={"role":"owner-build","line":20,"column":14,"kind":"location"} and
        actual["rows"][1]["source"]=={"role":"rattle-rules","line":286,"column":16,"function":"_conditional_binary_impl","kind":"frame"} and
        actual["rows"][2]["source"]=={"role":"rattle-rules","line":282,"column":0,"function":"other","kind":"frame"}
        and token.decode() not in json.dumps(actual),"wrong safe source-only diagnostic frame")
    count+=1
    for raw,expected in ((b"",{"line_count":0,"utf8":True}),
        (b"\xff"+token,{"utf8":False,"rows":[]}),
        (b"ERROR: "+b"\x1b"+token+b"\n",{"has_control_bytes":True}),
        (b"x"*(AQUERY_DIAG_CAP+1),{"profile_bounded":False,"rows":[]}),
        (b"unknown\n"*(AQUERY_DIAG_LINES+1),{"line_count":AQUERY_DIAG_LINES+1,"examined_lines":AQUERY_DIAG_LINES,"omitted_lines":1}),
        (token*(AQUERY_DIAG_LINE_CAP//len(token)+1)+b"\n",{"overlong_lines":1,"unknown_examined_lines":1,"rows":[]})):
        actual=aquery_diagnostic(raw)
        require(all(actual[key]==value for key,value in expected.items()) and token.decode() not in json.dumps(actual),
                "wrong bounded/encoding diagnostic reporter")
        count+=1
    for message,expected in AQUERY_DIAG_GATE.items():
        require(diagnostic_gate(AssertionError(message))==expected,"wrong exact diagnostic gate category")
        count+=1
    require(diagnostic_gate(AssertionError(token.decode()))=="other-assertion" and
            diagnostic_gate(RuntimeError(token.decode()))=="other","unsafe unknown exception classification")
    return count+2


def graph_value(work,query,label):
    require(query in (POSITIVE_QUERY,NEGATIVE_QUERY),"wrong fixed graph query")
    actual=bazel(work,"aquery","--include_artifacts","--include_commandline","--include_param_files",
        "--include_file_write_contents","--output=jsonproto",query,split=True)
    details={"stdout_sha256":sha(actual.stdout),"stdout_bytes":len(actual.stdout),
             "stderr_sha256":sha(actual.stderr),"stderr_bytes":len(actual.stderr),"actual_exit":actual.returncode}
    receipt(label+"-aquery-stdio.json",dict(LABELS,**details))
    try:
        # Keep the existing actual admission predicates and command
        # byte-identical. This new receipt is diagnostic after a refusal.
        value=HELPER.aquery_payload(actual.returncode,actual.stdout,actual.stderr,STORE_LOGS,
            stdout_cap=256*1024*1024,stderr_cap=8*1024*1024)
        require(type(value.get("configuration")) is list and value["configuration"],"missing actual configured graph")
    except Exception as error:
        try:
            diagnostic=aquery_diagnostic(actual.stderr)
        except Exception:
            diagnostic={"schema":1,"stderr_sha256":details["stderr_sha256"],"stderr_bytes":details["stderr_bytes"],
                "projection":"fixed-reporter-refused"}
        receipt(label+"-aquery-rejected.json",dict(LABELS,query_role="positive" if query==POSITIVE_QUERY else "negative",
            gate=diagnostic_gate(error),actual_exit=actual.returncode,stdout_sha256=details["stdout_sha256"],
            stderr_sha256=details["stderr_sha256"],diagnostic=diagnostic))
        raise
    return value,details


def physical(work,report):
    execution=Path(info(work,"execution_root"))
    install=Path(info(work,"install_base"))
    require(execution.is_absolute() and execution.is_dir() and install.is_absolute() and install.is_dir(),
            "missing actual configured Bazel paths")
    return PHYSICAL.physical(work,report,execution,install,UPSTREAM,CALL_TABLE,FANG,CODEC_ROWS)


def selected_download(report):
    d=report["directory"]
    selected=[d+"/"+GRAPH.RATTLE+"/rattle"]
    for name in GRAPH.ALL:
        selected.extend(d+"/"+name+suffix for suffix in (".verdict",".verdict.axioms","","_image","_image_root.rs",".imports.o"))
        selected.extend(report["images"][name]["shims"].values())
        selected.extend(report["images"][name]["provider_archives"])
    lib=d+"/"+ROOT
    selected.extend(lib+x for x in (".contracts",".theorem",".typing",".tests.theorem",
        ".tests.contracts",".tests.linked-theorem",".tests.test-list",".rti",".rtc",".rtb",".rtg",
        ".tests.rti",".tests.rtc",".tests.rtb",".tests.rtg"))
    selected.append(d+"/"+GRAPH.LAUNCHER)
    # Interface/codegen side files are actual producer outputs, not
    # necessarily record keys. Keep the finite configured roster exact.
    selected.extend(path for row in report["records"].values() for path in row["outputs"]
                    if path.endswith((".rti",".rtc")))
    products={path for row in report["records"].values() for path in row["outputs"]}
    root_material={lib+suffix for suffix in (".rti",".rtc",".rtb",".rtg",".contracts",".theorem",".typing",
        ".tests.theorem",".tests.rti",".tests.rtc",".tests.rtb",".tests.rtg",".tests.contracts",".tests.linked-theorem")}
    require(root_material<=products and root_material<=set(selected),"detached exact required root material roster")
    selected=sorted(set(selected))
    require(len(selected)<=4096 and all(x.startswith(d+"/") for x in selected),"wrong bounded exact download roster")
    return "--remote_download_regex=^(?:"+"|".join(re.escape(x) for x in selected)+")$"


def text_run(run):
    return SimpleNamespace(returncode=run.returncode,stdout=run.stdout.decode("utf-8",errors="strict"))


BUILD_TERMINAL=re.compile(r"^\s*INFO:\s*Build\s+(?:completed|did)\b",re.IGNORECASE|re.ASCII)
BUILD_SUCCESS=re.compile(r"INFO: Build completed successfully, [1-9][0-9]* total actions?")



# Diagnostic-only combined build stream projection. No raw text is
# retained. Preserve the actual merged stream and exact_build gate.
BUILD_DIAG_BYTES=64*1024*1024
BUILD_DIAG_ROW_CAP=2048
BUILD_DIAG_SCAN_LINES=32768
BUILD_DIAG_EDGE_ROWS=12
BUILD_DIAG_FIRST_FOCUS=40
BUILD_DIAG_LAST_FOCUS=20
BUILD_DIAG_CONTEXT=3
BUILD_DIAG_FOCUS=re.compile(rb"^[ \t]*(?:(?:ERROR|WARNING|FATAL|error|warning|fatal|note|help)(?:\[[^\]\r\n]{1,30}\])?:|-->|:::|INFO:\s*Build\s+(?:completed|did)\b)")
BUILD_DIAG_ARROW=re.compile(r"^[ \t]*(?:-->|:::)[ \t]+([^:\r\n]{1,2048}):([1-9][0-9]{0,5}):([1-9][0-9]{0,5})[ \t]*$")
BUILD_DIAG_TERMS={
    "resolution":("nothing named","not in scope","unresolved","cannot resolve","not found","no such"),
    "visibility":("is private","private module","private item","not accessible"),
    "type":("type mismatch","mismatched type","expected type","incompatible type","type error","type checking"),
    "argument":("arguments","argument count","parameter","wrong number"),
    "borrow":("borrow","borrowed","move out","moved value","after move","lifetime","cannot move"),
    "mutable":("mutable","mutability","mutably","cannot assign"),
    "method-field":("no method","no field","method named","field named","associated item"),
    "trait":("trait","not implemented","implementation"),
    "syntax":("unexpected token","syntax error","expected token","parse error","parsing"),
    "contract":("contract","requires","ensures","precondition","postcondition"),
    "proof":("the goal does not follow","failed to prove","proof failed","proving","theorem"),
    "proof-tactic":("grind_qf","grind","tactic","failsat"),
    "typing":("rattletyping","typing error","typecheck","type checking"),
    "compiler":("rattleinterface","rattlebodies","rattlecontracts","rattletheorem","rattletyping",
        "rattleobject","rattleverdict","rattlepublish","rattle compilation"),
    "foreign":("rustc","foreign code","foreign function","shims"),
    "link":("undefined reference","linker","linking","cannot find -l","file format not recognized"),
    "download":("failed to download","error downloading","checksum","certificate","timed out"),
    "resource":("out of memory","no space left","killed","resource temporarily unavailable","stack overflow"),
    "action":("failed: (exit","action failed","process exited","non-zero exit","exit code"),
    "panic":("panic","panicked"),
    "fallback":("fallback","axiom"),
}
# The compiler often reports crate-relative paths. Only an exact
# package-root suffix labels an owner; bare paths are explicitly
# ambiguous, regardless of their filename.
BUILD_DIAG_LOCAL={
    "src/lib.rt":"lib","src/catalog.rt":"catalog","src/decode.rt":"decode",
    "src/policy.rt":"policy","src/run.rt":"run","src/run/hosted.rt":"hosted",
    "src/tests.rt":"tests","tests/backend.rt":"backend","tests/negative_forge.rt":"forge",
    "proofs/Lib.antt":"proof"
}
BUILD_DIAG_GATES={
    "actual full proof/publication build framing/status refused":"framing-status",
    "actual full proof/publication build terminal refused":"terminal",
    "bounded hosted output exceeded":"capture-overflow",
    "bounded hosted command timeout":"capture-timeout",
    "wrong exact pinned nightly toolchain selection":"channel-selection",
    "unbound conditional build ledger owner":"conditional-ledger-owner",
    "duplicate conditional build ledger owner":"conditional-ledger-owner",
    "duplicate conditional build ledger owner heading":"conditional-ledger-owner",
    "conditional build ledger follows success terminal":"conditional-ledger-order",
    "wrong exact conditional build ledger framing":"conditional-ledger-frame",
    "wrong exact conditional build ledger import block":"conditional-ledger-import",
    "wrong exact conditional build ledger import closure":"conditional-ledger-closure",
    "overlapping conditional build ledger exception":"conditional-ledger-overlap",
}


def build_failure_gate(error):
    if isinstance(error,AssertionError):
        return BUILD_DIAG_GATES.get(str(error),"other-assertion")
    if isinstance(error,UnicodeError):
        return "encoding"
    if isinstance(error,subprocess.TimeoutExpired):
        return "capture-process-timeout"
    if isinstance(error,OSError):
        return "capture-os"
    return "other"


def build_source(line):
    arrow=BUILD_DIAG_ARROW.fullmatch(line)
    if arrow is not None:
        path,row,col=arrow.groups()
    else:
        located=AQUERY_DIAG_LOCATION.match(line)
        if located is None:
            return None
        path,row,col=located.groups()
    role="other"
    for leaf,name in BUILD_DIAG_LOCAL.items():
        if path==leaf:
            role="relative-"+name
            break
        if path.endswith("/packages/atuin-protected-record-owner/"+leaf):
            role="owner-"+name
            break
    if role=="other":
        role=diagnostic_source(path)
    return {"role":role,"line":int(row),"column":int(col or 0)}


def build_line(raw,ordinal):
    if len(raw)>BUILD_DIAG_ROW_CAP:
        return {"ordinal":ordinal,"bytes":len(raw),"sha256":sha(raw),"overlong":True}
    try:
        line=raw.decode("utf-8",errors="strict")
    except UnicodeError:
        return {"ordinal":ordinal,"bytes":len(raw),"sha256":sha(raw),"utf8":False}
    result=diagnostic_line(raw,ordinal)
    require(result is not None,"wrong diagnostic row cap")
    lower=line.lower()
    result["compiler_categories"]=sorted(role for role,phrases in BUILD_DIAG_TERMS.items()
        if any(phrase in lower for phrase in phrases))
    result["compiler_source"]=build_source(line)
    result["terminal_like"]=BUILD_TERMINAL.match(line) is not None
    result["canonical_success"]=BUILD_SUCCESS.fullmatch(line) is not None
    result["failure_marker"]=STORE_LOGS.BROKEN.search(line) is not None
    result["known"]=bool(result["known"] or result["compiler_categories"] or
        (result["compiler_source"] and result["compiler_source"]["role"]!="other")
        or result["terminal_like"] or result["failure_marker"])
    return result


def build_diagnostic(raw):
    require(type(raw) is bytes and len(raw)<=BUILD_DIAG_BYTES,"wrong bounded build diagnostic stream")
    out={"schema":1,"stream":"combined-build","bytes":len(raw),"sha256":sha(raw),
        "final_lf":raw.endswith(b"\n"),"lf_count":raw.count(b"\n"),"utf8":True,
        "bad_native_bytes":None,"line_count":0,"terminal_like":0,"canonical_success":0,
        "other_broken_lines":0,"focus_anchors":0,"focused_rows":0,"omitted_focused_rows":0,
        "omitted_rows":0,"overlong_rows":0,"invalid_utf8_rows":0,"rows":[],
        "scan_complete":True,"examined_rows":0,"omitted_scan_rows":0}
    try:
        decoded=raw.decode("utf-8",errors="strict")
    except UnicodeError:
        out["utf8"]=False
    else:
        out["bad_native_bytes"]=STORE_LOGS.NATIVE_BAD_BYTES.search(decoded) is not None
        del decoded
    total=out["lf_count"]+int(bool(raw) and not out["final_lf"])
    out["line_count"]=total
    if total<=BUILD_DIAG_SCAN_LINES:
        rows=raw.split(b"\n") if raw else []
        if out["final_lf"]:
            rows.pop()
        require(len(rows)==total,"wrong exact diagnostic whole-stream framing")
        segments=((1,rows),)
    else:
        # Bounded first/last scan even for an adversarial newline flood.
        # Full original bytes/hash/LF count and omission counts remain exact.
        out["scan_complete"]=False
        half=BUILD_DIAG_SCAN_LINES//2
        head=raw.split(b"\n",half)[:half]
        tail=raw.rsplit(b"\n",half+int(out["final_lf"]))[1:]
        if out["final_lf"]:
            require(tail and tail[-1]==b"","wrong exact diagnostic tail LF")
            tail.pop()
        require(len(head)==len(tail)==half,"wrong bounded diagnostic scan framing")
        segments=((1,head),(total-half+1,tail))
    examined={}
    focus=set()
    for start,rows in segments:
        for index,line in enumerate(rows):
            ordinal=start+index
            examined[ordinal]=line
            anchor=BUILD_DIAG_FOCUS.match(line[:BUILD_DIAG_ROW_CAP]) is not None
            if len(line)>BUILD_DIAG_ROW_CAP:
                out["overlong_rows"]+=1
            try:
                decoded=line.decode("utf-8",errors="strict")
            except UnicodeError:
                out["invalid_utf8_rows"]+=1
                anchor=True
            else:
                terminal=BUILD_TERMINAL.match(decoded) is not None
                if terminal:
                    out["terminal_like"]+=1
                if BUILD_SUCCESS.fullmatch(decoded) is not None:
                    out["canonical_success"]+=1
                if not terminal and STORE_LOGS.BROKEN.search(decoded) is not None:
                    out["other_broken_lines"]+=1
                    anchor=True
            if anchor:
                out["focus_anchors"]+=1
                focus.update(range(start+max(0,index-BUILD_DIAG_CONTEXT),
                    start+min(len(rows),index+BUILD_DIAG_CONTEXT+1)))
    out["examined_rows"]=len(examined)
    require(len(examined)==min(total,BUILD_DIAG_SCAN_LINES),"wrong exact bounded examined roster")
    out["omitted_scan_rows"]=total-len(examined)
    focused=sorted(focus)
    chosen_focus=set(focused[:BUILD_DIAG_FIRST_FOCUS]+focused[-BUILD_DIAG_LAST_FOCUS:])
    all_rows=sorted(examined)
    selected=chosen_focus|set(all_rows[:BUILD_DIAG_EDGE_ROWS]+all_rows[-BUILD_DIAG_EDGE_ROWS:])
    out["focused_rows"]=len(focused)
    out["omitted_focused_rows"]=len(focused)-len(chosen_focus)
    out["omitted_rows"]=total-len(selected)
    require(len(selected)<=2*BUILD_DIAG_EDGE_ROWS+BUILD_DIAG_FIRST_FOCUS+BUILD_DIAG_LAST_FOCUS,
        "wrong bounded build diagnostic roster")
    out["rows"]=[build_line(examined[index],index) for index in sorted(selected)]
    return out


def build_diagnostic_controls():
    token=b"SYNTHETIC_PRIVATE_A3_BUILD_PROJECTION_CANARY"
    good=b"INFO: Build completed successfully, 12 total actions\n"
    raw=(b"INFO: progress "+token+b"\n"+b"working\n"*200+
        b"ERROR: RattleTyping failed: (Exit 1) "+token+b"\n"+
        b"error: type mismatch "+token+b"\n"+
        b" --> src/run/hosted.rt:31:5\n"+
        b" ::: /tmp/"+token+b"/packages/atuin-protected-record-owner/src/decode.rt:19:2\n"+
        b"note: the goal does not follow "+token+b"\n"+b"working\n"*200+
        b"INFO: Build did NOT complete successfully\n")
    result=build_diagnostic(raw)
    require(result["sha256"]==sha(raw) and result["bytes"]==len(raw) and
        result["terminal_like"]==1 and result["canonical_success"]==0 and
        result["omitted_rows"]>0 and result["focus_anchors"]>=5,
        "missing whole-stream diagnostic anchors")
    rows=result["rows"]
    require(any("typing" in row.get("compiler_categories",()) for row in rows) and
        any("type" in row.get("compiler_categories",()) for row in rows) and
        any("proof" in row.get("compiler_categories",()) for row in rows) and
        any(row.get("compiler_source")=={"role":"relative-hosted","line":31,"column":5} for row in rows) and
        any(row.get("compiler_source")=={"role":"owner-decode","line":19,"column":2} for row in rows),
        "missing exact safe compiler diagnostic role")
    count=1
    examples=(
        (good,{"terminal_like":1,"canonical_success":1,"final_lf":True}),
        (good+good,{"terminal_like":2,"canonical_success":2}),
        (good+b"INFO: Build completed successfully, 01 total actions\n",{"terminal_like":2,"canonical_success":1}),
        (good[:-1],{"terminal_like":1,"canonical_success":1,"final_lf":False}),
        (b"",{"line_count":0,"rows":[],"final_lf":False}),
        (b"\xff"+token+b"\n",{"utf8":False,"invalid_utf8_rows":1}),
        (b"INFO: "+b"\0"+token+b"\n",{"utf8":True,"bad_native_bytes":True}),
        (b"X"*(BUILD_DIAG_ROW_CAP+1)+token+b"\n",{"overlong_rows":1}),
        (b"ERROR: "+token+b"\n"+ (b"ERROR: unknown "+token+b"\n")*100,
            {"focus_anchors":101,"focused_rows":101,"omitted_focused_rows":41}),
        (b" --> src/run/hosted.rt:031:5\n",{"focus_anchors":1}),
        (b" --> /tmp/"+token+b"/other/src/run/hosted.rt:31:5\n",{"focus_anchors":1}),
        (b"x\n"*BUILD_DIAG_SCAN_LINES+good,{"scan_complete":False,"examined_rows":BUILD_DIAG_SCAN_LINES,
            "omitted_scan_rows":1,"line_count":BUILD_DIAG_SCAN_LINES+1,"canonical_success":1}),
    )
    for sample,expected in examples:
        found=build_diagnostic(sample)
        require(all(found[key]==value for key,value in expected.items()) and
            token.decode() not in json.dumps(found),"wrong bounded build diagnostic control")
        if sample.startswith(b" --> ") and b":031:" in sample:
            require(found["rows"][0]["compiler_source"] is None,"malformed compiler coordinate admitted")
        if sample.startswith(b" --> /tmp/"):
            require(found["rows"][0]["compiler_source"]["role"]=="other","unbound path assigned owner role")
        count+=1
    require(token.decode() not in json.dumps(result),"raw combined build diagnostic leaked")
    for message,kind in BUILD_DIAG_GATES.items():
        require(build_failure_gate(AssertionError(message))==kind,"wrong fixed build diagnostic category")
        count+=1
    require(build_failure_gate(AssertionError(token.decode()))=="other-assertion" and
            build_failure_gate(RuntimeError(token.decode()))=="other" and
            build_failure_gate(subprocess.TimeoutExpired(token.decode(),1))=="capture-process-timeout" and
            build_failure_gate(OSError(token.decode()))=="capture-os","arbitrary build failure text classified")
    return count+4



# Exact build-log exception: the approved TLS import has a parameter
# named "error", which alone trips the ordinary failure-word matcher.
# It is admissible only as one declaration inside a full, exact ten-
# import conditional ledger from a unique selected verdict action.
BUILD_LEDGER_OPEN="    pub safe fn fang_tls_open(fd: i32, identity: &[u8], ca_file: &[u8], timeout_ms: u64, error: &mut i32) -> u64;"
BUILD_LEDGER_OPEN_SHA="055d473884dd8575ac6ce2eab198a8b7c409f0f51f813691a4b4f428001784fc"
BUILD_LEDGER_PIN="3c4665d0cd96f6e2a10e7e7742f27607fd3fa56921f4b6666cac6419a2475cd8"


def load_build_ledger():
    global BUILD_LEDGER
    path="fang-api-auth/ci/check_verdict.py"
    require(GRAPH.PINS[path]==BUILD_LEDGER_PIN,"wrong pinned build ledger checker")
    BUILD_LEDGER=exact_module("fixed_build_import_ledger",FANG[0]/"packages"/path,BUILD_LEDGER_PIN)
    ffi,_=regular(FANG[0]/"packages/fang-tls-openssl/src/ffi.rt",8192)
    require(blob(ffi)=="399143ddbe6230e9482ab9ed0e290c7e47954cec" and
        ffi.split(b"\n").count(BUILD_LEDGER_OPEN.encode("utf-8"))==1 and
        sha(BUILD_LEDGER_OPEN.encode("utf-8"))==BUILD_LEDGER_OPEN_SHA,
        "wrong pinned build ledger declaration")
    require(len(GRAPH.ALL)==3 and len(set(GRAPH.ALL))==3 and
        len(BUILD_LEDGER.LEDGER_BLOCKS)==10 and sorted(GRAPH.AXIOMS)==BUILD_LEDGER.AXIOMS and
        len({tuple(block) for block in BUILD_LEDGER.LEDGER_BLOCKS})==10 and
        all(len(block)==3 for block in BUILD_LEDGER.LEDGER_BLOCKS) and
        [line for block in BUILD_LEDGER.LEDGER_BLOCKS for line in block
             if STORE_LOGS.BROKEN.search(line)]==[BUILD_LEDGER_OPEN],
        "wrong fixed exact imported ledger roster and failure-word exception")


def build_ledger_context(lines):
    owner_headers={"INFO: From Checking the verdict of //:"+name+":":name for name in GRAPH.ALL}
    heading="note: "+BUILD_LEDGER.LEDGER_HEADER
    expected={tuple(block) for block in BUILD_LEDGER.LEDGER_BLOCKS}
    contexts={}
    allowed=set()
    for i,line in enumerate(lines):
        if line!=heading:
            continue
        require(i>0 and lines[i-1] in owner_headers,"unbound conditional build ledger owner")
        owner=owner_headers[lines[i-1]]
        require(lines.count(lines[i-1])==1,"duplicate conditional build ledger owner heading")
        require(owner not in contexts,"duplicate conditional build ledger owner")
        end=i+2+4*len(expected)
        require(end+2<=len(lines) and lines[i+1]=="" and
            lines[end:end+2]==BUILD_LEDGER.LEDGER_FOOTER,"wrong exact conditional build ledger framing")
        seen=set()
        owner_allowed=[]
        for pos in range(i+2,end,4):
            block=tuple(lines[pos:pos+3])
            require(block in expected and block not in seen and lines[pos+3]=="",
                "wrong exact conditional build ledger import block")
            seen.add(block)
            if block[2]==BUILD_LEDGER_OPEN:
                owner_allowed.append(pos+2)
        require(seen==expected and len(owner_allowed)==1,
            "wrong exact conditional build ledger import closure")
        # No other line is exempted, even within this complete ledger.
        index=owner_allowed[0]
        require(index not in allowed,"overlapping conditional build ledger exception")
        allowed.add(index)
        contexts[owner]=(i-1,end+2,index)
    return allowed,contexts


def build_ledger_controls():
    # Synthetic admission controls only. All three actual materialized
    # verdict-ledger pairs remain mandatory even when build output was
    # cached and prints a strict subset or no conditional verdict note.
    terminal="INFO: Build completed successfully, 12 total actions\n"
    blocks=BUILD_LEDGER.LEDGER_BLOCKS
    def rendered(owner,ordered):
        parts=["INFO: From Checking the verdict of //:"+owner+":","note: "+BUILD_LEDGER.LEDGER_HEADER,""]
        for block in ordered:
            parts.extend([*block,""])
        return "\n".join([*parts,*BUILD_LEDGER.LEDGER_FOOTER])+"\n"
    owners=[rendered(owner,blocks) for owner in GRAPH.ALL]
    one=owners[0]
    both=owners[0]+owners[2]
    all_logs="".join(reversed(owners))
    good=(terminal,one+terminal,both+terminal,all_logs+terminal,
        rendered(GRAPH.ALL[0],list(reversed(blocks)))+terminal)
    for count,text in zip((0,1,2,3,1),good):
        raw=text.encode("utf-8")
        allowed,contexts=build_ledger_context(text[:-1].split("\n"))
        require(len(contexts)==len(allowed)==count and exact_build(SimpleNamespace(returncode=0,stdout=raw))==sha(raw),
            "valid exact conditional build ledger control rejected")
    bad=(
        (0,one.replace("INFO: From Checking the verdict of //:"+GRAPH.ALL[0]+":",
            "INFO: From Checking the verdict of //:unknown:",1)+terminal),
        (0,one+one+terminal),
        (0,terminal+one),
        (0,one+"INFO: From Checking the verdict of //:"+GRAPH.ALL[0]+":\n"+terminal),
        (0,one.replace("note: "+BUILD_LEDGER.LEDGER_HEADER,"unbound ledger",1)+terminal),
        (0,one.replace(blocks[0][1]+"\n","",1)+terminal),
        (0,one.replace(blocks[0][1],"    // Its type is `fn()`.",1)+terminal),
        (0,one.replace(BUILD_LEDGER_OPEN,BUILD_LEDGER_OPEN.replace("timeout_ms","timeout"),1)+terminal),
        (0,one.replace(BUILD_LEDGER_OPEN+"\n\n",BUILD_LEDGER_OPEN+"\n",1)+terminal),
        (0,one.replace(BUILD_LEDGER.LEDGER_FOOTER[0]+"\n","",1)+terminal),
        (0,one.replace("\n".join(blocks[1]),"\n".join(blocks[0]),1)+terminal),
        (0,one.replace(blocks[0][0],blocks[0][0]+" altered",1)+terminal),
        (0,one+BUILD_LEDGER_OPEN+"\n"+terminal),
        (0,BUILD_LEDGER_OPEN+"\n"+terminal),
        (0,one+"ERROR: unrelated failure\n"+terminal),
        (0,one.replace(blocks[1][2],blocks[1][2]+" fatal",1)+terminal),
        (1,one+terminal),
        (0,one+terminal+terminal),
    )
    for status,text in bad:
        require(status!=0 or text not in good,"no-op exact conditional build ledger control")
        try:
            exact_build(SimpleNamespace(returncode=status,stdout=text.encode("utf-8")))
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt exact conditional build ledger accepted")
    return {"accepted_shapes":len(good),"refused_shapes":len(bad),"checker_sha256":BUILD_LEDGER_PIN,
        "exact_exception_sha256":BUILD_LEDGER_OPEN_SHA}


def actual_build_ledger_controls(run):
    digest=exact_build(run)
    lines=run.stdout.decode("utf-8")[:-1].split("\n")
    allowed,contexts=build_ledger_context(lines)
    require(len(allowed)==len(contexts),"wrong actual conditional build ledger controls scope")
    count=0
    # An owner may have no printed ledger on a cached action. If it
    # did print one, exercise the actual owner block, never substitute
    # a fabricated positive. The later materializer always checks all.
    for owner,(begin,end,index) in contexts.items():
        def replace_at(pos,value):
            return lines[:pos]+[value]+lines[pos+1:]
        variations=(
            replace_at(begin,"INFO: From Checking the verdict of //:unknown:"),
            replace_at(index,BUILD_LEDGER_OPEN+" error"),
            replace_at(index-1,"    // Its type is `fn()`."),
            replace_at(index+1,"not an exact blank"),
            replace_at(end-1,"false footer"),
            lines[:end]+lines[begin:end]+lines[end:],
            lines[:begin]+lines[end:]+lines[begin:end],
            lines[:begin]+[lines[begin]]+lines[begin:],
            lines+[BUILD_LEDGER_OPEN],
            lines+["ERROR: unrelated failure"],
        )
        for changed in variations:
            require(changed!=lines,"no-op actual conditional build ledger control")
            altered=("\n".join(changed)+"\n").encode("utf-8")
            try:
                exact_build(SimpleNamespace(returncode=0,stdout=altered))
            except AssertionError:
                count+=1
            else:
                raise AssertionError("corrupt actual conditional build ledger accepted")
    require(exact_build(run)==digest,"restored actual conditional build ledger differs")
    return {"observed_owners":sorted(contexts),"actual_refused_controls":count}


def exact_build(run):
    text=run.stdout.decode("utf-8",errors="strict")
    require(run.returncode==0 and text.endswith("\n") and not STORE_LOGS.NATIVE_BAD_BYTES.search(text),
            "actual full proof/publication build framing/status refused")
    lines=text[:-1].split("\n")
    terminals=[line for line in lines if BUILD_TERMINAL.match(line)]
    allowed,contexts=build_ledger_context(lines)
    require(len(terminals)==1 and BUILD_SUCCESS.fullmatch(terminals[0]) is not None and
            not any(STORE_LOGS.BROKEN.search(line) for index,line in enumerate(lines)
                if line!=terminals[0] and index not in allowed),
            "actual full proof/publication build terminal refused")
    terminal_index=lines.index(terminals[0])
    require(all(end<=terminal_index for _,end,_ in contexts.values()),
        "conditional build ledger follows success terminal")
    return sha(run.stdout)


def build_controls(run):
    digest=exact_build(run)
    actual=run.stdout
    terminal=next(line for line in actual.splitlines(keepends=True)
                  if BUILD_SUCCESS.fullmatch(line[:-1].decode("utf-8")))
    variants=(
        (1,actual),(0,actual.replace(terminal,b"",1)),(0,actual+terminal),
        (0,actual+b"INFO: Build completed successfully\n"),
        (0,actual+b"INFO: Build completed successfully, 01 total actions\n"),
        (0,actual+b"INFO: Build completed successfully, nonsense\n"),
        (0,actual+b"INFO: Build completed, 1 test FAILED, 8 total actions\n"),
        (0,actual+b"INFO: Build did NOT complete successfully\n"),
        (0,actual+b"  INFO: Build completed successfully, 8 total actions\n"),
        (0,actual+b"info: Build completed successfully, 8 total actions\n"),
        (0,actual+b"INFO: fatal: unrelated failure\n"),
        (0,actual.replace(terminal,terminal.rstrip(b"\n")+b" extra\n",1)),
        (0,actual.replace(terminal,terminal.rstrip(b"\n")+b"\r\n",1)),
        (0,actual[:-1]))
    require(len(variants)==len(set(variants))==14,"wrong exact build corruption inventory")
    for code,changed in variants:
        require(code!=0 or changed!=actual,"no-op build terminal control")
        try:
            exact_build(SimpleNamespace(returncode=code,stdout=changed))
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt actual build terminal accepted")
    # Actual terminal remains canonical even if a benign process line
    # follows it; do not infer relative process/terminal ordering.
    require(exact_build(SimpleNamespace(returncode=0,stdout=actual+b"INFO: 1 process: 1 internal.\n"))==
            sha(actual+b"INFO: 1 process: 1 internal.\n"),"equivalent successful process order refused")
    require(exact_build(run)==digest,"restored actual build terminal differed")
    return len(variants)


def native_list(raw):
    require(raw.endswith(b"\n") and b"\r" not in raw and len(raw)<=8192,"wrong exact native list bytes")
    result={}
    for row in raw[:-1].split(b"\n"):
        m=re.fullmatch(rb"([0-9a-f]{16}) (atuin_protected_record_owner::(?:[A-Za-z_][A-Za-z0-9_]*::)*[A-Za-z_][A-Za-z0-9_]*)( ignored)?",row)
        require(m is not None,"wrong exact native list row")
        identifier,name,ignored=m[1].decode(),m[2].decode(),m[3] is not None
        require(name not in result and identifier not in [r[0] for r in result.values()] and
            ignored==(name==GRAPH.IGNORED),"wrong independent native ignore/name/ID shape")
        result[name]=(identifier,ignored)
    require(set(result)=={*GRAPH.TEST_NAMES,GRAPH.IGNORED} and len(result)==len(GRAPH.TEST_NAMES)+1,
            "wrong exact ordinary/ignored test-list inventory")
    return result


def filtered_native(raw):
    report=list(LOGS.REPORT.finditer(raw))
    require(len(report)==1,"wrong raw exact native report count")
    mark="ignored "+GRAPH.IGNORED+"\n"
    body=report[0][1]
    require(body.count(mark)==1 and raw.count(mark)==1 and
            sum(1 for line in raw.split("\n") if line.startswith("ignored "))==1,
            "wrong exact ignored test report framing")
    return raw[:report[0].start(1)]+body.replace(mark,"",1)+raw[report[0].end(1):]


def list_controls(raw):
    baseline=native_list(raw)
    lines=raw.splitlines(keepends=True)
    selected=next(line for line in lines if line.endswith(b" ignored\n"))
    ordinary=next(line for line in lines if line!=selected)
    variants=(raw.replace(selected,b"",1),raw+selected,raw.replace(selected,selected.replace(b" ignored",b""),1),
        raw.replace(ordinary,ordinary[:-1]+b" ignored\n",1),raw.replace(selected,selected.replace(b" ignored",b" ignored extra"),1),
        raw.replace(selected,selected[:16]+b" "+ordinary[17:],1),raw[:-1],raw.replace(selected,selected.replace(b" ignored",b"  ignored"),1))
    for value in variants:
        require(value!=raw,"no-op native-list control")
        try:
            native_list(value)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt actual native list accepted")
    require(native_list(b"".join(reversed(lines)))==baseline,"equivalent exact native list ordering refused")
    return len(variants)


def ignored_controls(raw):
    mark="ignored "+GRAPH.IGNORED+"\n"
    clean=filtered_native(raw)
    variants=(raw.replace(mark,"",1),raw.replace(mark,mark+mark,1),
        raw.replace(mark,"ok      "+GRAPH.IGNORED+"\n",1),raw.replace(mark,"ignored wrong::test\n",1),
        raw.replace(mark,"",1)+mark,mark+raw,raw.replace(mark,"ignored "+GRAPH.TEST_NAMES[0]+"\n",1))
    for value in variants:
        require(value!=raw,"no-op ignored-row control")
        try:
            filtered_native(value)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt actual ignored test report accepted")
    require(filtered_native(raw)==clean,"restored actual ignored test report differs")
    return len(variants)


def native_material(work,report,run,controls):
    d=report["directory"]
    root,alias=work/d,work/"bazel-bin"
    generated,_=SHARED.leaf(root,alias,GRAPH.LIST,8192)
    rows=native_list(generated)
    launcher,_=SHARED.leaf(root,alias,GRAPH.LAUNCHER,4096,True)
    require(launcher==GRAPH.WRAPPER.encode(),"wrong actual exact native launcher")
    runfiles=root/(GRAPH.LAUNCHER+".runfiles")
    runner=runfiles/"rattle+"/"bazel"/"run_tests.sh"
    pinned=UPSTREAM[0]/"bazel"/"run_tests.sh"
    evidence={}
    if run is not None:
        require(runner.is_file() and runner.samefile(pinned) and sha(runner.read_bytes())==RUNNER_SHA,
                "wrong exact configured native runfiles runner")
        for filename in (*GRAPH.NATIVE,GRAPH.LIST,GRAPH.LAUNCHER):
            actual=runfiles/"_main"/filename
            require(actual.is_file() and actual.samefile(root/filename),"detached exact configured runfiles")
        raw=run.stdout.decode("utf-8",errors="strict")
        filtered=SimpleNamespace(returncode=run.returncode,stdout=filtered_native(raw))
        actual=LOGS.require_native(filtered,GRAPH.TEST_NAMES)
        require(set(actual)==set(GRAPH.TEST_NAMES),"wrong exact ordinary test names")
        # Match the raw actual test report, including the ignored row,
        # to its producer's configured physical test.log.
        loop=LOGS.REPORT.search(raw)
        log_path=work/report["test_log"]
        alias_log=work/("bazel-testlogs/"+TEST+"/test.log")
        log,_=SHARED.leaf(log_path.parent,alias_log.parent,"test.log",1024*1024)
        header=(b'exec '+b'$'+b'{PAGER:-/usr/bin/less} "$0" || exit 1\nExecuting tests from //:'+TEST.encode()+b'\n'+b"-"*77+b"\n")
        require(loop is not None and log==header+loop[1].encode(),"actual native report/test.log identity differs")
        status,_=SHARED.leaf(log_path.parent,alias_log.parent,"test.cache_status",65536)
        require(bool(status),"missing actual configured test cache status")
        for name,(identifier,ignored) in rows.items():
            if not ignored:
                SHARED.direct_plain((root/GRAPH.NATIVE[0]).resolve(strict=True),identifier)
        evidence={"actual_test_names":sorted(actual),"native_stdout_sha256":sha(run.stdout),
                  "test_log_sha256":sha(log),"cache_status_sha256":sha(status),
                  "ordinary_direct_ids":len(GRAPH.TEST_NAMES),"ignored_controls":ignored_controls(raw) if controls else 0,
                  "native_log_controls":LOGS.native_controls(filtered,GRAPH.TEST_NAMES) if controls else 0,
                  "runner_sha256":RUNNER_SHA}
    return dict(evidence,test_list_sha256=sha(generated),launcher_sha256=sha(launcher),
            ignored_name=GRAPH.IGNORED,ignored_id=rows[GRAPH.IGNORED][0],
            ordinary_ids={name:identifier for name,(identifier,ignored) in rows.items() if not ignored},
            list_controls=list_controls(generated) if controls else 0)


def proof_material(work,report):
    d=report["directory"]
    lib=d+"/"+ROOT
    paths=[lib+x for x in (".rti",".rtc",".rtb",".rtg",".contracts",".theorem",".typing",".tests.theorem",
                           ".tests.rti",".tests.rtc",".tests.rtb",".tests.rtg",".tests.contracts",".tests.linked-theorem")]
    expected={x for row in report["records"].values() for x in row["outputs"]}
    require(set(paths)<=expected,"materialized root proof detached")
    result={}
    for path in paths:
        rel=Path(path.removeprefix(d+"/"))
        data,_=SHARED.leaf(work/d/rel.parent,work/"bazel-bin"/rel.parent,rel.name,128*1024*1024)
        require(bool(data),"empty actual root proof/compiler evidence")
        result[path]={"sha256":sha(data),"bytes":len(data)}
    return result


def positive(work,label,source,controls=False,native=True):
    stage("graph")
    value,streams=graph_value(work,POSITIVE_QUERY,label)
    report=GRAPH.checked(value)
    corrupt=GRAPH.controls(value,report) if controls else []
    del value
    receipt(label+"-graph.json",dict(LABELS,source_sha256=source,graph_stdio=streams,corrupt_controls=corrupt,**report))
    stage("build-selection")
    download=selected_download(report)
    targets=["//:"+x for x in (*GRAPH.ALL,*(x+"_image" for x in GRAPH.ALL),ROOT,TEST)]
    stage("build-command")
    try:
        build=bazel(work,"build",download,*targets)
    except Exception as error:
        receipt(label+"-build-command-refused.json",dict(LABELS,gate=build_failure_gate(error)))
        raise
    details={"actual_exit":build.returncode,"merged_stdout_bytes":len(build.stdout),
        "merged_stdout_sha256":sha(build.stdout),"stderr_bytes":len(build.stderr),"stderr_sha256":sha(build.stderr)}
    receipt(label+"-build-stdio.json",dict(LABELS,**details))
    stage("build-admission")
    try:
        build_sha=exact_build(build)
    except Exception as error:
        try:
            diagnostic=build_diagnostic(build.stdout)
        except Exception:
            diagnostic={"schema":1,"bytes":details["merged_stdout_bytes"],"sha256":details["merged_stdout_sha256"],
                "projection":"fixed-build-reporter-refused"}
        receipt(label+"-build-rejected.json",dict(LABELS,gate=build_failure_gate(error),**details,diagnostic=diagnostic))
        raise
    stage("build-controls")
    build_checks=build_controls(build) if controls else 0
    if controls:
        ledger_checks=actual_build_ledger_controls(build)
    else:
        _,contexts=build_ledger_context(build.stdout.decode("utf-8")[:-1].split("\n"))
        ledger_checks={"observed_owners":sorted(contexts),"actual_refused_controls":0}
    receipt(label+"-build-ledger.json",dict(LABELS,build_log_sha256=build_sha,**ledger_checks))
    stage("physical-source")
    actual_sources=physical(work,report)
    receipt(label+"-sources.json",dict(LABELS,source_sha256=source,**actual_sources))
    stage("native")
    tests=bazel(work,"test",download,"//:"+TEST) if native else None
    marks=native_material(work,report,tests,controls)
    stage("materialize")
    pairs=copy.deepcopy(report)
    pairs["mode"]="authority-pairs"
    records=MATERIAL.validate(work,pairs,PROVIDER,GRAPH.store,controls)
    proofs=proof_material(work,report)
    result={"source_sha256":source,"graph_sha256":streams["stdout_sha256"],"build_log_sha256":build_sha,
            "actual_build_terminal_controls":build_checks,"actual_build_ledger_output":ledger_checks,
            "native":marks,"materialized":records,"root_proof_bytes":proofs}
    receipt(label+"-materialized.json",dict(LABELS,**result))
    return report,result

def negative_graph_controls(graph,value,selected):
    result=[]
    output=selected["outputs"][0]
    def refused(label,edit,reason):
        stage("forge-graph-control-"+label)
        raw=copy.deepcopy(value)
        g=graph.Graph(raw)
        a=g.makers[g.id(output)][0]
        edit(raw,g,a)
        try:
            graph.negative_body(raw)
        except AssertionError as error:
            require(str(error)==reason,"wrong negative graph refusal")
            result.append(label)
        else:
            raise AssertionError("corrupt actual negative graph accepted")
    def remove(path):
        def edit(raw,g,a):
            have=g.inputs(a)
            require(g.id(path) in have,"missing actual negative input anchor")
            number=max(g.deps,default=0)+1
            raw["depSetOfFiles"].append({"id":str(number),"directArtifactIds":[str(x) for x in sorted(have-{g.id(path)})]})
            a["inputDepSetIds"]=[str(number)]
        return edit
    for label,path in (("source",FORGE),("compiler",selected["inputs"][0]),
                       ("root-interface",next(x for x in selected["inputs"] if x.endswith("/"+ROOT+".rti"))),
                       ("codegen",selected["inputs"][-1])):
        refused(label,remove(path),"wrong complete action input closure")
    refused("root",lambda raw,g,a:a.update(arguments=g.args(a)[:-1]+["src/main.rt"],paramFiles=[]),
            "wrong exact ordered action command")
    stage("forge-graph-equivalent")
    equivalent=copy.deepcopy(value)
    for field in ("actions","depSetOfFiles","artifacts","pathFragments","targets"):
        equivalent[field].reverse()
    require(graph.negative_body(equivalent)==selected,"equivalent actual negative graph refused")
    return result

def forge_expected(source):
    text=source.decode("utf-8")
    row="use atuin_protected_record_owner::run::PendingStatus;"
    require(text.splitlines()[2]==row,"wrong exact private import source")
    column=row.index("run::")+1
    # Pinned resolve/error.rt 7c28a16d Error::Private::message_about.
    # This source-derived exact renderer shape must be established in the
    # hosted compiler (not inferred from a generic nonzero exit).
    tick=chr(96)
    suffix=("\n --> "+FORGE+":3:"+str(column)+"\n  |\n3 | "+row+"\n  |"+" "*column+"^^^\n\nfound 1 error\n")
    # The pinned interface may omit the inaccessible module entirely or
    # retain its private declaration. Either precise name-resolution
    # refusal has the same exact run token, location and one-error frame.
    return tuple(("error: "+reason+suffix).encode() for reason in (
        tick+"run"+tick+" is private","nothing named "+tick+"run"+tick+" is in scope"))



FORGE_GATES={
    "missing configured conditional verdict root":"configured-root",
    "wrong exact ordered action command":"graph-command",
    "wrong complete action input closure":"graph-input",
    "wrong exact action environment":"graph-environment",
    "missing or competing producer":"graph-producer",
    "wrong exact producer owner/kind":"graph-producer",
    "wrong complete output family":"graph-output",
    "wrong selected product artifact kind":"graph-output-kind",
    "competing configured output":"graph-configuration",
    "wrong negative graph refusal":"graph-control-category",
    "wrong actual negative source identity":"source-identity",
    "wrong actual negative compiler":"compiler-identity",
    "stale negative compiler output":"stale-output",
    "wrong exact private-module diagnostic":"diagnostic-shape",
    "negative compiler left output":"negative-output",
    "positive repaired external import refused":"repair-status",
    "empty actual external repair products":"repair-output",
    "restored exact private import refused incorrectly":"restored-status",
    "external compile changed selected proof output":"restored-proof",
}


def forge_failure_gate(error):
    # All emitted categories are fixed; never exception text, traceback
    # paths, raw compiler text or env. Pin traceback location roles to
    # the exact local or reviewed graph modules already in scope.
    roles={str(HERE/"check_graph.py"):"owner-graph",str(Path(__file__)):"owner-hosted",
        str(FANG[0]/"packages/fang-session-store/ci/check_graph.py"):"store-graph",
        str(FANG[0]/"packages/fang-session/ci/check_graph.py"):"session-graph"}
    where=None
    trace=error.__traceback__
    while trace is not None:
        role=roles.get(trace.tb_frame.f_code.co_filename)
        if role and 0<trace.tb_lineno<=100000:
            where={"source_role":role,"line":trace.tb_lineno}
        trace=trace.tb_next
    if isinstance(error,AssertionError):
        kind=FORGE_GATES.get(str(error),"other-assertion")
    elif isinstance(error,OSError):
        kind="os"
    elif isinstance(error,UnicodeError):
        kind="encoding"
    elif isinstance(error,subprocess.TimeoutExpired):
        kind="process-timeout"
    elif isinstance(error,(ValueError,TypeError,KeyError,IndexError)):
        kind="value-shape"
    else:
        kind="other"
    return {"category":kind,"source":where}


def forge_result(run,expected):
    # Pinned compiler cli::finish(Err(report)) writes report+LF to
    # stderr and returns failure. A direct, separated capture must
    # match those exact bytes there, never in stdout.
    require(run.returncode==1 and run.stderr in expected and run.stdout==b"","wrong exact private-module diagnostic")
    return sha(run.stderr)


def forge_stream_projection(raw,expected,role):
    require(role in ("stdout","stderr") and type(raw) is bytes and len(raw)<=65536,
        "wrong bounded direct compiler stream")
    result={"role":role,"bytes":len(raw),"sha256":sha(raw),"exact_expected_shape":raw in expected}
    try:
        diagnostic=build_diagnostic(raw)
    except Exception:
        diagnostic={"schema":1,"bytes":len(raw),"sha256":sha(raw),"projection":"fixed-forge-reporter-refused"}
    diagnostic["stream"]="forge-"+role
    result["diagnostic"]=diagnostic
    return result


def forge_attempt(label,run,expected):
    require(label in ("negative","repair","restored"),"wrong fixed external compiler action label")
    receipt("forge-"+label+"-stdio.json",dict(LABELS,actual_exit=run.returncode,
        expected_digests=[{"bytes":len(x),"sha256":sha(x)} for x in expected],
        stdout=forge_stream_projection(run.stdout,expected,"stdout"),
        stderr=forge_stream_projection(run.stderr,expected,"stderr")))


def forge_stream_controls(work):
    original,_=regular(work/FORGE,65536)
    expected=forge_expected(original)
    token=b"SYNTHETIC_PRIVATE_A3_FORGE_DIAGNOSTIC_CANARY"
    count=0
    for raw in expected:
        require(forge_result(SimpleNamespace(returncode=1,stdout=b"",stderr=raw),expected)==sha(raw),
            "correct exact compiler stderr control refused")
        projection=forge_stream_projection(raw,expected,"stderr")
        require(projection["exact_expected_shape"] and projection["sha256"]==sha(raw) and
            any(row.get("compiler_source",{}).get("role")=="relative-forge" for row in
                projection["diagnostic"]["rows"] if row.get("compiler_source")),
            "wrong exact safe forge stream source role")
        count+=1
    bad=(SimpleNamespace(returncode=1,stdout=expected[0],stderr=b""),
        SimpleNamespace(returncode=1,stdout=token,stderr=expected[0]),
        SimpleNamespace(returncode=0,stdout=b"",stderr=expected[0]),
        SimpleNamespace(returncode=1,stdout=b"",stderr=expected[0]+token+b"\n"),
        SimpleNamespace(returncode=1,stdout=b"",stderr=expected[0][:-1]))
    for run in bad:
        try:
            forge_result(run,expected)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt exact compiler stream accepted")
        count+=1
    for raw in (token+b"\n",b"\xff"+token+b"\n"):
        projection=forge_stream_projection(raw,expected,"stderr")
        require(not projection["exact_expected_shape"] and projection["sha256"]==sha(raw) and
            token.decode() not in json.dumps(projection),"raw forge stream diagnostic leaked")
        count+=1
    require(forge_failure_gate(AssertionError(token.decode()))["category"]=="other-assertion",
        "arbitrary forge exception was classified")
    return count+1


def forge(work,baseline):
    stage("forge-graph-query")
    value,stdio=graph_value(work,NEGATIVE_QUERY,"forge")
    stage("forge-graph-owner")
    try:
        selected=GRAPH.negative_body(value)
    except Exception as error:
        receipt("forge-graph-refused.json",dict(LABELS,**forge_failure_gate(error)))
        raise
    receipt("forge-selected-graph.json",dict(LABELS,graph={k:v for k,v in selected.items() if k!="words"},
        graph_stdio=stdio))
    stage("forge-graph-controls")
    try:
        controls=negative_graph_controls(GRAPH,value,selected)
    except Exception as error:
        receipt("forge-graph-controls-refused.json",dict(LABELS,**forge_failure_gate(error)))
        raise
    del value
    receipt("forge-graph-controls.json",dict(LABELS,graph_controls=controls))
    stage("forge-inputs")
    try:
        execution=Path(info(work,"execution_root"))
        source=work/FORGE
        original,_=regular(source,65536)
        require((execution/FORGE).samefile(source),"wrong actual negative source identity")
        hashes={}
        for path in selected["inputs"]:
            require(not Path(path).is_absolute() and ".." not in Path(path).parts,"wrong selected relative negative input")
            data,_=regular((execution/path).resolve(strict=True),256*1024*1024)
            hashes[path]=sha(data)
        require(hashes[selected["inputs"][0]]==COMPILER,"wrong actual negative compiler")
        outputs=[execution/x for x in selected["outputs"]]
        require(not any(x.exists() or x.is_symlink() for x in outputs),"stale negative compiler output")
        expected=forge_expected(original)
    except Exception as error:
        receipt("forge-inputs-refused.json",dict(LABELS,**forge_failure_gate(error)))
        raise
    receipt("forge-inputs.json",dict(LABELS,actual_input_hashes=hashes,source_sha256=sha(original),
        compiler_sha256=hashes[selected["inputs"][0]],outputs_absent=True))
    repaired=b"#![dialect(Rust)]\nuse atuin_protected_record_owner::StatusOwner;\nfn main() {}\n"
    command_env={"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C","TZ":"UTC",**GRAPH.MALLOC}
    try:
        stage("forge-negative-command")
        run=capture(selected["words"],execution,limit=65536,timeout=300,env=command_env,separate=True)
        forge_attempt("negative",run,expected)
        stage("forge-negative-admission")
        digest=forge_result(run,expected)
        require(not any(x.exists() or x.is_symlink() for x in outputs),"negative compiler left output")
        stage("forge-negative-controls")
        actual=run.stderr
        variants=[(0,b"",actual),(2,b"",actual),(1,b"",actual.replace(b"run",b"other",1)),
            (1,b"",actual.replace(b"^^^",b"^^",1)),(1,b"",actual+b"warning: unrelated\n"),
            (1,b"",actual[:-1]),(1,b"unexpected",actual),(1,actual,b"")]
        for status,data,err in variants:
            require((status,data,err)!=(1,b"",actual),"no-op actual private-module diagnostic control")
            try: forge_result(SimpleNamespace(returncode=status,stdout=data,stderr=err),expected)
            except AssertionError: pass
            else: raise AssertionError("corrupt actual private-module diagnostic accepted")
        stage("forge-repair-command")
        source.write_bytes(repaired)
        fixed=capture(selected["words"],execution,limit=65536,timeout=300,env=command_env,separate=True)
        forge_attempt("repair",fixed,expected)
        stage("forge-repair-admission")
        require(fixed.returncode==0 and not fixed.stdout and not fixed.stderr,"positive repaired external import refused")
        repair_hashes=[sha(regular(path.resolve(strict=True),64*1024*1024)[0]) for path in outputs]
        require(all(path.is_file() and path.stat().st_size>0 for path in outputs),"empty actual external repair products")
    except Exception as error:
        receipt("forge-actual-refused.json",dict(LABELS,**forge_failure_gate(error)))
        raise
    finally:
        source.write_bytes(original)
        for path in outputs:
            if path.exists() and not path.is_symlink():
                path.unlink()
    stage("forge-restored-command")
    restored=capture(selected["words"],execution,limit=65536,timeout=300,env=command_env,separate=True)
    forge_attempt("restored",restored,expected)
    stage("forge-restored-admission")
    require(forge_result(restored,expected)==digest and not any(x.exists() or x.is_symlink() for x in outputs),
            "restored exact private import refused incorrectly")
    stage("forge-restored-proof")
    require(proof_material(work,baseline[0])==baseline[1]["root_proof_bytes"],"external compile changed selected proof output")
    receipt("forge.json",dict(LABELS,graph={k:v for k,v in selected.items() if k!="words"},
        graph_stdio=stdio,graph_controls=controls,actual_input_hashes=hashes,
        actual_diagnostic_sha256=digest,restored_diagnostic_sha256=sha(restored.stderr),repair_output_sha256=repair_hashes,
        actual_refusal_controls=len(variants),positive_repair=True,restored_original=True))



def mutated(pristine,row,matched=False):
    text=pristine.decode("utf-8")
    start=list(re.finditer(r"(?m)^pub\(super\) fn "+re.escape(row["theorem"])+r"\b",text))
    require(len(start)==1,"wrong exact named scalar declaration")
    a=start[0].start()
    next_decl=re.search(r"(?m)^pub\(super\) fn ",text[start[0].end():])
    b=start[0].end()+next_decl.start() if next_decl else len(text)
    section=text[a:b]
    require(section.count(row["before"])==1 and row["before"]!=row["after"],"wrong singleton scalar body")
    edited=section.replace(row["before"],row["after"],1)
    if matched:
        require(edited.count(row["matching_contract_before"])==1 and
            row["matching_contract_before"]!=row["matching_contract_after"],"wrong singleton counterpart contract")
        edited=edited.replace(row["matching_contract_before"],row["matching_contract_after"],1)
    return (text[:a]+edited+text[b:]).encode()


def panic_result(run,row):
    expected=(f"panicked at src/tests.rt:{row['native_line']}:5:\n"+row["native_panic"]+"\n").encode()
    require(run.returncode==-signal.SIGILL and run.stdout==b"" and run.stderr==expected,
            "wrong exact named native assertion refusal")
    return sha(expected)


def matched_native(work,report,result,row):
    require(row["native"] in {name.rsplit("::",1)[-1] for name in GRAPH.TEST_NAMES},"wrong selected exact native witness")
    name=ROOT+"::tests::"+row["native"]
    identifier=result["native"]["ordinary_ids"][name]
    root=work/report["directory"]
    binary=root/GRAPH.NATIVE[0]
    contents,_=regular(binary,128*1024*1024)
    require(sha(contents)==result["materialized"][GRAPH.NATIVE[0]]["published_sha256"],"wrong actual matched native ELF")
    source=(work/"src/tests.rt").read_text(encoding="utf-8").splitlines()
    require(source[row["native_line"]-1].strip()==row["native_assert"] and row["native_panic"] in row["native_assert"],
            "wrong actual named native assertion anchor")
    run=capture([str(binary.resolve(strict=True)),identifier],work,limit=65536,timeout=60,
        env={"PATH":"/usr/bin:/bin","LC_ALL":"C","LANG":"C","TZ":"UTC"},separate=True)
    verdict=panic_result(run,row)
    for code,stdout,stderr in ((0,b"",run.stderr),(-signal.SIGTRAP,b"",run.stderr),
        (-signal.SIGILL,b"",run.stderr+b"unexpected\n"),(-signal.SIGILL,b"x",run.stderr),
        (-signal.SIGILL,b"",run.stderr.replace(row["native_panic"].encode(),b"other witness",1)),
        (-signal.SIGILL,b"",run.stderr.replace(f":{row['native_line']}:".encode(),b":0:",1))):
        try: panic_result(SimpleNamespace(returncode=code,stdout=stdout,stderr=stderr),row)
        except AssertionError: pass
        else: raise AssertionError("corrupt actual named native assertion accepted")
    require(sha(regular(binary,128*1024*1024)[0])==sha(contents),"actual matched native executable changed")
    return {"name":name,"id":identifier,"actual_exit":run.returncode,"exact_panic_sha256":verdict,
        "actual_assertion_controls":6,"published_sha256":sha(contents)}


def mutations(work,location,rows,baseline):
    manifest=json.loads(regular(work/"ci/mutations.json",32768)[0])
    policy=work/POLICY
    pristine=regular(policy,65536)[0]
    require(sha(pristine)==manifest["pristine_policy_sha256"] and len(manifest["mutants"])==9 and
            len(manifest["equivalents"])==2 and manifest["native_exact_names"]==[name.rsplit("::",1)[-1] for name in GRAPH.TEST_NAMES],
            "wrong exact finite scalar/native manifest")
    verified=[]
    for row in manifest["mutants"]:
        name=row["id"]
        stage("original-contract-defect")
        wrong=mutated(pristine,row)
        require(sha(wrong)==row["proof_defect_sha256"],"wrong exact proof defect source")
        policy.write_bytes(wrong)
        try:
            source=snapshot_sha(location,rows,policy=sha(wrong))
            value,streams=graph_value(work,POSITIVE_QUERY,"proof-defect-"+name)
            report=GRAPH.checked(value)
            del value
            physical_source=physical(work,report)
            receipt("proof-defect-"+name+"-graph.json",dict(LABELS,source_sha256=source,graph_stdio=streams,**report))
            receipt("proof-defect-"+name+"-sources.json",dict(LABELS,source_sha256=source,**physical_source))
            run=bazel(work,"build","--keep_going","//:"+ROOT)
            actual=text_run(run)
            try:
                owners=LOGS.require_mutation(actual,row["theorem"],wrong.decode("utf-8"))
                corrupt=LOGS.mutation_controls(actual,row["theorem"],wrong.decode("utf-8"))
            except Exception as error:
                receipt("proof-defect-"+name+"-refused.json",dict(LABELS,shape=LOGS.mutation_failure_shape(run,row["theorem"],wrong.decode("utf-8"),error)))
                raise AssertionError("exact original-contract defect proof refused incorrectly") from None
            checks=LOGS.mutation_reporter_controls(run,row["theorem"],wrong.decode("utf-8"))
            require(set(owners)=={"//:"+ROOT,"//:"+ROOT+".tests"} and corrupt>=19,"missing exact dual-owner defect evidence")
            proof={"source_sha256":source,"actual_dual_owners":owners,"actual_log_sha256":sha(run.stdout),
                "corrupt_controls":corrupt,"projection_controls":checks}
        finally:
            policy.write_bytes(pristine)
        # Separate paired diagnostic: original bad-body+original-contract
        # must already have failed both proof owners. Here alone the
        # matching wrong contract may prove that wrong semantics, still
        # same real no-fallback graph/axiom limit, then exact named native
        # assertion must refuse. No altered contract is exported.
        stage("matched-native-defect")
        matched=mutated(pristine,row,matched=True)
        require(sha(matched)==row["native_matched_sha256"],"wrong exact matched native source")
        policy.write_bytes(matched)
        try:
            source=snapshot_sha(location,rows,policy=sha(matched))
            report,result=positive(work,"matched-"+name,source,native=False)
            witness=matched_native(work,report,result,row)
        finally:
            policy.write_bytes(pristine)
        record={"id":name,"original_contract_proof_defect":proof,"separate_matched_contract_native_defect":witness}
        verified.append(record)
        receipt("mutation-"+name+".json",dict(LABELS,**record))
    require(len(verified)==9,"wrong final exact finite defect roster")
    for row in manifest["equivalents"]:
        changed=mutated(pristine,row)
        require(sha(changed)==row["source_sha256"],"wrong exact equivalent source")
        policy.write_bytes(changed)
        try:
            source=snapshot_sha(location,rows,policy=sha(changed))
            positive(work,"equivalent-"+row["id"],source)
        finally:
            policy.write_bytes(pristine)
    clean=snapshot_sha(location,rows)
    restored=positive(work,"restored",clean)
    require(clean==baseline[1]["source_sha256"] and restored[1]["root_proof_bytes"]==baseline[1]["root_proof_bytes"] and
            restored[1]["native"]["actual_test_names"]==baseline[1]["native"]["actual_test_names"],"restored proof/native identity differs")
    for target in GRAPH.ALL:
        for field in ("published_sha256","verdict_sha256","ledger_sha256"):
            require(restored[1]["materialized"][target][field]==baseline[1]["materialized"][target][field],
                    "restored actual publication/ledger differs")
    receipt("mutation-aggregate.json",dict(LABELS,results=verified,actual_equivalents=2,restored_exact=True))


def copy_verified(work,report,result):
    stage("installed-native-identity")
    parent=Path(os.environ["RUNNER_TEMP"])/"fang-a3-native-verified"
    parent.mkdir(mode=0o700)
    identities={}
    for name in (FIXTURE,GRAPH.NATIVE[0]):
        root=work/report["directory"]
        values,stamp=SHARED.leaf(root,work/"bazel-bin",name,128*1024*1024,True)
        approved=result["materialized"][name]
        require(sha(values)==approved["published_sha256"]==approved["verdict_sha256"] and
                len(values)==approved["bytes"] and values.startswith(b"\x7fELF\x02\x01"),"wrong installed actual proof-bound ELF")
        dest=parent/name
        fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700)
        with os.fdopen(fd,"wb") as file:
            file.write(values)
        physical,meta=regular(dest,128*1024*1024)
        require(physical==values and stat.S_IMODE(meta.st_mode)==0o700 and
                not dest.samefile(root/name),"wrong independent installed executable bytes/inode")
        identities[name]={"sha256":sha(physical),"bytes":len(physical)}
    receipt("installed-native.json",dict(LABELS,actual_proof_bound_images=identities,
         ignored_id=result["native"]["ignored_id"],ignored_name=GRAPH.IGNORED))
    return identities


def main():
    global EVIDENCE,GRAPH,PHYSICAL,FANG,UPSTREAM,CALL_TABLE,SHARED,MATERIAL,LOGS,STORE_LOGS,HELPER,LABELS,PART,PROVIDER,ENV,CODEC_ROWS
    parser=argparse.ArgumentParser()
    parser.add_argument("part",choices=("positive","mutations"))
    parser.add_argument("provider",choices=("isolated","system"))
    args=parser.parse_args()
    PART,PROVIDER=args.part,args.provider
    runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    EVIDENCE=runner/(NAME+"-"+PROVIDER+"-"+PART)
    EVIDENCE.mkdir(mode=0o700)
    ENV={"PATH":SAFE_PATH,"HOME":os.environ["HOME"],"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC",
         "RATTLE_WORKSPACE":os.environ["RATTLE_WORKSPACE"],"RATTLE_COMMIT":os.environ["RATTLE_COMMIT"],
         "GITHUB_ACTIONS":"true","CI":"true","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
    LABELS=labels()
    stage("source-pins-shape")
    receipt("pin-shape.json",dict(LABELS,actual_shape_controls=fixed_pin_controls(),
        fixed_sha256_count=len(PINS)+2,fixed_commit_count=3))
    stage("source-pins-physical-helper")
    PHYSICAL=exact_module("physical_native_owner",HERE/"physical_graph.py")
    stage("source-pins-fang-root")
    fang_root=Path(os.environ["FANG_SOURCE_ROOT"])
    require(fang_root==REPO/"fang-reference","wrong exact Fang checkout root")
    FANG=PHYSICAL.fang_source(fang_root)
    stage("source-pins-embedded-sql")
    source_identity=exact_module("native_owner_source_identity",HERE/"source_identity.py")
    pins=source_identity.verify(REPO,FANG[0])
    stage("source-pins-graph-helper")
    GRAPH=exact_module("native_owner_graph",HERE/"check_graph.py")
    stage("source-pins-flow-logs")
    LOGS=logs_module()
    stage("source-pins-store-logs")
    STORE_LOGS=exact_module("fixed_store_logs",FANG[0]/"packages/fang-session-store/ci/check_logs.py",PINS["store_logs"])
    stage("source-pins-build-ledger")
    load_build_ledger()
    stage("source-pins-store-hosted")
    HELPER=exact_module("fixed_store_hosted",FANG[0]/"packages/fang-session-store/ci/check_hosted.py",PINS["store_hosted"])
    stage("source-pins-store-material")
    MATERIAL=exact_module("fixed_store_material",FANG[0]/"packages/fang-session-store/ci/materialize.py",PINS["store_material"])
    stage("source-pins-shared-material")
    SHARED=exact_module("fixed_session_material",FANG[0]/"packages/fang-session/ci/materialize.py",PINS["shared_material"])
    stage("source-pins-committed-roster")
    rows,CODEC_ROWS=source_rows(pins)
    receipt("source.json",dict(LABELS,rows=rows,fang=FANG_PIN,rattle=PIN,
        scope=pins["scope"],codec_tree=pins["codec_tree"],source_marker=pins["source_marker_sha256"]))
    stage("pinned-tools")
    UPSTREAM=PHYSICAL.root_from_setup()
    CALL_TABLE=PHYSICAL.generated_calls(UPSTREAM)
    require(os.environ["RATTLE_COMMIT"]==PIN,"wrong exact setup Rattle commit")
    with tempfile.TemporaryDirectory(prefix="a3-native-status-") as raw:
        location=Path(raw)
        work=snapshot(location,rows)
        clean=snapshot_sha(location,rows)
        require(regular(work/".bazelversion",32)[0]==b"9.3.1\n","wrong actual Bazel pin")
        version=capture(["bazel","--version"],work,limit=512,timeout=60,env=ENV,separate=True)
        shape=HELPER.version_shape(version.returncode,version.stdout.decode("utf-8"),version.stderr.decode("utf-8"))
        require(info(work,"release")=="release 9.3.1","wrong actual Bazel release")
        receipt("toolchain.json",dict(LABELS,compiler_sha256=COMPILER,bazel="9.3.1",version_shape=shape,
            version_controls=HELPER.version_controls(),aquery_controls=HELPER.aquery_controls(STORE_LOGS),
            aquery_diagnostic_controls=aquery_diagnostic_controls(),call_table_count=len(CALL_TABLE),
            nightly_selection=nightly_channel_controls(work),build_diagnostic_controls=build_diagnostic_controls(),
            build_ledger_controls=build_ledger_controls(),forge_stream_controls=forge_stream_controls(work)))
        try:
            baseline=positive(work,"baseline",clean,controls=True)
            if PART=="mutations":
                mutations(work,location,rows,baseline)
            else:
                forge(work,baseline)
                require(snapshot_sha(location,rows)==clean,"external negative changed actual source")
                images=copy_verified(work,*baseline)
                # Rechecked exact source/graph/physical proof/native bytes
                # on this actual job. The same-job PG runner reads only the
                # two installed, independently materialized ELF identities.
                stage("actual-disposable-postgres")
                controller=REPO/"packages"/NAME/"ci/disposable-native.py"
                child_env={"PATH":"/usr/bin:/bin:/usr/sbin:/sbin","LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC",
                    "RUNNER_ENVIRONMENT":"github-hosted","RUNNER_TEMP":str(runner)}
                result=capture(["python3","-I","-B",str(controller),"--workspace",str(REPO),
                    "--reference",str(REPO/"atuin-reference"),"--head",LABELS["head"],"--base",LABELS["base"],
                    "--label",LABELS["run_id"]+"-"+LABELS["run_attempt"],"--native-sha256",images[FIXTURE]["sha256"],
                    "--harness-sha256",images[GRAPH.NATIVE[0]]["sha256"],"--ignored-test-id",baseline[1]["native"]["ignored_id"]],
                    REPO,limit=65536,timeout=1500,env=child_env,separate=True)
                safe_stage="none" if not result.stderr else "other"
                m=re.fullmatch(rb"fixed A3 native fixture refused at ([a-z0-9-]{1,60})\n",result.stderr)
                known={"entry","verified-native-elf","exact-merged-sql-fixture","actual-sql-preconditions",
                    "actual-native-status-owner","actual-native-owner-retirement","actual-native-advanced",
                    "advanced-late-expiry","advanced-late-cancel","advanced-precommit-cancel","advanced-precommit-loss",
                    "advanced-commit-uncertain","advanced-local-deadline","actual-native-restored-catalogue","safe-native-receipt"}
                if m is not None and m[1].decode("ascii") in known:
                    safe_stage=m[1].decode("ascii")
                receipt("postgres-command.json",dict(LABELS,actual_exit=result.returncode,stdout_sha256=sha(result.stdout),
                    stdout_bytes=len(result.stdout),stderr_sha256=sha(result.stderr),stderr_bytes=len(result.stderr),safe_refusal_stage=safe_stage))
                require(result.returncode==0 and not result.stdout and not result.stderr,"actual disposable A3 native PG refused")
                pg_root=runner/"fang-a3-empty-catalogue-evidence"
                pg_raw,_=regular(pg_root/"native-report.json",131072)
                sql_raw,_=regular(pg_root/"report.json",131072)
                pg=json.loads(pg_raw)
                require(pg["head"]==LABELS["head"] and pg["base"]==LABELS["base"] and
                    pg["run_attempt"]==LABELS["run_id"]+"-"+LABELS["run_attempt"] and
                    pg["native_sha256"]==images[FIXTURE]["sha256"] and
                    pg["harness_sha256"]==images[GRAPH.NATIVE[0]]["sha256"] and
                    pg["sql_fixture_report_sha256"]==sha(sql_raw) and len(pg["advanced_actual_cases"])==6 and
                    pg["ignored_direct_test_id"]==baseline[1]["native"]["ignored_id"],
                    "wrong exact graph/native/PG association")
                receipt("postgres.json",dict(LABELS,native_report=pg,sql_report_sha256=sha(sql_raw)))
            require(snapshot_sha(location,rows)==clean and source_rows(pins)[0]==rows,"restored committed source mismatch")
        finally:
            shut=capture(["bazel","shutdown"],work,limit=16384,timeout=120,env=ENV,separate=True)
            require(shut.returncode==0,"exact isolated Bazel cleanup refused")
    stage("complete")
    receipt("complete.json",dict(LABELS,source_sha256=clean,actual_native=True,actual_proof=True,
        actual_postgres=PART=="positive",actual_mutations=PART=="mutations",no_production_or_benchmark=True))
    print("Exact hosted A3 native status owner scope complete",flush=True)


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        if EVIDENCE is not None and EVIDENCE.is_dir() and not EVIDENCE.is_symlink():
            receipt("failure.json",{"stage":STAGE,"kind":type(error).__name__})
        raise SystemExit("Exact hosted A3 native status owner refused at "+STAGE) from None
