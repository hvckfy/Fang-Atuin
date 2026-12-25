# Adapted from Fang's Apache-2.0 exact action graph verifier; see
# packages/atuin-native-migrations/LICENSE-FANG-FIXTURE.
"""Hosted-only exact root mount prefix proof and native command graph."""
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
# the actual command consumes shared typing and its own theorem.
CLAIMS = {
    "fang_atuin_core.theorem": ("//:fang_atuin_core", "RattleTheorem", "theorem", "fang_atuin_core", False),
    "fang_atuin_core.tests.theorem": ("//:fang_atuin_core.tests", "RattleTheorem", "theorem", "fang_atuin_core", True),
    "fang_atuin_core.tests.linked-theorem": ("//:fang_atuin_core.tests", "RattleTheorem", "theorem", "fang_atuin_core", True),
    "fang_atuin_core.typing": ("//:fang_atuin_core", "RattleTyping", "typing", "fang_atuin_core", False),
    "health_test_harness.theorem": ("//:health_test_harness", "RattleTheorem",
                                     "theorem", "health_test_harness", False),
    "health_test_harness.verdict": ("//:health_test_harness", "RattleVerdict",
                                     "verdict", "health_test_harness", False),
    "fang_atuin_core.tests.contracts": ("//:fang_atuin_core.tests", "RattleContracts", "contracts", "fang_atuin_core", True),
    "fang_atuin.theorem": ("//:fang_atuin", "RattleTheorem", "theorem", "fang_atuin", False),
    "fang_atuin.verdict": ("//:fang_atuin", "RattleVerdict", "verdict", "fang_atuin", False),
    "fang_atuin_core.contracts": ("//:fang_atuin_core", "RattleContracts", "contracts", "fang_atuin_core", False),
}


def interface_specs(directory, repo, crate, step):
    if step not in ("contracts", "theorem"):
        return []
    def standard(name):
        return (str(directory / "external" / repo / "library" / name / (name + ".rti")),
                "@@" + repo + "//library/" + name + ":" + name)
    core, std = standard("core"), standard("std")
    fang = (str(directory / "external/fang+/fang.rti"), "@@fang+//:fang")
    if crate == "fang_atuin_core":
        return [core, fang, std]
    if crate == "fang_atuin":
        return [core, (str(directory / "fang_atuin_core.rti"), "//:fang_atuin_core"), fang, std]
    if crate == "health_test_harness":
        return [core, (str(directory / "fang_atuin_core.tests.rti"), "//:fang_atuin_core.tests"), std]
    raise AssertionError("unexpected source interface crate")


def check_graph_data(graph):
    targets = indexed(graph["targets"])
    fragments = indexed(graph["pathFragments"])
    artifacts = indexed(graph["artifacts"])
    sets = indexed(graph["depSetOfFiles"])

    def artifact_path(identifier):
        fragment = int(artifacts[int(identifier)]["pathFragmentId"])
        parts, seen = [], set()
        while fragment:
            if fragment in seen:
                raise AssertionError("cyclic graph path")
            seen.add(fragment)
            item = fragments[fragment]
            parts.append(item["label"])
            fragment = int(item.get("parentId", 0))
        return "/".join(reversed(parts))

    def input_ids(action):
        seen, pending, result = set(), list(action.get("inputDepSetIds", [])), set()
        while pending:
            identifier = int(pending.pop())
            if identifier in seen:
                continue
            seen.add(identifier)
            group = sets[identifier]
            result.update(int(value) for value in group.get("directArtifactIds", []))
            pending.extend(group.get("transitiveDepSetIds", []))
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
    directory = Path(selected["health_test_harness.verdict"][2]).parent
    if (len(directory.parts) != 3 or directory.parts[0] != "bazel-out"
            or directory.parts[-1] != "bin" or not re.fullmatch(r"[A-Za-z0-9._+~-]+", directory.parts[1])):
        raise AssertionError("unexpected proof configuration output directory")
    for path in path_ids:
        if Path(path).name in ("health_test_harness.verdict.axioms", "fang_atuin.verdict.axioms"):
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
        for selector in ("--unproved-module", "--if-io-tests", "--sliced", "--axiom", "--fallback"):
            reject_selector(argv, selector)
        if step == "verdict":
            if argv.count("--no-fallback") != 1 or any(arg.startswith("--no-fallback=") for arg in argv):
                raise AssertionError("native verdict did not use explicit no-fallback")
        else:
            reject_selector(argv, "--no-fallback")
        roots = required_values(argv, "--logic")
        if not roots or len(roots) != len(set(roots)):
            raise AssertionError("missing or repeated named logic roots")
        root_names = set()
        for value in roots:
            root_name, separator, root_path = value.partition("=")
            parts = root_path.split("/")
            if (not separator or not re.fullmatch(r"[A-Za-z0-9._+~-]+", root_name)
                    or root_name in root_names or len(parts) < 3
                    or parts[:2] != ["external", executable.parent.name]
                    or any(not re.fullmatch(r"[A-Za-z0-9._+~-]+", part)
                           or part in (".", "..") for part in parts)):
                raise AssertionError("unexpected named logic root")
            root_names.add(root_name)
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
            if crate == "fang_atuin_core":
                # This package proof file must be named once and the
                # production policy and root must be declared inputs.
                proof = "proofs/Lib.antt"
                named = [value for value in required_values(argv, "--antt")
                         if value.split("=", 1)[0] == "Lib.antt"]
                if named != ["Lib.antt=" + proof]:
                    raise AssertionError("wrong mount prefix core proof file")
                exact_final_root(argv, "src/lib.rt")
                for path in (proof, "src/lib.rt", "src/path_policy.rt"):
                    actual_inputs[path] = exact_input(action, path, source=True)
                if tests:
                    actual_inputs["src/path_tests.rt"] = exact_input(action, "src/path_tests.rt", source=True)
            else:
                root = ("cmd/main.rt" if crate == "fang_atuin" else
                        "external/" + executable.parent.name + "/bazel/harness/plain.rt")
                exact_final_root(argv, root)
                actual_inputs[root] = exact_input(action, root, source=True)
        elif step == "contracts":
            # The pinned shared/test contracts action reads sources and specs.
            # Unlike the theorem, it need not name proofs/Lib.antt.
            exact_final_root(argv, "src/lib.rt")
            for path in ("src/lib.rt", "src/path_policy.rt"):
                actual_inputs[path] = exact_input(action, path, source=True)
            if tests:
                actual_inputs["src/path_tests.rt"] = exact_input(action, "src/path_tests.rt", source=True)
            contract_outputs[name] = dict(contract_output(name, suffix)
                                          for suffix in (".below", ".records", ".layouts"))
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

    for consumer, producer in (("fang_atuin_core.typing", "fang_atuin_core.theorem"),
                               ("health_test_harness.verdict", "fang_atuin_core.tests.linked-theorem"),
                               ("health_test_harness.verdict", "health_test_harness.theorem"),
                               ("fang_atuin_core.tests.linked-theorem", "fang_atuin_core.tests.contracts"),
                               ("fang_atuin.verdict", "fang_atuin_core.typing"),
                               ("fang_atuin.verdict", "fang_atuin.theorem")):
        path, identifier = require_produced_input(consumer, producer, commands[consumer])
        command_inputs[consumer][path] = identifier
    # The pinned shared theorem and linked test theorem read their own
    # contracts, passed-on witness, and private records. Dependent program
    # theorems instead read only the direct dependency contract/passed-on
    # witness. These paths/IDs must come from the exact selected producer.
    for consumer, producer, own_records in (
            ("fang_atuin_core.theorem", "fang_atuin_core.contracts", True),
            ("fang_atuin_core.tests.linked-theorem", "fang_atuin_core.tests.contracts", True),
            ("health_test_harness.theorem", "fang_atuin_core.tests.contracts", False),
            ("fang_atuin.theorem", "fang_atuin_core.contracts", False)):
        command_inputs[consumer].update(require_contract_input(
            consumer, producer, commands[consumer], own_records))

    local_contracts = ("fang_atuin_core.contracts", "fang_atuin_core.tests.contracts")
    reads = {
        "fang_atuin_core.theorem": (local_contracts[0], (".below", ".records")),
        "fang_atuin_core.tests.linked-theorem": (local_contracts[1], (".below", ".records")),
        "health_test_harness.theorem": (local_contracts[1], (".below",)),
        "fang_atuin.theorem": (local_contracts[0], (".below",)),
    }
    # The pinned Rattle library closure from std's actual BUILD deps:
    # std -> access, alloc, global, heap, os, implicit core; access -> os,
    # alloc -> global, heap -> access/os, every named non-core crate -> core.
    # No other library or similarly named producer is admitted.
    standard = ("core", "access", "alloc", "global", "heap", "os", "std")
    repo = Path(compiler_identity[0]).parent.name
    standard_paths = {
        str(directory / "external" / repo / "library" / crate / (crate + ".contracts")):
            "@@" + repo + "//library/" + crate + ":" + crate
        for crate in standard
    }
    fang_path = str(directory / "external/fang+/fang.contracts")
    fang_owner = "@@fang+//:fang"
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
        external = dict(standard_paths) if step in ("contracts", "theorem", "typing") else {}
        if crate in ("fang_atuin_core", "fang_atuin") and external:
            external[fang_path] = fang_owner
        own = reads.get(name)
        expected_primary = set(external)
        if own is not None:
            expected_primary.add(selected[own[0]][2])
        if set(names) != expected_primary:
            raise AssertionError("missing or unexpected pinned standard/Fang/local contract set")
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
                  "named_logic_roots_sha256": hashlib.sha256(json.dumps(
                      required_values(argv, "--logic"), separators=(",", ":")).encode()).hexdigest()}
        if name in ("fang_atuin_core.tests.theorem", "fang_atuin_core.tests.linked-theorem"):
            record["consumes_own_test_contracts"] = name == "fang_atuin_core.tests.linked-theorem"
        if name in contract_outputs:
            record["actual_contract_side_output_paths_and_ids"] = contract_outputs[name]
        if step == "verdict":
            record.update(explicit_no_fallback=True, explicit_axioms=[], declared_axiom_ledger=False)
        records.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)
    print("Native health test and actual command verdicts: explicit no fallback, no --axiom and no declared axiom ledger", flush=True)
    return records


def check_graph(path, report_path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    print("Raw action graph SHA256: " + digest, flush=True)
    records = check_graph_data(json.loads(raw))
    # Retain only validated relative paths, IDs, selected flags, hashes and
    # the exact association. Never upload the raw graph, argv, action env,
    # param files, filesystem paths outside the checked relative roots or
    # arbitrary process environment values.
    head, base = os.environ["PREFIX_PROOF_HEAD"], os.environ.get("PREFIX_PROOF_BASE", "")
    pin = os.environ["RATTLE_COMMIT"]
    if (not re.fullmatch(r"[0-9a-f]{40}", head)
            or (base and not re.fullmatch(r"[0-9a-f]{40}", base))
            or pin != "3237c1496bb7566637d2bacf51c67d8c984d4e56"):
        raise AssertionError("invalid pinned graph association")
    report = {"head_sha": head, "base_sha": base or None, "rattle_commit": pin,
              "bazel_version": "9.3.1", "raw_graph_sha256": digest, "checked_actions": records}
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def graph_fixture():
    # Finite checker controls, not evidence that Bazel emitted these actions.
    # Model the selected pinned actions, with shared artifact IDs, actual
    # paths, a parameter file and a transitive input dep-set.
    directory = "bazel-out/k8-fastbuild/bin/"
    compiler = directory + "external/rattle+/rattle"
    logic = directory + "external/rattle+/bazel/"
    graph = {"targets": [], "artifacts": [], "pathFragments": [], "depSetOfFiles": [], "actions": []}
    by_path = {}

    def artifact(path):
        if path not in by_path:
            identifier = len(graph["artifacts"]) + 1
            by_path[path] = identifier
            graph["artifacts"].append({"id": identifier, "pathFragmentId": identifier})
            graph["pathFragments"].append({"id": identifier, "label": path})
        return by_path[path]

    owner_ids = {}
    for name, (owner, mnemonic, step, crate, tests) in CLAIMS.items():
        if owner not in owner_ids:
            identifier = len(owner_ids) + 1
            owner_ids[owner] = identifier
            graph["targets"].append({"id": identifier, "label": owner})
        output = directory + name
        checked = logic + ("checked_linux_logic" if step == "verdict" else "checked_logic")
        hashes = logic + ("linux_logic.hashes" if step == "verdict" else "logic.hashes")
        args = [compiler, step, "--crate-name", crate, "--output", output,
                "--checked-logic", checked, "--logic-hashes", hashes,
                "--logic", "Rattle=external/rattle+/logic"]
        paths = [compiler, checked, hashes]
        local_contracts = []
        if tests:
            args.append("--tests")
        if step == "theorem" and crate == "fang_atuin_core":
            args += ["--antt", "Lib.antt=proofs/Lib.antt",
                     "--untracked", "src/lib.rt"]
            paths += ["proofs/Lib.antt", "src/lib.rt", "src/path_policy.rt"]
            if tests:
                paths.append("src/path_tests.rt")
            if name in ("fang_atuin_core.theorem", "fang_atuin_core.tests.linked-theorem"):
                owner_contract = (directory + "fang_atuin_core.contracts" if not tests else
                                  directory + "fang_atuin_core.tests.contracts")
                local_contracts.append(owner_contract)
                paths += [owner_contract, owner_contract + ".below", owner_contract + ".records"]
        elif step == "contracts":
            args += ["--untracked", "src/lib.rt"]
            paths += ["src/lib.rt", "src/path_policy.rt"]
            if tests:
                paths.append("src/path_tests.rt")
        elif step == "theorem":
            root = "cmd/main.rt" if crate == "fang_atuin" else "external/rattle+/bazel/harness/plain.rt"
            args += ["--untracked", root]
            paths.append(root)
            direct_contract = directory + ("fang_atuin_core.contracts" if crate == "fang_atuin"
                                           else "fang_atuin_core.tests.contracts")
            local_contracts.append(direct_contract)
            paths += [direct_contract, direct_contract + ".below"]
        elif step == "typing":
            paths.append(directory + "fang_atuin_core.theorem")
            args.append(paths[-1])
        elif step == "verdict":
            args.append("--no-fallback")
            if crate == "fang_atuin":
                consumed = [directory + "fang_atuin_core.typing", directory + "fang_atuin.theorem"]
            else:
                consumed = [directory + "fang_atuin_core.tests.linked-theorem", directory + "health_test_harness.theorem"]
            paths += consumed
            args += consumed

        for path, _ in interface_specs(Path(directory), "rattle+", crate, step):
            args += ["--interface", path]
            paths.append(path)
        # Model actual nonlocal contracts inputs and their producers as
        # well. No fixture relies on unnamed or fabricated inputs.
        if step != "verdict":
            standard = ("core", "access", "alloc", "global", "heap", "os", "std")
            for dependency in standard:
                path = directory + "external/rattle+/library/" + dependency + "/" + dependency + ".contracts"
                paths += [path, path + (".layouts" if step == "typing" else ".below")]
                args += ["--contracts", path]
            # The pinned source rules name the standard closure first,
            # direct nonstandard dependencies next, and the producer's
            # own contracts last for shared/linked theorems.
            if crate in ("fang_atuin", "health_test_harness"):
                for path in local_contracts:
                    args += ["--contracts", path]
            if crate in ("fang_atuin_core", "fang_atuin"):
                path = directory + "external/fang+/fang.contracts"
                paths += [path, path + (".layouts" if step == "typing" else ".below")]
                args += ["--contracts", path]
            if crate == "fang_atuin_core":
                for path in local_contracts:
                    args += ["--contracts", path]
        if "--antt" in args:
            position = args.index("--antt")
            proof_selection = args[position:position + 2]
            del args[position:position + 2]
            args += proof_selection
        if step == "typing":
            theorem = directory + "fang_atuin_core.theorem"
            args.remove(theorem)
            args.append(theorem)
        if "--untracked" in args:
            position = args.index("--untracked")
            final = args[position:position + 2]
            del args[position:position + 2]
            args += final
        dep_id = len(graph["depSetOfFiles"]) + 1
        graph["depSetOfFiles"].append({"id": dep_id, "directArtifactIds": [artifact(path) for path in paths[1:]]})
        graph["depSetOfFiles"].append({"id": dep_id + 1, "directArtifactIds": [artifact(paths[0])],
                                      "transitiveDepSetIds": [dep_id]})
        nominal = output + ".params"
        output_ids = [artifact(output), artifact(output + ".cache")]
        if step == "contracts":
            output_ids += [artifact(output + suffix) for suffix in (".below", ".records", ".layouts")]
        graph["actions"].append({"targetId": owner_ids[owner], "mnemonic": mnemonic,
                                 "outputIds": output_ids,
                                 "inputDepSetIds": [dep_id + 1], "arguments": [compiler, "@" + nominal],
                                 "paramFiles": [{"execPath": nominal, "arguments": args[1:]}]})
    outside = [("@@rattle+//library/" + crate + ":" + crate,
                "external/rattle+/library/" + crate + "/" + crate + ".contracts")
               for crate in ("core", "access", "alloc", "global", "heap", "os", "std")]
    outside.append(("@@fang+//:fang", "external/fang+/fang.contracts"))
    for owner, path in outside:
        owner_id = len(graph["targets"]) + 1
        graph["targets"].append({"id": owner_id, "label": owner})
        outputs = [artifact(directory + path + side)
                   for side in ("", ".below", ".records", ".layouts")]
        graph["actions"].append({"targetId": owner_id, "mnemonic": "RattleContracts",
                                 "outputIds": outputs})
    for crate in ("fang_atuin_core", "fang_atuin", "health_test_harness"):
        for path, owner in interface_specs(Path(directory), "rattle+", crate, "theorem"):
            identifier = artifact(path)
            if any(identifier in action["outputIds"] for action in graph["actions"]):
                continue
            target_id = next(item["id"] for item in graph["targets"] if item["label"] == owner)
            graph["actions"].append({"targetId": target_id, "mnemonic": "RattleInterface",
                                     "outputIds": [identifier]})
    return graph, by_path


def check_graph_fixtures():
    import copy

    graph, paths = graph_fixture()
    records = check_graph_data(graph)
    if len(records) != len(CLAIMS):
        raise AssertionError("missing finite graph evidence")
    # The independent finite role matrix distinguishes each producer's own
    # output from genuine inputs. All ten roles must report the expected
    # local contracts edges, including zero on the two producers.
    core = "fang_atuin_core.contracts"
    tests = "fang_atuin_core.tests.contracts"
    expected_local = {
        "fang_atuin_core.theorem": {core, core + ".below", core + ".records"},
        "fang_atuin_core.tests.theorem": set(),
        "fang_atuin_core.tests.linked-theorem": {tests, tests + ".below", tests + ".records"},
        "fang_atuin_core.typing": set(),
        "health_test_harness.theorem": {tests, tests + ".below"},
        "health_test_harness.verdict": set(),
        "fang_atuin_core.tests.contracts": set(),
        "fang_atuin.theorem": {core, core + ".below"},
        "fang_atuin.verdict": set(),
        "fang_atuin_core.contracts": set(),
    }
    for record in records:
        name = Path(record["output"]).name
        actual = {Path(path).name for path in record["actual_checked_input_paths_and_ids"]
                  if any(Path(path).name == local or Path(path).name.startswith(local + ".")
                         for local in (core, tests))}
        if actual != expected_local[name]:
            raise AssertionError("wrong finite local contracts input role")
        outputs = {Path(path).name for path in record.get("actual_contract_side_output_paths_and_ids", {})}
        expected_outputs = {name + suffix for suffix in (".below", ".records", ".layouts")} if name in (core, tests) else set()
        if outputs != expected_outputs:
            raise AssertionError("wrong finite local contracts side output role")
    # Arbitrary nonselected command and environment content must not enter
    # the retained record. Only actual checked paths/IDs and command hashes
    # are kept; this is a finite output-shape control, not a proof action.
    private_fixture = copy.deepcopy(graph)
    marker = "fixture-secret-not-an-actual-secret"
    private_fixture["actions"][0]["environmentVariables"] = [{"key": "TOKEN", "value": marker}]
    fixture_args = private_fixture["actions"][0]["paramFiles"][0]["arguments"]
    root_position = fixture_args.index("--untracked")
    fixture_args[root_position:root_position] = ["--env", "fang_atuin_core/FIXTURE=" + marker]
    serialized = json.dumps(check_graph_data(private_fixture))
    if marker in serialized or "environmentVariables" in serialized or "paramFiles" in serialized:
        raise AssertionError("unselected graph content escaped the scrubbed record")

    def refused(change):
        bad = copy.deepcopy(graph)
        change(bad)
        try:
            check_graph_data(bad)
        except AssertionError:
            return
        raise AssertionError("malformed proof graph accepted")

    def params(bad, index):
        return bad["actions"][index]["paramFiles"][0]["arguments"]

    def remove_input(bad, index, path):
        for dep in bad["depSetOfFiles"][index * 2:index * 2 + 2]:
            if paths[path] in dep["directArtifactIds"]:
                dep["directArtifactIds"].remove(paths[path])
                return
        raise ValueError("fixture input missing")

    directory = "bazel-out/k8-fastbuild/bin/"
    compiler = directory + "external/rattle+/rattle"
    logic = directory + "external/rattle+/bazel/"
    for index, (_, _, step, _, tests) in enumerate(CLAIMS.values()):
        for flag in ("--unproved-module", "--if-io-tests", "--sliced", "--axiom", "--fallback"):
            refused(lambda bad, i=index, f=flag: params(bad, i).extend([f]))
            refused(lambda bad, i=index, f=flag: params(bad, i).append(f + "=bad"))
        for path in (compiler, logic + ("checked_linux_logic" if step == "verdict" else "checked_logic"),
                     logic + ("linux_logic.hashes" if step == "verdict" else "logic.hashes")):
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        for flag in ("--crate-name", "--output", "--checked-logic", "--logic-hashes"):
            refused(lambda bad, i=index, f=flag: params(bad, i).__setitem__(
                params(bad, i).index(f) + 1, "wrong/detached"))
        refused(lambda bad, i=index: params(bad, i).remove("--logic"))
        refused(lambda bad, i=index: params(bad, i).extend(
            ["--logic", "Rattle=external/rattle+/logic"]))
        refused(lambda bad, i=index: params(bad, i).__setitem__(
            params(bad, i).index("--logic") + 1, "Rattle=external/other/logic"))
        refused(lambda bad, i=index: bad["actions"][i]["outputIds"].pop())
        if tests:
            refused(lambda bad, i=index: params(bad, i).remove("--tests"))
        else:
            refused(lambda bad, i=index: params(bad, i).append("--tests"))
    for index in (0, 1, 2):
        for path in ("src/lib.rt", "proofs/Lib.antt", "src/path_policy.rt"):
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        if index != 0:
            refused(lambda bad, i=index: remove_input(bad, i, "src/path_tests.rt"))
        refused(lambda bad, i=index: params(bad, i).__setitem__(
            params(bad, i).index("Lib.antt=proofs/Lib.antt"), "Lib.antt=detached/Lib.antt"))
    for index, path in ((3, "fang_atuin_core.theorem"), (5, "fang_atuin_core.tests.linked-theorem"),
                        (5, "health_test_harness.theorem"), (2, "fang_atuin_core.tests.contracts"),
                        (8, "fang_atuin_core.typing"), (8, "fang_atuin.theorem")):
        refused(lambda bad, i=index, p=path: remove_input(bad, i, directory + p))
        refused(lambda bad, i=index, p=path: params(bad, i).remove(directory + p))
    for index, name, own_records in (
        (0,"fang_atuin_core.contracts",True),
        (2,"fang_atuin_core.tests.contracts",True),
        (4,"fang_atuin_core.tests.contracts",False),
        (7,"fang_atuin_core.contracts",False),
    ):
        path = directory + name
        refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        refused(lambda bad, i=index, p=path: params(bad, i).__setitem__(params(bad, i).index(p), "detached/contracts"))
        refused(lambda bad, i=index, p=path: params(bad, i).extend(["--contracts", p]))
        for suffix in ((".below", ".records") if own_records else (".below",)):
            refused(lambda bad, i=index, p=path+suffix: remove_input(bad, i, p))
        if not own_records:
            refused(lambda bad, i=index, p=path+".records": bad["depSetOfFiles"][i*2]["directArtifactIds"].append(paths[p]))
    for index, name in ((6,"fang_atuin_core.tests.contracts"), (9,"fang_atuin_core.contracts")):
        path = directory + name
        for suffix in ("", ".below", ".records", ".layouts"):
            identifier = paths[path + suffix]
            refused(lambda bad, i=index, v=identifier: bad["actions"][i]["outputIds"].remove(v))
            refused(lambda bad, i=index, v=identifier: bad["actions"][i]["outputIds"].append(v))
            def move_output(bad, i=index, v=identifier):
                bad["actions"][i]["outputIds"].remove(v)
                bad["actions"][3]["outputIds"].append(v)
            refused(move_output)
    own = directory + "fang_atuin_core.tests.contracts"
    refused(lambda bad: params(bad, 2).remove("--contracts"))
    refused(lambda bad: params(bad, 2).extend(["--contracts", own]))
    refused(lambda bad: params(bad, 1).extend(["--contracts", own]))
    refused(lambda bad: bad["depSetOfFiles"][2]["directArtifactIds"].append(paths[own]))
    for index in (6,9):
        for path in ("src/lib.rt", "src/path_policy.rt"):
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
    refused(lambda bad: remove_input(bad, 6, "src/path_tests.rt"))
    for suffix in (".below", ".records", ".layouts"):
        refused(lambda bad, p=own+suffix: bad["depSetOfFiles"][2]["directArtifactIds"].append(paths[p]))
    for index in (5, 8):
        refused(lambda bad, i=index: params(bad, i).remove("--no-fallback"))
        refused(lambda bad, i=index: params(bad, i).append("--no-fallback"))
        refused(lambda bad, i=index: params(bad, i).append("--no-fallback=bad"))
    refused(lambda bad: remove_input(bad, 7, "cmd/main.rt"))
    def before_root(bad, index, words):
        args = params(bad, index)
        index = args.index("--untracked") if "--untracked" in args else len(args)
        args[index:index] = words

    def append_input(bad, index, path):
        if path not in paths:
            identifier = len(bad["artifacts"]) + 1
            fragment = len(bad["pathFragments"]) + 1
            bad["pathFragments"].append({"id": fragment, "label": path})
            bad["artifacts"].append({"id": identifier, "pathFragmentId": fragment})
        else:
            identifier = paths[path]
        bad["depSetOfFiles"][index * 2]["directArtifactIds"].append(identifier)

    # A contracts producer's legitimate output passes, but not a second
    # spelling of it as an input/argument or an invented dependency edge.
    for index, name in ((6, "fang_atuin_core.tests.contracts"), (9, "fang_atuin_core.contracts")):
        path = directory + name
        refused(lambda bad, i=index, p=path: before_root(bad, i, [p]))
        refused(lambda bad, i=index, p=path: before_root(bad, i, ["--contracts", p]))
        refused(lambda bad, i=index, p=path: before_root(bad, i, ["--output", p]))
        refused(lambda bad, i=index, p=path: before_root(bad, i, ["--spec", p]))
        refused(lambda bad, i=index, p=path: append_input(bad, i, p))
    for index, (_, _, step, crate, _) in enumerate(CLAIMS.values()):
        specs = interface_specs(Path(directory), "rattle+", crate, step)
        for path, owner in specs:
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
            refused(lambda bad, i=index, p=path: params(bad, i).__setitem__(
                params(bad, i).index(p), "detached/interface.rti"))
            refused(lambda bad, i=index, p=path: before_root(bad, i, ["--interface", p]))
            refused(lambda bad, i=index, p=path: before_root(bad, i, [p]))
            refused(lambda bad, i=index, p=path: before_root(bad, i, ["--spec", p]))
            def wrong_interface_producer(bad, p=path):
                action = next(a for a in bad["actions"] if paths[p] in a["outputIds"])
                action["mnemonic"] = "FileWrite"
            refused(wrong_interface_producer)
            def wrong_interface_owner(bad, p=path):
                action = next(a for a in bad["actions"] if paths[p] in a["outputIds"])
                action["targetId"] = graph["targets"][-3]["id"]
            refused(wrong_interface_owner)
        if specs:
            def reorder_interfaces(bad, i=index, first=specs[0][0], last=specs[-1][0]):
                args = params(bad, i)
                a, b = args.index(first), args.index(last)
                args[a], args[b] = args[b], args[a]
            refused(reorder_interfaces)
        refused(lambda bad, i=index: append_input(bad, i, directory + "other.rti"))
        refused(lambda bad, i=index: before_root(bad, i, ["--interface", directory + "other.rti"]))
        for suffix in (".cache", ".other"):
            extra = directory + "external/rattle+/library/core/core.contracts" + suffix
            refused(lambda bad, i=index, p=extra: append_input(bad, i, p))
            refused(lambda bad, i=index, p=extra: before_root(bad, i, [p]))
    for index, path in ((0, "fang_atuin_core.contracts"), (2, "fang_atuin_core.tests.contracts"),
                        (4, "fang_atuin_core.tests.contracts"), (7, "fang_atuin_core.contracts"),
                        (0, "external/rattle+/library/std/std.contracts"), (7, "external/fang+/fang.contracts")):
        path = directory + path
        def drop_named_contract(bad, i=index, p=path):
            arguments = params(bad, i)
            position = arguments.index(p)
            if arguments[position - 1] != "--contracts":
                raise ValueError("fixture contract flag missing")
            del arguments[position - 1:position + 1]
        refused(drop_named_contract)
        refused(lambda bad, i=index, p=path: params(bad, i).append("--contracts=" + p))
    # A legitimate dependency output with an undeclared argument is
    # already checked above; add a valid-looking unnamed actual input.
    def unnamed_external(bad):
        identifier = len(bad["artifacts"]) + 1
        fragment = len(bad["pathFragments"]) + 1
        bad["pathFragments"].append({"id": fragment, "label": directory + "external/fang+/other.contracts"})
        bad["artifacts"].append({"id": identifier, "pathFragmentId": fragment})
        bad["actions"][len(CLAIMS) + 7]["outputIds"].append(identifier)
        bad["depSetOfFiles"][0]["directArtifactIds"].append(identifier)
    refused(unnamed_external)
    fang_contract = directory + "external/fang+/fang.contracts"
    def omit_fang_contract(bad):
        arguments = params(bad, 0)
        position = arguments.index(fang_contract)
        del arguments[position - 1:position + 1]
        remove_input(bad, 0, fang_contract)
    refused(omit_fang_contract)
    for index in (0, 1, 2, 6, 7, 9):
        refused(lambda bad, i=index: remove_input(bad, i, fang_contract + ".below"))
        refused(lambda bad, i=index: bad["depSetOfFiles"][i * 2]["directArtifactIds"].append(
            paths[fang_contract + ".records"]))
    refused(lambda bad: remove_input(bad, 3, fang_contract + ".layouts"))
    refused(lambda bad: bad["actions"][len(CLAIMS) + 7]["outputIds"].remove(paths[fang_contract + ".below"]))
    refused(lambda bad: bad["actions"][len(CLAIMS) + 7].__setitem__("mnemonic", "FileWrite"))
    refused(lambda bad: bad["targets"][-1].__setitem__("label", "//:unrelated"))
    refused(lambda bad: bad["targets"][-1].__setitem__("label", "@@fang+//:unrelated"))
    core_contract = directory + "external/rattle+/library/core/core.contracts"
    standard_index = len(CLAIMS)
    standard_target = len(graph["targets"]) - 8
    refused(lambda bad: bad["targets"][standard_target].__setitem__(
        "label", "@@rattle+//library/core:unrelated"))
    def drop_core_contract_and_side(bad):
        arguments = params(bad, 0)
        position = arguments.index(core_contract)
        del arguments[position - 1:position + 1]
        remove_input(bad, 0, core_contract)
        remove_input(bad, 0, core_contract + ".below")
    refused(drop_core_contract_and_side)
    refused(lambda bad: remove_input(bad, 0, core_contract + ".below"))
    refused(lambda bad: remove_input(bad, 3, core_contract + ".layouts"))
    refused(lambda bad: bad["actions"][standard_index]["outputIds"].remove(
        paths[core_contract + ".below"]))
    def move_standard_side(bad):
        bad["actions"][standard_index]["outputIds"].remove(paths[core_contract + ".below"])
        bad["actions"][len(CLAIMS) + 7]["outputIds"].append(paths[core_contract + ".below"])
    refused(move_standard_side)
    refused(lambda bad: bad["depSetOfFiles"][0]["directArtifactIds"].append(paths[core_contract + ".records"]))
    refused(lambda bad: bad["depSetOfFiles"][0]["directArtifactIds"].append(paths[core_contract + ".layouts"]))
    # Bare or differently selected contract words on the typing action
    # isolate the argument check from source-root ordering controls.
    for path in (core_contract, fang_contract):
        refused(lambda bad, p=path: params(bad, 3).append(p))
        refused(lambda bad, p=path: params(bad, 3).extend(["--interface", p]))
        refused(lambda bad, p=path: params(bad, 3).extend(["--contracts", p]))
        def wrong_selector(bad, p=path):
            args = params(bad, 3)
            args[args.index(p) - 1] = "--interface"
        refused(wrong_selector)
    for index in (0, 1, 2, 4, 6, 7, 9):
        refused(lambda bad, i=index: params(bad, i).append("unexpected-after-root"))
        def misplaced_root(bad, i=index):
            args = params(bad, i)
            root = args[-2:]
            del args[-2:]
            args[1:1] = root
        refused(misplaced_root)
    refused(lambda bad: bad["depSetOfFiles"][2]["directArtifactIds"].append(
        paths[directory + "fang_atuin_core.contracts"]))
    refused(lambda bad: bad["depSetOfFiles"][4 * 2]["directArtifactIds"].append(
        paths[directory + "fang_atuin_core.tests.contracts.layouts"]))
    refused(lambda bad: params(bad, 1).extend(["--spec", "detached=untracked"]))
    refused(lambda bad: bad["actions"].append(copy.deepcopy(bad["actions"][0])))
    refused(lambda bad: bad["actions"][0]["paramFiles"].append(
        copy.deepcopy(bad["actions"][0]["paramFiles"][0])))
    refused(lambda bad: bad["targets"][0].__setitem__("label", "//:wrong"))
    print("Finite graph fixtures reject missing inputs, wrong selection, prohibited proof flags, and duplicate claims", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--proof-graph", type=Path)
    group.add_argument("--graph-fixtures", action="store_true")
    parser.add_argument("--proof-report", type=Path)
    args = parser.parse_args()
    if (args.proof_graph is None) != (args.proof_report is None):
        parser.error("--proof-graph and --proof-report must be used together")
    if args.proof_graph is not None:
        check_graph(args.proof_graph, args.proof_report)
    else:
        check_graph_fixtures()
