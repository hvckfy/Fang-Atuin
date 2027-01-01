# Benchmarks

| Measurement | Environment | Result |
|---|---|---|
| [0.0.2 shared Fang packages](stage3-shared/README.md) | Debian VM, six paired blocks, both writers, 0.0.1 and dependency control | Faster downloads than upstream. Strict uploads trail upstream by 8.55%. Scoped uploads are near parity. |
| [Comparison with Atuin 18.29.0](atuin-18.29.0-separate-machine/README.md) | Separate Linux machine, release builds, not hosted | Faster downloads, equal upload throughput and P99, less server CPU and memory. Mixed load is faster with the scoped writer and slower with the default writer |
| [Hosted release repeat](stage3-52423002735/README.md) | GitHub-hosted runner, release build of `8175d6b8`, four pairs | Download RPS +75.3%, mixed +19.1%, upload −8.9%; lower median server CPU/op and peak RSS on all three workloads |
| [First hosted comparison](stage3-52232371509/README.md) | GitHub-hosted runner, development build of 9710a5e | Lower throughput than Atuin on every load |

The sync comparisons use the [workload and method of stage 3](../docs/STAGE3.md#stage-3-measurement).
Each row covers the application and dependency revisions named in its
report. The current [Fang v0.3.0 integration](https://github.com/hvckfy/Rattle-Fang/commit/eb3c017963684453df0273cc1ec884357ebb72ba)
still needs its own measurements.

## Manual sync comparison for #74

The [comparison harness](../fixtures/upstream-client-reference/compare_74.py)
uses the binary from [candidate acceptance](https://github.com/hvckfy/Fang-Atuin/actions/runs/53212656942)
at `5246797` (the header compilation fix on top of `11feea1`), a matching
[isolated build of `0.0.2`](https://github.com/hvckfy/Fang-Atuin/actions/runs/53211064506/job/164779791811)
at `ff71dfb`, and the
official Atuin 18.29.0 archive. The optional `sync_74` dispatch in
[the benchmark workflow](../.github/workflows/health-benchmark.yml)
checks the run, client receipt and binary digests before measurement.
The benchmark commit identifies the harness separately from both builds.
This dispatch requires the original baseline artifact (two-day retention).

One runner hosts all five targets. Each Fang-Atuin build runs with the
strict and scoped writers. Six blocks alternate the target order and
rotate upload, download and mixed workloads. Each trial uses four
keep-alive streams with 512 timed requests each. A full run includes 90
trials and 184,320 requests. The driver counters come from separate
serial requests with tracing enabled.

The job summary reports the median of the six paired RPS changes against
the same writer at 0.0.2 and against upstream. The `raw-sync-74` artifact
includes the CPU allocation, timings by stream, database counters and
binary identities. A partial run cannot establish a performance change.

## Health benchmark calibration

Only `GET /healthz` is comparable at the initial stage. Both processes return identical JSON/media type and Atuin protocol headers over HTTP/1.1. The original Atuin server must initialize a disposable SQLite database, whereas the health-only mode of the candidate opens no database. Health requests themselves do not access the database. Therefore process RSS includes different initialized functionality; it is **not** a production application or sync benchmark and must not be used to claim lower complete-service memory.

The [calibration workflow](../.github/workflows/health-benchmark.yml) runs
on manual dispatch or when a maintainer adds `benchmark-stage-1` to a
same-repository PR from `feat/9-health-calibration`. It verifies the SHA-256
of the official Atuin v18.29.0 Linux AMD64 server archive before use.

### Why the load generator has a separate pin

Fang v0.3.0 ships a C client. The stage 1 calibration uses the original
[Go client at `3ff181b7`](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/benchmarks/client/main.go)
under its [Apache-2.0 license](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/LICENSE)
to keep the workload and accounting comparable. Both the calibration
workflow and [ordinary CI](../.github/workflows/ci.yml) check the same
commit and source blob `a0fc8c67dcab416418a1ce19943afc6daf92fc6c`.

[The adapter](prepare_client.py) changes only the reviewed source locations
for the health endpoint, media type, body, protocol headers and closed-loop
CPU reporting. A retry, unexpected connection reuse or partial response
invalidates the sample. Ordinary CI checks the adapter and accounting
without generating traffic. The server build has no dependency on Go
or the upstream Atuin binary.

### Workload and measurements

Two server and two client vCPUs are pinned for both processes; Tokio worker count is two, Fang worker count is two. Record the observed upstream listener Send-Q and configure Fang's candidate queue to the same effective size (fail if equality cannot be verified). Use 1,16,64 closed-loop clients with 1 or 64 requests per TCP connection and an independent 2,000 req/s fixed-rate calibration at 16 clients. Each cell has three repeats with deterministic shuffled order and alternating framework order. Warm-up is excluded from throughput and CPU delta. Latency includes new connection setup when applicable.

Raw per-request latency, CPU, errors, connection counts and fixed-rate blocked/late/dial metrics are saved as JSON, together with a summary containing exact runner metadata and process memory. CPU uses Linux process ticks; it is coarse on short samples. Peak RSS is process high-water mark since startup; report separately from warm/after RSS. Invalid/rejected/missing requests, unequal queues, or probable load-generator saturation (>=90% client CPU or late P99 beyond one offered-rate interval) cannot be used for a comparative ranking. Fixed-rate cells require full latency, blocked, late and dial arrays, attained rate within +/-5% of the target and blocked P99 no larger than one offered interval; otherwise flag overload/noncomparable. Preserve partial attempts, subprocess timeout, stdout/stderr and parseable JSON, including observed (not rankable) throughput and latency when available. The client signal is a conservative warning, not proof it is never bottlenecked. Ordinary CI also runs small synthetic accounting controls and source-anchor checks without starting either server.

The baseline binary is never downloaded/run on local machines or required by ordinary CI. Sync workloads must reproduce the real database work and client semantics first.
