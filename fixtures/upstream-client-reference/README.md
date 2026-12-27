# Original stock authenticated-client reference (Stage 3, stock only)

This is the separate #7 stock reference, not a Fang service, authentication
implementation, parity verdict, production deployment, or benchmark. It
extends the existing unauthenticated 110-observation stock HTTP reference
without changing that fixture, any Fang dependency pin, or the protected
startup refusal. Only the exact original Atuin client/server run in a
disposable GitHub-hosted CI job. A later real Fang service still requires
protected authority and actual #531 completion, with independently approved
synthetic compatibility profile for the comparative benchmark.

## Exact inputs

- Atuin v18.29.0 upstream commit
  `d57805f70157da858c3d7fb6644315cc7720f1dc`; original release binary
  assets, official client archive SHA-256
  `5cfb3fdd75cbc5ca17c3d709381d67fc2dcc83f34234c957264dad0a15d3cca6`,
  server archive SHA-256
  `ed0031df2c4b641b9b172c92fdcb46fa03a2abb330024d910b3f9805f4fe0b45`.
  Verify the actual member bytes and exact short version (`-V`), not a
  rebuilt or substituted original. The client long version additionally
  embeds its build Git hash, so it is not the numeric-only short version.
- The already pinned PostgreSQL 17.6-bookworm container digest follows the
  existing disposable CI fixtures. Distinct random synthetic bootstrap and
  stock database-owner credentials; stock migration/SQLx connection uses
  explicit verify-full against a disposable localhost CA, with the password
  supplied through the pinned stock `db_password_file` rather than its URI.
  Verify actual loopback container identity, SSL sessions, the disposable
  database-owner role and SCRAM verifier/TCP HBA using boolean-only queries.
  No user's database,
  actual records, credentials, or real historical sessions.
- All source, test, database and fixture execution only via hosted CI. The
  stock server is bound to the exact owned localhost process and a separate
  local bounded HTTP observer records only synthetic counts, not timings or
  raw request/response/logs. This observer is not a benchmark, proxy
  performance or production deployment claim.

## Actual unchanged-client acceptance

Use three independent disposable homes and device IDs under the same runner
UID. Every HOME, ATUIN_HOME, config, metadata, history and record/key file is
private and separate, daemon socket and pidfile unique, daemon and autostart
explicitly disabled, no background auto-sync, update checks or inherited
credentials/proxies. Explicit legacy stock sync
protocol against this one temporary localhost address. Credentials are
synthetic and passed through the original password stdin form and, only when
needed, the stock private key environment; no credential argument/output
or raw DB dump is retained. The stock `--password -` reads stdin to EOF;
explicit noninteractive key admission avoids a key prompt after that EOF.

Register A and C as distinct synthetic accounts with the stock CLI, login B
to A's account with A's actual private encryption key **before** any seed
upload. Check empty local data and actual stock database counts. Preserve
stock same-token login semantics only in this explicitly disposable witness.
The original client does a public username GET (404) before the successful
registration POST; observed actual 200 auth JSON, exact legacy Token and the
outer Atuin-Version/X-Clacks headers remain required. Bind the actual
issued A/B/C tokens to all authenticated phases, including capability fetches,
repeats and explicit controls, and independently compare their private
hashes with the two real disposable PostgreSQL session/account rows.

The pinned stock capabilities endpoint serves HTTP 200 application/json
with exactly protocol version 1 and records page-size version 1/value 100,
under one immutable 16-lowercase-hex public capability token. Validate the
actual complete document and content length on every fetch, and compare
its token and bytes across all phases. It has no ETag or conditional 304;
the pinned negotiation treats an absent or matching known token as current.
Refuse stale, duplicate, malformed or unexpected headers/documents.
Every stock sync must fetch and fully forward exactly one valid capability
response. Actual A upload/B download pages must then carry that same current
token, so the matched 100-page profile is observed rather than inferred from
the client's 100 default. Noop/key-check/index requests may race the eager
fetch and have no known token before it completes; they do not choose a full
sync page. Login B alone can complete without waiting for its separately
eager capability request: accept zero or one exact complete validated
document, and a disconnect only after that complete read. No anonymous
fallback for an already issued synthetic session, generic transport error,
undelivered active-sync capability or duplicate discovery is accepted.
[Pinned endpoint](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/caps/axum.rs),
[server negotiation](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/caps/server.rs)
and [eager client](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/caps/client.rs)
establish this scope.

A's 201 entries are created through actual stock `history start/end`, not
direct SQLite row inserts or fabricated encrypted JSON. One synthetic small
encrypted history series, exact indices 0..200, record identity and original
field/count/byte limits; no background HTTP during seed. Then actual explicit
stock sync:

- A upload exactly indexed 0/100, 100/100, 200/1 POST pages.
- B begins empty and downloads exactly 0/100, 100/100, 200/1 pages. Also
  independently observe actual `GET next(start=0,count=1)` key checks.
- C's separate token/user/device sync sees no A data. As a separate explicit
  synthetic control, C's actual stock authorization requests A's known
  series, start 0/count 100, and receives exactly an empty page without
  changing database state.
- A and B converge: actual repeat sync sends no record POST and no **sync
  page** transfer. The pinned source's foreground key check still reads
  one encrypted remote record even when the diff is Noop. Its separately
  spawned eager check can also read the same record; the foreground
  overwrite aborts only that eager work. Require one or two independently
  validated exact key-check responses, at least one forwarded, and the same
  bounded one or two index reads. Distinguish the actual count and any
  disconnect after an already validated read-only upstream result from the
  full pages. Record the upstream response byte total separately from fully
  forwarded response bytes; a forwarded observer write alone is not proof
  of the peer consuming it. Actual stock success and unchanged PG/local
  state after both repeats are independently required. No canceled POST/sync page/explicit controls or unknown
  transport errors are accepted. Bind phase at socket acceptance and settle
  accepted sockets and pending connections before moving phases.
  [Pinned key check](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-client/src/record/sync/mod.rs#L188-L244)
  and [overwrite](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-common/src/sync/eager_future_cell.rs)
  show why this is neither no network work nor duplicate upload.
- Separate controlled replay of the exact first valid synthetic page twice
  to the real stock authenticated HTTP record route. Both must be accepted
  and independent PG state comparison must show identical original internal
  row IDs, encrypted fields, count and account. This is explicit replay,
  not a retry after uncertain commit, nor the converged client Noop.

Validate the actual A, B and PG record identity/content arrays privately,
B's decrypted expected synthetic history, different device identities, the
two real account IDs and same stock A/B vs distinct C token association.
Fresh stock SQLite history stores compact encrypted BLOBs, not the textual
wire form. Strictly decode every actual wire page and PG text to the exact
PASETO payload and 129-byte CEK (96-byte wrapped key plus 33-byte key ID),
requiring canonical prefix/base64url/JSON round trips, then compare actual
SQLite BLOBs and IDs. The observer does not decrypt; stock B does. Only
numeric rosters, validated state digests, archive/executable identities and
HTTP class/count/byte totals leave temporary memory. The public capability map, version and document digest are also retained.
No raw payload, shell history, session token, key, password, URL with
database credentials, private host ID, or server/client logs are uploaded. Require actual graceful stock
process shutdown, loopback listener removal, exact container cleanup and
temporary private-state removal before publishing a success report. Even if
the container ID record is missing, verify the reserved container name is
absent; never remove a container whose exact identity was not established.

## Future acceptance boundaries

The common proposed page profile supports count 0 through a selected maximum
1–100, complete encoded JSON 2 bytes–1 MiB. This fixture intentionally
uses 201 small records under the common 100/1MiB ceiling, and keeps any
count/byte refusal explicit. The original 64-row/64KiB defaults remain
independent. The source does not extend the protected-v1 schema or set a
live capability. A2 [#386](https://github.com/hvckfy/Rattle-Fang/issues/386)
only observes/revokes self under its distinct fixed schema; its lookup is
historical and must not be used as live authorization. Actual protected
fresh issuance, credential-epoch/revoke-all, account delete, action-bound
exclusive same transaction, least-privilege service admission, and
approved #531 owned completion must be separately reviewed and verified.
Protected stock-client correctness must verify intentional fresh-token,
expiry/revocation and password-change re-login differences. Never reproduce
recoverable production token storage to obtain benchmark parity.

Merged [#48](https://github.com/hvckfy/Fang-Atuin/pull/48), exact head `a80c693518af9678c781be0bfc5cb54713c539c6`, completed [original Atuin stock-client reference](https://github.com/hvckfy/Fang-Atuin/actions/runs/51965173398) and [ordinary CI](https://github.com/hvckfy/Fang-Atuin/actions/runs/51965173329) successfully. This is historical **stock-only** reference workflow evidence: no Fang-Atuin client sync, integrated route, or comparative performance result.

The fixture's outputs remain synthetic and its scope is stock reference only. The actual two-client Fang-Atuin integration and Stage 3 benchmark remain separate acceptance gates in [#7](https://github.com/hvckfy/Fang-Atuin/issues/7).
