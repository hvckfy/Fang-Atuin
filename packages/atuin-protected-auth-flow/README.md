# Protected Atuin authentication flow (source-only candidate)

This optional Stage 3 sequencing slice is distinct from the original stock
raw-token compatibility fixture. It has no application dependency, SQL,
credential/hash/entropy provider, token storage, network listener, route,
configuration default, issued principal or startup activation. It cannot
make a historical Fang session lookup authorize a request. Its terminal
values are only redacted eligibility/refusal observations for a future
concrete adapter. The ordinary Atuin health path, protected-v1 refusal,
existing auth codec and all dependency pins remain unchanged.

## Fresh login, not stock token reuse

The owner-approved protected profile preserves the original client and wire
shape where compatible. A successful protected login generates one **fresh**
canonical CLI token, rather than looking up or returning an old raw token.
Registration issuance is a separate subsequent task. The disposable stock
compatibility oracle retains original behavior only in synthetic CI; never
use its recoverable session rows in the protected service.

The new single-use pure flow returns the next prospective step:

1. Existing stock-compatible login input and an exact positive preliminary
   account/verifier snapshot. No requirement for an existing session row.
   Release the preliminary DB owner before the actual bounded KDF.
2. Actual password verification and independent fresh entropy using the
   existing reviewed Fang providers, outside any DB lease. The actual
   one-time token owner remains separate; no token bytes enter this flow.
3. One fresh secure exclusive lease, exact A3 role/version/installation/key
   profile, global retained-count row then the same positive account lock.
   Re-read the same account, verifier, epoch and revision, check exact
   stock-user binding and actual typed digest/issue plan. Require positive
   signed backend stamp coordinates. No default lifetime, unlimited fallback,
   retry on collision, stale KDF result or historical A2 receipt.
4. Actual bounded floor CAS, one exact digest INSERT, one exact account
   retained-count CAS, one exact global retained-count CAS, a late actual
   floor CAS and checked final scope/charge/clock/new session lifetime.
5. The matching actual Idle COMMIT acknowledgement and still-live owned
   delivery attempt are necessary before a positive adapter eligibility.
   Only the actual adapter may return the raw token once as the stock
   `{"session": "...", "auth": "cli"}` response. Like the stock response,
   omit `user_id` when absent rather than serializing it as `null`.

The generic `PgSessionPolicy` already owns typed selector, expiry and
prospective retained-count arithmetic. This sequencing module does not
duplicate those calculations or claim those observations are authoritative.

## Password change, revoke every retained live session

The stock route extracts `UserAuth` before JSON, verifies the supplied
current password, hashes the new one and returns `{}` on success. Its
original password change does not revoke tokens. In the approved protected
profile:

1. Canonical Token header and actual eligible historical lookup before
   input extraction, preserving stock ordering. No historical receipt is a
   permission for an action. Parse the two stock password fields and verify
   the current password and hash its replacement outside any DB lease.
2. Fresh actual same-lease account lock, same scope/PHC/epoch/revision,
   current eligible bearer, correct active configuration, fresh clock.
   The adapter binds the locked count of unrevoked retained account rows
   (including the current bearer), total retained count and stamp.
3. Actual clock-floor CAS and exact stock verifier update. Advance the
   positive signed epoch **and** verifier revision without wrap using exact
   same-account CAS. Explicitly mark all selected unrevoked account sessions
   revoked. The exact affected count must match the locked selection;
   the retained account charge must not fall, and this transaction must
   neither write nor refund the global retained charge. Unrelated accounts
   can change the global total concurrently. The old epoch is also ineligible.
4. Late actual floor CAS, exact final new epoch/revision, no unrevoked
   rows and unchanged retention, before one matching Idle COMMIT and still
   live delivery. All existing devices must authenticate again. No raw
   replacement token is returned by this route.

Any mismatch, missing/detached row, stale completion, unexpected operation,
clock regression, provider failure, partial count or uncertain acknowledgement
refuses. RollbackIfSynchronized is a recommendation to the actual same
owner to independently check synchronized state and remaining absolute
cleanup budget; otherwise discard. Discard and DiscardMayHaveCommitted
never imply replay, physical refund, successful rollback or authorization.
An unexpected transaction-bearing observation before the planned lock
still recommends discard even when canceled or detached; a commit
observation or planned commit retains highest uncertainty. The adapter
may only dispose of its independently established actual owned lease,
never another owner's lease from an observation.
The adapter preserves exact stock HTTP reasons/statuses where compatible
rather than inventing a public error contract from these internal enums.

## Explicit non-deployment schema design

See [versioned mapping and authority design](A3-DESIGN.md). The merged
Fang A2 lookup/self-revoke package is an important independent component,
not a serving authorization API. A2's exact catalogue forbids the extra
cross-schema FK, triggers and service privileges an Atuin protected
transaction needs. Its lookup is historical. New A3 and Atuin v2 profiles
must be reviewed independently; nothing here modifies A2, protected-v1,
the stock schema/ledger, raw session storage, or a root pin.

## Verification boundary

Pinned Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`, Bazel 9.3.1,
only the existing Rattle standard library. The source defines 13
production-linked scalar AnTT contracts and 12 named native tests, plus
an external public consumer with 37 independently fixed terminal/cleanup
outcomes and two compile-only misuse controls. This is a pure policy
candidate, not whole-flow formal proof, an actual DB/credential result, or
an implementation of authentication. The [acceptance plan](ci/ACCEPTANCE.md) and dedicated hosted
source graph, dual-owner proof, native, separate external consumer and
compiler-only misuse verification require independent review and are mandatory before
publishing it as a tested package. The workflow source is prepared but
no local execution or hosted CI has been performed for this source seal.
