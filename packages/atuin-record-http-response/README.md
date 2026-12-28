# Optional record HTTP success-response boundary

Source candidate for #2 and #3, with #7 still blocked on genuine
integrated, authorized unchanged-client synchronization. It uses the actual
record codec and pinned Fang APIs, independently from the root application,
protected owners, or any database. It registers no runtime route, capability,
listener, startup option, user action, or service authority. No record,
credential, or provider-processing changes.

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

Five proposed synthetic native witnesses use fixed in-memory values.
Three small page shapes and small/empty status maps exercise actual compiled
Fang in-memory exchanges and compare exact canonical body, success status,
one media type, one Content-Length and no transfer coding. Expanded page
and status constructor witnesses check a complete output over 64 KiB with
the exact profile and refusal at one byte below the exact length. A separate
witness preserves the existing batch and duplicate-series errors. The pinned
Fang in-memory helper itself limits wire responses to 64 KiB; the expanded
witnesses are deliberately constructor-only, not wire evidence.

The future listener retains its independent configured response-body cap.
A later independently reviewed fresh hosted ordinary fixture must witness
actual expanded response wire bytes under the exact configured cap (and
refusal under a lower cap) before any claim of expanded HTTP transport
support. No auth, completion-producer, real backend, stock-client or
benchmark evidence transfers from these proposed tests. This boundary does
not fix the held #54 native sandbox limitation and must not be used to
substitute for either required named native completion witness.

The independent module pins the same Rattle, Fang and Fang UUID revisions
as its existing local record-codec dependency. The ordinary
[Fang-Atuin CI workflow](../../.github/workflows/ci.yml) reuses the existing
unprivileged native package job, with a separate response-specific scope
and test step. Changes to this package, its local record codec dependency
or that ordinary workflow trigger the response build and uncached native
test. The existing status-owner smoke selection and build/test step are
independently retained; its result is not evidence for this package, nor
vice versa. When both tests apply and the shared setup succeeded, the response
step runs independently of the status-owner test outcome. Failure of either
applicable step still fails the job. There is no new approval, identity check, repository write
authority, protected workflow change or expanded transport acceptance.

The response step builds the actual helper and existing codec library with
the pinned compiler, then runs its package test target without
cached test results, retries or sharding. A non-applicable response step
does not establish native evidence. Independent review of the exact source
and actual hosted proof/native result is required. This candidate records
no successful hosted result or main-application integration.
