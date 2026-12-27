"""Verify the independently owner-published ordinary provenance for an exact current subject.

This module admits identity only. Existing native/proof/provider/recovery gates
and their original evidence are mandatory. Never execute external source.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "hvckfy/Fang-Atuin"
REPO_ID = 1509380187
OWNER_ID = 174900658
OWNER = "hvckfy"
PREFIX = "review/status-owner-v1-pr-"
AUTHORITY_PATHS = (".github/workflows/status-owner-scope-v1.yml", "ci/status-owner-scope-v1/verify.py", "ci/status-owner-scope-v1/scope.json", "ci/status-owner-scope-v1/README.md")
AUTHORITY_PINS = {AUTHORITY_PATHS[0]: "2675e3717c539e41a8b90584bd4424f744487b4f",
                  AUTHORITY_PATHS[1]: "6a229b5db61d3b7cd5c65d6c8a1cb8af8d02b855",
                  AUTHORITY_PATHS[3]: "7e5d5738a635634f538f2dd9ff945f6aa844ee19"}
GATE_PATHS = (".github/workflows/protected-record-owner.yml", "packages/atuin-protected-record-owner/ci/check_hosted.py")
HISTORICAL = {"pr": 51, "head": "8504c90b9413c1b5961d0273e5446e421b90055e", "base": "0737225e81cff18a02945ea58bfb3a4c2eaea497", "run": 52041320527, "checkerGit": "6b3c55a40c4c67dde5e56465adc4be25eb9cf42f", "workflowGit": "98633bea89c7dcd6b4c3917ff57a10b2afd68d26"}
UPSTREAMS = ("hvckfy/Rattle-Fang", "anthropics/rattle")
MAX_SCOPE = 256 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
MAX_RECEIPT = 64 * 1024
HEX = re.compile(r"[0-9a-f]{40}")


def require(condition):
    if not condition:
        raise ValueError("current scope provenance mismatch")


def oid(value):
    require(type(value) is str and HEX.fullmatch(value) is not None)
    return value


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result)
        result[key] = value
    return result


def decode(raw):
    return json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=unique_object)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def public_response(url, limit):
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                  "User-Agent": "atuin-current-scope"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
        require(response.status == 200 and response.geturl() == url)
        raw = response.read(limit + 1)
    require(0 < len(raw) <= limit)
    return raw


def get(path, query=""):
    # Paths and queries are locally constructed from bounded numeric/Git identifiers.
    require(re.fullmatch(r"/repos/hvckfy/Fang-Atuin/(?:pulls/[1-9][0-9]{0,9}|commits/[0-9a-f]{40}/pulls|"
                         r"actions/runs(?:/[1-9][0-9]{0,19}(?:/jobs|/artifacts|/attempts/[1-9][0-9]{0,7}(?:/jobs)?)?)?|"
                         r"git/(?:refs/heads/(?:main|review/status-owner-v1-pr-[1-9][0-9]{0,9}-[0-9a-f]{40})|"
                         r"commits/[0-9a-f]{40}|trees/[0-9a-f]{40}|blobs/[0-9a-f]{40}))", path) is not None)
    require(query == "" or re.fullmatch(r"\?(?:recursive=1|per_page=100|event=(?:push|pull_request)&head_sha=[0-9a-f]{40}&per_page=100)", query) is not None)
    return decode(public_response("https://api.github.com" + path + query, MAX_RESPONSE))


def endpoint(suffix, query=""):
    return get("/repos/" + REPO + "/" + suffix, query)


def commit(commit_id):
    data = endpoint("git/commits/" + oid(commit_id))
    require(data["sha"] == commit_id)
    oid(data["tree"]["sha"])
    return data


def complete_roster(tree):
    data = endpoint("git/trees/" + oid(tree), "?recursive=1")
    require(data["sha"] == tree and data["truncated"] is False and
            type(data["tree"]) is list and len(data["tree"]) <= 4096)
    rows = []
    paths = set()
    for entry in data["tree"]:
        path = entry["path"]
        require(type(path) is str and 0 < len(path) <= 1024 and path not in paths and
                not path.startswith("/") and "\x00" not in path and
                all(x not in ("", ".", "..") for x in path.split("/")))
        paths.add(path)
        oid(entry["sha"])
        if entry["type"] == "tree":
            require(entry["mode"] == "040000")
            continue
        row = [path, entry["mode"], entry["type"], entry["sha"], entry["size"]]
        scope_row(row)
        rows.append(row)
    return sorted(rows, key=lambda row: row[0])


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


def parse_scope(raw):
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
    return scope

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\x00" + data).hexdigest()


def listed(result, field):
    rows = result[field]
    require(type(rows) is list and type(result["total_count"]) is int and
            len(rows) == result["total_count"] and len(rows) <= 100)
    return rows


def exactly(rows):
    require(len(rows) == 1)
    return rows[0]


def numeric(value):
    exact_int(value, 1, (1 << 63) - 1)
    return str(value)


def time_label(value):
    require(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is not None)
    return value


def owner_run(run):
    require(run["actor"]["id"] == OWNER_ID and run["actor"]["login"] == OWNER and
            run["triggering_actor"]["id"] == OWNER_ID and run["triggering_actor"]["login"] == OWNER)


def run_repository(run):
    require(run["repository"]["id"] == REPO_ID and run["head_repository"]["id"] == REPO_ID)


def actual_run(run_id):
    run = endpoint("actions/runs/" + numeric(run_id))
    require(run["id"] == run_id)
    run_repository(run)
    return run


def receipt_archive(artifact, token):
    count = artifact["size_in_bytes"]
    exact_int(count, 1, MAX_RECEIPT)
    expected = artifact["digest"]
    require(type(expected) is str and re.fullmatch(r"sha256:[0-9a-f]{64}", expected) is not None)
    url = "https://api.github.com/repos/" + REPO + "/actions/artifacts/" + numeric(artifact["id"]) + "/zip"
    require(type(token) is str and 0 < len(token) <= 4096 and "\x00" not in token and "\r" not in token and "\n" not in token)
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                  "User-Agent": "atuin-current-scope",
                                                  "Authorization": "Bearer " + token})
    # Authentication is limited to this fixed canonical API request. NoRedirect
    # prevents forwarding it; the existing restricted storage GET is tokenless.
    # Neither a token nor a redirect URL is logged or retained.
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            require(response.status == 200 and response.geturl() == url)
            raw = response.read(MAX_RECEIPT + 1)
    except urllib.error.HTTPError as error:
        require(error.code == 302)
        location = error.headers.get("Location", "")
        error.close()
        target = urllib.parse.urlsplit(location)
        require(target.scheme == "https" and target.hostname is not None and
                re.fullmatch(r"[a-z0-9]+\.blob\.core\.windows\.net", target.hostname) is not None and
                target.port in (None, 443) and target.username is None and target.password is None and not target.fragment)
        raw = public_response(location, MAX_RECEIPT)
    require(len(raw) == count and "sha256:" + hashlib.sha256(raw).hexdigest() == expected)
    return raw


def private_archive_directory():
    env = os.environ
    require(env.get("RUNNER_ENVIRONMENT") == "github-hosted" and env.get("RUNNER_OS") == "Linux")
    run, attempt = env["GITHUB_RUN_ID"], env["GITHUB_RUN_ATTEMPT"]
    require(re.fullmatch(r"[1-9][0-9]{0,19}", run) is not None and
            re.fullmatch(r"[1-9][0-9]{0,7}", attempt) is not None and
            env["MODE"] in ("isolated", "system") and env["PART"] in ("positive", "mutations"))
    root = Path(env["RUNNER_TEMP"])
    require(root.is_absolute() and root.is_dir())
    return root / ("atuin-status-owner-authority-" + run + "-" + attempt + "-" + env["MODE"] + "-" + env["PART"])


def open_private_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
    except Exception:
        os.close(fd)
        raise
    return fd


def private_file(info):
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and
            stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1 and
            0 < info.st_size <= MAX_RECEIPT)


def stage_archive(raw):
    require(0 < len(raw) <= MAX_RECEIPT)
    directory = private_archive_directory()
    directory.mkdir(mode=0o700)
    fd = open_private_directory(directory)
    try:
        file_fd = os.open("receipt.zip", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                          0o600, dir_fd=fd)
        with os.fdopen(file_fd, "wb") as file:
            file.write(raw)
            file.flush()
            private_file(os.fstat(file.fileno()))
    finally:
        os.close(fd)


def read_staged_archive():
    directory = private_archive_directory()
    fd = open_private_directory(directory)
    try:
        info = os.stat("receipt.zip", dir_fd=fd, follow_symlinks=False)
        private_file(info)
        file_fd = os.open("receipt.zip", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            before = os.fstat(file_fd)
            private_file(before)
            require((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) ==
                    (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns))
            with os.fdopen(file_fd, "rb", closefd=False) as file:
                raw = file.read(MAX_RECEIPT + 1)
            after = os.fstat(file_fd)
            final_entry = os.stat("receipt.zip", dir_fd=fd, follow_symlinks=False)
            private_file(after)
            private_file(final_entry)
            require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                    (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) ==
                    (final_entry.st_dev, final_entry.st_ino, final_entry.st_size,
                     final_entry.st_mtime_ns, final_entry.st_ctime_ns) and
                    len(raw) == before.st_size)
        finally:
            os.close(file_fd)
    finally:
        os.close(fd)
    return raw


def cleanup_staged_archive():
    directory = private_archive_directory()
    try:
        fd = open_private_directory(directory)
    except FileNotFoundError:
        return
    try:
        opened = os.fstat(fd)
        try:
            file = os.stat("receipt.zip", dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            require(stat.S_ISREG(file.st_mode) and file.st_uid == os.getuid() and
                    stat.S_IMODE(file.st_mode) == 0o600 and file.st_nlink == 1)
            os.unlink("receipt.zip", dir_fd=fd)
        remaining = os.fstat(fd)
        visible = directory.lstat()
        require((opened.st_dev, opened.st_ino) == (remaining.st_dev, remaining.st_ino) ==
                (visible.st_dev, visible.st_ino) and stat.S_ISDIR(visible.st_mode))
        directory.rmdir()
    finally:
        os.close(fd)


def receipt_bytes(artifact, staging=None):
    # The native/proof caller receives no token and trusts no locally
    # asserted manifest. It revalidates the original archive against the
    # fresh immutable public artifact metadata and canonical receipt.
    if staging is None:
        require("ATUIN_AUTHORITY_ARCHIVE_TOKEN" not in os.environ)
        raw = read_staged_archive()
    else:
        require(staging["raw"] is None)
        raw = receipt_archive(artifact, staging.pop("token"))
    count = artifact["size_in_bytes"]
    exact_int(count, 1, MAX_RECEIPT)
    expected = artifact["digest"]
    require(type(expected) is str and re.fullmatch(r"sha256:[0-9a-f]{64}", expected) is not None and
            len(raw) == count and "sha256:" + hashlib.sha256(raw).hexdigest() == expected)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()
        require(len(members) == 1 and members[0].filename == "receipt.json" and
                0 < members[0].file_size <= MAX_RECEIPT and not members[0].is_dir())
        with archive.open(members[0]) as member:
            data = member.read(MAX_RECEIPT + 1)
        require(len(data) == members[0].file_size and archive.testzip() is None)
    if staging is not None:
        staging["raw"] = raw
    return data


def verify_authority(pr, staging=None):
    number = pr["number"]
    exact_int(number, 1, 9999999999)
    base, head = oid(pr["base"]["sha"]), oid(pr["head"]["sha"])
    base_commit, head_commit = commit(base), commit(head)
    base_tree, head_tree = base_commit["tree"]["sha"], head_commit["tree"]["sha"]
    require([p["sha"] for p in head_commit["parents"]] == [base])
    branch = PREFIX + str(number) + "-" + head
    ref = endpoint("git/refs/heads/" + branch)
    require(ref["ref"] == "refs/heads/" + branch and ref["object"]["type"] == "commit")
    authority_head = oid(ref["object"]["sha"])
    authority = commit(authority_head)
    authority_tree = authority["tree"]["sha"]
    require([p["sha"] for p in authority["parents"]] == [base])
    base_rows, head_rows = complete_roster(base_tree), complete_roster(head_tree)
    authority_rows = complete_roster(authority_tree)
    bb, hb, ab = ({row[0]: row for row in rows} for rows in (base_rows, head_rows, authority_rows))
    require(set(AUTHORITY_PATHS).isdisjoint(bb) and set(ab) == set(bb) | set(AUTHORITY_PATHS) and
            all(ab[path] == row for path, row in bb.items()) and
            all(ab[path][3] == digest for path, digest in AUTHORITY_PINS.items()))
    desc_row = ab[AUTHORITY_PATHS[2]]
    require(0 < desc_row[4] <= MAX_SCOPE)
    data = endpoint("git/blobs/" + desc_row[3])
    require(data["sha"] == desc_row[3] and data["size"] == desc_row[4] and data["encoding"] == "base64")
    encoded = data["content"]
    require(type(encoded) is str and len(encoded) <= (MAX_SCOPE * 2))
    raw = base64.b64decode(encoded.replace("\n", ""), validate=True)
    require(len(raw) == desc_row[4] and git_blob(raw) == desc_row[3])
    scope = parse_scope(raw)
    require(scope["pr"] == number and scope["base"] == base and scope["baseTree"] == base_tree and
            scope["head"] == head and scope["tree"] == head_tree and
            scope["baseRoster"] == base_rows and scope["candidateRoster"] == head_rows and
            scope["gate"] == [hb[path] for path in GATE_PATHS])
    delta = [[bb.get(path), hb.get(path)] for path in sorted(set(bb) | set(hb)) if bb.get(path) != hb.get(path)]
    require(delta == scope["expectedDelta"])
    # The generic authority has checked only two declared external roots.
    # Actual source/pin review is a separate independent requirement.
    runs = listed(endpoint("actions/runs", "?event=push&head_sha=" + authority_head + "&per_page=100"), "workflow_runs")
    selected = exactly([r for r in runs if r["path"] == AUTHORITY_PATHS[0] and r["head_branch"] == branch])
    run = actual_run(selected["id"])
    require(run["path"] == AUTHORITY_PATHS[0] and run["head_branch"] == branch and
            run["head_sha"] == authority_head and run["event"] == "push" and
            run["run_attempt"] == 1 and run["status"] == "completed" and run["conclusion"] == "success")
    owner_run(run)
    jobs = listed(endpoint("actions/runs/" + numeric(run["id"]) + "/jobs", "?per_page=100"), "jobs")
    job = exactly(jobs)
    require(job["name"] == "ordinary-provenance" and job["status"] == "completed" and job["conclusion"] == "success" and
            job["run_id"] == run["id"] and job["run_attempt"] == 1 and job["head_sha"] == authority_head)
    artifacts = listed(endpoint("actions/runs/" + numeric(run["id"]) + "/artifacts", "?per_page=100"), "artifacts")
    artifact = exactly(artifacts)
    require(artifact["name"] == "atuin-status-owner-v1-provenance-1" and artifact["expired"] is False)
    associated = artifact["workflow_run"]
    require(type(associated) is dict and associated["id"] == run["id"] and
            associated["repository_id"] == REPO_ID and associated["head_repository_id"] == REPO_ID and
            associated["head_branch"] == branch and associated["head_sha"] == authority_head)
    require(time_label(run["created_at"]) <= time_label(run["run_started_at"]) <=
            time_label(job["started_at"]) <= time_label(artifact["created_at"]) <=
            time_label(artifact["updated_at"]) <= time_label(job["completed_at"]) <= time_label(run["updated_at"]))
    receipt = decode(receipt_bytes(artifact, staging))
    expected = {"schema": 1, "kind": "ordinary-provenance-only", "status": "matched",
                "trusted_head": authority_head, "trusted_tree": authority_tree,
                "owner_push_observed": True, "run_id": numeric(run["id"]),
                "scope_sha256": hashlib.sha256(raw).hexdigest(), "repositoryId": REPO_ID,
                "ownerId": OWNER_ID, "pr": number, "base": base, "baseTree": base_tree,
                "head": head, "tree": head_tree, "authority_rows": [ab[path] for path in AUTHORITY_PATHS],
                "tracked_leaves": len(head_rows), "exact_delta": len(delta),
                "native_or_proof_acceptance": False}
    require(type(receipt) is dict and json.dumps(receipt, sort_keys=True, separators=(",", ":")) ==
            json.dumps(expected, sort_keys=True, separators=(",", ":")))
    # Branch is discovery only; a moved ref or inconclusive public receipt
    # explicitly refuses. Independent human review validates owner action.
    require(endpoint("git/refs/heads/" + branch)["object"]["sha"] == authority_head)
    return scope, time_label(run["updated_at"])


def actual_pr(number):
    pr = endpoint("pulls/" + numeric(number))
    require(pr["number"] == number and pr["base"]["ref"] == "main" and
            pr["base"]["repo"]["id"] == REPO_ID and pr["head"]["repo"]["id"] == REPO_ID)
    return pr


def premerge_status(pr, approved_at):
    head = oid(pr["head"]["sha"])
    runs = listed(endpoint("actions/runs", "?event=pull_request&head_sha=" + head + "&per_page=100"), "workflow_runs")
    # GitHub's exact observed historical run has an empty pull_requests
    # array. Require the independent canonical commit-to-PR association to
    # be unique instead; a populated run association must agree as well.
    related = endpoint("commits/" + head + "/pulls", "?per_page=100")
    require(type(related) is list and 0 < len(related) < 100)
    link = exactly([r for r in related if r["base"]["ref"] == "main" and r["head"]["sha"] == head])
    require(link["number"] == pr["number"] and link["merge_commit_sha"] == pr["merge_commit_sha"])
    selected = exactly([r for r in runs if r["path"] == GATE_PATHS[0] and r["status"] == "completed" and
                       r["conclusion"] == "success"])
    require(type(selected["pull_requests"]) is list and
            (not selected["pull_requests"] or [p["number"] for p in selected["pull_requests"]] == [pr["number"]]))
    run = actual_run(selected["id"])
    require(run["event"] == "pull_request" and run["head_sha"] == head and run["path"] == GATE_PATHS[0] and
            run["status"] == "completed" and run["conclusion"] == "success")
    require(time_label(run["updated_at"]) < time_label(pr["merged_at"]))
    jobs = listed(endpoint("actions/runs/" + numeric(run["id"]) + "/jobs", "?per_page=100"), "jobs")
    names = {f"status-owner ({provider}, {part})" for provider in ("isolated", "system") for part in ("positive", "mutations")}
    require(len(jobs) == 4 and {j["name"] for j in jobs} == names and
            all(j["status"] == "completed" and j["conclusion"] == "success" and
                approved_at <= time_label(j["started_at"]) <= time_label(j["completed_at"]) < time_label(pr["merged_at"]) for j in jobs))


def admitted_main_push(head, merged_at, manual_run):
    runs = listed(endpoint("actions/runs", "?event=push&head_sha=" + head + "&per_page=100"), "workflow_runs")
    selected = exactly([r for r in runs if r["path"] == GATE_PATHS[0] and r["head_branch"] == "main" and
                       r["status"] == "completed" and r["conclusion"] == "success"])
    run = actual_run(selected["id"])
    require(run["event"] == "push" and run["head_sha"] == head and run["path"] == GATE_PATHS[0] and
            run["head_branch"] == "main" and run["status"] == "completed" and run["conclusion"] == "success")
    jobs = listed(endpoint("actions/runs/" + numeric(run["id"]) + "/jobs", "?per_page=100"), "jobs")
    names = {f"status-owner ({provider}, {part})" for provider in ("isolated", "system") for part in ("positive", "mutations")}
    require(len(jobs) == 4 and {j["name"] for j in jobs} == names and
            all(j["status"] == "completed" and j["conclusion"] == "success" and
                time_label(merged_at) <= time_label(j["started_at"]) <= time_label(j["completed_at"]) < time_label(manual_run["created_at"]) for j in jobs))


def current_pr_attempt(run, approved_at, env):
    # The matrix can have queued siblings. Each of the four jobs must bind
    # itself to its own current attempt and start strictly after approval;
    # every already-started sibling must also be fresh. No job may infer
    # that another queued job has started or passed.
    attempt = run["run_attempt"]
    exact_int(attempt, 1, 99999999)
    suffix = "actions/runs/" + numeric(run["id"]) + "/attempts/" + str(attempt)
    actual = endpoint(suffix)
    run_repository(actual)
    require(actual["id"] == run["id"] and actual["run_attempt"] == attempt and
            actual["event"] == "pull_request" and actual["path"] == GATE_PATHS[0] and
            actual["head_sha"] == run["head_sha"] and actual["status"] == "in_progress")
    jobs = listed(endpoint(suffix + "/jobs", "?per_page=100"), "jobs")
    names = {f"status-owner ({provider}, {part})" for provider in ("isolated", "system") for part in ("positive", "mutations")}
    require(0 < len(jobs) <= 4 and len({j["name"] for j in jobs}) == len(jobs) and
            all(j["name"] in names and j["run_id"] == run["id"] and j["run_attempt"] == attempt and
                j["head_sha"] == run["head_sha"] for j in jobs))
    name = f"status-owner ({env.get('MODE')}, {env.get('PART')})"
    require(env.get("GITHUB_JOB") == "status-owner" and name in names)
    job = exactly([j for j in jobs if j["name"] == name])
    require(job["status"] == "in_progress" and job["completed_at"] is None)
    for sibling in jobs:
        started = sibling["started_at"]
        if started is None:
            require(sibling["status"] == "queued")
            continue
        require(approved_at < time_label(actual["created_at"]) <= time_label(started) and
                approved_at < time_label(actual["run_started_at"]) <= time_label(started))
    require(job["started_at"] is not None)


def approved_current(head, base, tree, staging=None):
    """Return exact approved roster only; never grant a native/proof result."""
    env = os.environ
    require(env.get("GITHUB_REPOSITORY") == REPO and env.get("GITHUB_REPOSITORY_ID") == str(REPO_ID))
    event = env.get("GITHUB_EVENT_NAME")
    require(event in ("pull_request", "push", "workflow_dispatch"))
    raw_path = Path(env["GITHUB_EVENT_PATH"])
    require(raw_path.is_file() and raw_path.stat().st_size <= MAX_RESPONSE)
    with raw_path.open("rb") as file:
        raw = file.read(MAX_RESPONSE + 1)
    require(0 < len(raw) <= MAX_RESPONSE)
    payload = decode(raw)
    run_id = int(env["GITHUB_RUN_ID"])
    run = actual_run(run_id)
    require(run["event"] == event and run["path"] == GATE_PATHS[0] and run["head_sha"] == head and
            str(run["run_attempt"]) == env.get("GITHUB_RUN_ATTEMPT"))
    if event == "pull_request":
        event_pr = payload["pull_request"]
        pr = actual_pr(event_pr["number"])
        require(pr["state"] == "open" and pr["merged"] is False and
                pr["head"]["sha"] == head and pr["base"]["sha"] == base and
                event_pr["head"]["sha"] == head and event_pr["base"]["sha"] == base and
                endpoint("git/refs/heads/main")["object"]["sha"] == base)
        scope, approved_at = verify_authority(pr, staging)
        current_pr_attempt(run, approved_at, env)
        rechecked = actual_pr(pr["number"])
        require(scope["tree"] == tree and rechecked["state"] == "open" and rechecked["merged"] is False and
                rechecked["head"]["sha"] == head and rechecked["base"]["sha"] == base and
                endpoint("git/refs/heads/main")["object"]["sha"] == base)
    else:
        require(env.get("GITHUB_REF") == "refs/heads/main" and run["head_branch"] == "main" and
                endpoint("git/refs/heads/main")["object"]["sha"] == head)
        related = endpoint("commits/" + oid(head) + "/pulls", "?per_page=100")
        require(type(related) is list and 0 < len(related) < 100)
        link = exactly([r for r in related if r.get("merge_commit_sha") == head and r["base"]["ref"] == "main"])
        pr = actual_pr(link["number"])
        require(pr["merged"] is True and pr["state"] == "closed" and pr["merge_commit_sha"] == head)
        scope, approved_at = verify_authority(pr, staging)
        merged = commit(head)
        require([p["sha"] for p in merged["parents"]] == [scope["base"], scope["head"]] and
                merged["tree"]["sha"] == tree == scope["tree"] and approved_at < time_label(pr["merged_at"]))
        if event == "push":
            require(payload["ref"] == "refs/heads/main" and payload["before"] == base == scope["base"] and
                    payload["after"] == head and payload["forced"] is False)
        else:
            require(base == head and run["run_attempt"] == 1)
            owner_run(run)
            admitted_main_push(head, pr["merged_at"], run)
        premerge_status(pr, approved_at)
        require(endpoint("git/refs/heads/main")["object"]["sha"] == head)
    return scope["candidateRoster"]


if __name__ == "__main__":
    phase = "entry"
    try:
        require(len(sys.argv) == 2)
        token = os.environ.pop("ATUIN_AUTHORITY_ARCHIVE_TOKEN", None)
        if sys.argv[1] == "--stage-archive":
            phase = "acquisition"
            require(token is not None)
            head, base = oid(os.environ["ATUIN_HEAD"]), oid(os.environ["ATUIN_BASE"])
            tree = commit(head)["tree"]["sha"]
            staging = {"token": token, "raw": None}
            token = None
            approved_current(head, base, tree, staging)
            require(staging["raw"] is not None)
            phase = "private staging"
            stage_archive(staging["raw"])
            print("Exact owner provenance archive staged; native/proof acceptance not established")
        elif sys.argv[1] == "--cleanup-archive":
            phase = "cleanup"
            require(token is None)
            cleanup_staged_archive()
        else:
            require(False)
    except Exception as error:
        if phase == "acquisition":
            if (isinstance(error, (TimeoutError, ConnectionError)) or
                    (isinstance(error, urllib.error.URLError) and
                     not isinstance(error, urllib.error.HTTPError))):
                phase = "remote acquisition I/O"
            else:
                phase = "acquisition or receipt refused"
        try:
            print("Owner provenance archive phase refused: " + phase, file=sys.stderr)
        except Exception:
            pass
        raise SystemExit("Exact owner provenance archive stage or cleanup refused") from None
