# Ordinary HTTP metrics compatibility profile (source only)

This fixture prepares one non-networked portion of [#5](https://github.com/hvckfy/Fang-Atuin/issues/5). It specifies ordinary completed-handler metric semantics; it neither installs a recorder nor adds a listener, request hook, service configuration, dependency or workflow.

## Pinned reference

The [Atuin v18.29.0 metrics module](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/metrics.rs) has Git blob `a89ccbc55e6a6f3082f4f4ebeab5b52ff0eb4a1f`. Its [lockfile](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/Cargo.lock) pins `metrics` 0.24.3 and `metrics-exporter-prometheus` 0.18.1. These identify the reference, not new Fang-Atuin dependencies.

The module installs a recorder and specifies eleven finite latency bucket boundaries in seconds:

`0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0`.

The middleware begins timing before the remaining handler is awaited. Once a response is returned, it increments `http_requests_total` by one and observes elapsed seconds in `http_requests_duration_seconds`, using the response status and the request method and path labels. This measures a returned response, not successful delivery of its bytes.

| Metric family | Kind | Ordinary label keys |
| --- | --- | --- |
| `http_requests_total` | Counter | `method`, `path`, `status` |
| `http_requests_duration_seconds` | Histogram | `method`, `path`, `status` |

The stock middleware uses a matched route path when available. This fixture deliberately covers only a finite set of synthetic matched paths; it is not evidence about the stock unmatched-path fallback or arbitrary labels.

## Independent synthetic comparison inputs

[profile.json](profile.json) records the source identity, finite bucket bounds and expected semantic values for twelve observations across four distinct label triples. The durations are exact nonnegative integer microseconds, so the intended boundary cases are unambiguous. The expected cumulative histogram counts include each matching upper boundary, and the positive-infinity count equals the observation count. The sum is expressed in integer microseconds for independent comparison; duration observations themselves are seconds in the reference recorder.

The examples separately distinguish method, path and returned status. They use fictional fixture labels, not observed routes or requests. They cover zero, adjacent microseconds around the first boundary, exact finite boundaries, an observation above the last finite boundary, and repeated observations within a series. These numbers are arithmetic fixture expectations, **not an observed Prometheus exposition or timing measurement**. No exporter-specific metric ordering, label order, HELP text, decimal spelling or extra global metric is asserted.

## Qualification still required

The existing Fang runtime revision does not provide production server metrics or a Prometheus exporter. These remain [Fang #213](https://github.com/hvckfy/Rattle-Fang/issues/213) and [#382](https://github.com/hvckfy/Rattle-Fang/issues/382); the existing structured dispatch-log hook is not a substitute for an established matching metric observation boundary. This preparation changes none of them.

A later ordinary, isolated reference check must instantiate the actual pinned stock recorder, submit the finite synthetic observations with exact declared labels and seconds, and parse its returned exposition. Compare distinct series, metric families, finite and infinite cumulative buckets, counts and sums (allow for floating-point sum representation). Do not use timed sleeps to assert equality at exact bucket boundaries. When the Fang metrics/exporter APIs are available on a reviewed pin, drive their ordinary isolated recorder with the same observations and require equivalent parsed results, separately from any real middleware integration.

Only after that check should a separately reviewed application integration compare actual matched-route completed-handler semantics. It must not infer parity from existing request logs, a synthetic counter implementation, or an arithmetic fixture. There has been no reference recorder execution, candidate exporter, scrape, listener, hosted fixture or performance result. No runtime or CI change is proposed here.
