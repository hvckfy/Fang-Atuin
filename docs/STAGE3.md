# PostgreSQL sync profile

[Upload batch comparison](../benchmarks/postgres-upload/README.md) against
0.0.2 and Atuin 18.29.0 with the same Fang dependency in both application builds.

[Comparison with Atuin 18.29.0](../benchmarks/atuin-18.29.0-separate-machine/README.md)
on a separate machine, for the release build and both writers

[First hosted client and benchmark results](../benchmarks/stage3-52232371509/README.md),
for a development build of an earlier revision

Use a fresh isolated PostgreSQL 17.6 instance. Do not point this build at
a live server or existing account database. Run one loopback instance only.
The health-only invocation without a sync directory remains available.

1. Provision an empty database owned by a non-superuser migration role,
   plus a distinct unprivileged login role named `fang_sync`. Require TLS
   and SCRAM. Use independent random 64-character hexadecimal passwords.
2. In an operator-owned directory (0700) put the trusted CA in `ca.pem`,
   the migration credential in `service-password`, the runtime credential
   in `sync-password` (both without trailing newline), and a persistent
   32-byte random binary `session-key`. Use regular, service-owned files with mode 0400 or 0600.
   The secret reader rejects symbolic links and preserves input bytes.
3. Set the environment below for this example and supply actual values
   matching the provisioning. Only run initialization once, with exclusive
   maintenance access and after confirming the database is empty.

```sh
export FANG_ATUIN_SYNC_DIR=/srv/atuin/private
export FANG_ATUIN_PG_ADDRESS=127.0.0.1:5432
export FANG_ATUIN_PG_CERT_IDENTITY=localhost
export FANG_ATUIN_PG_DATABASE=atuin
FANG_ATUIN_INIT_EMPTY=1 FANG_ATUIN_PG_SCHEMA_OWNER=atuin_owner ./fang_atuin
```

4. After a successful migration and final check, remove the owner
   credential from runtime access. Have the administrator apply
   [sync-role.sql](sync-role.sql) to that database. Start `./fang_atuin`
   without the initialization variables. The default HTTP port is 8888.
   Keep the service isolated. Registration is open to local clients.
   Do not automatically retry a failed migration.

Before opening its listener the service checks out one runtime connection.
`verify_lease` checks the database, login, effective role and TLS. A strict
read-only transaction on that same connection checks session table access
and, when requested, the scoped writer policy. An admission or cleanup
failure stops startup. If a writer policy check fails during a request,
the driver retires that connection even after successful rollback.

Clients use legacy CLI sync, with unique sessions per login. Password
change revokes all sessions. POST /logout revokes the presented token.
The private table holds keyed digests, with a 30-day lifetime and up to
64 live sessions per user. A page or status request reads the session and
the records in one statement. Every other request checks the session again
inside its account's process-local critical section. No multi-instance coordination,
full A3 clock-floor guarantees, or raw session migration is claimed.
Uploads and pages are limited to 100 records and 1 MiB. The status profile
admits at most 128 series. CI verifies the client against the actual PID.

## Stage 3 measurement

Manual CI input `compare_stage3` requests a comparison after all acceptance
jobs pass. The benchmark runner checks the candidate checksum against the
client receipt and repeats the client exercise on a fresh PostgreSQL
fixture before any measurement. Four alternating pairs per scenario use
four HTTP streams on the same host, reconnecting every 64 requests. Each stream has its
own synthetic account. Uploads insert one new record per request using
synthetic metadata and opaque client-generated ciphertext. Downloads
read an unchanged page of 100 real records. Mixed streams alternate.
The load phase measures HTTP replay, not interactive CLI command speed.
Percentiles include response validation. Raw per-stream latencies,
process CPU, sampled RSS, generator CPU, placement and errors are retained.
At 2048 requests per trial P99.9 is sensitive to individual outliers.
Treat shared CPU placement, load generator saturation, database limits
and incomplete pairs as limitations. Server CPU excludes PostgreSQL.

## Sync optimization repeat

For #67, compare the pinned original server with this candidate under the
same manual compare_stage3 workflow and the unchanged load driver. Keep
the original results above as a historical baseline, not a simultaneous
third server. Compare paired ratios across runs to account for runner speed.

This section describes the implementation that the repeat measured.
[Session checks inside the statements](#session-checks-inside-the-statements)
replaces the separate checks and the metadata check of reads.

The eight sync workers can each hold one of 100 leases while waiting for
the account lock. Session validity is still checked in separate statements
before and after the wait. The guard covers the operation through completion
of database work and encoding, but not the final connection reset.
Scoped transactions select their mode in BEGIN. One SELECT checks isolation
and access mode and applies both local settings, checking the returned
effective values before using the store. A successful single new record
or page now takes eight explicit SQL commands including DISCARD ALL
(previously twelve). This is a source count, not a packet measurement.

The page encoder retains the metadata check, ordered selection in the same
snapshot, exact rollback and final escaped size limit. Its fixed fields go
into one buffer. Tests compare output against the former nested writer.
Neither the per-record conflict handling nor the benchmark workload changes.

## PostgreSQL driver comparison

Compare the dependency-only control `b606415` with the explicit PostgreSQL changes on Fang `a1ada7c2`. Use the same manual comparison, original client, driver limits and PostgreSQL fixture. At this step the single-principal pool permitted controlled reuse only for account ID, session, password hash and username lookups against the pinned tables. These queries use built-in comparisons and no session-changing functions. Reassess the list if the schema, role or functions change. Any transaction or unregistered query still forces a strict reset. The two authorization queries share the lease and execute independently.

UUIDs use the binary driver type. Downloaded pages consume borrowed rows and retain validated typed records until rollback. Uploads kept explicit BEGIN, scoped settings, per-row collision checks, exact DML counts, cancellation and COMMIT handling at this step. The [upload changes](#application-only-sync-experiment) later batched the inserts inside the same transaction with `execute_many_in_transaction`.

### Repeat with Fang cc2e5c4f

Use the [previous optimized run](https://github.com/hvckfy/Fang-Atuin/actions/runs/52264105742) on `31c729d` as the reference. The [Fang changes](https://github.com/hvckfy/Rattle-Fang/compare/a1ada7c2...cc2e5c4f) affect profiling tools, documentation and CI. The server sources, PostgreSQL options, client, fixtures and measurement code are unchanged. Compare executable hashes and within-run ratios before interpreting changes in absolute throughput.

### Single-statement sync reads

[Session checks inside the statements](#session-checks-inside-the-statements) replaces both SELECTs of this experiment. Repeat [the cc2e5c4f run](https://github.com/hvckfy/Fang-Atuin/actions/runs/52348003339) without changing Fang, the driver, fixture, runner configuration or upstream. The dedicated service pool adds two exact, schema-qualified SELECTs. Each runs in an idle lease after **both** session checks. The account lock still spans the second authorization and the store operation. No account data, authorization result or page is cached.

One ordered materialized selection supplies both byte admission and payload. Invalid or empty selections transmit only metadata plus nulls. Active row security fails closed, including for empty results. Rows feed the bounded canonical encoder without retaining borrowed fields. No bytes are published before checking the entire result and idle state. Successful pages and indexes transfer their buffers to the completion when capacity allows. The old repeatable-read paths remain the PostgreSQL fixture oracle.

Uploads draw independent UUID randomness together per bounded batch. Explicit transaction settings, collision checks, duplicate handling, cancellation and COMMIT are unchanged. No implicit batch commit. Compare paired runs and errors, not only raw RPS on different hosts. This experiment does not requalify the separately pinned optional A3 owner.

### Fang e1edd7c4 repeat

For this repeat, all Git overrides for Fang, including PostgreSQL, secure transport, SQLx, auth and UUID, used [e1edd7c4](https://github.com/hvckfy/Rattle-Fang/commit/e1edd7c45efb0979cbbcb20b659db88fbc29efbc). The unified service and standalone roots use Rattle 3237c149. CI checks the module, repository, revision and source prefix for each override. The pinned compiler toolchain and upstream reference are unchanged.

Use [run 52362139554](https://github.com/hvckfy/Fang-Atuin/actions/runs/52362139554) and [repeat 52365167320](https://github.com/hvckfy/Fang-Atuin/actions/runs/52365167320) as controls. The new secure driver enables TLS read-ahead by default. The application still uses strict reset for writes, the existing explicit transaction checks and the same page query. This measures the dependency change without opting into controlled inserts. Keep PostgreSQL 17.6, Atuin 18.29.0, four pairs and the same CPU allocation. Compare within-pair throughput and retain latency tails, CPU and RSS alongside the raw samples.

### Application-only sync experiment

The repeat uses the same e1edd7c4 drivers, unmodified client, generator,
pool limit and server CPU placement as run 52382969994. HTTP workers
default to the available parallelism capped at four (fallback four).
The optional decimal FANG_ATUIN_HTTP_WORKERS (1–4) and
FANG_ATUIN_SYNC_WORKERS (1–8, default eight) allow separate comparisons.
The queue still admits 32 jobs. The producer unlocks before waking a worker.

FANG_ATUIN_TRACE_STAGES=1 enables opt-in microsecond intervals, including
queue, checkout, upload phases and release. `/api/v0/me`,
logout, uploads and store reset also report authorization and stripe wait.
The last operation interval excludes any separately reported upload phases.
In this earlier experiment the counters stopped before the strict reset.
The [current diagnostic](../benchmarks/postgres-upload/tables.md#serial-driver-diagnostics)
includes release.
Tracing affects timings and must remain off for the paired comparison.

That version folded the first ID check into transaction setup. Larger
uploads checked remaining IDs separately before batching inserts and
rechecking skipped IDs. That experiment timed single-record uploads only.
The [batch comparison](#upload-batches) measures all three upload sizes.

### Fang 64b34403 repeat

Use [64b34403](https://github.com/hvckfy/Rattle-Fang/commit/64b344032e96686cedd2f38d7e6056feeba48cab)
for the core and all Fang packages. Compare against the same application
in runs 52393664600 and 52397292422. Keep the 100-slot pool, strict
return after writes and worker defaults. This isolates the dependency
update, including clock and row decoding changes. The new optional
scoped-insert pool is a separate experiment, not enabled by a pin change.

### Optional scoped upload experiment

The default remains strict. To compare the new driver API on the same
revision, use a fresh isolated database and the exact 22 migrations above.
Only a dedicated non-owner fang_sync login is supported. After applying
sync-role.sql, the disposable CI fixture sets its login defaults:

```sql
ALTER ROLE fang_sync SET search_path = pg_catalog;
ALTER ROLE fang_sync SET row_security = off;
```

Set FANG_ATUIN_SCOPED_INSERTS=1 only for this audited layout. No role
changes are performed by the application. Do not enable on an existing
database, with custom defaults, functions, triggers, policies or indexes.
Drain the pool before any schema or role change. Startup checks the
principal and selected catalogue properties, not the entire migration
history. The restricted login has neither superuser nor BYPASSRLS.
The server rejects active row security rather than accepting a filtered
collision result. Each upload verifies isolation, write permission and
both effective settings before insertion. No setting-mutating statement
is registered for reuse.

The pool admits up to 100 physical connections. Audited uploads can
preserve the prepared read cache across transactions. INSERT statements
remain unnamed. A store reset rechecks authorization under the account
lock and explicitly selects a strict write transaction. Credential
changes and logout also require strict cleanup.
Phase tracing now includes resets and driver elapsed nanoseconds through
release. These diagnostics are disabled during the comparison. Compare
against the strict control 9a19740 using the same paired workload.

[Both writers](../benchmarks/atuin-18.29.0-separate-machine/README.md#writers)
are measured against Atuin 18.29.0 on a separate machine. With the strict
default, mixed throughput is about 10% lower than that of Atuin, and
PostgreSQL uses about 50% more CPU on uploads. The scoped writer avoids
both costs. Downloads do not depend on the setting.

### Session checks inside the statements

A page request sent three statements: the session check, the same check
again under the account lock, and the page. The page statement now selects
the account from `sync_private.sessions` itself. PostgreSQL evaluates both
parts in one snapshot, so a logout, a password change or an expiry either
precedes the whole read or follows it. The request takes no account lock and
sends one statement. Status requests work the same way.

Both statements require UTF8 on both sides and inactive row security. The
page statement also compares the bytes of the tag, limits every field and
returns rows in strict `idx` order. It never skips one: an oversized field
arrives as NULL and refuses the page. The encoder applies the 1 MiB document
limit while rows arrive. It replaces the size check inside the former
statement, so PostgreSQL can now send an oversized page of up to 100 bounded
rows before the service refuses it.

An empty result does not say why it is empty. Only then a second statement
distinguishes, in a snapshot of its own, a live session without matching
rows (`[]`), a missing session (403) and unreadable rows (500). If it finds
matching rows, for example from a concurrent upload, the service reads again
and answers 500 after three attempts.

### Upload batches

Both writers look up a live session before locking the account. For every
nonempty upload the first query after BEGIN checks that the session still
belongs to the locked account, verifies the settings and checks all internal
IDs. PostgreSQL receives one binary UUID or a bound UUID array. Empty batches
repeat the session lookup under the lock and skip BEGIN. The strict writer
still applies local settings and resets the lease. The optional scoped
writer checks the dedicated role defaults.

With Fang v0.3.0 the audited writer uses `settle_transaction_with_read`.
It sends BEGIN and the registered check together. The default strict
writer sends them separately because its first SELECT changes local
settings. Both receive one owned result row and validate its columns,
command, settings, session and collision flag before inserting. The earlier
borrowed adapter remains available to callers that retain their lease.
Skipped inserts require a second collision probe. Every accepted
nonempty batch waits for COMMIT, including a batch of duplicates. There is
no automatic replay after a lost commit reply.

A managed transaction has five seconds from BEGIN through COMMIT.
Rollback and pool cleanup have separate driver budgets. A reset always
uses a strict transaction, even if uploads use the scoped writer.
Cancellation is cooperative and cannot interrupt a COMMIT already sent.

In diagnostic mode `begin_read` covers the combined exchange. The strict
path records `begin` separately. For duplicates, `recheck_ids` covers the
extra collision check before the final cancellation decision. The managed
`commit_release` and
`reset_release` intervals include driver cleanup. Compare like intervals
only. A shutdown trace reports the executor's aggregate admission counts.
The published trials below used the previous revision.

The [batch launcher](../fixtures/upstream-client-reference/batches.py)
uses the disposable setup described below with `--compare --batches`,
`bazel-bin/original` at 0.0.2, and the candidate in `bazel-bin/fang_atuin`.
It truncates the dedicated fixture between targets. Only use a fresh
loopback database. One account per stream receives 100 encrypted records.
Before timing a write workload, each stream resubmits a prefix of those
records at the measured batch size. The timed requests use fresh series.
Trace-enabled serial diagnostics run separately after all 75 trials.

### Release build

`//:fang_atuin` sets `o3 = True`. The [Rattle reference](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md)
calls a binary without it a development build. Earlier runs on this page
measured development builds of the candidate against the release build of
the original server. Do not compare their absolute values with later runs.
The proofs, axioms and `fallback = False` are the same for both.

### Fang 3ff181b7 repeat

Use [3ff181b7](https://github.com/hvckfy/Rattle-Fang/commit/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc)
for the core and all Fang packages. It contains two changes after 64b34403,
and both affect this service:

- [#664](https://github.com/hvckfy/Rattle-Fang/pull/664) returns the memory of
  a password hash to the system. Before, each thread that had hashed a
  password kept its 19 MiB work area.
- [#665](https://github.com/hvckfy/Rattle-Fang/pull/665) reads the clock only
  where a read can wait and lets OpenSSL read ahead. Before, a page of 100
  records cost about 400 clock system calls in the PostgreSQL driver.

The page encoder now also scans each text field once instead of twice.

The [comparison with Atuin 18.29.0](../benchmarks/atuin-18.29.0-separate-machine/README.md)
measures this revision on a separate machine. The
[hosted release repeat](../benchmarks/stage3-52423002735/README.md)
of revision `8175d6b8` completed separately. The hosted result does not measure subsequent changes.

### Refused requests keep their session

A refusal, such as an unknown token or name, used to drop the leased
PostgreSQL session. The next request then paid for a new TLS connection and
a SCRAM login, and a client without an account could cause that every time.
The service now returns the session after a refusal too, and rolls back an
open transaction first.

The driver closes a session after a transport, protocol, prepared read or
commit failure, and the pool takes back only an idle one. A failed session
therefore still fails one request and is never reused. After an internal
error in a sync request the service drops the session even when it is idle,
because the scoped writer can refuse its settings. Operations on the strict
path reset the session before its reuse, as before.

On a separate Linux x86_64 machine, one client sent 400 requests with an
unknown token over one connection, three times for each server. Every
request got the same 403. Medians of the three repetitions, not a hosted
result:

| Server | New PostgreSQL sessions | P50 ms | Service CPU µs/request | PostgreSQL CPU µs/request |
|---|---:|---:|---:|---:|
| 3c6649d | 399 | 6.83 | 1850 | 6858 |
| This change | 0 | 0.29 | 125 | 51 |

The [client fixture](../fixtures/upstream-client-reference/integration.py)
compares the PostgreSQL sessions before and after refusals with both
writers, and terminates sessions to show that none of them is reused. It
also removes and restores the role settings of the scoped writer.

## Shared package comparison

The [dedicated Debian results and raw samples](../benchmarks/stage3-shared/README.md) apply to 0.0.2. The [hosted v0.3.0 comparison](../benchmarks/stage3-74/README.md) used the same 0.0.2 and `5246797` binaries on two runners. In separate traced requests the new upload path removed one PostgreSQL exchange in each mode. Strict still resets the connection after a write. Scoped avoids this reset with a dedicated role.

The current service uses `JobContext::queue_time()` for the queue trace. It measures from submission, including admission lock contention, until the executor takes the job. The next interval starts after the queue trace is written. Earlier traces timed the caller and handler directly, so their stage boundaries differ. Keep tracing off for throughput comparisons.

The dedicated [repeat launcher](../fixtures/upstream-client-reference/repeat.py)
uses the same disposable database and the unchanged Atuin 18.29.0 client as
the integration fixture. It runs only with explicit `--compare --matrix`
arguments. It requires the exact original and dependency-only executables
in `bazel-bin/original` and `bazel-bin/pinned`, alongside `bazel-bin/fang_atuin`.
Prepare a fresh loopback fixture as in the
[disposable setup](../.github/workflows/ci.yml) and remove that exact container
and private state after use. The launcher truncates its dedicated tables.
Never attach it to an existing database.

Each of six blocks uses a different permutation of the three application
builds. Alternate the strict and scoped writer order and place upstream
first or last in alternating blocks. For each workload this gives six
matched observations per target. Each trial starts a fresh process, checks
every HTTP response and verifies the stored row counts after timing.
Use vCPU 0–1 for the server, 2–6 for PostgreSQL and 7 for the generator.
The generator measures its own process CPU. PostgreSQL CPU comes from the
dedicated container's cgroup v2 usage counter. Application RSS samples
are taken about every five milliseconds and may miss short peaks.

Only the subsequent serial diagnostic processes enable stage traces.
Each writer gets eight warmups and 32 observations per operation. The
counters describe driver exchanges, prepared query hits, TLS reads and
session resets. A TLS read can consume buffered bytes. It does not imply
a kernel read or a network round trip.
