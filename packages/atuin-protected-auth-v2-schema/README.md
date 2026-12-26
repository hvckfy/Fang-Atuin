# Protected-v2 fresh database catalogue (proposed CI fixture)

This is the next standalone scope for Fang-Atuin stage 3. It specifies an
**empty disposable PostgreSQL 17.6 fixture**, its exact permissions, and a
read-only catalogue witness. It is not a production schema installer,
migration, route implementation, authorization decision, or benchmark.
The protected startup refusal remains unchanged. This source has not run
in CI and therefore establishes neither SQL validity nor native readiness.

## Immutable reference scope

- Fang-Atuin main `fcae354321145895bc04365c560f4cd0584b6424`:
  approved stock reference, SQLx migration ledger, stock-compatible record
  operations, startup refusal and merged #49 pure sequencing source. Actual stock server/client v18.29.0:
  `d57805f70157da858c3d7fb6644315cc7720f1dc` (22 exact SQLx up migrations).
- Fang `1d9f740dca1430ea5ce5086a0c7fe2598274ce6e`:
  optional A2 lookup/self-revoke and typed digest/metadata/lease contracts.
  The actual A2 catalogue names, roles and ACL are **not** accepted for
  A3; no historical A2 receipt, active profile, or connection authorizes
  an A3 operation. LegacyCliV1 is Fang's explicit profile number 2.
- Fang-Atuin #49 checked sequencing model: fresh issuance and
  password-change/revocation, exact merged head
  `422327cd7169d0b17262ea286bac5542fd82a92f`. Its pure state-machine
  observations are forgeable values, not authority. The native owner
  still requires actual database/lease/transaction integration and
  independent evidence. Post-merge runs are separate evidence and not
  reused as A3 readiness. No native dependency change is introduced here.

The stock service's original synthetic raw same-session-token profile
remains solely a disposable CI parity oracle. Production's approved
protected profile issues a fresh independent token on each login,
retains only its typed keyed digest in durable storage, keeps older
sessions until bounded expiry or explicit revocation, and atomically
revokes all sessions when the password changes. Stock clients then
log in again. The only intended interoperability difference is that
explicit security policy; no stock body, wire encoding, user ID,
record ordering, upload or pagination behavior changes here.

## Three data relationships, no duplicate authority

- `fang_session_store_a3.store_meta` has exactly one fixed tenant and
  installation, current key/profile/configuration generation, explicitly
  configured bounded lifetime and total/account retention caps, and
  retained count. Positive signed PostgreSQL IDs and lifetimes; no
  invented deployment defaults. The fixture uses synthetic values only.
- `account_scope` is the single authoritative positive account ID,
  credential epoch, verifier revision and non-regressing time floor.
  The retained account count is distinct from currently usable sessions.
- `session_digest` is keyed by profile/key/32-byte digest. It references
  the stable account/tenant, not that account's current epoch or current
  key, so expired and revoked older records remain charged and
  distinguishable after a successful password change or key rotation.
  Per-row lifetime uses widened numeric subtraction to avoid signed
  overflow. A later *typed bounded cleanup* owner must remove rows and
  refund both charges together; no cleanup role or grant exists here.
- `fang_atuin_protected_auth_v2.user_binding` ties the one positive
  stock `public.users.id` to that exact equal account ID, unique in
  each direction, with restrictive foreign keys. No password, epoch or
  revision mirror. `schema_version` binds the exact A3 store singleton
  and app version to source/stock-ledger digest markers. FK checks
  preserve all existing stock columns, keys and ledger bytes.

The DDL permits a temporarily unbound account and permits cross-row
charge drift if an arbitrary owner bypasses the intended application
transaction. It is not a database-wide authorization theorem. Atomic
registration (stock user, account and binding), actual same-account
lock/typed statement counts, bounded capacity checks and exact row
identities will establish creation/integrity at the real native boundary.
A3 cannot be grafted onto A2 or v1. A separate future migration/upgrade
design would require explicit approval; this proposal contains none.

## Guarded fixture sequence

Use a fresh isolated database named `fang_atuin_v2_ci`, nine separate
SCRAM-authenticated roles, verified TLS with pinned CA and actual
loopback identity, and pinned PG17.6. Role names in the fixture are
reserved for this disposable run. A trusted CI-only administrator
provisions NOINHERIT, NOSUPERUSER, NOCREATEROLE, NOCREATEDB,
NOREPLICATION, NOBYPASSRLS, no role/database settings or memberships,
and one owner of the empty database and original stock tables.
No role creation, password, credential file or production database
URL appears here.

1. Independently seed the exact original SQLx up-migrations/ledger,
   then require the exact 22 version/success/SHA-384 tuples and empty
   stock data. The separate pinned SQLx reference oracle must produce
   the same normalized stock catalogue. No SQLx invocation on the
   production protected startup path.
2. On the *same owner TLS lease/transaction*, include
   `fixtures/fresh-guard.sql`: read-committed, bounded statement/lock
   limits, exact identity and role census, acquire the exclusive
   maintenance transaction advisory lock, then AccessExclusiveLock
   on all six original stock tables. Reject earlier advisory locks,
   existing protection schemas, nonempty stock tables, or wrong
   roles. Inspect full ledger and normalized `stock-face.sql` under
   these actual locks, not a prior unlocked observation.
3. Include `schema.sql`, `grants.sql`, and `empty-markers.sql` under
   that owner transaction. Every file independently requires the
   reserved identity and actual exclusive maintenance/table locks.
   The owner supplies a quoted lowercase SHA-256 marker after
   checking the ordered source files. Require actual `INSERT 0 1`
   for each marker, independently validate complete `catalogue.sql`,
   `marker-read.sql`, stock-face and ledger, and `verify-empty.sql`.
   No internal BEGIN/COMMIT and no general migration API.
4. Commit only after every exact witness succeeds and all ordinary
   statement results are acknowledged. On any failure roll back and
   close the actual owned lease. Unknown acknowledgement/commit does
   not authorize replay. The CI fixture owns and independently
   confirms disposal of the exact newly created container/database.

Marker SHA-256 is over the concatenation of the exact UTF-8 repository
relative path, one NUL byte, raw file bytes, and one NUL byte for each of
the following files in this precise order (no newline/JSON normalization):

```
packages/atuin-protected-auth-v2-schema/fixtures/fresh-guard.sql
packages/atuin-protected-auth-v2-schema/fixtures/schema.sql
packages/atuin-protected-auth-v2-schema/fixtures/grants.sql
packages/atuin-protected-auth-v2-schema/fixtures/empty-markers.sql
packages/atuin-protected-auth-v2-schema/fixtures/catalogue-expected.json
packages/atuin-protected-auth-v2-schema/fixtures/catalogue.sql
packages/atuin-protected-auth-v2-schema/fixtures/stock-face.sql
packages/atuin-protected-auth-v2-schema/fixtures/marker-read.sql
packages/atuin-protected-auth-v2-schema/fixtures/verify-empty.sql
```

The marker script only contains a parameter placeholder; the supplied
digest is never substituted into the hashed source bytes. This first
sealed SQL profile pins the computed marker explicitly to
`4d4ad578453588c0e55efb2cfdfd35db1e29620c45198d682dc0976a9202690e`
before database provisioning; changing fixture sources requires a new
reviewed profile/source pin. The separate
stock ledger SHA-256 is over the original exact
`packages/atuin-postgres-schema/fixtures/upstream-ledger.json` bytes:
`c5817097c29de923873574322234ece98bc1d0d1fdb3431751d43027943aab97`.
Actual hosted pin materialization must independently verify both.

## Role boundary and exact stock face

The owner alone can install fixture tables and synthetic rows. Eight
runtime faces use separate authenticated credentials and limited fixed
roles, no membership/switching, owner credential in the service, TEMP,
CREATE, sequence privilege, or global role/default-grant changes.

| Role suffix | Maximum granted action |
| --- | --- |
| credential | Read scoped binding/epoch and original username/password verifier, no locks/writes |
| preview | Revalidate typed session/account; advance time floor only |
| issue | Lock global then account, read/verifier compare, insert exactly one digest, advance floor and two charges |
| record_read | Revalidate same lease/account/bearer, advance floor and select original paginated store rows |
| record_write | Revalidate same lease/account/bearer, advance floor, inspect internal record ID/collision key and insert original rows |
| record_reset | Revalidate same lease/account/bearer, advance floor, delete original account's store rows |
| password_change | Read/recheck current verifier, advance floor, write original password verifier, advance epoch and verifier revision, mark retained digests revoked |
| self_revoke | Revalidate same lease/account/bearer, advance floor, mark one exact digest revoked |

Every role receives only the exact explicit columns in `grants.sql`;
no service access to `public.sessions`, original legacy history,
`public.records`, migration ledger, sequence, physical digest/account
DELETE, registration or account deletion. The selected stock record
table is actually `public.store`, not `public.records`. The latter
remains untouched in the original stock schema. Exact write privilege
supports the existing fixed INSERT/collision semantics
`ON CONFLICT(user_id,host,tag,idx) DO NOTHING`; SELECT grants include
conflict inference and internal UUID collision detection. Record reset
is the only table-level DELETE grant. Exact ACL census covers database, schema, table, column and sequence
permissions, not every PostgreSQL built-in/type ACL. No arbitrary SQL
service or RLS claim: trusted native code must expose only fixed parameterized commands.
A compromised runtime database role is not protected against the actions
its explicit SQL grants admit.

PostgreSQL requires UPDATE privilege on at least one column for
SELECT FOR any row lock. Do not expand stock users/binding UPDATE grants
just to lock their rows. The account scope lock is authoritative for
all compliant writers; fixed stock reads occur after it. Issue takes
global store row first, then account; other account operations never
take that global charge row after account. Password change alone
updates the stock verifier and its row while the same account lock
is held. No transaction or potentially blocking work is inside the
password KDF; verifier snapshot before KDF is checked again after it
by the actual owner.

The catalog profile checks the current actual secure role/transaction
and exact local schema relations, columns, layout/index/constraints,
parent and child RI triggers, grants and namespaces, and stock anchors.
It is not a complete stock shape proof by itself: normalized
`stock-face.sql` plus exact independent stock ledger and structural
baseline are mandatory. Each of the five exact FKs must have exactly one
of each of the four
expected RI roles, not just 20 matches in aggregate. The exact supporting
index, internal trigger name/actual OID, empty argument bytes and no
transition tables are independently pinned to PostgreSQL 17.6 source.
The only stock structural addition is the two
expected restrictive parent RI triggers for `user_binding_stock` on
`public.users`; compare them precisely, never drop all trigger rows.
The ACL is separately compared using the actual catalog. Nothing here
provides a historical authority observation for another lease.

## Disposable hosted catalogue gate

The dedicated GitHub-hosted workflow
`.github/workflows/protected-auth-v2-schema.yml` and immutable-source
`ci/check-pg.py` fixture implement the SQL-only acceptance lane, without
building a Fang program or enabling protected startup. They first
authenticate the exact existing upstream source alignment and ledger,
then run the pinned official stock server executable twice against two
new independent disposable PG17.6 databases. This is actual original
SQLx migration execution in both separate databases, not proof of
native migration parity. Stop both stock servers before the A3 owner
transaction. Inspect exact catalogue / normalized stock face and source
ledger only; no stock application request except loopback health.

The actual SQL lane uses private per-role SCRAM credentials, verified
TLS, loopback-only published container port, separate exact HBA role
rosters for the A3 and stock-oracle databases, and a socket-only
bootstrap administrator. Actual 46 denied transport/database/role
connections supply the correct synthetic credentials and require the
explicit pinned PostgreSQL HBA reject (not merely a wrong password).
The exact PG17.6 psql client and the same owner transaction/lease across fresh guard,
stock comparison, install, exact markers and commit. Hosted controls
are real guarded PostgreSQL statements: seven fresh/ledger/lock
refusals; catalogue DDL/ACL/default ACL/role drift with exact restore;
seven source-selected read-only RI role/predicate projections; 37
named CHECK, seven unique/primary key, five FK and ten parent
RESTRICT consequences with actual SQLSTATE/constraint identities;
retained old digest after epoch/key advance; each distinct service
role performs permitted actual synthetic row operations and forbidden
privilege controls under rollback. Only the exact synthetic rows are
removed before restored empty witness. The few logically redundant
CHECK or unique controls temporarily remove the competing constraint
under an owner savepoint, require the named target's actual refusal,
and restore and revalidate the pristine catalogue. No direct
`pg_catalog` writes, fake internal trigger or real user data.

All fixture command children use a fixed minimal environment with
private HOME and Docker configuration, the exact local Unix Docker
socket (never ambient remote context or credentials), fixed locale/TZ
and no action tokens. Stock server uses its own private home/config.
Only fixed scope receipts/counts/digests are retained after successful
exact container/private-state cleanup. The implementation is a source
candidate until its actual hosted gate and independent evidence
review pass. It does not activate a native adapter, any protected
route, or a benchmark; the separate native authority/proof gates
remain required.

## Same-lease next integration

A later native A3 adapter must use the exact current secure Pool/Config
and actual owned transaction lease, shared maintenance lock, exact
current role/catalogue/marker, then exact signed typed digest and
account lock. Revalidate current bearer, installation/tenant/ID,
profile/key, epoch/stamp, floor and expiry on that same lease. Every
record read/write/reset uses the **same transaction and account lock**
after auth; no caller-constructed Scope, lookup-then-open another lease,
old nested record transaction or reusable historical observer.
Password change/revoke-all retain charges and do not write/refund the
global charge row in that transaction (other accounts may legitimately
change it concurrently). All native results, DML counts, late floor and
commit/retirement are acknowledged before externally delivering a
success. Admission, abort, timeout, rollback/unknown commit and
unusable lease are independently covered before route activation.
The shared maintenance lock and exact catalog witness are not a
substitute for account lock/same-transaction authority.

Next gates: [acceptance plan](ci/ACCEPTANCE.md). Any live protected
startup activation requires the separately verified native authority,
registration, issuance/revoke-all, credential update/delete policy,
actual nonblocking HTTP completion and full stock compatibility
fixtures, not this SQL-only catalogue. No performance claim.
