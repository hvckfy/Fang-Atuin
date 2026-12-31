# Typed record JSON (optional, stage 2)

This independently versioned module is the next application-specific slice of [Fang-Atuin #3](https://github.com/hvckfy/Fang-Atuin/issues/3). It uses the already pinned Fang JSON tree and writer, not a second JSON implementation. It does not open a database, perform record writes, implement a second UUID parser, register HTTP routes, authenticate requests, or implement encryption. The root health executable does not depend on it.

## Reference semantics

Compatibility target: [Atuin v18.29.0, d57805f7](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc). The [record handler](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/record.rs) accepts an array; [record types](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/mod.rs), [tag](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/tag.rs) and [version](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/version.rs) preserve arbitrary historical strings. The [encrypted data wire contract](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-common/src/encryption/paseto_v4.rs) accepts historical aliases and emits canonical fields. Application behavior:

- Index and timestamp are exact nonnegative signed BIGINT-compatible integers; no conversion through floating point. Upstream declares u64, but PostgreSQL stores signed values; larger values or alternate numeric spellings are rejected in this profile rather than truncated. HTTP status parity is not implemented.
- Ignore historical input host name; emit an empty string. Preserve tag/version exactly, including case, unknown values and Unicode.
- Decode nested ciphertext via data or raw and envelope via content_encryption_key or cek. Both spellings together, duplicate known keys (including escaped spellings), nulls, missing or wrong-type fields are rejected, not silently prioritized. Output uses canonical names. Unknown fields are ignored. Payload and envelope are opaque strings; empty is valid, including for upstream plaintext packfile manifests. No decrypt, re-encrypt or JSON interpretation of the envelope. Valid UTF-8 bytes are not normalized. NUL is rejected for PostgreSQL text compatibility.
- The typed record owns 16-byte binary IDs and opaque byte strings; accessor API is read-only and no Debug implementation prints submitted values. Error categories contain only static field tags; no input values or submitted field names. Decode and encode return a complete batch or an error, never a partial batch/document.

## UUID dependency boundary

The public `UuidCodec` interface remains an explicit caller trust boundary. The reusable `FangUuidCodec` implementation delegates directly to the optional [Fang UUID module](https://github.com/hvckfy/Rattle-Fang/tree/e2577c1e10220dd829b68f4d5c889ea4f6fe5eea/packages/fang-uuid), independently pinned at its merged codec commit `e2577c1e10220dd829b68f4d5c889ea4f6fe5eea`. It calls `Uuid::parse_compatible`, preserving all 16 network-order bytes, and `Uuid::from_bytes(...).format()` for canonical output. No grammar, version/variant filtering, generation or random fallback is added in the application. The optional record-codec and PostgreSQL record-consumer roots now select exact merged Fang [#486](https://github.com/hvckfy/Rattle-Fang/pull/486) `ce02a2768a4b208c9d12cc2560d5de4d9c35401e` for the explicit `JsonLimits` writer/tree API; the old standalone HTTP root stays at `c5d498f`. The UUID module and pinned Rattle standard library are unchanged. The Fang root's dependency declaration and ordinary default JSON limit are unchanged. The separate PostgreSQL consumer module pins the hardened driver independently.

The upstream [Cargo.lock](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/Cargo.lock) resolves uuid 1.26.1; its [parser](https://github.com/uuid-rs/uuid/blob/9f927126c89892ddfed6cd2f92df16852f3f9aa6/src/parser.rs) accepts simple 32, hyphenated 36, braced 38 and lowercase urn:uuid prefixed 45 byte spellings, case-insensitive hex; [human-readable serde](https://github.com/uuid-rs/uuid/blob/9f927126c89892ddfed6cd2f92df16852f3f9aa6/src/external/serde_support.rs) expects a string. The application forwards only these candidate lengths and retains resulting bytes. The two fixed test identities and their hard-coded spellings remain fixture-only controls, never a production fallback; the actual optional adapter accepts other valid identities, nil and all-one values without rewriting bits.

```rust
use atuin_record_codec::{decode, encode, FangUuidCodec};

let records = decode(document, &FangUuidCodec)?;
let canonical = encode(&records, &FangUuidCodec)?;
```

The generic UUID grammar, fixed-array conversion and roundtrip obligations are implemented in that dependency, not a new Atuin theorem. The merged [Fang #474](https://github.com/hvckfy/Rattle-Fang/pull/474) has its own hosted native proof, independent consumer and negative-control evidence. At exact UUID adapter head `942e1b4d`, [native/proof/independent JSON](https://github.com/hvckfy/Fang-Atuin/actions/runs/51544648592/job/159301675755) and [real PostgreSQL record/read/write/reset regression](https://github.com/hvckfy/Fang-Atuin/actions/runs/51544648559/job/159301675602) passed, including complete real database UUID-byte roundtrip; no routes, authentication, UUIDv7 generation or unchanged-client sync are established. Actual HTTP route, authenticated sync and UUIDv7 generation remain separate gates; [Fang #470](https://github.com/hvckfy/Rattle-Fang/issues/470) must supply generation before a deployment path is connected.

## Provisional limits

| Resource | Current profile |
|---|---:|
| Whole JSON input or escaped output (standard `decode` / `encode`) | 65,536 bytes |
| Opt-in `RecordDocumentLimit` complete input or escaped output | 2–1,048,576 bytes inclusive |
| Records per batch | 128 |
| Decoded tag or version, each | 1,024 bytes |
| Decoded ciphertext string | 32,768 bytes |
| Decoded CEK envelope string | 8,192 bytes |
| Indexed JSON parser | Fang's pinned 8,192 values and depth 32 |

The limits are an explicit initial safe subset, not upstream's default 1 GiB per-record setting, CLI batch/page-size claim, or readiness for deployment. Input and output limits are separate: canonical escaping/field expansion can make encoding a valid typed batch fail; future storage paging and HTTP sizing must account for actual encoded bytes. No unbounded allocations, implicit downcast, normalization, or silent limit bypass. PostgreSQL driver bind/row limits, upstream size checks, transaction and actual workload compatibility remain separate acceptance gates.

## Explicit expanded document ceiling

Construct `RecordDocumentLimit::new(max_bytes)` to opt in to an exact 2-byte through 1 MiB complete document budget. Decoding uses Fang JsonTree. Encoding writes the fixed record shape into one bounded page buffer. Printable ASCII without quotes or backslashes goes in directly. Other values use Fang quote_json_string_with_limits. The previous nested writer remains a byte-level test oracle. No duplicated JSON escaper or post-hoc output trimming. The page writer enforces actual keys, quotes, delimiters, escaping and closing bytes before appends, and the application verifies complete bytes; one byte too large returns a whole-document error. The standard APIs stay at 64 KiB. Existing 128 records, per-field lengths, indexed-value/depth and signed BIGINT/UUID/alias rules stay unchanged. This package-level codec supports profiles such as 100 small records while refusing oversized or highly escaped pages; it does not open a route or change the Fang HTTP parser/response cap.

## JsonBuffer adoption witness (#74 / Fang #672)

The existing specialized owned page writer remains the production encoder.
The [ordinary test source](src/tests.rt) adds a separate, test-only
`buffer_reference_encode` using the pinned public Fang `JsonBuffer`,
the actual typed `Record` and `FangUuidCodec`. It keeps the same field
order, nested host and data objects, signed integer values, UUID spelling,
complete document budget and the existing owned-page capacity estimate
`2 + sum(256 + four text lengths)` clamped by the selected limit. No raw
JSON or caller-supplied classification is used.

The existing page test invokes the witness for a shared empty-array
control and one/100-record plain and escaped valid UTF-8 profiles. Each
nonempty cell compares actual `PageWriter`, `JsonBuffer` and the
preserved nested `JsonWriter` oracle under the same 1 MiB budget and
exact encoded length, with one-byte-short rejection. The 100-record
profiles exceed the standard 64 KiB budget; both actual owned writer
and generic witness must refuse that budget. An independent one-record
literal with empty text fields verifies the complete wire order. All
inputs are synthetic admitted records; invalid raw input handling stays
in the existing record codec tests, not in this typed serialization
witness. No new test declaration or workflow is introduced. Fresh hosted
evidence remains pending.

This is different from Fang's [representative page diagnostic (#678)](https://github.com/hvckfy/Rattle-Fang/blob/4fc252f1f62ca2c49ca06762841a72f6fb838104/benchmarks/json-page/README.md):
that fixed writer intentionally omits actual Atuin UUID conversion and
record admission. The [quoting pair (#683)](https://github.com/hvckfy/Rattle-Fang/blob/4fc252f1f62ca2c49ca06762841a72f6fb838104/benchmarks/json-page-pair/README.md)
measures a public string-copy optimization, not the application migration.
Do not mix that later Fang revision into a comparison of the current
pinned codec. Input traversal stays separate under [#591](https://github.com/hvckfy/Rattle-Fang/issues/591)
and [#564](https://github.com/hvckfy/Rattle-Fang/issues/564).

### Separate later paired measurements

For the primary owned-output lane, build a single isolated exact-revision
native executable that compares the actual specialized encoder to this
public-`JsonBuffer` witness, with the exact current Fang/Rattle pins.
Prepare the same typed records before measurement, run both writers with
the same document limit, capacity hint and UUID codec, check complete
returned bytes against the independent nested oracle before timing, and
consume/drop the result equally in both timed operations. If byte equality
is checked inside timing, do it identically and disclose that cost.
Keep only the five distinct cells (zero, one/100 with each plain/escaped
profile); use fresh processes, equal warmups and fixed iteration counts,
balanced A/A controls and paired A/B order, common affinity and multiple
comparable Linux runner samples. Retain actual exact source/build and raw
measurements; report per-document process CPU, throughput and latency
distribution within each profile, not server RPS. Exclude fixture
construction, parsing, network and database work from this lane. Repeat
both arms on a coherent updated pin independently if adopted later.

The borrowed-page lane must compare the same borrowed field values,
application admission checks and output growth policy on both arms.
The existing `BorrowedPage` validates incoming fields and reuses their
classification; the generic typed-record witness does not perform that
admission inside its serializer. Do not rank the two unequal workloads
or infer borrowed-path savings from the owned lane. Separately test
growth or retained-buffer reuse only as paired controlled factors,
with byte-equivalence checked first.

Allocation counts and requested bytes require independent calibrated,
nonprivileged instrumentation for the same exact executable and both
arms. Measure them separately from CPU timing, report unavailable metrics
rather than zero, and distinguish returned vector capacity or peak RSS
from actual allocation traffic. This source-only witness has not been
built, run or timed; no CPU, allocation, performance gain or production
migration is claimed. Do not retire a working writer until both real
byte equivalence and the relevant measured tradeoff are established.


## Bounded record status and decoded next-query profile

The proposed status/query extension reuses the same pinned Fang UUID and JSON modules; no dependency, FFI, database adapter or HTTP route is added. Upstream [RecordStatus and RecordIdx](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/mod.rs), [RecordTag](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/tag.rs) and [NextParams](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/record.rs) define the nested host/tag/max-idx response and typed query fields.

- `StatusTail::new(host_bytes, tag, idx)` borrows a valid UTF-8 no-NUL tag of up to 1,024 bytes from existing typed rows. `encode_status(&tails, limit)` accepts up to 128 distinct host/tag precomputed maxima, with nonnegative signed BIGINT-compatible indices. It emits exactly `{"hosts":{host_uuid:{tag:max_idx}}}`; empty maps, empty tags, arbitrary legacy tags and case distinctions are preserved. Duplicate pairs are rejected, not collapsed or silently maximized. Use concrete `FangUuidCodec` and nested `JsonWriter`, deterministic raw-byte key order independent of input permutation, complete escape-aware `RecordDocumentLimit` output or an error. Bounded selection of indices uses at most 128² comparisons and no tag copying. This limit is on complete document bytes, not a proof of process RSS or whole-codec allocation.
- `decode_next_query(&pairs, NextPageLimit::new(maximum)?)` receives **already decoded** borrowed query pairs. It requires unique host/tag/count, optional unique start, exact case-sensitive names; unknown names are ignored within 16 pairs and 8,192 aggregate decoded name/value bytes. Host uses the same four compatible Fang UUID spellings. Tag keeps exact UTF-8 no-NUL bytes up to 1,024, including empty. Count/start are nonempty ASCII decimal digits with leading zeros allowed; signs, whitespace, an explicitly empty start, overflow and values beyond nonnegative PostgreSQL i64 are rejected. Start absence remains None; 0..selected maximum count is exact, with explicit maximum 1..100, no clamp. Input supplies no user id. The old 64-row storage API and ordinary record JSON APIs remain unchanged.
- The scalar proof contracts bound series/tag/pair sizes, duplicate-key relation, byte ordering, checked aggregate byte addition, UUID spelling lengths, decimal byte/prefix/PG range and explicit count profile. They do not establish full sorting, JSON/UUID correctness, stock raw-form extraction, authorization or SQL. Native controls exercise empty and permuted maps, distinct/duplicate keys, exact large integer, actual 128 escaped keys/one-short output and 129 refusal, malformed/unknown/duplicate query fields, signed and numeric edges, 64/65/100/101 count and exact byte limits. The independent synthetic fixture compares actual nested JSON and decoded query results using Python standard-library JSON/UUID/form handling. Fifteen named semantic guard defects must reject both actual theorem owners; equivalent/restored proof builds and actual native test positives and a strict ten-action library/test/fixture proof graph must pass without fallback or axioms. The graph binds actual shared/test contract producers and their passed-on/record inputs as appropriate and the independent fixture's direct record/Fang interfaces. Fresh hosted evidence is required.
- The decoded query codec deliberately does not implement percent/plus parsing or promise exact stock Axum/serde_urlencoded extractor status/precedence. Merged [#33](https://github.com/hvckfy/Fang-Atuin/pull/33), exact head `f71df6304cf076ef95b708c9368211d82d1f517d`, passed the [hosted codec/proof/oracle gate](https://github.com/hvckfy/Fang-Atuin/actions/runs/51684275248) with sixteen named native tests. Its pure codec and limits remain unchanged. The source-only HTTP extraction candidate below requires its own CI.

## Actual bounded HTTP next-query extraction candidate (stage 3)

`extract_next_query(&Request, NextPageLimit)` uses the real pinned Fang `Request::query_pairs` once. It reuses the already admitted, decoded query profile and copies only the validated bounded tag into an `OwnedNextQuery`; host/start/count retain their exact typed values. The output owns its bytes and includes no user or tenant, credential, storage scope, SQL, authorization decision or HTTP response. No new dependency, decoder, parser, FFI or route is registered. `HttpNextQueryError::Decode` is Fang's post-admission decoder refusal; `Profile(NextQueryError)` preserves the static app refusal rather than pretending to select a stock HTTP status. Input values are not printed or reflected.

The [pinned stock server's NextParams](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/record.rs#L74-L91) extracts host, tag, optional start and count before user authorization. The [unchanged client](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-client/src/api_client.rs#L465-L480) uses URL-encoded fields. The [already existing #34 stock HTTP reference](../../fixtures/upstream-http-reference/README.md) probes valid, unknown, 101-count, missing/duplicate/negative count and stale-capability ordering. In particular, stock parses 101 before authorization; this local bounded profile refuses it, without clamping. The adapter does not implement capability negotiation, choose a winning route, authenticate a caller, assign a user, enable a page-size advertisement, or establish exact stock status/precedence. Keep those separate gates.

Five private actual compiled Fang exchange tests use only a local test fixture; its 204 is an assertion witness, not a server response contract. They cover percent/plus decoded once (including a literal second escape), Unicode and invalid byte shapes, unknown and duplicate decoded names, missing/bare/empty values, signed/overflow and exact count profiles (0, 64, 65, 100, 101), 16/17 app and 32/33 Fang pair limits, 1,024/1,025-byte tags, post-exchange ownership and the exact pinned 2,048-byte HTTP/1 request-line boundary. Malformed raw percent spellings, raw spaces and a 2,049-byte line fail at the transport before the extractor. The old 8,192-byte aggregate decoded limit still has pure-codec tests; it cannot be reached through this pinned 2,048-byte HTTP/1 line. This is not a new whole-parser or ownership theorem beyond the compiler and inherited production scalar contracts.

The candidate CI requires the exact 21 actual native names, the materialized test-list, matching plain and IO verdict/publication bytes, explicit no-fallback and zero declared/actual axioms, and all prior graph, mutation, independent codec oracle and equivalent/restored native controls. The pinned IO harness may be empty when no IO tests exist; actual complete native results still must pass. The native check binds the configured test-list producer to the actual compiled sources, both verdicts to their actual publications, and the exact launcher, runner/runfiles and test action to a fresh uncached execution and matching configured test log. The native positives and their matching action query explicitly disable Bazel test-configuration trimming so all selected actions must still share one exact configuration ID; the ordinary proof-only checks and initial cache observation retain their existing profile. A separate bounded, untrimmed native prebuild absorbs the configuration transition before the fresh uncached native test; its output is never accepted as a test result. Initial hosted controls corrupt the actual selected graph (including three distinct-configuration controls), roster/log and native publication bytes, and must refuse; the equivalent and restored runs independently repeat the same strict evidence checks. Retained evidence contains only sanitized source/toolchain association, selected graph identities, exact names and byte digests, not raw binaries, logs or graph arguments. Fresh hosted results are required; no benchmark or live service behavior is claimed.

## Verification

The production-linked scalar contracts prove the document, batch and per-field comparison predicates, not the whole JSON codec, UUID implementation, encryption or data-store semantics. Proposed ordinary [hosted workflow](../../.github/workflows/record-codec.yml) builds this independent package and checks native unit controls: exact large integer and i64 boundary, alias/duplicate/malformed/missing/type errors, opaque UTF-8 strings, ignored name/unknown field behavior, complete-batch rejection, boundary limits and escaped-output overflow. All five earlier planted comparison mutations and three added explicit document-bound mutations must reject both actual named production/test theorem owners, with equivalent/restored positive controls and an exact no-fallback zero-axiom verdict for test and independent fixture. An independent standard-library JSON decoder checks the existing synthetic exact values and a complete 100-record expanded document with opaque escaped UTF-8 and ordering; native tests check 64/65/100 records, exact/one-short actual escaped output, standard-limit refusal, explicit 1 MiB input boundary and overlimit escaping. Fresh hosted evidence is pending. No new external runtime tooling or default Fang dependency, no backend access in this codec-only workflow, no benchmarks or local tests. The earlier fixture-only checks remain historical evidence; fresh hosted verification must exercise the actual FangUuidCodec for all four shapes, arbitrary/nil/max byte identity, canonical lowercase output, malformed wrappers/hex/NUL/non-ASCII, whole invalid batch rejection, and the independent synthetic JSON witness. These application fixtures do not replace the dependency proofs or demonstrate a full reference server or unchanged-client compatibility.

### Borrowed page encoding

`BorrowedPage` accepts one temporary record at a time, using the same field validation, UUID spelling, quoting and output bounds as the owned path. The caller gives the largest number of rows and compares the number it appended with its source. The document cap applies to every append. Each push consumes the prior state. Status encoding skips sorting already ordered keys while retaining duplicate rejection.

### Indexed input

decode_tree accepts a Fang tree whose admission limit was already
selected by the caller. The byte-oriented APIs retain their existing
document limits. The same record checks and complete batch ceiling
apply. Decimal page fields are written directly into the bounded writer.
