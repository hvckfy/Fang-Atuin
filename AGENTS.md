# Fang-Atuin engineering rules

## Scope and compatibility

- Follow [PLAN.md](PLAN.md) and [docs/PROTOCOL.md](docs/PROTOCOL.md). Keep the upstream client unchanged and pin the upstream reference, Fang, Rattle and all reviewed dependencies. Rattle is not Rust: verify the selected language and library APIs against their pinned sources.
- Implement real functionality incrementally. Never advertise unimplemented capabilities or present an incomplete server as production-ready. Preserve existing client wire behavior and database semantics; document explicit compatibility exceptions. No hidden mock auth, test trust transport in deployment, secret disclosure, unapproved crypto, unbounded inputs, or data-destructive default.
- All code, documentation and messages in the repository are in English. Use clear names, maintainable implementations, precise error handling, small focused functions and minimally coupled optional packages. Preserve upstream license and attribution.

## Change workflow

- Claim or create a scoped issue before implementing; branch from the latest verified main. Keep one coherent PR per task. Review actual diff, tests, and docs; merge only after the relevant exact-head hosted checks and independent review succeed. Never bypass a failed, pending, skipped required, or weakened check. Delete only merged project-owned branches.
- Build, verify and test using the pinned GitHub-hosted Ubuntu 24.04 runner; no local builds or tests. Do not waive proof obligations or add unchecked assumptions. Add production-linked bounded contracts where supported and report exactly what they prove; a proof-enabled build alone is not functional verification.
- Add meaningful positive, boundary, malformed, ownership, failure and integration tests. Retain the original client and disposable pinned real backend fixtures; never test against real user data. Obtain maintainer approval before new dependencies, FFI, external CI tooling or expansion of trusted boundaries.
- Update the README, plan, protocol inventory, evidence and any affected Markdown in the same PR. Do not replace historical verified links with pending evidence. Keep implementation and CI path-scoped; the runtime must not build benchmark/test dependencies.

## Performance

- Run benchmarks only at the documented stage 1, 3 and 5 milestone gates (or explicitly approved regression investigation/repeat), through manual dispatch or a dedicated approved run. Never trigger a benchmark on ordinary PR/push CI; retain proof and tests for each change.

- Compare the pinned original upstream server and exact Fang-Atuin candidate under the same API behavior, dataset, database, CPU placement, load generator, connection profile and response validation. Record raw throughput, P99, CPU, RSS, errors and run metadata. Calibrate health separately and never extrapolate from it to full sync. Flag client/DB bottlenecks, mismatched limits, and incomplete scenarios. No headline speed claim from an unverified run.
