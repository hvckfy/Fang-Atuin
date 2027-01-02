# Disposable stock session compatibility witness

This is a **hosted CI-only**, separate Bazel module and a private manual binary. It is not a library, root application target, public route, production configuration option, or support for real stored credentials. No normal Fang-Atuin server links this module. The owner approved this narrow synthetic fixture, not default recoverable raw-token storage, importing real Atuin sessions, or deploying a recoverable-token service. The typed coordinator candidate below requires fresh exact hosted proof/native/real-PostgreSQL evidence before it is ready; historical fixture success does not establish this new source.

The pinned source reference is upstream Atuin v18.29.0, commit `d57805f70157da858c3d7fb6644315cc7720f1dc`:
[registration/login](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/user.rs),
[password model](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/models.rs),
[PostgreSQL migrations](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/postgres/migrations).
Upstream is MIT-licensed. This new fixture uses its documented wire/storage behavior and runs the existing pinned original migration files without incorporating their source into production application code.

The stock login path returns the existing *same* opaque session token after password verification. A one-way token digest cannot reconstruct it. Storing a raw token makes a stolen database an immediate bearer-token source, so this witness confines that behavior to a newly created disposable database populated only with synthetic credentials. Normal production token policy remains protected and separate. No silent schema change, migration, production credentials, protected-token bypass, or assertion that raw storage is safe.

## Exact isolated witness and boundaries

* Fixed 127.0.0.1:15437 TLS/SCRAM, exact PostgreSQL 17.6 container, hostname and CA, database `fang_auth_fixture_ci`, nonprivileged NOINHERIT service role, separate NOLOGIN owner. Explicit CI marker and private per-run 64-byte service secret/marker, with actual DB identity/role/owner/catalog TLS/marker and Idle admission on every connection. Missing marker, wrong database guard, wrong CA, and elevated role must be rejected before writes. This is a disposable fixture boundary, not a general production security or hostile-runner sandbox guarantee.
* Existing exact original 22-migration source/ledger witness. The new synthetic guard schema is fixture-only. Service grants permit only the required new user/session read/insert and sequence use. PostgreSQL statement/parameter error logging is disabled and server log severity is restricted to PANIC with terse verbosity for this witness. SQL is fixed with bound values, catalog comparisons qualified; no arbitrary SQL input.
* The existing optional fixed Argon2id v19 profile (19,456 KiB, t=2, p=1) runs on one real bounded `PasswordWorkers` owner, with charge-before-decode via the existing auth codec, consuming `PasswordWait` from merged Fang #524, and one scoped CI-only waiter at a time. The fixture coordinator parks until its exact completion/deadline, uses the paired cancellation at timeout, never polls KDF or carries a database session across it, and independently refuses expired completion. A bounded pre-submission `Busy` retry is fixture-only bootstrap accommodation, not production overload policy; there is no repeat after a submitted KDF and no active database owner in that retry. Cancellation does not interrupt or prematurely refund running KDF work. `LegacyCliToken` uses 24 CSPRNG bytes, canonical 32 URL-safe characters. No custom KDF, crypto, entropy, FFI or new external dependency. The fixture uses the local [authentication codec](../../packages/atuin-auth-codec) and the pinned packages listed below.
* In the isolated 3.5.10 arm, the actual consuming codec `Flow` governs registration shape/closed-policy/name precedence, bounded hash/entropy, exact returned user ID, counted one-row session insert and strict acknowledged COMMIT before any outward grant. Wrong-password/absent-user reasons and statuses, exact duplicate-account versus duplicate-session SQLSTATE stage/rollback, fresh distinct verifier and same-token repeated login are checked. Login reads user first and session second using a coherent read-only transaction, drops the direct owner before KDF, and then rereads the exact fresh user and session row IDs, verifier and token in one joined statement. Ambiguous/malformed rows fail closed instead of reproducing nondeterministic upstream selection. The fixture also exercises actual Token header admission, absent/wrong/malformed/duplicate token refusals, exact user/session join and the `/me` JSON shape. The success `session` + `auth=cli` envelope is checked only in cleansing in-memory buffers; no raw output or artifact. Final rows remain one user, one session, no history/store. Exact stock error/status/body is asserted for those supported cases. Guard/setup/provider/limit/uncertainty failures are closed local outcomes, not fabricated stock replies. No production concurrent revocation/authorization, HTTP listener, HTTP worker or unchanged-client claim.
* In the system provider arm, expect the existing Ubuntu24.04 OpenSSL provider's Argon2id-unavailable status, fail closed with no writes, and no fallback. Do not infer this applies to all system OpenSSL releases.
* The fixture owns and ordinarily cleanses its synthetic secret buffers and decoded result values. External database/provider/driver/stack/OS copies cannot be globally erased by this code. Never publish generated passwords, PHC values, session tokens, marker values, DB dumps, Docker logs, environment or complete action argv. Only exact scrubbed proof/ledger/graph/provider/binary metadata is retained before synthetic credentials exist. Container and per-run private directory are removed by exact identity.

## Verification

[Issue #74](https://github.com/hvckfy/Fang-Atuin/issues/74) pins the
seven provider packages and the root codec dependency to
[Fang v0.3.0 at `eb3c0179`](https://github.com/hvckfy/Rattle-Fang/commit/eb3c017963684453df0273cc1ec884357ebb72ba).
The [source checker](check-source-faces.py) compares the Git checkout
and the files Bazel selected against the [source manifest](source-pins.json).

| Source | Files | Scope |
| --- | ---: | --- |
| Seven Fang packages | 186 | PostgreSQL 35, secure PostgreSQL 10, TLS 15, OpenSSL backend 40, password 33, crypto 30, API auth 23 |
| Fang root | 116 | 86 sources, 13 specifications, 14 proofs and three build or version files |
| Local authentication codec | 15 | The complete tracked `atuin-auth-codec` package |

The package inventory includes tests and the AES-GCM and SHA-256
subpackages. The fixture still selects only the existing provider targets.
The isolated provider uses a temporary GnuPG directory under `/tmp`.
The exact 19-line transcript may contain one extra line immediately after
the first key import, `gpg: no gpg-agent running in this session`, as in
[run 53210741756](https://github.com/hvckfy/Fang-Atuin/actions/runs/53210741756/job/164778784470).
Both transcript paths must match. The directory must be gone after
verification. Archive and signature receipts must come from the mutation
workspace's configured Bazel repository.

### Hosted acceptance criteria

The [workflow](../../.github/workflows/legacy-auth-ci.yml) requires fresh
evidence for the candidate commit in both provider modes.

* Verify the ten TLS and crypto imports and the single Argon2id import.
  Check the two fixture-specific scalar contracts, compiler settings,
  theorem inputs, ABI and ELF provenance with fallback disabled.
* Bind the 2,671 standard library files, including pinned symlinks and
  their tracked targets. The four compiler hash stages and two logic
  checks cover 42 named roots and 1,759 logical source inputs.
* [Check the publication](check-native-publications.py) against the
  configured build graph. Require identical initial and restored bytes,
  34 distinct graph mutations, seven receipt controls and five ledger
  controls. Each of the seven [theorem mutations](proof-mutations.py)
  must fail at the expected target with the expected diagnostic.
  Equivalent and restored sources must pass.
* Keep the [codec workflow](../../.github/workflows/auth-codec.yml)
  separate so it checks flow semantics, native tests and proofs directly.

### Disposable database and wire cases

The isolated provider exercises twelve failure cases against a disposable
database. They include cancellation with one real KDF ticket, termination
before `COMMIT`, late delivery after an acknowledged commit, stale or
ambiguous login state and two independent identities. A private nonce
allows the fixture administrator to change one synthetic row at a known
point. The service keeps only `SELECT` and `INSERT` privileges. The runner
checks durable rows and empty history and store tables before resetting
the two disposable tables.

Five scripted wire cases each send exactly one `COMMIT`. They cover a valid
reply, missing `ReadyForQuery`, an unexpected command tag, the wrong
transaction state and a truncated reply. These cases simulate delivery
errors. The real database cases cover termination before commit and late
delivery after acknowledgement. Neither establishes that the auth
fixture lost a real PostgreSQL acknowledgement after a durable commit.

The scalar proofs cover the admission and hexadecimal predicates and
the codec's pure state transitions. PostgreSQL, OpenSSL, authentication
and transaction behavior require their own evidence. The worker package
covers cancellation and charge retention separately. This fixture runs
one waiter at a time.

This is not a sign-off for Atuin issue #4, full stage three, password change/delete, TOTP/OAuth, HTTP authorization, real history synchronization, migrated arbitrary tokens or protected production storage. The actual HTTP deferred owner (#508/#531), route-policy/body/status/challenge semantics, protected server profile and two unchanged clients remain separate required work. This standalone synthetic fixture is not the first real stock client connection or a comparative benchmark.
