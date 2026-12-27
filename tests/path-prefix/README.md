# Ordinary HTTP/1.1 wire evidence inventory

Scope: Atuin [#2](https://github.com/hvckfy/Fang-Atuin/issues/2) and the existing Fang [#467](https://github.com/hvckfy/Rattle-Fang/issues/467). The existing stock oracle is pinned to official Atuin v18.29.0, commit d57805f70157da858c3d7fb6644315cc7720f1dc; see the [stock reference](../../fixtures/upstream-http-reference/README.md). The existing Fang command witness runs only the actual health-only executable and owned disposable loopback listener. No authentication, session, record access, production route, capability advertisement, live sync or benchmark is added. No test dependency, Fang pin, proof or existing case is changed.

## Delivered versus target

| Ordinary observation | Existing Fang witness | Pinned stock reference expectation | Additional proposed raw-wire evidence |
| --- | --- | --- | --- |
| GET health | 200, exact 20-byte JSON, Content-Length 20, media type and two unique outer headers | Same known health representation | Read complete raw bounded response through EOF; assert actual bytes and existing fields. |
| HEAD health | 200, existing decoded reader returns empty body and pinned transport omits Content-Length | 200, known representation Content-Length 20; decoded HEAD body not a raw-wire proof | Assert zero wire body bytes and retain current known omission. This is a compatibility difference, not invalid HTTP. |
| GET ordinary unmatched path | 404, exact 13-byte plain response and version/clacks fields | Same stock fallback shape; no negotiation | Same bounded raw response and no available-capability header. |
| HEAD ordinary unmatched path | Existing Fang 404 decoded witness with empty body and omitted length | No corresponding HEAD fallback observation in the 110-case stock corpus | Add Fang-only raw zero-body witness; no new stock comparison claim. |
| Wrong health method | Existing 405, empty body, Allow spells GET, HEAD | Existing stock expectation spells GET,HEAD | Existing decoded checks retained; this change adds no wrong-method raw case or normalization claim. |

The Fang command drives four profiles: unset, empty, /sync-ci and /v1/team-A_2. The stock reference covers root and /sync-ci, so only those profile semantics overlap; the extra Fang profiles remain local mounting robustness cases. Unimplemented capability/record/auth routes remain disabled and their existing absence witnesses remain untouched.

## Proposed additional evidence

Add four fixed ordinary raw cases per profile (GET and HEAD health; GET and HEAD the synthetic ci-reference-no-route fallback), sixteen total. The same fixture verifies listener ownership before each request, uses only its loopback port and finite fixed paths, sends HTTP/1.1 with Connection: close, accepts at most 4096 total response bytes through EOF and uses one absolute three-second deadline per request. Parse only the ordinary response status, headers and body; preserve separate header values and use existing validators. Refuse unexpected transfer coding for these known buffered cases. An ordinary synthetic parser control proves that appended body bytes on HEAD are refused. No raw bytes or server logs are printed or retained. The existing decoded checks and eleven invalid-configuration controls remain in place.

This is a test-only source proposal until independently reviewed and actually green on the pinned GitHub-hosted workflow. Do not equate the stock decoded HEAD reference with raw-wire proof, and do not claim matched same-run stock performance or full client parity. Fang #467 owns any future known-length transport change; never guess unknown or deferred lengths, emit a HEAD body, invoke a producer to obtain length, or bypass existing proof/wire/performance requirements. A future pinned transport change must intentionally adjust this current-behavior witness only with its own acceptance evidence.
