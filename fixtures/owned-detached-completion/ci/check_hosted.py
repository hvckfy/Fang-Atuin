"""Private fixture gate. Only the exact GitHub-hosted ordinary loopback case.

No production, authentication, provider, database, external target or
benchmark. Captured compiler/build/test output is bounded and not printed.
Only fixed scoped receipts survive an owned scratch directory cleanup.
"""
import collections
import errno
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
MANIFEST = "144fe334eebb7dbd3e3b578674b48e7f5204592932ae3d3c6e9f285ea2095e62"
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
# The pinned program fixture has no additional test code. This exact root
# identity must be re-reviewed if it changes; the compiler's ordinary
# Tests::Kept comparison may then require a real auxiliary theorem.
PROGRAM_ROOT_ROW = {
    "git_blob":"919502f53d33f59a0c22543f3ff574f1e847654c",
    "bytes":12663,
    "sha256":"8e606876cec9dd87a1c4e10accf41c023296ba981a87d9479bb5dbc3efa8cb64",
    "mode":"100644",
}
# The distinct private policy library also has no test-only code. Its
# ordinary scalar proofs remain mandatory via its typing and both verdicts.
POLICY_LIBRARY = "owned_input_policy"
POLICY_SOURCE_ROWS = {
    "BUILD.bazel": {
        "git_blob":"1f5c14cb2ec2d15135bb7a29221f4aa9eef65da6",
        "bytes":750,
        "sha256":"26f33f9facd53eb8fc2df92a5157ab28502ebe6454a857931ef1db2472b68da6",
        "mode":"100644",
    },
    "src/lib.rt": {
        "git_blob":"85e102263a66b9a2edb0a2a50c71896ef0abf9a8",
        "bytes":170,
        "sha256":"df859dcbc75017af8af6f64fc679d7a5da53f20a5d5a696b2e12f8e0f144b534",
        "mode":"100644",
    },
    "src/policy.rt": {
        "git_blob":"3cc09c9f0c9efb3261f2ecb9c19a3c2191ffefb0",
        "bytes":489,
        "sha256":"d7eea6ef9eca5aca664624f1fa342137bcd33b49dc8624e00fd4389f5affabad",
        "mode":"100644",
    },
    "proofs/Lib.antt": {
        "git_blob":"9318c9d14567aff073ef9b65248c731772982f79",
        "bytes":264,
        "sha256":"1ad38710caed7867e984726acef5d8455819f24497bc934a44067f05e3e5c82e",
        "mode":"100644",
    },
}
POLICY_THEOREM_SOURCES = frozenset(("src/lib.rt", "src/policy.rt", "proofs/Lib.antt"))
# Only the pre-existing two finite equivalent scalar reorders (not the
# negative controls) can use the same empty-auxiliary classification.
POLICY_POSITIVE_SHA = {
    "original":POLICY_SOURCE_ROWS["src/policy.rt"]["sha256"],
    "restored":POLICY_SOURCE_ROWS["src/policy.rt"]["sha256"],
    "reservation-equivalent":"b7cba41e41189e7d376e37a483b1ccf9cc0a12f3a5e3994ce66a8272d8d8d09e",
    "copy-width-equivalent":"81f570ac868af17abbfa893635fe2d13151b8263651f3c5c3913b45bdeb9f5ad",
}
EMPTY_AUXILIARY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
POLICY = "src/policy.rt"
HEX = re.compile(r"[0-9a-f]{40}")
SAFE = re.compile(r"[A-Za-z0-9_.+/-]+")
CAP = 128 * 1024 * 1024
# Only exact graph-bound contract, theorem and typing primary files may
# use the separate streaming evidence budget. No source, graph, binary, test or
# other product gains a larger read ceiling.
PROOF_STREAM_FILE_CAP = 1024 * 1024 * 1024
PROOF_STREAM_TOTAL_CAP = 8 * 1024 * 1024 * 1024
PROOF_STREAM_CHUNK = 1024 * 1024
PROOF_STREAM_SECONDS = 180
# Request only the exact existing graph-bound material obligations.
DOWNLOAD_OUTPUTS_CAP = 512
DOWNLOAD_PATH_CAP = 1024
DOWNLOAD_ARG_CAP = 96 * 1024
MAX_LOG = 32 * 1024 * 1024
MAX_ERR = 1024 * 1024
STAGE = "preflight"
DETAIL = {"step":"stage-entry"}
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

# Refusal details are finite first-party categories, never exception text,
# filesystem paths, row names, source data or unknown exception classes.
DETAIL_STEPS = frozenset((
    "stage-entry","physical-root","physical-source-path","physical-source-read",
    "physical-source-association","physical-link-path","physical-link-component",
    "physical-link-text","physical-link-referent","physical-link-stability",
    "physical-call-census","physical-link-census","physical-link-controls",
    "material-bin-alias","material-product-read","material-product-shape",
    "material-proof-stream","proof-stream-control","selected-download-plan",
    "material-proof-tree","material-published-image","material-ledger",
    "material-wrapper","material-test-setup","material-graph-test-setup",
    "cleanup-control","cleanup-root","cleanup-mount","cleanup-directory",
    "cleanup-entry","cleanup-owner-write","cleanup-remove","cleanup-absence",
    "cleanup-tracked-source","cleanup-receipt",
))
DETAIL_ROLES = frozenset((
    "rattle","fang","codec","compiler","call-table","genrule","fixture",
    "contract","contract-side","theorem","typing","interface","body",
    "codegen-side","logic-hash","verdict","published-elf","test-wrapper",
    "proof-tree","default-image","baseline-image","test-setup","other",
))
# Exact messages from the existing fixed checks, including the separately
# pinned read-only source helper. Unknown text is never persisted.
PREDICATES = {
    "wrong physical exact Bzlmod root":"module-root",
    "wrong selected physical source":"graph-source-path",
    "wrong regular source type or cap":"regular-kind-or-cap",
    "source changed during physical read":"regular-read-changed",
    "wrong configured input compiler":"source-compiler",
    "wrong selected source path":"pinned-source-path",
    "pinned link escapes":"link-boundary",
    "missing pinned link component":"link-component",
    "wrong pinned symlink kind/depth":"link-kind-depth",
    "wrong exact pinned symlink text":"link-text",
    "changing pinned symlink":"link-stamp",
    "wrong pinned directory":"link-directory",
    "wrong pinned file kind":"referent-kind",
    "wrong pinned referent bytes/mode":"referent-bytes-mode",
    "changing pinned symlink referent chain":"link-chain-stamp",
    "pinned source did not resolve to a file":"referent-unresolved",
    "wrong Rattle graph physical referent":"rattle-graph-referent",
    "wrong Fang graph physical referent":"fang-graph-referent",
    "wrong actual codec input":"codec-source",
    "wrong independently pinned generated bytes":"generated-bytes",
    "wrong actual Bazel Genrule setup":"genrule-setup",
    "wrong selected local fixture input":"fixture-source-role",
    "wrong actual fixture input":"fixture-source",
    "wrong generated call-table census":"call-table-census",
    "missing actual selected Rattle link census":"link-census",
    "metadata control unchanged":"link-control-anchor",
    "corrupt actual link metadata accepted":"link-control-refusal",
    "wrong restored actual link metadata":"link-control-restore",
    "wrong configured bazel-bin alias":"bin-alias",
    "empty required selected materialized proof/compiler product":"empty-proof-product",
    "wrong selected configured compiler":"configured-compiler",
    "wrong graph-bound proof stream role":"proof-stream-role",
    "wrong streamed proof limits":"proof-stream-limits",
    "wrong streamed proof regular kind":"proof-stream-kind",
    "empty streamed proof product":"proof-stream-empty",
    "selected proof per-file byte cap":"proof-stream-file-cap",
    "selected proof aggregate byte cap":"proof-stream-total-cap",
    "selected proof streaming deadline":"proof-stream-deadline",
    "wrong proof stream timer state":"proof-stream-timer-state",
    "wrong exact streamed proof byte count":"proof-stream-byte-count",
    "unexpected streamed proof trailing bytes":"proof-stream-eof",
    "streamed proof product changed":"proof-stream-identity",
    "wrong exact proof stream control":"proof-stream-control",
    "wrong exact auxiliary theorem source":"auxiliary-theorem-source",
    "wrong exact auxiliary theorem role":"auxiliary-theorem-role",
    "wrong expected empty auxiliary theorem":"auxiliary-theorem-bytes",
    "wrong exact auxiliary theorem control":"auxiliary-theorem-control",
    "wrong exact selected output materialization roster":"selected-download-roster",
    "wrong exact selected output materialization control":"selected-download-control",
    "wrong actual selected proof tree":"proof-tree",
    "wrong actual verdict/publication ELF identity":"verdict-publication",
    "unexpected physical axiom ledger":"axiom-ledger",
    "wrong exact materialized ordinary test wrapper":"test-wrapper",
    "wrong exact pinned Bazel test setup":"test-setup",
    "wrong actual graph test setup bytes":"graph-test-setup",
    "wrong actual native proof/physical source changed":"post-native-source",
    "wrong post-native physical source projection fields":"post-native-projection",
    "actual native proof/physical source changed":"post-native-source",
    "wrong exact owned cleanup identity":"cleanup-root-identity",
    "wrong owned cleanup directory identity":"cleanup-directory-identity",
    "wrong owned cleanup root descriptor":"cleanup-root-descriptor",
    "wrong owned cleanup mount identity":"cleanup-mount-identity",
    "wrong owned cleanup mount record":"cleanup-mount-record",
    "bounded owned cleanup walk":"cleanup-walk-bound",
    "wrong owned cleanup directory mode":"cleanup-directory-mode",
    "wrong owned cleanup owner write normalization":"cleanup-owner-write",
    "wrong owned cleanup directory entry":"cleanup-entry",
    "wrong exact owned cleanup control":"cleanup-control",
    "owned scratch remains":"cleanup-absence",
    "actual tracked checkout changed":"tracked-source",
}

def stage(name):
    global STAGE, DETAIL
    require(re.fullmatch(r"[a-z0-9-]+", name), "wrong fixed stage")
    STAGE = name
    DETAIL = {"step":"stage-entry"}
    print("OWNED_COMPLETION_STAGE " + name, flush=True)

def detail(step, role=None, position=None):
    global DETAIL
    require(step in DETAIL_STEPS, "wrong fixed refusal step")
    if role is None: role=DETAIL.get("role")
    if position is None: position=DETAIL.get("position")
    require(role is None or role in DETAIL_ROLES,"wrong fixed refusal role")
    require(position is None or (type(position) is int and 0<=position<=1000000),
            "wrong bounded refusal position")
    DETAIL={"step":step}
    if role is not None: DETAIL["role"]=role
    if position is not None: DETAIL["position"]=position

def observe_leaf(path):
    # Only the finite kind and relation to the existing read cap are kept;
    # neither path, actual size nor source/product bytes enter a refusal.
    st=path.lstat()
    kind=("regular" if stat.S_ISREG(st.st_mode) else "directory" if stat.S_ISDIR(st.st_mode)
          else "symlink" if stat.S_ISLNK(st.st_mode) else "other")
    DETAIL["observed_leaf"]={"kind":kind,"over_read_cap":st.st_size>CAP}

def coarse_refusal(error):
    # No arbitrary exception string, path, source row or instance attribute
    # is exported. Lookup matches only the exact fixed assertion literals.
    code="unclassified"
    if isinstance(error, AssertionError):
        kind="assertion"
        if len(error.args)==1 and type(error.args[0]) is str:
            code=PREDICATES.get(error.args[0],"unclassified")
    elif isinstance(error,OSError):
        kind={errno.EACCES:"permission",errno.EPERM:"permission",
              errno.ENOENT:"missing",errno.ENOTDIR:"not-directory",
              errno.EISDIR:"is-directory",errno.ELOOP:"link",
              errno.ENOTEMPTY:"not-empty",errno.EXDEV:"cross-device",
              errno.EOVERFLOW:"overflow"}.get(error.errno,"os")
    elif isinstance(error,subprocess.TimeoutExpired): kind="command-timeout"
    elif isinstance(error,UnicodeError): kind="encoding"
    elif isinstance(error,ValueError): kind="value"
    elif isinstance(error,KeyError): kind="key"
    elif isinstance(error,TypeError): kind="type"
    else: kind="other"
    return {"stage":STAGE,"detail":dict(DETAIL),"category":kind,"predicate":code}

def source_role(name):
    if name=="external/rattle+/build/rattle": return "compiler"
    if name.startswith("external/rattle+/"): return "rattle"
    if name.startswith("external/fang+/"): return "fang"
    if name.startswith("external/atuin_auth_codec+/"): return "codec"
    if name.startswith("external/rattle++call_table+call_table/src/"): return "call-table"
    if name==base_graph.COMPILER_SETUP: return "genrule"
    return "fixture"

def product_role(path, report):
    if path==report["compiler"]: return "compiler"
    if path.endswith(".contracts"): return "contract"
    if path.endswith((".below",".records",".layouts")): return "contract-side"
    if path.endswith((".theorem",".linked-theorem")): return "theorem"
    if path.endswith(".typing"): return "typing"
    if path.endswith(".rti"): return "interface"
    if path.endswith(".rtb"): return "body"
    if path.endswith((".rtc",".rtg")): return "codegen-side"
    if path.endswith(".hashes"): return "logic-hash"
    if path.endswith(".verdict"): return "verdict"
    if path.rsplit("/",1)[-1] in PROGRAMS: return "published-elf"
    if path.endswith("_test.sh"): return "test-wrapper"
    return "other"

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
    require(fixed[PREFIX + "tests/owned_completion.rt"] == PROGRAM_ROOT_ROW,
            "wrong exact auxiliary theorem source")
    require(all(fixed[PREFIX + path] == row for path,row in POLICY_SOURCE_ROWS.items()),
            "wrong exact auxiliary theorem source")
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
    detail("physical-link-path")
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
        detail("physical-link-component")
        require(logical in rows,"missing pinned link component")
        path=root/logical
        mode,role,want=rows[logical]
        observed=path.lstat()
        if stat.S_ISLNK(observed.st_mode):
            require((mode,role)==("120000","blob") and len(links)<16 and
                    all(x["path"]!=logical for x in links),"wrong pinned symlink kind/depth")
            detail("physical-link-text")
            text=os.readlink(path)
            encoded=os.fsencode(text)
            require(text and not text.startswith("/") and b"\0" not in encoded and blob(encoded)==want,
                    "wrong exact pinned symlink text")
            links.append({"path":logical,"mode":mode,"git_blob":want,"link_text_sha256":sha(encoded)})
            detail("physical-link-stability")
            require(stamp(path.lstat())==stamp(observed),"changing pinned symlink")
            stamps.append((path,stamp(observed),encoded))
            pending.extendleft(reversed(text.split("/")))
        elif stat.S_ISDIR(observed.st_mode):
            require((mode,role)==("040000","tree"),"wrong pinned directory")
            done.append(part)
        else:
            detail("physical-link-referent")
            require(not pending and role=="blob" and mode in ("100644","100755"),"wrong pinned file kind")
            observe_leaf(path)
            data,st=identity.regular(path)
            require(blob(data)==want and bool(st.st_mode&stat.S_IXUSR)==(mode=="100755"),
                    "wrong pinned referent bytes/mode")
            detail("physical-link-stability")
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
    for index,(key,value) in enumerate(roots.items(),1):
        detail("physical-root", {"external/rattle+":"rattle","external/fang+":"fang",
                                 "external/atuin_auth_codec+":"codec"}[key],index)
        require((exe/key).samefile(value),"wrong physical exact Bzlmod root")
    selected={x for x in report["selected"] if not x.startswith("bazel-out/")}
    result,calls={},set()
    for index,name in enumerate(sorted(selected),1):
        detail("physical-source-path",source_role(name),index)
        require(SAFE.fullmatch(name) and not name.startswith("/") and ".." not in name.split("/"),"wrong selected physical source")
        detail("physical-source-read")
        actual=(exe/name).resolve(strict=True)
        observe_leaf(actual)
        data,st=identity.regular(actual)
        row={"bytes":len(data),"sha256":sha(data)}
        detail("physical-source-association")
        if name=="external/rattle+/build/rattle":
            expected=rattle/"build/rattle"
            require(sha(data)==COMPILER and actual.samefile(expected) and st.st_mode&stat.S_IXUSR,
                    "wrong configured input compiler")
        elif name.startswith("external/rattle+/"):
            expected,want,pin=exact_link(repo,rt,"rattle/"+name.removeprefix("external/rattle+/"))
            detail("physical-source-association")
            require(actual.samefile(expected) and data==want,"wrong Rattle graph physical referent")
            row.update(pin)
        elif name.startswith("external/fang+/"):
            relative=name.removeprefix("external/fang+/")
            expected,want,pin=exact_link(fang,ft,relative)
            detail("physical-source-association")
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
    detail("physical-call-census","call-table",0)
    require(calls==set(base_graph.pins.CALL_TABLE_SHA256),"wrong generated call-table census")
    detail("physical-link-census","rattle",0)
    linked=[(name,row) for name,row in result.items() if name.startswith("external/rattle+/") and row.get("links")]
    require(bool(linked),"missing actual selected Rattle link census")
    checked=[]
    if controls:
        detail("physical-link-controls","rattle",0)
        name,row=linked[0]
        relative="rattle/"+name.removeprefix("external/rattle+/")
        link=row["links"][0]["path"]
        leaf=row["referent"]
        mode,role,digest=rt[leaf]
        wrongs=(("link-mode",link,("100644","blob",rt[link][2])),
                ("link-text",link,("120000","blob","0"*40)),
                ("referent-digest",leaf,(mode,role,"0"*40)),
                ("referent-mode",leaf,("100755" if mode=="100644" else "100644",role,digest)))
        for index,(control,path,wrong) in enumerate(wrongs,1):
            detail("physical-link-controls","rattle",index)
            require(rt[path]!=wrong,"metadata control unchanged")
            altered=dict(rt)
            altered[path]=wrong
            try: exact_link(repo,altered,relative)
            except AssertionError: checked.append(control)
            else: raise AssertionError("corrupt actual link metadata accepted")
        detail("physical-link-controls","rattle",0)
        require(len(checked)==4 and exact_link(repo,rt,relative)[2]["links"]==row["links"],
                "wrong restored actual link metadata")
    return {"rows":result,"linked_rattle_sources":len(linked),"link_metadata_controls":checked}

class ProofStreamBudget:
    """Fixed-resource, ordinary proof digest budget for one material pass."""
    def __init__(self,total,seconds):
        require(type(total) is int and 0<total<=PROOF_STREAM_TOTAL_CAP and
                type(seconds) is int and 0<seconds<=PROOF_STREAM_SECONDS,
                "wrong streamed proof limits")
        self.total=total
        self.remaining=total
        self.deadline=time.monotonic()+seconds

    def before_read(self):
        require(time.monotonic()<self.deadline,"selected proof streaming deadline")

    def reserve(self,size):
        require(0<size<=self.remaining,"selected proof aggregate byte cap")
        self.remaining-=size

def graph_proof_stream_role(report,path):
    # This is not a suffix-only exception to the old cap. A streamed file
    # must be the exact primary output of its already admitted proof action,
    # with the same declared regular output identity.
    role=report["records"].get(path)
    suffix_theorem=path.endswith((".theorem",".linked-theorem"))
    suffix_typing=path.endswith(".typing")
    suffix_contract=path.endswith(".contracts")
    mnemonic=role["mnemonic"] if role is not None else None
    if not (suffix_theorem or suffix_typing or suffix_contract):
        require(mnemonic not in ("RattleTheorem","RattleTyping","RattleContracts"),
                "wrong graph-bound proof stream role")
        return False
    wanted=("RattleContracts" if suffix_contract else
            "RattleTheorem" if suffix_theorem else "RattleTyping")
    require(role is not None and mnemonic==wanted and role["output"]==path and
            path in role["outputs"] and path not in role["tree_outputs"],
            "wrong graph-bound proof stream role")
    return True

def expected_empty_auxiliary_theorems(report):
    # The exact pinned graph verifies these generated test-only owners,
    # their --tests argv and sole root. The pinned compiler writes an empty
    # regular product when Tests::Kept adds no test code. That is not a
    # theorem proving the program; the distinct ordinary program theorem
    # must still feed its actual verdict and be physically nonempty.
    selected,set_material,roots = (set(report[k]) for k in ("selected","material","roots"))
    records=report["records"]
    directory=report["directory"]
    expected={}
    for program in PROGRAMS:
        main=directory+"/"+program+".theorem"
        auxiliary=directory+"/"+program+".tests.theorem"
        verdict=directory+"/"+program+".verdict"
        row=records.get(auxiliary)
        actual=records.get(main)
        final=records.get(verdict)
        require(row is not None and actual is not None and final is not None and
                row["owner"]=="//:"+program+".tests" and
                actual["owner"]==final["owner"]=="//:"+program and
                {main,auxiliary,verdict}<=selected and
                {main,auxiliary,verdict}<=set_material and {auxiliary,verdict}<=roots and
                graph_proof_stream_role(report,auxiliary) and
                graph_proof_stream_role(report,main) and
                set(row["outputs"])=={auxiliary,auxiliary+".cache"} and
                set(row["tree_outputs"])=={auxiliary+".cache"} and
                final["mnemonic"]=="RattleVerdict" and final["output"]==verdict and
                verdict in final["outputs"] and verdict not in final["tree_outputs"] and
                main in final["inputs"] and auxiliary not in final["inputs"],
                "wrong exact auxiliary theorem role")
        expected[auxiliary]=program
    # Unlike a program's auxiliary theorem, the private library's ordinary
    # theorem is bound to the named verdicts through its ordinary typing.
    # Require the separate full source and output families and both edges.
    main=directory+"/"+POLICY_LIBRARY+".theorem"
    auxiliary=directory+"/"+POLICY_LIBRARY+".tests.theorem"
    typing=directory+"/"+POLICY_LIBRARY+".typing"
    row=records.get(auxiliary)
    actual=records.get(main)
    typed=records.get(typing)
    require(row is not None and actual is not None and typed is not None and
            row["owner"]=="//:"+POLICY_LIBRARY+".tests" and
            actual["owner"]==typed["owner"]=="//:"+POLICY_LIBRARY and
            {main,auxiliary,typing}<=selected and
            {main,auxiliary,typing}<=set_material and {auxiliary,typing}<=roots and
            graph_proof_stream_role(report,auxiliary) and
            graph_proof_stream_role(report,main) and
            graph_proof_stream_role(report,typing) and
            all(set(record["outputs"])=={path,path+".cache"} and
                set(record["tree_outputs"])=={path+".cache"}
                for path,record in ((auxiliary,row),(main,actual),(typing,typed))) and
            POLICY_THEOREM_SOURCES<=set(row["inputs"]) and
            POLICY_THEOREM_SOURCES<=set(actual["inputs"]) and
            main in typed["inputs"] and auxiliary not in typed["inputs"] and
            all(typing in records[directory+"/"+p+".verdict"]["inputs"] and
                auxiliary not in records[directory+"/"+p+".verdict"]["inputs"]
                for p in PROGRAMS),
            "wrong exact auxiliary theorem role")
    expected[auxiliary]=POLICY_LIBRARY
    return expected


def empty_auxiliary_digest(path):
    # The pinned regular reader with cap zero admits only stable empty
    # regular bytes (one-byte EOF probe), never missing or linked leaves.
    data,_=identity.regular(path,0)
    require(data==b"" and sha(data)==EMPTY_AUXILIARY_SHA,
            "wrong expected empty auxiliary theorem")
    return {"bytes":0,"sha256":EMPTY_AUXILIARY_SHA}


def proof_stream_timeout(_signum,_frame):
    # A one-shot timer belongs only to this private checker process.
    raise AssertionError("selected proof streaming deadline")

def setup_proof_stream_timer():
    require(signal.getsignal(signal.SIGALRM)==signal.SIG_DFL and
            signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),
            "wrong proof stream timer state")
    signal.signal(signal.SIGALRM,proof_stream_timeout)

def streamed_proof_digest(path,budget,file_cap,chunk_cap):
    require(type(file_cap) is int and 0<file_cap<=PROOF_STREAM_FILE_CAP and
            type(chunk_cap) is int and 0<chunk_cap<=PROOF_STREAM_CHUNK,
            "wrong streamed proof limits")
    budget.before_read()
    require(signal.getsignal(signal.SIGALRM) is proof_stream_timeout and
            signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),
            "wrong proof stream timer state")
    try:
        # Use the remaining absolute monotonic budget, not a fresh timeout
        # per file or chunk. The same fixed handler remains installed in
        # the private checker; the one-shot alarm is always disarmed.
        left=budget.deadline-time.monotonic()
        require(left>0,"selected proof streaming deadline")
        signal.setitimer(signal.ITIMER_REAL,left)
        return streamed_proof_bytes(path,budget,file_cap,chunk_cap)
    finally:
        signal.setitimer(signal.ITIMER_REAL,0.0)

def streamed_proof_bytes(path,budget,file_cap,chunk_cap):
    # Same stable regular-leaf contract as the pinned identity helper. The
    # file is never followed by final-component symlink or accumulated in
    # memory. Only the exact byte count and incremental SHA-256 are retained.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    stamp=lambda st:(st.st_dev,st.st_ino,st.st_size,st.st_mode,st.st_ctime_ns,st.st_mtime_ns)
    try:
        first=os.fstat(fd)
        require(stat.S_ISREG(first.st_mode),"wrong streamed proof regular kind")
        if "observed_leaf" in DETAIL:
            DETAIL["observed_leaf"]["over_proof_file_cap"]=first.st_size>file_cap
        require(first.st_size>0,"empty streamed proof product")
        require(first.st_size<=file_cap,"selected proof per-file byte cap")
        budget.reserve(first.st_size)
        digest=hashlib.sha256()
        count=0
        while count<first.st_size:
            budget.before_read()
            maximum=min(chunk_cap,first.st_size-count)
            chunk=os.read(fd,maximum)
            require(type(chunk) is bytes and 0<len(chunk)<=maximum,"wrong exact streamed proof byte count")
            count+=len(chunk)
            digest.update(chunk)
            budget.before_read()
        require(count==first.st_size,"wrong exact streamed proof byte count")
        budget.before_read()
        require(os.read(fd,1)==b"","unexpected streamed proof trailing bytes")
        budget.before_read()
        final=os.fstat(fd)
    finally:
        os.close(fd)
    at=path.stat(follow_symlinks=False)
    require(stamp(first)==stamp(final)==stamp(at),"streamed proof product changed")
    budget.before_read()
    return {"bytes":count,"sha256":digest.hexdigest()}

def download_plan(report):
    """Existing material obligations, plus their selected graph tree roots.

    Top-level output materialization alone is not evidence that these exact
    transitive products are present after a cached build. No new output or
    broader output directory is selected here.
    """
    reason="wrong exact selected output materialization roster"
    directory=report["directory"]
    require(type(directory) is str and
            re.fullmatch(r"bazel-out/[A-Za-z0-9._+-]+/bin",directory) and
            all(p not in ("",".","..") for p in directory.split("/")),reason)
    require(type(report["selected"]) is list and 0<len(report["selected"])<=100000 and
            all(type(x) is str for x in report["selected"]) and
            report["selected"]==sorted(set(report["selected"])),reason)
    existing=report["material"]
    require(type(existing) is list and 0<len(existing)<=DOWNLOAD_OUTPUTS_CAP and
            all(type(x) is str for x in existing) and existing==sorted(set(existing)),reason)
    selected=set(report["selected"])
    records=report["records"]
    require(type(records) is dict and 0<len(records)<=DOWNLOAD_OUTPUTS_CAP,reason)
    regular,trees,owners=set(),set(),{}
    for key,row in records.items():
        require(type(row) is dict and type(row.get("outputs")) is dict and
                row.get("output")==key and key in row["outputs"] and
                all(type(p) is str for p in row["outputs"]) and
                type(row.get("tree_outputs")) is list and
                all(type(p) is str for p in row["tree_outputs"]) and
                row["tree_outputs"]==sorted(set(row["tree_outputs"])) and
                set(row["tree_outputs"])<=set(row["outputs"]),reason)
        outputs=set(row["outputs"])
        if not outputs.intersection(selected):
            continue
        tree=set(row["tree_outputs"])
        needed=(outputs-tree)|(tree&selected)
        for p in needed:
            require(p not in owners and p.startswith(directory+"/") and
                    0<len(p)<=DOWNLOAD_PATH_CAP and SAFE.fullmatch(p) and
                    all(x not in ("",".","..") for x in p.split("/")),reason)
            owners[p]=key
        regular.update(outputs-tree)
        trees.update(tree&selected)
    require(sorted(regular)==existing and not regular&trees and
            0<len(regular|trees)<=DOWNLOAD_OUTPUTS_CAP,reason)
    roster=sorted(regular|trees)
    # Pinned Bazel's output checker matches the exact tree root against
    # children of that tree. No wildcard or prefix of any broader directory.
    pattern="^(?:"+"|".join(re.escape(p) for p in roster)+")$"
    flag="--remote_download_regex="+pattern
    require(len(flag.encode("ascii"))<=DOWNLOAD_ARG_CAP,reason)
    return flag,{"regular_count":len(regular),"selected_tree_count":len(trees),
                 "total_count":len(roster),"roster_sha256":sha(canonical(roster)),
                 "regular_roster_sha256":sha(canonical(sorted(regular))),
                 "selected_tree_roster_sha256":sha(canonical(sorted(trees))),
                 "argument_sha256":sha(flag.encode("ascii")),
                 "argument_bytes":len(flag.encode("ascii")),
                 "output_cap":DOWNLOAD_OUTPUTS_CAP,"path_cap":DOWNLOAD_PATH_CAP,
                 "argument_cap":DOWNLOAD_ARG_CAP}


def download_controls(report):
    reason="wrong exact selected output materialization control"
    baseline=download_plan(report)
    regular=report["material"]
    require(len(regular)>1,reason)
    # Corrupt only harmless in-memory metadata; the real graph and roster
    # remain unchanged. No project file, cache or product is modified.
    finite=[
        ("missing-regular",dict(report,material=regular[1:])),
        ("duplicate-regular",dict(report,material=sorted([*regular,regular[0]]))),
        ("extra-regular",dict(report,material=sorted([*regular,report["directory"]+"/control.unselected-output"]))),
        ("duplicate-selected",dict(report,selected=sorted([*report["selected"],report["selected"][0]]))),
        ("invalid-directory",dict(report,directory=report["directory"]+"/.")),
        ("no-producer-records",dict(report,records={})),
    ]
    d="bazel-out/synthetic/bin"
    a,b,t,u=(d+"/"+x for x in ("a+1.out","side.out","checked.tree","unused.out"))
    row={"output":a,"outputs":{a:1,b:2,t:3},"tree_outputs":[t]}
    other={"output":u,"outputs":{u:4},"tree_outputs":[]}
    small={"directory":d,"selected":sorted([a,t]),"material":sorted([a,b]),
           "records":{a:row,u:other}}
    synthetic=download_plan(small)
    require(synthetic[1]["regular_count"]==2 and synthetic[1]["selected_tree_count"]==1 and
            synthetic[1]["total_count"]==3,reason)
    pattern=synthetic[0].removeprefix("--remote_download_regex=")
    require(all(re.fullmatch(pattern,p) for p in (a,b,t)) and
            all(not re.fullmatch(pattern,p) for p in (u,d+"/a11Xout",a+".extra",t+"/child")),reason)
    finite.extend([
        ("wrong-tree-membership",dict(small,records={a:dict(row,tree_outputs=[u]),u:other})),
        ("duplicate-producer",dict(small,records={a:row,b:dict(row,output=b),u:other})),
        ("wrong-output-owner",dict(small,records={a:dict(row,output=u),u:other})),
        ("absolute-output",dict(small,material=sorted([a,"/side.out"]),
                               records={a:dict(row,outputs={a:1,"/side.out":2,t:3}),u:other})),
        ("long-output",dict(small,material=sorted([a,d+"/"+"a"*DOWNLOAD_PATH_CAP]),
                           records={a:dict(row,outputs={a:1,d+"/"+"a"*DOWNLOAD_PATH_CAP:2,t:3}),u:other})),
    ])
    def size_case(count,padding):
        paths=[d+"/"+("a"*padding)+f"{n:04d}.out" for n in range(count)]
        return {"directory":d,"selected":[paths[0]],"material":sorted(paths),
                "records":{paths[0]:{"output":paths[0],
                           "outputs":{p:n+1 for n,p in enumerate(paths)},"tree_outputs":[]}}}
    # Each path in the second case is within its individual bound and the
    # count is within the roster bound, but the complete argument is not.
    finite.extend([
        ("excessive-roster",size_case(DOWNLOAD_OUTPUTS_CAP+1,0)),
        ("excessive-argument",size_case(120,960)),
    ])
    require(len(finite)==13 and len({name for name,_ in finite})==13,reason)
    for name,value in finite:
        try:
            download_plan(value)
        except AssertionError as exc:
            require(str(exc)=="wrong exact selected output materialization roster",reason)
        else:
            require(False,reason)
    require(download_plan(report)==baseline and download_plan(small)==synthetic,reason)
    return {"actual_metadata_refusals":6,"synthetic_metadata_refusals":7,
            "exact_literal_pattern_control":True,"original_plan_unchanged":True}


def materialize(bazel, report, paths):
    exe=paths["execution_root"]
    directory=report["directory"]
    detail("material-bin-alias")
    require((exe/directory).samefile(paths["bazel-bin"]),"wrong configured bazel-bin alias")
    info={}
    budget=ProofStreamBudget(PROOF_STREAM_TOTAL_CAP,PROOF_STREAM_SECONDS)
    streamed=0
    streamed_bytes=0
    expected_auxiliary=expected_empty_auxiliary_theorems(report)
    auxiliary_receipts={}
    for index,path in enumerate(report["material"],1):
        detail("material-product-read",product_role(path,report),index)
        actual=exe/path
        if path in expected_auxiliary:
            observe_leaf(actual)
            info[path]=empty_auxiliary_digest(actual)
            subject=expected_auxiliary[path]
            subject_key="library" if subject==POLICY_LIBRARY else "program"
            auxiliary_receipts[path]={**info[path],
                                      "kind":"compiler-expected-empty-auxiliary-test-theorem",
                                      subject_key:subject}
            continue
        if graph_proof_stream_role(report,path):
            detail("material-proof-stream",product_role(path,report),index)
            observe_leaf(actual)
            info[path]=streamed_proof_digest(actual,budget,PROOF_STREAM_FILE_CAP,PROOF_STREAM_CHUNK)
            streamed+=1
            streamed_bytes+=info[path]["bytes"]
            continue
        observe_leaf(actual)
        data,st=identity.regular(actual)
        detail("material-product-shape")
        if not path.endswith((".below",".records",".layouts",".rtc",".rtg")):
            require(bool(data),"empty required selected materialized proof/compiler product")
        if path==report["compiler"]:
            require(sha(data)==COMPILER and st.st_mode&stat.S_IXUSR,"wrong selected configured compiler")
        info[path]={"bytes":len(data),"sha256":sha(data)}
    require(set(auxiliary_receipts)==set(expected_auxiliary),
            "wrong exact auxiliary theorem role")
    require(streamed>0 and 0<streamed_bytes==budget.total-budget.remaining<=PROOF_STREAM_TOTAL_CAP,
            "wrong exact streamed proof byte count")
    for index,row in enumerate(report["records"].values(),1):
        if set(row["outputs"]).intersection(report["selected"]):
            for path in row["tree_outputs"]:
                if path in report["selected"]:
                    detail("material-proof-tree","proof-tree",index)
                    target=exe/path
                    require(not target.is_symlink() and target.is_dir(),"wrong actual selected proof tree")
    images={}
    for index,program in enumerate(PROGRAMS,1):
        detail("material-published-image","default-image" if program==PROGRAMS[0] else "baseline-image",index)
        pub=exe/directory/program
        verdict=exe/directory/(program+".verdict")
        data,st=identity.regular(pub)
        source,pr=identity.regular(verdict)
        require(data==source and len(data)>=64 and data[:6]==b"\x7fELF\x02\x01" and
                data[18:20]==b"\x3e\x00" and st.st_mode&stat.S_IXUSR and pr.st_mode&stat.S_IXUSR and
                (st.st_dev,st.st_ino)!=(pr.st_dev,pr.st_ino) and pub.samefile(paths["bazel-bin"]/program),
                "wrong actual verdict/publication ELF identity")
        detail("material-ledger")
        ledger=verdict.with_name(verdict.name+".axioms")
        require(not ledger.exists() and not ledger.is_symlink(),"unexpected physical axiom ledger")
        detail("material-wrapper")
        wrapper=exe/directory/(program+"_test.sh")
        script,mode=identity.regular(wrapper)
        require(script==fixture_graph.wrapper_bytes(program) and mode.st_mode&stat.S_IXUSR,
                "wrong exact materialized ordinary test wrapper")
        images[program]={"sha256":sha(data),"bytes":len(data),"publish_distinct_inode":True,
                         "wrapper_sha256":sha(script)}
    detail("material-test-setup","test-setup",0)
    setup=paths["install_base"]/"embedded_tools/tools/test/test-setup.sh"
    setup_data,setup_mode=identity.regular(setup.resolve(strict=True))
    require(sha(setup_data)==TEST_SETUP and setup_mode.st_mode&stat.S_IXUSR,"wrong exact pinned Bazel test setup")
    for index,row in enumerate(report["test_runners"].values(),1):
        detail("material-graph-test-setup","test-setup",index)
        actual=(exe/row["test_setup"]).resolve(strict=True)
        require(identity.regular(actual)[0]==setup_data,"wrong actual graph test setup bytes")
    return {"products":info,"images":images,"test_setup_sha256":TEST_SETUP,
            "expected_empty_auxiliary_theorems":auxiliary_receipts,
            "proof_stream":{"products":streamed,"bytes":streamed_bytes,
                            "file_cap":PROOF_STREAM_FILE_CAP,"total_cap":PROOF_STREAM_TOTAL_CAP,
                            "chunk_cap":PROOF_STREAM_CHUNK,"deadline_seconds":PROOF_STREAM_SECONDS}}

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

# Optional ordinary configuration diagnostic over the already bounded merged
# command capture. This does not establish a native result or tool attribution.
NATIVE_CONFIG_DIAGNOSTIC_CAP = 64 * 1024
NATIVE_CONFIG_DIAGNOSTIC_LINE_CAP = 2048
NATIVE_CONFIG_ANCHOR = "'linux-sandbox' was requested for mnemonic TestRunner"
NATIVE_CONFIG_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}"
NATIVE_CONFIG_LINE = re.compile(
    r"ERROR: 'linux-sandbox' was requested for mnemonic TestRunner but no strategy "
    r"with that identifier was registered\. Valid values are: \[" +
    NATIVE_CONFIG_ID + r"(?:, " + NATIVE_CONFIG_ID + r"){0,31}\]")
NATIVE_CONFIG_UNAVAILABLE = "required-test-spawn-strategy-unavailable"


def native_config_category(merged):
    if not isinstance(merged,bytes) or not 0<len(merged)<=NATIVE_CONFIG_DIAGNOSTIC_CAP:
        return "unknown"
    try:
        text=merged.decode("utf-8",errors="strict")
    except UnicodeError:
        return "unknown"
    if not text.endswith("\n") or logs.NATIVE_NON_LF_CONTROL.search(text):
        return "unknown"
    candidates=[line for line in text[:-1].split("\n") if NATIVE_CONFIG_ANCHOR in line]
    if (len(candidates)==1 and len(candidates[0])<=NATIVE_CONFIG_DIAGNOSTIC_LINE_CAP and
            NATIVE_CONFIG_LINE.fullmatch(candidates[0])):
        return NATIVE_CONFIG_UNAVAILABLE
    return "unknown"


def native_config_controls():
    # Fabricated ordinary metadata only, never actual command or test output.
    ordinary=(b"ERROR: 'linux-sandbox' was requested for mnemonic TestRunner but no strategy "
              b"with that identifier was registered. Valid values are: [alpha, beta-2]\n")
    classified=((ordinary,NATIVE_CONFIG_UNAVAILABLE),
                (b"INFO: harmless ordinary control\n"+ordinary,NATIVE_CONFIG_UNAVAILABLE),
                (b"", "unknown"),
                (b"prefix "+ordinary,"unknown"),
                (ordinary[:-1]+b" suffix\n","unknown"),
                (ordinary+ordinary,"unknown"),
                (ordinary+ordinary.replace(b"alpha",b"bad/value"),"unknown"),
                (ordinary.replace(b"TestRunner",b"OtherRunner"),"unknown"),
                (ordinary.replace(b"alpha",b"/path"),"unknown"),
                (ordinary.replace(b"alpha, beta-2",b""),"unknown"),
                (ordinary.replace(b"alpha",b"x"*49),"unknown"),
                (ordinary.replace(b"alpha, beta-2",b", ".join([b"x"]*33)),"unknown"),
                (ordinary+b"\xff","unknown"),
                (ordinary[:-1],"unknown"),
                (ordinary.replace(b"\n",b"\r\n"),"unknown"),
                (ordinary+b"x"*NATIVE_CONFIG_DIAGNOSTIC_CAP,"unknown"))
    return all(native_config_category(data)==want for data,want in classified)


def original_default_config_diagnostic(run,info,report):
    # This optional projection must not replace the independently observed
    # failure, including when either classification or receipt writing fails.
    category="unknown"
    try:
        if native_config_controls():
            category=native_config_category(run.stdout)
    except Exception:
        pass
    try:
        receipt("original-default-native-config-diagnostic.json",dict(
            info,stage="original-named-native",role="original-default-native",
            schema=1,source_sha256=report["source_sha256"],exit=2,
            category=category,match_status="unique" if category==NATIVE_CONFIG_UNAVAILABLE else "unknown"))
    except Exception:
        pass


def test_receipt(bazel, name, report, paths, material, download, selected, info):
    witnesses={}
    for target,program in zip(TESTS,PROGRAMS):
        require(download_plan(report)==(download,selected),"wrong exact selected output materialization roster")
        before=verified_runfiles(report,paths,material,target,program)
        run=bazel.command("test",download,"//:"+target,"--strategy=TestRunner=linux-sandbox",
                          "--nocache_test_results","--test_output=all","--test_timeout=180",
                          seconds=900)
        receipt(name+"-"+target.replace(".","-").replace("_","-")+"-stdio.json",stdio(run))
        if name=="original" and target==TESTS[0] and program==PROGRAMS[0] and run.returncode==2:
            original_default_config_diagnostic(run,info,report)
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
        require(download_plan(report)==(download,selected),"wrong exact selected output materialization roster")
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
                           "selected_download_argument_sha256":selected["argument_sha256"],
                           "linux_sandbox_fixed_loopback_configuration":True}
    return witnesses

def positive(bazel,variant,info,root,rows,expected,controls=False):
    stage(variant+"-graph")
    require(variant in POLICY_POSITIVE_SHA and expected==POLICY_POSITIVE_SHA[variant],
            "wrong exact auxiliary theorem source")
    snap=snapshot(root,rows,expected)
    raw,report=query(bazel,variant,snap)
    if controls:
        report["controls"]=fixture_graph.graph_controls(base_graph,raw,{k:v for k,v in report.items()
                                                  if k not in ("raw_graph_sha256","source_sha256")})
    receipt(variant+"-graph.json",dict(info,**report))
    stage(variant+"-selected-download")
    detail("selected-download-plan")
    download,selected=download_plan(report)
    selected_controls=download_controls(report) if controls else None
    receipt(variant+"-selected-download.json",dict(info,source_sha256=snap,
            graph_sha256=report["raw_graph_sha256"],plan=selected,controls=selected_controls))
    stage(variant+"-build")
    run=bazel.command("build",download,"//:owned_input_policy","//:owned_input_policy.tests",
                      *( "//:"+x for x in (*PROGRAMS,*TESTS)))
    receipt(variant+"-build-stdio.json",stdio(run))
    clean_lines(run)
    paths=bazel.paths()
    stage(variant+"-physical-sources")
    physical=physical_sources(bazel,report,paths,rows,expected,controls)
    stage(variant+"-physical-products")
    proof=materialize(bazel,report,paths)
    receipt(variant+"-physical.json",dict(info,source_sha256=snap,sources=physical,**proof))
    stage(variant+"-named-native")
    tests=test_receipt(bazel,variant,report,paths,proof,download,selected,info)
    stage(variant+"-post-native-physical")
    after=physical_sources(bazel,report,paths,rows,expected)
    fields={"rows","linked_rattle_sources","link_metadata_controls"}
    require(set(physical)==set(after)==fields and after["link_metadata_controls"]==[],
            "wrong post-native physical source projection fields")
    projected_before={k:v for k,v in physical.items() if k!="link_metadata_controls"}
    projected_after={k:v for k,v in after.items() if k!="link_metadata_controls"}
    require(download_plan(report)==(download,selected),"wrong exact selected output materialization roster")
    require(projected_after==projected_before and materialize(bazel,report,paths)==proof and
            snapshot(root,rows,expected)==snap,"actual native proof/physical source changed")
    receipt(variant+"-native.json",dict(info,source_sha256=snap,tests=tests,
            physical_source_projection_sha256=sha(canonical(projected_after)),
            selected_download_rechecked=True,selected_download=selected,
            physical_sources_rechecked=True))
    return {"source_sha256":snap,"graph_sha256":report["raw_graph_sha256"],"images":proof["images"],
            "expected_empty_auxiliary_theorems":proof["expected_empty_auxiliary_theorems"],"tests":tests}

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
    require(restored["source_sha256"]==baseline["source_sha256"] and restored["images"]==baseline["images"] and
            restored["expected_empty_auxiliary_theorems"]==baseline["expected_empty_auxiliary_theorems"],
            "wrong restored original native/proof bytes")
    require(set(cases)=={x[0] for x in VARIANTS},"incomplete scoped scalar controls")
    return {"original":baseline,"scalar_cases":cases,"restored":restored}

# Bazel 9.3.1 normally makes output tree entries read-only. Only cleanup
# may normalize missing owner write permission on owned scratch directories.
# Never chmod files, follow symlinks, enter another mount, or change any
# compiler/proof action output permissions during admission.
CLEAN_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC

def directory_identity(st):
    return st.st_dev,st.st_ino,st.st_uid

def owned_mount_id(fd):
    detail("cleanup-mount")
    with open("/proc/self/fdinfo/"+str(fd),"rb") as stream:
        raw=stream.read(4097)
    values=re.findall(rb"(?m)^mnt_id:[ \t]+([1-9][0-9]*)$",raw)
    require(len(raw)<=4096 and len(values)==1,"wrong owned cleanup mount record")
    return int(values[0])

def normalize_owned_directories(root,initial):
    detail("cleanup-root")
    stats={"directories":0,"entries":0,"owner_write_added":0,"symlinks_skipped":0}
    deadline=time.monotonic()+180
    uid=os.geteuid()
    fd=os.open(root,CLEAN_DIR_FLAGS)
    try:
        actual=os.fstat(fd)
        require(stat.S_ISDIR(actual.st_mode) and actual.st_uid==initial.st_uid==uid and
                directory_identity(actual)==directory_identity(initial),
                "wrong owned cleanup root descriptor")
        root_device=actual.st_dev
        root_mount=owned_mount_id(fd)
        def owned_directory(current,expected):
            observed=os.fstat(current)
            require(stat.S_ISDIR(observed.st_mode) and observed.st_uid==expected.st_uid==uid and
                    observed.st_dev==root_device and directory_identity(observed)==directory_identity(expected),
                    "wrong owned cleanup directory identity")
            require(owned_mount_id(current)==root_mount,"wrong owned cleanup mount identity")
            return observed
        def visit(current,expected,depth):
            detail("cleanup-directory",position=stats["directories"])
            require(depth<=128 and stats["directories"]<100000 and time.monotonic()<deadline,
                    "bounded owned cleanup walk")
            observed=owned_directory(current,expected)
            stats["directories"]+=1
            mode=stat.S_IMODE(observed.st_mode)
            detail("cleanup-owner-write",position=stats["directories"])
            require(mode&stat.S_IRUSR and mode&stat.S_IXUSR,
                    "wrong owned cleanup directory mode")
            if not mode&stat.S_IWUSR:
                os.fchmod(current,mode|stat.S_IWUSR)
                after=os.fstat(current)
                require(directory_identity(after)==directory_identity(observed) and
                        stat.S_ISDIR(after.st_mode) and stat.S_IMODE(after.st_mode)==(mode|stat.S_IWUSR),
                        "wrong owned cleanup owner write normalization")
                stats["owner_write_added"]+=1
            with os.scandir(current) as entries:
                for entry in entries:
                    detail("cleanup-entry",position=stats["entries"])
                    require(stats["entries"]<1000000 and time.monotonic()<deadline,
                            "bounded owned cleanup walk")
                    stats["entries"]+=1
                    name=entry.name
                    require(name not in ("",".","..") and "/" not in name,
                            "wrong owned cleanup directory entry")
                    child=os.stat(name,dir_fd=current,follow_symlinks=False)
                    if stat.S_ISLNK(child.st_mode):
                        stats["symlinks_skipped"]+=1
                    elif stat.S_ISDIR(child.st_mode):
                        require(child.st_dev==root_device and child.st_uid==uid,
                                "wrong owned cleanup directory identity")
                        nested=os.open(name,CLEAN_DIR_FLAGS,dir_fd=current)
                        try:
                            visit(nested,child,depth+1)
                        finally:
                            os.close(nested)
                    # All other entries retain their exact permissions.
            owned_directory(current,expected)
        visit(fd,actual,0)
        require(directory_identity(os.fstat(fd))==directory_identity(initial),
                "wrong owned cleanup root descriptor")
    finally:
        os.close(fd)
    return stats

def remove_normalized_root(root,initial):
    detail("cleanup-remove")
    observed=root.lstat()
    require(stat.S_ISDIR(observed.st_mode) and directory_identity(observed)==directory_identity(initial) and
            observed.st_uid==os.geteuid() and shutil.rmtree.avoids_symlink_attacks,
            "wrong exact owned cleanup identity")
    shutil.rmtree(root)
    detail("cleanup-absence")
    require(not root.exists() and not root.is_symlink(),"owned scratch remains")

def cleanup_controls(private):
    # Three finite harmless controls inside the already owned scratch:
    # wrong root identity; a read-only owned directory; a symlink to a
    # separately owned sibling of the control root, never an outside target.
    detail("cleanup-control")
    outer=private/"cleanup-control"
    outer.mkdir(mode=0o700)
    root=outer/"root"
    peer=outer/"peer"
    root.mkdir(mode=0o700)
    peer.mkdir(mode=0o700)
    child=root/"readonly"
    child.mkdir(mode=0o700)
    payload=child/"fixed"
    peer_payload=peer/"fixed"
    payload.write_bytes(b"fixture\n")
    peer_payload.write_bytes(b"peer\n")
    payload_mode=stat.S_IMODE(payload.lstat().st_mode)
    child.chmod(0o555)
    peer.chmod(0o555)
    initial=root.lstat()
    peer_initial=peer.lstat()
    (root/"alias").symlink_to("../peer",target_is_directory=True)
    try:
        normalize_owned_directories(root,peer_initial)
    except AssertionError as error:
        require(error.args==("wrong owned cleanup root descriptor",),"wrong exact owned cleanup control")
    else:
        raise AssertionError("wrong exact owned cleanup control")
    require(stat.S_IMODE(child.lstat().st_mode)==0o555 and
            stat.S_IMODE(peer.lstat().st_mode)==0o555,"wrong exact owned cleanup control")
    counts=normalize_owned_directories(root,initial)
    detail("cleanup-control")
    require(counts=={"directories":2,"entries":3,"owner_write_added":1,"symlinks_skipped":1} and
            stat.S_IMODE(child.lstat().st_mode)==0o755 and
            stat.S_IMODE(payload.lstat().st_mode)==payload_mode and payload.read_bytes()==b"fixture\n" and
            stat.S_IMODE(peer.lstat().st_mode)==0o555 and peer_payload.read_bytes()==b"peer\n" and
            os.readlink(root/"alias")=="../peer","wrong exact owned cleanup control")
    remove_normalized_root(root,initial)
    detail("cleanup-control")
    require(directory_identity(peer.lstat())==directory_identity(peer_initial) and
            stat.S_IMODE(peer.lstat().st_mode)==0o555 and peer_payload.read_bytes()==b"peer\n",
            "wrong exact owned cleanup control")
    peer_counts=normalize_owned_directories(peer,peer_initial)
    detail("cleanup-control")
    require(peer_counts=={"directories":1,"entries":1,"owner_write_added":1,"symlinks_skipped":0},
            "wrong exact owned cleanup control")
    remove_normalized_root(peer,peer_initial)
    outer.rmdir()
    require(not outer.exists() and not outer.is_symlink(),"wrong exact owned cleanup control")
    return {"wrong_root_identity_refused":True,"owned_readonly_directory_removed":True,
            "symlink_peer_unchanged":True,"control_root_absent":True}

def proof_stream_controls(private):
    detail("proof-stream-control","theorem",0)
    root=private/"proof-stream-controls"
    root.mkdir(mode=0o700)
    initial=root.lstat()
    setup_proof_stream_timer()
    fixed=b"0123456789abcdef"
    good=root/"fixed"
    over=root/"over"
    empty=root/"empty"
    directory=root/"directory"
    good.write_bytes(fixed)
    over.write_bytes(fixed+b"x")
    empty.write_bytes(b"")
    directory.mkdir(mode=0o700)
    alias=root/"alias"
    alias.symlink_to("fixed")
    # Harmless tiny text fixtures exercise the same descriptor/hash path;
    # neither a proof, generated executable nor any external target is used.
    budget=ProofStreamBudget(16,10)
    result=streamed_proof_digest(good,budget,16,5)
    require(result=={"bytes":16,"sha256":sha(fixed)} and budget.remaining==0 and
            signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),"wrong exact proof stream control")

    def refuse(path,available,limit,chunk,expected,expired=False):
        trial=ProofStreamBudget(available,10)
        if expired: trial.deadline=time.monotonic()-1
        try:
            streamed_proof_digest(path,trial,limit,chunk)
        except AssertionError as error:
            require(error.args==(expected,) and trial.remaining==available and
                    signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),"wrong exact proof stream control")
        else:
            raise AssertionError("wrong exact proof stream control")

    detail("proof-stream-control","theorem",1)
    refuse(over,32,16,5,"selected proof per-file byte cap")
    detail("proof-stream-control","theorem",2)
    refuse(good,15,16,5,"selected proof aggregate byte cap")
    detail("proof-stream-control","theorem",3)
    refuse(empty,16,16,5,"empty streamed proof product")
    detail("proof-stream-control","theorem",4)
    refuse(directory,16,16,5,"wrong streamed proof regular kind")
    detail("proof-stream-control","theorem",5)
    trial=ProofStreamBudget(16,10)
    try:
        streamed_proof_digest(alias,trial,16,5)
    except OSError as error:
        require(error.errno==errno.ELOOP and trial.remaining==16 and
                signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),"wrong exact proof stream control")
    else:
        raise AssertionError("wrong exact proof stream control")
    detail("proof-stream-control","theorem",6)
    refuse(good,16,16,5,"selected proof streaming deadline",True)
    detail("proof-stream-control","theorem",7)
    refuse(good,16,PROOF_STREAM_FILE_CAP+1,5,"wrong streamed proof limits")
    detail("proof-stream-control","theorem",8)
    refuse(good,16,16,PROOF_STREAM_CHUNK+1,"wrong streamed proof limits")
    detail("proof-stream-control","theorem",9)
    try:
        ProofStreamBudget(PROOF_STREAM_TOTAL_CAP+1,PROOF_STREAM_SECONDS)
    except AssertionError as error:
        require(error.args==("wrong streamed proof limits",),"wrong exact proof stream control")
    else:
        raise AssertionError("wrong exact proof stream control")
    detail("proof-stream-control","theorem",10)
    try:
        ProofStreamBudget(PROOF_STREAM_TOTAL_CAP,PROOF_STREAM_SECONDS+1)
    except AssertionError as error:
        require(error.args==("wrong streamed proof limits",),"wrong exact proof stream control")
    else:
        raise AssertionError("wrong exact proof stream control")

    # A separate, shared tiny budget is depleted by a successful digest;
    # the second valid regular file must not reset that cumulative limit.
    detail("proof-stream-control","theorem",11)
    cumulative=ProofStreamBudget(24,10)
    require(streamed_proof_digest(good,cumulative,16,5)==result and cumulative.remaining==8,
            "wrong exact proof stream control")
    try:
        streamed_proof_digest(good,cumulative,16,5)
    except AssertionError as error:
        require(error.args==("selected proof aggregate byte cap",) and cumulative.remaining==8 and
                signal.getitimer(signal.ITIMER_REAL)==(0.0,0.0),"wrong exact proof stream control")
    else:
        raise AssertionError("wrong exact proof stream control")

    # Finite internal role metadata controls: only exact primary contract,
    # theorem and typing artifacts may reach the same existing budget.
    def record(path,mnemonic,output=None,tree=False):
        return {"mnemonic":mnemonic,"output":output if output is not None else path,
                "outputs":{path:1},"tree_outputs":[path] if tree else []}
    approved=(("fixture.theorem","RattleTheorem"),("fixture.linked-theorem","RattleTheorem"),
              ("fixture.typing","RattleTyping"),("fixture.contracts","RattleContracts"))
    ordinary=(("fixture.rtb","RattleBodies"),("fixture.verdict","RattleVerdict"))
    for index,(path,mnemonic) in enumerate(approved,12):
        detail("proof-stream-control","contract" if mnemonic=="RattleContracts" else "theorem",index)
        require(graph_proof_stream_role({"records":{path:record(path,mnemonic)}},path),
                "wrong exact proof stream control")
    for index,(path,mnemonic) in enumerate(ordinary,16):
        detail("proof-stream-control","other",index)
        require(not graph_proof_stream_role({"records":{path:record(path,mnemonic)}},path),
                "wrong exact proof stream control")
    # A primary contract's distinct graph-declared products remain on
    # their existing ordinary path (the cache is a tree, not a byte read).
    primary="fixture.contracts"
    sides=tuple(primary+x for x in (".below",".records",".layouts",".cache"))
    family=record(primary,"RattleContracts")
    family["outputs"].update({x:i for i,x in enumerate(sides,2)})
    family["tree_outputs"]=[primary+".cache"]
    require(graph_proof_stream_role({"records":{primary:family}},primary),
            "wrong exact proof stream control")
    for index,path in enumerate(sides,18):
        detail("proof-stream-control","contract-side",index)
        require(not graph_proof_stream_role({"records":{primary:family}},path),
                "wrong exact proof stream control")
    wrongs=(("fixture.theorem",None),
            ("fixture.theorem",record("fixture.theorem","RattleTyping")),
            ("fixture.typing",record("fixture.typing","RattleTyping",output="other.typing")),
            ("fixture.theorem",record("fixture.theorem","RattleTheorem",tree=True)),
            ("fixture.verdict",record("fixture.verdict","RattleTheorem")),
            ("fixture.contracts",None),
            ("fixture.contracts",record("fixture.contracts","RattleTyping")),
            ("fixture.contracts",record("fixture.contracts","RattleContracts",output="other.contracts")),
            ("fixture.contracts",record("fixture.contracts","RattleContracts",tree=True)),
            ("fixture.contracts",dict(record("fixture.contracts","RattleContracts"),outputs={})),
            ("fixture.contracts.below",record("fixture.contracts.below","RattleContracts")))
    for index,(path,wrong) in enumerate(wrongs,22):
        detail("proof-stream-control","other",index)
        try:
            graph_proof_stream_role({"records":{} if wrong is None else {path:wrong}},path)
        except AssertionError as error:
            require(error.args==("wrong graph-bound proof stream role",),"wrong exact proof stream control")
        else:
            raise AssertionError("wrong exact proof stream control")
    # The independent exact test-only placeholder classification does not
    # change the generic empty-stream refusal above. Exercise only fabricated
    # ordinary graph metadata and the existing harmless empty text control.
    auxiliary_graph={"directory":"fixture","records":{},"selected":[],"material":[],"roots":[]}
    auxiliary_expected={}
    for program in PROGRAMS:
        main="fixture/"+program+".theorem"
        auxiliary="fixture/"+program+".tests.theorem"
        verdict="fixture/"+program+".verdict"
        for path,owner,mnemonic in ((main,"//:"+program,"RattleTheorem"),
                                    (auxiliary,"//:"+program+".tests","RattleTheorem"),
                                    (verdict,"//:"+program,"RattleVerdict")):
            aux_row=record(path,mnemonic)
            aux_row["owner"]=owner
            aux_row["outputs"][path+".cache"]=2
            aux_row["tree_outputs"]=[path+".cache"]
            aux_row["inputs"]={}
            auxiliary_graph["records"][path]=aux_row
            auxiliary_graph["selected"].append(path)
            auxiliary_graph["material"].append(path)
        auxiliary_graph["records"][verdict]["inputs"]={main:1}
        auxiliary_graph["roots"].extend((auxiliary,verdict))
        auxiliary_expected[auxiliary]=program
    policy_main="fixture/"+POLICY_LIBRARY+".theorem"
    policy_aux="fixture/"+POLICY_LIBRARY+".tests.theorem"
    policy_typing="fixture/"+POLICY_LIBRARY+".typing"
    for path,owner,mnemonic in ((policy_main,"//:"+POLICY_LIBRARY,"RattleTheorem"),
                                (policy_aux,"//:"+POLICY_LIBRARY+".tests","RattleTheorem"),
                                (policy_typing,"//:"+POLICY_LIBRARY,"RattleTyping")):
        aux_row=record(path,mnemonic)
        aux_row["owner"]=owner
        aux_row["outputs"][path+".cache"]=2
        aux_row["tree_outputs"]=[path+".cache"]
        aux_row["inputs"]={name:i for i,name in enumerate(sorted(POLICY_THEOREM_SOURCES),1)}
        auxiliary_graph["records"][path]=aux_row
        auxiliary_graph["selected"].append(path)
        auxiliary_graph["material"].append(path)
    auxiliary_graph["records"][policy_typing]["inputs"]={policy_main:1}
    auxiliary_graph["roots"].extend((policy_aux,policy_typing))
    for program in PROGRAMS:
        auxiliary_graph["records"]["fixture/"+program+".verdict"]["inputs"][policy_typing]=2
    auxiliary_expected[policy_aux]=POLICY_LIBRARY
    require(expected_empty_auxiliary_theorems(auxiliary_graph)==auxiliary_expected and
            empty_auxiliary_digest(empty)=={"bytes":0,"sha256":EMPTY_AUXILIARY_SHA},
            "wrong exact auxiliary theorem control")
    first_program=PROGRAMS[0]
    first_aux="fixture/"+first_program+".tests.theorem"
    first_main="fixture/"+first_program+".theorem"
    first_verdict="fixture/"+first_program+".verdict"
    for alteration in ("wrong-owner","missing-root","missing-main","missing-verdict-edge"):
        trial_graph=json.loads(json.dumps(auxiliary_graph))
        if alteration=="wrong-owner":
            trial_graph["records"][first_aux]["owner"]="//:"+first_program
        elif alteration=="missing-root":
            trial_graph["roots"].remove(first_aux)
        elif alteration=="missing-main":
            trial_graph["material"].remove(first_main)
        else:
            trial_graph["records"][first_verdict]["inputs"]={}
        try:
            expected_empty_auxiliary_theorems(trial_graph)
        except AssertionError as error:
            require(error.args==("wrong exact auxiliary theorem role",),
                    "wrong exact auxiliary theorem control")
        else:
            raise AssertionError("wrong exact auxiliary theorem control")
    for alteration in ("wrong-policy-owner","wrong-policy-family","missing-policy-source",
                       "missing-policy-main","missing-policy-typing-root","missing-policy-typing-edge",
                       "missing-policy-default-verdict-edge","missing-policy-baseline-verdict-edge"):
        trial_graph=json.loads(json.dumps(auxiliary_graph))
        if alteration=="wrong-policy-owner":
            trial_graph["records"][policy_aux]["owner"]="//:"+POLICY_LIBRARY
        elif alteration=="wrong-policy-family":
            trial_graph["records"][policy_aux]["tree_outputs"]=[]
        elif alteration=="missing-policy-source":
            del trial_graph["records"][policy_aux]["inputs"]["src/policy.rt"]
        elif alteration=="missing-policy-main":
            trial_graph["material"].remove(policy_main)
        elif alteration=="missing-policy-typing-root":
            trial_graph["roots"].remove(policy_typing)
        elif alteration=="missing-policy-typing-edge":
            trial_graph["records"][policy_typing]["inputs"]={}
        elif alteration=="missing-policy-default-verdict-edge":
            del trial_graph["records"]["fixture/"+PROGRAMS[0]+".verdict"]["inputs"][policy_typing]
        else:
            del trial_graph["records"]["fixture/"+PROGRAMS[1]+".verdict"]["inputs"][policy_typing]
        try:
            expected_empty_auxiliary_theorems(trial_graph)
        except AssertionError as error:
            require(error.args==("wrong exact auxiliary theorem role",),
                    "wrong exact auxiliary theorem control")
        else:
            raise AssertionError("wrong exact auxiliary theorem control")
    try:
        empty_auxiliary_digest(good)
    except AssertionError as error:
        require(error.args==("wrong regular source type or cap",),
                "wrong exact auxiliary theorem control")
    else:
        raise AssertionError("wrong exact auxiliary theorem control")
    require(expected_empty_auxiliary_theorems(auxiliary_graph)==auxiliary_expected,
            "wrong exact auxiliary theorem control")
    remove_normalized_root(root,initial)
    return {"exact_boundary_and_chunked_digest":True,"stream_refusals":11,
            "auxiliary_theorem_controls":{"exact_roles":3,"empty_receipt":True,
                                          "wrong_metadata_refusals":12,"nonempty_refusal":True},
            "eligible_proof_roles":4,"unchanged_ordinary_roles":2,
            "unchanged_contract_sides":4,"wrong_role_refusals":11,
            "contract_primary_with_declared_sides":True,"control_root_absent":True}

def main():
    global EVIDENCE, DETAIL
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
        stage("owned-cleanup-controls")
        receipt("cleanup-controls.json",dict(info,**cleanup_controls(private)))
        stage("owned-proof-stream-controls")
        receipt("proof-stream-controls.json",dict(info,**proof_stream_controls(private)))
        result=execute(info,private,upstream,fixed,codec)
    except Exception as error:
        # Keep the primary cause even if independent scratch cleanup refuses.
        receipt("primary-refusal.json",dict(info,**coarse_refusal(error)))
        raise
    finally:
        previous_stage=STAGE
        previous_detail=dict(DETAIL)
        stage("cleanup")
        try:
            detail("cleanup-root")
            observed=private.lstat()
            require(private.parent==temp and stat.S_ISDIR(observed.st_mode) and
                    (observed.st_dev,observed.st_ino)==(initial.st_dev,initial.st_ino),
                    "wrong exact owned cleanup identity")
            normalization=normalize_owned_directories(private,initial)
            remove_normalized_root(private,initial)
            detail("cleanup-tracked-source")
            require(git(REPO,"status","--porcelain","--untracked-files=no")=="",
                    "actual tracked checkout changed")
            detail("cleanup-receipt")
            receipt("cleanup.json",dict(info,owned_scratch_absent=True,tracked_source_unchanged=True,
                                        owner_directory_cleanup=normalization))
        except Exception as error:
            receipt("cleanup-refusal.json",dict(info,**coarse_refusal(error)))
            raise
        if result is None:
            stage(previous_stage)
            DETAIL=previous_detail
    receipt("accepted.json",dict(info,**result,scope="finite ordinary local loopback and two source-called scalar predicates only"))

if __name__=="__main__":
    try:
        main()
    except Exception as error:
        if EVIDENCE is not None and EVIDENCE.is_dir() and not EVIDENCE.is_symlink():
            receipt("refused.json",dict(kind="scoped-refusal",**coarse_refusal(error)))
        print("OWNED_COMPLETION_REFUSED",flush=True)
        sys.exit(1)
