# Typed record JSON (optional, stage 2)

This independently versioned module is the next application-specific slice of [Fang-Atuin #3](https://github.com/hvckfy/Fang-Atuin/issues/3). It uses the already pinned Fang JSON tree and writer, not a second JSON implementation. It does not open a database, perform record writes, provide actual UUID validation by itself, handle HTTP, authenticate requests, or implement encryption. The root health executable does not depend on it.

## Reference semantics

Compatibility target: [Atuin v18.29.0, d57805f7](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc). The [record handler](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers/v0/record.rs) accepts an array; [record types](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/mod.rs), [tag](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/tag.rs) and [version](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/record/version.rs) preserve arbitrary historical strings. The [encrypted data wire contract](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-common/src/encryption/paseto_v4.rs) accepts historical aliases and emits canonical fields. Application behavior:

- Index and timestamp are exact nonnegative signed BIGINT-compatible integers; no conversion through floating point. Upstream declares u64, but PostgreSQL stores signed values; larger values or alternate numeric spellings are rejected in this profile rather than truncated. HTTP status parity is not implemented.
- Ignore historical input host name; emit an empty string. Preserve tag/version exactly, including case, unknown values and Unicode.
- Decode nested ciphertext via data or raw and envelope via content_encryption_key or cek. Both spellings together, duplicate known keys (including escaped spellings), nulls, missing or wrong-type fields are rejected, not silently prioritized. Output uses canonical names. Unknown fields are ignored. Payload and envelope are opaque strings; empty is valid, including for upstream plaintext packfile manifests. No decrypt, re-encrypt or JSON interpretation of the envelope. Valid UTF-8 bytes are not normalized. NUL is rejected for PostgreSQL text compatibility.
- The typed record owns 16-byte binary IDs and opaque byte strings; accessor API is read-only and no Debug implementation prints submitted values. Error categories contain only static field tags; no input values or submitted field names. Decode and encode return a complete batch or an error, never a partial batch/document.

## UUID dependency boundary

The public UuidCodec interface explicitly requires a conforming generic UUID dependency. No default or production parser/formatter is bundled. The upstream [Cargo.lock](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/Cargo.lock) resolves uuid 1.26.1; its [parser](https://github.com/uuid-rs/uuid/blob/9f927126c89892ddfed6cd2f92df16852f3f9aa6/src/parser.rs) accepts simple 32, hyphenated 36, braced 38 and lowercase urn:uuid prefixed 45 byte spellings, case-insensitive hex; [human-readable serde](https://github.com/uuid-rs/uuid/blob/9f927126c89892ddfed6cd2f92df16852f3f9aa6/src/external/serde_support.rs) expects a string. A reusable Fang UUID module ([Fang #464](https://github.com/hvckfy/Rattle-Fang/issues/464)) and its compatible spelling extension must supply exact parse/format behavior, 16 network-order bytes and canonical lowercase hyphenated 36-byte output. The app forwards only these candidate lengths and retains resulting bytes; the actual semantic UUID contract belongs to that dependency and must be independently verified before wiring routes or storage. The two fixed test identities and their hard-coded spellings are fixture-only adapters, not general UUID parsing or runtime fallbacks.

## Provisional limits

| Resource | Current profile |
|---|---:|
| Whole JSON input or escaped output | 65,536 bytes |
| Records per batch | 128 |
| Decoded tag or version, each | 1,024 bytes |
| Decoded ciphertext string | 32,768 bytes |
| Decoded CEK envelope string | 8,192 bytes |
| Indexed JSON parser | Fang's pinned 8,192 values and depth 32 |

The limits are an explicit initial safe subset, not upstream's default 1 GiB per-record setting, CLI batch/page-size claim, or readiness for deployment. Input and output limits are separate: canonical escaping/field expansion can make encoding a valid typed batch fail; future storage paging and HTTP sizing must account for actual encoded bytes. No unbounded allocations, implicit downcast, normalization, or silent limit bypass. PostgreSQL driver bind/row limits, upstream size checks, transaction and actual workload compatibility remain separate acceptance gates.

## Verification

The production-linked scalar contracts prove the document, batch and per-field comparison predicates, not the whole JSON codec, UUID implementation, encryption or data-store semantics. Proposed ordinary [hosted workflow](../../.github/workflows/record-codec.yml) builds this independent package and checks native unit controls: exact large integer and i64 boundary, alias/duplicate/malformed/missing/type errors, opaque UTF-8 strings, ignored name/unknown field behavior, complete-batch rejection, boundary limits and escaped-output overflow. Five planted comparison mutations must fail their exact named theorem with the original source restored byte-for-byte; an independent standard-library JSON decoder checks output from a test executable against synthetic exact expected values. No runtime tooling/dependency changes, no backend access, no benchmarks or local tests. Actual hosted checks are pending. This is not a full reference-server or unchanged-client compatibility test.
