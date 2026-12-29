# Selected stock MySQL migration source fixture (Stage 4)

This source-only fixture is a small part of [#6](https://github.com/hvckfy/Fang-Atuin/issues/6).
It freezes the original MySQL store and historical index-cache migration
inputs for a future ordinary selected-record backend witness, independently
of the SQLite fixture. Nothing in Fang-Atuin reads it at runtime.

## Provenance and scope

The reference is [Atuin v18.29.0, exact MySQL migrations directory](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mysql/migrations),
Git tree `e20d739bd3098f70ca6af6afac884381b7258560`. The
[inventory](inventory.json) records the six observed filenames, modes,
Git blob IDs and byte lengths in ascending version order. Three files are
included without modification, with the original [MIT notice](LICENSE-ATUIN-MIGRATIONS):

| Version | Selected source | Bytes | Fixed statements |
| --- | --- | ---: | ---: |
| 20231203124112 | [Create store and unique index](migrations/20231203124112_create-store.sql) | 1,045 | 2 |
| 20240702094825 | [Create historical index cache](migrations/20240702094825_create-store-idx-cache.sql) | 268 | 2 |
| 20260827000000 | [Remove historical index cache](migrations/20260827000000_drop-store-idx-cache.sql) | 38 | 1 |

The history, sessions and users migration entries are metadata-only:
`20240108124830_create-history.sql`, `20240108124831_create-sessions.sql`
and `20240621110730_create-users.sql`. Their SQL bytes are not included
or accessed by this fixture. The three selected files do not constitute a
complete initialization or a legitimate migration-ledger prefix.

The five reviewed ranges are zero-based, start-inclusive and end-exclusive.
They include their statement terminators and preserve every comment and
whitespace byte within each range. Only whitespace lies between them.
There is no SQL parser or general statement splitter. Whole-file SHA-384
values in the inventory are the expected checksums from the pinned
[SQLx 0.9.1 checksum definition](https://github.com/transact-rs/sqlx/blob/30f4eae0793ecaafbf6808623c84ff57e8001222/sqlx-core/src/migrate/migration.rs).
Range digests identify exact source spans, not SQLx ledger rows.
Nothing here creates, reads or updates a migration ledger.

## Read-only fixture check

The independent Python standard-library fixture is intended for a hosted
ordinary verification run. From the repository root:

```sh
python3 -I fixtures/mysql-store-source/check.py
```

It reads only the finite committed inventory, license and three selected
files at fixed paths. It checks exact source bytes through Git blob identities,
whole-file and range SHA-384, and range coverage. It reconstructs the
published MySQL migration directory Git tree from the six metadata entries;
that reconstruction does not independently verify the three absent file
contents. Ten in-memory refusal controls exercise metadata ordering, omission,
digests, source-byte mutation, span boundaries, selected scope and duplicate
manifest keys. The fixture is independent of CI workflows, merge admission,
application configuration and deployment. It opens no database, starts no
subprocess and writes no files.

The exact stock source bytes and directory metadata were compared when
preparing this fixture. The verifier and its refusal controls have not yet
run in hosted CI. They provide no backend compatibility or migration
execution evidence.

## What a real witness must establish

The pinned stock MySQL store differs from the SQLite store:

- Three UUID columns use 16-byte binary storage. The
  [pinned SQLx MySQL UUID adapter](https://github.com/transact-rs/sqlx/blob/30f4eae0793ecaafbf6808623c84ff57e8001222/sqlx-mysql/src/types/uuid.rs)
  binds the ordinary UUID bytes and requires exactly 16 returned bytes.
  Test actual typed stock and native binary exchange with distinct synthetic
  UUIDs, not SQLite BLOB affinity or textual UUID assumptions.
- The store has signed BIGINT index and timestamp columns; the tags use
  `VARCHAR(256)`, utf8mb4 and utf8mb4_bin. Validate representable integer
  bounds, opaque text, distinct tag values, ordering and uniqueness on the
  actual selected MySQL version and column collation. The historical cache
  has its own schema and is absent after the last selected migration.
- The [stock ordinary positional queries](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs#L230-L237)
  use ten positional insert binds, duplicate-key no-op, inclusive ordered
  pages and per-series maxima. Compare duplicate behavior and transaction
  effects with real stock SQLx, including the distinction between record
  identity and other uniqueness conflicts.
- The [existing Fang MySQL adapter on the reviewed pin](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/packages/fang-mysql/README.md)
  offers the necessary basic binary, signed-integer and UTF-8 parameter
  families; its documented limits include 64 KiB per SQL/value/field,
  256 returned rows and 32 pool sessions. These do not establish original
  Atuin request/value limits or its 100-session pool behavior. Respect
  the driver's existing boundaries and compare only explicitly matched
  synthetic profiles.

A later isolated native/stock witness must exercise actual MySQL,
transaction behavior, old-store migration and reconnect persistence. In
particular, the three frozen files and checksums do not prove DDL
transaction semantics, an authentic complete SQLx ledger, concurrent
migration safety, server or driver compatibility. The migration format,
provider integration and full original backend behavior remain open
under Stage 4 and #6. There is no performance claim.
