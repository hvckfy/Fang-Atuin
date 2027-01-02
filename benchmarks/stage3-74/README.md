# Stage 3 · Fang v0.3.0 integration

The [#74 server](https://github.com/hvckfy/Fang-Atuin/commit/524679744a479572d951a8ebf65f3af67caf7186)
beat Atuin 18.29.0 on reads in all 12 blocks under both writer policies.
For writes, the policy matters. The default strict writer trailed Atuin on
every upload block. The opt-in scoped writer led in 11 of 12. See the
[database role requirements](../../docs/STAGE3.md#optional-scoped-upload-experiment) before enabling it.

## Paired throughput changes

Each percentage is the median of within-block RPS ratios minus one. Both
0.0.2 comparisons match the writer. The combined columns use all 12 pairs.
The last column counts blocks in which the new server beat Atuin.

| Load | Writer | Run 1 vs 0.0.2 | Run 2 vs 0.0.2 | Both vs 0.0.2 | Both vs Atuin | Wins vs Atuin |
|---|---|---:|---:|---:|---:|---:|
| upload | strict | +5.39% | +4.23% | +4.23% | -40.95% | 0/12 |
| upload | scoped | +6.95% | +9.50% | +9.50% | +8.67% | 11/12 |
| download | strict | +0.68% | +0.69% | +0.68% | +76.31% | 12/12 |
| download | scoped | +0.49% | +0.20% | +0.45% | +77.11% | 12/12 |
| mixed | strict | +17.90% | +2.35% | +2.35% | -19.06% | 1/12 |
| mixed | scoped | -4.34% | +5.13% | +4.94% | +38.12% | 12/12 |

The scoped mixed change against 0.0.2 reversed sign across runs. Treat the
pooled improvement as tentative. Reads were within 1% of 0.0.2 by median
paired change. The lead over Atuin on reads predates this migration.

## Absolute measurements

Each cell is the median of 12 trial values. Dividing two median RPS values
can give a different result from the paired change above. At 2,048 requests
per trial, very few samples determine p99.9. For instance, scoped upload
p99.9 on the new server was 86.13 ms in run 1 and 3.17 ms in run 2.

| Load | Server | RPS | p99 ms | p99.9 ms | Server µs/op | PG µs/op | Peak RSS MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| upload | Atuin | 2,308 | 3.89 | 16.13 | 317.4 | 355.1 | 55.70 |
| upload | 0.0.2 strict | 1,335 | 4.16 | 23.01 | 297.9 | 676.0 | 13.03 |
| upload | 5246797 strict | 1,394 | 3.79 | 10.09 | 271.0 | 639.4 | 13.19 |
| upload | 0.0.2 scoped | 2,297 | 4.25 | 10.36 | 239.3 | 378.9 | 12.91 |
| upload | 5246797 scoped | 2,535 | 3.00 | 13.21 | 214.8 | 351.8 | 13.25 |
| download | Atuin | 1,743 | 3.76 | 5.92 | 585.9 | 454.5 | 38.20 |
| download | 0.0.2 strict | 3,069 | 2.25 | 3.12 | 363.8 | 306.8 | 14.67 |
| download | 5246797 strict | 3,072 | 2.28 | 3.04 | 356.4 | 303.2 | 14.72 |
| download | 0.0.2 scoped | 3,058 | 2.25 | 3.22 | 361.3 | 304.7 | 14.51 |
| download | 5246797 scoped | 3,078 | 2.26 | 3.45 | 358.9 | 304.8 | 14.78 |
| mixed | Atuin | 1,883 | 3.64 | 10.07 | 451.7 | 420.8 | 56.61 |
| mixed | 0.0.2 strict | 1,432 | 5.46 | 14.86 | 332.0 | 617.4 | 14.16 |
| mixed | 5246797 strict | 1,480 | 5.15 | 10.10 | 314.9 | 598.2 | 14.33 |
| mixed | 0.0.2 scoped | 2,482 | 3.09 | 6.18 | 307.6 | 358.4 | 14.67 |
| mixed | 5246797 scoped | 2,603 | 2.79 | 9.09 | 293.0 | 343.1 | 14.94 |

## Database work

With tracing enabled separately, each build and writer handled 32 serial
requests per operation after warmup. Strict uploads went from seven to six
database exchanges and from seven to six TLS reads. Both builds reset the
connection once. Scoped uploads went from five to four exchanges and from
five to four TLS reads, with no reset. All downloads used one exchange
and ten TLS reads. These are driver observations. The runs did not count
system calls or isolate the cost of the new Fang dependency.

## Revisions and raw data

The [hosted acceptance run](https://github.com/hvckfy/Fang-Atuin/actions/runs/53212656942)
checked the unchanged Atuin 18.29.0 client against `5246797` on
[Fang v0.3.0](https://github.com/hvckfy/Rattle-Fang/commit/eb3c017963684453df0273cc1ec884357ebb72ba).
The earlier [0.0.2 binary](https://github.com/hvckfy/Fang-Atuin/actions/runs/53211064506/job/164779791811)
came from `ff71dfb`. Both runs used the same three executable hashes.
The [harness](https://github.com/hvckfy/Fang-Atuin/blob/5c76bd52f5a6d6a1d0fc0130db945df0a6114d39/fixtures/upstream-client-reference/compare_74.py)
varied the order of the five targets and three workloads across six blocks
on each GitHub-hosted runner. Its checkout is separate from the server build.

Each runner used CPUs 0–1 for the server, 2 for PostgreSQL 17.6 with TLS
and 3 for the generator. Four keep-alive streams each made 512 timed requests,
64 per connection. Each POST inserted one record. Each GET read 100 records.
Mixed trials split requests equally. The two runs completed 368,640 timed
requests with zero errors. The earlier four-pair CI comparison is excluded.

| Hosted job | Samples and receipts | Archive SHA-256 |
|---|---|---|
| [Run 53213237316](https://github.com/hvckfy/Fang-Atuin/actions/runs/53213237316) | [Original JSON archive](53213237316.zip) | `49a18da6ee773593f836bd732cd60e41fba9e6cdd8d32fdc6f741250908a3358` |
| [Run 53217496418](https://github.com/hvckfy/Fang-Atuin/actions/runs/53217496418) | [Original JSON archive](53217496418.zip) | `aee625728b5078fd6810c082efdde976a9537d20f3953a65195911466d4498a7` |

Each archive contains the per-stream latency samples for 90 trials,
`results.json`, `diagnostics.json`, `environment.json` and both client
receipts. Pair on run, block (`pair`) and load (`mode`). The writer suffix
distinguishes the default and opt-in profiles.
