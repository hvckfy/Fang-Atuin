"""Hosted exact pinned PostgreSQL source face, including Bazel strip_prefix.

Bazel 9.3.1 tools/build_defs/repo/git.bzl::_clone_or_update_repo clones
a strip_prefix repository into .tmp_git_root and symlinks every top-level
entry of the selected prefix into the canonical external repository.
StarlarkRepositoryContext.symlink uses Path.createSymbolicLink(Path) to
create an absolute link. RepositoryFetchFunction then calls
RepositoryUtils.replantSymlinks before caching a reproducible repository.
For a top-level same-repo alias, that pinned implementation replants the
link to its exact repository-relative target; LocalRepoContentsCache can
move the repository and symlink the external root to the cached contents.
Only these exact absolute or replanted relative aliases are admitted.
The underlying tree must contain the exact independently pinned regular
Git blobs. No graph, theorem, or native publication claim is made here.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

DRIVER_COMMIT = "ba9374a4cc07d65de61f8b5d3fa1ba6a73e1d8b8"
DRIVER_TREE = "474640d90b3fd87a8463c6fb48fe722f437591c9"
PREFIX = "packages/fang-postgres/"
LEAF_COUNT = 32


class SourceGateError(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise SourceGateError(reason)


def manifest_rows(raw, expected_count):
    require(raw.endswith(b"\n"), "driver manifest has no final newline")
    rows = {}
    for line in raw.splitlines():
        match = re.fullmatch(rb"100644 blob ([0-9a-f]{40})\tpackages/fang-postgres/([A-Za-z0-9._/-]+)", line)
        require(match is not None, "invalid mode, blob ID or path in pinned driver manifest")
        blob, rel = match[1].decode("ascii"), match[2].decode("ascii")
        parts = rel.split("/")
        require(all(part not in ("", ".", "..") for part in parts),
                "unsafe component in pinned driver manifest")
        require(rel not in rows, "duplicate pinned driver path")
        rows[rel] = blob
    require(len(rows) == expected_count, "wrong pinned driver leaf count")
    return rows


def git_blob(data):
    # Same Git SHA-1 object framing as hash-object --no-filters (no
    # checkout attributes, encodings, line-ending or text conversion).
    framing = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(framing + data).hexdigest()


def strict_resolve(path, reason):
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise SourceGateError(reason) from None


def verify_source_face(driver_dir, rows, report_alias_forms=False):
    require(driver_dir.is_absolute() and driver_dir.name == "fang_postgres+",
            "wrong canonical external Fang driver repository")
    root = strict_resolve(driver_dir, "canonical external Fang driver directory missing")
    require(root.is_dir(), "canonical external Fang driver is not a directory")

    # The root itself may be materialized by Bazel through its own
    # external-repository cache. Below it the pinned strip-prefix checkout
    # must be ordinary directories with no symlink or path escape.
    tree = root
    for component in (".tmp_git_root", "packages", "fang-postgres"):
        tree = tree / component
        require(not tree.is_symlink() and tree.is_dir(),
                "missing or linked pinned strip-prefix tree component " + component)
    require(strict_resolve(tree, "strip-prefix tree missing") == tree,
            "detached pinned strip-prefix tree")
    logical_tree = driver_dir / ".tmp_git_root" / "packages" / "fang-postgres"

    # Validate exactly the expected original blobs, never arbitrary symlinks
    # under the selected prefix or competing files omitted from the manifest.
    actual = set()
    def walking_failed(_):
        raise SourceGateError("unable to enumerate pinned strip-prefix source tree")
    for directory, subdirs, files in os.walk(tree, followlinks=False, onerror=walking_failed):
        for name in subdirs:
            child = Path(directory) / name
            require(stat.S_ISDIR(child.lstat().st_mode),
                    "non-directory or linked entry in pinned strip-prefix tree")
        for name in files:
            child = Path(directory) / name
            require(stat.S_ISREG(child.lstat().st_mode),
                    "non-regular or linked leaf in pinned strip-prefix tree")
            actual.add(child.relative_to(tree).as_posix())
    require(actual == set(rows), "pinned strip-prefix tree has missing or extra leaves")

    absolute_aliases = 0
    replanted_aliases = 0
    for top in sorted({rel.split("/", 1)[0] for rel in rows}):
        alias = root / top
        original = tree / top
        require(alias.is_symlink(), "expected Bazel strip-prefix alias missing: " + top)
        target = os.readlink(alias)
        # Bazel 9.3.1 RepositoryUtils.replantSymlinks uses the source
        # target relative to repoDir, with ".." for each nesting depth.
        # These aliases are top-level (depth zero), so the only admitted
        # relative spelling is the exact direct same-repo suffix. No
        # path normalization, chain, external target or traversal expands
        # the allowlist. Both absolute spellings remain tied to this root.
        replanted = original.relative_to(root).as_posix()
        if target == replanted:
            replanted_aliases += 1
        elif target in (str(logical_tree / top), str(original)):
            absolute_aliases += 1
        else:
            # Report only a classification, never the unexpected path or
            # contents. Do not resolve an unadmitted target.
            form = "absolute" if os.path.isabs(target) else "relative"
            suffix = target.endswith("/" + replanted)
            traversal = ".." in target.split("/")
            raise SourceGateError("wrong Bazel strip-prefix alias target: " + top
                                  + " (form=" + form + ", expected-suffix=" + str(suffix)
                                  + ", traversal=" + str(traversal) + ")")
        require(strict_resolve(alias, "broken Bazel strip-prefix alias: " + top) == original,
                "detached Bazel strip-prefix alias: " + top)

    for rel, expected in rows.items():
        check = tree / rel
        configured = root / rel
        require(strict_resolve(configured, "configured driver file missing: " + rel) == check,
                "configured driver file detached from pinned source: " + rel)
        require(stat.S_ISREG(check.lstat().st_mode) and not check.is_symlink(),
                "configured driver source is not an original regular file: " + rel)
        require(git_blob(check.read_bytes()) == expected,
                "configured driver source bytes differ: " + rel)
    if report_alias_forms:
        print("Exact top-level source aliases: absolute=%d replanted-relative=%d"
              % (absolute_aliases, replanted_aliases), flush=True)
    return len(rows)


def fixture_controls():
    data = {".bazelversion": b"9.3.1\n", "src/lib.rt": b"public synthetic compiler input\n"}
    rows = {path: git_blob(value) for path, value in data.items()}

    def face(directory):
        root = directory / "fang_postgres+"
        tree = root / ".tmp_git_root" / "packages" / "fang-postgres"
        (tree / "src").mkdir(parents=True)
        for rel, value in data.items():
            (tree / rel).write_bytes(value)
        (root / ".bazelversion").symlink_to(tree / ".bazelversion")
        (root / "src").symlink_to(tree / "src", target_is_directory=True)
        return root, tree

    def replaced_alias(root, tree):
        (root / ".bazelversion").unlink()
        (root / ".bazelversion").write_bytes(data[".bazelversion"])

    def wrong_target(root, tree):
        other = root.parent / "other"
        other.write_bytes(data[".bazelversion"])
        (root / ".bazelversion").unlink()
        (root / ".bazelversion").symlink_to(other)

    def chained_alias(root, tree):
        (root / "extra-alias").symlink_to(tree / ".bazelversion")
        (root / ".bazelversion").unlink()
        (root / ".bazelversion").symlink_to(root / "extra-alias")

    def replant_aliases(root):
        # Same-repo top-level targets after pinned Bazel replanting.
        # Use literal relative spellings, not a path pre-resolved by Python.
        for top in (".bazelversion", "src"):
            (root / top).unlink()
            os.symlink(".tmp_git_root/packages/fang-postgres/" + top, root / top)

    def relative_escape(root, tree):
        (root.parent / "other").write_bytes(data[".bazelversion"])
        (root / ".bazelversion").unlink()
        os.symlink("../other", root / ".bazelversion")

    def relative_chain(root, tree):
        os.symlink(".tmp_git_root/packages/fang-postgres/.bazelversion", root / "extra-alias")
        (root / ".bazelversion").unlink()
        os.symlink("extra-alias", root / ".bazelversion")

    def noncanonical_relative(root, tree):
        # Resolves to the original bytes but traverses a parent; reject
        # this spelling instead of normalizing a path to the allowlist.
        (root / ".bazelversion").unlink()
        os.symlink(".tmp_git_root/packages/../packages/fang-postgres/.bazelversion",
                   root / ".bazelversion")

    def noncanonical_absolute(root, tree):
        (root / ".bazelversion").unlink()
        os.symlink(str(tree.parent / ".." / "packages" / "fang-postgres" / ".bazelversion"),
                   root / ".bazelversion")

    def linked_leaf(root, tree):
        other = root.parent / "other"
        other.write_bytes(data["src/lib.rt"])
        (tree / "src/lib.rt").unlink()
        (tree / "src/lib.rt").symlink_to(other)

    def linked_directory(root, tree):
        (tree / "src").rename(root.parent / "other")
        (tree / "src").symlink_to(root.parent / "other", target_is_directory=True)

    def missing_leaf(root, tree):
        (tree / "src/lib.rt").unlink()

    def extra_leaf(root, tree):
        (tree / "src/extra.rt").write_bytes(b"synthetic extra\n")

    def wrong_bytes(root, tree):
        (tree / "src/lib.rt").write_bytes(b"changed bytes\n")

    def linked_checkout(root, tree):
        (root / ".tmp_git_root").rename(root.parent / "other")
        (root / ".tmp_git_root").symlink_to(root.parent / "other", target_is_directory=True)

    with tempfile.TemporaryDirectory(prefix="record-driver-strip-prefix-") as directory:
        root, _ = face(Path(directory))
        require(verify_source_face(root, rows) == 2, "positive absolute fixture source count")
        replant_aliases(root)
        require(verify_source_face(root, rows) == 2, "positive replanted fixture source count")
        # Model LocalRepoContentsCache moving the entire repository and
        # symlinking the unchanged external path to its cached contents.
        cached = root.parent / "cache-entry"
        root.rename(cached)
        root.symlink_to(cached, target_is_directory=True)
        require(verify_source_face(root, rows) == 2, "positive cached-relative fixture source count")
    bad = (replaced_alias, wrong_target, chained_alias, relative_escape, relative_chain,
           noncanonical_relative, noncanonical_absolute, linked_leaf, linked_directory,
           missing_leaf, extra_leaf, wrong_bytes, linked_checkout)
    for mutate in bad:
        with tempfile.TemporaryDirectory(prefix="record-driver-strip-prefix-") as directory:
            root, tree = face(Path(directory))
            mutate(root, tree)
            try:
                verify_source_face(root, rows)
            except SourceGateError:
                continue
            raise SourceGateError("corrupt source-face fixture accepted: " + mutate.__name__)

    good = b"".join(("100644 blob " + blob + "\t" + PREFIX + rel + "\n").encode("ascii")
                    for rel, blob in rows.items())
    require(manifest_rows(good, 2) == rows, "positive pinned manifest fixture mismatch")
    broken = (
        good.replace(b"100644", b"100755", 1),
        good.replace(b"blob", b"tree", 1),
        good.replace(b"src/lib.rt", b"../lib.rt", 1),
        good.replace(b"src/lib.rt", b".bazelversion", 1),
        good.replace(b"\n", b"", 1),
        good + good.splitlines(keepends=True)[0],
    )
    for malformed in broken:
        try:
            manifest_rows(malformed, 2)
        except SourceGateError:
            continue
        raise SourceGateError("corrupt pinned manifest fixture accepted")
    print("Source face fixture: exact absolute, replanted and cached-relative Bazel aliases accepted; "
          "13 filesystem and 6 manifest corruptions rejected", flush=True)


def git(reference, *args):
    return subprocess.check_output(["git", "-C", str(reference), *args], stderr=subprocess.PIPE, timeout=60)


def actual(output_base, reference, evidence):
    require(git(reference, "rev-parse", "HEAD") == (DRIVER_COMMIT + "\n").encode("ascii"),
            "wrong independently checked out Fang driver commit")
    require(git(reference, "rev-parse", "HEAD^{tree}") == (DRIVER_TREE + "\n").encode("ascii"),
            "wrong independently checked out Fang driver tree")
    raw = git(reference, "ls-tree", "-r", "HEAD", "--", PREFIX.rstrip("/"))
    rows = manifest_rows(raw, LEAF_COUNT)
    count = verify_source_face(output_base / "external" / "fang_postgres+", rows,
                               report_alias_forms=True)
    # Preserve the same independently generated public Git source manifest
    # only after the actual configured source face has been verified.
    evidence.write_bytes(raw)
    print("Exact canonical Fang PostgreSQL configured source face: %d pinned regular Git blobs" % count,
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--output-base", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.self_test:
        if any(value is not None for value in (args.output_base, args.reference, args.evidence)):
            parser.error("self-test and actual source gate are separate")
    elif any(value is None for value in (args.output_base, args.reference, args.evidence)):
        parser.error("actual source gate requires output base, reference and evidence")
    try:
        if args.self_test:
            fixture_controls()
        else:
            actual(args.output_base, args.reference, args.evidence)
    except SourceGateError as exc:
        raise SystemExit("Pinned Fang driver source gate: " + str(exc)) from None
    except (OSError, RuntimeError, subprocess.SubprocessError):
        raise SystemExit("Pinned Fang driver source gate: filesystem or Git operation failed") from None
