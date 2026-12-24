"""Hosted-only verifier for the disposable legacy-auth conditional proof chain.

Check producer IDs, input dep sets and the exact expanded command paths. Do
not publish the generic action environment, complete argv, params or raw graph.
"""
import copy
import hashlib
import json
from pathlib import Path
import re
import sys

FOREIGN = sorted([
    "fang_tls_open", "fang_tls_read", "fang_tls_write", "fang_tls_close",
    "fang_crypto_sha256", "fang_crypto_hmac_sha256", "fang_crypto_pbkdf2_sha256",
    "fang_crypto_random_fill", "fang_crypto_cleanse", "fang_crypto_constant_time_eq",
])


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def indexed(items):
    result = {int(item["id"]): item for item in items}
    require(len(result) == len(items), "duplicate graph identifier")
    return result


class Graph:
    def __init__(self, value):
        self.actions = value["actions"]
        self.targets = indexed(value["targets"])
        self.fragments = indexed(value["pathFragments"])
        self.artifacts = indexed(value["artifacts"])
        self.sets = indexed(value["depSetOfFiles"])
        self.path_cache = {}
        self.set_cache = {}

    def path(self, identifier):
        identifier = int(identifier)
        if identifier in self.path_cache:
            return self.path_cache[identifier]
        parts, seen = [], set()
        fragment = int(self.artifacts[identifier]["pathFragmentId"])
        while fragment:
            require(fragment not in seen, "cyclic artifact path")
            seen.add(fragment)
            item = self.fragments[fragment]
            part = item["label"]
            require(part not in ("", ".", "..") and "/" not in part,
                    "invalid artifact path fragment")
            parts.append(part)
            fragment = int(item.get("parentId", 0))
        result = "/".join(reversed(parts))
        self.path_cache[identifier] = result
        return result

    def dep_set(self, identifier, visiting):
        identifier = int(identifier)
        require(identifier not in visiting, "cyclic input dep set")
        if identifier in self.set_cache:
            return self.set_cache[identifier]
        item = self.sets[identifier]
        files = {int(x) for x in item.get("directArtifactIds", [])}
        for child in item.get("transitiveDepSetIds", []):
            files |= self.dep_set(child, visiting | {identifier})
        self.set_cache[identifier] = files
        return files

    def inputs(self, action):
        files = set()
        for identifier in action.get("inputDepSetIds", []):
            files |= self.dep_set(identifier, set())
        return files

    def owner(self, action):
        return self.targets[int(action["targetId"])]["label"]

    def producer(self, filename, owner_pattern, mnemonic=None):
        hits = [(action, int(identifier))
                for action in self.actions for identifier in action.get("outputIds", [])
                if Path(self.path(identifier)).name == filename]
        require(len(hits) == 1, "missing or repeated output producer: " + filename)
        action, identifier = hits[0]
        require(re.fullmatch(owner_pattern, self.owner(action)) is not None
                and (mnemonic is None or action["mnemonic"] == mnemonic),
                "unexpected producer for " + filename)
        return action, identifier

    def command(self, action):
        params = {item["execPath"]: item["arguments"] for item in action.get("paramFiles", [])}
        require(len(params) == len(action.get("paramFiles", [])), "duplicate argument file")

        def expand(args, active):
            for arg in args:
                if arg.startswith("@"):
                    name = arg[1:]
                    require(name in params and name not in active, "unresolved or cyclic parameter file")
                    yield from expand(params[name], active | {name})
                else:
                    yield arg
        return list(expand(action["arguments"], set()))

    def input_for_argument(self, action, args, producer_id):
        # The exact producing artifact (not just some file sharing its
        # basename) must be a declared direct/transitive action input.
        path = self.path(producer_id)
        require(producer_id in self.inputs(action) and args.count(path) == 1,
                "detached or repeated argument/input: " + path)
        return path

    def flag_input(self, action, args, flag, producer_id):
        expected = self.input_for_argument(action, args, producer_id)
        require(flag_value(args, flag) == expected, "wrong flag producer: " + flag)
        return expected

    def source_input(self, action, pattern):
        hits = [self.path(identifier) for identifier in self.inputs(action)
                if re.fullmatch(pattern, self.path(identifier))]
        require(len(hits) == 1, "missing exact source input: " + pattern)
        return hits[0]

    def describe(self, action, identifier):
        return {"owner": self.owner(action), "mnemonic": action["mnemonic"],
                "output": self.path(identifier), "artifact_id": identifier,
                "target_id": int(action["targetId"]), "action_key": action.get("actionKey")}


def flag_value(args, name):
    require(args.count(name) == 1 and not any(arg.startswith(name + "=") for arg in args),
            "missing or repeated flag: " + name)
    index = args.index(name) + 1
    require(index < len(args) and not args[index].startswith("--"), "missing value: " + name)
    return args[index]


def forbidden(args, flags):
    return any(arg == flag or arg.startswith(flag + "=") for arg in args for flag in flags)


REPO = r"@{1,2}rattle(?:[+~][^/]*)?"
PG_REPO = r"@{1,2}fang_postgres(?:[+~][^/]*)?"


def checked_command(graph, action, output_id, step, checked, hashes, conditional=False):
    args = graph.command(action)
    require(len(args) >= 3 and Path(args[0]).name == "rattle" and args[1] == step,
            "wrong exact compiler action")
    require(len([i for i in graph.inputs(action) if graph.path(i) == args[0]]) == 1,
            "compiler not an actual action input")
    require(flag_value(args, "--output") == graph.path(output_id)
            and not forbidden(args, ["--fallback", "--unproved-module", "--sliced"]),
            "unlinked output or disabled proof")
    require(not any(arg.startswith("--no-fallback=") for arg in args), "ambiguous fallback option")
    if step == "verdict":
        require(args.count("--no-fallback") == 1, "verdict not explicitly no-fallback")
    if conditional:
        # The pinned axiom_words emits one --axiom/name pair per configured
        # scope. Both existing modules are required, once each, and no other
        # or alternate equal-sign spelling is accepted.
        positions = [i for i, arg in enumerate(args) if arg == "--axiom"]
        require(len(positions) == 2 and not any(arg.startswith("--axiom=") for arg in args)
                and all(i + 1 < len(args) for i in positions)
                and sorted(args[i + 1] for i in positions) ==
                    ["fang_password::ffi::*", "fang_tls_openssl::ffi::*"],
                "unexpected foreign scope")
    else:
        require(not forbidden(args, ["--axiom"]), "unexpected axiom")
    flags = {
        "--output": graph.path(output_id),
        "--checked-logic": graph.flag_input(action, args, "--checked-logic", checked),
        "--logic-hashes": graph.flag_input(action, args, "--logic-hashes", hashes),
    }
    return args, flags


def verify(value, ledger):
    graph = Graph(value)
    linux, linux_id = graph.producer("checked_linux_logic",
        REPO + r"//bazel:checked_linux_logic", "RattleLogic")
    linux_hash, linux_hash_id = graph.producer("linux_logic.hashes",
        REPO + r"//bazel:linux_logic")
    core, core_id = graph.producer("checked_logic", REPO + r"//bazel:checked_logic", "RattleLogic")
    core_hash, core_hash_id = graph.producer("logic.hashes", REPO + r"//bazel:logic")
    require(linux_hash_id in graph.inputs(linux) and core_id in graph.inputs(linux)
            and core_hash_id in graph.inputs(core) and core_hash_id in graph.inputs(linux_hash),
            "detached checked logic or hash producer")
    records = {name: graph.describe(action, identifier) for name, action, identifier in [
        ("linux_logic", linux, linux_id), ("linux_hash", linux_hash, linux_hash_id),
        ("core_logic", core, core_id), ("core_hash", core_hash, core_hash_id)]}
    associations = {}
    needed = ["fang_postgres", "fang_postgres_secure", "fang_password", "fang_api_auth",
              "fang_tls_openssl", "fang_crypto", "legacy_auth_fixture.crate"]
    typings = {}
    for name in needed:
        owner = (r"//:legacy_auth_fixture\.crate" if name.endswith(".crate") else
                 r"@{1,2}" + name + r"(?:[+~][^/]*)?//:" + name)
        theorem, tid = graph.producer(name + ".theorem", owner, "RattleTheorem")
        typing, yid = graph.producer(name + ".typing", owner, "RattleTyping")
        ta, tf = checked_command(graph, theorem, tid, "theorem", core_id, core_hash_id)
        ya, yf = checked_command(graph, typing, yid, "typing", core_id, core_hash_id)
        records[name + ".theorem"] = graph.describe(theorem, tid)
        records[name + ".typing"] = graph.describe(typing, yid)
        associations[name + ".theorem"] = tf
        associations[name + ".typing"] = yf
        associations[name + ".exact_theorem_input"] = graph.input_for_argument(typing, ya, tid)
        typings[name] = yid
        if name.endswith(".crate"):
            root = graph.source_input(theorem, r"src/main\.rt")
            proof = graph.source_input(theorem, r"proofs/Lib\.antt")
            associations["actual_source"] = graph.source_input(theorem, r"src/policy\.rt")
            require(flag_value(ta, "--untracked") == root and "Lib.antt=" + proof in ta,
                    "detached own root or actual proof source")
    verdict, vid = graph.producer("legacy_auth_fixture.verdict",
        r"//:legacy_auth_fixture", "RattleVerdict")
    args, flags = checked_command(graph, verdict, vid, "verdict", linux_id, linux_hash_id, True)
    records["verdict"] = graph.describe(verdict, vid)
    associations["verdict"] = flags
    for name, yid in typings.items():
        associations["verdict." + name] = graph.input_for_argument(verdict, args, yid)
    image = flag_value(args, "--image")
    candidates = [(a, int(i)) for a in graph.actions for i in a.get("outputIds", [])
                  if graph.path(i) == image]
    require(len(candidates) == 1, "conditional image not uniquely produced")
    ia, iid = candidates[0]
    require(graph.owner(ia) == "//:legacy_auth_fixture_image" and ia["mnemonic"] == "Rustc",
            "wrong exact conditional image producer")
    associations["conditional_image"] = graph.flag_input(verdict, args, "--image", iid)
    records["conditional_image"] = graph.describe(ia, iid)
    outputs = [graph.path(i) for i in verdict["outputIds"]]
    require(not ledger.is_symlink() and ledger.is_file() and ledger.name == "legacy_auth_fixture.verdict.axioms"
            and [p for p in outputs if p.endswith(".verdict.axioms")] == [graph.path(vid) + ".axioms"],
            "missing or wrong conditional ledger")
    foreign = sorted(line for line in ledger.read_text(encoding="utf-8").splitlines() if line.startswith("axiom "))
    require(foreign == sorted([f"axiom fang_tls_openssl::ffi::{n}, of the symbol `{n}`" for n in FOREIGN]
                + ["axiom fang_password::ffi::fang_password_argon2id_atuin, of the symbol `fang_password_argon2id_atuin`"]),
            "wrong exact eleven approved imported foreign contracts")
    require(len(graph.actions) == len(records), "unexpected extra selected action producer")
    return {"producers": records, "associations": associations, "foreign_ledger_entries": foreign,
            "approved_ffi_scopes": ["fang_password::ffi::*", "fang_tls_openssl::ffi::*"],
            "declared_outputs": outputs, "explicit_no_fallback": True,
            "expanded_argument_count": len(args),
            "expanded_arguments_sha256": hashlib.sha256(json.dumps(args, separators=(",", ":")).encode()).hexdigest()}


def controls(value, ledger):
    graph = Graph(value)
    index = next(i for i, a in enumerate(graph.actions) if graph.owner(a) == "//:legacy_auth_fixture"
                 and a["mnemonic"] == "RattleVerdict")
    cases = []
    for option in ("--fallback=always", "--unproved-module", "--sliced", "--no-fallback=false", "--axiom"):
        bad = copy.deepcopy(value)
        bad["actions"][index]["arguments"].extend([option, "decoy"] if option in ("--unproved-module", "--axiom") else [option])
        cases.append(("insert-" + option, bad))
    # Materialize only a copy of the exact already-expanded verdict argv.
    # This ensures the mutated scope itself, not a missing parameter file,
    # causes rejection. All unrelated inputs and arguments remain unchanged.
    original = graph.command(graph.actions[index])
    for scope in ("fang_password::ffi::*", "fang_tls_openssl::ffi::*"):
        position = next(i for i, arg in enumerate(original) if arg == "--axiom"
                        and original[i + 1] == scope)
        for label, replacement in (
            ("missing", []),
            ("duplicate", ["--axiom", scope, "--axiom", scope]),
            ("equals", ["--axiom=" + scope]),
            ("wrong", ["--axiom", "decoy::ffi::*"]),
            ("missing-value", ["--axiom"]),
        ):
            bad = copy.deepcopy(value)
            action = bad["actions"][index]
            action["arguments"] = original[:position] + replacement + original[position + 2:]
            action.pop("paramFiles", None)
            cases.append((label + "-" + scope, bad))
    for filename in ("legacy_auth_fixture.crate.typing", "fang_password.typing", "checked_linux_logic"):
        bad = copy.deepcopy(value)
        producer = next(i for i, a in enumerate(graph.actions)
            if any(Path(graph.path(artifact)).name == filename for artifact in a.get("outputIds", [])))
        del bad["actions"][producer]
        cases.append(("missing-" + filename, bad))
    bad = copy.deepcopy(value)
    bad["actions"][index]["inputDepSetIds"] = []
    cases.append(("detached-verdict-inputs", bad))
    passed = []
    for name, changed in cases:
        try:
            verify(changed, ledger)
        except AssertionError:
            passed.append(name)
        else:
            raise AssertionError("checker accepted " + name)
    return passed


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: check-verdict.py GRAPH.json LEDGER EVIDENCE.json")
    raw = Path(sys.argv[1]).read_bytes()
    ledger = Path(sys.argv[2])
    value = json.loads(raw)
    result = verify(value, ledger)
    result["rejected_evidence_mutations"] = controls(value, ledger)
    result["raw_aquery_sha256"] = hashlib.sha256(raw).hexdigest()
    result["ledger_sha256"] = hashlib.sha256(ledger.read_bytes()).hexdigest()
    Path(sys.argv[3]).write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print("Exact conditional proof chain, actual provider/image input, and eleven imported contracts verified")


if __name__ == "__main__":
    main()
