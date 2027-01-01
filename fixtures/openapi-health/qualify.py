#!/usr/bin/env python3
"""Hosted-only ordinary health model generator/consumer qualification."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

TOOL_HEAD = "f4a8a45a70974bd6ada4189917d6c2d03d83d159"
TOOL_REPO_TREE = "d4d06bdb2ceddf139752ebc5270a5e78d574d4af"
RATTLE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
PREFIX = "fixtures/openapi-health/"
REFERENCE = "health.expected.rt.txt"
DOCUMENT_CAP = 65_536


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_small(path):
    with path.open("rb") as stream:
        data = stream.read(DOCUMENT_CAP + 1)
    require(len(data) <= DOCUMENT_CAP, "ordinary document byte cap")
    return data


def git(root, *words):
    run = subprocess.run(["git", "-C", str(root), *words],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         timeout=30, check=True)
    return run.stdout.decode("utf-8").strip()


def clean_tracked(root):
    require(git(root, "status", "--porcelain", "--untracked-files=no") == "",
            "ordinary tracked source changed")


def build(root, rattle, target):
    subprocess.run(["bazel", "--batch", "build", "--override_module=rattle=" + str(rattle),
                    "--sandbox_default_allow_network=false", target],
                   cwd=root, check=True, timeout=2400)


def native(argv, data, scratch, name):
    out, err = scratch / (name + ".stdout"), scratch / (name + ".stderr")
    with out.open("xb") as stdout, err.open("xb") as stderr:
        run = subprocess.run([str(x) for x in argv], input=data, stdout=stdout,
                             stderr=stderr, cwd=scratch,
                             env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                                  "LC_ALL": "C.UTF-8", "TZ": "UTC", "HOME": str(scratch)},
                             timeout=20, check=False)
    require(run.returncode == 0 and err.stat().st_size == 0,
            "ordinary native exit or stderr")
    return read_small(out)


def main():
    require(len(sys.argv) == 6, "ordinary hosted argument count")
    app, tool, rattle, evidence = (Path(x).resolve() for x in sys.argv[1:5])
    expected = sys.argv[5]
    runner = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(re.fullmatch(r"[a-f0-9]{40}", expected) and app != tool
            and evidence.parent == runner and evidence.name == "openapi-health-evidence"
            and not evidence.exists(), "ordinary hosted scope")
    require(git(app, "rev-parse", "HEAD") == expected, "consumer checkout identity")
    require(git(tool, "rev-parse", "HEAD") == TOOL_HEAD
            and git(tool, "rev-parse", "HEAD^{tree}") == TOOL_REPO_TREE,
            "generator checkout identity")
    clean_tracked(app)
    clean_tracked(tool)
    generator_root = tool / "tools/fang-openapi-codegen"
    require(read_small(app / ".bazelversion") ==
            read_small(generator_root / ".bazelversion") ==
            read_small(rattle / ".bazelversion") == b"9.3.1\n", "ordinary Bazel pin")
    schema = read_small(app / PREFIX / "schema.json")
    reference_blob = git(app, "rev-parse", "HEAD:" + PREFIX + REFERENCE)
    expected_source = read_small(app / PREFIX / REFERENCE)
    expected_wire = read_small(app / PREFIX / "expected-health.json")
    require(expected_wire == b'{"status":"healthy"}', "ordinary expected wire")

    print("OPENAPI_HEALTH_STAGE generator-build", flush=True)
    build(generator_root, rattle, "//:fang_openapi_codegen")
    generator = generator_root / "bazel-bin/fang_openapi_codegen"
    with tempfile.TemporaryDirectory(prefix="atuin-openapi-health-", dir=runner) as t:
        scratch = Path(t)
        print("OPENAPI_HEALTH_STAGE deterministic-generation", flush=True)
        generated = native([generator, "--json-codecs"], schema, scratch, "first")
        repeated = native([generator, "--json-codecs"], schema, scratch, "second")
        require(generated and generated == repeated, "ordinary generation mismatch")
        require(generated == expected_source, "generated source differs from the committed reference")

        consumer = scratch / "consumer"
        subprocess.run(["git", "-C", str(app), "worktree", "add", "--detach",
                        str(consumer), expected], check=True, timeout=60)
        try:
            require(git(consumer, "rev-parse", "HEAD") == expected,
                    "consumer worktree identity")
            fixture = consumer / PREFIX
            require(read_small(fixture / REFERENCE) == generated, "consumer reference mismatch")
            require(not (fixture / "BUILD.bazel").exists()
                    and not (fixture / "generated").exists(), "unexpected generated target")
            (fixture / "generated").mkdir()
            (fixture / "generated/health.rt").write_bytes(generated)
            template = read_small(fixture / "BUILD.hosted.bazel")
            (fixture / "BUILD.bazel").write_bytes(template)
            # Stage only the two visible untracked files. There is no new
            # MODULE.bazel or change to the existing repository pin check.
            require(set(git(consumer, "status", "--porcelain",
                            "--untracked-files=all").splitlines()) == {
                "?? " + PREFIX + "BUILD.bazel",
                "?? " + PREFIX + "generated/health.rt",
            }, "ordinary staged file roster")
            subprocess.run([sys.executable, "-I", "-B", "tests/check_module_pins.py"],
                           cwd=consumer, check=True, timeout=60)
            print("OPENAPI_HEALTH_STAGE consumer-build", flush=True)
            build(consumer, rattle,
                  "//fixtures/openapi-health:openapi_health_fixture")
            binary = consumer / "bazel-bin" / PREFIX / "openapi_health_fixture"
            print("OPENAPI_HEALTH_STAGE consumer-native", flush=True)
            actual = native([binary], b"", scratch, "consumer")
            require(actual == expected_wire, "ordinary consumer wire mismatch")
            require(read_small(fixture / "generated/health.rt") == generated
                    and read_small(fixture / "BUILD.bazel") == template,
                    "ordinary staged source changed")
            clean_tracked(consumer)
        finally:
            subprocess.run(["git", "-C", str(app), "worktree", "remove", "--force",
                            str(consumer)], check=True, timeout=120)
            require(not consumer.exists(), "ordinary worktree cleanup")
    require(not scratch.exists(), "ordinary scratch cleanup")
    clean_tracked(app)
    clean_tracked(tool)

    evidence.mkdir()
    (evidence / "generated-health.rt").write_bytes(generated)
    (evidence / "consumer.stdout").write_bytes(actual)
    receipt = {"head": expected, "tree": git(app, "rev-parse", "HEAD^{tree}"),
               "consumer_module_git": git(app, "rev-parse", "HEAD:MODULE.bazel"),
               "existing_pin_check": "passed", "rattle": RATTLE, "bazel": "9.3.1",
               "tool_head": TOOL_HEAD, "tool_repo_tree": TOOL_REPO_TREE,
               "schema_sha256": sha(schema), "generated_bytes": len(generated),
               "reference_blob": reference_blob, "reference_sha256": sha(expected_source),
               "generated_sha256": sha(generated), "generation_runs": 2,
               "wire_bytes": len(actual), "wire_sha256": sha(actual),
               "owned_worktree_removed": True}
    (evidence / "receipt.json").write_text(json.dumps(receipt, sort_keys=True) + "\n")
    print("OPENAPI_HEALTH_PASS", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        print("OPENAPI_HEALTH_REFUSED", file=sys.stderr)
        raise SystemExit(1)
