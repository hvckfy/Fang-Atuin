"""Hosted exact configured native record publication materialization evidence.

The existing strict graph checker selects the five proved verdict/publisher
edges. This consumer never fabricates a file or reads arbitrary cache data.
It requests only those exact outputs and verifies physical byte identity.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

TARGETS = ("read_test_harness", "read_fixture", "write_fixture", "reset_fixture",
           "prepared_consumer")
RATTLE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
DRIVER = "ba9374a4cc07d65de61f8b5d3fa1ba6a73e1d8b8"
DRIVER_TREE = "474640d90b3fd87a8463c6fb48fe722f437591c9"
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
MAX_REPORT = 32 * 1024 * 1024


class GateError(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise GateError(reason)


def open_regular(path, reason):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise GateError(reason) from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise GateError(reason)
    return os.fdopen(fd, "rb")


def bounded_file(path, maximum, reason):
    with open_regular(path, reason) as stream:
        raw = stream.read(maximum + 1)
    require(0 < len(raw) <= maximum, reason)
    return raw


def exact_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "duplicate graph JSON key")
            result[key] = value
        return result

    def constant(_):
        raise GateError("nonfinite graph JSON number")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def selected(report, head, base):
    require(isinstance(report, dict) and HEX40.fullmatch(head)
            and (base is None or HEX40.fullmatch(base))
            and report.get("head_sha") == head and report.get("base_sha") == base
            and report.get("rattle_commit") == RATTLE and report.get("bazel_version") == "9.3.1"
            and report.get("fang_postgres_commit") == DRIVER
            and report.get("fang_postgres_tree") == DRIVER_TREE
            and isinstance(report.get("raw_graph_sha256"), str)
            and HEX64.fullmatch(report["raw_graph_sha256"]),
            "wrong exact graph/run/driver identity")
    rows = report["checked_actions"]
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
            "invalid checked graph role inventory")
    verdicts = [row for row in rows if row.get("step") == "verdict"]
    require(len(verdicts) == len(TARGETS) and
            {row.get("crate") for row in verdicts} == set(TARGETS),
            "wrong exact native verdict inventory")
    by_name = {row["crate"]: row for row in verdicts}
    paths, seen, directory = {}, set(), None
    for target in TARGETS:
        row = by_name[target]
        require(row.get("owner") == "//:" + target and row.get("mnemonic") == "RattleVerdict"
                and row.get("tests") is False and row.get("explicit_no_fallback") is True
                and row.get("explicit_axioms") == [] and row.get("declared_axiom_ledger") is False,
                target + ": wrong proved verdict role")
        output = row.get("output")
        require(isinstance(output, str)
                and re.fullmatch(r"bazel-out/[A-Za-z0-9._+~-]+/bin/" + re.escape(target)
                                 + r"\.verdict", output) is not None,
                target + ": wrong configured verdict path")
        parent = Path(output).parent
        require(parent.parts[1] not in (".", "..") and (directory is None or parent == directory),
                target + ": competing configured publication directory")
        directory = parent
        pub = row.get("actual_native_publication")
        require(isinstance(pub, dict) and set(pub) == {"output", "output_id", "verdict", "verdict_id"}
                and pub["output"] == str(parent / target)
                and pub["verdict"] == output and pub["verdict_id"] == row.get("output_id"),
                target + ": wrong exact publisher-to-verdict edge")
        ids = (row["output_id"], pub["output_id"])
        require(all(type(i) is int and i > 0 and i not in seen for i in ids) and ids[0] != ids[1],
                target + ": competing verdict/publisher artifact IDs")
        seen.update(ids)
        paths[target] = (Path(pub["output"]), Path(output))
    return paths


def download_regex(paths):
    # Emit literal RE2 alternatives only after validating every actual
    # configured output path. No wildcard configuration or extra file.
    def literal(path):
        return "".join("\\" + ch if ch in r"\.^$*+?{}[]()|" else ch for ch in str(path))
    choices = [literal(path) for target in TARGETS for path in paths[target]]
    return "--remote_download_regex=^(" + "|".join(choices) + ")$"


def resolve(path, reason):
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise GateError(reason) from None


def witness(handle):
    st = os.fstat(handle.fileno())
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_mode


def require_alias(alias, declared, reason):
    require(alias.is_file() and not alias.is_symlink() and declared.is_file()
            and not declared.is_symlink() and alias.samefile(declared), reason)


def check_ledger(alias, declared, target):
    # Retain the prior empty-or-absent ledger requirement, now for both
    # the configured artifact and convenience alias in each snapshot.
    if alias.exists() or alias.is_symlink() or declared.exists() or declared.is_symlink():
        require_alias(alias, declared, target + ": invalid axioms ledger alias")
        with open_regular(declared, target + ": invalid axioms ledger") as stream:
            require(not stream.read(1), target + ": unexpected nonempty axioms ledger")


def compare_pair(root, paths, target):
    pub, verdict = (root / path for path in paths[target])
    pa, va = root / "bazel-bin" / target, root / "bazel-bin" / (target + ".verdict")
    require_alias(pa, pub, target + ": publication missing, linked or wrong configured alias")
    require_alias(va, verdict, target + ": verdict missing, linked or wrong configured alias")
    check_ledger(Path(str(va) + ".axioms"), Path(str(verdict) + ".axioms"), target)
    with open_regular(pub, target + ": invalid publication file") as published, \
         open_regular(verdict, target + ": invalid verdict file") as proved:
        before = (witness(published), witness(proved))
        require(before[0][4] & 0o111, target + ": publication not executable")
        require(before[0][2] > 4 and before[0][2] == before[1][2], target + ": empty or different byte count")
        digest, size = hashlib.sha256(), 0
        while True:
            left, right = published.read(1024 * 1024), proved.read(1024 * 1024)
            require(left == right, target + ": publication bytes differ from proved verdict")
            if not left:
                break
            if size == 0:
                require(left.startswith(b"\x7fELF"), target + ": not native ELF bytes")
            digest.update(left)
            size += len(left)
        require((witness(published), witness(proved)) == before and size == before[0][2] == before[1][2],
                target + ": publication changed during exact byte comparison")
        # Never accept a replaced alias or alternate physical file after
        # opening it, even if the replacement has the same bytes.
        require_alias(pa, pub, target + ": publication alias changed")
        require_alias(va, verdict, target + ": verdict alias changed")
        require((pub.stat().st_dev, pub.stat().st_ino) == before[0][:2]
                and (verdict.stat().st_dev, verdict.stat().st_ino) == before[1][:2],
                target + ": configured artifact replaced")
    return digest.hexdigest(), size


def compare_all(root, paths, report=True):
    configured = root / paths[TARGETS[0]][0].parent
    require(resolve(root / "bazel-bin", "missing configured bazel-bin alias")
            == resolve(configured, "missing configured publication directory"),
            "bazel-bin alias is not the selected configured directory")
    result = {}
    for target in TARGETS:
        digest, size = compare_pair(root, paths, target)
        result[target] = digest
        if report:
            print("Exact publication and verdict byte match: %s (%d bytes, SHA256 %s)"
                  % (target, size, digest), flush=True)
    return result


def receipt_bytes(results):
    return "".join("%s  bazel-bin/%s\n%s  bazel-bin/%s.verdict\n" %
                   (results[target], target, results[target], target)
                   for target in TARGETS).encode("ascii")


def check_initial(raw, results):
    # The historic two SHA256 lines per target stay the same, preserving
    # the existing evidence artifact schema. Match all five pairs exactly.
    lines = raw.decode("ascii").splitlines()
    require(raw.endswith(b"\n") and len(lines) == 2 * len(TARGETS),
            "wrong exact initial publication receipt inventory")
    for i, target in enumerate(TARGETS):
        p = re.fullmatch(r"([0-9a-f]{64})  bazel-bin/" + re.escape(target), lines[2*i])
        v = re.fullmatch(r"([0-9a-f]{64})  bazel-bin/" + re.escape(target) + r"\.verdict", lines[2*i+1])
        require(p is not None and v is not None and p[1] == v[1],
                target + ": malformed initial publication pair")
        require(p[1] == results[target], target + ": restored bytes differ from initial exact pair")


def fixture_controls():
    head, base = "a" * 40, "b" * 40
    directory = Path("bazel-out/k8-fastbuild/bin")

    def report():
        rows = []
        for i, target in enumerate(TARGETS):
            pub, verdict = str(directory / target), str(directory / (target + ".verdict"))
            rows.append({"crate": target, "step": "verdict", "owner": "//:" + target,
                         "mnemonic": "RattleVerdict", "tests": False, "explicit_no_fallback": True,
                         "explicit_axioms": [], "declared_axiom_ledger": False,
                         "output": verdict, "output_id": 2*i+1,
                         "actual_native_publication": {"verdict": verdict, "verdict_id": 2*i+1,
                                                       "output": pub, "output_id": 2*i+2}})
        return {"head_sha": head, "base_sha": base, "rattle_commit": RATTLE, "bazel_version": "9.3.1",
                "fang_postgres_commit": DRIVER, "fang_postgres_tree": DRIVER_TREE,
                "raw_graph_sha256": "c" * 64, "checked_actions": rows}

    def face(root):
        tree = root / directory
        tree.mkdir(parents=True)
        (root / "bazel-bin").symlink_to(tree, target_is_directory=True)
        for target in TARGETS:
            for name in (target, target + ".verdict"):
                out = tree / name
                out.write_bytes(b"\x7fELF synthetic " + target.encode("ascii"))
                out.chmod(0o755)
        return tree

    def bad_graph(mutate):
        fixture = report()
        mutate(fixture)
        try:
            selected(fixture, head, base)
        except GateError:
            return
        raise GateError("malformed publication graph control accepted")

    bad_graph(lambda f: f["checked_actions"].pop())
    bad_graph(lambda f: f["checked_actions"].append(f["checked_actions"][0]))
    bad_graph(lambda f: f["checked_actions"][0].update(owner="//:other"))
    bad_graph(lambda f: f["checked_actions"][0].update(explicit_no_fallback=False))
    bad_graph(lambda f: f["checked_actions"][0].update(explicit_axioms=["Unexpected.Axiom"]))
    bad_graph(lambda f: f["checked_actions"][0].update(output="bazel-out/../bin/read_test_harness.verdict"))
    bad_graph(lambda f: f["checked_actions"][0]["actual_native_publication"].update(verdict_id=999))
    bad_graph(lambda f: f["checked_actions"][0]["actual_native_publication"].update(output_id=1))
    bad_graph(lambda f: f["checked_actions"][1]["actual_native_publication"].update(output_id=2))
    bad_graph(lambda f: f["checked_actions"][0]["actual_native_publication"].update(output="other"))
    bad_graph(lambda f: f.update(head_sha="d" * 40))
    paths = selected(report(), head, base)
    pattern = download_regex(paths).removeprefix("--remote_download_regex=")
    for target in TARGETS:
        require(all(re.fullmatch(pattern, str(p)) for p in paths[target]), "missing exact regex output")
    require(not re.fullmatch(pattern, "bazel-out/other/bin/read_test_harness")
            and not re.fullmatch(pattern, "bazel-out/k8-fastbuild/bin/read_test_harness.verdict.cache"),
            "materialization regex accepted extra or other-config file")
    target = TARGETS[0]

    def linked(root, tree):
        (tree / (target + ".verdict")).unlink()
        (tree / (target + ".verdict")).symlink_to(tree / target)

    def wrong_root(root, tree):
        another = root / "other"
        another.mkdir()
        for p in tree.iterdir():
            out = another / p.name
            out.write_bytes(p.read_bytes())
            out.chmod(0o755)
        (root / "bazel-bin").unlink()
        (root / "bazel-bin").symlink_to(another, target_is_directory=True)

    def linked_publication(root, tree):
        (tree / target).unlink()
        (tree / target).symlink_to(tree / (target + ".verdict"))

    def nonregular(root, tree):
        (tree / (target + ".verdict")).unlink()
        (tree / (target + ".verdict")).mkdir()

    def ledger_link(root, tree):
        (tree / (target + ".verdict.axioms")).symlink_to(tree / target)

    faults = (
        lambda root, tree: (tree / (target + ".verdict")).unlink(),
        linked, wrong_root, linked_publication, nonregular,
        lambda root, tree: (tree / target).write_bytes(b""),
        lambda root, tree: (tree / target).write_bytes((tree / target).read_bytes()[:-1] + b"!"),
        lambda root, tree: (tree / target).chmod(0o644),
        lambda root, tree: (tree / (target + ".verdict.axioms")).write_bytes(b"synthetic extra"),
        ledger_link,
    )
    for mutate in faults:
        with tempfile.TemporaryDirectory(prefix="record-publication-fixture-") as name:
            root = Path(name)
            tree = face(root)
            mutate(root, tree)
            try:
                compare_pair(root, paths, target) if mutate != wrong_root else compare_all(root, paths, report=False)
            except GateError:
                continue
            raise GateError("malformed native file fixture accepted")
    with tempfile.TemporaryDirectory(prefix="record-publication-fixture-") as name:
        root = Path(name)
        tree = face(root)
        normal = compare_all(root, paths, report=False)
        raw = receipt_bytes(normal)
        check_initial(raw, compare_all(root, paths, report=False))
        (tree / target).write_bytes(b"\x7fELF equal changed bytes")
        (tree / (target + ".verdict")).write_bytes(b"\x7fELF equal changed bytes")
        try:
            check_initial(raw, compare_all(root, paths))
        except GateError:
            pass
        else:
            raise GateError("changed but equal restored pair accepted")
        for broken in (raw[:-1], raw + raw, raw.replace(b"bazel-bin/read_test_harness", b"other", 1)):
            try:
                check_initial(broken, normal)
            except GateError:
                continue
            raise GateError("malformed initial receipt accepted")
    print("Native publication fixture: 11 graph, 10 filesystem and 4 receipt corruptions rejected", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--graph", type=Path)
    parser.add_argument("--regex", action="store_true")
    parser.add_argument("--hashes", type=Path)
    parser.add_argument("--initial", type=Path)
    args = parser.parse_args()
    if args.self_test:
        if any((args.graph, args.regex, args.hashes, args.initial)):
            parser.error("self-test is separate")
        fixture_controls()
        return
    if args.graph is None or args.regex == (args.hashes is not None) or (args.regex and args.initial):
        parser.error("choose exact graph regex or publication receipt")
    head = os.environ.get("RECORD_PROOF_HEAD", "")
    base = os.environ.get("RECORD_PROOF_BASE") or None
    actual_head = subprocess.check_output(["git", "rev-parse", "HEAD"], stderr=subprocess.PIPE,
                                          text=True, timeout=30).strip()
    require(actual_head == head, "wrong checked-out proof head")
    report = exact_json(bounded_file(args.graph, MAX_REPORT, "missing or invalid proof graph receipt"))
    paths = selected(report, head, base)
    if args.regex:
        print(download_regex(paths), flush=True)
        return
    results = compare_all(Path.cwd(), paths)
    if args.initial is not None:
        check_initial(bounded_file(args.initial, 16384, "missing initial publication receipt"), results)
        print("All five restored publication/verdict digests match the original exact pairs", flush=True)
    with args.hashes.open("xb") as file:
        file.write(receipt_bytes(results))


if __name__ == "__main__":
    try:
        main()
    except GateError as error:
        raise SystemExit("Native record publication gate: " + str(error)) from None
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise SystemExit("Native record publication gate: invalid filesystem, graph or command") from None
