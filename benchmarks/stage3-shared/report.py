"""Render the complete repeat.py matrix from the adjacent results.json."""

import json
import math
from itertools import product
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
MODES = ("upload", "download", "mixed")
WRITERS = ("strict", "scoped")
TARGETS = ["upstream"] + [f"{version}-{writer}" for writer in WRITERS
                          for version in ("original", "pinned", "candidate")]
PAIRS = range(6)
METRICS = ("rps", "p50_ms", "p95_ms", "p99_ms", "p999_ms", "cpu_us_per_op",
           "pg_cpu_us_per_op", "mean_rss_bytes", "peak_rss_bytes", "generator_cores")


def load_trials():
    rows = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    trials = {(r["mode"], r["target"], r["pair"]): r for r in rows}
    if len(trials) != len(rows) or trials.keys() != set(product(MODES, TARGETS, PAIRS)):
        raise ValueError("Expected one trial per workload, target and pair (126 rows)")
    for key, row in trials.items():
        if row["errors"] or row["rps"] <= 0:
            raise ValueError(f"Invalid comparison trial {key}")
        for field in METRICS:
            if not math.isfinite(row[field]) or row[field] < 0:
                raise ValueError(f"Invalid {field} in trial {key}")
    return trials


def summarize(trials):
    results = {}
    for mode, target in product(MODES, TARGETS):
        rows = [trials[mode, target, pair] for pair in PAIRS]
        stats = {field: median(row[field] for row in rows) for field in METRICS}
        stats["errors"] = sum(row["errors"] for row in rows)
        results[mode, target] = stats
    return results


def tables(trials, results):
    lines = [
        "# Stage 3 benchmark results", "",
        "![Median requests per second by workload and target](throughput.svg)", "",
        "## Candidate throughput change", "",
        "Each percentage is the median of six paired changes. Within each pair, "
        "divide candidate RPS by baseline RPS and subtract one. Original and pinned "
        "use the same writer as the candidate. Positive values mean higher throughput.", "",
        "| Workload | Writer | vs upstream | vs original | vs pinned |",
        "|---|---|---:|---:|---:|",
    ]
    for mode, writer in product(MODES, WRITERS):
        candidate = f"candidate-{writer}"
        changes = []
        for baseline in ("upstream", f"original-{writer}", f"pinned-{writer}"):
            change = median(trials[mode, candidate, p]["rps"] / trials[mode, baseline, p]["rps"]
                            - 1 for p in PAIRS)
            changes.append(f"{change:+.2%}")
        lines.append(f"| {mode.title()} | {writer} | " + " | ".join(changes) + " |")
    lines += ["", "## Absolute measurements", "",
              "Values are medians of six trials. Latencies are per-trial percentiles in ms. "
              "CPU is in µs per operation. Mean and peak RSS refer to the application in MiB. "
              "Generator load is in CPU cores. Errors are totals across all six trials."]
    for mode in MODES:
        lines += ["", f"### {mode.title()}", "",
                  "| Target | RPS | p50 | p95 | p99 | p99.9 | Errors |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for target in TARGETS:
            r = results[mode, target]
            lines.append(f"| {target} | {r['rps']:,.1f} | {r['p50_ms']:.3f} | {r['p95_ms']:.3f} "
                         f"| {r['p99_ms']:.3f} | {r['p999_ms']:.3f} | {r['errors']} |")
        lines += ["", "| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |",
                  "|---|---:|---:|---:|---:|---:|"]
        for target in TARGETS:
            r = results[mode, target]
            lines.append(f"| {target} | {r['cpu_us_per_op']:.1f} | {r['pg_cpu_us_per_op']:.1f} "
                         f"| {r['mean_rss_bytes']/2**20:.1f} | {r['peak_rss_bytes']/2**20:.1f} "
                         f"| {r['generator_cores']:.3f} |")
    return "\n".join(lines) + "\n"


def chart(results):
    largest = max(row["rps"] for row in results.values())
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="402" viewBox="0 0 900 402" '
        'role="img" aria-labelledby="title description">',
        '<title id="title">Median requests per second</title>',
        '<desc id="description">Upload, download and mixed throughput on a common zero-based '
        'scale. Candidate rows are bold. Exact medians appear in the accompanying tables.</desc>',
        '<rect width="900" height="402" fill="#ffffff"/>',
        '<g font-family="system-ui, sans-serif" font-size="15" fill="#182739">',
        '<text x="20" y="33" font-size="22" font-weight="700">Requests per second</text>',
        '<text x="20" y="58" fill="#475569">Median of six trials · Common scale from zero · Higher is better</text>',
    ]
    for col, mode in enumerate(MODES):
        x = 181 + 236 * col
        svg.append(f'<text x="{x}" y="94" font-weight="600">{mode.title()}</text>')
    for i, target in enumerate(TARGETS):
        y = 124 + i * 38 + 9 * ((i + 2) // 3)
        if i in (1, 4):
            svg.append(f'<path d="M20 {y-24}H880" stroke="#dbe3eb"/>')
        candidate = target.startswith("candidate")
        color = "#00766b" if candidate else "#355a91" if i == 0 else "#8496ae"
        svg.append(f'<g font-weight="{700 if candidate else 400}">')
        svg.append(f'<text x="20" y="{y+5}">{target}</text>')
        for col, mode in enumerate(MODES):
            x = 181 + 236 * col
            rps = results[mode, target]["rps"]
            svg.append(f'<rect x="{x}" y="{y-7}" width="149" height="14" rx="2" fill="#edf1f6"/>')
            svg.append(f'<rect x="{x}" y="{y-7}" width="{149*rps/largest:.2f}" height="14" '
                       f'rx="2" fill="{color}"/>')
            svg.append(f'<text x="{x+222}" y="{y+5}" text-anchor="end">{rps:,.1f}</text>')
        svg.append('</g>')
    return "\n".join(svg + ["</g></svg>", ""])


if __name__ == "__main__":
    trials = load_trials()
    results = summarize(trials)
    (HERE / "tables.md").write_text(tables(trials, results), encoding="utf-8")
    (HERE / "throughput.svg").write_text(chart(results), encoding="utf-8")
