# Proposed hosted acceptance: empty protected-v2/A3 catalogue

Source-only candidate for the dedicated hosted SQL fixture. Sections 1–3
now have actual hosted orchestration in `check-pg.py`; exact CI evidence
remains pending. Section 4 and the native proof/consumer/metadata gates
remain explicit future work. Do not count this source as an implemented
native adapter, verified SQL, actual secure authorization, or production-ready
migration. No local builds, tests, database or benchmark execution.

## 1. Independent original source and clean database

- Exact Git head/base/tree, pinned Rattle compiler/proof/std closure,
  toolchain, upstream stock commit, 22 original whole-file migration
  SHA-384 values and independent SQLx ledger/oracle. Verify exact
  SQLx checkout bytes; reject wrong source, missing/extra migration,
  bad ledger flag/digest or unexpected original data. Compare actual
  shape of independently SQLx-seeded stock database with this native
  fixture before any local A3 DDL; do not make current repository
  SQLx output a self-fulfilling expectation.
- PG17.6 only; dedicated ephemeral TLS SCRAM host, isolated network,
  literal host port and CA pin, no real data, real owner and all
  eight service roles. Confirm actual HBA hostssl SCRAM method,
  verifier prefix as boolean only, TLS version and role/DB identity
  on every owned connection. Require exact active HBA row/file/order,
  separate A3 owner+8 and stock-oracle owner rosters, TLS/SCRAM only at
  in-container loopback/observed host gateway, and 46 actual explicit
  HBA TCP/cross-DB/non-TLS/local-socket rejection controls using the
  correct synthetic role credentials. Bootstrap is local socket only. No owner credentials in a service
  process; credentials in protected fixture files, scrub all
  stderr/stdout on rejection; no raw passwords, PHC values, digests,
  actual token/body/record bytes, URLs, paths or private keys in
  artifacts.
- Each owner statement actual acknowledged status; capture owned
  lease identity and transaction state before/after. Fail closed on
  missing/extra/ambiguous row or statement result, unknown commit,
  lost owner or lease, and exact cleanup absence. No arbitrary
  replay, no unauthenticated bypass, no acceptance by successful
  checkout or SQL tool exit alone.

## 2. Complete empty catalogue contract

Independently verify expected inventory from fixture source and
manifest against actual PG catalogue; no name-only or prefix-only
comparison. Expected new 5 tables/34 columns, 8 indexes, 49 constraints
(7 PK/unique, 37 CHECK, 5 FKs), 20 exact RI triggers, exact stock 26
relation identities. Require exactly one match per FK × function/type/
referencing-side (5 × 4), 20 distinct trigger OIDs, each actual supporting
index equal to the exact FK's index, canonical implicit trigger name with
its actual OID, empty argument bytes and NULL transition names; local
composite/array types, retained stock
`event_type` enum. Extra schema object, user-defined type/function,
operator, policy, trigger, default ACL, role/membership/setting,
forbidden privileged role, noncanonical index/constraint, missing
or unexpected column grant, or wrong stock anchor refuses. Compare
exact owner/grantor/grantee/privilege/grant-option rows including
implicit `pg_database_owner` schema owner semantics and owner
defaults. Exactly eight database CONNECT, 24 USAGE, 312 column ACLs,
and the one nonowner record_reset DELETE; no TEMP/CREATE/sequence.
All stock data tables initially empty; exact markers and source
digest. Recheck full normalized independent stock structure after
DDL, permitting only the two exact expected new parent RI triggers,
plus explicit ACL changes. No change to stock columns, indices,
constraints, sequence bindings, defaults, types or ledger bytes.

The 10 catalogue boolean fields are `role_context_ok`, `relations_ok`,
`plain_storage_ok`, `columns_ok`, `indexes_ok`, `constraints_ok`, `triggers_ok`,
`acl_ok`, `namespace_ok`, `stock_route_anchor_ok`. On actual graph-bound
native driver, require one row, all ten exact field names and Bool
PG OID in documented order, all true, and actual SELECT 1/transaction
state, not a caller-built Boolean or generic expression.
`marker-read.sql` requires exactly one row (query limit 2), exact
14 field names/types and signed boundaries, fixed app/version/store
singleton/identity, exact 32-byte source and stock-ledger digest,
active profile/key/generation and explicit configured caps/lifetime.
Marker proof binds actual current owner/lease and current config;
a valid historical row conveys no authority.

Actual source-linked scalar contracts/native tests for exact metadata,
row count, column/Bool inventory, catalogue predicate conjunction,
marker/digest/signed width, source/config identity, and acknowledged
lease/transaction retirement. The future native adapter must hide
admitted observations from constructing/retaining/replaying actual
authority. Dual ordinary and test-owner proof refusals for every
one-factor policy defect, equivalent/restored positives, exact
source/graph/stdlib/compiler/verdict/artifact/test roster, independent
consumer; explicit no fallback, zero axioms. Actual hosted builds
under both reviewed isolated and system OpenSSL modes. No simulated
PG result is a substitute for the real SQL fixture.

## 3. Actual drift/SQL controls

Use independent fresh disposable state or acknowledged rollback for
each case; never alter a production database. Establish exact current
positive and restored baseline before acceptance. Required defects:

- Wrong server/database owner/role/connection/SSL, role member,
  role config, default ACL, nonempty stock, old A1/A2/v1/A3 schema,
  mismatched/missing ledger entry; advisory-lock contention and any
  absent required stock lock. Independently observe actual preceding
  lock/owner/PID and actual maintenance exclusion in PostgreSQL.
- Missing/extra or wrong local column/type/NULL, forged version,
  extra or missing table/index/constraint/trigger/FK or policy,
  wrong FK action/reference/validation state, different index key
  or order, extra stock column/trigger/function; exact stock parent
  trigger changes and other stock-face differences refuse.
- Source-bound isolated read-only control on the current actual
  `matched_trigger` result: preserve 20 total and 20 distinct actual
  trigger OIDs, but replace one selected exact FK's restrict-update
  role label with its check-insert label (use the removed row's actual
  OID; duplicate only its logical role). The per-FK/function/type/side
  census alone must mark `triggers_ok` false while all unrelated fields
  stay true. Separate missing/duplicate role, wrong supporting index,
  canonical implicit-name and nonempty-argument/transition controls
  use exact bounded source-selected query projections and include
  pristine/restored positives. Never update `pg_catalog` or plant a
  fake internal PostgreSQL trigger; real drop/restore FK and forbidden
  trigger or role drift controls remain separate actual DDL tests.
- Missing grant, excess column grant, table-level write/DELETE,
  raw session/stock legacy/history/ledger/sequence grant, unexpected
  CREATE/TEMP/membership/default grant, owner/grantor substitution;
  actual role behavior, not only ACL metadata. Prove eight runtime
  roles cannot assume owner or each other's roles.
- Each 37 CHECK, 5 restrictive FK and 7 PK/unique consequences with
  independently verified concrete valid/invalid synthetic rows.
  Positive account/binding exact same signed stock ID; wrong
  tenant, missing/nonpositive stock user, mismatched account ID,
  duplicate account or stock binding, duplicate digest, zero
  epoch/revision/key/expiry/lifetime, non32-byte digest, wrong
  profile, signed edge, widened expiry subtraction and
  restrictive parent update/delete. Verify old-revoked row (and
  old key) remains after increasing current epoch/config; no
  accidental cascade/refund. No cross-row cap/charge guarantee
  from CHECK alone; native transaction tests must establish it.
- Exact positive role operations and intended necessary columns
  using fixed parameterized SQL in rollback fixture. Require
  actual permission refusals for credential/session misuse,
  nonpassword verifier writes, nonissue charge/digest inserts,
  nonrevoke digest update, raw legacy stock sessions, private
  role changes, physical cleanup, unsupported routes and
  unauthorized stock writes. Do not use blanket table ownership
  to claim service-role permission behavior.

## 4. Future native authorization and stock behavior, not here

Under the same **actual** secure lease and acknowledged transaction,
revalidate current digest/account/credential epoch/revision/installation
and old verifier. Use fixed signed typed parameters/metadata, source
guard, configured capacity and time floor. Lock order maintenance
shared then (for issuance only) global charge row then account, never
inverse. Other operations take the same account's lock and don't write
global count. Test a real two-client interleaving with barriers:
read/write/reset versus password change, concurrent login and revoke,
two fresh logins, exactly-once counts/commit/delivery, wrong owner/
nonce/epoch/PID/route, interrupted/cancel/deadline and partial delivery,
uncertain commit, wrong capability and stale time floor. Native actor
must never infer lease ownership from a fake receipt, and may discard
only its concrete owned lease. Fail closed on lock timeout/lost or
unusable lease, no reuse of prior preview. Per-account retained count
must equal selected digest cardinality and configured cap where
required; global charge check and atomic increments/refunds need real
global owner protocol. During password change no global charge write
or refund; unrelated accounts can advance global count legitimately.

Do not reuse old `atuin-postgres-records` transaction entrypoint
inside a second transaction; it must gain an exact owned path using
the same authenticated lease and account lock. Keep current stock
record ID, collision, cap 100/1 MiB, pagination, tenant, encrypted
data, and reset semantics. Verify actual post-auth read/write/reset
on one lease with independent native/auth/PG controls. No permissions
for registration, account deletion, actual cleanup or production
startup here; each requires separate scoped design and CI. The
existing approved native stock reference (201 rows, 100/100/1
pages, original A/B clients, tenant C, upload/repeat/replay and
protected startup refusal) remains unchanged. Once actual protected
routes exist, repeat against native server with approved protected
session differences; execute any stage benchmark only after the
stock compatibility milestone, not every CI. No historical A2 or
pure #49 observation serves as A3 authority.
