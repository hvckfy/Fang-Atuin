# PostgreSQL upload profiles

The writer setting changes how Fang-Atuin returns a PostgreSQL connection
to its pool after a record upload. It does not change the sync API.
Neither profile skips authentication or considers a write successful
before the database acknowledges its commit.

## What stock Atuin does

Atuin v18.29.0 configures a [SQLx PostgreSQL pool with 100 connections](https://github.com/atuinsh/atuin/blob/v18.29.0/crates/atuin-server/src/db/postgres/mod.rs#L25-L27),
without registering a release hook. Its [record upload](https://github.com/atuinsh/atuin/blob/v18.29.0/crates/atuin-server/src/db/mod.rs#L409-L434)
begins a transaction, inserts the records, and commits. The application
does not request a full session reset after each successful upload.
This does not make stock Atuin identical to either Fang-Atuin profile.

## What the two Fang-Atuin profiles guarantee today

- **Default:** record uploads apply transaction-local settings, validate the
  session in the transaction, and reset the database connection before
  reuse. The role does not need the specific login defaults required by
  the optimized writer. This is not a guarantee of compatibility with
  arbitrary existing schemas, roles or triggers.
- **Optimized, explicitly enabled:** record uploads can reuse prepared read
  statements across committed transactions. BEGIN and the first registered
  read can share one exchange. Acknowledged, eligible uploads avoid a full
  connection reset. The cache holds statements, not authorization answers.
  This mode requires a dedicated role, fixed login settings and the
  [documented audited schema and maintenance procedure](STAGE3.md#optional-scoped-upload-experiment).
  The startup check covers selected properties, not the database's complete
  history or future changes. It is not a certificate for arbitrary databases.

Both profiles retain session revalidation, transaction checks and driver
error handling. An uncertain commit is not replayed; a connection whose
state cannot be trusted is retired. Store resets and credential changes
have their own cleanup requirements, even when optimized uploads are
enabled. See the [outcome table](PROTOCOL.md#shared-package-integration).

## What the measurements establish

On the traced one-record upload the default path made six database
exchanges including one reset; the optimized path made four with no
reset. In the timed trials, median application / PostgreSQL CPU in
microseconds per operation was **271.0 / 639.4** for the default,
**214.8 / 351.8** for the optimized profile and **317.4 / 355.1** for
stock Atuin. Less application CPU alone does not mean a faster service.
The study compared complete implementations; it did not vary just the
reset or attribute a latency percentage to it.
[Revisions, raw measurements, P99 and throughput](../benchmarks/stage3-74/README.md).

## When can the optimized writer become standard?

The [current entry point](../cmd/main.rt) selects the conservative path
when the setting is absent. Simply reversing that condition would break
an existing supported configuration:
the [integration test](../fixtures/upstream-client-reference/integration.py)
checks that an ordinary role works without this setting but is refused
when optimized uploads are forced. Do not select the fast path merely
because the startup query passes.

For [#101](https://github.com/hvckfy/Fang-Atuin/issues/101), qualify a normal
installation separately from existing installations:

1. Define which deployment owns and maintains the audited schema and role.
   A fresh managed installation can explicitly provision that supported
   profile. Preserve ordinary installation behavior and fail-closed handling
   for an explicitly requested profile that no longer meets its contract.
2. On the exact candidate, exercise both fresh and existing installations
   using disposable PostgreSQL and the unchanged Atuin client. Verify
   account separation on reused connections, duplicate uploads, revocation,
   role drift, cancellation, recovery and lost-commit handling. Keep
   existing proof and fixtures intact. Do not apply this to user data.
3. Run a matched application benchmark using the actual shipped startup
   path. Keep application and database CPU separate; compare end-to-end
   throughput, P99, and memory with both the stock server and the prior
   deployment baseline. Report configuration and raw results, including
   inconclusive or slower cells.

Until this is demonstrated, the optimized results are opt-in results,
not a new default or a claim of full application parity.

## A safe ordinary-deployment performance step

The pinned Fang driver exposes
[`settle_transaction_with_read`](https://github.com/hvckfy/Rattle-Fang/blob/eb3c017963684453df0273cc1ec884357ebb72ba/packages/fang-postgres/src/transaction.rt#L395-L409)
only in the audited scoped mode. The service's ordinary record writer
already uses the same managed insertion and result checks, but makes its
transaction start and first read separate driver operations. The
[`release_once` policy](https://github.com/hvckfy/Rattle-Fang/blob/eb3c017963684453df0273cc1ec884357ebb72ba/packages/fang-postgres/src/pool.rt#L414-L430)
requires a complete reset for an ordinary write.

[Fang #850](https://github.com/hvckfy/Rattle-Fang/issues/850) tracks a
separate driver improvement: evaluate one bounded combined start and
first read **while retaining full connection cleanup**. The audited mode
is not a substitute. Retain the same application checks, command
acknowledgements, isolation, limits, failure handling and normal role
configuration. Prove/check that the combined operation preserves the
existing transaction and cleanup contract, then measure it versus the
ordinary separate-command baseline. This could eliminate one exchange
but does not by itself establish the audited profile's guarantees for a
generic database, remove the full reset, or promise the optimized
writer's original performance.

