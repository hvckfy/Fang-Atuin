# Stage 3 benchmark results

![Median requests per second by workload and target](throughput.svg)

## Candidate throughput change

Each percentage is the median of six paired changes. Within each pair, divide candidate RPS by baseline RPS and subtract one. Original and pinned use the same writer as the candidate. Positive values mean higher throughput.

| Workload | Writer | vs upstream | vs original | vs pinned |
|---|---|---:|---:|---:|
| Upload | strict | -8.55% | +1.37% | +0.70% |
| Upload | scoped | +0.25% | +1.62% | +0.46% |
| Download | strict | +91.70% | +0.19% | +2.37% |
| Download | scoped | +85.77% | +2.07% | -0.65% |
| Mixed | strict | +0.91% | +0.23% | -0.21% |
| Mixed | scoped | +20.19% | +0.69% | -0.59% |

## Absolute measurements

Values are medians of six trials. Latencies are per-trial percentiles in ms. CPU is in µs per operation. Mean and peak RSS refer to the application in MiB. Generator load is in CPU cores. Errors are totals across all six trials.

### Upload

| Target | RPS | p50 | p95 | p99 | p99.9 | Errors |
|---|---:|---:|---:|---:|---:|---:|
| upstream | 722.9 | 5.389 | 5.926 | 9.805 | 12.684 | 0 |
| original-strict | 649.6 | 5.454 | 8.863 | 10.869 | 14.149 | 0 |
| pinned-strict | 654.6 | 5.457 | 8.598 | 10.966 | 13.791 | 0 |
| candidate-strict | 655.8 | 5.449 | 8.476 | 10.343 | 12.870 | 0 |
| original-scoped | 712.6 | 5.355 | 7.604 | 10.103 | 12.928 | 0 |
| pinned-scoped | 717.6 | 5.368 | 6.219 | 9.625 | 13.500 | 0 |
| candidate-scoped | 724.5 | 5.355 | 5.993 | 9.768 | 10.720 | 0 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| upstream | 583.5 | 631.4 | 36.2 | 36.3 | 0.182 |
| original-strict | 546.9 | 988.9 | 12.5 | 12.5 | 0.156 |
| pinned-strict | 544.4 | 998.7 | 12.5 | 12.5 | 0.158 |
| candidate-strict | 546.9 | 986.9 | 12.7 | 12.7 | 0.158 |
| original-scoped | 429.7 | 585.2 | 12.2 | 12.2 | 0.173 |
| pinned-scoped | 429.7 | 583.8 | 12.3 | 12.3 | 0.171 |
| candidate-scoped | 437.0 | 580.8 | 12.7 | 12.7 | 0.173 |

### Download

| Target | RPS | p50 | p95 | p99 | p99.9 | Errors |
|---|---:|---:|---:|---:|---:|---:|
| upstream | 1,550.3 | 2.456 | 3.414 | 4.060 | 5.510 | 0 |
| original-strict | 2,878.7 | 1.316 | 1.958 | 2.370 | 2.838 | 0 |
| pinned-strict | 2,841.9 | 1.340 | 1.989 | 2.363 | 2.887 | 0 |
| candidate-strict | 2,850.0 | 1.331 | 1.968 | 2.395 | 2.788 | 0 |
| original-scoped | 2,774.6 | 1.365 | 2.069 | 2.452 | 3.061 | 0 |
| pinned-scoped | 2,879.1 | 1.314 | 1.981 | 2.381 | 2.831 | 0 |
| candidate-scoped | 2,880.3 | 1.320 | 1.999 | 2.431 | 2.893 | 0 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| upstream | 835.0 | 813.2 | 37.6 | 37.8 | 0.429 |
| original-strict | 500.5 | 426.7 | 14.0 | 14.1 | 0.669 |
| pinned-strict | 512.7 | 432.7 | 14.0 | 14.1 | 0.672 |
| candidate-strict | 505.4 | 427.0 | 14.3 | 14.4 | 0.692 |
| original-scoped | 520.0 | 432.8 | 14.0 | 14.0 | 0.677 |
| pinned-scoped | 505.4 | 426.4 | 13.9 | 14.0 | 0.663 |
| candidate-scoped | 500.5 | 438.5 | 14.2 | 14.3 | 0.679 |

### Mixed

| Target | RPS | p50 | p95 | p99 | p99.9 | Errors |
|---|---:|---:|---:|---:|---:|---:|
| upstream | 955.0 | 4.063 | 6.722 | 8.956 | 11.628 | 0 |
| original-strict | 963.6 | 3.072 | 7.115 | 9.149 | 12.233 | 0 |
| pinned-strict | 964.3 | 3.031 | 7.091 | 9.144 | 12.067 | 0 |
| candidate-strict | 964.0 | 2.971 | 7.132 | 9.411 | 13.347 | 0 |
| original-scoped | 1,149.5 | 3.699 | 7.256 | 8.344 | 12.152 | 0 |
| pinned-scoped | 1,161.4 | 3.587 | 7.252 | 8.040 | 13.630 | 0 |
| candidate-scoped | 1,151.7 | 3.229 | 7.260 | 8.376 | 11.832 | 0 |

| Target | App CPU | PostgreSQL CPU | Mean RSS | Peak RSS | Generator |
|---|---:|---:|---:|---:|---:|
| upstream | 742.2 | 762.2 | 37.2 | 37.4 | 0.263 |
| original-strict | 546.9 | 947.1 | 13.4 | 13.4 | 0.242 |
| pinned-strict | 542.0 | 941.7 | 13.5 | 13.5 | 0.240 |
| candidate-strict | 534.7 | 929.8 | 13.5 | 13.5 | 0.238 |
| original-scoped | 463.9 | 530.4 | 13.5 | 13.8 | 0.265 |
| pinned-scoped | 456.5 | 531.7 | 13.6 | 13.9 | 0.269 |
| candidate-scoped | 451.7 | 530.9 | 13.8 | 14.1 | 0.267 |
