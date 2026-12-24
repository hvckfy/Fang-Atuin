# Fang-Atuin

An experimental, independent implementation of the Atuin sync server using the [Fang](https://github.com/hvckfy/Rattle-Fang) HTTP framework and Rattle.

The compatibility target is upstream [Atuin v18.29.0](https://github.com/atuinsh/atuin/releases/tag/v18.29.0), exact [source commit d57805f](https://github.com/atuinsh/atuin/commit/d57805f70157da858c3d7fb6644315cc7720f1dc). The goal is to preserve the unchanged upstream client protocol and existing database semantics, then measure comparable server workloads. The project is not yet a replacement for Atuin and is not affiliated with upstream.

## Initial candidate

This first code slice serves only `GET /healthz` and `HEAD /healthz` over HTTP/1.1 at `127.0.0.1:8888`. It responds with the upstream health shape, media type and two protocol headers. GET has Content-Length 20; the pinned Fang transport omits Content-Length on HEAD, a known HTTP metadata difference pending reconciliation. It does not open a database, implement registration or sync, negotiate capabilities, or imply production readiness. It cannot replace a live upstream server. The [hosted proof-enabled build, unit and socket fixture](https://github.com/hvckfy/Fang-Atuin/actions/runs/51468700194/job/159052315487) passed at exact head `ef9944bb`.

Use Bazel 9.3.1 and the pinned Rattle toolchain in [MODULE.bazel](MODULE.bazel):

```sh
bazel build --override_module="rattle=$RATTLE_WORKSPACE" //:fang_atuin
./bazel-bin/fang_atuin
# In another terminal:
curl --fail http://127.0.0.1:8888/healthz
```

The example requires an existing compiler/source checkout at the pinned revision; the [hosted workflow](.github/workflows/ci.yml) is the authoritative reproducible setup. No production data, credentials or encryption keys should be supplied. Client-side encryption remains the responsibility of the upstream client.

[Plan](PLAN.md) | [Engineering rules](AGENTS.md) | [Contributing](CONTRIBUTING.md) | [Protocol inventory](docs/PROTOCOL.md) | [Compatibility contract and fixture design](docs/COMPATIBILITY.md) | [Benchmark methodology](benchmarks/README.md)

The five implementation stages are tracked in the plan. Benchmarks are deliberately milestone-only: stage 1 health calibration, stage 3 real PostgreSQL sync, and stage 5 final parity. Routine CI verifies changed behavior without benchmark runs.

## Stage 2: optional PostgreSQL schema snapshot

The independently versioned [schema package](packages/atuin-postgres-schema/README.md) implements a narrow, read-only snapshot of the 22 exact upstream SQLx migration checksums and selected catalog columns/indexes using the pinned Fang PostgreSQL driver. It does not open a database by default, alter existing databases, implement auth or record storage, or add a runtime dependency to the health executable. A matching snapshot is not a readiness or full compatibility verdict. The [hosted proof, mutation and real-backend run](https://github.com/hvckfy/Fang-Atuin/actions/runs/51480383193/job/159091231278) passed on the initial exact head `005695d0`; [package verification details](packages/atuin-postgres-schema/README.md#hosted-evidence) distinguish that result from later revisions. [#3](https://github.com/hvckfy/Fang-Atuin/issues/3) remains open.

The strengthened optional store witness requires a plain permanent PG17 heap, strict physical schema/attribute layout (no dropped slots), exact primary/series unique B-tree constraints/indexes and built-in operator classes/default deterministic collation, sole CURRENT_TIMESTAMP default, and no trigger, rewrite rule, RLS or foreign-key/inheritance/partition links. The original exact-head schema test at `464c30af` passed [hosted PostgreSQL CI](https://github.com/hvckfy/Fang-Atuin/actions/runs/51482341937/job/159097749084); the refreshed exact strict store candidate `05b6ce43` passed [native proof, four named mutations and real PG17.6 drift/restoration](https://github.com/hvckfy/Fang-Atuin/actions/runs/51513548706/job/159200439247), [read/write/reset regression](https://github.com/hvckfy/Fang-Atuin/actions/runs/51513548714/job/159200439076) and [ordinary CI](https://github.com/hvckfy/Fang-Atuin/actions/runs/51513548708), after earlier jobs were cancelled during native builds without a semantic failure result. This deliberately strict snapshot does not certify full schema parity, prevent subsequent DDL, migrate data, or grant authorization.

The next strict account/session catalog addition observes users and sessions metadata only: exact primary and globally unique username/email/password/token indexes, lower(username)/lower(email) expression indexes, built-in B-tree/default deterministic collations, expected live attributes and the specific historically dropped users slot, serial default and sequence ownership/parameters, no unexpected trigger/rule/RLS/FK/inheritance links. It never reads accounts/hashes/tokens or current sequence values, authenticates users, executes migrations or authorizes startup. Fresh pinned native proof/negative mutations and disposable PostgreSQL drift checks are pending. The separate SQLx migration tool mismatch (session lock, exact SHA-384 ledger vs bounded additive [Fang #385](https://github.com/hvckfy/Rattle-Fang/issues/385)/[#443](https://github.com/hvckfy/Rattle-Fang/pull/443)) and full history/ledger schema, driver repin, authentication and original-client gates remain open.

## Stage 2: optional typed record codec

The [typed-record package](packages/atuin-record-codec/README.md) implements a bounded JSON record batch, exact PostgreSQL-compatible integers, opaque ciphertext/envelope strings, legacy aliases and canonical field output. It reuses pinned Fang JSON; it supplies an explicit UUID dependency interface, not a production UUID parser. Actual UUID behavior depends on [Fang #464](https://github.com/hvckfy/Rattle-Fang/issues/464) and its legacy-spelling extension. There are no routes, database operations, client encryption, or new root executable dependencies. The provisional limits are not upstream workload parity. The [exact hosted typed codec run](https://github.com/hvckfy/Fang-Atuin/actions/runs/51485686879/job/159108840743) on `b2fde865` passed its bounded scalar proofs, native tests, planted negatives and synthetic independent JSON witness.

## Stage 2: optional PostgreSQL record reads

The [PostgreSQL record read slice](packages/atuin-postgres-records/README.md) connects caller-trusted scope to typed record pages and per-series tail indices using fixed parameterized queries. It consumes the existing record codec and pinned PostgreSQL driver; the read slice adds no runtime UUID parser, authentication, writes, HTTP routes or startup validation. The provisional default-collation profile and disposable fixture are not general deployment or full database/client compatibility. The existing Fang pin predates the hardened malformed/fatal PostgreSQL recovery work in [Fang #469](https://github.com/hvckfy/Rattle-Fang/pull/469); later deployment integration must re-evaluate that driver boundary. The [exact hosted PostgreSQL read run](https://github.com/hvckfy/Fang-Atuin/actions/runs/51489066615/job/159120071578) on `b79b4e3a` passed native bound proofs, mutations and real isolated PostgreSQL 17.6 fixture controls.

## Stage 2: optional bounded PostgreSQL inserts

The [explicit write interface](packages/atuin-postgres-records/README.md#explicit-bounded-inserts) adds one bounded atomic record batch, caller-trusted write scope, a required reusable UUIDv7 source ([Fang #470](https://github.com/hvckfy/Rattle-Fang/issues/470)), series first-payload-wins conflict handling and fail-closed rollback/COMMIT uncertainty. Unlike broad upstream conflict suppression, a visible accidental internal ID collision rejects the batch. Cancellation is cooperative at explicit checks, not an atomic race with COMMIT or an interrupt of an in-flight operation; even an empty batch checks it. No default ID source, auth, HTTP route, deletion, or implicit production writes. The exact initial writer candidate `2f5b390a` passed [hosted PostgreSQL run 51493381429](https://github.com/hvckfy/Fang-Atuin/actions/runs/51493381429/job/159134411219): 15 native read/write test functions, six named proof mutation rejections, restored build and actual disposable PG17.6 atomicity, collision, tenant, RLS and rollback controls. [Ordinary CI](https://github.com/hvckfy/Fang-Atuin/actions/runs/51493381479) also passed. Historical evidence is not proof of the reset slice.

## Stage 2: optional PostgreSQL store reset

The [explicit store-reset interface](packages/atuin-postgres-records/README.md#explicit-record-store-reset) is a separate trusted authorization scope for fixed bound user-only deletion, exact canonical DELETE row count, cancellation and COMMIT uncertainty. It does not expose a route, authenticate users, delete account/session/history records or block concurrent uploads. Proposed controls include native command/count checks, seven exact proof mutations, and disposable PG tenant, trigger rollback, RLS and metadata preservation. The exact reset candidate `51ac7f60` passed [hosted PostgreSQL attempt 2](https://github.com/hvckfy/Fang-Atuin/actions/runs/51497255743/job/159176377969): proof build, native 18 test functions, 13 named proof mutation rejections/restored build, disposable tenant isolation, exact count three/repeat zero, pre-cancel, trigger rollback, RLS refusal and psql account/history/session/other-tenant preservation. [Ordinary CI](https://github.com/hvckfy/Fang-Atuin/actions/runs/51497255780) also passed. The first attempt was cancelled with unavailable logs; no proof failure or source change observed. This is only exact historical reset evidence. #3 remains open for constraints, migration and deployment parity, real auth and unchanged-client sync.

## License

MIT. This independent project is informed by the protocol and source of upstream Atuin v18.29.0; upstream copyright and permission notice are retained in [LICENSE](LICENSE). Fang is an independently licensed Apache-2.0 dependency. No upstream Rust source is copied into this initial implementation.
