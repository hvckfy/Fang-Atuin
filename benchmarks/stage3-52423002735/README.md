# Hosted Stage 3 release repeat against Atuin 18.29.0

This is the completed [hosted comparison run 52423002735](https://github.com/hvckfy/Fang-Atuin/actions/runs/52423002735/job/162206996445)
at Fang-Atuin commit [8175d6b8](https://github.com/hvckfy/Fang-Atuin/commit/8175d6b85fea89b1bf7ffd3738139e14b533543a).
It is a release-build PostgreSQL sync replay, not a test of later commits,
every Atuin backend or final Stage 5 parity. The
[separate-machine report](../atuin-18.29.0-separate-machine/README.md)
uses different hardware and trial lengths.

| Workload | Operations/s (Atuin → Fang-Atuin) | P99 ms | Server CPU µs/op | Peak server RSS MiB |
|---|---:|---:|---:|---:|
| Download, 100 records | 1,855.83 → 3,252.85 (+75.3%) | 3.543 → 2.094 | 534.67 → 351.56 | 57.03 → 14.36 |
| Mixed | 1,992.60 → 2,373.50 (+19.1%) | 3.265 → 3.176 | 395.51 → 278.32 | 56.61 → 14.27 |
| Upload, 1 record | 2,291.67 → 2,086.79 (−8.9%) | 2.784 → 2.629 | 253.91 → 205.08 | 46.30 → 12.61 |

Values are per-target medians of four paired trials per workload, not
pooled latency percentiles. The RPS percentages are ratios of those
medians. Across three workloads, two targets and four pairs, each trial
contained 2,048 operations: 49,152 operations, zero reported errors.

## Method and limits

- Upstream Atuin 18.29.0; Fang-Atuin release build with Fang
  [3ff181b7](https://github.com/hvckfy/Rattle-Fang/commit/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc)
  and Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`.
- PostgreSQL 17.6 with a pool limit of 100; four HTTP streams, reconnecting
  every 64 requests. The hosted [replay method](../atuin-18.29.0-separate-machine/README.md#repeat)
  uses the opt-in scoped writer, not a default-writer comparison. The load
  follows the [Stage 3 measurement protocol](../../docs/STAGE3.md#stage-3-measurement):
  one inserted synthetic record, a 100-record page, or alternating operations.
- Shared Linux runner: server CPUs 0–1, PostgreSQL CPU 2, generator CPU 3.
  CPU is measured in process ticks at 100 Hz and excludes PostgreSQL; RSS
  is server-process peak memory, not memory of the entire deployment.
- No universal performance claim follows from four pairs. An upload trial
  had Fang-Atuin P99.9 of 95.68 ms. At 2,048 operations per trial P99.9 is
  sensitive to individual outliers. Upload throughput was lower than
  upstream despite lower median server CPU and P99.

The [raw timing archive](https://github.com/hvckfy/Fang-Atuin/actions/runs/52423002735/artifacts/18110801465)
(as available under the run's artifact retention) contains the environment,
candidate receipt, results summary and all 24 individual trial files.
Archive SHA-256:
`40e282540b3867677b0250fad411303eefa16922a7966948e479ffa38887f590`.
All 24 raw trial summaries agree with the aggregate records. The raw archive
retains 49,152 latency entries.
