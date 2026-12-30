# Ordinary MySQL projection adapter (Stage 4)

The optional `atuin_mysql_projection` target maps already typed ordinary
MySQL result fields to the existing Atuin record and series codecs. It is
independent of the application and does not link a database driver or TLS,
execute SQL, open a socket, or change any other backend. The existing
record-codec module supplies the same pinned Fang, Fang UUID and Rattle
dependencies without a new version pin.

## Input and ownership

The selected [stock store migrations](../../../fixtures/mysql-store-source/README.md)
and [ordinary positional projection](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs#L233-L237)
define the input. `StoreProjection` contains the eight ordinary result
fields `client_id`, `host`, `idx`, `timestamp`, `version`, `tag`,
`data` and `cek`. The client ID is the original record identifier, not
the distinct internal database primary key. The caller supplies only
the already selected, typed, non-null result values.

- Use the exact sixteen network-order octets of each binary UUID. The
  adapter delegates length and value construction to Fang's
  [UUID implementation](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/packages/fang-uuid/README.md);
  no text UUID parser, byte swapping, or variant/version restriction is
  added. SQLx's [MySQL UUID adapter](https://github.com/transact-rs/sqlx/blob/30f4eae0793ecaafbf6808623c84ff57e8001222/sqlx-mysql/src/types/uuid.rs)
  likewise requires exactly sixteen bytes when decoding.
- Both counters accept the existing nonnegative signed-i64 subset,
  including zero and `i64::MAX`. No narrowing conversion from a larger
  unsigned integer is made.
- The four text vectors move into `Record::from_parts`, preserving their
  bytes and using the existing UTF-8/no-NUL/byte checks. The module
  introduces no duplicate record or JSON codec.
- A valid tag must also contain at most 256 Unicode scalar values,
  matching the selected migration's utf8mb4 `VARCHAR(256)` character
  width. Count UTF-8 leading octets only after the finite existing UTF-8
  and byte-limit checks. A 256-scalar four-byte tag occupies 1,024 bytes.
  This count neither normalizes text nor attempts to reproduce MySQL
  collation/uniqueness semantics.

`series_projection` accepts the already typed binary host, non-null tag
and signed maximum index and returns the existing borrowing
`StatusTail`. The same representation can describe a non-null
historical cache reading. Nulls in a historical cache are not represented
as empty values; the adapter accepts no other cache fields and does not
calculate maxima or operate on a cache table. Empty strings and zero are
values, not NULL.

| Existing admitted representation | Bound |
| --- | ---: |
| Binary client and host UUID | exactly 16 octets |
| Index/timestamp | 0 through 9,223,372,036,854,775,807 |
| Version and tag UTF-8 | 1,024 bytes each |
| Tag Unicode scalars | 256 |
| Opaque data | 32,768 bytes |
| Opaque envelope | 8,192 bytes |

These are caller-value and selected codec limits, not allocator or database
limits. The optional module returns static width/character errors or
unchanged existing record/status error categories without retaining input
contents. It neither emits partial model state nor adds another copy of the
owned text fields. The series view borrows the supplied tag.

## Native consumer and existing hosted fixture

The [independent, output-free assertion library](checks.rt) compares literal
expected UUID bytes, counter values, opaque text and complete record/status
JSON. It exercises 15- and 17-byte UUIDs, text instead of binary UUID,
negative counters, invalid UTF-8/NUL and field limits, 256 four-octet Unicode
scalars, 257-character ASCII and multibyte tags, and actual empty values.
It calls the existing real codecs, never a stand-in JSON encoder.

The [existing record fixture](../tests/oracle.rt) calls the same assertions
before argument dispatch. The existing [ordinary workflow](../../../.github/workflows/record-codec.yml)
builds that fixture; its [independent JSON oracle](../fixtures/oracle.py)
executes both the default and `page100` modes. On successful assertions,
both existing modes continue to emit exactly their original JSON bytes.
Assertion failure stops either invocation. Nothing changes the workflow,
its existing tests or production application wiring. No fresh native build
or hosted fixture run has yet qualified this source candidate.

For a separate native invocation of the very same assertions, build the
thin wrapper in the existing `packages/atuin-record-codec` module, using
the project's pinned hosted toolchain:

```sh
bazel build --override_module="rattle=$RATTLE_WORKSPACE" --sandbox_default_allow_network=false //:atuin_mysql_projection //:mysql_projection_fixture
timeout 20s ./bazel-bin/mysql_projection_fixture
```

## Boundary of this slice

The [optional Fang MySQL driver](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/packages/fang-mysql/README.md)
provides `Value::Bytes`, `Value::I64` and `Value::Text` families
appropriate for mapping into these already typed inputs. A future adapter
must independently check actual column count, names, order, metadata,
returned storage classes and NULL before constructing them; this module
does not consume driver values. The driver's documented 64 KiB value and
256-row operation limits, and 32-slot pool cap, remain independent.

Real stock SQLx/native binary and signed-counter exchange, MySQL's collations
and trailing-space behavior, query result metadata, NULL and unexpected
type handling, uniqueness and conflict behavior, transaction and migration
semantics, concurrency, and service integration remain unwitnessed. This
provider-free slice does not establish a backend or full Stage 4 parity.
[Fang-Atuin #6](https://github.com/hvckfy/Fang-Atuin/issues/6) remains open.
