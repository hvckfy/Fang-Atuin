"""Read-only actual source/physical graph identity on isolated hosted CI."""
import collections
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess

PIN = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
COMPILER = "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"
RATTLE = "external/rattle+/"
CALLS = "external/rattle++call_table+call_table/src/"
LOCAL = "external/atuin_protected_auth_flow+/"
SETUP = "external/bazel_tools/tools/genrule/genrule-setup.sh"
SAFE_SOURCE = re.compile(r"[A-Za-z0-9_.+/-]+")
CAP = 128 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def regular(path, cap=CAP):
    # The caller admits canonical source roots/aliases; the final regular
    # leaf is descriptor-bound and cannot be a FIFO or symlink substitute.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        first = os.fstat(stream.fileno())
        require(stat.S_ISREG(first.st_mode) and first.st_size <= cap, "wrong regular source type or cap")
        data = stream.read(cap + 1)
        final = os.fstat(stream.fileno())
    now = path.stat(follow_symlinks=False)
    def stamp(x):
        return x.st_dev, x.st_ino, x.st_size, x.st_mode, x.st_ctime_ns, x.st_mtime_ns
    require(len(data) == first.st_size and stamp(first) == stamp(final) == stamp(now),
            "source changed during physical read")
    return data, first


def git(root, *args, cap=128*1024*1024):
    result = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=60, check=False)
    require(result.returncode == 0 and not result.stderr and len(result.stdout)<=cap,
            "wrong exact Git source transaction")
    return result.stdout


def tree(root, head, *pathspec, directories=False):
    args = ["ls-tree", "-r", "-z", "--full-tree"]
    if directories:
        args.append("-t")
    data = git(root, *args, head, "--", *pathspec)
    require(data.endswith(b"\0"), "empty exact Git source inventory")
    rows = {}
    for value in data[:-1].split(b"\0"):
        meta, name = value.split(b"\t", 1)
        mode, role, digest = meta.decode("ascii").split(" ")
        name = name.decode("utf-8", errors="surrogateescape" if directories else "strict")
        require(name not in rows and re.fullmatch(r"[a-f0-9]{40}", digest) and
                ((mode,role) in (("100644","blob"),("100755","blob"),("120000","blob"),("040000","tree"))
                or (directories and (mode,role)==("160000","commit"))),
                "wrong exact Git source row")
        rows[name] = (mode, role, digest)
    return rows


def tracked_regular(root, rows, relative):
    # Pin every symlink component by its own Git blob, not merely the
    # same final bytes at an arbitrary target. The original Rattle source
    # intentionally has directory links (antt) and leaf links (std).
    require(SAFE_SOURCE.fullmatch(relative) and not relative.startswith("/") and
            ".." not in relative.split("/"), "wrong selected pinned source path")
    pending = collections.deque(relative.split("/"))
    done, links = [], []
    while pending:
        part = pending.popleft()
        if part in ("", "."):
            continue
        if part == "..":
            require(bool(done), "pinned source link escapes repository")
            done.pop()
            continue
        logical = "/".join([*done, part])
        path = root / logical
        require(logical in rows, "pinned source path absent from exact Git tree")
        mode, role, expected = rows[logical]
        observed = path.lstat()
        if stat.S_ISLNK(observed.st_mode):
            require(mode == "120000" and role == "blob" and len(links)<16,
                    "wrong selected pinned symlink kind or depth")
            target = os.readlink(path)
            require(target and not target.startswith("/") and "\x00" not in target
                    and blob(os.fsencode(target)) == expected, "wrong selected pinned symlink bytes")
            require(logical not in links, "pinned source symlink cycle")
            links.append(logical)
            pending.extendleft(reversed(target.split("/")))
        elif stat.S_ISDIR(observed.st_mode):
            require(role == "tree" and mode == "040000", "wrong selected pinned directory")
            done.append(part)
        else:
            require(not pending and role=="blob" and mode in ("100644","100755"),
                    "wrong selected pinned regular leaf")
            data, st = regular(path)
            require(blob(data) == expected and bool(st.st_mode & stat.S_IXUSR)==(mode=="100755"),
                    "wrong exact selected pinned regular bytes or mode")
            return path, data, {"blob":expected, "link_hops":len(links)}
    raise AssertionError("pinned source did not resolve to a regular leaf")


def root_from_setup():
    require(os.environ.get("RATTLE_COMMIT") == PIN and not os.environ.get("X86_MODEL"),
            "wrong exact setup Rattle commit or override")
    work = Path(os.environ["RATTLE_WORKSPACE"])
    require(work.is_absolute(), "wrong pinned workspace form")
    work = work.resolve(strict=True)
    root = work.parent
    require(work.name == "rattle" and git(root, "rev-parse", "HEAD") == (PIN+"\n").encode()
            and git(root, "rev-parse", "--show-toplevel") == (str(root)+"\n").encode()
            and git(root, "diff", "--exit-code", "HEAD", "--") == b"",
            "wrong exact clean upstream source")
    compiler, _ = regular(work/"build/rattle")
    require(sha(compiler)==COMPILER, "wrong installed compiler bytes")
    return work, root, tree(root,PIN,directories=True)


def observed_file(path):
    resolved = path.resolve(strict=True)
    data, st = regular(resolved)
    return resolved, data, st


def physical(work, report, execution, install, upstream, call_table):
    workspace, root, pinned = upstream
    directory = report["directory"]
    actual_compiler, data, mode = observed_file(execution / directory / RATTLE / "rattle")
    require(sha(data)==COMPILER and mode.st_mode & stat.S_IXUSR,
            "wrong actual configured compiler bytes")
    selected = {name for row in report["records"].values() for name in row["inputs"]
                if not name.startswith("bazel-out/")}
    require(bool(selected), "empty actual selected source inventory")
    rows, seen_calls = {}, set()
    for name in sorted(selected):
        require(SAFE_SOURCE.fullmatch(name) and not name.startswith("/") and
                ".." not in name.split("/"), "wrong physical graph source path")
        actual, data, observed = observed_file(execution/name)
        result = {"sha256":sha(data), "bytes":len(data)}
        if name == RATTLE+"build/rattle":
            expected, want = workspace/"build/rattle", regular(workspace/"build/rattle")[0]
            require(sha(want)==COMPILER and sha(data)==COMPILER, "wrong compiler source bytes")
        elif name.startswith(RATTLE):
            expected, want, pin = tracked_regular(root,pinned,"rattle/"+name.removeprefix(RATTLE))
            result.update(pin)
        elif name.startswith(CALLS):
            relative = name.removeprefix(CALLS)
            require(relative in call_table and result["sha256"] == call_table[relative]
                    and not (observed.st_mode & stat.S_IXUSR), "wrong generated call-table bytes")
            seen_calls.add(relative)
            result["kind"] = "generated-pinned-call-table"
            rows[name] = result
            continue
        elif name == SETUP:
            expected = install/"embedded_tools"/"tools"/"genrule"/"genrule-setup.sh"
            want = regular(expected.resolve(strict=True))[0]
        elif name.startswith(LOCAL):
            require(report["mode"]=="consumer", "unexpected external package source")
            expected = work.parent/name.removeprefix(LOCAL)
            want = regular(expected)[0]
            require(actual.samefile(expected), "wrong actual independent consumer source owner")
        else:
            allowed = {"src/lib.rt","src/policy.rt","src/tests.rt","proofs/Lib.antt"} if report["mode"]=="native" else {"src/main.rt"}
            require(name in allowed, "unexpected physical package input")
            expected = work/name
            want = regular(expected)[0]
            require(actual.samefile(expected), "wrong actual local package source owner")
        require(data==want, "actual graph source bytes differ from selected owner")
        result["same_file"] = actual.samefile(expected)
        rows[name] = result
    require(seen_calls == set(call_table), "wrong actual generated call-table inventory")
    return {"selected_sources":rows,"compiler_sha256":sha(regular(actual_compiler)[0]),
            "source_count":len(rows)}
