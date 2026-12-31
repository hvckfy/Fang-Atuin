# Adapted from Fang's Apache-2.0 native profile verdict verifier; see packages/atuin-native-migrations/LICENSE-FANG-FIXTURE and repository LICENSE.
"""Verify the exact native RattleVerdict producer and exact conditional secure configuration.

The pinned Bazel analysis graph supplies the real action owner, declared
outputs and command (including parameter files). A missing on-disk ledger
alone is not evidence. This checker is hosted-CI only.
"""
import hashlib
import json
from pathlib import Path
import sys

TARGETS = {
    "test": ("startup_test_harness", "atuin_secure_startup.tests.linked-theorem"),
    "binary": ("fang_atuin_secure", "atuin_secure_startup.typing"),
    "pool": ("pool_fixture", "atuin_secure_startup.typing"),
}
PRIVATE_READER = "fang_secrets::ffi::fang_secret_read_private"
AXIOM_SCOPES = [PRIVATE_READER, "fang_tls_openssl::ffi::*"]
TLS_IMPORTS = [
    "fang_tls_open", "fang_tls_read", "fang_tls_write", "fang_tls_close",
    "fang_crypto_sha256", "fang_crypto_hmac_sha256", "fang_crypto_pbkdf2_sha256",
    "fang_crypto_random_fill", "fang_crypto_cleanse", "fang_crypto_constant_time_eq",
]
APPROVED = [PRIVATE_READER, *("fang_tls_openssl::ffi::" + name for name in TLS_IMPORTS)]


def check(mode, path, ledger, evidence):
    owner_name, library_theorem = TARGETS[mode]
    raw = path.read_bytes()
    graph = json.loads(raw)
    actions = graph["actions"]
    if len(actions) != 1:
        raise AssertionError("expected exactly one native secure startup verdict action")
    action = actions[0]
    targets = {int(item["id"]): item["label"] for item in graph["targets"]}
    owner = targets[int(action["targetId"])]
    if owner != "//:" + owner_name or action["mnemonic"] != "RattleVerdict":
        raise AssertionError("unexpected verdict owner or mnemonic")

    fragments = {int(item["id"]): item for item in graph["pathFragments"]}
    artifacts = {int(item["id"]): int(item["pathFragmentId"])
                 for item in graph["artifacts"]}

    def artifact_path(identifier):
        parts, seen = [], set()
        fragment = artifacts[int(identifier)]
        while fragment:
            if fragment in seen:
                raise AssertionError("cyclic action output path")
            seen.add(fragment)
            item = fragments[fragment]
            parts.append(item["label"])
            fragment = int(item.get("parentId", 0))
        return "/".join(reversed(parts))

    dep_sets = {int(item["id"]): item for item in graph["depSetOfFiles"]}
    visited, stack, input_ids = set(), set(), set()
    def visit(identifier):
        identifier = int(identifier)
        if identifier in stack:
            raise AssertionError("cyclic verdict input dependency set")
        if identifier in visited:
            return
        stack.add(identifier)
        item = dep_sets[identifier]
        input_ids.update(int(value) for value in item.get("directArtifactIds", []))
        for value in item.get("transitiveDepSetIds", []):
            visit(value)
        stack.remove(identifier)
        visited.add(identifier)
    for value in action["inputDepSetIds"]:
        visit(value)
    actual_inputs = {artifact_path(value) for value in input_ids}
    if not actual_inputs:
        raise AssertionError("no declared verdict inputs")
    outputs = [artifact_path(identifier) for identifier in action["outputIds"]]
    verdicts = [output for output in outputs
                if Path(output).name == owner_name + ".verdict"]
    ledgers = [output for output in outputs if Path(output).name == owner_name + ".verdict.axioms"]
    if len(verdicts) != 1 or len(ledgers) != 1 or sum(output.endswith(".verdict.axioms") for output in outputs) != 1:
        raise AssertionError("unexpected conditional verdict outputs")
    if ledger.name != owner_name + ".verdict.axioms":
        raise AssertionError("wrong on-disk conditional ledger")
    lines = [line for line in ledger.read_text(encoding="utf-8").splitlines()
             if line.lstrip().startswith("axiom ")]
    expected_lines = [f"axiom {name}, of the symbol `{name.rsplit('::', 1)[1]}`" for name in APPROVED]
    if sorted(lines) != sorted(expected_lines):
        raise AssertionError("expected only the private reader and ten approved TLS adapter imports")

    params = {}
    for item in action.get("paramFiles", []):
        name = item["execPath"]
        if name in params:
            raise AssertionError("duplicate action parameter file")
        params[name] = item["arguments"]

    def expand(arguments, seen):
        for arg in arguments:
            if arg.startswith("@"):
                name = arg[1:]
                if name not in params or name in seen:
                    raise AssertionError("unresolved or cyclic action parameter file")
                yield from expand(params[name], seen | {name})
            else:
                yield arg

    arguments = list(expand(action["arguments"], set()))

    def flag_value(flag):
        if arguments.count(flag) != 1:
            raise AssertionError(f"missing or repeated verdict flag {flag}")
        index = arguments.index(flag) + 1
        if index >= len(arguments) or arguments[index].startswith("--"):
            raise AssertionError(f"missing value for verdict flag {flag}")
        return arguments[index]

    # Match the ordered BUILD list exactly, including duplicates and arity.
    scopes = []
    for i, word in enumerate(arguments):
        if word.startswith("--axiom"):
            if word != "--axiom" or i + 1 == len(arguments):
                raise AssertionError("malformed verdict axiom flag")
            scopes.append(arguments[i + 1])

    if (len(arguments) < 3 or Path(arguments[0]).name != "rattle"
            or arguments[1] != "verdict" or flag_value("--output") != verdicts[0]
            or arguments.count("--no-fallback") != 1
            or any(arg == "--fallback" or arg.startswith("--fallback=") for arg in arguments)
            or scopes != AXIOM_SCOPES):
        raise AssertionError("conditional verdict did not use exact approved axiom scope/no fallback")
    flag_value("--checked-logic")
    flag_value("--logic-hashes")
    flag_value("--image")
    # The aquery already selects an actual input artifact of the appropriate
    # library theorem. The conditional-binary rule uses a shared .crate
    # typing theorem. Confirm both exact theorem filenames in the expanded
    # verdict command: a different or detached theorem is insufficient.
    for expected in (library_theorem, owner_name + ".crate.typing"):
        if sum(Path(arg).name == expected for arg in arguments) != 1:
            raise AssertionError(f"missing or repeated exact verdict theorem {expected}")
        exact = next(arg for arg in arguments if Path(arg).name == expected)
        if exact not in actual_inputs:
            raise AssertionError("detached theorem argument")
    for flag in ("--checked-logic", "--logic-hashes", "--image"):
        if flag_value(flag) not in actual_inputs:
            raise AssertionError(f"detached proof-bearing argument {flag}")
    # Retain exact graph identities and proof-bearing argument associations,
    # never the generic action environment, complete argument list, or params.
    # All source paths are pinned public Bazel inputs; the fixture secrets do
    # not exist yet. Hash the original report/arguments and exact ledger.
    checked = {
        "raw_aquery_sha256": hashlib.sha256(raw).hexdigest(),
        "expanded_arguments_sha256": hashlib.sha256(json.dumps(arguments, separators=(",", ":")).encode()).hexdigest(),
        "ledger_sha256": hashlib.sha256(ledger.read_bytes()).hexdigest(),
        "owner": owner,
        "mnemonic": action["mnemonic"],
        "action": {key: action[key] for key in ("targetId", "mnemonic", "actionKey", "configurationId", "inputDepSetIds", "outputIds") if key in action},
        "target": next(item for item in graph["targets"] if int(item["id"]) == int(action["targetId"])),
        "declared_outputs": outputs,
        "theorem_arguments": [arg for arg in arguments if Path(arg).name in (library_theorem, owner_name + ".crate.typing")],
        "checked_flags": {"--axiom": scopes, **{key: flag_value(key) for key in
                          ("--output", "--checked-logic", "--logic-hashes", "--image")}},
        "explicit_no_fallback": True,
        "argument_count": len(arguments),
        "actual_input_count": len(actual_inputs),
        "graph_paths": {key: graph[key] for key in ("artifacts", "pathFragments", "depSetOfFiles") if key in graph},
        "exact_foreign_ledger_entries": sorted(lines),
    }
    evidence.write_text(json.dumps(checked, sort_keys=True, indent=2)+"\n", encoding="utf-8")
    print(f"{owner}: {action['mnemonic']} -> {verdicts[0]}; "
          f"checked {len(arguments)} command arguments, exact library/program theorem, "
          "no fallback, two exact axiom selectors and eleven exact foreign ledger entries", flush=True)

if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] not in TARGETS:
        raise SystemExit("usage: check_verdict.py test|binary|pool ACTION.json VERDICT.axioms EVIDENCE.json")
    check(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
