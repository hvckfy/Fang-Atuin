# Upstream protocol inventory

Reference: Atuin [v18.29.0 router](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/router.rs), [handlers](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/handlers), [domain models](https://github.com/atuinsh/atuin/tree/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src). This table is an initial implementation inventory, not evidence that the route is supported. Preserve differences between unauthenticated, malformed and authenticated failures. The separate [exact compatibility contract](COMPATIBILITY.md) and [fixture definitions](../fixtures/compatibility-cases.json) specify the target behavior and oracle comparisons without marking unimplemented routes ready.

| Method and path | Upstream contract to reproduce | Candidate |
|---|---|---|
| GET /healthz (HEAD via GET semantics) | 200 JSON `{"status":"healthy"}` (no trailing newline), application/json, outer headers `Atuin-Version: 18.29.0` and `X-Clacks-Overhead`. Not a database readiness probe. | Implemented; [hosted proof/unit/socket checks](https://github.com/hvckfy/Fang-Atuin/actions/runs/51468700194/job/159052315487) passed on `ef9944bb`. Fang HEAD has no payload and omits Content-Length; metadata parity remains open. |
| GET / | JSON index version and homage; optional configured fake_version | Planned |
| GET /user/{username} | User lookup; missing user 404, server error 500 | Planned |
| POST /register | Typed registration, registration policy, username validation, new password hash, transactional user/session, token response, optional webhook | Planned |
| POST /login | Typed login, PHC password verification, existing session token; missing user 404, invalid password 401 | Planned |
| GET /api/v0/me | Verified Token identity | Planned |
| DELETE /account | Verified Token and password, transactional user/session/history/store deletion | Planned |
| PATCH /account/password | Verified Token and current password; compatible hash update | Planned |
| POST /api/v0/record | Typed encrypted record list, configured size checks, scoped idempotent upsert | Planned |
| GET /api/v0/record | Per-host/tag tail indices | Planned |
| GET /api/v0/record/next | host/tag/start/count query, ordered bounded result records | Planned |
| DELETE /api/v0/store | Verified identity; delete only that user's store | Planned |
| GET /api/v0/capabilities | Canonical document and negotiation driven by real enabled functionality. Stale known+enforce yields 412 and available header; stale without enforce continues and publishes available token. | Planned; do not advertise page size support yet |

Outer middleware also covers version, metrics and X-Clacks headers outside the health route. The initial candidate deliberately does not claim exact global fallback, allowed-method headers, or optional route mounting. Atuin authenticates `Authorization: Token <opaque>`, not JWT. Use [models](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/models.rs), [DB queries](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/db/mod.rs) and [Capability negotiation source](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-domain/src/caps/axum.rs) to enumerate exact JSON fields, status/reason and header examples in future fixture increments.

[Stable settings](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/settings.rs) define server.toml, ATUIN_ environment overrides, host/port/path, registration policy, record-size limit, webhook, metrics, trusted proxies, fake_version, database settings. [Server CLI](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/bin/main.rs) provides start, default-config, admin and hidden config-reference output. Upstream transport is ordinary TCP with optional reverse-proxy TLS; its DB connections and optional outbound HTTPS are separate. No claim of identical deployment config until implemented and tested.

## Stage 2 storage boundary

The [optional PostgreSQL schema snapshot](../packages/atuin-postgres-schema/README.md) checks the selected migration ledger and catalog shape, without performing migrations or reading user records. It is not the health endpoint, it exposes no HTTP route, and it does not authorize startup against an existing database. All planned HTTP routes and unchanged-client acceptance above retain their current status. The [hosted proof, mutation and real-backend run](https://github.com/hvckfy/Fang-Atuin/actions/runs/51480383193/job/159091231278) passed on initial exact head `005695d0`; this does not establish HTTP or original-client compatibility.

The [optional typed record codec](../packages/atuin-record-codec/README.md) prepares application-specific JSON field and batch behavior for future record routes. It requires a real reusable UUID adapter ([Fang #464](https://github.com/hvckfy/Rattle-Fang/issues/464) and compatible spelling extension), and uses a deliberately smaller bounded profile than upstream. It is not connected to any HTTP route or database; original-client compatibility and all HTTP route statuses above remain unchanged. Hosted verification for this candidate is pending.
