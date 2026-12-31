"""Dedicated Stage 3 upload comparison. Requires the fresh disposable fixture.

Run python3 -B -u fixtures/upstream-client-reference/batches.py --compare --batches
from the candidate root with bazel-bin/original and bazel-bin/fang_atuin.
Use the fresh loopback fixture, RUNNER_TEMP and GITHUB_SHA from repeat.py.
This truncates the fixture tables between targets. No ordinary CI entry point.
Use --compare --long-batches on a second fresh fixture for a separate
4096-request single-upload control and 1024 requests at each larger size.

Each results.json row represents four streams. RPS and latency count HTTP
operations. records_per_second counts only inserted records, excluding the
100 seeded records per account. The upload cases measure 2048, 512 and 128
requests respectively. For the latter two, nearest-rank p99.9 is the maximum.
Each connection serves at most 64 measured requests. CPU ticks and five-ms
RSS samples have limited resolution on short trials.

Two read-only observations bracket the timed section, outside the CPU
measurements. pg_stat_wal deltas can include earlier work and omit recent
activity until backends publish statistics. WAL times require track_wal_io_timing.
The insertion LSN also spans background work and alignment. Neither measure
isolates the service's own I/O or time waiting on durable commits.
"""
import os
from pathlib import Path
import platform
import sys
import tempfile

import compare as bench
import integration as app
import oracle as ref
from oracle import need
import repeat


# (mode, records per POST, operations per stream)
WORKLOADS = (("upload", 1, 512), ("upload", 10, 128), ("upload", 100, 32),
             ("download", 0, 512), ("mixed", 1, 512))
TARGETS = ("upstream", "original-strict", "candidate-strict", "original-scoped", "candidate-scoped")
ORDERS = (TARGETS, TARGETS[::-1], TARGETS[3:] + TARGETS[:3])


def wal_reader():
    # Statistics may arrive late from pooled backends. Also sample the WAL
    # insertion position, independent of pg_stat_wal publication intervals.
    # Both are cluster-wide, including any background activity.
    def read():
        return ref.decode(ref.pg(app.CID, """
            SELECT pg_catalog.json_build_object(
                'reset', stats_reset,
                'timing', pg_catalog.current_setting('track_wal_io_timing')::boolean,
                'wal_insert_bytes', pg_catalog.pg_wal_lsn_diff(
                    pg_catalog.pg_current_wal_insert_lsn(), '0/0'),
                'wal_records', wal_records, 'wal_fpi', wal_fpi,
                'wal_bytes', wal_bytes, 'wal_buffers_full', wal_buffers_full,
                'wal_write', wal_write, 'wal_sync', wal_sync,
                'wal_write_time_ms', wal_write_time, 'wal_sync_time_ms', wal_sync_time)
            FROM pg_catalog.pg_stat_wal;
        """))

    initial = read()
    def snapshot():
        row = read()
        need(row.pop("reset") == initial["reset"] and row.pop("timing") == initial["timing"],
             "WAL observation policy changed")
        return row
    return initial["timing"], snapshot


def workload(source, mode, batch, samples):
    # Build once. Targets share the exact same HTTP paths and body bytes.
    plans = [bench.plan(source, mode, n, samples=samples, batch_size=batch)
             for n in range(bench.STREAMS)]
    sizes = [len(body) for _, _, body in plans[0][0] if body is not None]
    need(all(0 < size <= ref.LIMIT for size in sizes), "invalid batch body size")
    expected = samples // 2 if mode == "mixed" else samples * batch
    for requests, total in plans:
        need(len(requests) == samples and total == expected and
             [len(body) for _, _, body in requests if body is not None] == sizes,
             "unmatched stream plans")
    return plans


def main():
    long_run = sys.argv[1:] == ["--compare", "--long-batches"]
    need(long_run or sys.argv[1:] == ["--compare", "--batches"], "explicit batch comparison required")
    cases = (("upload", 1, 1024), ("upload", 10, 256), ("upload", 100, 256)) if long_run else WORKLOADS
    files = {"original": Path("bazel-bin/original").resolve(strict=True), "candidate": app.CANDIDATE}
    cores = sorted(os.sched_getaffinity(0))
    need(len(cores) == 8 and bench.STREAMS == 4, "expected eight CPUs and four streams")
    server, pg, client = cores[:2], cores[2:-1], cores[-1:]
    source = app.main()
    need(len(source) == 100, "missing accepted source page")
    ref.pg_identity(app.CID)
    ref.command(["docker", "update", "--cpuset-cpus", ",".join(map(str, pg)), app.CID])
    db_cpu = repeat.database_clock()
    timing, snapshot = wal_reader()
    plans = {case: workload(source, *case) for case in cases}
    repeat.save("environment.json", dict(
        commit=os.environ["GITHUB_SHA"], kernel=platform.release(), server=server,
        postgres=pg, generator=client, client=ref.VERSION, pg_image=ref.PG_IMAGE,
        pool_limit=100, requests_per_connection=bench.CONNECTION_REQUESTS,
        sessions=bench.STREAMS, pairs=len(ORDERS), orders=ORDERS, tick_hz=bench.TICKS,
        workloads=[dict(mode=mode, batch_size=batch, samples_per_stream=samples)
                   for mode, batch, samples in cases],
        track_wal_io_timing=timing, fixture_sha256=ref.sha(ref.canonical(source)),
        binary_sha256={k: ref.sha(v.read_bytes()) for k, v in files.items()},
        upstream_sha256=ref.sha((app.ROOT / "atuin-server").read_bytes())))

    rows = []
    for block, order in enumerate(ORDERS):
        for case in cases:
            mode, batch, samples = case
            for target in order:
                repeat.reset()
                name, _, policy = target.partition("-")
                if name in files:
                    app.CANDIDATE = files[name]
                port = ref.choose_port()
                os.sched_setaffinity(0, server)
                with app.process(name == "upstream", port, policy == "scoped") as proc:
                    os.sched_setaffinity(0, client)
                    need(os.sched_getaffinity(proc.pid) == set(server), "server affinity mismatch")
                    row = bench.trial(proc, port, target, block, mode, source,
                                      plans=plans[case], database_cpu=db_cpu, wal_snapshot=snapshot)
                need(row["batch_size"] == batch and row["operations"] == samples * bench.STREAMS,
                     "incomplete trial")
                rows.append(row)
                repeat.save("results.json", rows)
    need(len(rows) == len(cases) * len(ORDERS) * len(TARGETS), "incomplete matched blocks")
    if long_run:
        print("Completed 45 longer matched upload trials", flush=True)
        return

    # Only the separate serial diagnostic processes enable traces.
    diagnostics = {}
    for name, executable in files.items():
        app.CANDIDATE = executable
        for scoped in (False, True):
            repeat.reset()
            port = ref.choose_port()
            os.sched_setaffinity(0, server)
            with tempfile.TemporaryFile(dir=app.ROOT, buffering=0) as log:
                with app.process(False, port, scoped, trace_file=log):
                    os.sched_setaffinity(0, client)
                    target = name + ("-scoped" if scoped else "-strict")
                    diagnostics[target] = repeat.diagnose(port, source, log, batches=True)
            repeat.save("diagnostics.json", diagnostics)
    print("Completed 75 matched batch trials and serial diagnostics", flush=True)


if __name__ == "__main__":
    main()
