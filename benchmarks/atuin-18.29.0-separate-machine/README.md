# Comparison with Atuin 18.29.0 on a separate machine

On one separate Linux x86_64 virtual machine, Fang-Atuin serves downloads faster than the original server and matches its upload throughput and P99. It uses less server CPU and memory on all three workloads. Mixed load depends on the [writer](#writers): with the opt-in scoped writer its throughput is higher, by an amount that varies between runs, and with the default writer it is about 10% lower.

These are not GitHub-hosted results. The [hosted release repeat](../stage3-52423002735/README.md) at `8175d6b8` completed in [run 52423002735](https://github.com/hvckfy/Fang-Atuin/actions/runs/52423002735). Do not mix values from the two environments.

## Runs

| | Scoped writer run | Writer comparison |
|---|---|---|
| Fang-Atuin revision | [8175d6b](https://github.com/hvckfy/Fang-Atuin/commit/8175d6b85fea89b1bf7ffd3738139e14b533543a) | [2561532](https://github.com/hvckfy/Fang-Atuin/commit/2561532), plus [3c6649d](https://github.com/hvckfy/Fang-Atuin/commit/3c6649d) as a control |
| Writers | Scoped | Default and scoped |
| Pairs | 6 | 4 |
| Operations per trial | 8,192 | 4,096 |
| Trials, operations, errors | 36, 294,912, 0 | 48, 196,608, 0 |
| Data | [summary.csv](summary.csv), [trials.csv](trials.csv), [latency-samples.zip](latency-samples.zip) | [write-mode-trials.csv](write-mode-trials.csv) |

[environment.json](environment.json) records the versions, checksums, machine and CPU placement of the scoped writer run. The writer comparison used the same machine and workload. Its latency samples are not included.

## Method

- Both servers are release builds: the official Atuin 18.29.0 archive and `//:fang_atuin` with proofs enabled, on Fang [3ff181b7](https://github.com/hvckfy/Rattle-Fang/commit/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc).
- Both use the same disposable PostgreSQL 17.6 over TLS with SCRAM and a pool limit of 100. The order of the servers changes between pairs. Each trial starts a new server process on emptied tables with new synthetic accounts.
- The server runs on two virtual CPUs, PostgreSQL on five others and the load generator on the last one. Atuin runs with two Tokio worker threads.
- Four clients send requests in a closed loop and reconnect after every 64 requests. Each client has its own account.
- `upload` sends one new record per request. `download` reads one page of 100 records per request. `mixed` alternates the two. The official client encrypted the records beforehand and does not run during the measurement.
- Latency includes response validation and reconnects. The generator checks every response, and each trial ends with a check of the persisted record count.

## Scoped writer run

Medians of six trials:

| Operation | Server | RPS | P50 ms | P99 ms | P99.9 ms | Server CPU µs/op | PostgreSQL CPU µs/op | Peak RSS MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Download | Atuin | 2398 | 1.59 | 2.61 | 4.34 | 728 | 636 | 37.9 |
| Download | Fang-Atuin | 3737 | 1.01 | 1.87 | 2.59 | 432 | 333 | 14.0 |
| Mixed | Atuin | 1252 | 3.56 | 8.13 | 15.54 | 612 | 569 | 37.8 |
| Mixed | Fang-Atuin | 1437 | 2.75 | 7.65 | 11.37 | 394 | 434 | 14.1 |
| Upload | Atuin | 719 | 5.37 | 9.58 | 13.19 | 537 | 565 | 36.5 |
| Upload | Fang-Atuin | 728 | 5.37 | 9.57 | 12.04 | 411 | 560 | 12.3 |

Idle RSS is 15.8 MiB for Atuin and 9.0 MiB for Fang-Atuin. It comes from another run of the same binaries, whose trials are not included.

Change of Fang-Atuin against Atuin, as the geometric mean of the six paired ratios with a 95% t interval on their logarithms:

| Operation | RPS | P99 | Server CPU | PostgreSQL CPU |
|---|---:|---:|---:|---:|
| Download | +54.6% (+48.5 to +61.0) | −30.9% (−51.5 to −1.7) | −40.1% (−42.5 to −37.6) | −47.1% (−49.7 to −44.3) |
| Mixed | +13.8% (+10.2 to +17.6) | −5.2% (−12.1 to +2.2) | −35.7% (−36.4 to −35.1) | −23.9% (−25.0 to −22.9) |
| Upload | +0.2% (−0.9 to +1.4) | −0.7% (−4.3 to +3.0) | −23.7% (−24.6 to −22.8) | −0.1% (−2.2 to +2.0) |

An interval that contains zero shows no clear difference. This applies to throughput, P99 and PostgreSQL CPU of uploads and to P99 of mixed load.

## Writers

The setting `FANG_ATUIN_SCOPED_INSERTS` selects how an upload uses its PostgreSQL session. Downloads and the wire protocol stay the same.

- **Default, setting absent.** The service checks the session in separate statements, prepares the statements of the write again, and resets the PostgreSQL session completely after each write. It needs no special role settings.
- **Scoped, setting `1`.** The first statement of the transaction also checks the session, and audited statements stay prepared for the next upload. This needs a dedicated database role with [fixed settings](../../docs/STAGE3.md#optional-scoped-upload-experiment). The service refuses to start if they do not match.

Medians of four trials. Both writers use the same executable and database role:

| Operation | Server | RPS | P99 ms | Server CPU µs/op | PostgreSQL CPU µs/op | Peak RSS MiB |
|---|---|---:|---:|---:|---:|---:|
| Download | Atuin | 2472 | 2.38 | 701 | 614 | 37.9 |
| Download | Fang-Atuin, default | 3829 | 1.83 | 424 | 316 | 13.9 |
| Download | Fang-Atuin, scoped | 3735 | 1.91 | 431 | 329 | 13.8 |
| Mixed | Atuin | 1306 | 7.95 | 604 | 561 | 37.7 |
| Mixed | Fang-Atuin, default | 1183 | 8.52 | 437 | 747 | 13.2 |
| Mixed | Fang-Atuin, scoped | 1423 | 8.41 | 394 | 422 | 14.2 |
| Upload | Atuin | 723 | 9.71 | 535 | 567 | 36.4 |
| Upload | Fang-Atuin, default | 713 | 10.42 | 481 | 863 | 12.5 |
| Upload | Fang-Atuin, scoped | 728 | 9.52 | 407 | 537 | 12.3 |

Change against Atuin, calculated as above from four pairs:

| Operation | Writer | RPS | P99 | Server CPU | PostgreSQL CPU |
|---|---|---:|---:|---:|---:|
| Download | Default | +54.8% (+48.9 to +61.0) | −24.9% (−32.5 to −16.3) | −39.8% (−42.1 to −37.5) | −47.8% (−49.9 to −45.6) |
| Download | Scoped | +50.9% (+43.1 to +59.0) | −21.9% (−32.8 to −9.2) | −38.2% (−41.1 to −35.2) | −46.1% (−49.0 to −43.0) |
| Mixed | Default | −9.6% (−12.3 to −6.8) | +5.1% (−4.7 to +15.9) | −26.8% (−28.5 to −25.1) | +35.3% (+29.1 to +41.8) |
| Mixed | Scoped | +4.5% (−5.9 to +15.9) | +6.4% (−9.0 to +24.4) | −33.1% (−37.7 to −28.3) | −22.1% (−29.2 to −14.3) |
| Upload | Default | −2.1% (−6.6 to +2.6) | +4.0% (−5.3 to +14.2) | −11.8% (−17.5 to −5.7) | +50.3% (+41.3 to +59.9) |
| Upload | Scoped | +0.6% (−1.8 to +3.1) | −2.3% (−8.5 to +4.4) | −24.0% (−24.7 to −23.3) | −4.7% (−8.1 to −1.2) |

- The default writer is slower than Atuin on mixed load in all four pairs. PostgreSQL pays for its additional statements and resets. The run does not separate their shares.
- The scoped writer is faster than Atuin on mixed load in three of these four pairs and in all six pairs of the other run. The mean gain is 4.5% here and 13.8% there, so neither is a fixed value.
- Uploads show no clear difference in throughput or P99 with either writer.

## Limits

- The comparison is between two servers, not two frameworks. Part of the download gain comes from fewer SQL statements in Fang-Atuin.
- The PostgreSQL commit limits upload throughput and P99 on both servers. The gain on uploads is server CPU and memory. In a further run of four pairs, which is not included, upload P99 of Fang-Atuin was 5% higher. Treat that as no difference too.
- Fang-Atuin implements the sync protocol of the original client, not every feature of the original server, and is not production ready. See the [setup and its limits](../../docs/STAGE3.md) and the [protocol inventory](../../docs/PROTOCOL.md).
- The results cover four clients, small records, one virtual machine and these revisions. They do not predict other loads or hardware.
- Server CPU excludes PostgreSQL and is counted in 10 ms ticks. Peak RSS is sampled every 5 ms.
- P99.9 rests on about eight requests in each trial. Treat its differences as inconclusive.
- The load generator used at most 0.72 of its CPU. This does not rule out other bottlenecks.
- Do not compare absolute values with the [first hosted run](../stage3-52232371509/README.md). It measured a development build of an earlier revision on other hardware.

## Files

| File | Content |
|---|---|
| `summary.csv` | Medians of the scoped writer run for each operation and server |
| `trials.csv` | Its 36 trials |
| `latency-samples.zip` | Latency of each of its requests in nanoseconds, for each client. The file `<pair>-<operation>-<server>.json` counts pairs from zero and names the original server `upstream` |
| `environment.json` | Versions, checksums, machine, CPU placement and workload |
| `write-mode-trials.csv` | The 48 trials of the writer comparison. `fang-atuin-scoped` and `fang-atuin-default` are revision 2561532, `fang-atuin-3c6649d-scoped` is the control |

RPS counts completed operations. CPU columns are microseconds per operation, latency columns are milliseconds.

## Repeat

The [integration launcher](../../fixtures/upstream-client-reference/integration.py) runs the acceptance checks with the official client and then the comparison:

```sh
python3 -B -u fixtures/upstream-client-reference/integration.py --compare
```

It needs the disposable PostgreSQL container, the pinned Atuin archives and the server binary that the `compare_stage3` job of the [CI workflow](../../.github/workflows/ci.yml) prepares. Dispatch that workflow manually with `compare_stage3` to run all of it on a hosted runner.

The repository version differs from the harness of these runs:

- It runs four pairs with 512 requests per client, 2,048 operations in each trial, and only the scoped writer. These runs used 2,048 and 1,024 requests per client.
- It does not record P50, separate user and system CPU, or PostgreSQL CPU.
- It publishes the PostgreSQL port on the loopback address. These runs executed the harness inside the network namespace of the container and limited the container to 2 GiB of memory.
