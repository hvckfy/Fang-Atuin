# Implementation plan

Compatibility baseline: [Atuin v18.29.0](https://github.com/atuinsh/atuin/releases/tag/v18.29.0), source commit `d57805f70157da858c3d7fb6644315cc7720f1dc`, unchanged client and existing database behavior. Pinned Fang checkout `c5d498fbbc7fc35e201fe0165bd4201da0b2f571` (module version 0.2.0); Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`, Bazel 9.3.1.

| Stage | Acceptance | Tracking |
|---|---|---|
| A: bootstrap | Health-only executable, proof-enabled build, independent HTTP socket witness; no sync or DB claims. | #1 |
| B: protocol | Typed request/response JSON, exact method/status/headers, capability negotiation with stale-token branches, path prefix, fallback and error compatibility. | #2 |
| C: PostgreSQL | Migrations and existing DB history, typed UUID/i64 and encrypted record payloads, authenticated session, scoped SQL and transaction semantics. Real isolated test database. | #3 |
| D: authentication | PHC Argon2id compatibility, bounded work, secure opaque token generation/lookup, user and account routes; existing sessions remain compatible. Tenant separation, malformed/unauthorized inputs. | #4 |
| E: operations | TOML/environment/CLI and secret-file precedence, metrics/log redaction, proxy policy, graceful stop, optional real registration webhook. | #5 |
| F: full database parity | SQLite and MySQL migrations, upsert/transaction/pagination compatibility and driver bounds, real backends. | #6 |
| G: release decision | Unchanged upstream client end-to-end including sync; compare equivalent workloads on matching CPU/DB/pool/transport settings. No claim until actual evidence. | #7 |

## Fang dependency gates

- [Fang #379](https://github.com/hvckfy/Rattle-Fang/issues/379): approved bounded Argon2id and PHC verification. [#377](https://github.com/hvckfy/Rattle-Fang/issues/377), [#215](https://github.com/hvckfy/Rattle-Fang/issues/215), [#216](https://github.com/hvckfy/Rattle-Fang/issues/216), [#386](https://github.com/hvckfy/Rattle-Fang/issues/386): token authorization/session helpers; adapt rather than silently breaking existing session records.
- [#385](https://github.com/hvckfy/Rattle-Fang/issues/385): migration tooling; additive prototype is insufficient for historical SQLx migrations. [#463](https://github.com/hvckfy/Rattle-Fang/issues/463): configurable larger pool capacities (upstream PostgreSQL/MySQL use max 100; current Fang caps at 32). Validate actual UUID binding/casts, row and byte caps before database parity. Builder [#391](https://github.com/hvckfy/Rattle-Fang/issues/391) and mapping [#389](https://github.com/hvckfy/Rattle-Fang/issues/389) are optional aids, not prerequisites for safely parameterized SQL.
- [#288](https://github.com/hvckfy/Rattle-Fang/issues/288) outbound HTTPS for configured registration webhook; [#213](https://github.com/hvckfy/Rattle-Fang/issues/213), [#382](https://github.com/hvckfy/Rattle-Fang/issues/382), [#83](https://github.com/hvckfy/Rattle-Fang/issues/83), [#138](https://github.com/hvckfy/Rattle-Fang/issues/138) observability.
- [#299](https://github.com/hvckfy/Rattle-Fang/issues/299) and [#297](https://github.com/hvckfy/Rattle-Fang/issues/297): suspended-handler CPU optimization for later performance comparison, and application policy verification. Neither establishes this application's functional readiness. A Fang release tag does not establish this application's readiness.

Full server parity includes operational options, database upgrade compatibility and security behavior, not merely a route count. A PostgreSQL-only prototype can precede full three-dialect parity. The public complete showcase remains a post-Fang-1.0 goal.
