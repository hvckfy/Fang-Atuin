"""Private fixture gate. Only the exact GitHub-hosted ordinary loopback case.

No production, authentication, provider, database, external target or
benchmark. Captured compiler/build/test output is bounded and not printed.
Only fixed scoped receipts survive an owned scratch directory cleanup.
"""
import collections
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
PREFIX = "fixtures/owned-detached-completion/"
CODEC_PREFIX = "packages/atuin-auth-codec/"
FLOW = "packages/atuin-protected-auth-flow/ci/"
WORKFLOW = ".github/workflows/owned-detached-completion.yml"
FANG = "b3321b8946c1f4387b4ba1ea68dca6bb80c7378d"
FANG_TREE = "85e395c475089a003d36a9223fbddb3a55e244d4"
RATTLE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
RATTLE_TREE = "9493ee9075eac51400db09d3dbdb5c37357a0a0f"
COMPILER = "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"
TEST_SETUP = "49ba08927c3c556c52c6f771eaca362a0dbd1b6e19fd2667c61d92c33a32278a"
MANIFEST = "fcc33541a9fbf35f0e500db850274fe7ce5a5f96d37ee015144176980cf8a40d"
HELPERS = {
    "check_graph.py": "7f352886fdf6acabfb0eb6202ced3ed6afb08b0980794e5f14f3f7a89298421e",
    "pins.py": "73b5398c1f02210f40fa5de3ccad723378ca87e7617c9d2a7d4199737b060c36",
    "source_identity.py": "054d391ad16d1cf5b421dcc06450a768d48b019c5443728cb98021d2e312cfdb",
    "check_logs.py": "61f99f6bf31e4f3f6443d7d2f5205a271b9257497bc3bcebf6020724915141d5",
}
GATE_GRAPH = "75385e2dcad02979d596d794ff705db1edb363a5120bcf81101fc0382c4fc155"
BASE_FILES = (".bazelversion", ".gitignore", "BUILD.bazel", "MODULE.bazel",
              "README.md", "proofs/Lib.antt", "src/lib.rt", "src/policy.rt",
              "tests/owned_completion.rt", "source-pins.json")
GATE_FILES = ("ci/check_graph.py", "ci/check_hosted.py", "ci/ACCEPTANCE.md")
PROGRAMS = ("owned_completion", "owned_completion.baseline")
TESTS = tuple(x + "_test" for x in PROGRAMS)
POLICY = "src/policy.rt"
HEX = re.compile(r"[0-9a-f]{40}")
SAFE = re.compile(r"[A-Za-z0-9_.+/-]+")
CAP = 128 * 1024 * 1024
MAX_LOG = 32 * 1024 * 1024
MAX_ERR = 1024 * 1024
STAGE = "preflight"
EVIDENCE = None
identity = None
base_graph = None
fixture_graph = None
logs = None

def require(ok, reason):
    if not ok:
        raise AssertionError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()

def stage(name):
    global STAGE
    require(re.fullmatch(r"[a-z0-9-]+", name), "wrong fixed stage")
    STAGE = name
    print("OWNED_COMPLETION_STAGE " + name, flush=True)

def receipt(name, data):
    require(re.fullmatch(r"[a-z0-9-]+\.json", name), "wrong fixed receipt path")
    path = EVIDENCE / name
    raw=canonical(data)+b"\n"
    require(len(raw)<=CAP,"bounded sanitized receipt")
    with path.open("xb") as out:
        out.write(raw)

def initial_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and first.st_size <= CAP, "wrong helper file")
        data = stream.read(CAP + 1)
        final = os.fstat(stream.fileno())
    at = path.lstat()
    stamp = lambda x: (x.st_dev,x.st_ino,x.st_mode,x.st_size,x.st_ctime_ns,x.st_mtime_ns)
    require(len(data) == first.st_size and stamp(first) == stamp(final) == stamp(at),
            "changing helper file")
    return data

def exact_module(name, path, digest):
    require(sha(initial_regular(path)) == digest, "wrong independently pinned helper bytes")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def preflight():
    global identity, base_graph, fixture_graph, logs
    # All imports are private finite reviewed source with exact content pins.
    for rel, digest in HELPERS.items():
        require(sha(initial_regular(REPO / FLOW / rel)) == digest,
                "wrong existing helper pin")
    require(sha(initial_regular(HERE / "check_graph.py")) == GATE_GRAPH,
            "wrong exact new graph checker")
    identity = exact_module("owned_sources", REPO / FLOW / "source_identity.py",
                            HELPERS["source_identity.py"])
    base_graph = exact_module("owned_base_graph", REPO / FLOW / "check_graph.py",
                              HELPERS["check_graph.py"])
    logs = exact_module("owned_proof_logs", REPO / FLOW / "check_logs.py",
                        HELPERS["check_logs.py"])
    fixture_graph = exact_module("owned_graph", HERE / "check_graph.py", GATE_GRAPH)

def git(root, *args):
    return identity.git(root, *args).decode("utf-8", errors="strict")

def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result

def nonfinite(_):
    raise AssertionError("nonfinite JSON value")

def finite(raw):
    value = float(raw)
    require(math.isfinite(value), "nonfinite JSON number")
    return value

def parse_json(data):
    return json.loads(data.decode("utf-8", errors="strict"), object_pairs_hook=unique_pairs,
                      parse_constant=nonfinite, parse_float=finite)

def event_identity():
    env = os.environ
    head, parent = env.get("ATUIN_HEAD", ""), env.get("ATUIN_BASE", "")
    require(env.get("GITHUB_ACTIONS") == "true" and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("RUNNER_OS") == "Linux" and env.get("RUNNER_ARCH") == "X64"
            and env.get("GITHUB_REPOSITORY", "").lower() == "hvckfy/fang-atuin"
            and all(HEX.fullmatch(x) and x != "0"*40 for x in (head, parent)),
            "wrong exact hosted context")
    event = parse_json(initial_regular(Path(env["GITHUB_EVENT_PATH"])))
    kind = env["GITHUB_EVENT_NAME"]
    require(event["repository"]["full_name"].lower() == "hvckfy/fang-atuin"
            and event["repository"]["default_branch"] == "main", "wrong event repository")
    if kind == "pull_request":
        pr = event["pull_request"]
        require(pr["head"]["sha"] == head and pr["base"]["sha"] == parent and
                pr["head"]["repo"]["full_name"].lower() == "hvckfy/fang-atuin" and
                pr["base"]["repo"]["full_name"].lower() == "hvckfy/fang-atuin" and
                pr["base"]["ref"] == "main", "wrong same-repository PR")
    elif kind == "push":
        require(env["GITHUB_REF"] == event["ref"] == "refs/heads/main" and
                event["after"] == head == env["GITHUB_SHA"] and event["before"] == parent,
                "wrong main push")
    elif kind == "workflow_dispatch":
        require(env["GITHUB_REF"] == "refs/heads/main" and head == parent == env["GITHUB_SHA"],
                "wrong default-branch dispatch")
    else:
        raise AssertionError("wrong exact event kind")
    require(git(REPO, "rev-parse", "HEAD") == head + "\n" and
            git(REPO, "status", "--porcelain", "--untracked-files=no") == "",
            "wrong clean actual checkout")
    tree = git(REPO, "rev-parse", "HEAD^{tree}").strip()
    run, attempt = env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"]
    require(HEX.fullmatch(tree) and all(re.fullmatch(r"[1-9][0-9]{0,20}", x) for x in (run, attempt)),
            "wrong exact hosted source/run identity")
    return {"head": head, "base": parent, "tree": tree, "event": kind,
            "run_id": run, "run_attempt": attempt, "fang": FANG, "fang_tree": FANG_TREE,
            "rattle": RATTLE, "rattle_tree": RATTLE_TREE, "bazel": "9.3.1"}

def verify_rows(root, rows, expected):
    require(set(rows) == set(expected), "wrong exact tracked source roster")
    result = {}
    for name in sorted(expected):
        mode, role, want = rows[name]
        data, st = identity.regular(root / name)
        require((mode, role) == ("100644", "blob") and blob(data) == want and
                not st.st_mode & stat.S_IXUSR, "wrong actual tracked source bytes or mode")
        result[name] = {"git_blob": want, "bytes": len(data), "sha256": sha(data), "mode": mode}
    return result

def pinned_manifest(info):
    files = [PREFIX + x for x in (*BASE_FILES, *GATE_FILES)] + [WORKFLOW]
    rows = identity.tree(REPO, info["head"], PREFIX.rstrip("/"), WORKFLOW)
    fixed = verify_rows(REPO, rows, files)
    data = identity.regular(REPO / PREFIX / "source-pins.json")[0]
    require(sha(data) == MANIFEST, "wrong sealed source manifest")
    manifest = parse_json(data)
    require(manifest["schema"] == 1 and manifest["repository"] == "hvckfy/Fang-Atuin" and
            manifest["fixture"] == PREFIX.rstrip("/") and manifest["bazel"] == "9.3.1" and
            manifest["fang"] == {"repository":"hvckfy/Rattle-Fang","commit":FANG,"tree":FANG_TREE} and
            manifest["rattle"] == {"repository":"anthropics/rattle","commit":RATTLE,"strip_prefix":"rattle"},
            "wrong fixed fixture source identity")
    fixture = manifest["fixture_sources"]
    require(len(fixture) == 9 and {x["path"] for x in fixture} ==
            {PREFIX + x for x in BASE_FILES if x != "source-pins.json"},
            "wrong sealed nine source rows")
    for row in fixture:
        require({k:v for k,v in row.items() if k != "path"} == fixed[row["path"]],
                "wrong sealed fixture file")
    source = manifest["codec_source"]
    require(source["observed_base"] == "4138ede8ad5be8cd607d07654439e1939bb2889a" and
            source["subtree"] == "8865b857ba3442c4d2a4aca6739c8dc02fd7db78" and
            git(REPO, "rev-parse", info["head"] + ":" + CODEC_PREFIX.rstrip("/")).strip() ==
            source["subtree"], "wrong separately pinned local codec subtree")
    codec_rows = source["files"]
    require(len(codec_rows) == 15 and len({x["path"] for x in codec_rows}) == 15 and
            all(x["path"].startswith(CODEC_PREFIX) for x in codec_rows), "wrong exact local codec roster")
    codec = verify_rows(REPO, identity.tree(REPO, info["head"], CODEC_PREFIX.rstrip("/")),
                        [r["path"] for r in codec_rows])
    for row in codec_rows:
        require({k:v for k,v in row.items() if k != "path"} == codec[row["path"]],
                "wrong separately pinned local codec bytes")
    helper_rows = identity.tree(REPO, info["head"], *(FLOW+x for x in HELPERS))
    helpers = verify_rows(REPO, helper_rows, [FLOW+x for x in HELPERS])
    require(all(helpers[FLOW+x]["sha256"] == digest for x,digest in HELPERS.items()),
            "wrong tracked reused helper identity")
    source_material = {"fixture_and_gate": fixed, "codec": codec, "helpers": helpers}
    receipt("source.json", dict(info, manifest_sha256=MANIFEST, **source_material))
    return fixed, codec, source_material

def upstream_sources():
    fang = REPO / "fang-reference"
    require(not fang.is_symlink() and fang.is_dir() and
            git(fang, "rev-parse", "HEAD") == FANG + "\n" and
            git(fang, "rev-parse", "HEAD^{tree}") == FANG_TREE + "\n" and
            git(fang, "status", "--porcelain", "--untracked-files=no") == "",
            "wrong immutable Fang source root")
    ft = identity.tree(fang, FANG, directories=True)
    names = {p for p, r in ft.items() if r[1] == "blob" and p.startswith(("src/", "specs/", "lemmas/", "proofs/"))}
    require(names == set(fixture_graph.FANG_SRC + fixture_graph.FANG_SPECS + fixture_graph.FANG_PROOFS),
            "wrong exact Fang source/contract/proof roster")
    rattle, repo, rt = identity.root_from_setup()
    require(git(repo, "rev-parse", "HEAD^{tree}") == RATTLE_TREE + "\n", "wrong exact Rattle tree")
    return fang, ft, rattle, repo, rt

def copy_source(root, rows):
    for name, row in rows.items():
        data, _ = identity.regular(REPO/name)
        require(sha(data) == row["sha256"] and blob(data) == row["git_blob"], "changing source snapshot")
        path = root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)
        require(not path.stat().st_mode & stat.S_IXUSR, "wrong scratch source mode")

def snapshot(root, rows, mutable=None):
    results = {}
    for name, row in rows.items():
        data, mode = identity.regular(root/name)
        wanted = mutable if mutable is not None and name == PREFIX+POLICY else row["sha256"]
        require(sha(data)==wanted and not mode.st_mode & stat.S_IXUSR, "wrong isolated exact source")
        results[name] = sha(data)
    return sha(canonical(results))

def run_command(argv, work, env, *, cap=MAX_LOG, split=False, seconds=3600):
    # The only subprocess group created here belongs to this private job.
    # Hard pipe ceilings and one monotonic deadline; neither stream is printed.
    proc = subprocess.Popen(argv, cwd=work, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE if split else subprocess.STDOUT,
        start_new_session=True, close_fds=True)
    streams = selectors.DefaultSelector()
    streams.register(proc.stdout, selectors.EVENT_READ, 0)
    if split:
        streams.register(proc.stderr, selectors.EVENT_READ, 1)
    data = [bytearray(), bytearray()]
    limit = (cap, MAX_ERR)
    end = time.monotonic() + seconds
    try:
        while streams.get_map():
            left = end-time.monotonic()
            require(left>0, "bounded command deadline")
            for key, _ in streams.select(min(left, 1)):
                chunk = os.read(key.fileobj.fileno(), min(65536, limit[key.data]+1-len(data[key.data])))
                if not chunk:
                    streams.unregister(key.fileobj)
                else:
                    data[key.data].extend(chunk)
                    require(len(data[key.data])<=limit[key.data], "bounded command output")
        left = end-time.monotonic()
        require(left>0, "bounded command exit deadline")
        status = proc.wait(timeout=left)
        return SimpleNamespace(returncode=status,stdout=bytes(data[0]),stderr=bytes(data[1]))
    finally:
        streams.close()
        if proc.returncode is None:
            try: os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError: pass
            proc.wait(timeout=10)
        proc.stdout.close()
        if split:
            proc.stderr.close()

def stdio(run):
    result = {"exit":run.returncode,"stdout_bytes":len(run.stdout),"stdout_sha256":sha(run.stdout),
              "stderr_bytes":len(run.stderr),"stderr_sha256":sha(run.stderr)}
    for n in ("stdout","stderr"):
        raw=getattr(run,n)
        try:
            text=raw.decode("utf-8",errors="strict")
        except UnicodeError:
            result[n+"_utf8"]=False
        else:
            result[n+"_utf8"]=True
            result[n+"_failure_lines"]=sum(bool(logs.BROKEN.search(x)) for x in text.split("\n"))
    return result

class Bazel:
    def __init__(self, work, private, upstream, cached):
        self.work,self.private,self.upstream=work,private,upstream
        home = private/"home"
        home.mkdir()
        self.env={"HOME":str(home),"PATH":"/usr/bin:/bin:/usr/local/bin",
                  "LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC","TMPDIR":str(private)}
        executable=shutil.which("bazel", path=self.env["PATH"])
        require(executable is not None, "missing hosted Bazel launcher")
        self.base=[executable,"--batch","--ignore_all_rc_files",
                   "--output_user_root="+str(private/"bazel-user"),
                   "--output_base="+str(private/"bazel-output")]
        self.flags=["--override_module=rattle="+str(upstream[2]),
                    "--override_module=fang="+str(upstream[0]),
                    "--sandbox_default_allow_network=false","--sandbox_enable_loopback_device=true",
                    "--color=no","--curses=no","--enable_runfiles"]
        if cached is not None:
            self.flags += ["--disk_cache="+str(cached)]
        run=run_command([executable,"--version"],work,self.env,cap=16384,split=True,seconds=600)
        receipt("bazel-version.json",stdio(run))
        require(run.returncode==0 and run.stdout==b"bazel 9.3.1\n" and
                self.info("release")=="release 9.3.1", "wrong exact Bazel version")

    def command(self,name,*args,cap=MAX_LOG,split=False,seconds=3600):
        return run_command(self.base+[name,*self.flags,*args],self.work,self.env,
                           cap=cap,split=split,seconds=seconds)

    def info(self,name):
        run=self.command("info",name,cap=16384,split=True,seconds=600)
        require(run.returncode==0 and run.stdout.endswith(b"\n") and run.stdout.count(b"\n")==1
                and b"\r" not in run.stdout, "wrong exact Bazel info")
        return run.stdout[:-1].decode("utf-8",errors="strict")

    def paths(self):
        result={n:Path(self.info(n)) for n in ("execution_root","install_base","bazel-bin","bazel-testlogs")}
        require(all(p.is_absolute() for p in result.values()) and all(result[n].is_dir() for n in
                    ("execution_root","install_base","bazel-bin")),"missing actual Bazel roots")
        require(result["execution_root"].resolve(strict=True).is_relative_to(self.private),
                "wrong owned output root")
        return result

def clean_lines(run):
    require(run.returncode==0 and not run.stderr,"wrong successful build exit")
    text=run.stdout.decode("utf-8",errors="strict")
    require(text.endswith("\n") and not logs.NATIVE_NON_LF_CONTROL.search(text),"wrong build stream framing")
    lines=text[:-1].split("\n")
    terminals=[x for x in lines if re.match(r"^(?:INFO: Build completed|ERROR: Build did|ERROR: Build completed)",x)]
    require(len(terminals)==1 and re.fullmatch(r"INFO: Build completed successfully, [1-9][0-9]* total actions?",terminals[0])
            and not any(logs.BROKEN.search(x) for x in lines), "wrong unique actual build success")
    return lines

def query(bazel, name, source):
    expression="deps(set(//:owned_input_policy //:owned_input_policy.tests //:owned_completion //:owned_completion.baseline //:owned_completion_test //:owned_completion.baseline_test))"
    run=bazel.command("aquery",expression,"--include_artifacts","--include_commandline",
                      "--include_param_files","--include_file_write_contents","--output=jsonproto",
                      cap=CAP,split=True)
    receipt(name+"-aquery-stdio.json",stdio(run))
    require(run.returncode==0 and bool(run.stdout),"actual aquery refused")
    diag=run.stderr.decode("utf-8",errors="strict")
    require(not logs.NATIVE_NON_LF_CONTROL.search(diag) and
            not any(logs.BROKEN.search(x) for x in diag.split("\n")), "wrong aquery output")
    value=parse_json(run.stdout)
    require(type(value) is dict and all(type(value.get(k)) is list and value[k] and
        all(type(row) is dict for row in value[k]) for k in ("actions","targets","pathFragments","artifacts","depSetOfFiles")),
        "wrong exact aquery envelope")
    report=fixture_graph.checked(base_graph,value)
    report["raw_graph_sha256"]=sha(run.stdout)
    report["source_sha256"]=source
    return value,report

def exact_link(root, rows, relative):
    # Every actual symlink component is read as its own Git mode 120000
    # blob and compared to its literal link text. The final referent is
    # confined to, and byte/mode-checked against, the same pinned Git tree.
    require(SAFE.fullmatch(relative) and not relative.startswith("/") and ".." not in relative.split("/"),
            "wrong selected source path")
    pending=collections.deque(relative.split("/"))
    done, links, stamps=[],[],[]
    stamp=lambda st:(st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_ctime_ns,st.st_mtime_ns)
    while pending:
        part=pending.popleft()
        if part in ("","."): continue
        if part=="..":
            require(bool(done),"pinned link escapes")
            done.pop()
            continue
        logical="/".join([*done,part])
        require(logical in rows,"missing pinned link component")
        path=root/logical
        mode,role,want=rows[logical]
        observed=path.lstat()
        if stat.S_ISLNK(observed.st_mode):
            require((mode,role)==("120000","blob") and len(links)<16 and
                    all(x["path"]!=logical for x in links),"wrong pinned symlink kind/depth")
            text=os.readlink(path)
            encoded=os.fsencode(text)
            require(text and not text.startswith("/") and b"\0" not in encoded and blob(encoded)==want,
                    "wrong exact pinned symlink text")
            links.append({"path":logical,"mode":mode,"git_blob":want,"link_text_sha256":sha(encoded)})
            require(stamp(path.lstat())==stamp(observed),"changing pinned symlink")
            stamps.append((path,stamp(observed),encoded))
            pending.extendleft(reversed(text.split("/")))
        elif stat.S_ISDIR(observed.st_mode):
            require((mode,role)==("040000","tree"),"wrong pinned directory")
            done.append(part)
        else:
            require(not pending and role=="blob" and mode in ("100644","100755"),"wrong pinned file kind")
            data,st=identity.regular(path)
            require(blob(data)==want and bool(st.st_mode&stat.S_IXUSR)==(mode=="100755"),
                    "wrong pinned referent bytes/mode")
            for link,initial,text in stamps:
                require(stamp(link.lstat())==initial and os.fsencode(os.readlink(link))==text and
                        stamp(link.lstat())==initial,"changing pinned symlink referent chain")
            return path,data,{"links":links,"referent":logical,"git_blob":want,"mode":mode}
    raise AssertionError("pinned source did not resolve to a file")

def physical_sources(bazel, report, paths, local_rows, mutable, controls=False):
    fang,ft,rattle,repo,rt=bazel.upstream
    exe=paths["execution_root"]
    roots={"external/rattle+":rattle,"external/fang+":fang,
           "external/atuin_auth_codec+":bazel.work.parent.parent/CODEC_PREFIX.rstrip("/")}
    require(all((exe/key).samefile(value) for key,value in roots.items()),"wrong physical exact Bzlmod root")
    selected={x for x in report["selected"] if not x.startswith("bazel-out/")}
    result,calls={},set()
    for name in sorted(selected):
        require(SAFE.fullmatch(name) and not name.startswith("/") and ".." not in name.split("/"),"wrong selected physical source")
        actual=(exe/name).resolve(strict=True)
        data,st=identity.regular(actual)
        row={"bytes":len(data),"sha256":sha(data)}
        if name=="external/rattle+/build/rattle":
            expected=rattle/"build/rattle"
            require(sha(data)==COMPILER and actual.samefile(expected) and st.st_mode&stat.S_IXUSR,
                    "wrong configured input compiler")
        elif name.startswith("external/rattle+/"):
            expected,want,pin=exact_link(repo,rt,"rattle/"+name.removeprefix("external/rattle+/"))
            require(actual.samefile(expected) and data==want,"wrong Rattle graph physical referent")
            row.update(pin)
        elif name.startswith("external/fang+/"):
            relative=name.removeprefix("external/fang+/")
            expected,want,pin=exact_link(fang,ft,relative)
            require(actual.samefile(expected) and data==want,"wrong Fang graph physical referent")
            row.update(pin)
        elif name.startswith("external/atuin_auth_codec+/"):
            rel=name.removeprefix("external/atuin_auth_codec+/")
            expected=bazel.work.parent.parent/CODEC_PREFIX/rel
            require(actual.samefile(expected) and sha(data)==local_rows[CODEC_PREFIX+rel]["sha256"],"wrong actual codec input")
        elif name.startswith("external/rattle++call_table+call_table/src/"):
            rel=name.removeprefix("external/rattle++call_table+call_table/src/")
            require(rel in base_graph.pins.CALL_TABLE_SHA256 and
                    sha(data)==base_graph.pins.CALL_TABLE_SHA256[rel] and not st.st_mode&stat.S_IXUSR,
                    "wrong independently pinned generated bytes")
            calls.add(rel)
        elif name==base_graph.COMPILER_SETUP:
            expected=paths["install_base"]/"embedded_tools/tools/genrule/genrule-setup.sh"
            require(data==identity.regular(expected.resolve(strict=True))[0],"wrong actual Bazel Genrule setup")
        else:
            require(name in (*fixture_graph.POLICY_SRC,"proofs/Lib.antt",fixture_graph.LOCAL_PROGRAM),
                    "wrong selected local fixture input")
            expected=bazel.work/name
            wanted=mutable if name==POLICY else local_rows[PREFIX+name]["sha256"]
            require(actual.samefile(expected) and sha(data)==wanted,"wrong actual fixture input")
        result[name]=row
    require(calls==set(base_graph.pins.CALL_TABLE_SHA256),"wrong generated call-table census")
    linked=[(name,row) for name,row in result.items() if name.startswith("external/rattle+/") and row.get("links")]
    require(bool(linked),"missing actual selected Rattle link census")
    checked=[]
    if controls:
        name,row=linked[0]
        relative="rattle/"+name.removeprefix("external/rattle+/")
        link=row["links"][0]["path"]
        leaf=row["referent"]
        mode,role,digest=rt[leaf]
        wrongs=(("link-mode",link,("100644","blob",rt[link][2])),
                ("link-text",link,("120000","blob","0"*40)),
                ("referent-digest",leaf,(mode,role,"0"*40)),
                ("referent-mode",leaf,("100755" if mode=="100644" else "100644",role,digest)))
        for control,path,wrong in wrongs:
            require(rt[path]!=wrong,"metadata control unchanged")
            altered=dict(rt)
            altered[path]=wrong
            try: exact_link(repo,altered,relative)
            except AssertionError: checked.append(control)
            else: raise AssertionError("corrupt actual link metadata accepted")
        require(len(checked)==4 and exact_link(repo,rt,relative)[2]["links"]==row["links"],
                "wrong restored actual link metadata")
    return {"rows":result,"linked_rattle_sources":len(linked),"link_metadata_controls":checked}

def materialize(bazel, report, paths):
    exe=paths["execution_root"]
    directory=report["directory"]
    require((exe/directory).samefile(paths["bazel-bin"]),"wrong configured bazel-bin alias")
    info={}
    for path in report["material"]:
        actual=exe/path
        data,st=identity.regular(actual)
        if not path.endswith((".below",".records",".layouts",".rtc",".rtg")):
            require(bool(data),"empty required selected materialized proof/compiler product")
        if path==report["compiler"]:
            require(sha(data)==COMPILER and st.st_mode&stat.S_IXUSR,"wrong selected configured compiler")
        info[path]={"bytes":len(data),"sha256":sha(data)}
    for row in report["records"].values():
        if set(row["outputs"]).intersection(report["selected"]):
            for path in row["tree_outputs"]:
                if path in report["selected"]:
                    target=exe/path
                    require(not target.is_symlink() and target.is_dir(),"wrong actual selected proof tree")
    images={}
    for program in PROGRAMS:
        pub=exe/directory/program
        verdict=exe/directory/(program+".verdict")
        data,st=identity.regular(pub)
        source,pr=identity.regular(verdict)
        require(data==source and len(data)>=64 and data[:6]==b"\x7fELF\x02\x01" and
                data[18:20]==b"\x3e\x00" and st.st_mode&stat.S_IXUSR and pr.st_mode&stat.S_IXUSR and
                (st.st_dev,st.st_ino)!=(pr.st_dev,pr.st_ino) and pub.samefile(paths["bazel-bin"]/program),
                "wrong actual verdict/publication ELF identity")
        ledger=verdict.with_name(verdict.name+".axioms")
        require(not ledger.exists() and not ledger.is_symlink(),"unexpected physical axiom ledger")
        wrapper=exe/directory/(program+"_test.sh")
        script,mode=identity.regular(wrapper)
        require(script==fixture_graph.wrapper_bytes(program) and mode.st_mode&stat.S_IXUSR,
                "wrong exact materialized ordinary test wrapper")
        images[program]={"sha256":sha(data),"bytes":len(data),"publish_distinct_inode":True,
                         "wrapper_sha256":sha(script)}
    setup=paths["install_base"]/"embedded_tools/tools/test/test-setup.sh"
    setup_data,setup_mode=identity.regular(setup.resolve(strict=True))
    require(sha(setup_data)==TEST_SETUP and setup_mode.st_mode&stat.S_IXUSR,"wrong exact pinned Bazel test setup")
    for row in report["test_runners"].values():
        actual=(exe/row["test_setup"]).resolve(strict=True)
        require(identity.regular(actual)[0]==setup_data,"wrong actual graph test setup bytes")
    return {"products":info,"images":images,"test_setup_sha256":TEST_SETUP}

def test_log(target):
    return ('exec ${PAGER:-/usr/bin/less} "$0" || exit 1\n' +
            "Executing tests from //:"+target+"\n"+"-"*77+"\nexited with 0\n").encode()

def verified_runfiles(report, paths, material, target, program):
    runner=report["test_runners"][target]
    exe=paths["execution_root"]
    require(runner["wrapper"]==report["directory"]+"/"+target+".sh" and
            runner["wrapper_alias"]=="./"+target+".sh" and
            runner["binary"]==report["directory"]+"/"+program,
            "wrong exact named runner artifact association")
    wrapper=exe/runner["wrapper"]
    pub=exe/runner["binary"]
    # The pinned setup script strips the leading ./ from the authorized
    # wrapper word and resolves TEST_WORKSPACE/EXE in its actual runfiles.
    root=wrapper.with_name(wrapper.name+".runfiles")/"_main"
    wrapper_alias=root/runner["wrapper_alias"]
    image_alias=root/program
    data,mode=identity.regular(wrapper)
    binary,st=identity.regular(pub)
    expected=material["images"][program]
    require(wrapper_alias.is_file() and wrapper_alias.samefile(wrapper) and
            wrapper.samefile(paths["bazel-bin"]/(target+".sh")) and
            sha(data)==expected["wrapper_sha256"] and mode.st_mode&stat.S_IXUSR,
            "wrong actual named wrapper runfile/bytes")
    require(image_alias.is_file() and image_alias.samefile(pub) and
            pub.samefile(paths["bazel-bin"]/program) and sha(binary)==expected["sha256"] and
            len(binary)==expected["bytes"] and st.st_mode&stat.S_IXUSR,
            "wrong actual named runfile image")
    return ({"binary_sha256":sha(binary),"wrapper_sha256":sha(data),
             "runner_argv_sha256":runner["argv_sha256"],"runfile_same_inode":True,
             "wrapper_runfile_same_inode":True},
            (st.st_dev,st.st_ino,mode.st_dev,mode.st_ino))

def test_receipt(bazel, name, report, paths, material):
    witnesses={}
    for target,program in zip(TESTS,PROGRAMS):
        before=verified_runfiles(report,paths,material,target,program)
        run=bazel.command("test","//:"+target,"--test_strategy=linux-sandbox",
                          "--nocache_test_results","--test_output=all","--test_timeout=180",
                          seconds=900)
        receipt(name+"-"+target.replace(".","-").replace("_","-")+"-stdio.json",stdio(run))
        lines=clean_lines(run)
        passed=[x for x in lines if re.fullmatch(r"//:"+re.escape(target)+r" +PASSED in [0-9]+(?:\.[0-9]+)?s",x)]
        require(len(passed)==1 and lines.count("Executed 1 out of 1 test: 1 test passes.")==1,
                "wrong exact fresh named native result")
        exe=paths["execution_root"]
        actual=exe/report["test_runners"][target]["log"]
        require(actual.samefile(paths["bazel-testlogs"]/target/"test.log"),"wrong actual named test log alias")
        data,_=identity.regular(actual)
        require(data==test_log(target),"wrong exact native status/output enclosure")
        after=verified_runfiles(report,paths,material,target,program)
        require(after==before,"actual named wrapper/image identity changed")
        extra={}
        for leaf in ("test.xml","test.cache_status"):
            physical=actual.parent/leaf
            require(physical.samefile(paths["bazel-testlogs"]/target/leaf),"wrong declared test output alias")
            payload,_=identity.regular(physical)
            require(bool(payload),"empty declared named test output")
            extra[leaf]={"sha256":sha(payload),"bytes":len(payload)}
        witnesses[target]={"exit":0,"log_sha256":sha(data),**after[0],
                           "declared_test_outputs":extra,"test_log_bytes":len(data),
                           "runfile_identity_stable_before_after":True,"fresh_test":True,
                           "linux_sandbox_fixed_loopback_configuration":True}
    return witnesses

def positive(bazel,variant,info,root,rows,expected,controls=False):
    stage(variant+"-graph")
    snap=snapshot(root,rows,expected)
    raw,report=query(bazel,variant,snap)
    if controls:
        report["controls"]=fixture_graph.graph_controls(base_graph,raw,{k:v for k,v in report.items()
                                                  if k not in ("raw_graph_sha256","source_sha256")})
    receipt(variant+"-graph.json",dict(info,**report))
    stage(variant+"-build")
    run=bazel.command("build","//:owned_input_policy","//:owned_input_policy.tests",
                      *( "//:"+x for x in (*PROGRAMS,*TESTS)))
    receipt(variant+"-build-stdio.json",stdio(run))
    clean_lines(run)
    paths=bazel.paths()
    stage(variant+"-physical")
    physical=physical_sources(bazel,report,paths,rows,expected,controls)
    proof=materialize(bazel,report,paths)
    receipt(variant+"-physical.json",dict(info,source_sha256=snap,sources=physical,**proof))
    stage(variant+"-named-native")
    tests=test_receipt(bazel,variant,report,paths,proof)
    stage(variant+"-post-native-physical")
    after=physical_sources(bazel,report,paths,rows,expected)
    fields={"rows","linked_rattle_sources","link_metadata_controls"}
    require(set(physical)==set(after)==fields and after["link_metadata_controls"]==[],
            "wrong post-native physical source projection fields")
    projected_before={k:v for k,v in physical.items() if k!="link_metadata_controls"}
    projected_after={k:v for k,v in after.items() if k!="link_metadata_controls"}
    require(projected_after==projected_before and materialize(bazel,report,paths)==proof and
            snapshot(root,rows,expected)==snap,"actual native proof/physical source changed")
    receipt(variant+"-native.json",dict(info,source_sha256=snap,tests=tests,
            physical_source_projection_sha256=sha(canonical(projected_after)),
            physical_sources_rechecked=True))
    return {"source_sha256":snap,"graph_sha256":report["raw_graph_sha256"],"images":proof["images"],"tests":tests}

# Scalar-only fixture predicate controls, never a transport/authentication
# bypass or unproved executable. Each original contract stays byte-exact.
VARIANTS=(
    ("reservation","reserve_input","active == 0 && initialized <= 96",
     "active <= 1 && initialized <= 96","initialized <= 96 && active == 0"),
    ("copy-width","input_fits","body <= 64 && media <= 32",
     "body <= 65 && media <= 32","media <= 32 && body <= 64"),
)

def scalar_refusal(run,function,source):
    # Reuse the exact pinned strict dual-owner error envelope and renderer
    # (including bounded known wrapped reason variants) without editing its
    # existing source or broadening accepted failure diagnostics.
    logs.OWNERS=("//:owned_input_policy","//:owned_input_policy.tests")
    logs.ACTION=re.compile(
        r"ERROR: \S+/BUILD\.bazel:[1-9][0-9]*:[1-9][0-9]*: Checking the theorem of "
        r"(//:owned_input_policy(?:\.tests)?) failed: \(Exit 1\): rattle failed: "
        r"error executing RattleTheorem command \(from _library rule target \1\) .*")
    logs.FAILED_BUILD=re.compile(r"Target //:owned_input_policy(?:\.tests)? failed to build|"
                                 r"Use --verbose_failures to see the command lines of failed build steps\.")
    declarations=[i for i,line in enumerate(source.split("\n"),1) if re.match(r"^pub fn "+function+r"\b",line)]
    require(len(declarations)==1 and not run.stderr,"wrong exact scalar owner anchor")
    def read(path):
        require(path==POLICY,"wrong scalar diagnostic source")
        return source
    result=logs.refusals(SimpleNamespace(returncode=run.returncode,stdout=run.stdout.decode("utf-8",errors="strict")),
                         function,read)
    want=("`policy-"+function+"` has goals that its tactic doesn't prove",POLICY,declarations[0],1)
    require(set(result)==set(logs.OWNERS) and all(x==[want] for x in result.values()),
            "wrong exact scalar diagnostic and dual owners")
    return {"goal":"policy-"+function,"source":POLICY,"line":declarations[0],"column":1,
            "owners":sorted(result),"errors_per_owner":1,"exit":1}

def alter(source, old, new):
    require(source.count(old)==1,"wrong scalar source singleton")
    changed=source.replace(old,new,1)
    require(changed.count(new)==1 and changed.replace(new,old,1)==source,"nonreversible source variant")
    return changed

def controls_for_refusal(run,function,source):
    accepted=scalar_refusal(run,function,source)
    text=run.stdout.decode("utf-8",errors="strict")
    point="error: `policy-"+function+"` has goals that its tactic doesn't prove"
    require(text.count(point)==2,"wrong actual scalar refusal anchor")
    cases=[(0,text), (1,text.replace(point,point+" unrelated",1)),
           (1,text.replace(point,point.replace(function,function+"x"),1)),
           (1,text.replace("found 1 error","found 2 errors",1)),
           (1,text.replace("\n","\r\n",1)),
           (1,text+"INFO: fatal unrelated\n")]
    require(len({(rc,t) for rc,t in cases})==len(cases)==6,"wrong finite scalar control roster")
    for code,changed in cases:
        require(code!=run.returncode or changed!=text,"unchanged scalar refusal control")
        try: scalar_refusal(SimpleNamespace(returncode=code,stdout=changed.encode(),stderr=b""),function,source)
        except (AssertionError,ValueError,UnicodeError): pass
        else: raise AssertionError("corrupt scalar refusal accepted")
    require(scalar_refusal(run,function,source)==accepted,"original scalar refusal changed")
    return accepted

def execute(info,private,upstream,fixed,codec):
    snapshot_root=private/"source"
    snapshot_root.mkdir()
    rows={p:r for p,r in fixed.items() if p in {PREFIX+x for x in BASE_FILES}}
    rows.update(codec)
    copy_source(snapshot_root,rows)
    work=snapshot_root/PREFIX
    source_path=work/POLICY
    original=identity.regular(source_path)[0].decode("utf-8",errors="strict")
    original_sha=sha(original.encode())
    require(original_sha==rows[PREFIX+POLICY]["sha256"],"wrong initial policy")
    cached=None
    if info["event"]=="pull_request":
        candidate=Path(os.environ["HOME"])/".cache/rattle-proofs"
        require(not candidate.is_symlink(),"wrong trusted cache directory")
        if candidate.is_dir(): cached=candidate
    bazel=Bazel(work,private,upstream,cached)
    baseline=positive(bazel,"original",info,snapshot_root,rows,original_sha,True)
    cases={}
    try:
        for name,function,anchor,wrong,equal in VARIANTS:
            mutation=alter(original,anchor,wrong)
            source_path.write_text(mutation,encoding="utf-8")
            mutation_sha=sha(mutation.encode())
            stage(name+"-scalar-graph")
            snap=snapshot(snapshot_root,rows,mutation_sha)
            _,graph=query(bazel,name+"-scalar",snap)
            paths=bazel.paths()
            receipt(name+"-scalar-graph.json",dict(info,**graph))
            receipt(name+"-scalar-sources.json",dict(info,sources=physical_sources(bazel,graph,paths,rows,mutation_sha)))
            stage(name+"-scalar-refusal")
            run=bazel.command("build","--keep_going","//:owned_input_policy","//:owned_input_policy.tests")
            receipt(name+"-scalar-stdio.json",stdio(run))
            refusal=controls_for_refusal(run,function,mutation)
            require(snapshot(snapshot_root,rows,mutation_sha)==snap,"wrong refused source snapshot")
            equivalent=alter(original,anchor,equal)
            source_path.write_text(equivalent,encoding="utf-8")
            positive_equivalent=positive(bazel,name+"-equivalent",info,snapshot_root,rows,sha(equivalent.encode()))
            cases[name]={"actual_scalar_refusal":refusal,"refusal_controls":6,"equivalent":positive_equivalent}
    finally:
        source_path.write_text(original,encoding="utf-8")
        require(identity.regular(source_path)[0]==original.encode(),"failed exact source restore")
    restored=positive(bazel,"restored",info,snapshot_root,rows,original_sha)
    require(restored["source_sha256"]==baseline["source_sha256"] and restored["images"]==baseline["images"],
            "wrong restored original native/proof bytes")
    require(set(cases)=={x[0] for x in VARIANTS},"incomplete scoped scalar controls")
    return {"original":baseline,"scalar_cases":cases,"restored":restored}

def main():
    global EVIDENCE
    temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(temp.is_dir() and len(sys.argv)==2 and Path(sys.argv[1])==temp/"owned-detached-completion-evidence",
            "wrong fixed evidence root")
    EVIDENCE=Path(sys.argv[1])
    EVIDENCE.mkdir(mode=0o700)
    preflight()
    info=event_identity()
    stage("source-pins")
    fixed,codec,_=pinned_manifest(info)
    upstream=upstream_sources()
    stage("owned-private-scratch")
    private=Path(tempfile.mkdtemp(prefix="owned-completion-",dir=temp))
    require(private.parent==temp and not private.is_symlink() and private.is_dir() and
            shutil.rmtree.avoids_symlink_attacks,"wrong exact owned scratch root")
    initial=private.lstat()
    result=None
    try:
        result=execute(info,private,upstream,fixed,codec)
    finally:
        previous_stage=STAGE
        stage("cleanup")
        observed=private.lstat()
        require(private.parent==temp and stat.S_ISDIR(observed.st_mode) and
                (observed.st_dev,observed.st_ino)==(initial.st_dev,initial.st_ino),
                "wrong exact owned cleanup identity")
        shutil.rmtree(private)
        require(not private.exists() and not private.is_symlink(),"owned scratch remains")
        require(git(REPO,"status","--porcelain","--untracked-files=no")=="",
                "actual tracked checkout changed")
        receipt("cleanup.json",dict(info,owned_scratch_absent=True,tracked_source_unchanged=True))
        if result is None:
            stage(previous_stage)
    receipt("accepted.json",dict(info,**result,scope="finite ordinary local loopback and two source-called scalar predicates only"))

if __name__=="__main__":
    try:
        main()
    except Exception:
        if EVIDENCE is not None and EVIDENCE.is_dir() and not EVIDENCE.is_symlink():
            receipt("refused.json",{"stage":STAGE,"kind":"scoped-refusal"})
        print("OWNED_COMPLETION_REFUSED",flush=True)
        sys.exit(1)
