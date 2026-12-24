# Implementation plan

Compatibility baseline: [Atuin v18.29.0](https://github.com/atuinsh/atuin/releases/tag/v18.29.0), source commit `d57805f70157da858c3d7fb6644315cc7720f1dc`, unchanged client and existing database behavior. Pinned Fang checkout `c5d498fbbc7fc35e201fe0165bd4201da0b2f571` (module version 0.2.0); Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`, Bazel 9.3.1.

| Stage | Acceptance | Tracking | Benchmark gate |
|---|---|---|---|
| 1. Foundation and HTTP contract | Health-only executable, proof-enabled build, socket witness; inventory and reproduce stable methods/status/headers, capability negotiation and errors incrementally. | #1, #2, #9 | Matched upstream GET health calibration only. No database or sync performance claim. |
| 2. PostgreSQL data layer | Preserve existing DB history, schema migrations, typed UUID/i64, encrypted record payloads, ordered queries and transaction semantics; authenticated transport and real disposable PostgreSQL backend. | #3 | Ordinary proof, integration and failure tests only. |
| 3. Authentication and actual sync | Compatible PHC Argon2id, token/session and account lifecycle; complete record sync with the unchanged original client against PostgreSQL. Verify multi-device, duplicate, malformed and authorization cases. | #4, #7 | First complete PostgreSQL sync benchmark with original upstream server, matched schema/data/API and CPU/pool limits. |
| 4. Backend and operational parity | SQLite/MySQL migrations, conflict and transaction semantics; TOML/environment/CLI, secrets, proxy policy, logging/metrics, graceful stop, optional real webhook. | #5, #6 | Ordinary proof, real-backend and compatibility tests; benchmark only if an explicit request or meaningful performance regression requires it. |
| 5. Final verification and comparison | Full unchanged-client parity across supported backends and deployment options; security and release review, document unsupported behavior. Public showcase remains a post-Fang-1.0 goal. | #7 | Final matched real-service comparison, with independent workload reproduction and raw evidence. |

The [exact protocol compatibility contract](docs/COMPATIBILITY.md) and [fixture corpus](fixtures/compatibility-cases.json) specify the stage 1 acceptance inventory and the cases to implement in stages 2–5. The definitions are inert; no route, backend, authentication or CLI compatibility is established merely by documenting it.

## Stage 2 progress

The [optional read-only PostgreSQL schema snapshot](packages/atuin-postgres-schema/README.md) is the first slice of #3: exact SQLx migration ledger checksums, finite ledger length and a selected catalog witness. The proposed ordinary CI runs the production scalar proof, negative proof mutations, unit/wire-state tests and independently seeded disposable PostgreSQL 17.6 drift controls. Hosted evidence is pending. The legacy schema fixture, complete constraint/index/default verification, explicit authentic transport, migration execution and upgrade-path evidence, typed encrypted record storage, user-scoped transaction semantics and unchanged-client integration remain open; the [compatibility contract](docs/COMPATIBILITY.md) and its inert fixture corpus still govern the eventual full acceptance. This package is not a readiness hook and does not change benchmark gates.

## Benchmark policy

Run ordinary CI and applicable proof, unit, protocol and independent integration tests for every change. Do not start benchmarks on ordinary pull requests or pushes. Run stage 1, 3 and 5 calibration/comparison through explicit milestone workflow dispatch or a separately approved, dedicated label-triggered run only; preserve exact head, source/backend/toolchain pins, resource controls and raw artifacts. Stage 1 is not an application performance result. See [health calibration methodology](benchmarks/README.md).

## Fang dependency gates

- [Fang #379](https://github.com/hvckfy/Rattle-Fang/issues/379): approved bounded Argon2id and PHC verification. [#377](https://github.com/hvckfy/Rattle-Fang/issues/377), [#215](https://github.com/hvckfy/Rattle-Fang/issues/215), [#216](https://github.com/hvckfy/Rattle-Fang/issues/216), [#386](https://github.com/hvckfy/Rattle-Fang/issues/386): token authorization/session helpers; adapt rather than silently breaking existing session records.
- [#385](https://github.com/hvckfy/Rattle-Fang/issues/385): migration tooling; additive prototype is insufficient for historical SQLx migrations. [#463](https://github.com/hvckfy/Rattle-Fang/issues/463): configurable larger pool capacities (upstream PostgreSQL/MySQL use max 100; current Fang caps at 32). Validate actual UUID binding/casts, row and byte caps before database parity. Builder [#391](https://github.com/hvckfy/Rattle-Fang/issues/391) and mapping [#389](https://github.com/hvckfy/Rattle-Fang/issues/389) are optional aids, not prerequisites for safely parameterized SQL.
- [#288](https://github.com/hvckfy/Rattle-Fang/issues/288) outbound HTTPS for configured registration webhook; [#213](https://github.com/hvckfy/Rattle-Fang/issues/213), [#382](https://github.com/hvckfy/Rattle-Fang/issues/382), [#83](https://github.com/hvckfy/Rattle-Fang/issues/83), [#138](https://github.com/hvckfy/Rattle-Fang/issues/138) observability.
- [#299](https://github.com/hvckfy/Rattle-Fang/issues/299) and [#297](https://github.com/hvckfy/Rattle-Fang/issues/297): suspended-handler CPU optimization for later performance comparison, and application policy verification. Neither establishes this application's functional readiness. A Fang release tag does not establish this application's readiness.

Full server parity includes operational options, database upgrade compatibility and security behavior, not merely a route count. A PostgreSQL-only prototype can precede full three-dialect parity. The public complete showcase remains a post-Fang-1.0 goal.
