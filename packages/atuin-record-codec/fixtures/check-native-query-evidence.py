"""Hosted-only native record test chain; no raw graph, logs or binaries retained."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

RATTLE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
FANG = "eb3c017963684453df0273cc1ec884357ebb72ba"
RUNNER_SHA = "cc9234934ca299099b11badacbebc1a77a7721613fcb1aeb4ab3246d301c4ec2"
RULES_SHA = "3d00293faee8817744c4a83e73daf2c01646e1b562a913e0c9623bbff8c2bd32"
SOURCES = tuple("src/" + n + ".rt" for n in
                ("lib", "policy", "status_query", "status_query_policy", "status_query_tests", "tests"))
NATIVE = ("record_test_harness", "record_test_io_harness")
LIST = "atuin_record_codec.tests.test-list"
LAUNCHER = "record_test.sh"
RUNNER = "external/rattle+/bazel/run_tests.sh"
BODY_MAX = 32 * 1024 * 1024
GRAPH_MAX = 256 * 1024 * 1024
WRAPPER = '#!/bin/sh\nexec ../rattle+/bazel/run_tests.sh record_test_harness record_test_io_harness atuin_record_codec.tests.test-list "$@"\n'
TESTLOG_PREFIX = ('exec ${PAGER:-/usr/bin/less} "$0" || exit 1\n'
                  'Executing tests from //:record_test\n'
                  '-----------------------------------------------------------------------------\n').encode()
BUILD_PATH = re.compile(r"bazel-out/[A-Za-z0-9._+~-]+/bin")
PROOF_INPUTS = ("atuin_record_codec.tests.linked-theorem", "atuin_record_codec.tests.rtb")
CONFIG_PROFILE = "explicit-untrimmed-native-v1"
CONFIG_ROLES = {
    LIST: "test-list",
    "atuin_record_codec.tests.rtb": "app-bodies",
    "atuin_record_codec.tests.linked-theorem": "app-linked-theorem",
    "record_test_harness.rtb": "plain-bodies",
    "record_test_harness.theorem": "plain-theorem",
    "record_test_harness.verdict": "plain-verdict",
    "record_test_harness": "plain-publication",
    "record_test_io_harness.rtb": "io-bodies",
    "record_test_io_harness.theorem": "io-theorem",
    "record_test_io_harness.verdict": "io-verdict",
    "record_test_io_harness": "io-publication",
    LAUNCHER: "test-launcher",
    LAUNCHER+".runfiles": "test-runfiles",
}


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate graph JSON key")
        result[key] = value
    return result


def numeric(value):
    require(type(value) in (str, int) and re.fullmatch(r"[1-9][0-9]*", str(value)),
            "wrong exact positive graph identifier")
    return int(value)


def indexes(items):
    result = {}
    for row in items:
        identifier = numeric(row["id"])
        require(identifier not in result, "duplicate graph identifier")
        result[identifier] = row
    return result


def ids(items):
    result = [numeric(i) for i in items]
    require(len(result) == len(set(result)), "duplicate graph action identifier")
    return set(result)


class NativeGraph:
    def __init__(self, value, diagnose_config=True):
        self.targets = indexes(value["targets"])
        self.frags = indexes(value["pathFragments"])
        self.sets = indexes(value["depSetOfFiles"])
        self.configs = indexes(value["configuration"])
        self.artifacts = indexes(value["artifacts"])
        self.paths, self.path_ids, self.makers = {}, {}, {}
        self.actions = value["actions"]
        for n, row in self.artifacts.items():
            parts, seen = [], set()
            parent = numeric(row["pathFragmentId"])
            while parent:
                require(parent not in seen, "cyclic graph path")
                seen.add(parent)
                item = self.frags[parent]
                label = item["label"]
                require(type(label) is str and label and not any(
                    part in ("", ".", "..") for part in label.split("/")) and not label.startswith("/"),
                    "invalid relative graph fragment")
                parts.append(label)
                parent = numeric(item["parentId"]) if "parentId" in item else 0
            path = "/".join(reversed(parts))
            self.paths[n] = path
            self.path_ids.setdefault(path, []).append(n)
        for action in self.actions:
            for n in ids(action.get("outputIds", [])):
                require(n in self.paths, "missing graph product")
                self.makers.setdefault(n, []).append(action)
        roots = [p.rsplit("/", 1)[0] for p in self.paths.values()
                 if p.endswith("/record_test_harness") and BUILD_PATH.fullmatch(p.rsplit("/", 1)[0])]
        require(len(roots) == 1, "wrong native configured directory")
        self.directory = roots[0]
        self.compiler = self.directory + "/external/rattle+/rattle"
        self.cfg = None
        self.cfg_role = "none"
        self.diagnose_config = diagnose_config
        self.records = {}

    def id(self, path):
        choices = self.path_ids.get(path, [])
        require(len(choices) == 1, "missing or competing exact native artifact")
        return choices[0]

    def source(self, path):
        n = self.id(path)
        require(not self.makers.get(n) and not self.artifacts[n].get("isTreeArtifact", False),
                "native source detached or generated")
        return n

    def inputs(self, action):
        active, seen, result = set(), set(), set()
        def visit(n):
            require(n not in active, "cyclic graph input set")
            if n in seen:
                return
            active.add(n)
            row = self.sets[n]
            result.update(ids(row.get("directArtifactIds", [])))
            for child in ids(row.get("transitiveDepSetIds", [])):
                visit(child)
            active.remove(n)
            seen.add(n)
        for n in ids(action.get("inputDepSetIds", [])):
            visit(n)
        require(result <= self.paths.keys(), "missing graph input")
        return result

    def args(self, action):
        params = {}
        for file in action.get("paramFiles", []):
            name = file["execPath"]
            require(name not in params, "duplicate native parameter file")
            params[name] = file["arguments"]
        def expand(argv, active):
            for arg in argv:
                if arg.startswith("@"):
                    name = arg[1:]
                    require(name in params and name not in active, "unresolved native parameter file")
                    yield from expand(params[name], active | {name})
                else:
                    yield arg
        return list(expand(action.get("arguments", []), set()))

    def config_role(self, path):
        if path == self.directory.removesuffix("/bin")+"/testlogs/record_test/test.log":
            return "test-runner"
        suffix = path.removeprefix(self.directory+"/")
        require(path.startswith(self.directory+"/") and suffix in CONFIG_ROLES,
                "unexpected configured native role")
        return CONFIG_ROLES[suffix]

    def config_fingerprint(self, cfg):
        # Bazel's aquery KnownConfigurations emits only checksum, mnemonic,
        # platformName, isTool and id, not TestOptions or fragment values.
        # Hash only the bounded field projection; never print raw graph values.
        row = self.configs.get(cfg, {})
        safe = {}
        for key in ("checksum", "mnemonic", "platformName"):
            value = row.get(key)
            safe[key] = value if type(value) is str and len(value)<=256 else None
        safe["isTool"] = row.get("isTool",False) if row and type(row.get("isTool",False)) is bool else None
        return sha(json.dumps(safe, sort_keys=True, separators=(",",":")).encode())

    def configuration_refused(self, role, cfg, category):
        if not self.diagnose_config:
            return
        expected, actual = self.configs.get(self.cfg,{}), self.configs.get(cfg,{})
        # The role and category are fixed strings selected by the checker;
        # every other observation is a bounded count, boolean or digest.
        same = {key: bool(expected and actual and expected.get(key)==actual.get(key))
                for key in ("checksum","mnemonic","platformName")}
        print("NATIVE_CONFIG_REFUSAL "+json.dumps({
            "profile":CONFIG_PROFILE,"category":category,"role":role,
            "first_role":self.cfg_role,"config_count_capped":min(len(self.configs),9999),
            "expected_sha256":self.config_fingerprint(self.cfg),
            "actual_sha256":self.config_fingerprint(cfg),"same_checksum":same["checksum"],
            "same_mnemonic":same["mnemonic"],"same_platform":same["platformName"],
        }, sort_keys=True,separators=(",",":")),file=sys.stderr,flush=True)

    def product(self, path, owner, mnemonic, outputs=None):
        n = self.id(path)
        require(len(self.makers.get(n, [])) == 1, "missing or competing exact native producer")
        action = self.makers[n][0]
        require(self.targets[numeric(action["targetId"])]["label"] == owner
                and action["mnemonic"] == mnemonic, "wrong exact native producer owner or mnemonic")
        role = self.config_role(path)
        try:
            cfg = numeric(action["configurationId"])
        except (AssertionError, KeyError):
            self.configuration_refused(role,None,"missing-or-invalid")
            raise AssertionError("wrong native configured target") from None
        if cfg not in self.configs or self.configs[cfg].get("isTool", False):
            self.configuration_refused(role,cfg,"unknown-or-tool")
            raise AssertionError("wrong native configured target")
        if self.cfg is None:
            self.cfg = cfg
            self.cfg_role = role
        if cfg != self.cfg:
            self.configuration_refused(role,cfg,"distinct-configuration")
            raise AssertionError("native configured action mismatch")
        if outputs is not None:
            require(ids(action["outputIds"]) == {self.id(p) for p in outputs},
                    "unexpected exact native output family")
        self.records[path] = {
            "output_id": n, "owner": owner, "mnemonic": mnemonic,
            "configuration_id": cfg,
            "arguments_sha256": sha(json.dumps(self.args(action), separators=(",", ":")).encode()),
        }
        return action, n

    def bind(self, path, action, required, exact=False):
        actual = self.inputs(action)
        selected = {self.id(p) for p in required}
        require(selected <= actual and (not exact or selected == actual),
                "detached or unexpected native configured inputs")
        self.records[path]["checked_input_ids"] = {p: self.id(p) for p in required}

    def d(self, name):
        return self.directory + "/" + name

    def interface_paths(self, tested):
        r = "external/rattle+/library/"
        modules = (r + "core/core", "external/fang+/fang", "external/fang_uuid+/fang_uuid", r + "std/std") if tested else (
            r + "core/core", "atuin_record_codec.tests", r + "std/std")
        return [self.d(p + ".rti") for p in modules], [self.d(p + ".rtc") for p in modules]

    def role_args(self, action, step, crate, target, root, tested, interfaces, codegen):
        flags = self.args(action)
        require(flags[:2] == [self.compiler, step]
                and flags.count("--crate-name") == 1 and flags[flags.index("--crate-name")+1] == crate
                and flags.count("--output") == 1 and flags[flags.index("--output")+1] == target
                and flags.count("--tests") == int(tested)
                and not any(x.startswith("--tests=") or x in ("--unproved", "--unproved-module", "--fallback", "--axiom")
                            or any(x.startswith(f+"=") for f in ("--unproved","--unproved-module","--fallback","--axiom"))
                            for x in flags), "wrong native compiler role or selection")
        for selector, expected in (("--interface", interfaces), ("--codegen-interface", codegen)):
            values = [flags[i+1] for i,x in enumerate(flags[:-1]) if x == selector]
            require(values == expected and not any(x.startswith(selector+"=") for x in flags),
                    "wrong exact native interface arguments")
        if step in ("test-list", "bodies"):
            require(flags[-1] == root and flags.count(root) == 1, "wrong native source root")
        else:
            require(flags.count("--untracked") == 1 and flags[flags.index("--untracked")+1] == root,
                    "wrong native theorem root")
        return flags

    def list_and_app(self):
        for path in SOURCES:
            self.source(path)
        interfaces, codegen = self.interface_paths(True)
        listing = self.d(LIST)
        action, _ = self.product(listing, "//:atuin_record_codec.tests", "RattleTestList", [listing])
        expected = [self.compiler, "test-list", "--crate-name", "atuin_record_codec", "--tests",
                    "--threads", "1", "--output", listing]
        for flag, values in (("--interface", interfaces), ("--codegen-interface", codegen)):
            for val in values:
                expected.extend([flag, val])
        expected.append("src/lib.rt")
        require(self.args(action)==expected, "wrong exact test-list source command")
        self.bind(listing, action, [self.compiler, *SOURCES, *interfaces, *codegen], exact=True)
        app_bodies = self.d("atuin_record_codec.tests.rtb")
        app_export = self.d("atuin_record_codec.tests.rtg")
        bodies, _ = self.product(app_bodies, "//:atuin_record_codec.tests", "RattleBodies",
                                  [app_bodies, app_export])
        args = self.role_args(bodies, "bodies", "atuin_record_codec", app_bodies,
                              "src/lib.rt", True, interfaces, codegen)
        require(args.count("--export-output")==1 and args[args.index("--export-output")+1]==app_export,
                "wrong app native body export")
        self.bind(app_bodies, bodies, [self.compiler, *SOURCES, *interfaces, *codegen], exact=True)
        linked = self.d("atuin_record_codec.tests.linked-theorem")
        theorem, _ = self.product(linked, "//:atuin_record_codec.tests", "RattleTheorem")
        require(self.args(theorem).count(linked)==1 and self.args(theorem).count("--tests")==1,
                "wrong linked test theorem")
        self.bind(linked, theorem, [self.compiler, *SOURCES, "proofs/Lib.antt"])
        self.source("proofs/Lib.antt")

    def harness(self, target):
        io = target == NATIVE[1]
        owner = "//:" + target
        program = "external/rattle+/bazel/harness/" + ("with_io.rt" if io else "plain.rt")
        protocol = "external/rattle+/bazel/harness/protocol.rt"
        self.source(program)
        self.source(protocol)
        interfaces, codegen = self.interface_paths(False)
        path, export = self.d(target+".rtb"), self.d(target+".rtg")
        bodies, _ = self.product(path, owner, "RattleBodies", [path, export])
        words = self.role_args(bodies, "bodies", target, path, program, False, interfaces, codegen)
        require(words.count("--export-output")==1 and words[words.index("--export-output")+1]==export,
                "wrong native harness body export")
        self.bind(path, bodies, [self.compiler, program, protocol, *interfaces, *codegen], exact=True)
        theorem_path = self.d(target+".theorem")
        theorem, _ = self.product(theorem_path, owner, "RattleTheorem",
                                  [theorem_path, theorem_path+".cache"])
        args = self.role_args(theorem, "theorem", target, theorem_path, program, False, interfaces, [])
        selectors = [args[i+1] for i,x in enumerate(args[:-1]) if x=="--if-io-tests"]
        require(selectors == (interfaces if io else []) and not any(x.startswith("--if-io-tests=") for x in args),
                "wrong IO harness theorem selection")
        theorem_inputs = [self.compiler, program, protocol, *interfaces]
        if io:
            proof = "external/rattle+/bazel/harness/proofs/Lib.antt"
            self.source(proof)
            require("Lib.antt="+proof in args, "wrong pinned IO harness theorem proof")
            theorem_inputs.append(proof)
        self.bind(theorem_path, theorem, theorem_inputs)

        verdict = self.d(target+".verdict")
        action, _ = self.product(verdict, owner, "RattleVerdict", [verdict, verdict+".cache"])
        words = self.args(action)
        require(words[:2] == [self.compiler, "verdict"]
                and words.count("--crate-name")==1 and words[words.index("--crate-name")+1]==target
                and words.count("--output")==1 and words[words.index("--output")+1]==verdict
                and words.count("--no-fallback")==1
                and not any(x in ("--unproved","--axiom","--fallback","--unproved-module","--image","--sliced")
                    or any(x.startswith(f+"=") for f in ("--no-fallback","--unproved","--axiom","--fallback",
                                                         "--unproved-module","--image","--sliced","--if-io-tests"))
                    for x in words), "wrong no-fallback native verdict")
        selectors = [words[i+1] for i,x in enumerate(words[:-1]) if x=="--if-io-tests"]
        require(selectors == (interfaces if io else []), "wrong native IO verdict selection")
        proofs = [self.d(PROOF_INPUTS[0]), theorem_path]
        require(all(words.count(p)==1 for p in proofs), "detached native verdict theorem")
        hints = [words[i+1] for i,x in enumerate(words[:-1]) if x=="--bodies"]
        require(all(hints.count(p)==1 for p in (self.d(PROOF_INPUTS[1]),path)),
                "detached native verdict bodies")
        logic = self.d("external/rattle+/bazel/checked_linux_logic")
        hashes = self.d("external/rattle+/bazel/linux_logic.hashes")
        for flag, val in (("--checked-logic",logic),("--logic-hashes",hashes)):
            require(words.count(flag)==1 and words[words.index(flag)+1]==val, "wrong native checked logic")
        self.bind(verdict, action, [self.compiler, *proofs, self.d(PROOF_INPUTS[1]), path, logic, hashes,
                                   *(interfaces if io else [])])
        published = self.d(target)
        publish, _ = self.product(published, owner, "RattlePublish", [published])
        require(numeric(publish["targetId"])==numeric(action["targetId"])
                and self.args(publish)==["/bin/bash","-c",'cp "$1" "$2"',"",verdict,published]
                and not publish.get("environmentVariables",[]), "wrong exact native publication")
        self.bind(published,publish,[verdict],exact=True)

    def test_runner(self):
        self.source(RUNNER)
        launcher = self.d(LAUNCHER)
        write, _ = self.product(launcher, "//:record_test", "FileWrite", [launcher])
        require(not self.inputs(write) and not self.args(write) and write.get("isExecutable") is True
                and write.get("fileContents")==WRAPPER, "wrong exact configured launcher bytes")
        runfiles=self.d(LAUNCHER+".runfiles")
        tree, _ = self.product(runfiles, "//:record_test", "RunfilesTree", [runfiles])
        self.bind(runfiles,tree,[launcher,RUNNER,self.d(LIST),*(self.d(t) for t in NATIVE)])
        log = self.directory.removesuffix("/bin")+"/testlogs/record_test/test.log"
        action, _ = self.product(log,"//:record_test","TestRunner")
        argv=self.args(action)
        require(len(argv)==2 and re.fullmatch(r"external/bazel_tools(?:\+)?/tools/test/test-setup[.]sh",argv[0])
                and argv[1]=="./record_test.sh", "wrong exact native test-runner command")
        self.bind(log,action,[runfiles,argv[0]])
        # Only one actual TestRunner action, no other test/shard/retry output.
        require(sum(1 for candidate in self.actions if candidate["mnemonic"]=="TestRunner")==1,
                "unexpected native test runner inventory")
        return log

    def check(self):
        self.list_and_app()
        for target in NATIVE:
            self.harness(target)
        log=self.test_runner()
        return {"configured_directory":self.directory,"test_log":log,"native_actions":self.records,
                "native_configuration":{"profile":CONFIG_PROFILE,"all_selected_configuration_ids_equal":True,
                                        "fingerprint_sha256":self.config_fingerprint(self.cfg)}}


def checked_graph(path):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=GRAPH_MAX,
            "missing bounded actual native action graph")
    raw=path.read_bytes()
    value=json.loads(raw,object_pairs_hook=unique_object,parse_constant=lambda _: require(False,"invalid graph JSON constant"))
    result=NativeGraph(value).check()
    result["raw_graph_sha256"]=sha(raw)
    return value,result

NATIVE_NAMES = frozenset((
    "atuin_record_codec::status_query_tests::status_empty_and_permuted_map_preserve_exact_keys_and_integer",
    "atuin_record_codec::status_query_tests::status_reject_duplicate_and_invalid_values_without_collapsing",
    "atuin_record_codec::status_query_tests::status_exact_count_and_escaped_output_limit",
    "atuin_record_codec::status_query_tests::decoded_query_fields_preserve_legacy_tag_and_compatible_uuid",
    "atuin_record_codec::status_query_tests::decoded_query_rejects_missing_duplicate_invalid_and_overflow",
    "atuin_record_codec::status_query_tests::decoded_query_explicit_page_bound_never_clamps",
    "atuin_record_codec::status_query_tests::decoded_query_exact_aggregate_pair_and_tag_limits",
    "atuin_record_codec::status_query_tests::scalar_controls_cover_full_byte_class_and_numeric_edges",
    "atuin_record_codec::tests::exact_counter_opaque_alias_and_host_semantics",
    "atuin_record_codec::tests::duplicate_alias_missing_wrong_type_and_malformed_reject",
    "atuin_record_codec::tests::unsafe_signed_bigint_and_non_integer_spellings_reject",
    "atuin_record_codec::tests::exact_document_and_batch_boundaries_no_partial_acceptance",
    "atuin_record_codec::tests::field_budgets_and_output_escaping_are_bounded",
    "atuin_record_codec::tests::fang_uuid_adapter_preserves_all_legacy_spellings_and_exact_bytes",
    "atuin_record_codec::tests::fang_uuid_adapter_rejects_bad_grammar_and_whole_invalid_batch",
    "atuin_record_codec::tests::explicit_document_profile_preserves_standard_and_all_64_65_100_records",
    "atuin_record_codec::status_query_tests::http_next_query_decodes_once_and_preserves_owned_result",
    "atuin_record_codec::status_query_tests::http_next_query_distinguishes_transport_decode_and_typed_failures",
    "atuin_record_codec::status_query_tests::http_next_query_preserves_exact_numeric_and_uuid_profiles",
    "atuin_record_codec::status_query_tests::http_next_query_keeps_pair_and_tag_limits",
    "atuin_record_codec::status_query_tests::http_next_query_request_line_boundary_is_transport_only",
))

START="==================== Test output for //:record_test:"
END="================================================================================"
TESTING="INFO: From Testing //:record_test:"
FOUND="INFO: Found 1 test target..."
TARGET="Target //:record_test up-to-date:"
TARGET_PATH="  bazel-bin/record_test.sh"
BUILT=re.compile(r"INFO: Build completed successfully, [1-9][0-9]* total actions?")
PASSED=re.compile(r"//:record_test[ \t]+PASSED in [0-9]+(?:\.[0-9]+)?s")
EXECUTED="Executed 1 out of 1 test: 1 test passes."
SIZE_WARNING=("There were tests whose specified size is too big. Use the "
              "--test_verbose_timeout_warnings command line option to see which ones these are.")
ELAPSED=re.compile(r"INFO: Elapsed time: [0-9]+(?:\.[0-9]+)?s, Critical Path: [0-9]+(?:\.[0-9]+)?s")
RAN=r"(?:action cache hit|disk cache hit|remote cache hit|internal|local|worker|(?:processwrapper|linux|darwin)-sandbox)"
PROCESSES=re.compile(rf"INFO: [1-9][0-9]* process(?:es)?(?:: \d+ {RAN}(?:, \d+ {RAN})*)?\.")
FINISHED=re.compile(r"\[([1-9][\d,]*) / ([1-9][\d,]*)\] 1 / 1 tests?; no actions running")
BAD_BYTES=re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]")
BROKEN=re.compile(r"(?i)\b(?:fatal|errors?|fail(?:s|ed|ures?)?|panic(?:s|ked)?|crash(?:es|ed)?|killed|"
                  r"segmentation|traceback|stack overflow|out of memory|\w+error|signal \d+|sig[a-z]{3,4}|"
                  r"time(?:d )?out|terminated|abort\w*|dumped core)\b")
PROGRESS=re.compile(
    r"\[[\d,]+ / [\d,]+\] (?:\d+ / \d+ tests?; )?(?:no actions running|checking cached actions|\d+ actions?(?:, \d+)? running|(?:\[\w+\] )?"
    r"(?:Checking the [\w-]+ of|Running the [\w-]+ step of|Testing|RattlePublish|Action|BazelWorkspaceStatusAction|runfiles for|Checking the antt library|Copying|Creating symlink"
    r"|Creating (?:source manifest|runfiles tree)(?: for)?|Writing (?:file|script|repo mapping manifest for)|Executing genrule"
    r"|Symlink\w*|SolibSymlink) \S+(?: \[for tool\])?(?:; Downloading \S+(?:, [\d.]+ [KMG]?i?B(?: / [\d.]+ [KMG]?i?B)?)?)?"
    r"(?:; \d+s(?: [a-z]+(?:-[a-z]+)*(?:, [a-z]+(?:-[a-z]+)*)*)?)?(?: \.\.\. \(\d+ actions?(?:, \d+)? running\))?)")
PREFIX=re.compile(
    rf"[ \t]*|{PROGRESS.pattern}|Computing main repo mapping: (?:Fetching .*)?|Loading: (?:\d+ packages? loaded)?"
    r"| {4}(?:currently loading: |Fetching ).*|Analyzing: target //:record_test \(\d+ packages? loaded(?:, [\d,]+ targets? configured)?\)"
    r"|Starting local Bazel server \([\d.]+\) and connecting to it\.\.\."
    r"|INFO: (?:|Invocation ID: [\da-f-]{36}|Analyzed target //:record_test \(\d+ packages? loaded, [\d,]+ targets? configured\)\."
    r"|From (?:Checking the [\w-]+ of|Running the [\w-]+ step of) \S+:)")


def terminal(lines):
    found=False
    canonical=[]
    blank=empty_info=progress=0
    for line in lines:
        if line=="":
            blank+=1
            require(blank<=8,"excess native terminal blanks")
            continue
        if line=="INFO: ":
            empty_info+=1
            require(found and empty_info<=4,"misplaced native empty INFO")
            continue
        finished=FINISHED.fullmatch(line)
        if finished:
            progress+=1
            require(found and canonical==[FOUND] and progress==1
                    and finished[1]==finished[2] and
                    re.fullmatch(r"(?:[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)",finished[1]),
                    "invalid completed native progress")
            continue
        if line==FOUND:
            require(not found,"duplicate native Found")
            found=True
        canonical.append(line)
    require(len(canonical)>=8 and canonical[:3]==[FOUND,TARGET,TARGET_PATH] and ELAPSED.fullmatch(canonical[3]),
            "missing exact native result terminal")
    rest=canonical[4:]
    def built(rows):
        return len(rows)==2 and PROCESSES.fullmatch(rows[0]) and BUILT.fullmatch(rows[1])
    def told(rows):
        return len(rows) in (2,3) and PASSED.fullmatch(rows[0]) and rows[1]==EXECUTED and (
            len(rows)==2 or rows[2]==SIZE_WARNING)
    require((built(rest[:2]) and told(rest[2:])) or (told(rest[:-2]) and built(rest[-2:])),
            "wrong exact uncached native terminal")


def native_roster(raw):
    require(0<len(raw)<=BODY_MAX, "wrong bounded native log")
    text=raw.decode("utf-8")
    require(text.endswith("\n") and not BAD_BYTES.search(text),"invalid native log separators")
    lines=text.split("\n")[:-1]
    require(lines.count(START)==lines.count(END)==lines.count(TESTING)==1,"missing or duplicate actual native envelope")
    a,b=lines.index(START),lines.index(END)
    require(a>0 and lines[a-1]==TESTING and b>a,"wrong actual native testing boundary")
    for line in lines[:a-1]:
        require(PREFIX.fullmatch(line) and not BROKEN.search(line)
                and not (("Testing //:record_test" in line or "1 / 1 test" in line)
                         and ("cache hit" in line or "cached" in line)),
                "unexpected native prefix, cached result or failure")
    terminal(lines[b+1:])
    body=lines[a+1:b]
    require(len(body)==len(NATIVE_NAMES)+1 and body[-1]==f"{len(NATIVE_NAMES)} passed, 0 failed",
            "wrong exact native summary")
    actual=[]
    for line in body[:-1]:
        match=re.fullmatch(r"ok {6}([A-Za-z0-9_:]+)",line)
        require(match,"malformed native result line")
        actual.append(match[1])
    require(len(set(actual))==len(actual) and set(actual)==NATIVE_NAMES,
            "wrong exact actual record-codec test roster")
    return actual, ("\n".join(body)+"\n").encode()


def native_list(raw, expected):
    require(0<len(raw)<=1024*1024,"wrong bounded native test-list")
    text=raw.decode("utf-8")
    require(text.endswith("\n") and not BAD_BYTES.search(text),"invalid native list separators")
    names, identifiers=[],set()
    for line in text.split("\n")[:-1]:
        match=re.fullmatch(r"[ \t]*([0-9a-fA-F]+)[ \t]+([A-Za-z0-9_:]+)[ \t]*",line)
        require(match and match[1] not in identifiers and match[2] not in names,
                "malformed or duplicate native test-list entry")
        identifiers.add(match[1])
        names.append(match[2])
    require(names==expected and set(names)==NATIVE_NAMES,"native list detached from actual ordered roster")


def read_leaf(path, maximum, empty=False):
    require(path.is_file() and not path.is_symlink() and (empty or path.stat().st_size>0)
            and path.stat().st_size<=maximum,"missing exact bounded materialized native leaf")
    return path.read_bytes()


def publication_bytes(verdict,published,io):
    require(verdict==published and (io or bool(verdict)), "actual native verdict/publication bytes differ")


def testlog_binding(test_log,body):
    require(test_log==TESTLOG_PREFIX+body,"configured fresh test log detached from exact native envelope")


def materialize(work, graph, raw):
    names, body=native_roster(raw)
    root=work/graph["configured_directory"]
    require(root.is_dir() and (work/"bazel-bin").resolve(strict=True)==root.resolve(strict=True),
            "native alias detached from exact configured output root")
    records={}
    def file(name, limit=BODY_MAX, empty=False):
        actual=read_leaf(root/name,limit,empty)
        alias=read_leaf(work/"bazel-bin"/name,limit,empty)
        require((work/"bazel-bin"/name).resolve(strict=True)==(root/name).resolve(strict=True)
                and actual==alias,"detached native configured leaf alias")
        records[name]={"bytes":len(actual),"sha256":sha(actual)}
        return actual
    listing=file(LIST,1024*1024)
    native_list(listing,names)
    require(file(LAUNCHER,1024)==WRAPPER.encode() and os.access(root/LAUNCHER,os.X_OK),
            "actual native launcher differs from exact configured writer")
    for target in NATIVE:
        io=target==NATIVE[1]
        verdict=file(target+".verdict",empty=io)
        published=file(target,empty=io)
        publication_bytes(verdict,published,io)
        require(os.access(root/target,os.X_OK),"missing actual native executable mode")
        ledger=root/(target+".verdict.axioms")
        require(not ledger.is_symlink() and (not ledger.exists() or (ledger.is_file() and not ledger.stat().st_size)),
                "unexpected native axiom ledger")
    runfiles=root/(LAUNCHER+".runfiles")
    require(runfiles.is_dir(),"missing materialized native runfiles")
    for name in (LAUNCHER,LIST,*NATIVE):
        require((runfiles/"_main"/name).resolve(strict=True)==(root/name).resolve(strict=True),
                "materialized native runfile detached")
    pin=Path(os.environ["RATTLE_WORKSPACE"])
    runner=read_leaf(pin/"bazel/run_tests.sh",64*1024)
    rules=read_leaf(pin/"bazel/rules.bzl",128*1024)
    require(sha(runner)==RUNNER_SHA and sha(rules)==RULES_SHA and
            (runfiles/"rattle+"/"bazel/run_tests.sh").resolve(strict=True)==(pin/"bazel/run_tests.sh").resolve(strict=True),
            "wrong exact pinned native runner/runfile source")
    log=work/graph["test_log"]
    log_alias=work/"bazel-testlogs/record_test/test.log"
    test_log=read_leaf(log,BODY_MAX)
    require(log_alias.resolve(strict=True)==log.resolve(strict=True) and read_leaf(log_alias,BODY_MAX)==test_log,
            "detached configured test log alias")
    testlog_binding(test_log,body)
    records["configured_test_log"]={"bytes":len(test_log),"sha256":sha(test_log)}
    records["pinned_runner"]={"bytes":len(runner),"sha256":sha(runner)}
    records["pinned_rules"]={"bytes":len(rules),"sha256":sha(rules)}
    return {"native_names":names,"native_stdout_sha256":sha(raw),"native_stdout_bytes":len(raw),
            "native_body_sha256":sha(body),"materialized":records}


def refuses(check, candidate):
    try:
        check(candidate)
    except AssertionError:
        return
    raise AssertionError("corrupt native evidence control accepted")


def log_controls(raw, ordered, listing):
    # Corrupt the actual hosted result and exact roster, not a stand-in.
    text=raw.decode()
    rows=[f"ok      {n}" for n in ordered]
    first=rows[0]
    footer=f"{len(ordered)} passed, 0 failed"
    terminal_build=next(x for x in text.splitlines() if BUILT.fullmatch(x))
    terminal_pass=next(x for x in text.splitlines() if PASSED.fullmatch(x))
    cases=(
        text.replace(first+"\n","",1), text.replace(rows[1],first,1),
        text.replace(rows[1],"ok      unrelated::test",1),
        text.replace(footer,"20 passed, 0 failed",1),text.replace(footer,"21 passed, 1 failed",1),
        text.replace(TESTING+"\n","",1),text.replace(START+"\n","",1),
        text+text, text+first+"\n",text.replace(first,"FAILED  "+ordered[0],1),
        text.replace(first,first+" extra",1),text.replace(terminal_build+"\n","",1),
        text.replace(terminal_pass+"\n","",1),text.replace(EXECUTED+"\n","",1),
        text.replace(terminal_pass,terminal_pass+" (cached)",1),
        text.replace(EXECUTED,"Executed 0 out of 1 test: 1 test passes.",1),
        text.replace(START,"ERROR: extra failure\n"+START,1),
        text+"FATAL: extra failure\n", text.replace(END,END+"\nINFO: unrelated",1),
        text[:text.index(END)+len(END)+1],text.replace(first,first+"\x0b",1),
        text.replace(first,first+"\r",1),text.replace(START,START+"\n"+START,1),
    )
    for sample in cases:
        refuses(native_roster,sample.encode())
    listrows=listing.decode().splitlines()
    for sample in (listrows[1:],listrows[:-1]+[listrows[0]],
                   listrows[1:]+[listrows[0]],listrows[:-1]+[listrows[-1]+" ignored"],
                   listrows[:-1]+["1 unrelated::test"]):
        refuses(lambda candidate:native_list(candidate,ordered),("\n".join(sample)+"\n").encode())
    return len(cases)+5


def material_controls(work,graph,raw):
    _,body=native_roster(raw)
    root=work/graph["configured_directory"]
    count=0
    for target in NATIVE:
        verdict=read_leaf(root/(target+".verdict"),BODY_MAX,empty=target==NATIVE[1])
        publication=read_leaf(root/target,BODY_MAX,empty=target==NATIVE[1])
        io=target==NATIVE[1]
        publication_bytes(verdict,publication,io)
        refuses(lambda candidate:publication_bytes(verdict,candidate,io),publication+b"\0")
        refuses(lambda candidate:publication_bytes(candidate,publication,io),verdict+b"\0")
        count+=2
    test_log=read_leaf(work/graph["test_log"],BODY_MAX)
    refuses(lambda candidate:testlog_binding(candidate,body),test_log+b"\n")
    refuses(lambda candidate:testlog_binding(test_log,candidate),body+b"\n")
    return count+2


def graph_controls(value, report):
    # Finite mutations of the actual checked graph. Restore each exact
    # row before the next check and never upload the raw graph.
    graph=NativeGraph(value)
    count=0
    def changed(row, key, new):
        nonlocal count
        had=key in row
        old=row.get(key)
        try:
            row[key]=new
            refuses(lambda candidate:NativeGraph(candidate,diagnose_config=False).check(),value)
            count+=1
        finally:
            if had:
                row[key]=old
            else:
                del row[key]
    def maker(path):
        return graph.makers[graph.id(path)][0]
    def without_input(action,path):
        n=graph.id(path)
        # Add a new exact dep-set without the required input rather than
        # mutating a potentially shared depset used by unrelated actions.
        selected=max(graph.sets)+1
        row={"id":selected,"directArtifactIds":sorted(graph.inputs(action)-{n})}
        value["depSetOfFiles"].append(row)
        try:
            changed(action,"inputDepSetIds",[selected])
        finally:
            value["depSetOfFiles"].pop()
    listing=graph.d(LIST)
    a=maker(listing)
    for source in SOURCES:
        without_input(a,source)
    changed(a,"mnemonic","RattleBodies")
    changed(a,"outputIds",[])
    app=maker(graph.d(PROOF_INPUTS[1]))
    without_input(app,"src/status_query_tests.rt")
    without_input(app,"src/tests.rt")
    for target in NATIVE:
        verdict,published=graph.d(target+".verdict"),graph.d(target)
        a=maker(verdict)
        without_input(a,graph.d(PROOF_INPUTS[0]))
        without_input(a,graph.d(PROOF_INPUTS[1]))
        without_input(a,graph.d(target+".theorem"))
        without_input(a,graph.d(target+".rtb"))
        a=maker(published)
        without_input(a,verdict)
        changed(a,"mnemonic","FileWrite")
    a=maker(graph.d(LAUNCHER))
    changed(a,"fileContents",WRAPPER.replace(LIST,"detached-list"))
    changed(a,"isExecutable",False)
    a=maker(graph.d(LAUNCHER+".runfiles"))
    for required in (graph.d(LAUNCHER),RUNNER,graph.d(LIST),*(graph.d(t) for t in NATIVE)):
        without_input(a,required)
    a=maker(report["test_log"])
    without_input(a,graph.d(LAUNCHER+".runfiles"))
    changed(a,"arguments",["external/bazel_tools/tools/test/test-setup.sh","./wrong.sh"])
    # The untrimmed native profile requires one exact configuration ID,
    # even if a different graph ID has the same apparent metadata.
    expected_cfg=numeric(maker(listing)["configurationId"])
    new_cfg=max(graph.configs)+1
    value["configuration"].append(dict(graph.configs[expected_cfg],id=new_cfg))
    try:
        for path in (graph.d(NATIVE[0]+".verdict"),graph.d(LAUNCHER),report["test_log"]):
            changed(maker(path),"configurationId",new_cfg)
    finally:
        value["configuration"].pop()
    # The original graph must remain equivalent after all in-place controls.
    require(NativeGraph(value).check()=={k:v for k,v in report.items() if k!="raw_graph_sha256"},
            "native checker control failed to restore original evidence")
    return count


def main():
    if len(sys.argv)!=5 or sys.argv[1] not in ("initial","equivalent","restored"):
        raise SystemExit("usage: check-native-query-evidence.py STAGE GRAPH LOG REPORT")
    stage,graph_file,log_file,report_file=sys.argv[1],*(Path(x) for x in sys.argv[2:])
    value,graph=checked_graph(graph_file)
    raw=read_leaf(log_file,BODY_MAX)
    material=materialize(Path.cwd(),graph,raw)
    # Initial positive exercises all graph and log controls in CI; the
    # equivalent and restored must independently pass the same validator.
    graph_count=graph_controls(value,graph) if stage=="initial" else 0
    listing=read_leaf(Path.cwd()/graph["configured_directory"]/LIST,1024*1024)
    log_count=log_controls(raw,material["native_names"],listing) if stage=="initial" else 0
    bytes_count=material_controls(Path.cwd(),graph,raw) if stage=="initial" else 0
    if stage=="initial":
        require((graph_count,log_count,bytes_count)==(34,28,6),"wrong exact native evidence control inventory")
    head,base=os.environ["RECORD_PROOF_HEAD"],os.environ.get("RECORD_PROOF_BASE","")
    run,attempt=os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_RUN_ATTEMPT"]
    require(re.fullmatch(r"[0-9a-f]{40}",head) and (not base or re.fullmatch(r"[0-9a-f]{40}",base))
            and re.fullmatch(r"[1-9][0-9]*",run) and re.fullmatch(r"[1-9][0-9]*",attempt)
            and os.environ["RECORD_NATIVE_CONFIG_PROFILE"]==CONFIG_PROFILE
            and os.environ["RATTLE_COMMIT"]==RATTLE and Path(".bazelversion").read_text().strip()=="9.3.1"
            # Both fang and fang_uuid must use the same reviewed revision.
            and Path("MODULE.bazel").read_text().count('    commit = "'+FANG+'",')==2,
            "wrong exact native CI provenance")
    source={p:sha(read_leaf(Path(p),1024*1024)) for p in (*SOURCES,"proofs/Lib.antt","BUILD.bazel","MODULE.bazel",".bazelversion")}
    expected=os.environ.get("RECORD_NATIVE_POLICY_SHA256","")
    if stage!="initial":
        require(re.fullmatch(r"[0-9a-f]{64}",expected) and source["src/status_query_policy.rt"]==expected,
                "wrong exact equivalent/restored policy bytes")
    report={"head_sha":head,"base_sha":base or None,"run_id":run,"run_attempt":attempt,"stage":stage,
            "rattle_commit":RATTLE,"fang_commit":FANG,"bazel_version":"9.3.1","source_hashes":source,
            "graph_controls_refused":graph_count,"log_controls_refused":log_count,"material_controls_refused":bytes_count,
            "graph":graph,**material}
    require(report_file.parent.is_dir() and not report_file.is_symlink() and not report_file.exists(),
            "unsafe or duplicate native evidence receipt")
    report_file.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(f"{stage}: exact {len(NATIVE_NAMES)} executed native names, configured list/launcher/runfiles/test log, both no-fallback publications; {graph_count} graph, {log_count} log/list and {bytes_count} byte-binding controls",flush=True)


if __name__=="__main__":
    try:
        main()
    except AssertionError as error:
        # All require() messages above are fixed checker categories, never
        # interpolated from graph data, raw action paths, log or argv.
        reason=str(error)
        if not re.fullmatch(r"[A-Za-z0-9 _-]{1,100}",reason):
            reason="unavailable"
        raise SystemExit("exact native record evidence refused: "+reason) from None
    except (OSError,UnicodeError,ValueError,TypeError,KeyError,IndexError,RecursionError):
        raise SystemExit("exact native evidence malformed or unavailable") from None
