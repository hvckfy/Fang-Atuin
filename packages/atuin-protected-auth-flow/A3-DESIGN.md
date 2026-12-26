# Protected Atuin v2 / Fang A3: versioned authority boundary

**Design only.** No executable DDL, database migration, grants, new
provider/FFI, runtime activation or dependency selection. Existing protected-v1
new-empty owner readiness and stock CI raw profile remain distinct. The next
generic transaction and app-specific adapters need independent exact source
and hosted evidence. No deployed database should be changed from this note.

## Why A2 is not directly composable

Exact reviewed source:
- Fang master `1d9f740dca1430ea5ce5086a0c7fe2598274ce6e` tree `a5d1b89ca3440a4740a3581afc2e43d5f0dfd74d` (merged A2 #561).
- Atuin main `20dcddb6d52d570e33e7318b101db1941a4ad360` tree `11a4c38cb5458c166f8fffa96fe48e301da12e50` (merged stock reference #48).
- [A2 catalogue](https://github.com/hvckfy/Rattle-Fang/blob/1d9f740dca1430ea5ce5086a0c7fe2598274ce6e/packages/fang-session-store-postgres-ops/src/catalog.rt)
  blob `e065f5ac9631c71dd4d70bf6d018601241a74b6f` requires exactly one inbound/outbound FK
  touching A2 tables, exactly four internal FK triggers, an exact relation,
  constraint and column ACL face, and forbids service USAGE on unrelated
  non-system namespaces.
- [A2 operation code](https://github.com/hvckfy/Rattle-Fang/blob/1d9f740dca1430ea5ce5086a0c7fe2598274ce6e/packages/fang-session-store-postgres-ops/src/lib.rt)
  blob `0f2a4471ec46009a5260ceed4f072af58ae53292`: fixed tenant, exact active
  typed key, preliminary digest hint, same account lock and final selector,
  actual floor CAS, one exclusive secure lease and strict COMMIT. It offers
  historical LookupObservation and matched self-revoke only, not a held
  action lease or arbitrary SQL.
- [Atuin protected-v1 DDL](../atuin-protected-auth-schema/migrations/001-protected-auth.sql)
  blob `4bacd4f9f9a77ded081e9b84b8faaf1a94258bf4`: current-epoch composite FK,
  positive int4 key, issued/expires milliseconds, no revoked flag, verifier
  revision, clock floor, count or generic typed profile. It cannot retain a
  previous epoch's row. The original owner-only result is not service admission.
- [Generic typed projection](https://github.com/hvckfy/Rattle-Fang/blob/1d9f740dca1430ea5ce5086a0c7fe2598274ce6e/packages/fang-session-store/src/postgres.rt)
  and [lifecycle API](https://github.com/hvckfy/Rattle-Fang/blob/1d9f740dca1430ea5ce5086a0c7fe2598274ce6e/packages/fang-session-store/src/lib.rt)
  are already available. Reuse these arithmetic/digest/parameter contracts
  rather than hand-decoding secrets or inventing a second generic algorithm.

Adding a foreign key involving A2 or granting A2 service users permissions
to original stock user/record tables would intentionally make actual A2
admission fail. Altering its catalogue to make that pass would invalidate
the reviewed role boundary. Do **not** stitch A2 LookupObservation to a new
record transaction, expose A2 private Core/lease, duplicate an epoch, or
turn off its refusal. New, separately named and versioned A3 and Atuin app
faces must check the complete actual cross-schema relation and grants.

## Proposed new-empty profile, pending separate schema review

The following conceptual relation mapping is **not DDL** and is not an
automatic upgrade path. An owner-authorized disposal/reprovision or
separately approved and reviewed migration is a later decision.

| Shape | Proposed exact ownership |
| --- | --- |
| App marker `fang_atuin_protected_auth_v2` | One explicit profile/schema version, exact source digest, installation/tenant binding and selected A3 generation. Owner-only pre-grants verification is separate from freshly verified service face. |
| A3 `store_meta` | One singleton, schema version 3, configured positive installation and fixed positive tenant, active canonical CLI profile tag **2** (never API tag 1), positive bigint key label and config generation, bounded nonnegative total retained count. Exactly one active key; rotation is another reviewed maintenance operation. No key material stored. |
| A3 `account_scope` | Composite unique (tenant, account), both positive bigint. In this application account ID is exactly the original positive `public.users.id`, under a trusted fixed deployment tenant. Positive epoch and verifier revision initially 1, nonnegative UTC second floor, bounded retained count. The epoch and verifier revision live **only here** in the active profile; never mirror into protected-v1. |
| App binding | One separate typed relation binding the actual A3 tenant/account to the original stock user. Explicit unique positive stock user identity, account ID equals stock user ID, one tenant per installation. Fixed reviewed restrictive FKs to the stock user and A3 account, exact internal RI triggers, no arbitrary cascades into charged retained state. A3's selected Atuin profile must explicitly accept this precise external relation/trigger face; generic standalone and A2 do not. |
| A3 `session_digest` | (profile=2, positive bigint key, exactly 32 byte typed CLI HMAC digest) unique selector; exact tenant/account FK to stable account identity, nonnegative issuance/positive explicit lifetime bound, later expiry in whole UTC **seconds**, the issuance epoch, revoked boolean. Store no raw token/key/PHC duplicate. Do not FK the row epoch to the *current* account epoch; logical old-epoch revocations remain bounded retained charges until separately authorized physical cleanup. |
| Original stock tables | Same stock users.id and password PHC, history/store/records and exact 22 SQLx ledger, no raw session data in `public.sessions`. No protected factory writes raw stock sessions. All stock user lifecycle writers share the same lock/binding protocol. |

The old protected-v1 int4 key/millisecond/current-epoch layout is not this
schema. A3 uses signed bigint labels/seconds and positive epochs. Do not
reinterpret a nonintegral millisecond timestamp as seconds or truncate an
int8/int4 value. Existing unbound/malformed/overflow, foreign profile,
duplicate, raw, or legacy rows cause protected-v2 startup refusal. Start
new-empty, no dual lookup, shadow epoch/write, recoverable legacy token,
automatic copying or compatibility fallback. If an operator ever chooses
a real migration, require a separate plan, explicit credential/session
policy, exact conversions and fail-closed account binding, no raw recovery.

The generic Fang lifecycle owns positive cap and max lifetime validation,
checked next epoch/expiry, per-account/global retained arithmetic, typed
full CLI HMAC selector and strict counted DML. A3 should reuse those
primitives, adding only authoritative transaction/lock/role mechanics.
Atuin owns the stock-specific binding, verifier update, selected application
SQL, error/wire behavior and exact operation scope. Do not make a generic
package hardcode Atuin's stock tables.

## Planned least-privilege faces (not a grant script)

| Face | Minimum required ability; exact columns/objects and ACLs to be enumerated and independently verified before activation |
| --- | --- |
| Maintenance owner | Exact owner only for fresh setup, marker, schema/ACL/role changes under exclusive maintenance lock; credentials never loaded in service. No inherited/escalated role or application lease. |
| Preliminary credential reader | Exact stock username/id/verifier SELECT and selected binding/current stamp observation, no order/role mutation, raw-session SELECT, table writes or DDL. Secure bounded lease released before provider work. |
| Issuance / fresh login | Same actual secure transaction, selected marker, stock user identity/verifier and binding SELECT; global retained and account retained/floor column CAS UPDATE; exact typed session INSERT and required projection/check. No verifier/revoke-all/physical delete or stock raw sessions. Registration additionally needs separate fixed new-user/account/binding inserts under the same charge transaction. |
| Protected records action | Exact marker/binding/account/session projection and clock-floor CAS plus only the winning route's fixed stock record SELECT/INSERT/reset permissions on the **same lease**. Separate read/write/reset privilege faces where supported. No fresh-session issuance, credential change, owner or arbitrary query API. |
| Credential change | Exact stock id/verifier SELECT and stock password-only UPDATE, binding/current selector/floor, epoch and verifier-revision CAS, scoped session SELECT and UPDATE(revoked). No retained refund, generic delete, new issuance, role change or stock raw sessions. |
| Physical cleanup / account delete | Separate later authority: global then account lock, explicitly bounded selected rows/strict counted physical deletes and matching charge CAS; exact original stock data removal and binding/user deletion order. No hidden cascade refund, arbitrary query, automatic uncertain replay or inferred success. |

This table is a proposed capability roster, not the exact final grant
enumeration. The actual A3 and app catalog checks must pin all namespaces,
relation/attribute/constraint/trigger/index/type/function faces, role flags,
database/column/table grants and absence of unexpected PUBLIC/role
membership/CREATE/TEMP/other schema privileges, exact versions and primary
TLS/SCRAM/CA/certificate identity. Every concrete service transaction
freshly verifies the active complete face, not an earlier owner or A2 result.
Maintenance changes require fleet admission stop, drained actual owned
connections, same exact exclusive maintenance key and fresh admission;
no protection claim against noncooperating superuser or split brain.

## Actual locked operations and no fake principal

Use one actual bounded secure driver lease, one absolute monotonic budget,
READ COMMITTED READ WRITE, fixed local pg_catalog search_path, explicit
row_security setting, exact transaction ACK and shared maintenance lock.
Count-affecting mutation order: **global singleton → account row → stock
user/binding → selected session rows → selected application rows**.
Other actions never take the global singleton after obtaining the account
lock. All supported writers acquire the account row before the relevant
stock user/binding DML; validate the real PostgreSQL RI lock order and
NOWAIT/fail-closed behavior against independent sessions before integration.
Do not invent an application-local mutex as a substitute.

Login: preliminary stock verifier snapshot only, release lease, actual
bounded KDF verification, fresh canonical token entropy off lease. Acquire
global then selected account lock, check exact user, binding, current
epoch/revision, PHC equality, active key and actual clock floor. Use generic
typed `PgSessionPolicy::plan_issue` on actual matching current observation.
One exact digest insertion and both count CAS in the same transaction,
late real clock check and floor CAS, exact commit and owned response. A
duplicate digest collision, full/inconsistent counts, expired deadline,
stale verifier, uncertain transaction or lost completion never returns a
token and never automatically retries. Commit ambiguity remains charged
until separately authorized reconciliation.

Password change: authenticate header before decoding stock current/new
password, historical preview only, release lease, verify/hash outside DB.
Fresh same bearer digest under account lock revalidate profile, key, scope,
exact current stamp/PHC, current time/floor and unrevoked live row.
Observe exact count of that account's unrevoked rows, including current
bearer; actual update verifier, nonwrapping epoch and verifier revision,
and UPDATE all such sessions revoked under the account lock. Require
counted exact affected rows and unchanged retained account charge. This
password-change transaction must not write or refund the global charge;
unrelated account operations may change the numerical global total concurrently.
Do not delete/evict to hide a charge. Commit and owner acknowledgement
only, no replacement token. Later old-token auth sees revoked/old epoch.
The original client may remain locally logged in after changing password;
it gets explicit stock-shaped rejection until logout/re-login, as approved.

Protected record action: on the selected actual winning route, typed
canonical token to active CLI digest, same concrete lease does the
preliminary hint, locks the account, rechecks final scope, current epoch,
binding, exact token selector, unrevoked and absolute lifetime with actual
nonregressed clock. Then, **without releasing that lock or transaction**,
execute only the fixed scoped index/page/write/reset action, with the
account derived from the verified row, not request data or caller-trusted
`AccountScope`. Existing record package snapshot/write/reset routines
currently create their own transaction/caller scope; do not nest or reuse
their released-lease result as authorization. Prepare a new reviewed
same-transaction typed action interface exposing only the intended action,
not a public arbitrary-SQL executor or reusable principal. Actual bounded
row/page decode and exact action commit/rollback before owned completion
must be part of the same proof and real backend evidence. For read-only
delivery an observed protocol/row acknowledgement alone is not proof of
client consumption; commit uncertainty denies publication.

## Independent acceptance before a live route

- Separate A3 transaction and Atuin v2 owner/service catalogue source
  seals; real PG17.6 exact role, endpoint, marker, FKs/triggers, TLS/SCRAM,
  raw-empty stock sessions, two-account binding positive and cross-tenant
  negative. Real mutation/refusal controls for added, altered, missing
  grants, invalid enum/key/version/time/width, rogue role, orphan relation,
  external schema drift, stale owner receipts, uncertain COMMIT, loss of
  connection and same-lease lock identity.
- Two actual secure concurrent connections: action-versus-revoke and
  password-change-versus-issue serializes on same account; held global
  count lock fails closed for issuance/cleanup; account lock cannot be
  bypassed by action or historical observation. Verify actual blocking or
  NOWAIT results, stock user binding and unchanged other tenant, exact
  committed effects/counts, no replay after ambiguous response. Test
  clock regression, expiry equality, signed coordinate exhaustion, count
  caps, collided insert, partial/mismatched DML and retained charge on
  undelivered successful commit. No KDF/provider work during held lease.
- Existing stock CI-only reference retains same-token behavior, exact
  actual original 100/100/1 pages, independent devices, repeat/noop and
  key-probe semantics, explicit replay/tenant negative. Protected unchanged
  client tests must separately verify fresh distinct login tokens, old
  devices until expiry/revoke, password-change revokes all, logout/login,
  stock route/JSON/error metadata, no raw store. Existing codec still needs
  purpose-specific protected password-change/delete input shapes and
  response mapping; no silent raw auth fallback.
- Full original Atuin typed record path, actual #531 owned completion when
  merged (bounded cancellation/deadline/last owner through real response),
  same-transaction auth+action and freshly checked service startup face,
  no premature protected-v1 or root pin activation. First comparative
  stage-boundary benchmark only after the actual matched stock/Fang
  synthetic compatibility service has all routes/clients/equal data; the
  secured production profile has separate correctness evidence.
