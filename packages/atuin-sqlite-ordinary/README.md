# Ordinary SQLite record witness and migration composition (Stage 4)

This optional standalone test root addresses the ordinary data and
migration-composition slice of [Fang-Atuin #6](https://github.com/hvckfy/Fang-Atuin/issues/6).
The original selected-record mode remains intact; the proposed second
mode composes the accepted fixed-stock native migration adapter with
the same ordinary record operations. It is not a server, application
backend, production route, auth/authority test or general migration
tool. The migrated mode has not yet been verified in Fang-Atuin CI.

The upstream [Atuin v18.29.0](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc)
server genuinely selects PostgreSQL, SQLite and MySQL. SQLite is not just the
local client database. The source reference is the exact pinned SQLx 0.9.1
SQLite driver and ordinary stock record query/binding profile, not the entire
stock server. The [migration inventory](fixtures/migration-inventory.json)
binds the selected initial store/table and unique index, historical cache
table/index creation and cache removal to three exact stock SQL files. Their
original bytes and MIT notice are included. The original mode uses only
five reviewed fixed statement spans. Its native literals are exact span
bytes; the reference reads the same committed bytes using fixed offsets.
The stock reference passes these compile-time included spans as
`&'static str` to SQLx's ordinary query API; no dynamic SQL audit wrapper
or generic SQL splitter is required. This original mode does not use a
complete upstream migration ledger.

## Optional native target

The independent module pins the accepted fixed-stock adapter, SQLite driver,
pure SQLx profile, SHA-384 adapter and selected OpenSSL backend from the
same merged Fang revision `fe1bd270fb23e78bffb7f790166a90774fb010d8`
([Fang #689](https://github.com/hvckfy/Rattle-Fang/pull/689)). All 23
SQLite-package blobs match the earlier #78 driver pin
`3ff181b7f5d45a7ae5ef292235bf886aa212ddbc` exactly, including its
SQLite 3.55.0 foreign image. Rattle remains
`3237c1496bb7566637d2bacf51c67d8c984d4e56`, Bazel 9.3.1, and the same
root-selected nightly foreign-image toolchain. The ordinary fixture
links the existing isolated provider, with the ten existing SQLite
imports and the one already reviewed SHA-384 import and fallback
disabled. There is one native fixture binary with two modes, no second
engine or new FFI declaration, root Fang-Atuin dependency, default
provider change, production startup path, authentication change,
deployment or application source change. #78's verified receipt remains
historical evidence for its exact head.

The independent [reference source](fixtures/reference.rs) uses stock ordinary
ordinal SQL and actual typed SQLx `Uuid` binding on the pinned SQLite driver.
No new Cargo manifest, lock, dependency or reference build feature is required.
The ordinary optional hosted job checks out the exact stock revision and lock,
copies this source into a temporary auto-discovered binary in the stock
workspace, checks the three included original-mode SQL files and all nine
fixed stock SQLite migration source identities before compiling. It
builds with the existing SQLx SQLite, migration, Tokio and UUID features
using locked Cargo 1.98.0. The native build uses the pinned proof-enabled Rattle rules
without fallback. Both arms report the actual linked SQLite version and
source ID from their own connection, plus the hashes of the executables used. The
stock reference selects the stock WAL/create open settings on one sequential
connection; this is not stock pool behavior. The native driver intentionally
uses its existing documented open/profile and denies general PRAGMA. The
journal, lock timing, pool and engine differences remain unproved; do not
infer parity for them.

## Original ordinary synthetic contract

The original mode receives only a previously absent file in each
caller-owned private disposable directory. Both arms refuse an existing
file by exclusive creation before opening it. The [hosted caller](fixtures/run-pair.py) owns the four exact private
directories for both modes and cleans them up, including SQLite side
files, after the child processes exit. It never passes an application path or a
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
It checks out the exact PR head with a read-only token, builds both
existing fixture binaries with the pinned optional modules and no cache
writes, and runs the modes sequentially in the existing job. The native
target retains its conditional foreign boundary and fallback
disabled. The caller requires bounded successful exits, validates
separate engine headers, retains complete bounded stdout in the ordinary
job log, and uses the [pure comparator](fixtures/compare_receipts.py).
The original [expected receipt](fixtures/expected-receipt.txt) remains
byte-identical at 511 bytes. The separately
[expected migrated receipt](fixtures/expected-migrated-receipt.txt)
is a proposed deterministic 1,813-byte comparison, not an observed
result. Native SQLite must be 3.55.0; the reference's observed engine
may differ. Engine identity does not establish journal, locking, pooling
or concurrency parity. No partial or unassociated output is accepted.

## Proposed fixed-migration and ordinary-record composition

Fang's accepted fixed-stock adapter has its own exact
[hosted job](https://github.com/hvckfy/Rattle-Fang/actions/runs/52521782396/job/162492757029)
on `cf2c8b6a190f295f494162e1b4a518592aa94637`, with successful native
build/tests, locked stock reference build and stock/native migration
fixture steps; the tested tree is the exact merged Fang #689 tree.
That is separate migration-package evidence, not this new Fang-Atuin
composition result.

The existing reference executable's preparation mode invokes actual
stock SQLx `Migrator.run_to(0)` to create the default empty ledger in
each of two additional private, disposable databases and closes each
connection. The migrated native mode opens that owned prepared file
with a dedicated connection, calls
`fang_sqlx_sqlite::apply_atuin_v18_29_0(connection, 0)` and reopens
after confirmed prefix nine. The migrated stock mode invokes the
actual pinned original SQLx Migrator on the other prepared file.
There is no native absent-ledger initialization, generic source input,
runtime backend or arbitrary user database.

Both then use the same selected ordinary inserts, duplicate no-op,
rollback, typed storage, inclusive pages, limits, series maxima and
close/reopen assertions as the original mode, but on the final
stock-migrated schema. Neither manually replays the selected store/cache
DDL in this mode. Compare the nine actual ordered version/description/
whole-source SHA-384 identities using the accepted
[fixed inventory](https://github.com/hvckfy/Rattle-Fang/blob/fe1bd270fb23e78bffb7f790166a90774fb010d8/packages/fang-sqlx-sqlite/stock-migration-inventory.json),
verify the final store/index and absent cache, and preserve the complete
six-field ledger snapshot, including installed_on and execution_time,
unchanged before/after record operations, close/reopen and queries within
each arm. Native new timing stays -1; stock timing and creation timestamps
are observed locally, not compared across arms.

Only the original synthetic ordinary record values are inserted after
migration. The numeric fixture identity is not a login/account; no real
user or history data or account/session/token rows are inserted. This
does not exercise referential ownership or auth. The final orphan purge
has already run on the empty fixture; this is not another purge test.
The accepted adapter's VM, locking and timing limits remain, and it
neither initializes an absent ledger nor supports general migrations or
live data. This test connects the two existing functional slices; it does
not implement a SQLite sync backend or change default PG configuration.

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

No general stock whole-schema or SQLx ledger/history parity,
WAL/pooling/concurrency parity, other backend, protected data,
auth/authority behavior, live route, real user data, unchanged-client
sync or performance claim. The fixed stock adapter is accepted in Fang;
broader migration and dialect-specific transaction/locking work remain
[Fang #385](https://github.com/hvckfy/Rattle-Fang/issues/385), and explicit
SQLite profile versus network pool choices remain
[Fang #463](https://github.com/hvckfy/Rattle-Fang/issues/463). The existing
PostgreSQL Stage 3 evidence is unchanged. The result above applies to the
exact tested source and selected fixture, not all later versions or database
profiles. #6 remains open.
