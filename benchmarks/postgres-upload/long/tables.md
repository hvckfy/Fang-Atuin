# PostgreSQL upload comparison

All 45 trials completed with zero errors across 92,160 HTTP operations. Four streams shared the same workload definition across all five targets. Longer control for the three upload sizes.

![Median HTTP requests per second by workload](throughput.svg)

## Paired candidate changes

Each cell is the median of three changes computed within the same block and workload as candidate divided by baseline minus one. Original uses the same writer. Both writers share the Atuin measurement in each block. Higher RPS and lower p99 and application CPU are favorable. A zero denominator leaves a dash.

Three blocks cannot establish a stable small difference. Run order, storage and scheduling can affect these short trials.

| Workload | Writer | RPS vs original | p99 vs original | CPU vs original | RPS vs Atuin | p99 vs Atuin | CPU vs Atuin |
|---|---|---:|---:|---:|---:|---:|---:|
| Upload ×1 | strict | +7.85% | -2.97% | -12.83% | -1.01% | +7.97% | -17.57% |
| Upload ×1 | scoped | -1.13% | +1.04% | -1.14% | -0.34% | -0.19% | -27.64% |
| Upload ×10 | strict | +25.02% | -44.14% | -17.14% | +16.05% | -3.88% | -52.42% |
| Upload ×10 | scoped | +1.95% | -3.32% | -10.94% | +23.97% | -20.60% | -54.84% |
| Upload ×100 | strict | +2.48% | +2.56% | -22.92% | +182.43% | -27.34% | -80.70% |
| Upload ×100 | scoped | +9.19% | +3.47% | -23.03% | +172.36% | +62.49% | -81.50% |

## Absolute measurements

Values are medians of three trials, including medians of per-trial percentiles. RPS counts HTTP operations. Records/s counts only uploaded records, excluding setup. Latency is in ms and CPU in µs per HTTP operation. RSS is sampled every 5 ms in MiB. Short trials limit CPU tick and RSS precision. Generator load is in CPU cores. With 512 or 128 requests the nearest-rank p99.9 equals the maximum.

### Upload ×1 · 4,096 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 702.9 | 702.9 | 5.341 | 5.803 | 9.505 | 15.065 |
| Original strict | 640.9 | 640.9 | 5.408 | 8.289 | 10.577 | 16.532 |
| Candidate strict | 695.8 | 695.8 | 5.350 | 7.430 | 10.263 | 15.351 |
| Original scoped | 719.9 | 719.9 | 5.303 | 6.930 | 9.894 | 11.390 |
| Candidate scoped | 698.8 | 698.8 | 5.303 | 5.992 | 9.946 | 16.420 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 590.8 | 643.6 | 36.5 | 36.5 | 0.182 |
| Original strict | 551.8 | 984.3 | 12.6 | 12.6 | 0.157 |
| Candidate strict | 481.0 | 907.5 | 12.7 | 12.7 | 0.164 |
| Original scoped | 429.7 | 590.6 | 12.6 | 12.6 | 0.175 |
| Candidate scoped | 424.8 | 581.4 | 12.5 | 12.6 | 0.166 |

### Upload ×10 · 1,024 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 376.4 | 3,763.7 | 9.769 | 13.525 | 16.364 | 80.859 |
| Original strict | 349.4 | 3,493.7 | 8.483 | 12.745 | 27.026 | 364.188 |
| Candidate strict | 436.8 | 4,367.8 | 8.009 | 11.936 | 15.465 | 93.545 |
| Original scoped | 432.9 | 4,329.0 | 7.878 | 10.544 | 14.108 | 148.847 |
| Candidate scoped | 441.3 | 4,413.2 | 7.939 | 9.875 | 13.906 | 173.092 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 1,191.4 | 1,680.1 | 36.5 | 36.6 | 0.121 |
| Original strict | 703.1 | 1,468.4 | 13.0 | 13.0 | 0.094 |
| Candidate strict | 576.2 | 1,271.8 | 13.0 | 13.0 | 0.117 |
| Original scoped | 625.0 | 981.1 | 13.0 | 13.1 | 0.118 |
| Candidate scoped | 546.9 | 927.5 | 12.8 | 12.8 | 0.120 |

### Upload ×100 · 1,024 requests per trial

| Target | RPS | Records/s | p50 | p95 | p99 | p99.9 |
|---|---:|---:|---:|---:|---:|---:|
| Atuin | 102.6 | 10,259.5 | 38.299 | 42.837 | 54.290 | 104.373 |
| Original strict | 264.3 | 26,431.6 | 12.518 | 18.436 | 31.043 | 97.210 |
| Candidate strict | 270.9 | 27,086.8 | 12.138 | 18.142 | 87.137 | 105.870 |
| Original scoped | 256.1 | 25,614.8 | 11.682 | 18.482 | 85.251 | 336.050 |
| Candidate scoped | 279.5 | 27,954.8 | 11.333 | 19.227 | 88.214 | 112.696 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| Atuin | 7,490.2 | 13,513.5 | 38.4 | 38.6 | 0.065 |
| Original strict | 1,904.3 | 4,478.2 | 14.5 | 14.6 | 0.092 |
| Candidate strict | 1,445.3 | 4,035.7 | 14.5 | 14.5 | 0.095 |
| Original scoped | 1,738.3 | 3,900.5 | 14.4 | 14.5 | 0.095 |
| Candidate scoped | 1,377.0 | 3,459.5 | 14.5 | 14.6 | 0.093 |

## Cluster-wide WAL observations

Medians of cluster deltas divided by HTTP operations. Insertion position includes alignment and background activity. PostgreSQL statistics can include earlier work and miss recent work until backends publish it. These counters cannot isolate an application's writes or establish how long it waited for durable commits.

| Workload | Target | LSN bytes | Reported bytes | Writes | Syncs | Write µs | Sync µs |
|---|---|---:|---:|---:|---:|---:|---:|
| Upload ×1 | Atuin | 1,170.0 | 1,125.0 | 0.4443 | 0.4443 | 5.5793 | 1,235.2917 |
| Upload ×1 | Original strict | 1,170.0 | 1,161.5 | 0.5042 | 0.5042 | 6.2224 | 1,415.7312 |
| Upload ×1 | Candidate strict | 1,170.0 | 1,126.9 | 0.4475 | 0.4470 | 5.4463 | 1,220.3030 |
| Upload ×1 | Original scoped | 1,170.0 | 1,150.3 | 0.4504 | 0.4500 | 5.1628 | 1,215.0867 |
| Upload ×1 | Candidate scoped | 1,170.0 | 1,128.9 | 0.4373 | 0.4373 | 5.3462 | 1,282.7290 |
| Upload ×10 | Atuin | 11,330.1 | 9,384.4 | 0.4775 | 0.4756 | 11.6943 | 1,775.6592 |
| Upload ×10 | Original strict | 11,330.0 | 9,632.4 | 0.4932 | 0.4922 | 9.9736 | 2,640.8145 |
| Upload ×10 | Candidate strict | 11,330.0 | 8,985.3 | 0.4199 | 0.4189 | 8.4678 | 1,716.3994 |
| Upload ×10 | Original scoped | 11,330.1 | 9,693.8 | 0.4248 | 0.4229 | 9.6289 | 1,756.2451 |
| Upload ×10 | Candidate scoped | 11,330.7 | 9,375.4 | 0.4043 | 0.4033 | 9.8965 | 1,912.0742 |
| Upload ×100 | Atuin | 112,991.6 | 105,390.2 | 0.9961 | 0.9766 | 55.2607 | 4,034.5088 |
| Upload ×100 | Original strict | 113,431.2 | 88,584.0 | 0.6016 | 0.5859 | 37.4795 | 2,481.0879 |
| Upload ×100 | Candidate strict | 113,519.2 | 99,020.5 | 0.6475 | 0.6299 | 38.1279 | 2,550.5449 |
| Upload ×100 | Original scoped | 113,555.5 | 106,336.1 | 0.6855 | 0.6660 | 41.4727 | 2,866.3672 |
| Upload ×100 | Candidate scoped | 113,535.3 | 93,101.8 | 0.5732 | 0.5566 | 36.6523 | 2,538.2646 |
