"""Verify only the externally reviewed exact source scope. Never run candidate code."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request

REPO = "hvckfy/Fang-Atuin"
BRANCH_PREFIX = "refs/heads/review/status-owner-v1-pr-"
OWNER = "hvckfy"
REPO_ID = 1509380187
OWNER_ID = 174900658
AUTHORITY_PATHS = (".github/workflows/status-owner-scope-v1.yml", "ci/status-owner-scope-v1/verify.py", "ci/status-owner-scope-v1/scope.json", "ci/status-owner-scope-v1/README.md")
GATE_PATHS = (".github/workflows/protected-record-owner.yml", "packages/atuin-protected-record-owner/ci/check_hosted.py")
HISTORICAL = {"pr": 51, "head": "8504c90b9413c1b5961d0273e5446e421b90055e", "base": "0737225e81cff18a02945ea58bfb3a4c2eaea497", "run": 52041320527, "checkerGit": "6b3c55a40c4c67dde5e56465adc4be25eb9cf42f", "workflowGit": "98633bea89c7dcd6b4c3917ff57a10b2afd68d26"}
ROOT = Path(__file__).resolve().parents[2]
SCOPE = Path(__file__).with_name("scope.json")
MAX_SCOPE = 256 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
HEX = re.compile(r"[0-9a-f]{40}")
UPSTREAMS = ("hvckfy/Rattle-Fang", "anthropics/rattle")
STAGE = "trusted-environment"


def require(condition):
    if not condition:
        raise ValueError("scope mismatch")


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result)
        result[key] = value
    return result


def decode(raw):
    return json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=unique_object)


def oid(value):
    require(isinstance(value, str) and HEX.fullmatch(value) is not None)
    return value


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(path):
    # All callers construct fixed public GitHub metadata endpoints only.
    require(re.fullmatch(
        r"/repos/hvckfy/Fang-Atuin/(?:pulls/[1-9][0-9]{0,9}|actions/runs/52041320527|"
        r"git/refs/heads/main|git/commits/[0-9a-f]{40}|git/trees/[0-9a-f]{40}\?recursive=1)"
        r"|/repos/(?:hvckfy/Rattle-Fang|anthropics/rattle)/git/commits/[0-9a-f]{40}", path) is not None)
    url = "https://api.github.com" + path
    request = urllib.request.Request(
        url, headers={"Accept": "application/vnd.github+json",
                      "User-Agent": "atuin-ordinary-scope-review"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
        require(response.status == 200 and response.geturl() == url)
        raw = response.read(MAX_RESPONSE + 1)
    require(0 < len(raw) <= MAX_RESPONSE)
    value = decode(raw)
    require(isinstance(value, dict))
    return value


def git_oid(argument):
    output = subprocess.check_output(
        ["git", "rev-parse", "--verify", argument], cwd=ROOT,
        stderr=subprocess.DEVNULL, timeout=20)
    require(output.endswith(b"\n") and len(output) == 41)
    return oid(output[:-1].decode("ascii"))


def trusted_environment():
    env = os.environ
    require(env.get("GITHUB_REPOSITORY") == REPO and
            env.get("GITHUB_EVENT_NAME") == "push" and
            env.get("GITHUB_REPOSITORY_ID") == str(REPO_ID) and
            env.get("GITHUB_REPOSITORY_OWNER_ID") == str(OWNER_ID) and
            env.get("GITHUB_ACTOR_ID") == str(OWNER_ID) and
            env.get("GITHUB_ACTOR") == OWNER and
            env.get("GITHUB_TRIGGERING_ACTOR", "") == OWNER and
            env.get("GITHUB_RUN_ATTEMPT") == "1" and
            env.get("RUNNER_ENVIRONMENT") == "github-hosted" and
            env.get("RUNNER_OS") == "Linux" and env.get("RUNNER_ARCH") == "X64" and
            re.fullmatch(r"[1-9][0-9]{0,19}", env.get("GITHUB_RUN_ID", "")) is not None)
    head = git_oid("HEAD")
    require(head == oid(env.get("GITHUB_SHA")))
    require(subprocess.run(["git", "diff", "--quiet", "--exit-code", "HEAD", "--"],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=20).returncode == 0)
    return head, git_oid("HEAD^{tree}")


def closed(value, keys):
    require(type(value) is dict and set(value) == set(keys))


def exact_int(value, minimum, maximum):
    require(type(value) is int and minimum <= value <= maximum)


def exact_string(value, expected):
    require(type(value) is str and value == expected)


def scope_row(row):
    require(type(row) is list and len(row) == 5)
    path, mode, kind, git, size = row
    require(type(path) is str and 0 < len(path) <= 1024 and
            not path.startswith("/") and "\x00" not in path and
            all(part not in ("", ".", "..") for part in path.split("/")))
    require(type(mode) is str and mode in ("100644", "100755"))
    exact_string(kind, "blob")
    oid(git)
    exact_int(size, 0, (1 << 63) - 1)
    return path


def scope_roster(rows):
    require(type(rows) is list and 0 < len(rows) <= 4096)
    paths = [scope_row(row) for row in rows]
    require(paths == sorted(set(paths)))


def scope_delta(rows):
    require(type(rows) is list and 0 < len(rows) <= 8192)
    paths = []
    for pair in rows:
        require(type(pair) is list and len(pair) == 2)
        old, new = pair
        require(old is not None or new is not None)
        old_path = scope_row(old) if old is not None else None
        new_path = scope_row(new) if new is not None else None
        require(old_path is None or new_path is None or old_path == new_path)
        require(old != new)
        paths.append(old_path if old_path is not None else new_path)
    require(paths == sorted(set(paths)))


def load_scope():
    require(SCOPE.is_file() and not SCOPE.is_symlink() and SCOPE.stat().st_size <= MAX_SCOPE)
    raw = SCOPE.read_bytes()
    require(0 < len(raw) <= MAX_SCOPE)
    scope = decode(raw)
    closed(scope, {"schema", "kind", "repository", "pr", "base", "baseTree", "head",
                   "tree", "repositoryId", "ownerId", "rowFields", "baseRoster",
                   "candidateRoster", "expectedDelta", "gate", "dependencies",
                   "historical", "native_or_proof_acceptance"})
    exact_int(scope["schema"], 1, 1)
    exact_string(scope["kind"], "ordinary-provenance-only")
    exact_string(scope["repository"], REPO)
    exact_int(scope["repositoryId"], REPO_ID, REPO_ID)
    exact_int(scope["ownerId"], OWNER_ID, OWNER_ID)
    exact_int(scope["pr"], 1, 9999999999)
    require(scope["native_or_proof_acceptance"] is False)
    for name in ("base", "baseTree", "head", "tree"):
        oid(scope[name])
    fields = scope["rowFields"]
    require(type(fields) is list and len(fields) == 5)
    for value, expected in zip(fields, ("path", "mode", "type", "git", "size")):
        exact_string(value, expected)
    scope_roster(scope["baseRoster"])
    scope_roster(scope["candidateRoster"])
    scope_delta(scope["expectedDelta"])
    gate = scope["gate"]
    require(type(gate) is list and len(gate) == len(GATE_PATHS))
    require(tuple(scope_row(row) for row in gate) == GATE_PATHS)
    deps = scope["dependencies"]
    require(type(deps) is list and len(deps) == len(UPSTREAMS))
    for dep, expected_repo in zip(deps, UPSTREAMS):
        closed(dep, {"repo", "commit", "tree"})
        exact_string(dep["repo"], expected_repo)
        oid(dep["commit"])
        oid(dep["tree"])
    historical = scope["historical"]
    closed(historical, HISTORICAL)
    for name, expected in HISTORICAL.items():
        if type(expected) is int:
            exact_int(historical[name], expected, expected)
        else:
            exact_string(historical[name], expected)
    require(raw == (json.dumps(scope, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii"))
    require(os.environ["GITHUB_REF"] == BRANCH_PREFIX + str(scope["pr"]) + "-" + scope["head"])
    return scope, hashlib.sha256(raw).hexdigest()

def pr_identity(scope):
    data = get("/repos/" + REPO + "/pulls/" + str(scope["pr"]))
    require(data["number"] == scope["pr"] and data["state"] == "open" and not data["merged"] and
            data["base"]["ref"] == "main" and data["base"]["repo"]["full_name"] == REPO and data["base"]["repo"]["id"] == REPO_ID and
            data["head"]["repo"]["full_name"] == REPO and data["head"]["repo"]["id"] == REPO_ID and
            data["base"]["sha"] == scope["base"] and data["head"]["sha"] == scope["head"])
    main = get("/repos/" + REPO + "/git/refs/heads/main")
    require(main["ref"] == "refs/heads/main" and main["object"]["type"] == "commit" and
            main["object"]["sha"] == scope["base"])


def commit_identity(repo, commit, tree):
    require(repo in (REPO, *UPSTREAMS))
    data = get("/repos/" + repo + "/git/commits/" + oid(commit))
    require(data["sha"] == commit and data["tree"]["sha"] == oid(tree))
    return data


def complete_roster(tree):
    data = get("/repos/" + REPO + "/git/trees/" + oid(tree) + "?recursive=1")
    require(data["sha"] == tree and data["truncated"] is False and
            isinstance(data["tree"], list) and len(data["tree"]) <= 4096)
    rows = []
    paths = set()
    for entry in data["tree"]:
        path = entry["path"]
        require(isinstance(path, str) and 0 < len(path) <= 1024 and
                path not in paths and not path.startswith("/") and
                all(x not in ("", ".", "..") for x in path.split("/")))
        paths.add(path)
        oid(entry["sha"])
        if entry["type"] == "tree":
            require(entry["mode"] == "040000")
            continue
        require(entry["type"] == "blob" and entry["mode"] in ("100644", "100755") and
                type(entry["size"]) is int and entry["size"] >= 0)
        rows.append([path, entry["mode"], entry["type"], entry["sha"], entry["size"]])
    return sorted(rows, key=lambda row: row[0])


def verify_scope(scope, trusted_head, trusted_tree):
    global STAGE
    STAGE = "actual-pr-identity"
    pr_identity(scope)
    STAGE = "actual-commit-identity"
    commit_identity(REPO, scope["base"], scope["baseTree"])
    head = commit_identity(REPO, scope["head"], scope["tree"])
    require([p["sha"] for p in head["parents"]] == [scope["base"]])
    STAGE = "complete-tracked-roster"
    base_rows = complete_roster(scope["baseTree"])
    head_rows = complete_roster(scope["tree"])
    require(base_rows == scope["baseRoster"] and head_rows == scope["candidateRoster"])
    base_by_path = {row[0]: row for row in base_rows}
    head_by_path = {row[0]: row for row in head_rows}
    actual_delta = [[base_by_path.get(path), head_by_path.get(path)]
                    for path in sorted(set(base_by_path) | set(head_by_path))
                    if base_by_path.get(path) != head_by_path.get(path)]
    require(actual_delta == scope["expectedDelta"] and len(actual_delta) > 0)
    require(scope["gate"] == [head_by_path[path] for path in GATE_PATHS])
    STAGE = "authority-commit-roster"
    authority = commit_identity(REPO, trusted_head, trusted_tree)
    require([p["sha"] for p in authority["parents"]] == [scope["base"]])
    authority_rows = complete_roster(trusted_tree)
    authority_by_path = {row[0]: row for row in authority_rows}
    require(set(AUTHORITY_PATHS).isdisjoint(base_by_path) and
            set(authority_by_path) == set(base_by_path) | set(AUTHORITY_PATHS) and
            all(authority_by_path[path] == row for path, row in base_by_path.items()))
    STAGE = "pinned-dependency-identities"
    for dep in scope["dependencies"]:
        require(set(dep) == {"repo", "commit", "tree"})
        commit_identity(dep["repo"], dep["commit"], dep["tree"])
    STAGE = "historical-evidence-identity"
    hist = scope["historical"]
    old = get("/repos/" + REPO + "/pulls/" + str(hist["pr"]))
    require(old["merged"] is True and old["head"]["sha"] == hist["head"] and
            old["base"]["sha"] == hist["base"])
    run = get("/repos/" + REPO + "/actions/runs/" + str(hist["run"]))
    require(run["head_sha"] == hist["head"] and run["status"] == "completed" and
            run["conclusion"] == "success")
    STAGE = "actual-pr-recheck"
    pr_identity(scope)
    return [authority_by_path[path] for path in AUTHORITY_PATHS]


def main():
    global STAGE
    trusted_head, trusted_tree = trusted_environment()
    STAGE = "trusted-scope-record"
    scope, scope_sha = load_scope()
    authority_rows = verify_scope(scope, trusted_head, trusted_tree)
    # This is not a native/proof acceptance record or independent-review attestation.
    data = {"schema": 1, "kind": "ordinary-provenance-only", "status": "matched",
            "trusted_head": trusted_head, "trusted_tree": trusted_tree,
            "owner_push_observed": True, "run_id": os.environ["GITHUB_RUN_ID"],
            "scope_sha256": scope_sha, "repositoryId": REPO_ID, "ownerId": OWNER_ID,
            "pr": scope["pr"], "base": scope["base"], "baseTree": scope["baseTree"],
            "head": scope["head"], "tree": scope["tree"], "authority_rows": authority_rows,
            "tracked_leaves": len(scope["candidateRoster"]), "exact_delta": len(scope["expectedDelta"]),
            "native_or_proof_acceptance": False}
    root = Path(os.environ["RUNNER_TEMP"]) / "atuin-status-owner-scope-review"
    root.mkdir(mode=0o700)
    with (root / "receipt.json").open("x", encoding="utf-8") as file:
        json.dump(data, file, sort_keys=True, separators=(",", ":"))
        file.write("\n")
    print("ordinary-provenance-matched; native/proof acceptance not established")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("ordinary-provenance-refused:" + STAGE)
        sys.exit(1)
