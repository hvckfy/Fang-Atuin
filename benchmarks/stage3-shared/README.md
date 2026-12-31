# Stage 3 · shared Fang packages

[Measurements and chart](tables.md) · [Trial summaries](results.json) · [Raw samples](trials.zip) · [Environment and binary digests](environment.json) · [Driver diagnostics](diagnostics.json)

## Findings

All 126 timed trials finished with zero errors across 258,048 requests. The maximum measured generator load was 0.735 of its single logical CPU. Each percentage below is the median of six within-block ratios. Dividing the separately reported median RPS values can give a different result.

| Workload | Strict vs 0.0.1 | Scoped vs 0.0.1 | Strict vs Atuin | Scoped vs Atuin |
|---|---:|---:|---:|---:|
| Upload | +1.37% | +1.62% | −8.55% | +0.25% |
| Download | +0.19% | +2.07% | +91.70% | +85.77% |
| Mixed | +0.23% | +0.69% | +0.91% | +20.19% |

Most of the download advantage already existed in 0.0.1. The scoped candidate beat the previous scoped build in five of six upload and download pairs and four of six mixed pairs. Against the dependency-only build its paired changes were +0.46%, −0.65% and −0.59%, respectively. This run cannot establish a consistent throughput gain from the application changes alone.

**Remaining costs.** Strict upload lost to upstream in all six pairs. PostgreSQL used 987 µs per strict upload, 581 µs per scoped upload and 631 µs per upstream upload. The median strict mixed p99 rose from 9.149 to 9.411 ms and p99.9 from 12.233 to 13.347 ms relative to 0.0.1. Median peak RSS increased by 0.1–0.5 MiB depending on workload and writer. The scoped server used 12.7–14.3 MiB versus 36.3–37.8 MiB for upstream.

## What reached PostgreSQL

The three Fang-Atuin builds had identical driver counts per warmed request in the separate serial diagnostic. Each cell represents 32 observations. A hit means a prepared statement was reused. TLS read calls are counted at the driver boundary.

| Operation | Exchanges | Cache hits | TLS reads | Session resets |
|---|---:|---:|---:|---:|
| Strict upload | 7 | 1 | 7 | 1 |
| Scoped upload | 5 | 2 | 5 | 0 |
| Download with either writer | 1 | 1 | 10 | 0 |

For a single upload the candidate's median commit stage took 2.83 ms with strict and 2.84 ms with scoped. Eliminating a reset cannot remove this cost. The trace alone cannot separate WAL, disk and scheduler wait. On downloads the median queue stage rose from 28 to 34.5 µs for strict and from 29 to 32 µs for scoped. These are traced serial diagnostics, separate from the four-client latency measurements.

## Versions

| Name | Application sources | Fang | Purpose |
|---|---|---|---|
| Upstream | Unchanged official Atuin 18.29.0 server | — | Same-host reference |
| Original | [0.0.1](https://github.com/hvckfy/Fang-Atuin/tree/0.0.1) | [3ff181b7](https://github.com/hvckfy/Rattle-Fang/commit/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc) | Before migration |
| Pinned | [2b4e528](https://github.com/hvckfy/Fang-Atuin/commit/2b4e52814eb76aee853e6f6150e13839aed8bb9f) | [d5c91a7e](https://github.com/hvckfy/Rattle-Fang/commit/d5c91a7e747cf04868068aad6b9d94c40efdba9e) | Previous runtime with the new dependency |
| Candidate | [af09e1d](https://github.com/hvckfy/Fang-Atuin/commit/af09e1d550b07b99dd02ab450a7d513f761dc7b0) | Same as pinned | Shared APIs and bounded worker admission |

The three application binaries used the same optimized Bazel build, isolated OpenSSL, Bazel 9.3.1 and Rattle [3237c149](https://github.com/anthropics/rattle/commit/3237c1496bb7566637d2bacf51c67d8c984d4e56). The pinned control uses the original application sources with only the Fang module revisions changed. The accompanying commit updates fixture metadata too. The VM used local checkouts of those exact dependencies. Documentation and results were added after timing.

## Method and limits

The [repeat launcher](../../fixtures/upstream-client-reference/repeat.py) ran on a Debian VM outside GitHub Actions. The [baseline](baseline.json) and [candidate](candidate.json) passed the unchanged CLI exercise, two page replays, account isolation and the lifecycle checks with both writers. The workload used PostgreSQL 17.6 with TLS and synthetic, client-encrypted records. Upload inserts one record. Download reads a fixed 100-record page. Mixed alternates both. Each trial uses four synchronous clients with 512 measured requests each and 64 requests per connection.

The six blocks cover all permutations of the three application versions. Each workload in a block has one upstream trial shared by the strict and scoped comparisons. Compare the same writer across versions. Strict is the default. Scoped requires the [audited role and schema](../../docs/STAGE3.md#optional-scoped-upload-experiment). All timed trials ran without stage logging. The generator and PostgreSQL have separate CPU budgets from the application.

Differences of a few percent can reflect VM scheduling, storage latency or run order. Each trial has only 2,048 samples, so p99.9 is sensitive to individual outliers. The metrics include response validation. Application CPU excludes the database. The RSS peak is sampled rather than an OS high-water mark. No allocator call counts were measured. These results describe sync on this VM, not the HTTP framework in isolation.

## Admission regression

An initial comparison stopped on trial 56 after one invalid response. A focused replay observed HTTP 503 once in 32,768 reads with four clients and 32 queue slots. The original trace lacked a refusal subtype. A temporary lock conflict is the leading explanation. After four yields the [revised producer](../../cmd/main.rt) now waits briefly between attempts only on contention. It still refuses full queues immediately. Two further sets of 32,768 reads completed with zero errors.

The [admission evidence](admission-checks.json) and separate directories in the archive preserve these observations. Only the complete rerun in `accepted/` contributes to the comparison. The [shared worker follow-up](https://github.com/hvckfy/Rattle-Fang/issues/793) requests reason-specific counters. To regenerate the tables and chart, run `python3 report.py` with the adjacent [results.json](results.json).
