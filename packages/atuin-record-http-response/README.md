# Optional record HTTP document boundary

The [sync dispatcher](../../cmd/main.rt) uses this package's `extract_upload` to validate a buffered record array before submitting a job. The caller owns authorization, deadlines and the response. This package also provides standalone response constructors and scoped PostgreSQL examples for the [record codec](../atuin-record-codec/README.md). Their tests exercise those boundaries independently of the running service.

The record codec already implements a 2-byte through 1 MiB explicit complete
JSON document profile. Its caller owns selection and count limits. The
existing 201-record PostgreSQL package-composition witness (#58) established
page encoding at 100/100/1 on its exact historical source. Sending that output
to an ordinary Fang JSON response also needs the same explicit document
ceiling: the default JSON constructor uses the ordinary 64 KiB profile.
This helper passes the actual complete codec output to the pinned Fang
explicit-limit JSON constructor unchanged. It neither truncates nor
normalizes the returned bytes, does not reselect records or calculate status
tails, and preserves codec/response failures as separate result categories.
The extra Fang JSON validation pass is deliberate correctness work, not a
measured throughput improvement.

The separate `scoped_page_response` function invokes the existing
`next_records_json_scoped` directly with the caller's established scope,
method-only session, requested start/count, explicit page profile and
per-operation timeout. It transfers that producer's owned canonical JSON
into Fang using the identical document ceiling, without decoding,
re-encoding or falling back to the original 64-row typed query. No
arbitrary raw bytes enter its public interface. The operation retains
the existing 100-record ceiling, same-snapshot bounds, strict rollback,
ordering, and complete-page refusal. The caller remains responsible
for authentication, authorization, session/lease ownership and total
request budgets. In particular `Page(Read(Finish))` retains the existing
discard-owner obligation; this helper does not reset or release any lease,
retry a page or map failures into public HTTP statuses.

The original five synthetic native witnesses use fixed in-memory values.
Three small page shapes and small/empty status maps exercise actual compiled
Fang in-memory exchanges and compare exact canonical body, success status,
one media type, one Content-Length and no transfer coding. Expanded page
and status constructor witnesses check a complete output over 64 KiB with
the exact profile and refusal at one byte below the exact length. A separate
witness preserves the existing batch and duplicate-series errors. The pinned
Fang in-memory helper itself limits wire responses to 64 KiB; the expanded
witnesses are deliberately constructor-only, not wire evidence.

Three additional synthetic native witnesses invoke the crate-private
ownership-transfer boundary with real codec output only. They compare
exact small wire bodies for a synthetic sequence sized 100/100/1 and an
empty page, check the exact expanded constructor limit and one-byte-short
producer and transfer refusal, and preserve distinct producer failure
categories including uncertain rollback. No simulated database, provider
connection or session operation is executed by these witnesses. They
validate the ownership-transfer step, not a second run of #58's real
database composition, and do not establish service route or authorization
behavior.

The sync listener has its own response-body cap.
A later independently reviewed fresh hosted ordinary fixture must witness
actual expanded response wire bytes under the exact configured cap (and
refusal under a lower cap) before any claim of expanded HTTP transport
support. No auth, completion-producer, real backend, stock-client or
benchmark evidence transfers from these proposed tests. This boundary does
not fix the held #54 native sandbox limitation and must not be used to
substitute for either required named native completion witness.

The independent module pins the same Rattle, Fang and Fang UUID revisions
as its existing local record-codec and PostgreSQL records dependencies,
and the exact existing Fang PostgreSQL revision of the latter. The ordinary
[Fang-Atuin CI workflow](../../.github/workflows/ci.yml) reuses the existing
unprivileged native package job, with a separate response-specific scope
and test step. Changes to this package, its local record codec dependency
or that ordinary workflow trigger the response build and uncached native
test. The existing selector does not automatically cover a standalone
change to the PostgreSQL records package. Such a future dependency change
requires a fresh ordinary response build and native test before admitting
the composition; it must not rely on an earlier green response step.
The existing status-owner smoke selection and build/test step are
independently retained; its result is not evidence for this package, nor
vice versa. When both tests apply and the shared setup succeeded, the response
step runs independently of the status-owner test outcome. Failure of either
applicable step still fails the job. There is no new approval, identity check, repository write
authority, protected workflow change or expanded transport acceptance.

The response step builds the actual helper and existing codec library with
the pinned compiler, then runs its package test target without
cached test results, retries or sharding. A non-applicable response step
does not establish native evidence. Independent review of the exact source
and actual hosted proof/native result is required for the new composition.
The original typed response candidate (#63) and scoped page composition
[#64](https://github.com/hvckfy/Fang-Atuin/pull/64) are merged. The latter's
[ordinary hosted run 52217432492](https://github.com/hvckfy/Fang-Atuin/actions/runs/52217432492)
succeeded on exact head `bd40ff7a1194bec87db87da25a4821ca2f6420b4`.
These historical response/composition results do not verify the subsequent
upload extraction source or main-application integration.

## Bounded buffered upload extraction (source candidate)

The stock [record POST handler](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/record.rs)
keeps account authorization, the typed JSON upload, the configured record
size policy and database insertion as distinct responsibilities. The
companion `extract_upload` helper implements only the buffered record
document boundary. It receives an already admitted Fang Request, an
existing UUID codec, and explicit caller-owned `UploadLimits`. It grants
no account scope or authority and performs no selection, database operation,
record insertion, token handling, capability negotiation or HTTP status
mapping. The caller must implement those responsibilities separately.

The existing codec remains the sole typed record decoder, retaining its
field, UUID, batch, nesting and indexed document rules (including its
32 KiB ciphertext field cap and 128-record codec ceiling). The caller
selects a positive count ceiling up to 128 and an existing complete 2-byte
through 1 MiB RecordDocumentLimit; an empty upload remains valid. The
selected count is checked after the complete bounded typed decode, so a
malformed record can still produce its codec error instead of a selected
count error. No partial result, truncation or arbitrary body reformatting
occurs. This is not a stock error-status/precedence or unrestricted stock
record-size profile.

The [extractor](src/upload.rt) calls Fang's `Request::indexed_json` once and passes the admitted tree to `decode_tree`. Rejections keep their original categories without a second document parse.

| Input | Result |
|---|---|
| Invalid media, bytes, syntax or depth, including a malformed suffix after the index fills | `UploadError::Request` with Fang’s document error |
| Well-formed JSON exceeding 8,192 indexed values, counting the root array | `UploadError::Codec(RecordError::Document)` |
| A complete indexed array with more than 128 records | `UploadError::Codec(RecordError::BatchLimit)` |
| Valid typed records above the caller’s lower count limit | `UploadError::CountLimit` |

The sync handler maps extraction errors to HTTP 400. Transport admission may reject a request before the handler runs.

Five additional synthetic native witnesses use the existing ordinary target:
exact empty, one and 100 record documents; selected count refusal at 101,
explicit codec-ceiling admission at 128 and the distinct 129-record codec refusal; an exact byte ceiling
and one-byte-short refusal including a complete 64 KiB document; actual media,
document and typed field failures; and the pinned in-memory cap's fixed 413
before handler extraction. The private 204 responses are test assertions,
not stock route response policy. Existing response and scoped-page witnesses
stay unchanged. The in-memory transport caps bodies at 64 KiB; the helper's
explicit codec ceiling does not configure or increase the listener's
request-body budget, and no expanded HTTP upload wire support is claimed.
A fresh exact hosted proof/native result is required.

The [Stage 3 profile](../../docs/PROTOCOL.md#shared-package-integration) selects a limit of 100 records and 1 MiB per document. The pinned client sends a whole negotiated page and does not subdivide a rejected upload by bytes. Verification for this revision still requires multi-device sync, 100/100/1 pages, retries and separate count and byte refusals.

## Scoped upload preparation and existing write composition (source candidate)

The pinned stock record POST handler checks the byte length of
`EncryptedData::raw` before insertion. The [stock encrypted record type](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-common/src/encryption/paseto_v4.rs)
defines that field as a decoded Rust String, serialized as `data` with
the `raw` alias. The existing typed codec's `Record::ciphertext()` is
that same raw string's UTF-8 bytes after JSON unescaping, separate from
the key envelope and independently bounded complete HTTP document.
`UploadWriteProfile` requires the caller to choose an explicit effective
positive ciphertext ceiling no greater than the existing codec field cap
(32 KiB). It does not interpret stock's configurable maximum or its zero
(unlimited) semantics, read settings, enlarge the codec or claim parity
with stock's much larger default.

The two-stage interface keeps preparation outside the database owner:

- `prepare_scoped_upload` takes the caller's already authorized
  `WriteScope`, existing bounded request extractor, effective ciphertext
  allowance, independently reviewed reusable UUIDv7 source and sticky
  cancellation flag. It rejects the complete batch on cancellation,
  extraction or raw-record admission refusal before invoking the existing
  `prepare_record_write`; that producer checks internal IDs and owns the
  admitted records. Its own source failure or cancellation may consume
  source values, never returning a partial batch. No session or request borrow enters the returned
  `PreparedRecordWrite`. No identity or scope is constructed from input.
- After the caller obtains and exclusively controls the existing session
  or lease, `scoped_upload_response` supplies the exact prepared batch and
  caller's timeout/cancellation flag to the existing
  `add_prepared_records_scoped` operation. The fixed empty HTTP 200 success
  response is constructed before calling the transaction operation. Only
  the actual successful WriteReport is returned with that response; there
  is no fallible post-COMMIT construction or invented count. The stock
  handler returns `Ok(())`, and its pinned [Axum core 0.5.6 unit response](https://github.com/tokio-rs/axum/blob/axum-core-v0.5.6/axum-core/src/response/into_response.rs)
  is an empty default-success body. This is a source-level response shape,
  not verified stock wire metadata or live HTTP route parity.

The caller retains account/authorization and session ownership, including
the existing mandatory discard on Write(Finish) or Write(CommitUnknown).
There is no implicit release, reconnection, replay, new post-COMMIT
cancellation decision, or HTTP error-status mapping. Loss of a success
response does not establish a rolled-back transaction. The [sync service](../../cmd/store.rt)
samples a timestamp per row and calls `fang_uuid_random::generate_batch_at`.
Standalone users supply their own reviewed UUIDv7 source.

Three additional native test witnesses use the same ordinary package
target. They distinguish actual decoded ciphertext byte length from JSON
escaping and the separate envelope, validate whole-batch refusal before
internal IDs, and preserve extraction, cancellation and source-error
categories. The actual existing prepared-write operation is also called
through a startup-only synthetic pinned Session to witness the empty
batch's report and empty HTTP 200 response; any SQL write fails that
test, and a pre-cancelled batch retains the original error category.
The fixture is not a production UUID source, authenticator, real backend
or nonempty write/COMMIT witness. It neither replaces the existing real
PostgreSQL write evidence nor establishes a live route. No additional
dependency, workflow, provider or capability is introduced. Actual
current-source hosted proof/native checks and independent review remain
required.

The [migration plan](../../PLAN.md#shared-fang-packages) tracks fresh client and backend checks for the integrated executable, including both writer modes. Package fixtures alone cannot establish client parity.
