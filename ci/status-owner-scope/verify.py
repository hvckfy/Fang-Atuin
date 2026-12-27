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
BRANCH = "refs/heads/review/status-owner-scope-55"
OWNER = "hvckfy"
SCOPE_SHA = "226d3afd5af568fca2a6514274e77772207b60fe162302245a8ad5d60a41b6fe"
ROOT = Path(__file__).resolve().parents[2]
SCOPE = Path(__file__).with_name("scope.json")
MAX_SCOPE = 64 * 1024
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
        r"/repos/hvckfy/Fang-Atuin/(?:pulls/(?:51|55)|actions/runs/52041320527|"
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
            env.get("GITHUB_REF") == BRANCH and env.get("GITHUB_EVENT_NAME") == "push" and
            env.get("GITHUB_ACTOR") == OWNER and
            env.get("GITHUB_TRIGGERING_ACTOR", OWNER) == OWNER and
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


def load_scope():
    require(SCOPE.is_file() and not SCOPE.is_symlink() and SCOPE.stat().st_size <= MAX_SCOPE)
    raw = SCOPE.read_bytes()
    require(0 < len(raw) <= MAX_SCOPE and hashlib.sha256(raw).hexdigest() == SCOPE_SHA)
    scope = decode(raw)
    require(set(scope) == {"schema", "kind", "repository", "pr", "base", "baseTree", "head",
                           "tree", "reviewPolicy", "rowFields", "candidateRoster", "expectedDelta",
                           "dependencies", "historical", "limits"} and
            scope["schema"] == 1 and scope["kind"] == "ordinary-provenance-only" and
            scope["repository"] == REPO and scope["pr"] == 55 and
            scope["rowFields"] == ["path", "mode", "type", "git", "size"] and
            [x["repo"] for x in scope["dependencies"]] == list(UPSTREAMS))
    for name in ("base", "baseTree", "head", "tree"):
        oid(scope[name])
    return scope


def pr_identity(scope):
    data = get("/repos/" + REPO + "/pulls/" + str(scope["pr"]))
    require(data["number"] == scope["pr"] and data["state"] == "open" and not data["merged"] and
            data["base"]["ref"] == "main" and data["base"]["repo"]["full_name"] == REPO and
            data["head"]["repo"]["full_name"] == REPO and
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


def verify_scope(scope):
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
    require(len(base_rows) == len(head_rows) == len(scope["candidateRoster"]) == 271 and
            head_rows == scope["candidateRoster"])
    base_by_path = {row[0]: row for row in base_rows}
    head_by_path = {row[0]: row for row in head_rows}
    require(set(base_by_path) == set(head_by_path))
    # The original historical checker and workflow remain exact and unchanged.
    for path, key in (("packages/atuin-protected-record-owner/ci/check_hosted.py", "checkerGit"),
                      (".github/workflows/protected-record-owner.yml", "workflowGit")):
        require(base_by_path[path][3] == scope["historical"][key] and
                head_by_path[path][3] == scope["historical"][key])
    actual_delta = [[base_by_path[path], head_by_path[path]]
                    for path in sorted(head_by_path) if base_by_path[path] != head_by_path[path]]
    require(len(actual_delta) == len(scope["expectedDelta"]) == 7 and
            actual_delta == scope["expectedDelta"])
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
    require(run["head_sha"] == hist["head"] and run["event"] == "pull_request" and
            run["status"] == "completed" and run["conclusion"] == "success")
    STAGE = "actual-pr-recheck"
    pr_identity(scope)


def main():
    global STAGE
    trusted_head, trusted_tree = trusted_environment()
    STAGE = "trusted-scope-record"
    scope = load_scope()
    verify_scope(scope)
    # This is not a native/proof acceptance record or independent-review attestation.
    data = {"schema": 1, "kind": "ordinary-provenance-only", "status": "matched",
            "trusted_head": trusted_head, "trusted_tree": trusted_tree,
            "owner_push_observed": True, "run_id": os.environ["GITHUB_RUN_ID"],
            "scope_sha256": SCOPE_SHA, "base": scope["base"], "head": scope["head"],
            "tree": scope["tree"], "tracked_leaves": 271, "exact_delta": 7,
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
