# PostgreSQL upload comparison

[Main results](tables.md) · [Trial summaries](results.json) · [Raw latencies](trials.zip) · [Environment](environment.json) · [Serial counters](diagnostics.json) · [Client checks](candidate.json)

[Longer upload control](long/tables.md) · [Trial summaries](long/results.json) · [Raw latencies](long/trials.zip) · [Environment](long/environment.json) · [Client checks](long/candidate.json)

## Results

The two dedicated Debian runs completed 120 trials and 193,920 measured
HTTP operations without errors. The database checks accounted for 2,065,920
new records, excluding seeds and duplicate warmups. The four-stream
generator used at most 0.716 of one logical CPU in the main run and
0.189 in the longer control. Both runs passed the unchanged CLI sync,
isolation and account lifecycle checks. The native codec, HTTP response
and PostgreSQL targets and the disposable read, write and reset fixtures
passed separately. These are Debian results. Hosted CI was not run.

The longer control gives the most samples per upload trial. Each percentage
is the median of three within-block changes. CPU is per HTTP request.

| Records per upload | Writer | RPS vs 0.0.2 | App CPU vs 0.0.2 | DB CPU vs 0.0.2 | RPS vs Atuin |
|---:|---|---:|---:|---:|---:|
| 1 | Strict | +7.85% | −12.83% | −7.80% | −1.01% |
| 1 | Scoped | −1.13% | −1.14% | −0.90% | −0.34% |
| 10 | Strict | +25.02% | −17.14% | −14.92% | +16.05% |
| 10 | Scoped | +1.95% | −10.94% | −7.28% | +23.97% |
| 100 | Strict | +2.48% | −22.92% | −7.34% | +182.43% |
| 100 | Scoped | +9.19% | −23.03% | −12.93% | +172.36% |

Strict throughput increased in all three longer blocks for one and ten
records. The candidate consumed less application CPU in all 18 paired
upload comparisons. Both writers beat upstream in every longer block
at 10 and 100 records. Neither has a consistent lead over upstream for
one record. Most of the large-batch advantage was already present in
0.0.2. With 100 records, median throughput was 27,087 records/s for strict,
27,955 for scoped and 10,260 for Atuin.

The [shorter series](tables.md#paired-candidate-changes) yielded different
estimates. Scoped throughput fell 6.52% against 0.0.2 for ten records,
then rose 1.95% in the longer control. Mixed throughput changed by −1.64%
for strict and +5.23% for scoped. Strict mixed p99 rose 8.05%. Relative
to Atuin, download throughput was 90.15% higher for strict and 88.56%
higher for scoped. Only the main series includes read and mixed controls.

### Large-batch latency

With 100 records, the candidate's median p50 and p95 stayed below
Atuin's. The slower requests varied considerably. These are all three
per-trial p99 values in ms from the [longer run](long/results.json).

| Target | Block 1 | Block 2 | Block 3 |
|---|---:|---:|---:|
| Atuin | 125.38 | 54.29 | 53.33 |
| 0.0.2 strict | 88.82 | 31.04 | 20.54 |
| Candidate strict | 91.10 | 87.14 | 20.14 |
| 0.0.2 scoped | 86.55 | 85.25 | 25.36 |
| Candidate scoped | 87.87 | 88.21 | 161.14 |

Scoped p99 increased relative to 0.0.2 in all three blocks, particularly
the last. Strict p99 increased in two. Dividing the median p99 values
across blocks can even reverse the direction of the median paired
change. Three observations give limited evidence about the size or
cause of the regression. A follow-up should correlate per-commit wait
with PostgreSQL waits and block-device latency on the same timeline.

## What reached PostgreSQL

| Workload | Strict exchanges before → after | Scoped exchanges before → after |
|---|---:|---:|
| Upload ×1 | 7 → 6 | 5 → 5 |
| Upload ×10 or ×100 | 8 → 6 | 6 → 5 |
| Download 100 | 1 → 1 | 1 → 1 |

The [serial diagnostic](tables.md#serial-driver-diagnostics) includes
connection release. Strict still resets once per successful write. Scoped
retains its prepared reads. Removing a repeated query also removes its
cache hit. The candidate's median COMMIT stage for one record was 2.848 ms
in strict mode and 2.843 ms in scoped mode. The corresponding 0.0.2
medians were 2.844 and 2.830 ms. Fewer exchanges did little to reduce
this part of the wait.

## What changed

The candidate uses one query after BEGIN for the locked account, transaction
settings and all internal IDs. The original strict writer did a second session
lookup before BEGIN. Both original writers queried the remaining IDs separately
for batches larger than one. The new implementation uses a borrowed result row
for authorization and upload checks. It also avoids temporary buffers for plain
JSON UUIDs and the one-record generator.

The strict path still incurs a reset. The scoped path requires the
[audited role](../../docs/STAGE3.md#optional-scoped-upload-experiment).
Both wait for the same database commit acknowledgment. A lost acknowledgment
still retires the connection without retrying the write.

## Reproducing the comparison

| Target | Source |
|---|---|
| Atuin | Unchanged upstream 18.29.0 server and client |
| Original | [0.0.2](https://github.com/hvckfy/Fang-Atuin/commit/ff71dfbabeee77678aabcd19f46c9eccc617bb0a) |
| Candidate | [Application and harness](https://github.com/hvckfy/Fang-Atuin/commit/0e5d03b55e93ead49d40ea79c442c72e622e552c) |
| Longer control | [Extended harness](https://github.com/hvckfy/Fang-Atuin/commit/88a58a15c14f376a946da52d5924241a4e9d531e) with identical server binaries |

Build both application revisions with the release target `//:fang_atuin`,
Bazel 9.3.1, Rattle `3237c149`, [Fang `d5c91a7e`](https://github.com/hvckfy/Rattle-Fang/commit/d5c91a7e747cf04868068aad6b9d94c40efdba9e)
and the isolated OpenSSL provider. Use only a newly provisioned disposable
PostgreSQL 17.6 fixture with TLS, SCRAM and `track_wal_io_timing=on`.
Keep PostgreSQL's commit and durability settings at their defaults.
The [batch launcher](../../fixtures/upstream-client-reference/batches.py)
truncates the synthetic tables between trials. See [Stage 3](../../docs/STAGE3.md#upload-batches)
for binary paths and fixture setup.

The launcher first exercises the unchanged CLI against the candidate. The
timed requests replay the encrypted records from that client over loopback HTTP.
Every trial starts a fresh server with four independent sessions. vCPUs 0–1
serve HTTP, 2–6 run PostgreSQL and 7 generates traffic. Each stream has one
outstanding request and reconnects every 64 timed requests. Connection setup
for the first timed request counts towards latency.

| Workload | HTTP operations per trial | New records per trial |
|---|---:|---:|
| Upload ×1 | 2,048 | 2,048 |
| Upload ×10 | 512 | 5,120 |
| Upload ×100 | 128 | 12,800 |
| Download 100 | 2,048 | 0 |
| Mixed | 2,048 | 1,024 |

Each account starts with 100 records. Each stream warms up with eight empty
POSTs, a duplicate batch for write workloads and a page for read workloads.
Mixed alternates a page with one new record. The harness verifies HTTP status,
version, response bytes, full page contents and final per-account row counts.
Each of three blocks uses the same workload across all five targets in a
different order. Changes are medians of ratios within a block. Absolute values
are separate medians. Small differences and the highest percentiles of short
trials are particularly sensitive to scheduling.

The first request of each of the four streams sometimes stalled at the
same time. With 128 samples this can determine p99. For example, removing
only those four samples from each short 100-record trial would change the
candidate strict median p99 from 138.53 to 83.28 ms and the scoped median
from 216.87 to 90.76 ms. The main results include every request.
The [sensitivity table](tables.md#sensitivity-of-the-100-record-tail) also
shows the effect for 0.0.2 and Atuin.

Use `--compare --long-batches` on a fresh fixture for the second series.
It measures 4,096 single-record POSTs and 1,024 POSTs each for 10 and 100
records per trial. Each of the 45 trials has the same four-client layout
and checks as the main series. The new fixture has its own encrypted data.
Compare targets within a series. Do not pool the two sets of ratios.

The serial diagnostic run uses eight warmups and 32 measured samples per
operation and writer. Traces are disabled for the timed trials. TLS reads
are driver calls. PostgreSQL publishes WAL statistics asynchronously, so
cluster-wide deltas can cross trial boundaries. The commit stage includes
transport, scheduling and database time. It cannot isolate disk latency.

To regenerate the tables and SVG from the checked-in data, run
`python3 report.py . .` and `python3 report.py --long long long` in this
directory. Each raw archive contains trial measurements and the four
streams of integer nanosecond latencies. The harness writes each raw file
before the final database count check. Only a verified trial enters
`results.json` with its additional `verified_store_rows` field.
