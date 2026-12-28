# Ordinary current-commit CI transition

Status: **Proposal for independent review**, not an active acceptance rule. See
[#56](https://github.com/hvckfy/Fang-Atuin/issues/56) and
[the current project standards](../AGENTS.md).

## Objective

Retire the extra status-owner identity confirmation inherited from
[#51](https://github.com/hvckfy/Fang-Atuin/pull/51), including its recurring
manual source-confirmation procedure. Do not adopt the proposed additional
scope procedure in draft [#57](https://github.com/hvckfy/Fang-Atuin/pull/57).
Do not replace the historical identity confirmation with an equivalent
identity check, a new owner-confirmation requirement, or another approval
ceremony. Use ordinary unprivileged current-commit CI and independent source
review, as for other Fang-Atuin contributions.

This is a proposed change to the review procedure. It does not change the
protected record model, application behavior, database operations or their
correctness requirements. It does not activate a production capability.

## Target procedure

Ordinary GitHub-hosted CI checks the actual checked-out candidate revision
using the pinned toolchain and the repository's existing correctness
requirements. The ordinary PR and hosted run association establishes which
revision was checked. The independent reviewer examines that actual source
change, its documentation and the applicable current hosted evidence. Do not
reuse a result from a different revision or treat a green result alone as an
independent review.

No additional status-owner identity check or owner-supplied source receipt is
required in the target procedure. The ordinary exact-commit check and
independent review are the existing project standards, not new admission
barriers. A candidate cannot approve itself or relax the applicable checks
through its own review. The established repository review and merge
requirements remain in force.

CI must execute only in the ordinary unprivileged validation context. The
transition introduces no privileged credentials, new repository write
permissions, special execution identity, manual authority patch or new
deployment-approval environment. Review the CI scope and permissions before
accepting the implementation. A missing independent review or incomplete
current correctness evidence remains an ordinary review blocker.

## Substantive requirements retained

| Requirement | Target ordinary validation |
| --- | --- |
| Evidence for the actual checked-out revision | Keep the ordinary checkout and current PR/run association, actual results and independent review. Remove the additional identity procedure, not the ordinary evidence association. |
| Independent source and documentation review | Review the actual change and its documented proof scope and limitations under the existing project standards. |
| Existing proof, native and conditional package verification | Preserve the complete applicable verification inventory, pinned toolchain and dependency identities, and required original evidence. |
| Positive and existing scoped refusal/control lanes | Preserve every currently required substantive lane, its acceptance criteria, and the required equivalent/restored verification where applicable. A skipped or incomplete lane does not pass. |
| Disposable backend, tenant isolation and access correctness | Preserve the existing real isolated backend and correctness requirements. Use no real account or user data and do not broaden supported behavior. |
| Ordinary CI and integration checks | Require all applicable exact-head checks and independent original evidence review; do not infer acceptance from a different revision or a green wrapper alone. |
| Existing deployment and activation boundaries | No production route, protected capability, authority or trust-policy expansion. A source review or a test result does not activate a capability. |

The full current substantive status-owner verification inventory remains the
reference for the transition. Its requirements must be independently
compared with the target ordinary validation before implementation is
accepted. This proposal is not a substitute for that inventory or the actual
verification.

## Decommissioning sequence

1. Review the proposed retirement independently. Confirm the full substantive
   check inventory and the ordinary unprivileged validation boundary. Do not
   modify an active protected acceptance rule in this documentation proposal.
2. Review the ordinary current-commit validation implementation separately.
   Preserve every required substantive proof, native, disposable backend,
   tenant isolation and access correctness check. Demonstrate that no
   privileged credentials are exposed and that a candidate cannot approve
   itself. Do not introduce a replacement status-owner identity gate.
3. Establish actual current-commit ordinary evidence and independent review.
   Every applicable substantive lane must succeed; review the original
   results. Missing, stale, skipped or failed required checks remain
   blockers. This step does not reinterpret or waive a failure under an
   existing protected workflow.
4. Only after the ordinary validation and independent review have established
   the complete substantive acceptance, make the separately reviewed
   decommissioning change. Retire the redundant identity check and its manual
   source-confirmation requirement. Preserve every substantive correctness
   check and the ordinary review/merge procedure. Do not introduce a new
   special-purpose approval receipt, owner confirmation, or deployment gate
   in its place.

After the reviewed transition, routine contributions require ordinary
current-commit CI and independent review only. They require no extra owner
source-confirmation command, patch, or per-candidate confirmation click.

## Incremental ordinary native smoke

The first proposed ordinary CI step extends
[the existing Fang-Atuin CI workflow](../.github/workflows/ci.yml). It leaves
the health and benchmark-harness jobs unchanged and selects the existing
protected record owner native package only when its source, local codec
dependency or relevant build inputs change. When comparison information is
unavailable, the smoke runs rather than assuming it is not applicable.

This smoke uses the existing package library and ordinary native test
targets, pinned toolchain and isolated dependency provider. It is an ordinary
GitHub-hosted proof-enabled build and uncached native test, with read-only
repository permissions, no persisted checkout credentials, no privileged
setup, no new test source, and no new identity-confirmation procedure. It
does not run the separately ignored direct test, establish a disposable
database fixture, or run the existing refusal/control lanes.

The smoke is an incremental migration of an existing substantive test, not
an additional final acceptance requirement. It does not replace the
dedicated status-owner verification, establish its full conditional
proof/graph/native evidence, or remove or reinterpret any required control.
In particular, the full positive role for each existing dependency provider
and both existing scoped refusal/control roles remain to be migrated and
verified. The proposed ordinary CI job may report a
non-applicable smoke without claiming that the package test ran. There is no
new owner confirmation or production activation.

On the main revision preceding this proposal, ordinary CI checked the
health consumer and benchmark harness, and the proof-cache workflow reused
the standard library cache. Those results do not cover the protected record
owner package or the disposable backend checks. The new smoke does not
become passing evidence until it actually runs and its original result is
independently reviewed.

## Current limitation

The historical status-owner acceptance from merged #51 remains in current
main. The current workflow and checker objects are unchanged from that merge.
The extra scope change in draft #57 is separate and is not merged. Declining
that draft alone does not retire the historical identity confirmation in
main, and it is not necessary to adopt #57 merely to retire the historical
procedure.

The historical draft evidence is not complete successful current acceptance.
The existing protected acceptance rule must not be bypassed while ordinary
validation is unverified. Implementation of the actual retirement changes
the existing protected review and verification configuration; independent
review of that change and actual equivalent substantive evidence are
required. Do not infer this equivalence from unchanged file identities or
from a green ordinary wrapper.
[The benign identity observation](CI_OWNER_IDENTITY_PROBE.md) does not by
itself establish approval, protected acceptance or correctness of this
proposed procedure. It is not a new requirement for ordinary CI. This
proposal adds only the incremental ordinary CI smoke described above. It
changes no protected status-owner workflow or checker, permission policy,
application source, substantive acceptance rule, or runtime behavior. It
records no new test or proof result.
