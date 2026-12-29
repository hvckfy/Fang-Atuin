# Stage 3 results on PostgreSQL 17.6

These historical results measured a development build of an earlier revision.
The [comparison with Atuin 18.29.0](../atuin-18.29.0-separate-machine/README.md)
covers a later release build on other hardware.

[GitHub Actions 52232371509](https://github.com/hvckfy/Fang-Atuin/actions/runs/52232371509)
passed all four jobs at [9710a5e](https://github.com/hvckfy/Fang-Atuin/commit/9710a5e8a4d4096a8361fbc3e6ad4a1c24e49f4a).
The [client receipt](candidate.json) and [environment](environment.json) identify the
same server executable. The official Atuin 18.29.0 client registered, logged in
on another device and synchronized 201 encrypted records (100/100/1).
The client fixture checked decrypted history, an isolated third profile,
two duplicate uploads and the persisted records. Additional direct HTTP checks
covered password changes, expiry, logout, rejection of a malformed batch,
reset and deletion. This does not certify complete A3 behavior or arbitrary
existing account migrations. See [setup and limitations](../../docs/STAGE3.md).

## Results

Each cell is a median across four trials. P99 and P99.9 are medians of
per-trial nearest-rank percentiles. The [24 trial summaries](results.json)
and [raw nanosecond samples](timings.zip) cover 49,152 measured requests
with zero reported errors.

| Operation | Server | RPS | P99 ms | P99.9 ms | CPU µs/request | Peak RSS MiB |
|---|---|---:|---:|---:|---:|---:|
| Upload | Atuin | 3295 | 3.25 | 12.66 | 193 | 55.8 |
| Upload | Fang-Atuin | 1489 | 10.44 | 18.65 | 356 | 69.3 |
| Download | Atuin | 2591 | 2.86 | 5.17 | 359 | 47.5 |
| Download | Fang-Atuin | 969 | 5.84 | 7.05 | 898 | 73.8 |
| Mixed | Atuin | 2828 | 2.55 | 13.33 | 283 | 56.7 |
| Mixed | Fang-Atuin | 1171 | 6.22 | 13.21 | 625 | 73.8 |

Both servers used CPU IDs 0–1, PostgreSQL used 2 and the generator used 3.
The pool ceiling was 100 on both sides. Four synchronous streams reconnected
every 64 requests. Uploads inserted one new record, downloads read 100 records,
and mixed trials alternated those requests. The load driver replayed client
ciphertext with synthetic insert metadata. The CLI itself ran outside timing.
The same disposable database held both session schemas, with distinct session
storage policies. Each trial reset the tables and used fresh synthetic accounts.

Upstream delivered more requests per second in every pair. The largest
throughput gap was download. CPU excludes PostgreSQL and is sampled in
10 ms ticks. Generator CPU was below 0.40 cores in all trials, which does
not rule out other bottlenecks. PostgreSQL had a single CPU. Each trial
had only 2,048 samples, so small P99.9 differences are inconclusive.
