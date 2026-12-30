"""Exact selected ordinary owned-completion proof/native graph, hosted only.

Reuses the independently reviewed and separately byte-pinned standard logic
and source inventory checker; no existing package or workflow is modified.
The baseline verdict's pinned --baseline generator has no body hints and
does not take --no-fallback; the default verdict requires that exact option.
No raw graph arguments or output text leave the isolated runner.
"""
import copy
import re

STD = ("core", "os", "access", "global", "alloc", "heap", "std")
PROGRAMS = ("owned_completion", "owned_completion.baseline")
TESTS = tuple(name + "_test" for name in PROGRAMS)
POLICY = "owned_input_policy"
CODEC = "atuin_auth_codec"
RATTLE = "external/rattle+"
FANG = "external/fang+"
AUTH = "external/atuin_auth_codec+"
FANG_SRC = ("src/app.rt", "src/body_budget.rt", "src/body_reader.rt", "src/buffered_body.rt", "src/buffered_transport_tests.rt", "src/chunk_size.rt", "src/content_length.rt", "src/context.rt", "src/cors.rt", "src/cors/allow_origin.rt", "src/hpack.rt", "src/hpack_context.rt", "src/hpack_integer.rt", "src/hpack_table.rt", "src/html.rt", "src/http2_fields.rt", "src/http2_frame.rt", "src/http2_server.rt", "src/http2_server/closing.rt", "src/http2_session.rt", "src/http2_state.rt", "src/input_error.rt", "src/json.rt", "src/json_bounds.rt", "src/json_record.rt", "src/json_tree.rt", "src/lib.rt", "src/mime.rt", "src/pool.rt", "src/pool/completion.rt", "src/pool/extra_budget.rt", "src/pool/extra_budget/extra_policy.rt", "src/pool/extra_tests.rt", "src/pool/identity.rt", "src/protocol.rt", "src/protocol/chunk_data.rt", "src/protocol/framing.rt", "src/protocol/head_lines.rt", "src/protocol/multipart.rt", "src/readiness.rt", "src/referrer_policy.rt", "src/request_log.rt", "src/routing.rt", "src/server.rt", "src/stream.rt", "src/stream_tests.rt", "src/suspend.rt", "src/text_input.rt", "src/trusted_proxies.rt", "src/websocket.rt", "src/worker_policy.rt",)
FANG_SPECS = ("specs/Framing.antt", "specs/HeadLines.antt", "specs/Lib.antt")
FANG_PROOFS = ("proofs/Framing.antt", "proofs/HeadLines.antt",
               "proofs/Invariants.antt", "proofs/Lib.antt")
CODEC_SRC = ("src/flow.rt", "src/http.rt", "src/http_tests.rt", "src/lib.rt",
             "src/policy.rt", "src/tests.rt")
POLICY_SRC = ("src/lib.rt", "src/policy.rt")
LOCAL_PROGRAM = "tests/owned_completion.rt"
RATTLE_STEPS = {"RattleInterface", "RattleBodies", "RattleTestList",
                "RattleContracts", "RattleTheorem", "RattleTyping"}


def require(ok, reason):
    if not ok:
        raise AssertionError(reason)


def wrapper_bytes(target):
    require(target in PROGRAMS, "unknown exact program wrapper")
    # Pinned rattle/tests/defs.bzl _run_test_impl, with the exact default
    # status, no input/output/variables/signal and one ordinary loopback test.
    return ("#!/bin/sh\n\nulimit -s 8192 || exit\n" +
            target + " $TEST_TMPDIR < /dev/null > $TEST_TMPDIR/output\n" +
            "status=$?\necho \"exited with $status\"\n" +
            "[ $status = 0 ] && cmp /dev/null $TEST_TMPDIR/output\n").encode()


def checker(base, value):
    pairs = base.pairs

    class Checker(base.Checker):
        def __init__(self):
            self.graph = base.Graph(value)
            self.mode = "owned-local"
            roots = [p for p in self.graph.paths.values()
                     if p.endswith("/owned_completion.verdict")
                     and base.BUILD_PATH.fullmatch(p.rsplit("/", 1)[0])]
            require(len(roots) == 1, "wrong configured ordinary verdict root")
            self.directory = roots[0].rsplit("/", 1)[0]
            self.compiler = self.directory + "/" + RATTLE + "/rattle"
            self.records, self.roles, self.logic, self.std_sources = {}, {}, {}, {}
            self.checked = set()

        def add(self, role, owner, folder, direct, source, specs=(), proofs=(),
                root="src/lib.rt", tested=False, shared=False, standard=False):
            prefix = folder + "/" if folder else ""
            self.register(role, owner, folder, prefix + root, direct,
                          tuple(prefix + x for x in source),
                          tuple(prefix + x for x in proofs), tested=tested,
                          shared=shared, standard=standard)
            self.roles[role]["specs"] = tuple(prefix + x for x in specs)

        def dependencies(self, role):
            result = []
            for name in self.roles[role]["direct"]:
                for item in (*self.dependencies(name), name):
                    if item not in result:
                        result.append(item)
            return result

        def proof_opts(self, role, step, action, linked):
            r = self.roles[role]
            if r["standard"]:
                return super().proof_opts(role, step, action, linked)
            def named(flag, paths, folder):
                return pairs(flag, [(p.rsplit("/" + folder + "/", 1)[-1]).removeprefix(folder + "/")
                                    + "=" + p for p in paths])
            paths, words = [], []
            specs, proofs = list(r["specs"]), list(r["proofs"])
            if step == "contracts":
                paths, words = specs, named("--antt", specs, "specs")
            elif step == "theorem":
                paths, words = proofs, named("--antt", proofs, "proofs")
                if not r["shared"] and not linked:
                    paths = paths + specs
                    words += named("--spec", specs, "specs")
            for path in paths:
                self.graph.source(path)
            return words, paths

        def proof_role(self, role, step, linked=False):
            g, r = self.graph, self.roles[role]
            suffix = ".linked-theorem" if linked else "." + step
            sides = (".below", ".records", ".layouts", ".cache") if step == "contracts" else (".cache",)
            a, i = self.own(role, suffix, "RattleTheorem" if linked else "Rattle" + step.title(), sides)
            output = g.paths[i]
            hashfile, checked, roots, logic_sources = self.logic[False]
            below = self.dependencies(role)
            libs = [x for x in below if self.roles[x]["standard"]]
            selected = (libs if step == "contracts" else []) + ([role] if r["standard"] else [])
            words = [self.compiler, step, "--crate-name", role.split(".")[0]]
            if selected:
                words += ["--library-crates", ",".join(selected)]
            if r["tested"]:
                words += ["--tests"]
            words += ["--output", output, "--threads", "12", "--logic-hashes", hashfile,
                      *pairs("--logic", roots), "--checked-logic", checked]
            if r["standard"] and role in base.pins.STD_DEPTH and step in ("contracts", "theorem"):
                words += ["--max-type-depth", str(base.pins.STD_DEPTH[role])]
            inputs = {self.compiler, hashfile, checked} | logic_sources
            if step == "typing":
                paths = [self.out(x, ".contracts") for x in below]
                theorem = self.out(role, ".theorem")
                words += pairs("--contracts", paths) + [theorem]
                if r["standard"]:
                    words.append("--sliced")
                inputs.update([theorem, *paths, *(p + ".layouts" for p in paths)])
            else:
                sources = self.role_sources(role, a)
                rtis, rtcs = self.role_interfaces(role,
                            r["standard"] and role in base.pins.STD_CONST_EVAL)
                own = step == "theorem" and (r["shared"] or linked)
                direct = list(dict.fromkeys(libs + list(r["direct"]) + ([role] if own else [])))
                paths = [self.out(x, ".contracts") for x in direct]
                opts, antt = self.proof_opts(role, step, a, linked)
                words += pairs("--interface", rtis) + pairs("--codegen-interface", rtcs)
                words += pairs("--contracts", paths) + opts + ["--untracked", r["root"]]
                inputs.update([*sources, *rtis, *rtcs, *paths, *antt, *(p + ".below" for p in paths)])
                if own:
                    inputs.add(self.out(role, ".contracts.records"))
            g.exact(a, words, inputs, base.MALLOC)
            self.role_record(a, i)

        def register_all(self):
            for std in STD:
                folder = RATTLE + "/library/" + std
                self.add(std, "@@rattle+//library/" + std + ":" + std, folder,
                         base.pins.STD_DIRECT[std], (), shared=True, standard=True)
            for role, folder, direct, sources, specs, proofs, prefix in (
                    (POLICY, "", ("core", "std"), POLICY_SRC, (), ("proofs/Lib.antt",), "//:"),
                    ("fang", FANG, ("core", "std"), FANG_SRC, FANG_SPECS, FANG_PROOFS, "@@fang+//:"),
                    (CODEC, AUTH, ("core", "fang", "std"), CODEC_SRC, (), ("proofs/Lib.antt",),
                     "@@atuin_auth_codec+//:")):
                for tested in (False, True):
                    name = role + (".tests" if tested else "")
                    self.add(name, prefix + name, folder, direct, sources, specs, proofs,
                             shared=not tested, tested=tested)
            for program in PROGRAMS:
                for tested in (False, True):
                    role = program + (".tests" if tested else "")
                    self.add(role, "//:" + role, "", ("core", POLICY, CODEC, "fang", "std"),
                             (LOCAL_PROGRAM,), root=LOCAL_PROGRAM, tested=tested)

        def mandatory_roles(self):
            for std in STD:
                self.compile_role(std, "interface")
                self.compile_role(std, "bodies")
                self.proof_role(std, "contracts")
                self.proof_role(std, "theorem")
                self.optional_role(std, ".typing", lambda std=std: self.proof_role(std, "typing"))
            for role in (POLICY, "fang", CODEC):
                self.compile_role(role, "interface")
                self.compile_role(role, "bodies")
                self.proof_role(role, "contracts")
                self.proof_role(role, "theorem")
                self.proof_role(role, "typing")
                self.proof_role(role + ".tests", "theorem")
            for program in PROGRAMS:
                self.proof_role(program, "theorem")
                self.proof_role(program + ".tests", "theorem")
                if program == PROGRAMS[0]:
                    self.compile_role(program, "bodies")
            for role, r in self.roles.items():
                if r["standard"]:
                    continue
                for suffix, fn in (
                        (".rti", lambda role=role: self.compile_role(role, "interface")),
                        (".rtb", lambda role=role: self.compile_role(role, "bodies")),
                        (".test-list", lambda role=role: self.compile_role(role, "test-list")),
                        (".contracts", lambda role=role: self.proof_role(role, "contracts")),
                        (".theorem", lambda role=role: self.proof_role(role, "theorem")),
                        (".linked-theorem", lambda role=role: self.proof_role(role, "theorem", linked=True)),
                        (".typing", lambda role=role: self.proof_role(role, "typing"))):
                    if self.out(role, suffix) not in self.checked:
                        self.optional_role(role, suffix, fn)

        def program_verdict(self, role):
            g, r = self.graph, self.roles[role]
            a, i = self.own(role, ".verdict", "RattleVerdict", (".cache",))
            output = g.paths[i]
            hashfile, checked, roots, logic_sources = self.logic[True]
            below = self.dependencies(role)
            theorems = [self.out(x, ".theorem" if self.roles[x]["standard"] else ".typing")
                        for x in below] + [self.out(role, ".theorem")]
            baseline = role == PROGRAMS[1]
            bodies = [] if baseline else [self.out(x, ".rtb") for x in (*below, role)]
            # Pinned crate_name partitions the label at its first dot.
            words = [self.compiler, "verdict", "--crate-name", PROGRAMS[0], "--output", output,
                     "--threads", "12", "--logic-hashes", hashfile, *pairs("--logic", roots),
                     "--checked-logic", checked, "--baseline" if baseline else "--no-fallback",
                     *pairs("--bodies", bodies), *theorems]
            g.exact(a, words, {self.compiler, hashfile, checked, *logic_sources, *bodies, *theorems}, base.MALLOC)
            self.role_record(a, i)
            publish = self.out(role, "")
            pub, j = g.product(publish, r["owner"], "RattlePublish", [publish])
            require(int(pub["targetId"]) == int(a["targetId"]), "wrong same configured publisher")
            g.exact(pub, ["/bin/bash", "-c", 'cp "$1" "$2"', "", output, publish], [output], {})
            self.role_record(pub, j)
            require(not g.ids.get(output + ".axioms"), "unexpected declared own axiom ledger")
            wrapper = self.directory + "/" + role + "_test.sh"
            writer, k = g.product(wrapper, "//:" + role + "_test", "FileWrite", [wrapper])
            g.exact(writer, [], [], {})
            require(writer.get("isExecutable") is True and int(writer["primaryOutputId"]) == k and
                    writer.get("fileContents", "").encode() == wrapper_bytes(role),
                    "wrong exact generated ordinary test wrapper")
            self.role_record(writer, k)

        def run(self):
            self.bind_tools()
            self.register_all()
            self.mandatory_roles()
            for role in PROGRAMS:
                self.program_verdict(role)
            g = self.graph
            local = {r["owner"] for r in self.roles.values() if not r["standard"]}
            for action in g.actions:
                if g.owner(action) in local and action["mnemonic"] in RATTLE_STEPS:
                    require(all(g.paths[int(i)] in self.checked for i in action["outputIds"]),
                            "unbound local proof or compiler action")
            actual = {g.paths[int(i)] for a in g.actions if a["mnemonic"] == "RattleVerdict"
                      for i in a["outputIds"] if g.paths[int(i)].endswith(".verdict")}
            wanted = {self.out(x, ".verdict") for x in PROGRAMS}
            require(actual == wanted, "wrong exact two ordinary verdict inventory")
            return self

    return Checker().run()


def checked(base, value):
    c = checker(base, value)
    # Materialize all selected producer outputs actually needed for both
    # verdicts and the two separate scalar theorem owner roots. Do not
    # mistake declared-but-unused object/test actions for executed proof.
    g = c.graph
    roots = [c.out(x, ".verdict") for x in PROGRAMS]
    roots += [c.out(x, "") for x in PROGRAMS]
    roots += [c.directory + "/" + x + ".sh" for x in TESTS]
    roots += [c.out(POLICY, ".typing"), c.out(POLICY + ".tests", ".theorem")]
    roots += [c.out(x + ".tests", ".theorem") for x in ("fang", CODEC, *PROGRAMS)]
    selected, pending = set(), list(roots)
    while pending:
        path = pending.pop()
        if path in selected:
            continue
        selected.add(path)
        makers = g.makers.get(g.id(path), [])
        if not makers:
            continue
        require(len(makers) == 1, "competing selected producer")
        a = makers[0]
        if path in c.records:
            record = c.records[path]
        else:
            matches = [r for r in c.records.values() if path in r["outputs"]]
            require(len(matches) == 1, "unbound selected proof predecessor")
            record = matches[0]
        pending.extend(record["inputs"])
    # All selected regular proof products, including same producer siblings
    # which the next action may not individually consume.
    material = set()
    for path in selected:
        matches = [r for r in c.records.values() if path in r["outputs"]]
        for row in matches:
            material.update(set(row["outputs"]) - set(row["tree_outputs"]))
    runners = {}
    for target, test in zip(PROGRAMS, TESTS):
        path = c.directory.rsplit("/bin", 1)[0] + "/testlogs/" + test + "/test.log"
        i = g.id(path)
        makers = g.makers.get(i, [])
        require(len(makers) == 1 and g.owner(makers[0]) == "//:" + test and
                makers[0]["mnemonic"] == "TestRunner", "wrong same named test runner")
        runner = makers[0]
        requirements=runner.get("executionInfo",[])
        require(type(requirements) is list and all(type(x) is dict and set(x) in ({"key"},{"key","value"})
                and type(x["key"]) is str and type(x.get("value","")) is str for x in requirements)
                and len({x["key"] for x in requirements})==len(requirements) and not
                {"local","no-sandbox","requires-network"}.intersection(x["key"] for x in requirements),
                "wrong scoped test execution requirements")
        directory = path.rsplit("/", 1)[0]
        family = {g.id(directory + "/" + x) for x in ("test.log","test.xml","test.cache_status","test.outputs")}
        outputs = [int(x) for x in runner["outputIds"]]
        require(int(runner["primaryOutputId"]) == i and len(outputs)==len(family) and set(outputs)==family and
                {x for x in family if g.kinds[x]}=={g.id(directory+"/test.outputs")} and
                all(g.makers[x]==[runner] for x in family), "wrong exact named TestRunner output family")
        # Bazel may put the binary beneath its declared runfiles tree. Follow
        # the actual producer/input edges, not a basename search.
        first = set(g.inputs(runner))
        pending, seen = list(first), set()
        setup = "external/bazel_tools/tools/test/test-setup.sh"
        # Bazel 9.3.1 TestStrategy.expandedArgsFromAction: the Linux
        # setup callable path followed by the local root-relative wrapper
        # callable path. Coverage, run_under and test arguments are absent.
        wrapper_alias = "./" + test + ".sh"
        words = [setup, wrapper_alias]
        actual_words = g.args(runner)
        require(actual_words == words, "wrong exact named TestRunner argv")
        required = {g.id(c.out(target, "")), g.id(c.directory + "/" + test + ".sh"), g.source(setup)}
        while pending and not required <= seen:
            item = pending.pop()
            if item in seen:
                continue
            seen.add(item)
            require(len(seen) <= 100000, "test runner input closure bound")
            outputs = g.makers.get(item, [])
            require(len(outputs) <= 1, "competing test runner predecessor")
            if outputs:
                pending.extend(g.inputs(outputs[0]))
        require(required <= seen, "named test runner detached from exact executable or wrapper")
        runners[test] = {"owner": g.owner(runner), "id": i, "log": path,
                         "binary": c.out(target, ""), "wrapper": c.directory + "/" + test + ".sh",
                         "wrapper_alias": wrapper_alias, "test_setup": setup,
                         "argv_sha256": base.json_digest(actual_words),
                         "inputs_sha256": base.json_digest(sorted(g.paths[x] for x in first))}
    return {"directory": c.directory, "compiler": c.compiler,
            "records": c.records, "roots": sorted(roots),
            "selected": sorted(selected), "material": sorted(material),
            "native_targets": list(TESTS), "test_runners": runners,
            "verdict_modes": {"owned_completion": "default-no-fallback",
                              "owned_completion.baseline": "explicit-baseline"}}


def graph_controls(base, value, report):
    c = report["directory"]
    g = base.Graph(value)
    normal, baseline = (c + "/" + x + ".verdict" for x in PROGRAMS)
    policy = c + "/" + POLICY
    wrapper = c + "/" + TESTS[0] + ".sh"
    expected = normal + ".cache"

    def change_action(raw, path, edit):
        graph = base.Graph(raw)
        a = graph.makers[graph.id(path)][0]
        edit(raw, graph, a)

    def args(fn):
        def edit(raw, g, action):
            old = g.args(action)
            new = fn(old[:])
            require(old != new, "graph control made no change")
            action["arguments"], action["paramFiles"] = new, []
        return edit

    def inputs(remove):
        def edit(raw, g, action):
            selected = g.inputs(action)
            gone = g.id(remove)
            require(gone in selected, "graph control input absent")
            n = max(g.deps) + 1
            raw["depSetOfFiles"].append({"id": n, "directArtifactIds": sorted(selected - {gone})})
            action["inputDepSetIds"] = [n]
        return edit

    def kind(raw, graph, action):
        row = next(r for r in raw["artifacts"] if int(r["id"]) == graph.id(expected))
        require(row.get("isTreeArtifact") is True, "cache control missing tree")
        row["isTreeArtifact"] = False

    def wrapper_text(raw, g, action):
        action["fileContents"] += "\n"

    def wrapper_mode(raw,g,action):
        require(action.get("isExecutable") is True,"missing actual wrapper mode")
        action["isExecutable"]=False

    def runner_family(raw,g,action):
        require(len(action["outputIds"])==4,"wrong actual runner family anchor")
        action["outputIds"]=action["outputIds"][:-1]

    def change_token(old, new):
        def fn(words):
            require(words.count(old) == 1, "wrong graph control anchor")
            words[words.index(old)] = new
            return words
        return fn

    def runner_owner(raw, graph, action):
        alternate = "//:" + TESTS[1]
        wrong = [i for i in graph.targets if graph.targets[i] == alternate]
        require(len(wrong)==1 and int(action["targetId"]) != wrong[0], "wrong runner control anchor")
        action["targetId"] = wrong[0]

    def runner_network(raw,graph,action):
        action.setdefault("executionInfo",[]).append({"key":"requires-network","value":""})

    runner = report["test_runners"][TESTS[0]]["log"]
    baseline_runner = report["test_runners"][TESTS[1]]["log"]
    controls = [
        ("default-mode", normal, args(change_token("--no-fallback", "--baseline"))),
        ("baseline-mode", baseline, args(change_token("--baseline", "--no-fallback"))),
        ("proof-input-detached", normal, inputs(policy + ".typing")),
        ("baseline-proof-input-detached", baseline, inputs(policy + ".typing")),
        ("source-input-detached", policy + ".theorem", inputs("src/policy.rt")),
        ("test-owner-source-detached", policy + ".tests.theorem", inputs("src/policy.rt")),
        ("publisher-input-detached", c + "/" + PROGRAMS[0], inputs(normal)),
        ("baseline-publisher-input-detached", c + "/" + PROGRAMS[1], inputs(baseline)),
        ("cache-kind", normal, kind),
        ("wrapper-content", wrapper, wrapper_text),
        ("wrapper-mode", wrapper, wrapper_mode),
        ("wrong-test-runner-owner", runner, runner_owner),
        ("wrong-test-output-family", runner, runner_family),
        ("wrong-test-network-requirement", runner, runner_network),
        ("wrong-default-wrapper-argv", runner, args(change_token("./"+TESTS[0]+".sh","./"+TESTS[1]+".sh"))),
        ("wrong-baseline-wrapper-argv", baseline_runner, args(change_token("./"+TESTS[1]+".sh","./"+TESTS[0]+".sh"))),
        ("extra-default-test-argument", runner, args(lambda words: words+["fixture-extra"])),
        ("extra-baseline-test-argument", baseline_runner, args(lambda words: words+["fixture-extra"])),
        ("wrong-test-argv-order", runner, args(lambda words: list(reversed(words)))),
    ]
    accepted = []
    for name, path, edit in controls:
        raw = copy.deepcopy(value)
        change_action(raw, path, edit)
        try:
            checked(base, raw)
        except (AssertionError, KeyError, ValueError):
            accepted.append(name)
        else:
            raise AssertionError("corrupt scoped graph accepted")
    require(len(accepted) == len(controls) == 19, "wrong exact graph controls")
    require(checked(base, value) == report, "graph controls changed original")
    return accepted
