"""Manual #74 comparison on one fresh, disposable GitHub runner.

Run from the checkout with --compare --matrix74 after the candidate passes client acceptance.
The benchmark uses only the integration fixture and resets its tables per trial.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import platform
import re
from statistics import median
import sys
import tempfile

import batches
import compare as bench
import integration as app
import oracle as ref
from oracle import need
import repeat


UPSTREAM = ("upstream",)
STRICT = ("original-strict", "candidate-strict")
SCOPED = ("original-scoped", "candidate-scoped")
TARGETS = UPSTREAM + STRICT + SCOPED
# Keep the two builds of each writer adjacent. Each pair of targets runs
# in both orders three times, and upstream runs first, middle and last twice.
ORDERS = tuple(order for rotation in (TARGETS, STRICT + SCOPED + UPSTREAM,
                                      SCOPED + UPSTREAM + STRICT)
               for order in (rotation, rotation[::-1]))


def summary(rows, candidate, baseline, shared):
    trials = {(r["mode"], r["target"], r["pair"]): r for r in rows}
    need(len(trials) == len(rows) == len(ORDERS) * len(bench.MODES) * len(TARGETS),
         "incomplete comparison matrix")
    lines = [
        "## Fang-Atuin #74 · Stage 3",
        "",
        f"Candidate `{candidate[:12]}` vs 0.0.2 `{baseline[:12]}` and Atuin {ref.VERSION}. "
        f"{sum(r['operations'] for r in rows):,} measured requests across six blocks.",
        "",
        "Medians of six trials. RPS changes are median within-block ratios, "
        "using the same writer for 0.0.2. Errors are totals.",
        "",
        "| Mode | Target | RPS | vs 0.0.2 | vs Atuin | p50 / p95 / p99 / p99.9 ms "
        "| App / PG µs per op | Mean / peak RSS MiB | Errors |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for mode in bench.MODES:
        for target in TARGETS:
            samples = [trials[mode, target, block] for block in range(len(ORDERS))]

            def typical(key):
                return median(r[key] for r in samples)

            def change(other):
                ratios = (r["rps"] / trials[mode, other, r["pair"]]["rps"] - 1 for r in samples)
                return f"{median(ratios):+.2%}"

            name, _, writer = target.partition("-")
            label = {"upstream": "Atuin", "original": "0.0.2", "candidate": "candidate"}[name]
            old = change("original-" + writer) if name == "candidate" else "—"
            stock = change("upstream") if name != "upstream" else "—"
            latency = " / ".join(f"{typical(k):.3f}" for k in ("p50_ms", "p95_ms", "p99_ms", "p999_ms"))
            lines.append(
                f"| {mode} | {label} {writer} | {typical('rps'):,.1f} | {old} | {stock} | {latency} "
                f"| {typical('cpu_us_per_op'):.1f} / {typical('pg_cpu_us_per_op'):.1f} "
                f"| {typical('mean_rss_bytes')/2**20:.1f} / {typical('peak_rss_bytes')/2**20:.1f} "
                f"| {sum(r['errors'] for r in samples)} |")
    lines += ["", f"Peak generator load across trials: {max(r['generator_cores'] for r in rows):.3f} "
              "of one logical CPU. Driver diagnostics ran separately."]
    if shared:
        lines += ["", "The server and PostgreSQL shared one logical CPU on this two-CPU runner."]
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as output:
        output.write("\n".join(lines) + "\n")


def main():
    need(sys.argv[1:] == ["--compare", "--matrix74"], "explicit #74 comparison required")
    candidate, baseline = os.environ["CANDIDATE_SHA"], os.environ["BASELINE_SHA"]
    workflow = os.environ["GITHUB_SHA"]
    need(all(re.fullmatch(r"[0-9a-f]{40}", s) for s in (candidate, baseline, workflow)),
         "expected full commit IDs")
    need(baseline == "ff71dfbabeee77678aabcd19f46c9eccc617bb0a" and candidate != baseline,
         "expected 0.0.2 and a distinct candidate commit")
    files = {"original": Path("bazel-bin/original").resolve(strict=True), "candidate": app.CANDIDATE}
    hashes = {name: ref.sha(path.read_bytes()) for name, path in files.items()}
    receipt = ref.decode(ref.regular(app.EVIDENCE / "accepted-candidate.json", ref.LIMIT))
    need(receipt["head"] == candidate and receipt["server_sha256"] == hashes["candidate"],
         "candidate does not match candidate acceptance")
    need(hashes["original"] != hashes["candidate"], "the same binary was supplied twice")
    cores = sorted(os.sched_getaffinity(0))
    need(len(cores) >= 2, "need a separate generator CPU")
    server, client = cores[:2] if len(cores) >= 4 else cores[:1], cores[-1:]
    pg = cores[len(server):-1] or server

    # Keep both flags. integration.main only starts its own comparison for
    # --compare alone, while process needs --compare to disable timed tracing.
    source = app.main()
    need(len(source) == 100, "missing accepted source page")
    # integration.main records the checkout used to run its fixtures. Keep
    # that distinct from the candidate checkout that produced the executable.
    path = app.EVIDENCE / "candidate.json"
    recheck = ref.decode(ref.regular(path, ref.LIMIT))
    need(recheck.pop("head") == workflow and recheck["server_sha256"] == hashes["candidate"],
         "fixture recheck identity mismatch")
    repeat.save("fixture-recheck.json", dict(recheck, workflow_sha=workflow, candidate_sha=candidate))
    path.unlink()
    ref.pg_identity(app.CID)
    ref.command(["docker", "update", "--cpuset-cpus", ",".join(map(str, pg)), app.CID])
    db_cpu = repeat.database_clock()
    plans = {mode: batches.workload(source, mode, 0 if mode == "download" else 1, bench.SAMPLES)
             for mode in bench.MODES}
    modes = [bench.MODES[i:] + bench.MODES[:i] for i in range(len(bench.MODES))]
    schedule = [modes[block % len(modes)] for block in range(len(ORDERS))]
    repeat.save("environment.json", dict(
        commit=candidate, candidate_sha=candidate, baseline_sha=baseline, baseline_tag="0.0.2",
        workflow_sha=workflow, run_id=os.environ["GITHUB_RUN_ID"], attempt=os.environ["GITHUB_RUN_ATTEMPT"],
        acceptance_run=os.environ["ACCEPTANCE_RUN"], acceptance_attempt=os.environ["ACCEPTANCE_ATTEMPT"],
        upstream_sha=ref.UPSTREAM, client=ref.VERSION, pg_image=ref.PG_IMAGE,
        binary_sha256=hashes, upstream_sha256=ref.sha((app.ROOT / "atuin-server").read_bytes()),
        kernel=platform.release(), available_cpus=cores, server=server, postgres=pg, generator=client,
        pool_limit=100, sessions=bench.STREAMS, requests_per_connection=bench.CONNECTION_REQUESTS,
        pairs=len(ORDERS), orders=ORDERS, mode_orders=schedule, tick_hz=bench.TICKS,
        fixture_sha256=ref.sha(ref.canonical(source)), samples_per_stream=bench.SAMPLES))

    @contextmanager
    def run_target(target, log=None):
        repeat.reset()
        name, _, writer = target.partition("-")
        if name != "upstream":
            app.CANDIDATE = files[name]
        port = ref.choose_port()
        try:
            os.sched_setaffinity(0, server)
            with app.process(name == "upstream", port, writer == "scoped", trace_file=log) as proc:
                os.sched_setaffinity(0, client)
                need(os.sched_getaffinity(proc.pid) == set(server), "server affinity mismatch")
                yield proc, port
        finally:
            os.sched_setaffinity(0, cores)
            app.CANDIDATE = files["candidate"]

    rows = []
    for block, order in enumerate(ORDERS):
        for mode in schedule[block]:
            for target in order:
                with run_target(target) as (proc, port):
                    # trial writes the per-stream latency samples and checks persisted rows.
                    row = bench.trial(proc, port, target, block, mode, source,
                                      database_cpu=db_cpu, plans=plans[mode])
                need(row["operations"] == bench.STREAMS * bench.SAMPLES and not row["errors"],
                     "incomplete or failed trial")
                rows.append(row)
                repeat.save("results.json", rows)

    diagnostics = {}
    for target in STRICT + SCOPED:
        # Traces remain in an anonymous private file. Only counters and timings leave it.
        with tempfile.TemporaryFile(dir=app.ROOT, buffering=0) as log:
            with run_target(target, log) as (_, port):
                diagnostics[target] = repeat.diagnose(port, source, log)
        repeat.save("diagnostics.json", diagnostics)
    summary(rows, candidate, baseline, pg == server)


if __name__ == "__main__":
    main()
