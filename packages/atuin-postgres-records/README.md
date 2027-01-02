# PostgreSQL typed record operations (optional, stage 2)

This module implements caller-authorized PostgreSQL reads, inserts and store resets for [Fang-Atuin #3](https://github.com/hvckfy/Fang-Atuin/issues/3). The [sync service](../../cmd/store.rt) supplies a database lease, session digest or authorized account scope, and internal IDs. The package uses the [typed record codec](../atuin-record-codec/README.md) and [pinned Fang PostgreSQL driver](MODULE.bazel). Schema migration, listener startup and credential verification stay with the caller.

## Exact reference contract and boundary

The stable upstream [PostgreSQL ordinal dialect and read methods](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs) selects by authenticated user, host, tag and inclusive start (absent defaults zero), orders by idx ascending and limits rows; status returns MAX(idx) per host/tag, not count. The [pinned PostgreSQL schema snapshot](../atuin-postgres-schema/README.md) is a separate narrow observation; neither that check nor these read functions authorize opening a real user's database. Deployment must independently establish exact schema semantics, authenticated transport and authorized identity. Quiesce schema changes around compatibility checks. A ReadScope can only represent a caller-trusted positive user ID; never construct it from HTTP input or treat this module as an authentication proof.

These functions use fixed statements, typed binds for user/tag/host/start/count, fully qualified public.store, and transaction-local pg_catalog search_path. For defense in depth, select user_id and verify it matches the supplied scope before returning any result; page rows must also match host/tag bytes and strict ascending idx at or beyond start. The [Fang #639 driver](https://github.com/hvckfy/Rattle-Fang/blob/cc2e5c4f753f58f32c789728b7b65cd43eabc81c/packages/fang-postgres/src/wire.rt) binds and returns 16-byte binary UUIDs (OID 2950). The status query retains the original byte ordering. Textual UUID input/output is available explicitly through the separate typed-record package's FangUuidCodec, using the merged native [Fang #474](https://github.com/hvckfy/Rattle-Fang/pull/474) codec pinned independently. The disposable read fixture checks a complete page roundtrip through that adapter. At exact UUID adapter head `942e1b4d`, [native/proof/independent JSON](https://github.com/hvckfy/Fang-Atuin/actions/runs/51544648592/job/159301675755) and [real PostgreSQL record/read/write/reset regression](https://github.com/hvckfy/Fang-Atuin/actions/runs/51544648559/job/159301675602) passed, including complete real database UUID-byte roundtrip; no routes, authentication, UUIDv7 generation or unchanged-client sync are established.

Each transaction-based read uses a caller-owned idle session, explicit repeatable-read/read-only snapshot, local search_path and row_security=off (fail closed when RLS would filter), and validates actual settings and InTransaction after commands. Always attempt rollback for synchronized open/failed states; recoverable BEGIN errors confirm or restore Idle; Finish denotes an unusable session the caller must discard. This is not a permanent transaction privilege or authorization guarantee. Exact selected column names/OIDs and field shapes are checked, existing legacy malformed/out-of-range/oversized records reject the whole result, and opaque data/envelope strings remain unchanged. No input values or database error details are retained in error types. Non-deterministic tag collations can match different byte strings; reject such a returned page rather than misassign a series. Real parity is only evaluated on the documented disposable default-collation profile.

## Session statements

The service uses `session_page` and `session_status` on a dedicated controlled lease. Both take the 32-byte digest of a session token, not an account, and read `sync_private.sessions` ([definition](../../docs/sync-role.sql)) and `public.store` in one statement and one snapshot. They return `None` without a live session. Register `SESSION_PAGE_SQL`, `SESSION_STATUS_SQL`, `SESSION_EMPTY_PAGE_SQL` and `SESSION_EMPTY_STATUS_SQL` as controlled reads. Both reads refuse a non-UTF8 database and active row security. The page statement compares the bytes of the tag and refuses a field over its limit. The encoder applies the document limit as rows arrive, so up to 100 bounded rows can be received before an oversized page is refused. An empty selection costs one more statement. In a snapshot of its own it tells a live session without matching rows from a missing one, and the read is repeated if rows have appeared in the meantime, at most twice.

For status, `query_each` lends each row to the decoder. Only the typed series and owned tags survive the callback. A malformed row does not stop the drain. The 129th row still rejects the entire result. After the final command tag and idle state, the decoder checks uniqueness in a single pass for ordered input and checks prior keys if order changes.

The standalone insert and reset functions share their cancellation, rollback and commit checks. They borrow an unpooled session. The sync service hands an owned lease to Fang for settlement and cleanup.

The [session-bound upload](#session-bound-sync-upload) takes the same digest.
Its first read checks the locked account, settings and internal record IDs.
A missing session or a different account causes a refusal and rollback.

## Stage 3 leased pages

`next_records_json_leased` takes a caller-authorized scope instead. It validates each borrowed row against the trusted scope, ordering and preflight byte budget and retains the typed payload only. The driver drains rejected rows. The caller must discard an uncertain session. Publication requires a matching column description, count, SELECT tag, byte total, strict rollback and successful bounded encoding. The disposable fixture compares results against the materialized API on the same connection.

## Provisional limits

- Original typed `next_records` page count 0 through 64, inclusive start 0 through i64::MAX. No silent reduction to a smaller page. The lower page cap bounds expected binary rows within the pinned driver's 4 MiB result budget when each record meets the typed codec's field limits. Larger legacy values can instead close the driver; discard if Finish.
- Status up to 128 distinct series for one user. Query +1 sentinel; reject over-limit whole status rather than silently drop series. Counts and tag/host values are checked again after decoding. Default status order is deterministic for the selected PG fixture, not a required JSON object ordering.
- Typed records can exceed an escaped JSON document limit when combined; the explicit encoded-page profile below bounds both raw page data and actual escaping without affecting the original typed read. HTTP page sizing/negotiation and CLI batching remain open. No benchmark or production latency claim: snapshot setup adds separate DB commands and is a correctness-first slice.

The read path does not insert, update or delete. The upstream insert uses an internal UUIDv7 separate from the client ID, within one transaction. The new explicitly scoped insert path below is a bounded slice; #3 remains open for full migration/constraint parity, account deletion, authenticated transport, auth and unmodified-client sync.

## Explicit encoded-page profile (stage-3 prerequisite)

The [upstream pinned router](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/router.rs#L111) advertises page size 100. Its [handler](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/record.rs#L78) accepts a u64 count and the [database method](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs#L437) passes it to the inclusive ordered limited read; it is not inherently clamped to 100. The new `JsonPageProfile::new(max_records,max_json_bytes)` is an explicit local subset: 1–100 count ceiling, requested count 0 through that ceiling, actual complete encoded limit 2–1,048,576 bytes. `next_records_json` returns the complete canonical bytes or a static error, never silently reduces the requested limit, retries or returns a partial page. The old 0–64 typed `next_records`, standard 64 KiB codec, status (128), batch writes/reset and independent package APIs are unchanged. The two record-consumer roots pin merged Fang [#486](https://github.com/hvckfy/Rattle-Fang/pull/486) `ce02a2768a4b208c9d12cc2560d5de4d9c35401e` for the exact explicit JSON API; the scoped read candidate below changes only this record reader's PostgreSQL driver override. Its HTTP/JSON and UUID pins stay unchanged. No change to the standalone root or secure startup dependency graph; unified service composition remains open.

The same caller-owned repeatable-read/read-only snapshot first requests only a fixed scalar summary of the exact selected row set (same five typed binds, inclusive WHERE, ORDER BY idx ASC and LIMIT): count, sum of the four text fields' UTF-8 byte lengths, existing per-field shape bounds and exact UTF8 server/client encoding. Empty count/rows are permitted. Widen each octet length before sum. Reject malformed metadata, wrong SELECT tag, oversized field, encoding mismatch, count or raw bytes above the selected profile before the payload SELECT. No speculative truncation. An admitted summary authorizes only the second exact same-snapshot query. Reuse the existing exact empty BEGIN/ROLLBACK command helpers and require acknowledged rollback/Idle cleanup (a wrong tag is Finish even with Idle); Finish still means discard, and a recoverable refusal returns Idle. Check actual row count, SELECT count, strict scoped tenant/host/tag/order and sum of validated actual text bytes equals that witness; invalid/changed shape rejects the entire page. The final Fang writer checks actual complete JSON escaping after rollback; a raw fit alone is insufficient. Encoding failure is separate from row/limit/session errors. This is not an SQL proof, unlimited result guarantee or proof for arbitrary collations or malicious peers.

The old pinned driver admits 1 MiB frames, aggregate 4 MiB per backend query and 1,024 rows; 100 records at all previous field maxima can exceed that aggregate. The explicit 1 MiB raw-text and 100-row ceilings plus conservatively bounded ordinary protocol/row overhead avoid such an ordinary oversized transfer; the driver remains the authority for unexpected frames/notices/transport failures. Per-field limits stay 1,024/1,024/32,768/8,192 bytes as in the codec. The preflight does not promise a PostgreSQL CPU/IO plan or bound arbitrary external schema behavior. The caller must enforce trusted schema/role and maintenance conditions. Upstream's default 1 GiB per ciphertext and unrestricted count/wire combinations are still unsupported: larger streaming values/driver admission and application HTTP limits would require separately designed verified generic capabilities. The existing HTTP default response cap is not altered by the new codec. Do not advertise capability 100 or claim an unmodified client can sync yet.

The four new functions across record codec/reader check explicit document admission, selected requested count, exact returned count and safe cumulative raw addition; they are production-linked scalar proofs, not PostgreSQL or complete JSON security theorems. New hosted gates include the existing plus new named dual-owner semantic mutation checks, equivalent/restored controls, exact no-fallback zero-axiom verdicts and real PG17.6 synthetic 64/65/100 pages, exact encoded fit/one-byte-short, inclusive tail, other tenant, raw aggregate refusal before payload (scripted peer verifies no extra Parse), escaped overflow, legacy field and UTF8 refusal, RLS/Idle restoration and independent complete-row-state digest. No route/auth/session/pool claim, no local builds or benchmark. Merged [#28](https://github.com/hvckfy/Fang-Atuin/pull/28), exact `e666bb70ac11614fa2dbf7924b3a4c6f4d30db3f`, passed [codec/proof/oracle](https://github.com/hvckfy/Fang-Atuin/actions/runs/51659395849) and [real PG17.6 read/write/reset](https://github.com/hvckfy/Fang-Atuin/actions/runs/51659395884), including 22 record-reader and eight codec proof-control cases. This historical result is separate from fresh scoped-read consumer verification.

The initial explicit-profile head `b2f11c499a16404c563217342e3d4863ece404ec` passed the codec [native/proof/oracle job](https://github.com/hvckfy/Fang-Atuin/actions/runs/51656514280/job/159675117202), all six exact verdict checks across codec and records, and all 30 named dual-owner mutation controls with equivalent/restored positives. The real [PostgreSQL job](https://github.com/hvckfy/Fang-Atuin/actions/runs/51656514272/job/159675116900) then failed at the fixture's attempted `SET client_encoding TO 'LATIN1'`: the existing [pinned driver's ParameterStatus admission](https://github.com/hvckfy/Rattle-Fang/blob/0fbff190e7d5467b26b9a2769f5cf5106a9a9961/packages/fang-postgres/src/wire.rt#L226-L232) rejects any non-UTF8 client encoding and retires the session. Previously completed page assertions do not make that run green. The corrected fixture requires that exact Protocol/closed-session behavior on a separate connection, with an independent valid UTF8 connection still Idle, and also checks a real disposable LATIN1-server/UTF8-client database with the original seed and a one-byte stored/two-byte UTF8 value. The latter must fail the application's metadata admission, retain the exact approved rollback and Idle, and preserve the independent synthetic-row digest. The scripted peer's encoding-false/no-payload control remains. No production, proof, limits, dependency or FFI changes; the exact corrected #28 results are linked above.

## Scoped read-only repository candidate (stage-3 prerequisite)

The following notes describe the earlier read-only integration. The [current writer](#strict-sync-lease-upload) and [current pins](MODULE.bazel) have since changed.

The independently pinned record reader now selects the existing merged Fang [#512](https://github.com/hvckfy/Rattle-Fang/pull/512), exact `193127579895f396ef7e106dc21645934f370add`, replacing only its previous `0fbff190e7d5467b26b9a2769f5cf5106a9a9961` PostgreSQL override. The record-codec and JSON/UUID pins, standalone/root HTTP, PostgreSQL schema/native-migrations and optional secure-startup six-module/provider pins remain byte-identical. No new dependency family, FFI, provider, schema or SQL statement is introduced. This is a separate read-only composition slice, not an actual secure listener change.

The original public `next_records`, `series_tails`, `next_records_json`, `add_records` and `reset_store` signatures and owner/session behavior remain unchanged. The new `next_records_scoped`, `series_tails_scoped` and `next_records_json_scoped` accept a borrowed `&mut S: fang_postgres::SessionOperations`: the actual caller-owned Session or its exclusive SessionLease, not the underlying socket or pool owner. They use the existing fixed SQL, typed bind, trusted-read scope, row/metadata/encoding checks, and 64/128/explicit 100 and 1 MiB bounds. `ScopedReadTimeout::from_millis` requires 1–60,000 whole milliseconds, proven by the new production-linked scalar comparison; it sets every individual database operation deadline, not a whole-page/total transaction limit or lease checkout deadline.

Strict exact command calls require terminal NoData, exact BEGIN with the isolation and access mode specified inline, InTransaction, and exact ROLLBACK with Idle. The settings SELECT applies transaction-local search_path and row_security via pg_catalog.set_config and checks the four effective values; only then read payload/status. A recoverable database failure in a synchronized open/failed state receives strict rollback, and a wrong/uncertain terminal acknowledgment never yields data. A pre-existing caller transaction is refused, not rolled back. `Error::Finish` or `JsonPageError::Read(Error::Finish)` requires the owner to discard/drop the session or lease **even if a driver reports Idle**; only the caller owns release and reset. The pinned strict decoder retires malformed transports, but a generic method-only scope cannot automatically destroy an arbitrary owner. No lease borrow escapes; typed rows and encoded bytes are owned after cleanup, with no credential work, KDF, asynchronous scheduling, automatic retry, reconnect or implicit release. The caller must not hold any lease across a CPU credential job. There is no general tenant/auth/collation or transaction proof beyond the already scoped scalar contracts and actual finite fixtures.

Hosted verification adds four actual native scripted-peer groups: timeout boundaries and fail-before-SQL, strict wrong-tag/zero-column RowDescription versus NoData, metadata refusal without payload and ordinary SQL error cleanup, output only after exact rollback, and a one-slot real SessionPool with actual failed repository rollback/closed lease remaining charged until disposal and replacement succeeds. The existing disposable PG17.6 fixture additionally instantiates the same generic function for a real direct Session and exclusive loopback test lease, checks exact old/direct/lease owned result equality, real 100-row JSON, tenant and field/byte refusals, RLS error rollback, session settings, saturation, release/reset and same PID reuse. An actual invalid-client-encoding query retires a separate leased transport; the repository rejects reuse, charge remains until drop, and a fresh backend PID returns correct data. These are isolated synthetic loopback tests, not actual TLS/SCRAM service composition or a production database. The independent database row digest remains unchanged.

All original 22 reader/write/reset/page bound mutations are retained; add four named timeout-bound dual-owner defects, one equivalent timeout comparison, exact separately counted `found 1 error` per actual production/test owner with a single terminal Exit 1 build-failure summary, and finite malformed log controls. Both equivalent comparisons and byte-restored original now require the successful theorem build and an uncached actual native reader test; mutation and positive source bytes are read back before and after the relevant action. The dedicated workflow retains existing verdict checks and additionally binds ten selected local source/proof/typing/contract/test/fixture verdict actions, actual unique compiler Genrule/source and core/Linux checked-logic/hash maker/input IDs from the pinned rules, all exact named/direct standard and package contract/interface inputs and same-producer side outputs, exact local AnTT selector-to-declared-source bijection (the library and real read-fixture theorem inherit the sole proof file; the plain harness and nonconsuming roles do not), restricted own-output selectors, no added axioms/no fallback, explicit absence of a declared native ledger and refusal of any unexpected ledger or symlink. Retain only sanitized checked relative IDs/paths and argument/source/graph hashes, never raw arguments/environment. No claim of whole repository, pool, PostgreSQL or cryptographic correctness. Fresh hosted results required.

At this stage, writes and resets still used the original standalone `Session<T>` paths. Ordinary `query("COMMIT", ...)` would bypass the lease's strict failed-COMMIT retirement. The [scoped write implementation](#scoped-writes-and-resets-stage-3-candidate) uses declared command tags, exact NoData status and explicit disposal. The retained service role has separate provider and backend checks.

## Proposed verification

The production page/status admission predicates have narrow scalar contracts; these do not prove SQL tenant isolation, transaction semantics or complete adapter correctness. Native unit cases cover typed UUID/column OID/name, exact integer and opaque text, tenant/host/tag/order, negative/legacy fields and finite limits, plus valid S/V/C/M scripted BEGIN/SET/rollback failures that confirm Idle or require discard without executing a record query. The earlier four read-bound mutations remain; all previous read/write/reset mutations plus the nine added page-profile mutations must reject both actual named theorem owners, with equivalent/restored positives and checked no-fallback zero-axiom native verdicts.

The [path-scoped hosted workflow](../../.github/workflows/postgres-records.yml) uses the already approved pinned PostgreSQL 17.6 disposable container, exact upstream source and the existing schema seed helper. All fixture writes are isolated to this CI test DB; the read fixture does not exercise the application write interface. Synthetic multi-user/host/tag/gap/MAX rows exercise actual binary UUID binding and output, positive/zero/inclusive/default pages, status MAX, quoted tag (no widening), case-sensitive labels, invalid bounds, status cap+1, oversized legacy/negative data refusal, RLS refusal, transaction state and restoration of caller settings. No local builds/tests. The read slice is not full original server, real client or DB schema compatibility.


## Historical read evidence

The exact initial read candidate b79b4e3aaae1fbc989967d7de5569e82485590ed passed [hosted PostgreSQL run 51489066615](https://github.com/hvckfy/Fang-Atuin/actions/runs/51489066615/job/159120071578) on pinned Rattle and disposable PG17.6: native read_test (seven functions), four named proof mutation rejections and successful restored build, 22 upstream schema migration transactions, five synthetic users, nine fixed and 129 additional series records, and five real exact/overflow/legacy/RLS/restore fixture invocations. [Ordinary run 51489066536](https://github.com/hvckfy/Fang-Atuin/actions/runs/51489066536) verified health proof/unit/loopback and the four harness tests without a performance benchmark. This is historical exact-head evidence, not proof of the new write slice. Historically, the two optional PostgreSQL consumer module overrides selected merged [Fang #469](https://github.com/hvckfy/Rattle-Fang/pull/469), commit `0fbff190e7d5467b26b9a2769f5cf5106a9a9961`; the Fang HTTP/JSON and UUID pins stayed unchanged in that historical slice. The new driver requires admitted ErrorResponse fields and complete synchronized ReadyForQuery before reuse; fatal/malformed exchanges close the session. Fresh exact consumer verification is required; the secure transport/provider, migration, role, auth, pool and deployment gates remain separate.

## Explicit bounded inserts

The upstream [ordinal SQL insert and atomic batch](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs) uses a separate internal UUIDv7 per row and broad ON CONFLICT DO NOTHING. This narrowed profile uses ON CONFLICT (user_id,host,tag,idx) DO NOTHING for series idempotency, leaving the first stored client ID and payload unchanged. Unlike upstream's broader abnormal conflict suppression, a visible accidental internal UUID primary-key collision rejects the batch, including if its series tuple would otherwise be an idempotent duplicate; an actual concurrent conflicting insert also fails at the primary key. Pre/post duplicate visibility checks do not reserve an unused skipped ID or prove global uniqueness against external writers. The insert interface does not update or delete records, migrate or retry; the separately authorized reset API below is a different operation. This deliberate abnormal-path difference is not complete upstream equivalence.

- WriteScope is a caller-trusted positive user ID plus a separate required authorization decision by the application; it is not an authentication proof. Never construct from request-submitted identity. The caller also establishes transport security and independently reviewed existing schema/constraints.
- Supply an `InternalUuidV7Source`. The [sync worker](../../cmd/store.rt) takes one Unix millisecond timestamp per record. It uses `fang_uuid_random::generate_at` for a single record and `generate_batch_at` for larger batches. An empty batch takes no entropy. For a nonempty batch Fang validates all timestamps before one provider call. The record package checks UUIDv7 and RFC variant through `Uuid::version` and rejects repeated IDs before BEGIN. Group collision checks bind one PostgreSQL UUID array with canonical 36-byte spellings from `Uuid::format`. The four hyphens per UUID change only this internal parameter. Database collision checks are still required.
- Explicit single READ COMMITTED, READ WRITE transaction, transaction-local pg_catalog search_path and row_security=off, check actual settings. All values are binary typed parameters. PostgreSQL native UUID conversion from exactly 16 typed bytes avoids a second text codec; the record codec reuses FangUuidCodec for textual UUID roundtrips. The UUID generator and wire route require separate verification. Reject unexpected command shape; INSERT 0 1 counts inserted, INSERT 0 0 counts series duplicate after collision controls. All records succeed/skip or roll back, no returned partial report. An empty batch is a no-op on an idle caller session if cancellation is not observed; if the flag is set at an explicit check it returns Cancelled even for an empty batch.
- The caller-owned atomic cancellation flag is checked before accepting each ID from the source, before BEGIN, between SQL operations and immediately before COMMIT. Cancellation observed at an explicit check before COMMIT rolls back synchronized open state. These checks are not atomic with the subsequent COMMIT send: if the flag changes after the last check, COMMIT may proceed. It cannot interrupt an in-flight call, impose a total transaction wall-clock limit, or guarantee rollback after COMMIT has begun. Each underlying driver call is bounded by the caller's existing per-operation deadline. Verify exact BEGIN, ROLLBACK and COMMIT command tags, empty rows/columns and expected transaction status; a wrong tag is not successful completion. A failed/closed or mismatched rollback is Finish; a failed/unsynchronized or mismatched COMMIT is always CommitUnknown, even if a cleanup rollback succeeds or Idle was observed. Discard those sessions and only reconcile/retry through a separately designed idempotency layer. Never auto-replay.
- The correctness-first path adds round trips for explicit settings, collision checks and individual inserts; no speed claim. Later optimization must preserve the abnormal collision, atomicity, scope, cancellation and commit-uncertainty contract.

The added native scalar proof is exactly the write-count comparison, not a proof of UUID randomness, database atomicity, auth or full parity. Proposed additional native tests exercise exact UUID shape, uniqueness, fail-before-BEGIN, cancel before and during a scripted transaction, SQL command tags including wrong BEGIN/ROLLBACK/COMMIT tags, rollback/error and EOF/SQLSTATE after COMMIT. Two new isolated write-count mutations must fail the exact theorem, alongside existing read mutations. The proposed isolated PG17.6 writer fixture uses the existing seeded test database, synthetic users and fixture-only fixed UUIDv7 values. It witnesses duplicate changed payload/client ID preservation, tenant separation, preallocation source/cancellation failure, second-row internal-ID collision and second-row actual CHECK error with no first-row commit, RLS refusal, restored session settings and independent psql row-count/internal-ID/data checks. The same read fixture continues to run. This does not grant use with real credentials, production data or actual original CLI; see the exact historical write evidence below; no benchmark.


## Historical insert evidence

The exact initial writer candidate 2f5b390a3bed083a894823e1330d6628457612ac passed [hosted PostgreSQL run 51493381429](https://github.com/hvckfy/Fang-Atuin/actions/runs/51493381429/job/159134411219): pinned compiler, proof-enabled build, 15 native read/write test functions, six named mutation rejections and successful byte-restored build. The real PG17.6 fixture passed tenant-conflict first-payload preservation, second-row internal ID collision and real CHECK rollback, source/cancel/RLS refusal, restored session settings and independent psql count/internal v7/client ID/data hex checks. [Ordinary run 51493381479](https://github.com/hvckfy/Fang-Atuin/actions/runs/51493381479) verified health proof/unit/loopback and four harness tests, no benchmark. Historical evidence is for that exact head only; it does not supply the actual reusable UUIDv7 generator or establish full write/client/deployment parity.

## Explicit record-store reset

The stable upstream [store DELETE handler](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/store.rs) resolves identity through UserAuth and delegates to [the PostgreSQL ordinal DELETE FROM store WHERE user_id = $1](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs). The handler returns empty success. The separate account-deletion method deletes sessions, history, store and user in one transaction; its auth/password lifecycle is not implemented here.

- StoreResetScope is explicitly separate from read and write scopes. A caller must establish the user's identity and a specific authorization decision allowing destructive store reset; never create it from submitted identity, infer permission from upload access or expose this function through HTTP yet. No connection constructor, migration or actual production-data use.
- Use only fixed DELETE FROM public.store WHERE user_id = $1 with a typed bound positive caller-authorized user ID. Reuse the existing explicitly checked RC/RW transaction, transaction-local pg_catalog search_path and row_security=off, exact BEGIN/COMMIT/ROLLBACK acknowledgments and failure semantics. Only the store is mutated; sessions, history and user/account records are not deleted by this statement. This scope assumes the separately verified trusted schema with no unexpected delete triggers/cascades; the present limited catalog witness is not full constraint or deployment authorization.
- Return an internal exact DELETE row count only after acknowledged COMMIT: require no rows/columns, exact uppercase DELETE prefix plus one space and canonical unsigned decimal with 1–20 ASCII digits, no leading zero except zero itself, exact u64 conversion. No float, truncation, raw result disclosure or silently accepted malformed command. The eventual HTTP route must not expose this count unless independently specified by protocol. The new scalar contracts prove length, zero-prefix rule and ASCII digit range of the production guard; actual standard-library overflow conversion and command/result shape are covered by native controls, not claimed end-to-end proofs.
- One actual DELETE and one transaction, never silently batch/partially clear. Repeated reset on an unchanged, now-empty store succeeds with count zero. Concurrent subsequent uploads can re-populate the store, as with the upstream statement; reset is not an exclusive global barrier. The operation has no artificial row-count cap that would leave a partial store; the existing caller-controlled driver per-operation deadline applies, but there is no total transaction time guarantee.
- Caller-owned cooperative cancellation is observed at explicit checks; before sending COMMIT it rolls back synchronized open state, not an atomic race with the subsequent send. An in-flight query cannot be interrupted by this flag. Failure to complete rollback is Finish/discard, a failed/unsynchronized/mismatched COMMIT is CommitUnknown/discard, never automatic replay. On an existing caller transaction the function refuses without changing it.

## Reset verification and remaining data gates

Proposed native controls reject incorrect command, count shape/overflow, leading zeros/extra fields/rows and exercise actual scripted transaction sequences: success, malformed DELETE acknowledgment rolls back, cancellation observed after DELETE rolls back without COMMIT, EOF after COMMIT sends no replay. Seven new planted mutations of the exact production canonical-count shape predicates must fail their named proofs, alongside existing read/write mutations. Independently seed two synthetic tenants in the already approved disposable PG17.6 database: three target store records across hosts/tags, one other-tenant record, two account/history/session records. Witness pre-cancel no effects, actual temporary trigger failure rollback, low-privilege RLS refusal, then reset count three and repeat zero, other tenant and metadata intact. Independent psql checks before/after and caller transaction/session settings verify effects; the temporary trigger and role are dropped and the whole isolated DB removed. No local builds/tests or benchmark.

The exact reset candidate `51ac7f60` passed [hosted PostgreSQL attempt 2](https://github.com/hvckfy/Fang-Atuin/actions/runs/51497255743/job/159176377969): proof build, native 18 test functions, 13 named proof mutation rejections/restored build, disposable tenant isolation, exact count three/repeat zero, pre-cancel, trigger rollback, RLS refusal and psql account/history/session/other-tenant preservation. [Ordinary CI](https://github.com/hvckfy/Fang-Atuin/actions/runs/51497255780) also passed. The first attempt was cancelled with unavailable logs; no proof failure or source change observed. This is only exact historical reset evidence.

The exact [store schema](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/postgres/migrations/20231202170508_create-store.sql) has an internal UUID primary key, client/host UUIDs, BIGINT counters and user_id, opaque text, and created_at default; [record_uniq](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/postgres/migrations/20231203124112_create-store-idx.sql) is the user/host/tag/idx unique index. It does not declare a store user FK or nonnegative idx CHECK; the application must not substitute a database-generated authorization decision. Final upstream migrations [drop the index cache](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/postgres/migrations/20260827000000_drop-store-idx-cache.sql) and [the historical count trigger/function/table](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/postgres/migrations/20260828000000_drop-history-count-trigger.sql); no obsolete cache cleanup is added. Full actual schema constraints, defaults, indexes/collation, triggers/foreign-key expectations and historical SQLx migration execution/upgrade compatibility (including reusable [Fang #385](https://github.com/hvckfy/Rattle-Fang/issues/385), [#443](https://github.com/hvckfy/Rattle-Fang/pull/443) migration tooling, beyond its additive profile) remain separate acceptance gates. The reusable textual UUID adapter is verified for the narrow #21 profile described above. Broader #464 requirements, exact hardened-driver consumer and secure-transport deployment revalidation, actual UUIDv7 generation #470, authentication, account deletion, unchanged-client sync and deployment parity are still open. Do not treat #3 as complete.

## Hardened driver consumer controls

The new scripted consumer fixtures admit ordinary synchronized ERROR plus exact rollback after the actual series-read and reset queries, and reject fatal or malformed responses even with a subsequent fake Idle. The actual INSERT or DELETE fatal response must return Finish with the driver closed. A lost/fatal COMMIT after the reset must return CommitUnknown, not successful deletion or rollback evidence. Follow-up attempts on the closed session must be rejected without additional SQL or UUID allocation. The scripted Parse SQL allowlist rejects extra writes; the test-only completion observer requires startup plus the complete expected command list, including the actual failing command (fatal INSERT: seven SQL writes plus startup, fatal read/DELETE: six plus startup, fatal COMMIT: seven plus startup; recoverable read/DELETE: seven SQL writes plus startup). This witnesses exact emitted Parse SQL, not the Bind bytes, which remain covered by actual typed disposable PG17.6 controls. The existing real integration and proof/mutation controls remain required; no production path, limits or default dependencies changed. This does not claim cryptographic transport or full driver/application correctness. No benchmark.


## Scoped writes and resets (stage 3 candidate)

The caller supplies a single-use `PreparedRecordWrite` with an authorized scope, typed records and internal IDs. Standalone callers can prepare the batch before checkout. The sync service already holds the lease used for authorization and prepares the batch before BEGIN. The batch retains no database connection or credential. The borrowed adapters apply `ScopedWriteTimeout` per operation. The managed adapters use it as one budget from BEGIN through COMMIT (1–60,000 ms).

The live service consumes one lease with [`settle_records_session`](src/write.rt)
or [`settle_store_reset`](src/reset.rt). The account lock covers the full call.
The scoped writer combines BEGIN with one registered read. The strict
writer starts separately and sets local policy in its SELECT. Reset always
selects a strict transaction. Empty uploads recheck the session under the
lock and skip this API. A missing session can return a healthy connection
after rollback. Internal errors force retirement. The service preserves
an acknowledged commit even when pool cleanup fails.

The [HTTP response package](../atuin-record-http-response/src/upload_write.rt)
still takes a borrowed session. Its caller owns disposal and can inspect
the session after the operation. The standalone adapters also work without
a pool. Replacing these APIs with a consuming lease would change their
ownership, time limits and error contracts.

The scoped writer preserves the existing SQL and binds, including explicit
series conflict DO NOTHING, before/after visible internal-ID collision
checks and first-payload-wins behavior. The separately authorized reset
executes only the fixed single-user DELETE. Both use the merged [Fang #522](https://github.com/hvckfy/Rattle-Fang/pull/522)
strict counted DML method (genuine NoData, canonical selected row count,
complete ReadyForQuery) and exact BEGIN/ROLLBACK/COMMIT commands with the same combined settings check as scoped reads, using read committed and read write. No
intermediate report is returned. The checked write partition relates the
two result counters to the same admitted finite batch. Cancellation is
cooperative at explicit checks; it does not interrupt an in-flight call
or force an already-started COMMIT to roll back. Never automatically replay.
Discard the owner on Finish or CommitUnknown even if a direct session
reports Idle; a concrete pooled owner remains charged until disposed.

The earlier scoped write candidate used the merged Fang #522 commit
`ba9374a4cc07d65de61f8b5d3fa1ba6a73e1d8b8` (tree `474640d90b3fd87a8463c6fb48fe722f437591c9`).
That earlier candidate kept the core and UUID pins unchanged. Its driver
and the merged driver had identical contents for all 32 tracked package
files. The [record workflow for 016f1be](https://github.com/hvckfy/Fang-Atuin/actions/runs/53214909755)
covers native tests, proof and mutation checks, graph verification,
an independent consumer and disposable PostgreSQL fixtures.


### Lost commit acknowledgement

The [writer fixture](tests/write_backend.rt) exercises the service's
`settle_records_session` with both strict and scoped writers. Both
use the same process-lifetime SQL lists as the ordinary session tests.
The test transport reads a successful COMMIT and idle confirmation from the
disposable PostgreSQL server, then drops the reply before Fang sees it.
The adapter must report `CommitUnknown`, retire the session, omit the
success stage and avoid reconnecting. An explicit checkout must open a
fresh connection and find the committed row. The fixture owner removes
only that row.

The [reset tests](src/write_tests.rt) call `settle_store_reset` with a
scripted PostgreSQL peer. They end the reply before the first byte or
after CommandComplete but before ReadyForQuery. Neither case may publish
a deletion count, send another command or retry the transaction.
The hosted record workflow runs the reset tests in the native harness and
the upload cases in the disposable PostgreSQL writer fixture.

### Pending expanded evidence

The private hosted-only fixture changes add a transparent test observer
that forwards the concrete Session/SessionLease methods unchanged,
recording only fixed operation stages, method kind, SQLSTATE, count and
post-operation state. The synthetic CHECK gate must witness the first
actual INSERT count1 and second actual INSERT SQLSTATE 23514, followed by
exact ROLLBACK/Idle and independent no-row check. The RLS gate must fail at
the actual collision SELECT (42501), and RESET must fail at the actual
DELETE (42501 for RLS; P0001 for the synthetic trigger), never an earlier
setup failure. No external sequence, persistent counter or production side
effect is needed. Additional scripted peer cases distinguish ordinary
synchronized error + exact rollback from malformed/truncated cleanup,
and exact declared COMMIT error from acknowledged success.

The concurrency fixture uses two independent concrete pooled sessions,
prepared owners before checkout, each transaction reaching the same
series INSERT before either is forwarded, a finite barrier, one count1
and one count0, and an independent durable synthetic row check. This
witnesses that selected controlled conflict, not general concurrency
fairness/liveness, authentication or performance.

The hosted graph is extended from the existing 10 local claims to 16,
adding write/reset and external prepared-consumer theorem/verdict roles,
their actual source/interface/contract and exact shared proof producers,
and all five exact native publication links. The actual published regular
files must byte-match their native verdicts; retain scrubbed graph plus
initial/restored hashes. The independent consumer exercises the public
move-only owner; six isolated source mutations target double consume,
move-as-copy, private records/scope/IDs and the Clone bound with exact
compiler diagnostics, source span, owned action, counted footer and
terminal build failure. Positive, equivalent and pristine restored builds
are required; no mutated executable is run. Existing read, legacy
fixtures and scalar proof gates remain. The original controls targeted Fang
#522. See the [v0.3.0 verification inventory](../../PLAN.md#shared-package-verification).


### Exact proof-graph closure and diagnostic envelopes (pending)

The reviewed candidate additionally binds all 41/42 named pinned logic
roots to all 1749/1759 source artifact IDs, the four exact ordered hash
shell stages and both exact checked-logic compiler shells. Every selected
local proof has a complete declared input/output and flag inventory; the
five native verdicts bind the full ordered 13 theorem/body producer
pairs, including the seven standard crates, PostgreSQL, Fang, UUID,
record codec, exact repository face and program. The native source faces
bind the exact pinned source and direct interface/codegen inputs. Existing
external contract and theorem producers are tied to the same complete
checked logical roots; this is declared pinned-artifact and selected
producer evidence, not a recursive proof of the compiler, cryptography,
kernel or all upstream dependency semantics. The checked publication
producer and regular file byte comparisons are retained.

The ownership and scalar mutation diagnostic parsers additionally reject
unattributed fatal/error/count diagnostics with Bazel-style progress
prefixes while permitting marked source excerpts. All new corruption
cases require the actual hosted finite gate and fresh exact proof/native
run; no execution or result is asserted here. CI independently checks the exact Fang commit and tree, then verifies each
of the 32 tracked PostgreSQL package blobs in the actual configured Bazel
external source directory against that Git tree. The retained source
inventory contains only relative paths, modes and Git object IDs. This is
source provenance, not a proof of the compiler or execution results.


The external maker check is also fail-closed on proof selection. Only the
pinned standard theorem's exact sliced flag and exact known unproved
module list are admitted (not in contracts and not in optional packages).
The four external unsliced optional packages additionally bind their
actual own theorem producer, fixed own and dependency contract
primaries/below/records, exact pinned local proof/source/direct interface
inputs, and complete typing consumer inventory of own theorem plus
dependency contract/layout pairs. Correlated loss or substitution of
these bindings, and extra unproved/sliced flags, have targeted hosted
negative controls. The compiler producer remains explicitly a checked
identity and declared pinned source association, not a reconstruction or
proof of its bootstrap or recursive dependency correctness. Fresh hosted
execution is still required.


The selected external production contract and theorem makers also refuse
unexpected test selection, crate features/environment/edition, disabled
debug assertions and processor conditions in both separated and equal
flag spellings. The pinned standard theorem's checked exception list is
unchanged. These conditions are absent from the actual pinned dependency
BUILDs. The diagnostic controls preserve the exact declared contract
producer and checked-logic association; they do not constitute a
recursive contract-source or compiler-bootstrap audit.

### Ordinary Stage 3 record-page composition candidate

A separate fixture-only phase after the original PostgreSQL fixtures proposes
201 small synthetic records on the existing disposable loopback PG17.6
backend. It composes the already merged decoded next-query profile with the
existing direct and scoped encoded page calls and the actual record codec:
100/100/1 records for explicit starts 0, 100 and 200, then an independent
empty-tail read at 201. This checks exact order and every typed field, exact
direct/scoped byte equality and exact equality to the record codec's canonical
re-encoding of each decoded page. Each
single-record canonical encoding must fit the documented 10,484-byte object
ceiling (100 objects plus brackets/commas fit within 1 MiB); the actual page
length must equal the sum of those object lengths and delimiters. All
original fixture commands remain; the existing independent snapshot of
selected expanded-page store rows for the two fixed fixture users must remain
unchanged across the separate read-only phase. It does not cover all store
or fixture rows.

The existing 100-count and explicit 1 MiB profile and original 64-row/64 KiB
defaults are unchanged. No new production runtime path, application write operation,
authentication, user authority, capability, HTTP route, client protocol or
dependency is added. Only the disposable fixture seeds synthetic rows.
This is package composition, not the unchanged stock client's actual 201
encrypted-record workload, comparison or Stage 3 benchmark. Stock-to-Fang
integration and issues #2, #3 and #7 remain open. Fresh independent source
review and exact hosted package verification are required; no new result is
claimed.

### Single-statement read candidate

`CONTROLLED_PAGE_SQL` and `CONTROLLED_STATUS_SQL` were the first single-statement readers of the unified server. The [session statements](#session-statements) replace them. Both required an idle single-principal lease and rejected active RLS. A bounded CTE supplied page metadata and rows from the same statement snapshot. The session statements are compared with the [existing readers](#stage-3-leased-pages) on disposable PostgreSQL, including denial, overflow and lease reuse across tenants. See [Stage 3](../../docs/STAGE3.md#session-checks-inside-the-statements).

### Session-bound sync upload

For nonempty uploads the [service](../../cmd/store.rt) passes the idle
lease, prepared batch and session digest to `settle_records_session`.
It holds the account lock until the driver finishes the transaction and
disposes of the lease. An empty upload repeats authorization under the
lock and skips the transaction.

| Writer | Required configuration | Start of transaction |
|---|---|---|
| `SessionWriter::Strict` | Ordinary strict write lease | Send BEGIN separately, then set the local search path and row security and verify settings, session and IDs |
| `SessionWriter::Scoped` | Dedicated audited role and scoped inserts | Send BEGIN and the registered read in one exchange to verify role defaults, session and IDs |

Register `SCOPED_FIRST_ID_SQL`, `SCOPED_BATCH_SQL`, `COLLISION_SQL` and
`GROUP_IDS_SQL` as scoped reads and only `INSERT_SQL` for inserts.
The lease must be idle at entry. All IDs are checked before the first
insert. Any skipped IDs are checked again before commit. The service
accepts a session refusal only after confirmed rollback and cleanup.
The driver retires the connection on internal failure or an uncertain
commit. See [lost commit acknowledgement](#lost-commit-acknowledgement).

For callers retaining a mutable lease, `add_prepared_records_session`
keeps BEGIN and the read separate, accepts a caller-authorized empty
batch and leaves lease disposal to the caller. The
[fixture](tests/write_backend.rt) checks refusal, expiry, future sessions,
duplicate batches through 128 records, rollback, cancellation and reset
counts. The service admits up to 100 records.

### Strict sync lease upload

Use `add_prepared_records_leased` only on the pinned store schema.
The strict BEGIN is unchanged. The first statement combines the four
verified settings with one qualified collision lookup, explicitly
refusing active RLS. All other ID probes use bound parameters.
The driver counts each INSERT inside the same explicit transaction.
Batches use `execute_many_in_transaction` with up to 100 parameter sets
and 1 MiB of text per group. Zero counts require a
second collision check. Cancellation is cooperative between exchanges
and before COMMIT. Use the existing scoped operation when per-row
round trips are required. Discard on Finish or CommitUnknown, never
retry automatically. Strict DISCARD ALL still applies after success.

For the opt-in dedicated role only, `add_prepared_records_cached` uses
`SCOPED_FIRST_ID_SQL` to verify preconfigured settings without mutating
them. Register that probe, `COLLISION_SQL` and `GROUP_IDS_SQL` as reads,
and `INSERT_SQL` as the only scoped insert. Keep reset on a strict lease.
Both upload modes share the same batch, cancellation, conflict, rollback
and unknown-commit handling.

The [disposable writer fixture](tests/write_backend.rt) checks the one-slot
pool counters after session refusals, internal ID collisions, and cancellation
after a batch containing both a duplicate and a new row. It checks the
replacement session and queries the table for the cancelled row.
