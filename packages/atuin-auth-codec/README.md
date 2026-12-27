# Storage-free Atuin authentication codec (optional, 0.1.0)

The initial storage-free admission profile merged in [#30](https://github.com/hvckfy/Fang-Atuin/pull/30). Merged [#32](https://github.com/hvckfy/Fang-Atuin/pull/32) adds a separate registration shape view and an allocation-free caller-buffer password bridge; the next candidate for [Fang-Atuin #4](https://github.com/hvckfy/Fang-Atuin/issues/4) adds borrowed extraction from an existing Fang HTTP Request. This remains bounded request admission and fixed response shapes only. It reuses the already pinned Fang JSON implementation at `ce02a2768a4b208c9d12cc2560d5de4d9c35401e` and the existing Rattle pin; no new dependency family, FFI, provider, KDF, storage, route, HTTP listener, session generation, token verification, bearer-token repository, or authenticated deployment is introduced. No existing root, record, PostgreSQL, or secure-startup consumer depends on it. No session response encoder is exposed in this slice.

## Proposed bounded profile

The reference is [upstream shared request/response types](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/api.rs), [user handlers](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/user.rs), [stored user model](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/models.rs) and [router extractor](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/router.rs). These are independently implemented shapes, not a copied server.

- Complete auth JSON document up to 16,384 wire bytes including whitespace, with Fang's existing 32 root-member/container-depth constraints. Required fields are strings; duplicate known fields, including escaped property names, are rejected by Fang's borrowed field scan. Unknown fields (including duplicate unknown fields) are ignored inside the bounded document. The original raw-byte API does not inspect media type; the optional typed HTTP adapter below has its own narrower media and static rejection classification.
- Registration: nonempty ASCII letters/digits/hyphens, 1–32 decoded bytes, case preserved. The new `register_shape` borrows validated required unique string fields without name/password/email semantic caps or identity allocation (the document/member/depth bounds still apply). A handler can reject closed registration after JSON shape extraction and before `RegisterShape::admit` applies the normal field/name policy. The original `register` retains its existing combined lookup and semantic error precedence; no route, registration flag or handler status selection is implemented. Email at most 512 decoded UTF-8 bytes; no normalization or email format rule. PostgreSQL character limits/uniqueness and other engines' collation remain storage responsibilities. Login lookup supports arbitrary case-preserved existing UTF-8 names (0–128 decoded bytes), including names outside the new-registration rule.
- Every password accepts 0–1,024 decoded UTF-8 bytes, including embedded NUL, escaped forms and Unicode. The complete bounded document is validated before a supplementary width-only scan counts original UTF-8 bytes and escape widths; the caller receives a borrowed quoted JSON field and exact decoded byte-count witness, not a decoded owned password. The code allocates no credential buffer. The explicit `PasswordField::decode_into` bridge described below writes only to an exact-length caller-owned buffer. Actual secure ownership and KDF admission require the later charged worker path. Original input, transient stack scalar/JSON parser values and caller copies are not erased by this package. No whole-process zeroization claim. The limit matches the existing [Fang password profile](https://github.com/hvckfy/Rattle-Fang/blob/5914006cec45f3658d4ae9c8fefd188ae5538118/packages/fang-password/README.md), but does not parse a stored PHC or verify a password.
- Login/change/delete accept absent, null, or string `totp_code`, with 1,024 decoded byte cap for strings. They validate its type/size without copying it; the self-hosted OSS reference ignores it. No MFA claim. Register treats it as an unknown field.
- Authorization classifier accepts exactly one pre-parsed matching header, checks at most 8,192 bytes (the pinned Fang HTTP/1 head ceiling), the pinned [http 1.5.0 visible ASCII plus tab](https://github.com/hyperium/http/blob/v1.5.0/src/header/value.rs) rule, and case-sensitive `Token ` prefix containing the first literal space. Returns the unchanged borrowed suffix, including an empty or noncanonical/new-token-incompatible suffix. No trim, normalization, decoding, issued-token grammar, lookup, HMAC, authentication or authorization. Duplicate matching headers are deliberately refused rather than picking the first, which is an explicit behavioral difference from the reference extractor. The typed adapter below observes the actual Fang HTTP parser's already OWS-trimmed fields; the original raw classifier retains its input bytes unchanged.
- The identity/user/me JSON `{"username": ...}`, empty successful account object, and fixed handler reason/status pairs (400, 401, 403, 404, 500) are pure encoders. They do not execute writes, authenticate, select a failure policy, or confer success. Session response encoding and recoverability are separate; owner authorization is limited to disposable synthetic CI legacy compatibility, never a default/public raw session store.

## Caller-owned password bridge

`PasswordField::decoded_bytes()` remains an exact byte-count witness after complete Fang JSON validation. `decode_into(&mut [u8])` accepts only an already admitted caller-owned slice of **exactly** that length, from 0 to 1,024; it rejects a short or long slice before writes, leaving it untouched. The bridge rechecks its count before any writes, then uses the same production scalar/escape parser as admission to copy original UTF-8 bytes or exact JSON escape UTF-8 bytes (including NUL, quotes, backslashes, BMP and valid paired surrogate scalars). No owned decoded-password allocation, C string terminator, partial-success result, normalization or returned secret-bearing Debug is exposed. An impossible midwrite invariant failure produces a redacted error and best-effort ordinary overwrite of the entire output. This is not a compiler-resistant cleanse guarantee; the caller must use its approved secure owner to cleanse the complete initialized output on *all* disposal/error paths, and the original JSON body and transient scalar/allocator/provider copies remain outside this package's erasure guarantee.

A later integration must reserve its actual bounded worker/request credential-byte charge **before** calling this bridge and move only the appropriately owned credentials through the CPU path. Neither this method nor the shape views authorize decoding into unbounded queues, retaining borrowed network requests, waiting on KDF/DB inside an HTTP worker, or exposing raw tokens. No new FFI, provider, worker, storage, route, HTTP completion, or legacy token mode is added.

The stated body/field/head caps are intentional bounds, not a claim that upstream rejects identical over-limit inputs. Actual route/transport, full stock error precedence and credential execution remain separate. No credential, provider, SQL or token-store work occurs here.

## Typed borrowed HTTP Request extraction (candidate)

The optional `http` module accepts the already pinned Fang [`Request`](https://github.com/hvckfy/Rattle-Fang/blob/ce02a2768a4b208c9d12cc2560d5de4d9c35401e/src/protocol.rt). `extract_register_shape` and `extract_login` validate the complete buffered body exactly once through `Request::json_with_limits`, then reuse the existing borrowed field and admission functions, which still perform bounded field rescans without a second complete document-validation pass. The existing raw APIs retain their original ordering and behavior. Registration yields the shape before semantic admission so a future handler may reject closed registration first; login allocates only its existing bounded lookup name. No password is decoded, copied into a credential owner or verified. The returned shape borrows the Request and cannot survive it.

The pinned [stock HTTP oracle](../../fixtures/upstream-http-reference/README.md) independently records actual empty-store routes and extractor precedences. The adapter intentionally differs from upstream Axum's MIME and header behavior: exactly one matching Content-Type field is required; the base `application/json` is case-insensitive, and the only admitted suffix is the exact literal `; charset=utf-8`. Other parameters, vendor `+json`, uppercase charset spelling and duplicates are refused. The local 16,384-byte complete document and 32-depth/root-member profile and existing field caps are narrower than stock's general body limit. Static redacted `BodyRejection` classes map media/syntax/shape/internal to 415/400/422/500 respectively; `Limit` has **no assigned response status**. The pinned Fang transport reserves HTTP 413 for admission, so a future route must explicitly settle its actual budget and supported failure response. A local 16 KiB rejection is not automatically a 413 response. These classes do not prescribe stock response bodies or middleware order.

`extract_authorization` uses the real ordered `Request::header_values` lookup (a bounded vector of borrowed header slices), runs the existing exact case-sensitive `Token ` classifier and rejects duplicates rather than stock's first match. Fang trims outer OWS; internal whitespace and case in the returned opaque suffix remain unchanged. An empty parsed `Token` or `Token ` after trimming is malformed at this boundary, and invalid obs-text is rejected by the parser before the handler, unlike the wider pre-parsed reference header type. No token grammar, validation, lookup or principal is returned. The original raw API still permits an empty suffix when given a literal trailing-space field. Real protected change/delete ordering and authentication-before-JSON policies are not implemented.

The actual native Fang test-only router drives four new finite groups through buffered and chunked exchanges, including media-before-syntax/limit, shape vs syntax, exact/+1 local size, depth and decoded-password limit, stock-shaped registration ordering, case-folded duplicate headers, OWS and parser-level 400/413 before handler. Its fixed 204 signals successful assertions, never an auth response. All inputs are synthetic; no submitted value or body is logged or retained. The root and secure listeners still expose only existing health routes. No new dependency/FFI, provider, storage, route, capability or benchmark.

## Borrowed account-change and account-delete extraction (source candidate)

The same optional `http` module now exposes two additional **shape-only**
entry points, `extract_change_password` and `extract_delete_account`.
They accept an existing Fang Request and use the exact same complete
document admission as registration/login. The already-admitted document
is then passed to the existing required/optional-field logic; the raw
`change_password` and `delete_account` entry points use that same logic
unchanged. No additional application data, decoded password allocation,
credential copy, new scalar operation, KDF, provider, principal or storage
is introduced.

The pinned stock handlers for [PATCH /account/password and DELETE /account](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/user.rs#L130-L184)
extract the actual authenticated `UserAuth` before their JSON body.
This ordering remains mandatory for a future concrete protected adapter:
it must independently establish and correlate actual authority before
calling either shape extractor, and revalidate the protected account under
the actual same-lease lock before mutation. The existing opaque header
shape is not such authority. These standalone functions deliberately
perform no authentication, route-method/path dispatch, status selection,
body ownership, password verification, revocation or account deletion.
An HTTP transport may already have admitted/rejected framing before
the application boundary. There is still no production account route,
session issuance or protected startup activation.

The two new native HTTP test groups privately compile only the exact
stock PATCH/DELETE method/path shapes into synthetic Fang exchange
fixtures. Their 204 is only a completed assertion witness, even though
the fixtures deliberately do not authenticate; it is not a stock success
response. They cover borrowed field identity with the original raw API,
empty/Unicode/escaped NUL fields, optional TOTP and unknown-field shape,
escaped duplicate names, missing and wrong field types, media-before-shape
and syntax, local 16 KiB/body and 1,024-byte field boundaries, and actual
chunked decoding. Existing MIME and header differences and unassigned
local-limit status are unchanged. The two test names expand the existing
exact native roster from 20 to 22; all original named scalar proof
mutations, graph control scope and independent fixture gates remain
mandatory. The existing separately isolated synthetic raw-session CI
consumer must also reverify its exact updated source manifest on both
approved provider profiles.

The original protected-service owner policy is unchanged. For future
stock wire issuance, the pinned [RegisterResponse/LoginResponse types](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/api.rs#L30-L101)
omit `user_id` when its value is absent; the stock handlers select
`auth: Some("cli")` and `user_id: None`. Do not invent a null field or
expose a session encoder without the actual one-shot owned issuance
boundary. This source candidate makes no compatibility or benchmark claim
until fresh hosted checks pass.

## Hosted verification

Merged #32's [hosted proof/native/fixture gate](https://github.com/hvckfy/Fang-Atuin/actions/runs/51681173616) and [ordinary gate](https://github.com/hvckfy/Fang-Atuin/actions/runs/51681173438) passed on exact `d1a735b97265f1e7a2d120232d03614f3c2e8894`; they do not establish this new HTTP adapter. The unchanged fourteen production-called [scalar predicates/relations](src/policy.rt) retain the original ten and add exact output slice admission, paired-surrogate code-point conversion, UTF-8 continuation and scalar leading-byte selection. These local contracts do not prove the full string scan, JSON parser, whole-program secret erasure, auth or cryptography. Native finite tests retain the previous controls and add shape-vs-policy precedence (including simultaneous invalid name/type), exact empty/max/short/long decode, unchanged mismatched buffers, ASCII/BMP/non-BMP/escaped NUL and malformed/inconsistent witness boundaries. The independent Python stdlib JSON/UTF-8 decoder supplies expected **synthetic** bytes through a captured pipe; the native fixture emits only ten numeric byte counts and exact-match bits, including two maximum-byte documents. The outer log prints only the case count. No actual credential data, decoded values or raw fixture output are logged.

The dedicated [workflow](../../.github/workflows/auth-codec.yml) pins Bazel 9.3.1, Rattle and the existing JSON source, explicitly disables fallback for native test and independent fixture, checks actual nine selected configured proof graph actions/identities/inputs including the new immutable HTTP source and test-source IDs, no native axiom ledger or additional axioms, exact no-fallback and scrubbed retained graph, and retains twenty-one named planted production/test theorem rejections (including the original thirteen) with equivalent and restored theorem-build positives in an isolated committed snapshot. Finite graph controls reject absent, duplicate or generated HTTP source inputs. The new HTTP tests exercise the real extraction boundary; the existing local scalar proofs do not establish full request parsing, response parity or an authenticated service. The checker adapts the Fang Apache-2.0 graph verifier; see [retained license](../atuin-native-migrations/LICENSE-FANG-FIXTURE). No raw arguments, environments, graph paths outside selected relative inputs, synthetic values, passwords, tokens or database records are uploaded. New exact hosted proof/native/fixture outcomes are required; no results are claimed yet. #4 remains open for securely owned worker admission and cleanup, actual provider/hash/opaque session semantics, transactional database integration, HTTP extraction/order/transport, full original CLI and isolation tests. No benchmark before the stage-3 gate.

## Redacted registration, login and session sequencing

The separate `flow` module models finite, consuming decision plans from
redacted observations. It never handles a password, token, PHC, row value,
request, response, SQL, database connection, scheduler or authorization
grant. An external adapter must establish exact per-attempt correlation,
actual connection/deadline state, provider results, tenant-scoped row
identity and transaction outcome. A terminal eligible decision is not a
principal and grants no authenticated access by itself.

Registration admits request shape before its open-policy decision, then
semantic fields, credential hashing and entropy before the write phases.
Only observations of exactly one positive returned user identity, one
session write, and the attempted COMMIT's exact synchronized Idle
acknowledgement can make the registration plan eligible. A missing,
mismatched or interrupted commit is potentially committed and must never
be inferred rolled back or replayed. Cleanup recommendations require the
real owner to validate a bounded rollback or discard the lease; they do
not execute either. A cancellation/deadline/miscorrelation still takes
priority as the terminal decision but must not weaken cleanup. During a
write, a wrong-phase, miscorrelated, malformed or uncertain observation
requires discard. Only a matching correlated write with strictly accepted
synchronized metadata, or a separately established matching synchronized
rejection, can recommend rollback. The cleanup owner must independently
revalidate connection/session/transaction state and complete exact bounded
rollback to Idle, or discard. Once COMMIT intent was returned, any
interruption retains the potentially-committed discard outcome. Neither
cancellation nor a cleanup recommendation authorizes rollback, replay, or
lease reuse by itself.

Login follows the pinned user/session lookup order before password
verification, then requires a newly validated identity, session, verifier
and token-binding snapshot. An adapter must release its DB lease before
slow verification and reacquire a suitable fresh snapshot afterwards;
this module neither validates nor owns the lease. A stale snapshot, wrong
event, expired deadline, cancelled or miscorrelated attempt fails closed.
Session lookup similarly distinguishes an absent exact row from malformed,
duplicate or uncertain observations. Reuse of the existing static stock
error codec does not approve any new HTTP error, token or migration policy.
The CI-compatible legacy token profile remains CI-only; production token
storage and migration, provider use and integration are separate work.

Seven scalar `#[total]` predicates are called by the reducer and have
corresponding proof tactics. Hosted checks target the production and test
theorem owners for 24 mutations, two equivalent guards and clean/restored
native positives. The dedicated native self-check independently pins
all 22 names (15 pre-flow tests, five decision tests and two account-shape
tests), cross-checks the declared source inventory, and rejects 36 corrupt
report/name/count/exit controls.
It permits only the literal empty INFO separators at the two observed
pinned Bazel terminal boundaries (not unrelated text or repeated
separators). The diagnostic checker retains its 12 corrupt output/exit
controls.
The five new test groups exercise decisions and the independent
fixture compares eighteen fixed synthetic numeric outcomes and cleanup
codes, including six interrupted write/commit anti-downgrade cases. The
graph gate requires the same original `src/flow.rt` input in the three
selected production/test/linked theorem actions and selected test
contracts action, with finite detach, duplicate and generated-source
controls. It is scoped to the named graph roles and exact relationships;
it does not establish full source inventory or native publication-byte
provenance. These finite/scalar controls are not an end-to-end state-machine theorem,
a proof of external cryptography, a durability guarantee, actual
authentication, a serving route or a performance/compatibility benchmark.
