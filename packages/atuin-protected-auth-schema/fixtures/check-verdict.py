# Adapted from Fang's Apache-2.0 exact action graph verifier; see
# packages/atuin-native-migrations/LICENSE-FANG-FIXTURE.
"""Hosted-only exact native protected schema proof graph and sanitized evidence."""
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
    "atuin_protected_auth_schema.theorem": ("//:atuin_protected_auth_schema", "RattleTheorem", "theorem", "atuin_protected_auth_schema", False),
    "atuin_protected_auth_schema.tests.theorem": ("//:atuin_protected_auth_schema.tests", "RattleTheorem", "theorem", "atuin_protected_auth_schema", True),
    "atuin_protected_auth_schema.tests.linked-theorem": ("//:atuin_protected_auth_schema.tests", "RattleTheorem", "theorem", "atuin_protected_auth_schema", True),
    "atuin_protected_auth_schema.typing": ("//:atuin_protected_auth_schema", "RattleTyping", "typing", "atuin_protected_auth_schema", False),
    "protected_schema_test_harness.theorem": ("//:protected_schema_test_harness", "RattleTheorem",
                                     "theorem", "protected_schema_test_harness", False),
    "protected_schema_test_harness.verdict": ("//:protected_schema_test_harness", "RattleVerdict",
                                     "verdict", "protected_schema_test_harness", False),
    "atuin_protected_auth_schema.tests.contracts": ("//:atuin_protected_auth_schema.tests", "RattleContracts", "contracts", "atuin_protected_auth_schema", True),
    "protected_schema_fixture.theorem": ("//:protected_schema_fixture", "RattleTheorem", "theorem", "protected_schema_fixture", False),
    "protected_schema_fixture.verdict": ("//:protected_schema_fixture", "RattleVerdict", "verdict", "protected_schema_fixture", False),
}


def check_graph_data(graph, stock=False, emit=True):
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
    directory = Path(selected["protected_schema_test_harness.verdict"][2]).parent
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

    def exact_source(action, path):
        # A checked source is an original file, not a generated output or
        # a second artifact with the same spelling detached from the source.
        identifier = exact_input(action, path)
        same_path = {value for value in artifacts if artifact_path(value) == path}
        produced = {int(value) for item in graph["actions"] for value in item.get("outputIds", [])}
        if same_path != {identifier} or identifier in produced:
            raise AssertionError("ambiguous or generated source input " + path)
        return identifier

    def schema_sources(tests):
        shared = ("src/lib.rt", "src/policy.rt", "src/catalog.rt", "src/snapshot.rt")
        return shared + (("src/tests.rt", "src/catalog_tests.rt") if tests else ())

    def require_produced_input(consumer, producer, argv):
        action, _, _ = selected[consumer]
        _, identifier, path = selected[producer]
        actual = {value for value in input_ids(action) if Path(artifact_path(value)).name == producer}
        named = [arg for arg in argv if Path(arg).name == producer]
        if actual != {identifier} or named != [path]:
            raise AssertionError("missing, competing or detached proof input " + producer)
        return path, identifier

    commands, command_inputs = {}, {}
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
            if crate == "atuin_protected_auth_schema":
                # This package proof file must be named once and the
                # production policy and root must be declared inputs.
                proof = "proofs/Lib.antt"
                named = [value for value in required_values(argv, "--antt")
                         if value.split("=", 1)[0] == "Lib.antt"]
                if named != ["Lib.antt=" + proof] or flag_value(argv, "--untracked") != "src/lib.rt":
                    raise AssertionError("wrong protected schema proof file or root source")
                for path in (proof,) + schema_sources(tests):
                    actual_inputs[path] = exact_source(action, path)
            else:
                root = ("tests/backend.rt" if crate == "protected_schema_fixture" else
                        "external/" + executable.parent.name + "/bazel/harness/plain.rt")
                if flag_value(argv, "--untracked") != root:
                    raise AssertionError("wrong native program root source")
                actual_inputs[root] = exact_input(action, root)
        elif step == "contracts":
            # The pinned shared/test contracts action reads sources and specs.
            # Unlike the theorem, it need not name proofs/Lib.antt.
            if flag_value(argv, "--untracked") != "src/lib.rt":
                raise AssertionError("wrong protected schema test contracts root source")
            for path in schema_sources(tests):
                actual_inputs[path] = exact_source(action, path)
        command_inputs[name] = actual_inputs

    # These four named actions must share the same single original flow
    # source artifact ID, not merely a matching basename in one theorem.
    # This is scoped proof-source association, not a full native publish
    # graph or executable byte provenance assertion.
    snapshot_roles = ("atuin_protected_auth_schema.theorem", "atuin_protected_auth_schema.tests.theorem",
                  "atuin_protected_auth_schema.tests.linked-theorem", "atuin_protected_auth_schema.tests.contracts")
    snapshot_ids = {command_inputs[name]["src/snapshot.rt"] for name in snapshot_roles}
    if len(snapshot_ids) != 1:
        raise AssertionError("detached flow source association across proof roles")

    for consumer, producer in (("atuin_protected_auth_schema.typing", "atuin_protected_auth_schema.theorem"),
                               ("protected_schema_test_harness.verdict", "atuin_protected_auth_schema.tests.linked-theorem"),
                               ("protected_schema_test_harness.verdict", "protected_schema_test_harness.theorem"),
                               ("atuin_protected_auth_schema.tests.linked-theorem", "atuin_protected_auth_schema.tests.contracts"),
                               ("protected_schema_fixture.verdict", "atuin_protected_auth_schema.typing"),
                               ("protected_schema_fixture.verdict", "protected_schema_fixture.theorem")):
        path, identifier = require_produced_input(consumer, producer, commands[consumer])
        command_inputs[consumer][path] = identifier
    # A linked theorem includes the test crate's own contracts (and their
    # records); the separate nonlinked theorem does not. Bind that distinction
    # to the actual contracts producer, not just the linked output's name.
    _, contracts_id, contracts_path = selected["atuin_protected_auth_schema.tests.contracts"]
    linked = commands["atuin_protected_auth_schema.tests.linked-theorem"]
    unlinked = commands["atuin_protected_auth_schema.tests.theorem"]
    if (required_values(linked, "--contracts").count(contracts_path) != 1
            or contracts_id in input_ids(selected["atuin_protected_auth_schema.tests.theorem"][0])
            or any(Path(artifact_path(value)).name == "atuin_protected_auth_schema.tests.contracts"
                   for value in input_ids(selected["atuin_protected_auth_schema.tests.theorem"][0]))
            or any(Path(arg).name == "atuin_protected_auth_schema.tests.contracts" for arg in unlinked)):
        raise AssertionError("test theorem did not preserve the linked-only own contracts input")
    stock_record=None
    if stock:
        # The independent fixture consumes the *real original stock*
        # library typing, not just its similarly named source/module.
        module="atuin_postgres_schema+"
        prefix=str(directory / "external" / module / "atuin_postgres_schema")
        required_owner="@@" + module + "//:atuin_postgres_schema"
        original="external/" + module + "/"
        stock_selected={}
        for role,mnemonic in (("theorem","RattleTheorem"),("typing","RattleTyping")):
            path=prefix+"."+role
            claims=[(act,int(i)) for act in graph["actions"] for i in act.get("outputIds",[])
                    if artifact_path(i)==path]
            if len(claims)!=1:
                raise AssertionError("missing or competing exact stock producer")
            act,identifier=claims[0]
            args=expand_args(act)
            if targets[int(act["targetId"])]["label"]!=required_owner or act["mnemonic"]!=mnemonic:
                raise AssertionError("wrong stock producer owner")
            if (args[1]!=role or flag_value(args,"--crate-name")!="atuin_postgres_schema"
                    or flag_value(args,"--output")!=path or "--tests" in args):
                raise AssertionError("wrong stock theorem/typing command")
            for flag in ("--unproved-module","--if-io-tests","--sliced","--axiom","--fallback","--no-fallback","--tests"):
                reject_selector(args,flag)
            compiler=commands["atuin_protected_auth_schema.theorem"][0]
            logic=str(Path(compiler).parent/"bazel")
            if args[0]!=compiler or exact_input(act,compiler)!=command_inputs["atuin_protected_auth_schema.theorem"][compiler]:
                raise AssertionError("detached stock compiler")
            for flag,suffix in (("--checked-logic","checked_logic"),("--logic-hashes","logic.hashes")):
                path_input=logic+"/"+suffix
                if flag_value(args,flag)!=path_input or exact_input(act,path_input)!=command_inputs["atuin_protected_auth_schema.theorem"][path_input]:
                    raise AssertionError("detached stock logic input")
            stock_selected[role]=(act,identifier,path,args)
        theorem,theorem_id,theorem_path,theorem_args=stock_selected["theorem"]
        typing,typing_id,typing_path,typing_args=stock_selected["typing"]
        proof=original+"proofs/Lib.antt"
        if flag_value(theorem_args,"--untracked")!=original+"src/lib.rt" or [
            x for x in required_values(theorem_args,"--antt") if x.split("=",1)[0]=="Lib.antt"]!=["Lib.antt="+proof]:
            raise AssertionError("wrong original stock theorem root")
        stock_inputs={p:exact_source(theorem,p) for p in (proof,*(original+"src/"+n+".rt" for n in
            ("lib","policy","ledger","catalog","history_catalog")))}
        if exact_input(typing,theorem_path)!=theorem_id or typing_args.count(theorem_path)!=1:
            raise AssertionError("detached stock theorem input")
        fixture=selected["protected_schema_fixture.verdict"][0]
        if exact_input(fixture,typing_path)!=typing_id or commands["protected_schema_fixture.verdict"].count(typing_path)!=1:
            raise AssertionError("detached stock fixture typing")
        stock_record={"theorem":theorem_id,"typing":typing_id,"source_ids":stock_inputs,
            "fixture_verdict_id":selected["protected_schema_fixture.verdict"][1],
            "theorem_path":theorem_path,"typing_path":typing_path}
    records = []
    for name, argv in commands.items():
        owner, mnemonic, step, crate, tests = CLAIMS[name]
        record = {"owner": owner, "mnemonic": mnemonic, "step": step, "crate": crate, "tests": tests,
                  "output": selected[name][2], "output_id": selected[name][1],
                  "argument_count": len(argv),
                  "expanded_arguments_sha256": hashlib.sha256(
                      json.dumps(argv, separators=(",", ":")).encode()).hexdigest(),
                  "actual_checked_input_paths_and_ids": command_inputs[name]}
        if name in ("atuin_protected_auth_schema.tests.theorem", "atuin_protected_auth_schema.tests.linked-theorem"):
            record["consumes_own_test_contracts"] = name == "atuin_protected_auth_schema.tests.linked-theorem"
        if step == "verdict":
            record.update(explicit_no_fallback=True, explicit_axioms=[], declared_axiom_ledger=False)
        records.append(record)
        if emit: print(json.dumps(record, sort_keys=True), flush=True)
    if emit: print("Native protected schema test and independent fixture verdicts: explicit no fallback, no --axiom and no declared axiom ledger", flush=True)
    return (records,stock_record) if stock else records


def stock_controls(graph,record):
    # Corrupt actual graph associations, not a fictional positive graph.
    import copy
    def remove_input(identifier):
        bad=copy.deepcopy(graph)
        for group in bad["depSetOfFiles"]:
            group["directArtifactIds"]=[i for i in group.get("directArtifactIds",[]) if int(i)!=identifier]
        return bad
    variants=[remove_input(record[k]) for k in ("theorem","typing")]
    variants.append(remove_input(record["source_ids"]["external/atuin_postgres_schema+/src/catalog.rt"]))
    for bad in variants:
        try:check_graph_data(bad,stock=True,emit=False)
        except AssertionError:continue
        raise AssertionError("detached original stock graph input accepted")
    print("Exact original stock theorem/typing fixture association and three actual input detachment controls",flush=True)


def check_graph(path, report_path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    print("Raw action graph SHA256: " + digest, flush=True)
    graph=json.loads(raw)
    records,stock_record=check_graph_data(graph,stock=True)
    stock_controls(graph,stock_record)
    # Retain only validated relative paths, IDs, selected flags, hashes and
    # the exact association. Never upload the raw graph, argv, action env,
    # param files, filesystem paths outside the checked relative roots or
    # arbitrary process environment values.
    head, base = os.environ["AUTH_PROOF_HEAD"], os.environ.get("AUTH_PROOF_BASE", "")
    pin = os.environ["RATTLE_COMMIT"]
    if (not re.fullmatch(r"[0-9a-f]{40}", head)
            or (base and not re.fullmatch(r"[0-9a-f]{40}", base))
            or pin != "3237c1496bb7566637d2bacf51c67d8c984d4e56"):
        raise AssertionError("invalid pinned graph association")
    report = {"head_sha": head, "base_sha": base or None, "rattle_commit": pin,
              "bazel_version": "9.3.1", "raw_graph_sha256": digest, "checked_actions": records,
              "stock_binding":stock_record,"stock_graph_controls":3}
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
        if step == "theorem" and crate == "atuin_protected_auth_schema":
            args += ["--antt", "Lib.antt=proofs/Lib.antt",
                     "--untracked", "src/lib.rt"]
            paths += ["proofs/Lib.antt", "src/lib.rt",
                      "src/policy.rt", "src/catalog.rt", "src/snapshot.rt"]
            if tests:
                paths += ["src/tests.rt", "src/catalog_tests.rt"]
            if name == "atuin_protected_auth_schema.tests.linked-theorem":
                paths.append(directory + "atuin_protected_auth_schema.tests.contracts")
                args += ["--contracts", paths[-1]]
        elif step == "contracts":
            args += ["--untracked", "src/lib.rt"]
            paths += ["src/lib.rt", "src/policy.rt", "src/catalog.rt", "src/snapshot.rt",
                      "src/tests.rt", "src/catalog_tests.rt"]
        elif step == "theorem":
            root = "tests/backend.rt" if crate == "protected_schema_fixture" else "external/rattle+/bazel/harness/plain.rt"
            args += ["--untracked", root]
            paths.append(root)
        elif step == "typing":
            paths.append(directory + "atuin_protected_auth_schema.theorem")
            args.append(paths[-1])
        elif step == "verdict":
            args.append("--no-fallback")
            if crate == "protected_schema_fixture":
                consumed = [directory + "atuin_protected_auth_schema.typing", directory + "protected_schema_fixture.theorem"]
            else:
                consumed = [directory + "atuin_protected_auth_schema.tests.linked-theorem", directory + "protected_schema_test_harness.theorem"]
            paths += consumed
            args += consumed

        dep_id = len(graph["depSetOfFiles"]) + 1
        graph["depSetOfFiles"].append({"id": dep_id, "directArtifactIds": [artifact(path) for path in paths[1:]]})
        graph["depSetOfFiles"].append({"id": dep_id + 1, "directArtifactIds": [artifact(paths[0])],
                                      "transitiveDepSetIds": [dep_id]})
        nominal = output + ".params"
        graph["actions"].append({"targetId": owner_ids[owner], "mnemonic": mnemonic,
                                 "outputIds": [artifact(output), artifact(output + ".cache")],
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
    private_fixture["actions"][0]["paramFiles"][0]["arguments"] += ["--env", "atuin_protected_auth_schema/FIXTURE=" + marker]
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
        for path in ("src/lib.rt", "proofs/Lib.antt", "src/policy.rt", "src/catalog.rt", "src/snapshot.rt"):
            refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        if index != 0:
            for path in ("src/tests.rt", "src/catalog_tests.rt"):
                refused(lambda bad, i=index, p=path: remove_input(bad, i, p))
        refused(lambda bad, i=index: params(bad, i).__setitem__(
            params(bad, i).index("Lib.antt=proofs/Lib.antt"), "Lib.antt=detached/Lib.antt"))
    for index, path in ((3, "atuin_protected_auth_schema.theorem"), (5, "atuin_protected_auth_schema.tests.linked-theorem"),
                        (5, "protected_schema_test_harness.theorem"), (2, "atuin_protected_auth_schema.tests.contracts"),
                        (8, "atuin_protected_auth_schema.typing"), (8, "protected_schema_fixture.theorem")):
        refused(lambda bad, i=index, p=path: remove_input(bad, i, directory + p))
        refused(lambda bad, i=index, p=path: params(bad, i).remove(directory + p))
    own = directory + "atuin_protected_auth_schema.tests.contracts"
    refused(lambda bad: params(bad, 2).remove("--contracts"))
    refused(lambda bad: params(bad, 2).extend(["--contracts", own]))
    refused(lambda bad: params(bad, 1).extend(["--contracts", own]))
    refused(lambda bad: bad["depSetOfFiles"][2]["directArtifactIds"].append(paths[own]))
    for path in ("src/lib.rt", "src/policy.rt", "src/catalog.rt", "src/snapshot.rt", "src/tests.rt", "src/catalog_tests.rt"):
        refused(lambda bad, p=path: remove_input(bad, 6, p))

    def duplicate_source(bad, path):
        original = next(row for row in bad["artifacts"] if row["id"] == paths[path])
        bad["artifacts"].append({"id": max(row["id"] for row in bad["artifacts"]) + 1,
                                 "pathFragmentId": original["pathFragmentId"]})

    for path in ("src/catalog.rt", "src/snapshot.rt", "src/catalog_tests.rt"):
        refused(lambda bad, p=path: duplicate_source(bad, p))
        refused(lambda bad, p=path: bad["actions"][-1]["outputIds"].append(paths[p]))

    def rebind_snapshot_source(bad, index):
        duplicate_source(bad, "src/snapshot.rt")
        remove_input(bad, index, "src/snapshot.rt")
        bad["depSetOfFiles"][index * 2]["directArtifactIds"].append(bad["artifacts"][-1]["id"])

    # Each production/test/linked theorem or test contracts role must not
    # substitute another artifact with the original file's spelling.
    for index in (0, 1, 2, 6):
        refused(lambda bad, i=index: rebind_snapshot_source(bad, i))
    for index in (5, 8):
        refused(lambda bad, i=index: params(bad, i).remove("--no-fallback"))
        refused(lambda bad, i=index: params(bad, i).append("--no-fallback"))
        refused(lambda bad, i=index: params(bad, i).append("--no-fallback=bad"))
    refused(lambda bad: remove_input(bad, 7, "tests/backend.rt"))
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
