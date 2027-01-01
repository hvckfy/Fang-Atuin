"""Render the complete batches.py comparison as tables.md and throughput.svg."""

import argparse
import json
import math
import zipfile
from itertools import product
from pathlib import Path
from statistics import median


# HTTP operations per trial across four streams.
CASES = {("upload", 1): 2048, ("upload", 10): 512, ("upload", 100): 128,
         ("download", 0): 2048, ("mixed", 1): 2048}
LONG_CASES = {("upload", 1): 4096, ("upload", 10): 1024, ("upload", 100): 1024}
TARGETS = ("upstream", "original-strict", "candidate-strict", "original-scoped", "candidate-scoped")
BLOCKS = range(3)
METRICS = ("rps", "records_per_second", "p50_ms", "p95_ms", "p99_ms", "p999_ms",
           "cpu_us_per_op", "pg_cpu_us_per_op", "mean_rss_bytes", "peak_rss_bytes", "generator_cores")


def label(case):
    mode, size = case
    return f"Upload ×{size}" if mode == "upload" else mode.title()


def name(target):
    return "Atuin" if target == "upstream" else target.replace("-", " ").capitalize()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def number(value, where):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"Invalid measurement in {where}")
    return value


def load_trials(source, cases):
    rows = read(source / "results.json")
    expected = set(product(cases, TARGETS, BLOCKS))
    trials = {}
    for row in rows:
        case = row["mode"], row["batch_size"]
        key = case, row["target"], row["pair"]
        if key not in expected or key in trials:
            raise ValueError(f"Unexpected or duplicate trial {key}")
        count = cases[case]
        posts = {"upload": count, "download": 0, "mixed": count // 2}[case[0]]
        uploaded = posts * case[1]
        if (row["operations"], row["posts"], row["uploaded_records"], row["errors"]) != (count, posts, uploaded, 0):
            raise ValueError(f"Incomplete or failed trial {key}")
        if row["verified_store_rows"] != 400 + uploaded:
            raise ValueError(f"Unverified stored row count in {key}")
        for field in (*METRICS, "seconds"):
            number(row[field], f"{key} {field}")
        if not (row["seconds"] > 0 and row["rps"] > 0
                and math.isclose(row["rps"] * row["seconds"], count)
                and math.isclose(row["records_per_second"] * row["seconds"], uploaded)
                and row["p50_ms"] <= row["p95_ms"] <= row["p99_ms"] <= row["p999_ms"]
                and row["mean_rss_bytes"] <= row["peak_rss_bytes"]):
            raise ValueError(f"Inconsistent measurements in trial {key}")
        trials[key] = row
    if trials.keys() != expected:
        raise ValueError(f"Expected {len(expected)} error-free trials, found {len(trials)}")
    return trials


def change(trials, case, target, baseline, field):
    pairs = [(trials[case, target, i][field], trials[case, baseline, i][field]) for i in BLOCKS]
    if any(base == 0 for _, base in pairs):
        return "—"
    return f"{median(value / base - 1 for value, base in pairs):+.2%}"


def table(lines, headings, rows, labels=1):
    lines.append("| " + " | ".join(headings) + " |")
    lines.append("|" + "---|" * labels + "---:|" * (len(headings) - labels))
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    lines.append("")


def comparisons(trials, summary, cases):
    total = sum(row["operations"] for row in trials.values())
    lines = ["# PostgreSQL upload comparison", "",
             f"All {len(trials)} trials completed with zero errors across {total:,} HTTP operations. "
             "Four streams shared the same workload definition across all five targets. "
             + ("Longer control for the three upload sizes." if cases == LONG_CASES else
                "Download reads 100 records. Mixed alternates that read with a one-record upload."), "",
             "![Median HTTP requests per second by workload](throughput.svg)", "",
             "## Paired candidate changes", "",
             "Each cell is the median of three changes computed within the same block and workload "
             "as candidate divided by baseline minus one. Original uses the same writer. "
             "Both writers share the Atuin measurement in each block. Higher RPS and lower p99 "
             "and application CPU are favorable. A zero denominator leaves a dash.", "",
             "Three blocks cannot establish a stable small difference. "
             "Run order, storage and scheduling can affect these short trials.", ""]
    rows = []
    for case, writer in product(cases, ("strict", "scoped")):
        deltas = [change(trials, case, f"candidate-{writer}", base, field)
                  for base in (f"original-{writer}", "upstream")
                  for field in ("rps", "p99_ms", "cpu_us_per_op")]
        rows.append([label(case), writer, *deltas])
    table(lines, ["Workload", "Writer", "RPS vs original", "p99 vs original", "CPU vs original",
                  "RPS vs Atuin", "p99 vs Atuin", "CPU vs Atuin"], rows, 2)

    lines += ["## Absolute measurements", "",
              "Values are medians of three trials, including medians of per-trial percentiles. "
              "RPS counts HTTP operations. Records/s counts only uploaded records, excluding setup. "
              "Latency is in ms and CPU in µs per HTTP operation. RSS is sampled every 5 ms in MiB. "
              "Short trials limit CPU tick and RSS precision. Generator load is in CPU cores. "
              "With 512 or 128 requests the nearest-rank p99.9 equals the maximum.", ""]
    for case, count in cases.items():
        lines += [f"### {label(case)} · {count:,} requests per trial", ""]
        rates, resources = [], []
        for target in TARGETS:
            r = summary[case, target]
            records = f"{r['records_per_second']:,.1f}" if case[1] else "—"
            rates.append([name(target), f"{r['rps']:,.1f}", records,
                          f"{r['p50_ms']:.3f}", f"{r['p95_ms']:.3f}", f"{r['p99_ms']:.3f}", f"{r['p999_ms']:.3f}"])
            resources.append([name(target), f"{r['cpu_us_per_op']:,.1f}", f"{r['pg_cpu_us_per_op']:,.1f}",
                              f"{r['mean_rss_bytes']/2**20:.1f}", f"{r['peak_rss_bytes']/2**20:.1f}",
                              f"{r['generator_cores']:.3f}"])
        table(lines, ["Target", "RPS", "Records/s", "p50", "p95", "p99", "p99.9"], rates)
        table(lines, ["Target", "App CPU", "PostgreSQL CPU", "Mean RSS", "Peak RSS", "Generator"], resources)
    return lines


def first_requests(lines, source, trials):
    """Keep the original percentiles. Identify synchronized first-request outliers."""
    lines += ["## Sensitivity of the 100-record tail", "",
              "There are 32 requests per stream, all on the same connection. The first request "
              "includes connection setup. Each cell below shows the median of three per-trial "
              "values in ms. The last column recomputes nearest-rank p99 on the remaining "
              "124 requests. This diagnostic leaves every main result unchanged. "
              "A delay affecting all four streams does not identify its cause.", ""]
    rows = []
    with zipfile.ZipFile(source / "trials.zip") as archive:
        for target in TARGETS:
            samples = []
            for block in BLOCKS:
                data = json.loads(archive.read(f"{block}-upload-{target}-b100.json"))
                streams = data.pop("latency_ns_by_stream")
                trial = trials[("upload", 100), target, block]
                if (len(streams) != 4 or any(len(stream) != 32 for stream in streams)
                        or data != {k: v for k, v in trial.items() if k != "verified_store_rows"}):
                    raise ValueError(f"Unmatched latency sample for {target}, block {block}")
                first = [stream[0] / 1e6 for stream in streams]
                rest = sorted(ns for stream in streams for ns in stream[1:])
                samples.append((median(first), trial["p99_ms"], rest[math.ceil(.99 * len(rest)) - 1] / 1e6))
            rows.append([name(target), *(f"{median(col):.3f}" for col in zip(*samples))])
    table(lines, ["Target", "First request p50", "Full p99", "After first request p99"], rows)


def diagnostics(lines, source):
    path = source / "diagnostics.json"
    lines += ["## Serial driver diagnostics", ""]
    if not path.exists():
        lines += ["No diagnostic file was available.", ""]
        return
    data = read(path)
    lines += ["Tracing ran separately from timed trials. Each row covers 32 warmed serial requests. "
              "Exchanges, prepared statement hits, TLS reads, resets and total exchange time are means "
              "per request. Insert, commit and release are median stage times. All times are in µs. "
              "Commit includes the database round trip. Stage times overlap driver measurements.", ""]
    rows = []
    for (mode, size), target in product(CASES, TARGETS[1:]):
        if mode == "mixed":
            continue
        key = f"upload-{size}" if size > 1 else mode
        d = data[target][key]
        if d["samples"] != 32:
            raise ValueError(f"Incomplete diagnostics for {target} {mode}")
        means, stages = d["mean"], d["stage_median_us"]
        counts = [f"{number(means[k], k):.2f}" for k in ("exchanges", "hits", "tls_reads", "resets")]
        times = [f"{number(stages[k], k):,.1f}" if mode == "upload" or k == "release" else "—"
                 for k in ("insert", "commit", "release")]
        rows.append([label((mode, size)), name(target), *counts,
                     f"{number(means['exchange_ns'], 'exchange_ns') / 1000:,.1f}", *times])
    table(lines, ["Workload", "Target", "Exchanges", "Hits", "TLS reads", "Resets", "Exchange µs",
                  "Insert µs", "Commit µs", "Release µs"], rows, 2)


def wal(lines, source, trials, cases):
    lines += ["## Cluster-wide WAL observations", ""]
    if not all(row.get("wal") for row in trials.values()):
        lines += ["A complete set of WAL observations was unavailable.", ""]
        return
    env = source / "environment.json"
    timing = env.exists() and read(env).get("track_wal_io_timing") is True
    lines += ["Medians of cluster deltas divided by HTTP operations. Insertion position includes "
              "alignment and background activity. PostgreSQL statistics can include earlier work and "
              "miss recent work until backends publish it. These counters cannot isolate an application's "
              "writes or establish how long it waited for durable commits.", ""]
    fields = [("wal_insert_bytes", "LSN bytes"), ("wal_bytes", "Reported bytes"),
              ("wal_write", "Writes"), ("wal_sync", "Syncs")]
    if timing:
        fields += [("wal_write_time_ms", "Write µs"), ("wal_sync_time_ms", "Sync µs")]
    else:
        lines += ["WAL timing omitted because track_wal_io_timing was off or unknown.", ""]
    rows = []
    for case, target in product(cases, TARGETS):
        values = []
        for key, _ in fields:
            delta = median(number(trials[case, target, i]["wal"][key], key) for i in BLOCKS)
            rate = delta * (1000 if key.endswith("_ms") else 1) / cases[case]
            values.append(f"{rate:,.1f}" if key.endswith("_bytes") else f"{rate:,.4f}")
        rows.append([label(case), name(target), *values])
    table(lines, ["Workload", "Target"] + [title for _, title in fields], rows, 2)


def chart(summary, cases):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="340" viewBox="0 0 1060 340" '
        'role="img" aria-labelledby="title description">',
        '<title id="title">Median HTTP requests per second</title>',
        '<desc id="description">Each workload column has an independent zero-based scale. '
        'Upload sizes count records per request. Candidate rows are bold.</desc>',
        '<rect width="1060" height="340" fill="#ffffff"/>',
        '<g font-family="system-ui, sans-serif" font-size="15" fill="#182739">',
        '<text x="20" y="34" font-size="22" font-weight="700">HTTP requests per second</text>',
        '<text x="20" y="61" fill="#475569">Median of three trials · Higher is better · '
        'Compare bars within each column · Upload sizes are records per request</text>',
    ]
    for col, case in enumerate(cases):
        step = 875 // len(cases)
        x = 178 + step * col
        width = step - 81
        svg.append(f'<text x="{x}" y="99" font-weight="600">{label(case)}</text>')
        largest = max(summary[case, t]["rps"] for t in TARGETS)
        for i, target in enumerate(TARGETS):
            y = 131 + 42 * i + (8 if i else 0)
            candidate = target.startswith("candidate")
            color = "#00766b" if candidate else "#355a91" if i == 0 else "#8496ae"
            rps = summary[case, target]["rps"]
            svg.append(f'<g font-weight="{700 if candidate else 400}">')
            if col == 0:
                if i in (1, 3):
                    svg.append(f'<path d="M20 {y-22}H1040" stroke="#dbe3eb"/>')
                svg.append(f'<text x="20" y="{y+5}">{name(target)}</text>')
            svg.append(f'<rect x="{x}" y="{y-7}" width="{width}" height="14" rx="2" fill="#edf1f6"/>')
            svg.append(f'<rect x="{x}" y="{y-7}" width="{width*rps/largest:.2f}" height="14" '
                       f'rx="2" fill="{color}"/>')
            svg.append(f'<text x="{x+width+66}" y="{y+5}" text-anchor="end">{rps:,.1f}</text></g>')
    return "\n".join(svg + ["</g></svg>", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="directory with batches.py JSON files")
    parser.add_argument("output", type=Path, help="directory for generated reports")
    parser.add_argument("--long", action="store_true", help="use the separate long upload control")
    args = parser.parse_args()
    try:
        cases = LONG_CASES if args.long else CASES
        trials = load_trials(args.source, cases)
        summary = {(case, target): {field: median(trials[case, target, i][field] for i in BLOCKS)
                                   for field in METRICS} for case, target in product(cases, TARGETS)}
        lines = comparisons(trials, summary, cases)
        if not args.long:
            first_requests(lines, args.source, trials)
            diagnostics(lines, args.source)
        wal(lines, args.source, trials, cases)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "tables.md").write_text("\n".join(lines), encoding="utf-8")
        (args.output / "throughput.svg").write_text(chart(summary, cases), encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError, OverflowError, zipfile.BadZipFile) as error:
        parser.error(f"Cannot render comparison ({error})")


if __name__ == "__main__":
    main()
