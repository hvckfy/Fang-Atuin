# Adapted from Fang's Apache-2.0 exact action graph verifier; see
# packages/atuin-native-migrations/LICENSE-FANG-FIXTURE.
"""Hosted-only exact root scoped record repository proof and native fixture graph."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re

def indexed(items):
    result = {}
    for item in items:
        identifier = int(item["id"])
        if identifier in result:
            raise AssertionError("duplicate graph identifier")
        result[identifier] = item
    return result


def expand_args(action):
    params = {}
    for item in action.get("paramFiles", []):
        name = item["execPath"]
        if name in params:
            raise AssertionError("duplicate action parameter file")
        params[name] = item["arguments"]

    def expand(arguments, active):
        for arg in arguments:
            if arg.startswith("@"):
                name = arg[1:]
                if name not in params or name in active:
                    raise AssertionError("unresolved or cyclic action parameter file")
                yield from expand(params[name], active | {name})
            else:
                yield arg
    return list(expand(action["arguments"], set()))


# All claims use the same configured root, not merely a basename in an
# arbitrary dependency. The plain harness consumes the linked test theorem;
# the real backend fixture consumes shared typing and its own theorem.
CLAIMS = {
    "atuin_postgres_records.theorem": ("//:atuin_postgres_records", "RattleTheorem", "theorem", "atuin_postgres_records", False),
    "atuin_postgres_records.tests.theorem": ("//:atuin_postgres_records.tests", "RattleTheorem", "theorem", "atuin_postgres_records", True),
    "atuin_postgres_records.tests.linked-theorem": ("//:atuin_postgres_records.tests", "RattleTheorem", "theorem", "atuin_postgres_records", True),
    "atuin_postgres_records.typing": ("//:atuin_postgres_records", "RattleTyping", "typing", "atuin_postgres_records", False),
    "read_test_harness.theorem": ("//:read_test_harness", "RattleTheorem",
                                     "theorem", "read_test_harness", False),
    "read_test_harness.verdict": ("//:read_test_harness", "RattleVerdict",
                                     "verdict", "read_test_harness", False),
    "atuin_postgres_records.tests.contracts": ("//:atuin_postgres_records.tests", "RattleContracts", "contracts", "atuin_postgres_records", True),
    "read_fixture.theorem": ("//:read_fixture", "RattleTheorem", "theorem", "read_fixture", False),
    "read_fixture.verdict": ("//:read_fixture", "RattleVerdict", "verdict", "read_fixture", False),
    "atuin_postgres_records.contracts": ("//:atuin_postgres_records", "RattleContracts", "contracts", "atuin_postgres_records", False),
}


# Pinned direct source interfaces from actual record reader BUILD targets,
# _defaults and _harness. Typing consumes every transitive contract but
# no direct source interface. All selected proof roles have const_eval=False.
def interface_specs(directory, repo, crate, step):
    if step not in ("contracts", "theorem"):
        return []
    def standard(name):
        return (str(directory / "external" / repo / "library" / name / (name + ".rti")),
                "@@" + repo + "//library/" + name + ":" + name)
    def package(name):
        return (str(directory / "external" / (name + "+") / (name + ".rti")),
                "@@" + name + "+//:" + name)
    core, std = standard("core"), standard("std")
    pg = package("fang_postgres")
    codec = package("atuin_record_codec")
    if crate == "atuin_postgres_records":
        return [core, pg, codec, std]
    if crate == "read_fixture":
        return [core, (str(directory / "atuin_postgres_records.rti"), "//:atuin_postgres_records"), pg, codec, std]
    if crate == "read_test_harness":
        return [core, (str(directory / "atuin_postgres_records.tests.rti"), "//:atuin_postgres_records.tests"), std]
    raise AssertionError("unexpected source interface crate")


# proofs.bzl contracts_below reads direct nonstandard dependencies and
# the whole standard closure, while shared typing reads all_contracts.
# The pinned Fang PG and UUID libraries use only std, Fang core uses std,
# and the record codec directly uses Fang core, UUID and std.
STANDARD = ("core", "access", "alloc", "global", "heap", "os", "std")
DIRECT_PACKAGES = ("fang_postgres", "atuin_record_codec")
TRANSITIVE_PACKAGES = DIRECT_PACKAGES + ("fang", "fang_uuid")
REPOSITORY_SOURCES = ("src/lib.rt", "src/policy.rt", "src/snapshot.rt", "src/page.rt",
                      "src/rows.rt", "src/write.rt", "src/reset.rt", "src/scoped.rt")
TEST_SOURCES = ("src/tests.rt", "src/write_tests.rt")


def external_contract_specs(directory, repo, crate, step):
    if step not in ("contracts", "theorem", "typing"):
        return {}
    result = {
        str(directory / "external" / repo / "library" / name / (name + ".contracts")):
            "@@" + repo + "//library/" + name + ":" + name
        for name in STANDARD
    }
    names = (TRANSITIVE_PACKAGES if step == "typing" else
             DIRECT_PACKAGES if crate in ("atuin_postgres_records", "read_fixture") else ())
    for name in names:
        result[str(directory / "external" / (name + "+") / (name + ".contracts"))] = "@@" + name + "+//:" + name
    return result


# Exact pinned Rattle checked_logic library map from //bazel:BUILD.bazel,
# with source roots checked by logic.bzl. Only RattleCallTable is an
# alias into a repository generated by Rattle's own use_repo_rule.
LOGIC_ROOTS = (
    ("std", "antt/lib/src"),
    ("native", "antt/lib/native/src"),
    ("collections", "antt/port/collections/src"),
    ("seplogic", "antt/port/seplogic/src"),
    ("RattleIntegers", "logic/semantics/integers/src"),
    ("RattleTrees", "logic/semantics/trees/src"),
    ("RattleIeee", "logic/semantics/ieee/src"),
    ("RattleLanguage", "logic/semantics/language/src"),
    ("RattleTypeCheck", "logic/guarantees/typecheck/src"),
    ("RattleMemory", "logic/semantics/memory/src"),
    ("RattleDenotation", "logic/semantics/denotation/src"),
    ("RattleMachine", "logic/semantics/machine/src"),
    ("RattleGuarantees", "logic/guarantees/src"),
    ("RattleLinuxInputs", "logic/linux/inputs/src"),
    ("RattleAssembly", "logic/assembly/src"),
    ("RattleRoutines", "logic/routines/src"),
    ("RattleCallTable", None),
    ("RattleLinux", "logic/linux/calls/src"),
    ("RattleAssertions", "logic/assertions/src"),
    ("RattleTriples", "logic/triples/src"),
    ("RattleOwnership", "logic/ownership/src"),
    ("RattleSpecs", "logic/specs/src"),
    ("RattleLinuxSignatures", "logic/linux/signatures/src"),
    ("RattleDescriptions", "logic/descriptions/src"),
    ("RattleGenerated", "logic/generated/src"),
    ("RattleSep", "logic/sep/src"),
    ("RattleTypes", "logic/types/src"),
    ("RattleContracts", "logic/contracts/src"),
    ("RattleStatements", "logic/statements/src"),
    ("RattleCoroutines", "logic/coroutines/src"),
    ("RattleTyping", "logic/typing/src"),
    ("RattleFutures", "logic/futures/src"),
    ("RattleGlue", "logic/glue/src"),
    ("reals", "antt/lib/reals/src"),
    ("RattleFloats", "logic/floats/src"),
    ("RattleForeign", "logic/foreign/src"),
    ("RattleSwapping", "logic/swapping/src"),
    ("text", "antt/lib/native-text/src"),
    ("RattleChecker", "logic/checker/src"),
    ("RattleLinuxDescriptors", "logic/linux/descriptors/src"),
    ("RattleReordering", "logic/reordering/src"),
    ("RattleLinuxHost", "logic/linux/host/src"),
)


def logic_root_specs(repo, verdict):
    return {name: ("external/" + repo + "+call_table+call_table/src" if place is None
                   else "external/" + repo + "/" + place)
            for name, place in LOGIC_ROOTS if verdict or name != "RattleLinuxHost"}


def check_graph_data(graph):
    targets = indexed(graph["targets"])
    fragments = indexed(graph["pathFragments"])
    artifacts = indexed(graph["artifacts"])
    sets = indexed(graph["depSetOfFiles"])

    artifact_paths, cached_inputs = {}, {}

    def artifact_path(identifier):
        identifier = int(identifier)
        if identifier in artifact_paths:
            return artifact_paths[identifier]
        fragment = int(artifacts[identifier]["pathFragmentId"])
        parts, seen = [], set()
        while fragment:
            if fragment in seen:
                raise AssertionError("cyclic graph path")
            seen.add(fragment)
            item = fragments[fragment]
            parts.append(item["label"])
            fragment = int(item.get("parentId", 0))
        path = "/".join(reversed(parts))
        artifact_paths[identifier] = path
        return path

    def input_ids(action):
        key = id(action)
        if key in cached_inputs:
            return cached_inputs[key]
        seen, pending, result = set(), list(action.get("inputDepSetIds", [])), set()
        while pending:
            identifier = int(pending.pop())
            if identifier in seen:
                continue
            seen.add(identifier)
            group = sets[identifier]
            result.update(int(value) for value in group.get("directArtifactIds", []))
            pending.extend(group.get("transitiveDepSetIds", []))
        cached_inputs[key] = result
        return result

    selected = {name: [] for name in CLAIMS}
    path_ids, produced_by = {}, {}
    for value in artifacts:
        path_ids.setdefault(artifact_path(value), []).append(value)
    for action in graph["actions"]:
        for raw_id in action.get("outputIds", []):
            identifier = int(raw_id)
            path = artifact_path(identifier)
            produced_by.setdefault(identifier, []).append(action)
            name = Path(path).name
            if name in selected:
                selected[name].append((action, identifier, path))
    if any(len(entries) != 1 for entries in selected.values()):
        raise AssertionError("missing or competing exact proof output")
    selected = {name: entries[0] for name, entries in selected.items()}
    for name, (_, identifier, path) in selected.items():
        if path_ids[path] != [identifier] or len(produced_by[identifier]) != 1:
            raise AssertionError("ambiguous selected artifact identity " + name)
    directory = Path(selected["read_test_harness.verdict"][2]).parent
    if (len(directory.parts) != 3 or directory.parts[0] != "bazel-out"
            or directory.parts[-1] != "bin" or not re.fullmatch(r"[A-Za-z0-9._+~-]+", directory.parts[1])):
        raise AssertionError("unexpected proof configuration output directory")
    for path in path_ids:
        if Path(path).name in ("read_test_harness.verdict.axioms", "read_fixture.verdict.axioms"):
            raise AssertionError("unexpected declared native axiom ledger")

    def required_values(argv, flag):
        if any(arg.startswith(flag + "=") for arg in argv):
            raise AssertionError("malformed proof flag " + flag)
        values = []
        for offset, arg in enumerate(argv):
            if arg == flag:
                if offset + 1 >= len(argv) or argv[offset + 1].startswith("--"):
                    raise AssertionError("missing flag value " + flag)
                values.append(argv[offset + 1])
        return values

    def flag_value(argv, flag):
        values = required_values(argv, flag)
        if len(values) != 1:
            raise AssertionError("missing or repeated proof flag " + flag)
        return values[0]

    def exact_final_root(argv, root):
        if (flag_value(argv, "--untracked") != root
                or argv[-2:] != ["--untracked", root]
                or argv.count(root) != 1):
            raise AssertionError("root is not the final exact --untracked argument")

    def reject_selector(argv, flag):
        if any(arg == flag or arg.startswith(flag + "=") for arg in argv):
            raise AssertionError("unexpected proof selector " + flag)

    def exact_input(action, path, source=False):
        identifiers = path_ids.get(path, [])
        if len(identifiers) != 1:
            raise AssertionError("missing or competing artifact identity " + path)
        identifier = identifiers[0]
        if identifier not in input_ids(action) or (source and produced_by.get(identifier)):
            raise AssertionError("missing declared input or manufactured source " + path)
        return identifier

    def exact_producer(path, owner, mnemonic):
        identifiers = path_ids.get(path, [])
        if len(identifiers) != 1:
            raise AssertionError("missing or ambiguous exact produced artifact " + path)
        identifier = identifiers[0]
        producers = produced_by.get(identifier, [])
        if (len(producers) != 1 or producers[0]["mnemonic"] != mnemonic
                or targets[int(producers[0]["targetId"])]["label"] != owner):
            raise AssertionError("wrong pinned output producer " + path)
        return producers[0], identifier

    def require_produced_input(consumer, producer, argv):
        action, _, _ = selected[consumer]
        _, identifier, path = selected[producer]
        actual = {value for value in input_ids(action) if Path(artifact_path(value)).name == producer}
        named = [arg for arg in argv if Path(arg).name == producer]
        if actual != {identifier} or named != [path]:
            raise AssertionError("missing, competing or detached proof input " + producer)
        return path, identifier

    def contract_output(producer, suffix):
        action, _, root = selected[producer]
        path = root + suffix
        outputs = {int(value) for value in action["outputIds"]
                   if artifact_path(value) == path}
        matching = [(candidate, int(value)) for candidate in graph["actions"]
                    for value in candidate.get("outputIds", [])
                    if Path(artifact_path(value)).name == Path(path).name]
        if (len(outputs) != 1 or len(matching) != 1
                or matching[0][0] is not action or matching[0][1] not in outputs
                or path_ids[path] != [matching[0][1]]):
            raise AssertionError("missing or competing contract producer side output " + path)
        return path, next(iter(outputs))

    def require_contract_input(consumer, producer, argv, own_records):
        action, _, _ = selected[consumer]
        path, identifier = require_produced_input(consumer, producer, argv)
        if required_values(argv, "--contracts").count(path) != 1:
            raise AssertionError("contract was not named exactly once " + producer)
        actual = {path: identifier}
        for suffix in ((".below", ".records") if own_records else (".below",)):
            side, side_id = contract_output(producer, suffix)
            same_name = {value for value in input_ids(action)
                         if Path(artifact_path(value)).name == Path(side).name}
            if same_name != {side_id}:
                raise AssertionError("detached or competing contract side input " + side)
            actual[side] = side_id
        if not own_records:
            side, side_id = contract_output(producer, ".records")
            if side_id in input_ids(action) or any(
                    Path(artifact_path(value)).name == Path(side).name for value in input_ids(action)):
                raise AssertionError("other crate consumed private contract records")
        return actual

    commands, command_inputs, contract_outputs = {}, {}, {}
    compiler_identity, logic_identities, logic_roots = None, {}, {}
    logic_source_counts, logic_source_bindings = {}, {}
    for name, (owner, mnemonic, step, crate, tests) in CLAIMS.items():
        action, _, output = selected[name]
        if (targets[int(action["targetId"])]["label"] != owner or action["mnemonic"] != mnemonic
                or output != str(directory / name)):
            raise AssertionError("wrong owner, mnemonic or relocated output " + name)
        outputs = [artifact_path(value) for value in action["outputIds"]]
        if outputs.count(output + ".cache") != 1 or any(path.endswith(".verdict.axioms") for path in outputs):
            raise AssertionError("missing proof cache output or unexpected declared axiom ledger")
        argv = expand_args(action)
        commands[name] = argv
        if len(argv) < 3 or argv[1] != step:
            raise AssertionError("missing or wrong proof command")
        executable = Path(argv[0])
        if (executable.name != "rattle" or executable.parent.parent != directory / "external"
                or not re.fullmatch(r"rattle(?:[+~][A-Za-z0-9._+~-]*)?", executable.parent.name)):
            raise AssertionError("unexpected pinned compiler path")
        actual_inputs = {str(executable): exact_input(action, str(executable))}
        identity = (str(executable), actual_inputs[str(executable)])
        if compiler_identity is None:
            compiler_identity = identity
        if identity != compiler_identity:
            raise AssertionError("selected actions disagree on the pinned compiler")
        if (flag_value(argv, "--crate-name") != crate or flag_value(argv, "--output") != output
                or argv.count("--tests") != int(tests) or any(arg.startswith("--tests=") for arg in argv)):
            raise AssertionError("wrong crate, output or test theorem selection")
        for selector in ("--unproved", "--unproved-module", "--if-io-tests", "--sliced", "--axiom", "--fallback", "--codegen-interface"):
            reject_selector(argv, selector)
        if step == "verdict":
            if argv.count("--no-fallback") != 1 or any(arg.startswith("--no-fallback=") for arg in argv):
                raise AssertionError("native verdict did not use explicit no-fallback")
        else:
            reject_selector(argv, "--no-fallback")
        roots = required_values(argv, "--logic")
        expected_roots = logic_root_specs(executable.parent.name, step == "verdict")
        observed = {}
        for value in roots:
            root_name, separator, root_path = value.partition("=")
            if not separator or root_name not in expected_roots or root_name in observed:
                raise AssertionError("unexpected, repeated or malformed named logic root for "
                                     + name + "; count " + str(len(roots))
                                     + ", expected " + str(len(expected_roots)))
            if root_path != expected_roots[root_name]:
                # No arbitrary argv values in a failed graph diagnostic.
                # Only a pinned name, selected role, and safe path class.
                repo = executable.parent.name
                if root_path.startswith("external/" + repo + "/"):
                    kind = "compiler repository, wrong root"
                elif re.fullmatch(r"external/" + re.escape(repo) + r"\+call_table[0-9]*\+call_table/src",
                                  root_path):
                    kind = "call_table generated repository naming mismatch"
                elif root_path.startswith("external/" + repo + "+"):
                    kind = "other compiler generated repository"
                else:
                    kind = "unexpected root path class"
                raise AssertionError("wrong pinned logic root for " + name + ": " + root_name
                                     + " (" + kind + ")")
            observed[root_name] = root_path
        if observed != expected_roots:
            missing = sorted(set(expected_roots) - set(observed))
            raise AssertionError("missing pinned named logic roots for " + name + ": " + ", ".join(missing))
        # logic.bzl combines each layer after its base with ordered dicts;
        # _prover_action emits roots.items() in that dependency order.
        if list(observed) != list(expected_roots):
            raise AssertionError("wrong pinned named logic root order for " + name)
        # _prover_action actually declares every logic library source.
        # Require a direct .antt source in every named root as a witness,
        # with unique graph identity and no manufactured action output.
        root_counts, bound_direct = {}, []
        declared = [(identifier, artifact_path(identifier)) for identifier in input_ids(action)]
        for root_name, root_path in expected_roots.items():
            direct = [(identifier, path) for identifier, path in declared
                      if str(Path(path).parent) == root_path and Path(path).suffix == ".antt"]
            if not direct or any(path != str(Path(path)) or path_ids[path] != [identifier]
                                 or produced_by.get(identifier)
                                 or not Path(path).stem.replace("_", "").isalnum()
                                 for identifier, path in direct):
                raise AssertionError("missing or ambiguous declared direct logic source for "
                                     + name + ": " + root_name)
            root_counts[root_name] = len(direct)
            bound_direct.extend((root_name, path, identifier) for identifier, path in direct)
        logic_source_counts[name] = root_counts
        logic_source_bindings[name] = hashlib.sha256(
            json.dumps(sorted(bound_direct), separators=(",", ":")).encode()).hexdigest()
        if logic_roots.setdefault(step == "verdict", roots) != roots:
            raise AssertionError("selected actions disagree on named logic roots")
        logic = executable.parent / "bazel"
        for flag, path in (
                ("--checked-logic", logic / ("checked_linux_logic" if step == "verdict" else "checked_logic")),
                ("--logic-hashes", logic / ("linux_logic.hashes" if step == "verdict" else "logic.hashes"))):
            if flag_value(argv, flag) != str(path):
                raise AssertionError("wrong checked logic or hash input " + flag)
            actual_inputs[str(path)] = exact_input(action, str(path))
            identity = (str(path), actual_inputs[str(path)])
            if logic_identities.setdefault((step == "verdict", flag), identity) != identity:
                raise AssertionError("selected actions disagree on checked logic")

        if step == "theorem":
            if crate == "atuin_postgres_records":
                exact_final_root(argv, "src/lib.rt")
                for path in REPOSITORY_SOURCES + (TEST_SOURCES if tests else ()):
                    actual_inputs[path] = exact_input(action, path, source=True)
            else:
                root = ("tests/backend.rt" if crate == "read_fixture" else
                        "external/" + executable.parent.name + "/bazel/harness/plain.rt")
                exact_final_root(argv, root)
                actual_inputs[root] = exact_input(action, root, source=True)
        elif step == "contracts":
            # The pinned shared/test contracts action reads sources and specs.
            # Unlike the theorem, it need not name proofs/Lib.antt.
            exact_final_root(argv, "src/lib.rt")
            for path in REPOSITORY_SOURCES + (TEST_SOURCES if tests else ()):
                actual_inputs[path] = exact_input(action, path, source=True)
            contract_outputs[name] = dict(contract_output(name, suffix)
                                          for suffix in (".below", ".records", ".layouts"))
        # The pinned rattle_library and rattle_binary _defaults both glob
        # this package's sole proofs/Lib.antt. The real read_fixture BUILD
        # does not override proofs, while _harness explicitly uses [].
        # No package specs, lemmas or Impls exist; contracts/typing/verdict
        # must not name or directly consume a local AnTT source.
        local_proof = "proofs/Lib.antt"
        expected_antt = ["Lib.antt=" + local_proof] if (
            step == "theorem" and crate in ("atuin_postgres_records", "read_fixture")) else []
        if required_values(argv, "--antt") != expected_antt or required_values(argv, "--spec"):
            raise AssertionError("wrong exact local AnTT source selection for " + name)
        expected_antt_ids = set()
        if expected_antt:
            identifier = exact_input(action, local_proof, source=True)
            actual_inputs[local_proof] = identifier
            expected_antt_ids.add(identifier)

        def own_antt(path):
            return path.startswith(("proofs/", "specs/", "lemmas/")) and path.endswith(".antt")

        named_antt = []
        for offset, arg in enumerate(argv):
            if own_antt(arg):
                raise AssertionError("bare local AnTT source argument for " + name)
            _, separator, path = arg.partition("=")
            if separator and own_antt(path):
                if offset == 0 or argv[offset - 1] != "--antt" or arg not in expected_antt:
                    raise AssertionError("incorrectly selected local AnTT source for " + name)
                named_antt.append(arg)
        declared_antt_ids = {identifier for identifier in input_ids(action)
                             if own_antt(artifact_path(identifier))}
        if named_antt != expected_antt or declared_antt_ids != expected_antt_ids:
            raise AssertionError("unselected or detached declared local AnTT source for " + name)

        specs = interface_specs(directory, executable.parent.name, crate, step)
        interfaces = required_values(argv, "--interface")
        interface_words = [arg for arg in argv if Path(arg).name.endswith(".rti")]
        if (interfaces != [path for path, _ in specs] or interfaces != interface_words
                or any(offset == 0 or argv[offset - 1] != "--interface"
                       for offset, arg in enumerate(argv) if Path(arg).name.endswith(".rti"))):
            raise AssertionError("wrong ordered direct source interfaces")
        interface_ids = {value for value in input_ids(action) if artifact_path(value).endswith(".rti")}
        expected_ids = set()
        for path, owner in specs:
            identifier = exact_input(action, path)
            producers = produced_by.get(identifier, [])
            if (len(producers) != 1 or producers[0]["mnemonic"] != "RattleInterface"
                    or targets[int(producers[0]["targetId"])]["label"] != owner):
                raise AssertionError("wrong exact pinned interface producer")
            actual_inputs[path] = identifier
            expected_ids.add(identifier)
        if len(expected_ids) != len(specs) or interface_ids != expected_ids:
            raise AssertionError("named and declared direct interfaces disagree")
        command_inputs[name] = actual_inputs

    for consumer, producer in (("atuin_postgres_records.typing", "atuin_postgres_records.theorem"),
                               ("read_test_harness.verdict", "atuin_postgres_records.tests.linked-theorem"),
                               ("read_test_harness.verdict", "read_test_harness.theorem"),
                               ("atuin_postgres_records.tests.linked-theorem", "atuin_postgres_records.tests.contracts"),
                               ("read_fixture.verdict", "atuin_postgres_records.typing"),
                               ("read_fixture.verdict", "read_fixture.theorem")):
        path, identifier = require_produced_input(consumer, producer, commands[consumer])
        command_inputs[consumer][path] = identifier
    # The pinned shared theorem and linked test theorem read their own
    # contracts, passed-on witness, and private records. Dependent program
    # theorems instead read only the direct dependency contract/passed-on
    # witness. These paths/IDs must come from the exact selected producer.
    for consumer, producer, own_records in (
            ("atuin_postgres_records.theorem", "atuin_postgres_records.contracts", True),
            ("atuin_postgres_records.tests.linked-theorem", "atuin_postgres_records.tests.contracts", True),
            ("read_test_harness.theorem", "atuin_postgres_records.tests.contracts", False),
            ("read_fixture.theorem", "atuin_postgres_records.contracts", False)):
        command_inputs[consumer].update(require_contract_input(
            consumer, producer, commands[consumer], own_records))

    local_contracts = ("atuin_postgres_records.contracts", "atuin_postgres_records.tests.contracts")
    reads = {
        "atuin_postgres_records.theorem": (local_contracts[0], (".below", ".records")),
        "atuin_postgres_records.tests.linked-theorem": (local_contracts[1], (".below", ".records")),
        "read_test_harness.theorem": (local_contracts[1], (".below",)),
        "read_fixture.theorem": (local_contracts[0], (".below",)),
    }
    # Resolve actual compiler and checked logic makers. The pinned root
    # BUILD's :bootstrapped genrule copies pre-existing build/rattle; this
    # is compiler identity/declared source evidence, not proof of compiler
    # bootstrapping. logic.bzl run_shell uses Bazel's default Action mnemonic;
    # proofs.bzl checked_logic explicitly emits RattleLogic.
    repo = Path(compiler_identity[0]).parent.name
    compiler, compiler_id = compiler_identity
    compiler_action, actual_compiler_id = exact_producer(
        compiler, "@@" + repo + "//:bootstrapped", "Genrule")
    source = "external/" + repo + "/build/rattle"
    source_id = exact_input(compiler_action, source, source=True)
    if compiler_id != actual_compiler_id:
        raise AssertionError("compiler input is detached from its maker")
    makers = [{"owner": "@@" + repo + "//:bootstrapped", "mnemonic": "Genrule",
               "path": compiler, "id": compiler_id, "declared_inputs": {source: source_id}}]
    base_hash = None
    hash_ids = {}
    logic_dir = directory / "external" / repo / "bazel"
    for label in ("compiler_logic", "stated_logic", "logic", "linux_logic"):
        path = str(logic_dir / (label + ".hashes"))
        owner = "@@" + repo + "//bazel:" + label
        producer, identifier = exact_producer(path, owner, "Action")
        script = "external/" + repo + "/bazel/hash_library.sh"
        actual = {script: exact_input(producer, script, source=True)}
        if base_hash is not None:
            base_path, base_id = base_hash
            if exact_input(producer, base_path) != base_id:
                raise AssertionError("logic hash maker detached from base hash")
            actual[base_path] = base_id
        makers.append({"owner": owner, "mnemonic": "Action", "path": path,
                       "id": identifier, "declared_inputs": actual})
        base_hash = (path, identifier)
        hash_ids[label] = base_hash
    prior_checked = None
    for is_linux, label, hashes_label in ((False, "checked_logic", "logic"),
                                          (True, "checked_linux_logic", "linux_logic")):
        path = str(logic_dir / label)
        owner = "@@" + repo + "//bazel:" + label
        producer, identifier = exact_producer(path, owner, "RattleLogic")
        hash_path, hash_id = hash_ids[hashes_label]
        if (exact_input(producer, compiler) != compiler_id
                or exact_input(producer, hash_path) != hash_id
                or logic_identities[(is_linux, "--checked-logic")] != (path, identifier)
                or logic_identities[(is_linux, "--logic-hashes")] != (hash_path, hash_id)):
            raise AssertionError("checked logic maker detached from compiler/hash or consumer")
        actual = {compiler: compiler_id, hash_path: hash_id}
        if prior_checked is not None:
            base_path, base_id = prior_checked
            if exact_input(producer, base_path) != base_id:
                raise AssertionError("Linux checked logic detached from checked base")
            actual[base_path] = base_id
        for prohibited in ("--axiom", "--unproved", "--unproved-module", "--fallback", "--if-io-tests", "--sliced"):
            reject_selector(expand_args(producer), prohibited)
        makers.append({"owner": owner, "mnemonic": "RattleLogic", "path": path,
                       "id": identifier, "declared_inputs": actual})
        prior_checked = (path, identifier)
    # Bind every declared primary contracts input to one adjacent selector
    # in exact argument order, and vice versa, including every external
    # dependency. Side files are declared inputs, never named arguments.
    for name, argv in commands.items():
        action, _, _ = selected[name]
        inputs = input_ids(action)
        names = required_values(argv, "--contracts")
        step, crate = CLAIMS[name][2:4]
        output = selected[name][2]
        # The producer's own exact output is not an input. Its single
        # --output selector and path were checked above. Every other
        # .contracts word must still be a unique adjacent input selector.
        own_output_word = argv.index("--output") + 1 if step == "contracts" else -1
        # The producer's validated output role is excluded from both the
        # general primary scan and the per-local-contract input-word scan.
        # Keep every other word, including malformed repetitions, visible.
        input_words = [arg for offset, arg in enumerate(argv) if offset != own_output_word]
        positions = [offset for offset, arg in enumerate(argv)
                     if arg.endswith(".contracts") and offset != own_output_word]
        primary_words = [argv[offset] for offset in positions]
        if (len(names) != len(set(names)) or primary_words != names
                or any(offset < 1 or argv[offset - 1] != "--contracts" for offset in positions)
                or (step == "contracts" and argv.count(output) != 1)):
            raise AssertionError("primary contracts must be named once as ordered adjacent --contracts values")
        if any(".contracts." in Path(arg).name for arg in argv):
            raise AssertionError("contracts side artifact must not be a command argument")
        actual_primary = {value for value in inputs if artifact_path(value).endswith(".contracts")}
        named_primary = {exact_input(action, path) for path in names}
        if len(named_primary) != len(names) or named_primary != actual_primary:
            raise AssertionError("named and declared primary contracts disagree")
        external = external_contract_specs(directory, repo, crate, step)
        own = reads.get(name)
        expected_primary = set(external)
        if own is not None:
            expected_primary.add(selected[own[0]][2])
        if set(names) != expected_primary:
            raise AssertionError("missing or unexpected pinned standard/direct/transitive/local contract set")
        expected_sides = set()
        for path, owner in external.items():
            identifier = exact_input(action, path)
            producers = produced_by.get(identifier, [])
            if (len(producers) != 1 or producers[0]["mnemonic"] != "RattleContracts"
                    or targets[int(producers[0]["targetId"])]["label"] != owner):
                raise AssertionError("wrong exact pinned external contracts producer")
            producer = producers[0]
            # Every consumed source contract carries .below. Shared typing
            # consumes .layouts instead. Other crates' private .records
            # are never inputs to these selected actions.
            side_path = path + (".layouts" if step == "typing" else ".below")
            side_id = exact_input(action, side_path)
            side_producers = produced_by.get(side_id, [])
            if len(side_producers) != 1 or side_producers[0] is not producer:
                raise AssertionError("detached pinned external contract side producer")
            command_inputs[name].update({path: identifier, side_path: side_id})
            expected_sides.add(side_id)
        if own is not None:
            for suffix in own[1]:
                path, identifier = contract_output(own[0], suffix)
                expected_sides.add(identifier)
        actual_sides = {value for value in inputs if ".contracts." in Path(artifact_path(value)).name}
        if actual_sides != expected_sides:
            raise AssertionError("missing or unexpected contracts side or other crate's private records")
        expected = reads.get(name)
        for contract in local_contracts:
            artifacts_here = {selected[contract][2]: selected[contract][1], **contract_outputs[contract]}
            for path, identifier in artifacts_here.items():
                suffix = path.removeprefix(selected[contract][2])
                needed = expected is not None and expected[0] == contract and (not suffix or suffix in expected[1])
                actual = {value for value in inputs if Path(artifact_path(value)).name == Path(path).name}
                named = [arg for arg in input_words if Path(arg).name == Path(path).name]
                if (actual != ({identifier} if needed else set())
                        or named != ([path] if needed and not suffix else [])
                        or names.count(path) != int(needed and not suffix)):
                    raise AssertionError("missing, competing or unexpected local contracts or side input")
                if needed:
                    command_inputs[name][path] = identifier
        # This root has no specs/ inputs. Own generated contracts must be
        # absent from the nonlinked test theorem and all other nonconsumers.
        if required_values(argv, "--spec"):
            raise AssertionError("unexpected root spec selection")
    records = []
    for name, argv in commands.items():
        owner, mnemonic, step, crate, tests = CLAIMS[name]
        record = {"owner": owner, "mnemonic": mnemonic, "step": step, "crate": crate, "tests": tests,
                  "output": selected[name][2], "output_id": selected[name][1],
                  "argument_count": len(argv),
                  "expanded_arguments_sha256": hashlib.sha256(
                      json.dumps(argv, separators=(",", ":")).encode()).hexdigest(),
                  "actual_checked_input_paths_and_ids": command_inputs[name],
                  "named_logic_roots_count": len(required_values(argv, "--logic")),
                  "named_logic_root_direct_source_counts": logic_source_counts[name],
                  "named_logic_root_direct_source_bindings_sha256": logic_source_bindings[name],
                  "named_logic_roots_sha256": hashlib.sha256(json.dumps(
                      required_values(argv, "--logic"), separators=(",", ":")).encode()).hexdigest()}
        if name in ("atuin_postgres_records.tests.theorem", "atuin_postgres_records.tests.linked-theorem"):
            record["consumes_own_test_contracts"] = name == "atuin_postgres_records.tests.linked-theorem"
        if name in contract_outputs:
            record["actual_contract_side_output_paths_and_ids"] = contract_outputs[name]
        if step == "verdict":
            record.update(explicit_no_fallback=True, explicit_axioms=[], declared_axiom_ledger=False)
        records.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)
    print("Native record test and real backend fixture verdicts: explicit no fallback, no --axiom and no declared axiom ledger", flush=True)
    print(json.dumps({"pinned_compiler_and_logic_makers": makers}, sort_keys=True), flush=True)
    return records, makers


def check_graph(path, report_path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    print("Raw action graph SHA256: " + digest, flush=True)
    records, makers = check_graph_data(json.loads(raw))
    # Retain only validated relative paths, IDs, selected flags, hashes and
    # the exact association. Never upload the raw graph, argv, action env,
    # param files, filesystem paths outside the checked relative roots or
    # arbitrary process environment values.
    head, base = os.environ["RECORD_PROOF_HEAD"], os.environ.get("RECORD_PROOF_BASE", "")
    pin = os.environ["RATTLE_COMMIT"]
    if (not re.fullmatch(r"[0-9a-f]{40}", head)
            or (base and not re.fullmatch(r"[0-9a-f]{40}", base))
            or pin != "3237c1496bb7566637d2bacf51c67d8c984d4e56"):
        raise AssertionError("invalid pinned graph association")
    report = {"head_sha": head, "base_sha": base or None, "rattle_commit": pin,
              "bazel_version": "9.3.1", "fang_postgres_commit": "193127579895f396ef7e106dc21645934f370add",
              "raw_graph_sha256": digest, "checked_actions": records, "pinned_compiler_and_logic_makers": makers}
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def graph_fixture():
    # Finite checker controls only. Explicit role/producer model derived
    # from the pinned rules above; actual Bazel graph is required separately.
    directory = Path("bazel-out/k8-fastbuild/bin")
    repo = "rattle+"
    compiler = str(directory / "external" / repo / "rattle")
    logic = directory / "external" / repo / "bazel"
    graph = {"targets": [], "artifacts": [], "pathFragments": [], "depSetOfFiles": [], "actions": []}
    by_path, owner_ids = {}, {}

    def artifact(path):
        if path not in by_path:
            identifier = len(graph["artifacts"]) + 1
            by_path[path] = identifier
            graph["artifacts"].append({"id": identifier, "pathFragmentId": identifier})
            graph["pathFragments"].append({"id": identifier, "label": path})
        return by_path[path]

    def target(owner):
        if owner not in owner_ids:
            identifier = len(owner_ids) + 1
            owner_ids[owner] = identifier
            graph["targets"].append({"id": identifier, "label": owner})
        return owner_ids[owner]

    def action(owner, mnemonic, outputs, inputs=(), args=None, params=False):
        result = {"targetId": target(owner), "mnemonic": mnemonic,
                  "outputIds": [artifact(path) for path in outputs]}
        if inputs:
            # One transitive dep-set and its parent. Include the same ID only
            # once per action input; all selected actions get both dep-sets.
            inputs = list(dict.fromkeys(inputs))
            dep_id = len(graph["depSetOfFiles"]) + 1
            graph["depSetOfFiles"].append({"id": dep_id, "directArtifactIds": [artifact(path) for path in inputs[1:]]})
            graph["depSetOfFiles"].append({"id": dep_id+1, "directArtifactIds": [artifact(inputs[0])],
                                          "transitiveDepSetIds": [dep_id]})
            result["inputDepSetIds"] = [dep_id+1]
        if params:
            nominal = outputs[0] + ".params"
            result.update(arguments=[args[0], "@" + nominal], paramFiles=[{"execPath": nominal, "arguments": args[1:]}])
        elif args is not None:
            result["arguments"] = args
        graph["actions"].append(result)
        return result

    # Actual role matrix; no local primary/side input on either producer,
    # nonlinked theorem or shared typing. Independent fixture uses shared
    # contracts; plain harness uses the test contracts.
    local = {
        "atuin_postgres_records.theorem": ("atuin_postgres_records.contracts", (".below", ".records")),
        "atuin_postgres_records.tests.linked-theorem": ("atuin_postgres_records.tests.contracts", (".below", ".records")),
        "read_test_harness.theorem": ("atuin_postgres_records.tests.contracts", (".below",)),
        "read_fixture.theorem": ("atuin_postgres_records.contracts", (".below",)),
    }
    for name, (owner, mnemonic, step, crate, tests) in CLAIMS.items():
        output = str(directory / name)
        checked = str(logic / ("checked_linux_logic" if step == "verdict" else "checked_logic"))
        hashes = str(logic / ("linux_logic.hashes" if step == "verdict" else "logic.hashes"))
        args = [compiler, step, "--crate-name", crate, "--output", output,
                "--checked-logic", checked, "--logic-hashes", hashes]
        inputs = [compiler, checked, hashes]
        for root_name, root_path in logic_root_specs(repo, step == "verdict").items():
            args += ["--logic", root_name+"="+root_path]
            inputs.append(root_path+"/Lib.antt")
        if tests:
            args.append("--tests")
        for path, _ in interface_specs(directory, repo, crate, step):
            args += ["--interface", path]
            inputs.append(path)
        for path in external_contract_specs(directory, repo, crate, step):
            args += ["--contracts", path]
            inputs += [path, path+(".layouts" if step == "typing" else ".below")]
        if name in local:
            local_name, sides = local[name]
            path = str(directory / local_name)
            args += ["--contracts", path]
            inputs += [path] + [path+suffix for suffix in sides]
        if step in ("contracts","theorem") and crate == "atuin_postgres_records":
            inputs += list(REPOSITORY_SOURCES) + (list(TEST_SOURCES) if tests else [])
            if step == "theorem":
                args += ["--antt", "Lib.antt=proofs/Lib.antt"]
                inputs.append("proofs/Lib.antt")
            args += ["--untracked", "src/lib.rt"]
        elif step == "theorem":
            root = "tests/backend.rt" if crate == "read_fixture" else "external/" + repo + "/bazel/harness/plain.rt"
            if crate == "read_fixture":
                args += ["--antt", "Lib.antt=proofs/Lib.antt"]
                inputs.append("proofs/Lib.antt")
            args += ["--untracked",root]
            inputs.append(root)
        elif step == "typing":
            path = str(directory / "atuin_postgres_records.theorem")
            inputs.append(path)
            args.append(path)
        elif step == "verdict":
            args.append("--no-fallback")
            consumed = ("atuin_postgres_records.typing","read_fixture.theorem") if crate == "read_fixture" else (
                "atuin_postgres_records.tests.linked-theorem","read_test_harness.theorem")
            paths = [str(directory / item) for item in consumed]
            args += paths
            inputs += paths
        outputs = [output, output+".cache"]
        if step == "contracts":
            outputs += [output+suffix for suffix in (".below", ".records", ".layouts")]
        action(owner, mnemonic, outputs, inputs, args, params=True)

    for path, owner in external_contract_specs(directory, repo, "atuin_postgres_records", "typing").items():
        action(owner, "RattleContracts", [path+suffix for suffix in ("", ".below", ".records", ".layouts")])
    for crate in ("atuin_postgres_records","read_fixture","read_test_harness"):
        for path,owner in interface_specs(directory,repo,crate,"theorem"):
            identifier = artifact(path)
            if not any(identifier in item["outputIds"] for item in graph["actions"]):
                action(owner,"RattleInterface",[path])

    action("@@"+repo+"//:bootstrapped","Genrule",[compiler],["external/"+repo+"/build/rattle"])
    base = None
    for label in ("compiler_logic","stated_logic","logic","linux_logic"):
        output=str(logic / (label+".hashes"))
        action("@@"+repo+"//bazel:"+label,"Action",[output],
               ["external/"+repo+"/bazel/hash_library.sh"] + ([base] if base else []))
        base=output
    base = None
    for label,hash_label in (("checked_logic","logic"),("checked_linux_logic","linux_logic")):
        path=str(logic / label)
        action("@@"+repo+"//bazel:"+label,"RattleLogic",[path],
               [compiler,str(logic / (hash_label+".hashes"))] + ([base] if base else []),
               ["/bin/bash","-c","finite fixture logic maker"])
        base=path
    return graph, by_path


def check_graph_fixtures():
    import copy
    graph, paths = graph_fixture()
    records, makers = check_graph_data(graph)
    if len(records) != len(CLAIMS) or len(makers) != 7:
        raise AssertionError("missing finite action/maker witness")
    directory = Path("bazel-out/k8-fastbuild/bin")
    repo = "rattle+"
    compiler = str(directory / "external" / repo / "rattle")
    logic = directory / "external" / repo / "bazel"
    local_names = ("atuin_postgres_records.contracts","atuin_postgres_records.tests.contracts")
    expected_local = {
        "atuin_postgres_records.theorem": {local_names[0],local_names[0]+".below",local_names[0]+".records"},
        "atuin_postgres_records.tests.linked-theorem": {local_names[1],local_names[1]+".below",local_names[1]+".records"},
        "read_test_harness.theorem": {local_names[1],local_names[1]+".below"},
        "read_fixture.theorem": {local_names[0],local_names[0]+".below"},
    }
    for record in records:
        name = Path(record["output"]).name
        actual = {Path(path).name for path in record["actual_checked_input_paths_and_ids"]
                  if any(Path(path).name == local or Path(path).name.startswith(local+".") for local in local_names)}
        if actual != expected_local.get(name,set()):
            raise AssertionError("wrong finite local contract role")
        outputs = {Path(path).name for path in record.get("actual_contract_side_output_paths_and_ids",{})}
        if outputs != ({name+side for side in (".below",".records",".layouts")} if name in local_names else set()):
            raise AssertionError("wrong finite contract producer role")
        count=42 if record["step"]=="verdict" else 41
        direct=record["named_logic_root_direct_source_counts"]
        if record["named_logic_roots_count"]!=count or len(direct)!=count or set(direct.values())!={1}:
            raise AssertionError("wrong finite named logic source role")

    private_fixture=copy.deepcopy(graph)
    marker="synthetic-unselected-private-marker"
    private_fixture["actions"][0]["environmentVariables"]=[{"key":"PRIVATE","value":marker}]
    fixture_args=private_fixture["actions"][0]["paramFiles"][0]["arguments"]
    root=fixture_args.index("--untracked")
    fixture_args[root:root]=["--env","atuin_postgres_records/FIXTURE="+marker]
    serialized=json.dumps(check_graph_data(private_fixture))
    if marker in serialized or "environmentVariables" in serialized or "paramFiles" in serialized:
        raise AssertionError("nonselected content escaped scrubbed graph record")

    controls=0
    def refused(change):
        nonlocal controls
        bad=copy.deepcopy(graph)
        change(bad)
        try:
            check_graph_data(bad)
        except AssertionError:
            controls+=1
            return
        raise AssertionError("malformed proof graph accepted")

    def params(bad,index):
        return bad["actions"][index]["paramFiles"][0]["arguments"]

    def before_root(bad,index,words):
        args=params(bad,index)
        pos=args.index("--untracked") if "--untracked" in args else len(args)
        args[pos:pos]=words

    def dep_group(bad,index):
        return bad["depSetOfFiles"][index*2]

    def remove_input(bad,index,path):
        identifier=paths[path]
        for group in bad["depSetOfFiles"][index*2:index*2+2]:
            if identifier in group["directArtifactIds"]:
                group["directArtifactIds"].remove(identifier)
                return
        raise ValueError("fixture input missing")

    def append_input(bad,index,path):
        if path in paths:
            identifier=paths[path]
        else:
            identifier=len(bad["artifacts"])+1
            fragment=len(bad["pathFragments"])+1
            bad["pathFragments"].append({"id":fragment,"label":path})
            bad["artifacts"].append({"id":identifier,"pathFragmentId":fragment})
        dep_group(bad,index)["directArtifactIds"].append(identifier)

    def ambiguous(bad,path):
        identifier=paths[path]
        original=next(item for item in bad["artifacts"] if item["id"]==identifier)
        bad["artifacts"].append({"id":len(bad["artifacts"])+1,"pathFragmentId":original["pathFragmentId"]})

    def producer(bad,path):
        return next(item for item in bad["actions"] if paths[path] in item["outputIds"])

    def change_selector(bad,index,path,selector):
        args=params(bad,index)
        args[args.index(path)-1]=selector

    def omit_contract(bad,index,path,side):
        args=params(bad,index)
        at=args.index(path)
        del args[at-1:at+1]
        remove_input(bad,index,path)
        remove_input(bad,index,path+side)

    def move_side(bad,path,other):
        producer(bad,path)["outputIds"].remove(paths[path])
        producer(bad,other)["outputIds"].append(paths[path])

    names=list(CLAIMS)
    indices={name:index for index,name in enumerate(names)}
    for index,(name,(_,_,step,crate,tests)) in enumerate(CLAIMS.items()):
        for flag in ("--unproved","--unproved-module","--if-io-tests","--sliced","--axiom","--fallback","--codegen-interface"):
            refused(lambda bad,i=index,f=flag: before_root(bad,i,[f]))
            refused(lambda bad,i=index,f=flag: before_root(bad,i,[f+"=bad"]))
        checked=str(logic / ("checked_linux_logic" if step=="verdict" else "checked_logic"))
        hashes=str(logic / ("linux_logic.hashes" if step=="verdict" else "logic.hashes"))
        for path in (compiler,checked,hashes):
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,p=path: ambiguous(bad,p))
        for flag in ("--crate-name","--output","--checked-logic","--logic-hashes"):
            refused(lambda bad,i=index,f=flag: params(bad,i).__setitem__(params(bad,i).index(f)+1,"detached"))
        refused(lambda bad,i=index: bad["actions"][i]["outputIds"].pop())
        if tests:
            refused(lambda bad,i=index: params(bad,i).remove("--tests"))
        else:
            refused(lambda bad,i=index: before_root(bad,i,["--tests"]))
        if step=="verdict":
            refused(lambda bad,i=index: params(bad,i).remove("--no-fallback"))
            refused(lambda bad,i=index: params(bad,i).append("--no-fallback"))
            refused(lambda bad,i=index: params(bad,i).append("--no-fallback=bad"))
        else:
            refused(lambda bad,i=index: before_root(bad,i,["--no-fallback"]))
        for path in ("external/rattle+/antt/lib/src/Lib.antt","external/rattle++call_table+call_table/src/Lib.antt"):
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,p=path: ambiguous(bad,p))
            refused(lambda bad,p=path: bad["actions"][0]["outputIds"].append(paths[p]))
        call_table="RattleCallTable=external/rattle++call_table+call_table/src"
        for replacement in ("RattleCallTable=external/rattle+/logic/linux/table/src","RattleCallTable=external/rattle++fake+call_table/src"):
            refused(lambda bad,i=index,r=replacement: params(bad,i).__setitem__(params(bad,i).index(call_table),r))
        refused(lambda bad,i=index: before_root(bad,i,["--logic","Unknown=external/other/root"]))
        def reorder_roots(bad,i=index):
            args=params(bad,i)
            a=args.index("--logic")+1
            b=args.index("--logic",a+1)+1
            args[a],args[b]=args[b],args[a]
        refused(reorder_roots)
        if step in ("contracts","theorem"):
            refused(lambda bad,i=index: params(bad,i).append("unexpected-after-root"))
            refused(lambda bad,i=index: before_root(bad,i,["--untracked","detached.rt"]))
        refused(lambda bad,i=index: before_root(bad,i,["--spec","detached=untracked"]))
        expected_interfaces=interface_specs(directory,repo,crate,step)
        for path,owner in expected_interfaces:
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,i=index,p=path: before_root(bad,i,["--interface",p]))
            refused(lambda bad,i=index,p=path: change_selector(bad,i,p,"--spec"))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
        if expected_interfaces:
            def reorder_interfaces(bad,i=index,first=expected_interfaces[0][0],last=expected_interfaces[-1][0]):
                a=params(bad,i)
                x,y=a.index(first),a.index(last)
                a[x],a[y]=a[y],a[x]
            refused(reorder_interfaces)
        refused(lambda bad,i=index: append_input(bad,i,str(directory/"other.rti")))
        refused(lambda bad,i=index: before_root(bad,i,["--interface",str(directory/"other.rti")]))
        for side in (".cache",".other"):
            extra=str(directory/"external/rattle+/library/core/core.contracts")+side
            refused(lambda bad,i=index,p=extra: append_input(bad,i,p))
            refused(lambda bad,i=index,p=extra: before_root(bad,i,[p]))
        if crate=="atuin_postgres_records" and step in ("theorem","contracts"):
            for path in REPOSITORY_SOURCES+(TEST_SOURCES if tests else ()):
                refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            if step=="theorem":
                refused(lambda bad,i=index: remove_input(bad,i,"proofs/Lib.antt"))
        elif crate=="read_fixture" and step=="theorem":
            refused(lambda bad,i=index: remove_input(bad,i,"tests/backend.rt"))
        # Exact one actual local proof binding for library and fixture
        # theorems; no hidden or invented selector/input on any other role.
        expected_antt=step=="theorem" and crate in ("atuin_postgres_records","read_fixture")
        proof="proofs/Lib.antt"
        named="Lib.antt="+proof
        refused(lambda bad,i=index: before_root(bad,i,["--antt","Detached=untracked"]))
        refused(lambda bad,i=index: before_root(bad,i,["--antt="+named]))
        refused(lambda bad,i=index: before_root(bad,i,[proof]))
        refused(lambda bad,i=index: before_root(bad,i,[named]))
        refused(lambda bad,i=index: before_root(bad,i,["--spec",named]))
        refused(lambda bad,i=index: before_root(bad,i,["--antt","WrongAlias="+proof]))
        refused(lambda bad,i=index: append_input(bad,i,"proofs/Unexpected.antt"))
        refused(lambda bad,i=index: before_root(bad,i,["--antt","Unexpected=proofs/Unexpected.antt"]))
        if expected_antt:
            refused(lambda bad,i=index: remove_input(bad,i,proof))
            refused(lambda bad,i=index: params(bad,i).__setitem__(params(bad,i).index(named),"Lib.antt=detached/Lib.antt"))
            refused(lambda bad,i=index: before_root(bad,i,["--antt",named]))
            def omit_proof_selector(bad,i=index):
                args=params(bad,i)
                pos=args.index(named)
                del args[pos-1:pos+1]
            refused(omit_proof_selector)
            refused(lambda bad: ambiguous(bad,proof))
            refused(lambda bad: bad["actions"][0]["outputIds"].append(paths[proof]))
        else:
            refused(lambda bad,i=index: append_input(bad,i,proof))
            refused(lambda bad,i=index: before_root(bad,i,["--antt",named]))
        # Every producer's own exact output may occur only once as --output.
        if step=="contracts":
            primary=str(directory/name)
            for path in (primary,primary+".below",primary+".records",primary+".layouts"):
                refused(lambda bad,i=index,p=path: append_input(bad,i,p))
                refused(lambda bad,i=index,p=path: bad["actions"][i]["outputIds"].remove(paths[p]))
                refused(lambda bad,i=index,p=path: bad["actions"][i]["outputIds"].append(paths[p]))
            for option in ([],["--contracts"],["--output"],["--spec"]):
                refused(lambda bad,i=index,p=primary,o=option: before_root(bad,i,o+[p]))
        for path,owner in external_contract_specs(directory,repo,crate,step).items():
            side=".layouts" if step=="typing" else ".below"
            refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            refused(lambda bad,i=index,p=path,s=side: remove_input(bad,i,p+s))
            refused(lambda bad,i=index,p=path,s=side: omit_contract(bad,i,p,s))
            refused(lambda bad,i=index,p=path: before_root(bad,i,[p]))
            refused(lambda bad,i=index,p=path: before_root(bad,i,["--contracts",p]))
            refused(lambda bad,i=index,p=path: before_root(bad,i,["--contracts="+p]))
            refused(lambda bad,i=index,p=path: change_selector(bad,i,p,"--interface"))
            refused(lambda bad,i=index,p=path: append_input(bad,i,p+".records"))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
            refused(lambda bad,p=path: producer(bad,p).__setitem__("targetId",graph["actions"][0]["targetId"]))
            refused(lambda bad,p=path,s=side: move_side(bad,p+s,compiler))
        if name in expected_local:
            for local_name in expected_local[name]:
                path=str(directory/local_name)
                refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
            primary=str(directory/next(value for value in expected_local[name] if value in local_names))
            refused(lambda bad,i=index,p=primary: before_root(bad,i,["--contracts",p]))
        elif step!="contracts":
            for local_name in local_names:
                for side in ("",".below",".records",".layouts"):
                    refused(lambda bad,i=index,p=str(directory/local_name)+side: append_input(bad,i,p))
    # Detached main/test/theorem and verdict links are rejected independently.
    for consumer,dependency in (("atuin_postgres_records.typing","atuin_postgres_records.theorem"),
        ("read_test_harness.verdict","atuin_postgres_records.tests.linked-theorem"),
        ("read_test_harness.verdict","read_test_harness.theorem"),
        ("read_fixture.verdict","atuin_postgres_records.typing"),
        ("read_fixture.verdict","read_fixture.theorem")):
        index=indices[consumer]
        path=str(directory/dependency)
        refused(lambda bad,i=index,p=path: remove_input(bad,i,p))
        refused(lambda bad,i=index,p=path: params(bad,i).remove(p))

    # Actual pinned compiler/hash/checked logic producer identities, including
    # their declared source and parent inputs, not merely consumer path words.
    for witness in makers:
        path=witness["path"]
        refused(lambda bad,p=path: producer(bad,p).__setitem__("mnemonic","FileWrite"))
        refused(lambda bad,p=path: producer(bad,p).__setitem__("targetId",graph["actions"][0]["targetId"]))
        refused(lambda bad,p=path: producer(bad,p)["outputIds"].append(paths[p]))
        refused(lambda bad,p=path: ambiguous(bad,p))
        for dependency in witness["declared_inputs"]:
            def remove_maker_input(bad,p=path,d=dependency):
                action=producer(bad,p)
                for dep in bad["depSetOfFiles"]:
                    identifier=paths[d]
                    # Two-level parent + child used by the finite fixture.
                    own=action["inputDepSetIds"][0]
                    if dep["id"] in (own,own-1) and identifier in dep["directArtifactIds"]:
                        dep["directArtifactIds"].remove(identifier)
                        return
                raise ValueError("fixture maker input missing")
            refused(remove_maker_input)
    for path in ("external/rattle+/build/rattle","external/rattle+/bazel/hash_library.sh"):
        refused(lambda bad,p=path: bad["actions"][0]["outputIds"].append(paths[p]))
        refused(lambda bad,p=path: ambiguous(bad,p))
    for name in ("checked_logic","checked_linux_logic"):
        path=str(logic/name)
        refused(lambda bad,p=path: producer(bad,p)["arguments"].append("--axiom"))
        refused(lambda bad,p=path: producer(bad,p)["arguments"].append("--unproved=bad"))
    refused(lambda bad: bad["actions"].append(copy.deepcopy(bad["actions"][0])))
    refused(lambda bad: bad["actions"][0]["paramFiles"].append(copy.deepcopy(bad["actions"][0]["paramFiles"][0])))
    print("Finite scoped proof graph controls rejected",controls,"malformed graphs",flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--proof-graph",type=Path)
    group.add_argument("--graph-fixtures",action="store_true")
    parser.add_argument("--proof-report",type=Path)
    args=parser.parse_args()
    if (args.proof_graph is None)!=(args.proof_report is None):
        parser.error("--proof-graph and --proof-report must be used together")
    if args.proof_graph is not None:
        check_graph(args.proof_graph,args.proof_report)
    else:
        check_graph_fixtures()
