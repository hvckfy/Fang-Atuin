# Typed record JSON (optional, stage 2)

This independently versioned module is the next application-specific slice of [Fang-Atuin #3](https://github.com/hvckfy/Fang-Atuin/issues/3). It uses the already pinned Fang JSON tree and writer, not a second JSON implementation. It does not open a database, perform record writes, implement a second UUID parser, handle HTTP, authenticate requests, or implement encryption. The root health executable does not depend on it.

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

Construct `RecordDocumentLimit::new(max_bytes)` to opt in to an exact 2-byte through 1 MiB complete document budget. `decode_with_limit` and `encode_with_limit` reuse the merged Fang `JsonTree::parse_with_limits`, `JsonWriter::with_limits` and `JsonArray::with_limits` with that exact common limit across nested and enclosing writers. No duplicated JSON escaper or post-hoc output trimming. The shared writer enforces actual keys, quotes, delimiters, escaping and closing bytes before appends, and the application verifies complete bytes; one byte too large returns a whole-document error. The standard APIs stay at 64 KiB. Existing 128 records, per-field lengths, indexed-value/depth and signed BIGINT/UUID/alias rules stay unchanged. This package-level codec supports profiles such as 100 small records while refusing oversized or highly escaped pages; it does not open a route or change the Fang HTTP parser/response cap.

## Verification

The production-linked scalar contracts prove the document, batch and per-field comparison predicates, not the whole JSON codec, UUID implementation, encryption or data-store semantics. Proposed ordinary [hosted workflow](../../.github/workflows/record-codec.yml) builds this independent package and checks native unit controls: exact large integer and i64 boundary, alias/duplicate/malformed/missing/type errors, opaque UTF-8 strings, ignored name/unknown field behavior, complete-batch rejection, boundary limits and escaped-output overflow. All five earlier planted comparison mutations and three added explicit document-bound mutations must reject both actual named production/test theorem owners, with equivalent/restored positive controls and an exact no-fallback zero-axiom verdict for test and independent fixture. An independent standard-library JSON decoder checks the existing synthetic exact values and a complete 100-record expanded document with opaque escaped UTF-8 and ordering; native tests check 64/65/100 records, exact/one-short actual escaped output, standard-limit refusal, explicit 1 MiB input boundary and overlimit escaping. Fresh hosted evidence is pending. No new external runtime tooling or default Fang dependency, no backend access in this codec-only workflow, no benchmarks or local tests. The earlier fixture-only checks remain historical evidence; fresh hosted verification must exercise the actual FangUuidCodec for all four shapes, arbitrary/nil/max byte identity, canonical lowercase output, malformed wrappers/hex/NUL/non-ASCII, whole invalid batch rejection, and the independent synthetic JSON witness. These application fixtures do not replace the dependency proofs or demonstrate a full reference server or unchanged-client compatibility.
