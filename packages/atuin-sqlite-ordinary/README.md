# Ordinary SQLite selected-record witness (Stage 4)

This optional standalone test root addresses the first ordinary data slice of
[Fang-Atuin #6](https://github.com/hvckfy/Fang-Atuin/issues/6). It is not a
server, application backend, production route, auth/authority test, SQLx
migration runner, or complete SQLite backend implementation.

The upstream [Atuin v18.29.0](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc)
server genuinely selects PostgreSQL, SQLite and MySQL. SQLite is not just the
local client database. The source reference is the exact pinned SQLx 0.9.1
SQLite driver and ordinary stock record query/binding profile, not the entire
stock server. The [migration inventory](fixtures/migration-inventory.json)
binds the selected initial store/table and unique index, historical cache
table/index creation and cache removal to three exact stock SQL files. Their
original bytes and MIT notice are included. Only five reviewed fixed statement
spans are used. The native literals are exact span bytes; the reference reads
the same committed bytes using fixed offsets. The stock reference passes these
compile-time included spans as `&'static str` to SQLx's ordinary query API;
no dynamic SQL audit wrapper is required. No generic SQL splitter,
arbitrary SQL input or complete upstream migration ledger is used.

## Optional native target

The independent module pins the existing reviewed Fang SQLite package at
`3ff181b7f5d45a7ae5ef292235bf886aa212ddbc` (its existing SQLite 3.55.0
foreign image) and Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`,
Bazel 9.3.1. It repeats that package's root-selected nightly foreign-image
toolchain settings, with no second engine or new FFI declarations. The
`ordinary_sqlite_fixture` target permits exactly the ten existing private
Fang SQLite foreign imports, retains the conditional foreign boundary and
disables fallback. This does not change the root module, default Fang-Atuin
dependencies, existing workflows, proof gates, authentication, deployment or
application source.

The independent [reference source](fixtures/reference.rs) uses stock ordinary
ordinal SQL and actual typed SQLx `Uuid` binding on the pinned SQLite driver.
No new Cargo manifest, lock, dependency or reference build feature is required.
The ordinary optional hosted job checks out the exact stock revision and lock,
copies this source into a temporary auto-discovered binary in the stock
workspace, and checks the three included SQL files against the stock originals.
It builds with the existing SQLx SQLite, Tokio and UUID features using locked
Cargo 1.98.0. The native build uses the pinned proof-enabled Rattle rules
without fallback. Both arms report the actual linked SQLite version and
source ID from their own connection, plus the hashes of the executables used. The
stock reference selects the stock WAL/create open settings on one sequential
connection; this is not stock pool behavior. The native driver intentionally
uses its existing documented open/profile and denies general PRAGMA. The
journal, lock timing, pool and engine differences remain unproved; do not
infer parity for them.

## Ordinary synthetic contract

Each arm receives only a previously absent file in its own caller-owned
private disposable directory. Both refuse an existing file by exclusive
creation before opening it. The [hosted caller](fixtures/run-pair.py) creates and
cleans up those exact separate private directories, including SQLite side
files, after both processes exit. It never passes an application path or a
shared/real user database. It runs only in the ordinary GitHub-hosted workflow,
not local or production execution.

- Apply the exact selected store table and unique index. Use only a fixed
  synthetic numeric fixture identity, two distinct synthetic host UUIDs,
  ordinary tags, nonnegative representable signed-i64 index/timestamp values
  and ASCII synthetic payloads. The stock typed UUID adapter stores BLOB16
  even under SQLite TEXT affinity; verify actual storage class, length and
  bytes for all three UUID columns.
- Bind explicit values. Preserve stock targetless
  `INSERT ... ON CONFLICT DO NOTHING` and do not replace it with
  `INSERT OR IGNORE`. The two ordinary uniqueness no-op cases retain every
  stored field. The initial committed set and explicit rollback are checked.
  The native uses anonymous positional placeholders because that driver
  requires them; stock retains its ordinal statement. Fixed server IDs are
  separately synthetic per arm; this does not evaluate UUIDv7 generation,
  and no server ID or nondeterministic default creation time is compared
  across arms.
- Apply the selected historical ordinary cache creation/removal spans, check
  catalog objects, and demonstrate identical stored rows through cache
  removal and close/reopen. The complete per-arm snapshot includes internal
  server identity and observed default creation time before and after;
  neither is compared across arms. No full stock migration history, auth
  schema, final orphan cleanup or SQLx ledger compatibility is claimed.
- Verify and emit actual deterministic inclusive ordered pages/limits and
  per-host/tag MAX with the exact selected ordinary record fields. The
  per-arm checks compare full UUID bytes and every selected field; the
  compact output includes distinguishing UUID marker bytes and logical
  fields only. Status rows are matched to their expected keys before
  emitting a deterministic order, not compared in backend return order.

The optional [ordinary SQLite workflow](../../.github/workflows/sqlite-ordinary.yml)
runs only on pull requests affecting this optional package or its workflow.
It checks out the exact PR head with a read-only token, builds both arms
without additional dependencies or cache writes, and runs them sequentially.
The native target retains its existing conditional foreign boundary and
fallback setting. The caller requires both bounded successful exits,
validates a separate engine header, retains the complete bounded stdout in
the ordinary job log, and compares the unchanged logical bytes against
[the exact expected receipt](fixtures/expected-receipt.txt) using
[the pure comparator](fixtures/compare_receipts.py). The original logical
receipt remains 511 bytes. Native SQLite must be the pinned 3.55.0 engine;
the reference's observed engine may differ. The engine identities do not
establish journal, locking, pooling or concurrency parity. No partial or
unassociated output is accepted. The exact hosted result is recorded below.

## Exact hosted result

Merged [#78](https://github.com/hvckfy/Fang-Atuin/pull/78), exact tested head
`3fcd490b99ecfeb34a41a500db9d0379d78f4d93`, passed the
[ordinary SQLite job](https://github.com/hvckfy/Fang-Atuin/actions/runs/52447787478/job/162246182967).
The proof-enabled native and locked stock reference builds succeeded. Both
actual fixtures exited successfully, each emitting its complete 511-byte
logical receipt; both receipts matched the committed expected bytes exactly.
The engines observed through the actual connections were SQLite 3.55.0
(native) and 3.51.3 (stock SQLx). The executable identities and removal of
both owned disposable database directories were independently checked.
This verifies the selected five ordinary migration spans, typed record
storage, duplicate no-op, commit/rollback, ordered pages, series maxima,
and reopen persistence within the documented synthetic contract, for that
exact head. Different linked engines and open settings remain a limitation;
this is not a timing or full backend parity result.

## Explicit non-goals

No stock whole-schema or SQLx ledger/history parity, WAL/pooling/concurrency
parity, other backend, protected data, auth/authority behavior, live route,
real user data, unchanged-client sync or performance claim. The general
migration adapter and dialect-specific transaction/locking work remain
[Fang #385](https://github.com/hvckfy/Rattle-Fang/issues/385), and explicit
SQLite profile versus network pool choices remain
[Fang #463](https://github.com/hvckfy/Rattle-Fang/issues/463). The existing
PostgreSQL Stage 3 evidence is unchanged. The result above applies to the
exact tested source and selected fixture, not all later versions or database
profiles. #6 remains open.
