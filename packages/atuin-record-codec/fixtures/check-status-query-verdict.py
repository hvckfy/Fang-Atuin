# Adapted from Fang's Apache-2.0 exact action graph verifier; see
# packages/atuin-native-migrations/LICENSE-FANG-FIXTURE.
"""Hosted-only exact native record status/query codec proof graph and sanitized evidence."""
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
# the independent fixture consumes shared typing and its own theorem.
CLAIMS = {
    "atuin_record_codec.theorem": ("//:atuin_record_codec", "RattleTheorem", "theorem", "atuin_record_codec", False),
    "atuin_record_codec.tests.theorem": ("//:atuin_record_codec.tests", "RattleTheorem", "theorem", "atuin_record_codec", True),
    "atuin_record_codec.tests.linked-theorem": ("//:atuin_record_codec.tests", "RattleTheorem", "theorem", "atuin_record_codec", True),
    "atuin_record_codec.typing": ("//:atuin_record_codec", "RattleTyping", "typing", "atuin_record_codec", False),
    "record_test_harness.theorem": ("//:record_test_harness", "RattleTheorem",
                                     "theorem", "record_test_harness", False),
    "record_test_harness.verdict": ("//:record_test_harness", "RattleVerdict",
                                     "verdict", "record_test_harness", False),
    "atuin_record_codec.tests.contracts": ("//:atuin_record_codec.tests", "RattleContracts", "contracts", "atuin_record_codec", True),
    "status_query_fixture.theorem": ("//:status_query_fixture", "RattleTheorem", "theorem", "status_query_fixture", False),
    "status_query_fixture.verdict": ("//:status_query_fixture", "RattleVerdict", "verdict", "status_query_fixture", False),
    "atuin_record_codec.contracts": ("//:atuin_record_codec", "RattleContracts", "contracts", "atuin_record_codec", False),
}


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
    for action in graph["actions"]:
        for raw_id in action.get("outputIds", []):
            identifier = int(raw_id)
            path = artifact_path(identifier)
            name = Path(path).name
            if name in selected:
                selected[name].append((action, identifier, path))
    if any(len(entries) != 1 for entries in selected.values()):
        raise AssertionError("missing or competing exact proof output")
    selected = {name: entries[0] for name, entries in selected.items()}
    directory = Path(selected["record_test_harness.verdict"][2]).parent
    if (len(directory.parts) != 3 or directory.parts[0] != "bazel-out"
            or directory.parts[-1] != "bin" or not re.fullmatch(r"[A-Za-z0-9._+~-]+", directory.parts[1])):
        raise AssertionError("unexpected proof configuration output directory")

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

    def reject_selector(argv, flag):
        if any(arg == flag or arg.startswith(flag + "=") for arg in argv):
            raise AssertionError("unexpected proof selector " + flag)

    def exact_input(action, path):
        matched = {identifier for identifier in input_ids(action) if artifact_path(identifier) == path}
        if len(matched) != 1:
            raise AssertionError("missing or competing declared input " + path)
        return next(iter(matched))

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
                or matching[0][0] is not action or matching[0][1] not in outputs):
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
        logic = executable.parent / "bazel"
        for flag, path in (
                ("--checked-logic", logic / ("checked_linux_logic" if step == "verdict" else "checked_logic")),
                ("--logic-hashes", logic / ("linux_logic.hashes" if step == "verdict" else "logic.hashes"))):
            if flag_value(argv, flag) != str(path):
                raise AssertionError("wrong checked logic or hash input " + flag)
            actual_inputs[str(path)] = exact_input(action, str(path))

        if step == "theorem":
            if crate == "atuin_record_codec":
                # This package proof file must be named once and the
                # production policy and root must be declared inputs.
                proof = "proofs/Lib.antt"
                named = [value for value in required_values(argv, "--antt")
                         if value.split("=", 1)[0] == "Lib.antt"]
                if named != ["Lib.antt=" + proof] or flag_value(argv, "--untracked") != "src/lib.rt":
                    raise AssertionError("wrong record status/query codec proof file or root source")
                for path in (proof, "src/lib.rt", "src/policy.rt", "src/status_query.rt", "src/status_query_policy.rt"):
                    actual_inputs[path] = exact_input(action, path)
                if tests:
                    actual_inputs["src/status_query_tests.rt"] = exact_input(action, "src/status_query_tests.rt")
            else:
                root = ("tests/status_query_oracle.rt" if crate == "status_query_fixture" else
                        "external/" + executable.parent.name + "/bazel/harness/plain.rt")
                if flag_value(argv, "--untracked") != root:
                    raise AssertionError("wrong native program root source")
                actual_inputs[root] = exact_input(action, root)
                if crate == "status_query_fixture":
                    # The fixture directly imports JsonWriter from the same
                    # existing pinned Fang crate as the production codec.
                    # Rattle takes only direct dependencies' interfaces.
                    interfaces = required_values(argv, "--interface")
                    own = str(directory / "atuin_record_codec.rti")
                    fang_interfaces = [value for value in interfaces if re.fullmatch(
                        re.escape(str(directory)) + r"/external/fang(?:[+~][A-Za-z0-9._+~-]*)?/fang[.]rti",
                        value)]
                    if interfaces.count(own) != 1 or len(fang_interfaces) != 1:
                        raise AssertionError("missing or repeated direct fixture interface")
                    for path in (own, fang_interfaces[0]):
                        actual_inputs[path] = exact_input(action, path)
        elif step == "contracts":
            # The pinned shared/test contracts action reads sources and specs.
            # Unlike the theorem, it need not name proofs/Lib.antt.
            if flag_value(argv, "--untracked") != "src/lib.rt":
                raise AssertionError("wrong record status/query codec contracts root source")
            for path in ("src/lib.rt", "src/policy.rt", "src/status_query.rt", "src/status_query_policy.rt"):
                actual_inputs[path] = exact_input(action, path)
            if tests:
                actual_inputs["src/status_query_tests.rt"] = exact_input(action, "src/status_query_tests.rt")
            contract_outputs[name] = dict(contract_output(name, suffix)
                                          for suffix in (".below", ".records", ".layouts"))
        command_inputs[name] = actual_inputs

    for consumer, producer in (("atuin_record_codec.typing", "atuin_record_codec.theorem"),
                               ("record_test_harness.verdict", "atuin_record_codec.tests.linked-theorem"),
                               ("record_test_harness.verdict", "record_test_harness.theorem"),
                               ("atuin_record_codec.tests.linked-theorem", "atuin_record_codec.tests.contracts"),
                               ("status_query_fixture.verdict", "atuin_record_codec.typing"),
                               ("status_query_fixture.verdict", "status_query_fixture.theorem")):
        path, identifier = require_produced_input(consumer, producer, commands[consumer])
        command_inputs[consumer][path] = identifier
    # The pinned shared theorem and linked test theorem read their own
    # contracts, passed-on witness, and private records. Dependent program
    # theorems instead read only the direct dependency contract/passed-on
    # witness. These paths/IDs must come from the exact selected producer.
    for consumer, producer, own_records in (
            ("atuin_record_codec.theorem", "atuin_record_codec.contracts", True),
            ("atuin_record_codec.tests.linked-theorem", "atuin_record_codec.tests.contracts", True),
            ("record_test_harness.theorem", "atuin_record_codec.tests.contracts", False),
            ("status_query_fixture.theorem", "atuin_record_codec.contracts", False)):
        command_inputs[consumer].update(require_contract_input(
            consumer, producer, commands[consumer], own_records))

    # The nonlinked test theorem must not consume its own contracts or the
    # side outputs belonging to that producer.
    unlinked_name = "atuin_record_codec.tests.theorem"
    unlinked = commands[unlinked_name]
    unlinked_ids = input_ids(selected[unlinked_name][0])
    _, own_id, own_path = selected["atuin_record_codec.tests.contracts"]
    excluded = {own_path: own_id, **contract_outputs["atuin_record_codec.tests.contracts"]}
    excluded_names = {Path(path).name for path in excluded}
    if (set(excluded.values()) & unlinked_ids
            or any(Path(artifact_path(value)).name in excluded_names for value in unlinked_ids)
            or any(Path(arg).name in excluded_names for arg in unlinked)):
        raise AssertionError("nonlinked test theorem consumed its own contracts")
    records = []
    for name, argv in commands.items():
        owner, mnemonic, step, crate, tests = CLAIMS[name]
        record = {"owner": owner, "mnemonic": mnemonic, "step": step, "crate": crate, "tests": tests,
                  "output": selected[name][2], "output_id": selected[name][1],
                  "argument_count": len(argv),
                  "expanded_arguments_sha256": hashlib.sha256(
                      json.dumps(argv, separators=(",", ":")).encode()).hexdigest(),
                  "actual_checked_input_paths_and_ids": command_inputs[name]}
        if name in ("atuin_record_codec.tests.theorem", "atuin_record_codec.tests.linked-theorem"):
            record["consumes_own_test_contracts"] = name == "atuin_record_codec.tests.linked-theorem"
        if name in contract_outputs:
            record["actual_contract_side_output_paths_and_ids"] = contract_outputs[name]
        if step == "verdict":
            record.update(explicit_no_fallback=True, explicit_axioms=[], declared_axiom_ledger=False)
        records.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)
    print("Native record test and independent fixture verdicts: explicit no fallback, no --axiom and no declared axiom ledger", flush=True)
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
    head, base = os.environ["RECORD_PROOF_HEAD"], os.environ.get("RECORD_PROOF_BASE", "")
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
                "--checked-logic", checked, "--logic-hashes", hashes]
        paths = [compiler, checked, hashes]
        if tests:
            args.append("--tests")
        if step == "theorem" and crate == "atuin_record_codec":
            args += ["--antt", "Lib.antt=proofs/Lib.antt",
                     "--untracked", "src/lib.rt"]
            paths += ["proofs/Lib.antt", "src/lib.rt", "src/policy.rt",
                      "src/status_query.rt", "src/status_query_policy.rt"]
            if tests:
                paths.append("src/status_query_tests.rt")
            if name in ("atuin_record_codec.theorem", "atuin_record_codec.tests.linked-theorem"):
                owner_contract = (directory + "atuin_record_codec.contracts" if not tests else
                                  directory + "atuin_record_codec.tests.contracts")
                args += ["--contracts", owner_contract]
                paths += [owner_contract, owner_contract + ".below", owner_contract + ".records"]
        elif step == "contracts":
            args += ["--untracked", "src/lib.rt"]
            paths += ["src/lib.rt", "src/policy.rt", "src/status_query.rt",
                      "src/status_query_policy.rt"]
            if tests:
                paths.append("src/status_query_tests.rt")
        elif step == "theorem":
            root = "tests/status_query_oracle.rt" if crate == "status_query_fixture" else "external/rattle+/bazel/harness/plain.rt"
            args += ["--untracked", root]
            paths.append(root)
            if crate == "status_query_fixture":
                interfaces = [directory + "atuin_record_codec.rti", directory + "external/fang+/fang.rti"]
                for path in interfaces:
                    args += ["--interface", path]
                    paths.append(path)
            direct_contract = directory + ("atuin_record_codec.contracts" if crate == "status_query_fixture"
                                           else "atuin_record_codec.tests.contracts")
            args += ["--contracts", direct_contract]
            paths += [direct_contract, direct_contract + ".below"]
        elif step == "typing":
            paths.append(directory + "atuin_record_codec.theorem")
            args.append(paths[-1])
        elif step == "verdict":
            args.append("--no-fallback")
            if crate == "status_query_fixture":
                consumed = [directory + "atuin_record_codec.typing", directory + "status_query_fixture.theorem"]
            else:
                consumed = [directory + "atuin_record_codec.tests.linked-theorem", directory + "record_test_harness.theorem"]
            paths += consumed
            args += consumed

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
    return graph, by_path


def check_graph_fixtures():
    import copy

    graph, paths = graph_fixture()
    records = check_graph_data(graph)
    if len(records) != len(CLAIMS):
        raise AssertionError("missing finite graph evidence")
    # Arbitrary nonselected command and environment content must not enter
    # the retained record. Only actual checked paths/IDs and command hashes
    # are kept; this is a finite output-shape control, not a proof action.
    private_fixture = copy.deepcopy(graph)
    marker = "fixture-secret-not-an-actual-secret"
    private_fixture["actions"][0]["environmentVariables"] = [{"key": "TOKEN", "value": marker}]
    private_fixture["actions"][0]["paramFiles"][0]["arguments"] += ["--env", "atuin_record_codec/FIXTURE=" + marker]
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
        refused(lambda bad, i=index: bad["actions"][i]["outputIds"].pop())
        if tests:
            refused(lambda bad, i=index: params(bad, i).remove("--tests"))
        else:
            refused(lambda bad, i=index: params(bad, i).append("--tests"))
    for index in (0, 1, 2):
        for path in ("src/lib.rt", "proofs/Lib.antt", "src/policy.rt", "src/status_query.rt", "src/status_query_policy.rt"):
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        if index != 0:
            refused(lambda bad, i=index: remove_input(bad, i, "src/status_query_tests.rt"))
        refused(lambda bad, i=index: params(bad, i).__setitem__(
            params(bad, i).index("Lib.antt=proofs/Lib.antt"), "Lib.antt=detached/Lib.antt"))
    for index, path in ((3, "atuin_record_codec.theorem"), (5, "atuin_record_codec.tests.linked-theorem"),
                        (5, "record_test_harness.theorem"), (2, "atuin_record_codec.tests.contracts"),
                        (8, "atuin_record_codec.typing"), (8, "status_query_fixture.theorem")):
        refused(lambda bad, i=index, p=path: remove_input(bad, i, directory + p))
        refused(lambda bad, i=index, p=path: params(bad, i).remove(directory + p))
    # Actual producer and passed-on/record associations; each missing or
    # wrong named/declared input must fail independently.
    for index, name, own_records in (
        (0,"atuin_record_codec.contracts",True),
        (2,"atuin_record_codec.tests.contracts",True),
        (4,"atuin_record_codec.tests.contracts",False),
        (7,"atuin_record_codec.contracts",False),
    ):
        path = directory + name
        refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        refused(lambda bad, i=index, p=path: params(bad, i).__setitem__(params(bad, i).index(p), "detached/contracts"))
        refused(lambda bad, i=index, p=path: params(bad, i).extend(["--contracts", p]))
        for suffix in ((".below", ".records") if own_records else (".below",)):
            refused(lambda bad, i=index, p=path+suffix: remove_input(bad, i, p))
        if not own_records:
            refused(lambda bad, i=index, p=path+".records": bad["depSetOfFiles"][i*2]["directArtifactIds"].append(paths[p]))
    for index, name in ((6,"atuin_record_codec.tests.contracts"), (9,"atuin_record_codec.contracts")):
        path = directory + name
        for suffix in (".below", ".records", ".layouts"):
            refused(lambda bad, i=index, p=path+suffix: bad["actions"][i]["outputIds"].remove(paths[p]))
    own = directory + "atuin_record_codec.tests.contracts"
    refused(lambda bad: params(bad, 2).remove("--contracts"))
    refused(lambda bad: params(bad, 2).extend(["--contracts", own]))
    refused(lambda bad: params(bad, 1).extend(["--contracts", own]))
    refused(lambda bad: bad["depSetOfFiles"][2]["directArtifactIds"].append(paths[own]))
    for index in (6,9):
        for path in ("src/lib.rt", "src/policy.rt", "src/status_query.rt", "src/status_query_policy.rt"):
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
    refused(lambda bad: remove_input(bad, 6, "src/status_query_tests.rt"))
    for suffix in (".below", ".records", ".layouts"):
        refused(lambda bad, p=own+suffix: bad["depSetOfFiles"][2]["directArtifactIds"].append(paths[p]))
    for index in (5, 8):
        refused(lambda bad, i=index: params(bad, i).remove("--no-fallback"))
        refused(lambda bad, i=index: params(bad, i).append("--no-fallback"))
        refused(lambda bad, i=index: params(bad, i).append("--no-fallback=bad"))
    refused(lambda bad: remove_input(bad, 7, "tests/status_query_oracle.rt"))
    for path in (directory + "atuin_record_codec.rti", directory + "external/fang+/fang.rti"):
        refused(lambda bad, p=path: remove_input(bad, 7, p))
        refused(lambda bad, p=path: params(bad, 7).__setitem__(params(bad, 7).index(p), "detached/interface.rti"))
        refused(lambda bad, p=path: params(bad, 7).extend(["--interface", p]))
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
