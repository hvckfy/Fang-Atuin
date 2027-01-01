# PostgreSQL upload comparison

All 75 trials completed with zero errors across 101,760 HTTP operations. Four streams shared the same workload definition across all five targets. Download reads 100 records. Mixed alternates that read with a one-record upload.

![Median HTTP requests per second by workload](throughput.svg)

## Paired candidate changes

Each cell is the median of three changes computed within the same block and workload as candidate divided by baseline minus one. Original uses the same writer. Both writers share the Atuin measurement in each block. Higher RPS and lower p99 and application CPU are favorable. A zero denominator leaves a dash.

Three blocks cannot establish a stable small difference. Run order, storage and scheduling can affect these short trials.

| Workload | Writer | RPS vs original | p99 vs original | CPU vs original | RPS vs Atuin | p99 vs Atuin | CPU vs Atuin |
|---|---|---:|---:|---:|---:|---:|---:|
| Upload ×1 | strict | +0.27% | -2.07% | -9.35% | -6.62% | -0.62% | -15.45% |
| Upload ×1 | scoped | -2.95% | +1.15% | -1.14% | -18.88% | +3.22% | -25.00% |
| Upload ×10 | strict | +10.63% | +0.34% | -14.29% | +25.05% | -70.96% | -49.15% |
| Upload ×10 | scoped | -6.52% | +21.86% | -10.00% | +9.86% | -77.83% | -50.91% |
| Upload ×100 | strict | +19.04% | -14.31% | -25.00% | +123.40% | -9.85% | -79.31% |
| Upload ×100 | scoped | +20.74% | -38.91% | -21.74% | +101.96% | +30.28% | -79.78% |
| Download | strict | -0.00% | +0.65% | -0.00% | +90.15% | -41.32% | -41.82% |
| Download | scoped | +1.60% | +0.29% | +0.00% | +88.56% | -40.96% | -42.42% |
| Mixed | strict | -1.64% | +8.05% | -5.66% | +17.89% | -4.27% | -32.89% |
| Mixed | scoped | +5.23% | -3.25% | -1.06% | +32.80% | -16.63% | -37.58% |

## Absolute measurements

Values are medians of three trials, including medians of per-trial percentiles. RPS counts HTTP operations. Records/s counts only uploaded records, excluding setup. Latency is in ms and CPU in µs per HTTP operation. RSS is sampled every 5 ms in MiB. Short trials limit CPU tick and RSS precision. Generator load is in CPU cores. With 512 or 128 requests the nearest-rank p99.9 equals the maximum.

### Upload ×1 · 2,048 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 697.2 | 697.2 | 5.293 | 5.693 | 9.662 | 163.597 |
| Original strict | 649.3 | 649.3 | 5.354 | 8.245 | 10.595 | 129.514 |
| Candidate strict | 641.2 | 641.2 | 5.306 | 6.915 | 10.206 | 333.416 |
| Original scoped | 647.7 | 647.7 | 5.275 | 5.985 | 9.619 | 380.524 |
| Candidate scoped | 579.7 | 579.7 | 5.290 | 6.394 | 9.568 | 318.330 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 546.9 | 630.7 | 36.3 | 36.3 | 0.175 |
| Original strict | 522.5 | 956.5 | 12.7 | 12.7 | 0.150 |
| Candidate strict | 473.6 | 894.1 | 12.7 | 12.7 | 0.148 |
| Original scoped | 415.0 | 561.8 | 12.5 | 12.5 | 0.155 |
| Candidate scoped | 419.9 | 570.2 | 12.7 | 12.7 | 0.139 |

### Upload ×10 · 512 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 303.2 | 3,032.4 | 9.374 | 12.922 | 77.840 | 328.825 |
| Original strict | 331.6 | 3,315.5 | 8.329 | 12.365 | 15.978 | 321.690 |
| Candidate strict | 379.2 | 3,792.1 | 7.939 | 12.339 | 16.032 | 221.572 |
| Original scoped | 410.2 | 4,102.5 | 7.802 | 11.374 | 14.320 | 167.251 |
| Candidate scoped | 386.7 | 3,867.4 | 7.855 | 12.111 | 17.450 | 263.025 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 1,113.3 | 1,591.4 | 36.3 | 36.4 | 0.100 |
| Original strict | 683.6 | 1,437.7 | 13.0 | 13.0 | 0.090 |
| Candidate strict | 585.9 | 1,237.5 | 12.8 | 12.9 | 0.100 |
| Original scoped | 605.5 | 965.0 | 13.0 | 13.1 | 0.113 |
| Candidate scoped | 527.3 | 894.5 | 12.8 | 12.9 | 0.107 |

### Upload ×100 · 128 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 87.3 | 8,728.0 | 36.856 | 94.358 | 214.590 | 214.988 |
| Original strict | 118.0 | 11,800.4 | 13.180 | 79.943 | 595.974 | 596.379 |
| Candidate strict | 218.6 | 21,859.7 | 11.476 | 19.353 | 138.525 | 138.753 |
| Original scoped | 180.2 | 18,022.6 | 11.340 | 17.309 | 332.131 | 332.207 |
| Candidate scoped | 196.1 | 19,613.5 | 11.229 | 78.186 | 216.870 | 216.894 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 6,953.1 | 13,165.9 | 37.9 | 38.5 | 0.055 |
| Original strict | 1,875.0 | 4,158.1 | 14.1 | 14.5 | 0.058 |
| Candidate strict | 1,406.2 | 3,867.2 | 14.2 | 14.7 | 0.078 |
| Original scoped | 1,718.8 | 3,287.7 | 14.1 | 14.5 | 0.065 |
| Candidate scoped | 1,406.2 | 3,507.8 | 14.1 | 14.5 | 0.077 |

### Download · 2,048 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 1,635.2 | — | 2.329 | 3.250 | 3.847 | 5.352 |
| Original strict | 2,859.3 | — | 1.327 | 2.051 | 2.575 | 3.339 |
| Candidate strict | 3,109.4 | — | 1.236 | 1.802 | 2.153 | 2.696 |
| Original scoped | 3,034.8 | — | 1.249 | 1.878 | 2.208 | 3.221 |
| Candidate scoped | 3,064.1 | — | 1.243 | 1.809 | 2.214 | 2.694 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 805.7 | 772.8 | 37.5 | 37.7 | 0.441 |
| Original strict | 498.0 | 445.4 | 14.5 | 14.5 | 0.675 |
| Candidate strict | 468.8 | 420.4 | 14.2 | 14.3 | 0.687 |
| Original scoped | 468.8 | 423.9 | 14.1 | 14.1 | 0.669 |
| Candidate scoped | 468.8 | 421.3 | 14.2 | 14.2 | 0.702 |

### Mixed · 2,048 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 826.2 | 413.1 | 4.023 | 6.931 | 10.279 | 259.714 |
| Original strict | 945.8 | 472.9 | 3.792 | 7.105 | 9.997 | 59.331 |
| Candidate strict | 943.1 | 471.6 | 3.375 | 7.084 | 10.004 | 73.182 |
| Original scoped | 1,036.0 | 518.0 | 3.804 | 7.219 | 8.895 | 210.117 |
| Candidate scoped | 1,097.2 | 548.6 | 4.002 | 7.188 | 8.569 | 79.428 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 727.5 | 755.1 | 37.3 | 37.6 | 0.223 |
| Original strict | 527.3 | 936.1 | 13.4 | 13.5 | 0.234 |
| Candidate strict | 493.2 | 883.6 | 13.7 | 13.8 | 0.229 |
| Original scoped | 459.0 | 527.6 | 14.0 | 14.3 | 0.239 |
| Candidate scoped | 454.1 | 530.0 | 13.7 | 13.9 | 0.258 |

## Sensitivity of the 100-record tail

There are 32 requests per stream, all on the same connection. The first request includes connection setup. Each cell below shows the median of three per-trial values in ms. The last column recomputes nearest-rank p99 on the remaining 124 requests. This diagnostic leaves every main result unchanged. A delay affecting all four streams does not identify its cause.

| Target | First request p50 | Full p99 | After first request p99 |
|---|---:|---:|---:|
| Atuin | 214.410 | 214.590 | 109.217 |
| Original strict | 595.844 | 595.974 | 81.712 |
| Candidate strict | 138.396 | 138.525 | 83.277 |
| Original scoped | 332.102 | 332.131 | 20.869 |
| Candidate scoped | 216.586 | 216.870 | 90.759 |

## Serial driver diagnostics

Tracing ran separately from timed trials. Each row covers 32 warmed serial requests. Exchanges, prepared statement hits, TLS reads, resets and total exchange time are means per request. Insert, commit and release are median stage times. All times are in µs. Commit includes the database round trip. Stage times overlap driver measurements.

| Workload | Target | Exchanges | Hits | TLS reads | Resets | Exchange µs | Insert µs | Commit µs | Release µs |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Upload ×1 | Original strict | 7.00 | 1.00 | 7.00 | 1.00 | 4,393.0 | 218.5 | 2,844.0 | 293.0 |
| Upload ×1 | Candidate strict | 6.00 | 0.00 | 6.00 | 1.00 | 4,204.5 | 233.5 | 2,848.0 | 319.5 |
| Upload ×1 | Original scoped | 5.00 | 2.00 | 5.00 | 0.00 | 3,687.6 | 224.5 | 2,829.5 | 8.0 |
| Upload ×1 | Candidate scoped | 5.00 | 2.00 | 5.00 | 0.00 | 3,721.2 | 221.0 | 2,843.0 | 8.0 |
| Upload ×10 | Original strict | 8.00 | 1.00 | 8.00 | 1.00 | 5,971.4 | 541.0 | 3,077.5 | 289.5 |
| Upload ×10 | Candidate strict | 6.00 | 0.00 | 6.00 | 1.00 | 4,816.4 | 505.5 | 3,024.5 | 316.0 |
| Upload ×10 | Original scoped | 6.00 | 3.00 | 6.00 | 0.00 | 4,247.3 | 477.0 | 2,992.0 | 8.0 |
| Upload ×10 | Candidate scoped | 5.00 | 2.00 | 5.00 | 0.00 | 6,372.1 | 480.0 | 3,023.5 | 8.0 |
| Upload ×100 | Original strict | 8.00 | 1.00 | 8.00 | 1.00 | 8,130.8 | 2,269.0 | 3,861.5 | 318.0 |
| Upload ×100 | Candidate strict | 6.00 | 0.00 | 6.00 | 1.00 | 7,499.0 | 2,154.0 | 3,851.0 | 334.5 |
| Upload ×100 | Original scoped | 6.00 | 3.00 | 6.00 | 0.00 | 7,679.2 | 2,263.5 | 3,865.5 | 8.0 |
| Upload ×100 | Candidate scoped | 5.00 | 2.00 | 5.00 | 0.00 | 7,103.5 | 2,351.5 | 3,844.5 | 9.0 |
| Download | Original strict | 1.00 | 1.00 | 10.00 | 0.00 | 567.7 | — | — | 8.0 |
| Download | Candidate strict | 1.00 | 1.00 | 10.00 | 0.00 | 566.7 | — | — | 7.0 |
| Download | Original scoped | 1.00 | 1.00 | 10.00 | 0.00 | 576.5 | — | — | 7.0 |
| Download | Candidate scoped | 1.00 | 1.00 | 10.00 | 0.00 | 601.5 | — | — | 8.0 |

## Cluster-wide WAL observations

Medians of cluster deltas divided by HTTP operations. Insertion position includes alignment and background activity. PostgreSQL statistics can include earlier work and miss recent work until backends publish it. These counters cannot isolate an application's writes or establish how long it waited for durable commits.

| Workload | Target | LSN bytes | Reported bytes | Writes | Syncs | Write µs | Sync µs |
|---|---|---:|---:|---:|---:|---:|---:|
| Upload ×1 | Atuin | 1,169.3 | 1,152.3 | 0.3979 | 0.3979 | 4.7427 | 1,309.8271 |
| Upload ×1 | Original strict | 1,169.3 | 1,284.4 | 0.4888 | 0.4888 | 5.8701 | 1,370.3027 |
| Upload ×1 | Candidate strict | 1,169.3 | 1,209.6 | 0.4390 | 0.4390 | 5.2256 | 1,368.4097 |
| Upload ×1 | Original scoped | 1,169.3 | 1,214.6 | 0.4429 | 0.4424 | 4.9023 | 1,437.5312 |
| Upload ×1 | Candidate scoped | 1,169.3 | 1,096.4 | 0.3872 | 0.3867 | 4.2153 | 1,433.4214 |
| Upload ×10 | Atuin | 11,335.9 | 8,033.6 | 0.3906 | 0.3887 | 9.6641 | 1,853.4453 |
| Upload ×10 | Original strict | 11,335.9 | 7,219.7 | 0.3496 | 0.3477 | 7.5703 | 2,527.0098 |
| Upload ×10 | Candidate strict | 11,336.4 | 7,298.8 | 0.3105 | 0.3086 | 6.9355 | 1,888.9824 |
| Upload ×10 | Original scoped | 11,336.1 | 7,572.0 | 0.3262 | 0.3242 | 8.3379 | 1,629.6465 |
| Upload ×10 | Candidate scoped | 11,336.0 | 6,496.7 | 0.2656 | 0.2637 | 6.5586 | 1,878.4668 |
| Upload ×100 | Atuin | 112,932.1 | 66,672.5 | 0.6250 | 0.6172 | 36.3906 | 4,102.4063 |
| Upload ×100 | Original strict | 113,359.0 | 29,871.7 | 0.2344 | 0.2266 | 17.6016 | 7,462.3359 |
| Upload ×100 | Candidate strict | 113,490.2 | 30,802.7 | 0.2266 | 0.2188 | 11.7422 | 797.7344 |
| Upload ×100 | Original scoped | 113,524.4 | 13,148.3 | 0.1328 | 0.1328 | 6.0078 | 2,712.7422 |
| Upload ×100 | Candidate scoped | 113,469.6 | 22,885.2 | 0.1719 | 0.1719 | 10.5078 | 744.4141 |
| Download | Atuin | 0.0 | 213.3 | 0.0044 | 0.0039 | 0.1279 | 24.9956 |
| Download | Original strict | 0.0 | 213.4 | 0.0039 | 0.0039 | 0.1284 | 12.2393 |
| Download | Candidate strict | 0.0 | 213.4 | 0.0039 | 0.0039 | 0.1294 | 50.0884 |
| Download | Original scoped | 0.0 | 213.4 | 0.0039 | 0.0039 | 0.1240 | 43.1948 |
| Download | Candidate scoped | 0.0 | 213.4 | 0.0039 | 0.0039 | 0.1274 | 15.3057 |
| Mixed | Atuin | 587.0 | 636.1 | 0.2583 | 0.2583 | 3.9097 | 878.5742 |
| Mixed | Original strict | 586.9 | 709.1 | 0.3169 | 0.3169 | 4.5225 | 888.8872 |
| Mixed | Candidate strict | 586.9 | 693.8 | 0.3057 | 0.3057 | 4.4448 | 827.2505 |
| Mixed | Original scoped | 586.9 | 675.0 | 0.2388 | 0.2383 | 3.4453 | 936.7930 |
| Mixed | Candidate scoped | 586.8 | 530.6 | 0.1680 | 0.1680 | 2.4307 | 523.0166 |
