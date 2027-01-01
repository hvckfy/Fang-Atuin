"""Approved Stage 3 repeat on the fixed disposable integration fixture.

No connection strings, user data or external host arguments. Run from the
candidate root after placing the two comparison binaries in bazel-bin/.
"""
import itertools
import json
import os
from pathlib import Path
import platform
import re
import statistics
import sys
import tempfile

import integration as app
import compare as bench
import oracle as ref
from oracle import need


def database_clock():
    pid = int(ref.command(["docker", "inspect", "-f", "{{.State.Pid}}", app.CID]).stdout)
    group = Path(f"/proc/{pid}/cgroup").read_text().strip()
    need(group.startswith("0::/") and app.CID in group, "need dedicated postgres cgroup v2")
    stat = Path("/sys/fs/cgroup") / group[4:] / "cpu.stat"

    def read():
        return int(dict(line.split() for line in stat.read_text().splitlines())["usage_usec"])

    return read


def reset():
    ref.pg_identity(app.CID)
    ref.pg(app.CID, "TRUNCATE TABLE public.store, public.sessions, "
           "sync_private.sessions, public.users RESTART IDENTITY CASCADE;")


def save(name, value):
    (app.EVIDENCE / name).write_text(json.dumps(value, indent=2) + "\n")


def sequence(block, versions):
    targets = [(name, scoped) for name in versions for scoped in (False, True)]
    if block % 2:
        targets = [(name, not scoped) for name, scoped in targets]
    targets.insert(len(targets) if block % 2 else 0, ("upstream", False))
    return targets


def diagnose(port, source, log, *, batches=False):
    # Serial requests outside timed runs. Skip setup and eight warmups.
    token = app.call(port, "POST", "/register", 200, data=dict(
        username="diagnostic", email="diag@example.invalid",
        password=os.urandom(24).hex()))["session"]
    app.call(port, "POST", bench.BASE, 200, token, source)
    result = {}
    cases = [("upload", 1), ("download", 0)]
    if batches:
        cases.extend([("upload", 10), ("upload", 100)])
    for mode, batch in cases:
        stream = {0: 0, 1: 0, 10: 1, 100: 2}[batch]
        plans, _ = bench.plan(source, mode, stream, samples=40, batch_size=batch)
        for i, (method, path, body) in enumerate(plans[:40]):
            if i == 8:
                start = log.tell()
            answer = app.call(port, method, path, 200, token, json.loads(body) if body else None)
            if method == "GET":
                need([ref.wire_record(item) for item in answer] ==
                     [ref.wire_record(item) for item in source], "diagnostic page mismatch")
        end = log.tell()
        log.seek(start)
        trace = log.read(end-start).decode("ascii")
        counts = re.findall(r"sync exchanges=(\d+) hits=(\d+) tls_reads=(\d+) resets=(\d+) exchange_ns=(\d+)", trace)
        need(len(counts) == 32, "incomplete driver counters")
        stages = {}
        for label, duration in re.findall(r"sync ([a-z_-]+) us=(\d+)", trace):
            stages.setdefault(label, []).append(int(duration))
        keys = ["exchanges", "hits", "tls_reads", "resets", "exchange_ns"]
        name = f"upload-{batch}" if batch > 1 else mode
        result[name] = dict(samples=len(counts), mean=dict(zip(
            keys, (statistics.mean(map(int, col)) for col in zip(*counts)))),
            stage_median_us={key: statistics.median(v) for key, v in stages.items()})
    return result


def main():
    need(sys.argv[1:] == ["--compare", "--matrix"], "explicit repeat opt-in required")
    files = {name: Path("bazel-bin", name).resolve(strict=True)
             for name in ("original", "pinned")}
    files["candidate"] = app.CANDIDATE
    source = app.main()
    need(len(source) == 100, "missing accepted source page")
    cores = sorted(os.sched_getaffinity(0))
    need(len(cores) == 8, "eight available logical CPUs required")
    server, pg, client = cores[:2], cores[2:-1], cores[-1:]
    ref.pg_identity(app.CID)
    ref.command(["docker", "update", "--cpuset-cpus", ",".join(map(str, pg)), app.CID])
    db_cpu = database_clock()
    versions = list(itertools.permutations(files))
    save("environment.json", dict(
        commit=os.environ["GITHUB_SHA"], kernel=platform.release(), server=server,
        postgres=pg, generator=client, client=ref.VERSION, pg_image=ref.PG_IMAGE,
        pool_limit=100, requests_per_connection=bench.CONNECTION_REQUESTS,
        sessions=bench.STREAMS, pairs=len(versions), tick_hz=bench.TICKS,
        fixture_sha256=ref.sha(ref.canonical(source)), samples_per_stream=bench.SAMPLES,
        binary_sha256={k: ref.sha(v.read_bytes()) for k, v in files.items()},
        upstream_sha256=ref.sha((app.ROOT / "atuin-server").read_bytes())))
    rows, diagnostics = [], {}
    for block, order in enumerate(versions):
        for mode in bench.MODES:
            for name, scoped in sequence(block, order):
                reset()
                if name in files:
                    app.CANDIDATE = files[name]
                port = ref.choose_port()
                target = name if name == "upstream" else name + ("-scoped" if scoped else "-strict")
                os.sched_setaffinity(0, server)
                with app.process(name == "upstream", port, scoped) as proc:
                    os.sched_setaffinity(0, client)
                    need(os.sched_getaffinity(proc.pid) == set(server), "server affinity mismatch")
                    rows.append(bench.trial(proc, port, target, block, mode, source, database_cpu=db_cpu))
                save("results.json", rows)
    # No tracing enabled in any of the timed processes above.
    for name, executable in files.items():
        app.CANDIDATE = executable
        for scoped in (False, True):
            reset()
            port = ref.choose_port()
            os.sched_setaffinity(0, server)
            with tempfile.TemporaryFile(dir=app.ROOT, buffering=0) as log:
                with app.process(False, port, scoped, trace_file=log):
                    os.sched_setaffinity(0, client)
                    target = name + ("-scoped" if scoped else "-strict")
                    diagnostics[target] = diagnose(port, source, log)
            save("diagnostics.json", diagnostics)
    print("Completed matched matrix and driver diagnostics", flush=True)


if __name__ == "__main__":
    main()
