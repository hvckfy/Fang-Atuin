"""Check the literal Git overrides of each independently built Bazel root."""
import ast
from pathlib import Path
import subprocess

FANG = "f4a8a45a70974bd6ada4189917d6c2d03d83d159"
FANG_VERSION = "0.2.1"
RATTLE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"


def check(path):
    # The manifests use top-level calls. Do not execute Starlark or fetch dependencies.
    # These roots also override a transitive dependency of a local codec.
    transitive = {"legacy-auth-ci": {"fang"}, "atuin-postgres-records": {"fang_uuid"}}
    declared = transitive.get(path.parent.name, set())
    pinned = set()
    for stmt in ast.parse(path.read_text(), filename=str(path)).body:
        if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
            continue
        call = stmt.value
        if not isinstance(call.func, ast.Name) or call.func.id not in {"bazel_dep", "git_override"}:
            continue
        args = {k.arg: ast.literal_eval(k.value) for k in call.keywords}
        if call.func.id == "bazel_dep":
            name = args["name"]
            if name == "fang" and args.get("version") != FANG_VERSION:
                raise ValueError(f"{path}: expected Fang {FANG_VERSION}")
            if name in {"rattle", "fang"} or (name.startswith("fang_") and name != "fang_atuin"):
                declared.add(name)
            continue
        name = args["module_name"]
        if name == "rattle":
            repo, commit, prefix = "anthropics/rattle", RATTLE, "rattle"
        else:
            repo, commit = "hvckfy/Rattle-Fang", FANG
            prefix = "" if name == "fang" else "packages/" + name.replace("_", "-")
        expected = dict(module_name=name, remote=f"https://github.com/{repo}.git", commit=commit)
        if prefix:
            expected["strip_prefix"] = prefix
        if call.args or len(call.keywords) != len(args) or args != expected or name in pinned:
            raise ValueError(f"{path}: unexpected Git source for {name}")
        pinned.add(name)
    if declared != pinned or "rattle" not in pinned:
        raise ValueError(f"{path}: mismatched overrides {sorted(declared ^ pinned)}")
    return len(pinned) - 1


if __name__ == "__main__":
    paths = subprocess.check_output(["git", "ls-files", "-z", "*MODULE.bazel"]).decode().split("\0")
    manifests = [Path(p) for p in paths if p and Path(p).name == "MODULE.bazel"]
    total = sum(check(p) for p in manifests)
    if not total:
        raise ValueError("Missing Fang overrides")
    print(f"{len(manifests)} roots, {total} Fang overrides at {FANG}, Rattle at {RATTLE}")
