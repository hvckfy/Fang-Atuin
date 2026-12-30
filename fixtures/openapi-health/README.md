# Health response OpenAPI JSON codec pilot

This is independent preparation for [Fang-Atuin #83](https://github.com/hvckfy/Fang-Atuin/issues/83).
It uses the actual existing health response: [`HEALTH_BODY`](../../src/lib.rt)
is exactly the 20 bytes in [expected-health.json](expected-health.json),
with no newline. The existing [health wire fixture](../../tests/health.sh)
already checks the response body and headers. No application route, response,
HTTP behavior, dependency version or existing workflow/test changes here.
A separate ordinary test-only qualification lane is proposed below.

## Canonical input

[Schema](schema.json) describes one closed OpenAPI 3.2.0 object, `Health`,
with the required string property `status` and no other fields. The
`paths` object is empty because the scalar codec generator does not admit
operations. The application currently serves the literal string
`healthy`; a string DTO is not a literal-value or health-state validator.
The existing GET/HEAD, mounted-prefix, status and header semantics remain
separate. No unsupported enumeration, null union, schema reference or
request/response handler is invented.

Use the exactly merged [Fang #701 scalar codec generator](https://github.com/hvckfy/Rattle-Fang/tree/55216ab5d9c926f5b5957379424a0acb6c180779/tools/fang-openapi-codegen)
at `55216ab5d9c926f5b5957379424a0acb6c180779`, with its existing pinned
Rattle revision `3237c1496bb7566637d2bacf51c67d8c984d4e56` and Bazel
9.3.1. The generator's
[actual independent scalar-codec fixture](https://github.com/hvckfy/Rattle-Fang/blob/55216ab5d9c926f5b5957379424a0acb6c180779/tools/fang-openapi-codegen/example/scalar-codecs.expected.rt.txt)
shows the model struct plus bounded `from_json` and `to_json` interface.
The health schema must be passed to the distinct `--json-codecs` mode,
not an operation declaration or model-only mode.

## Isolated consumer on the existing Fang pin

The current Fang-Atuin runtime still pins Fang
`3ff181b7f5d45a7ae5ef292235bf886aa212ddbc`. The generator binary was not
part of that revision, but the normal public JSON APIs that its scalar
codecs use already exist there:

- `JsonTree::parse`, `JsonValue::field`, `string`, `boolean`,
  `integer`, decoded-key errors and value paths are already public.
- `JsonBuffer::with_capacity`, `object`, `string`, `end`,
  `finish` and `JsonLimits::standard` are already public.
- The relevant JSON record, tree, bounds and input-error source files and
  public exports are byte-identical between the existing Fang pin and
  the reviewed #701 revision. The underlying `json.rt` has a later
  empty-slice quoting optimization and tests, without a change to these
  public signatures. This supports a source-compatible isolated pilot,
  not a claim that the old-pin generated consumer already compiled.

The [independent consumer](consumer.rt) is deliberately written without
a handwritten generated model. It expects the actual generated
`Model_Health` with `f_status: String`, `from_json` and `to_json`.
The native fixture calls those functions, compares to the existing public
`HEALTH_BODY` and literal expected bytes, checks decoded escaped names,
missing/duplicate/unknown/null and wrong-type fields, 64 KiB document
input/output boundaries and canonical re-encoding. Its successful stdout
must equal the independent expected file byte-for-byte; valid non-healthy
strings demonstrate the distinction between DTO shape and application
meaning.

## Proposed isolated hosted qualification

The additive [ordinary reference workflow](../../.github/workflows/openapi-health-reference.yml)
and [qualification script](qualify.py) use the already reviewed, exact
`55216ab5d9c926f5b5957379424a0acb6c180779` generator as a **build-time
tool only**, in a separate checkout. Its tool subtree is
`06f234cc8f5827d2c902897b0a9c7a87cff4dfe3`, identical to the tool subtree
on the successful [scalar-codec hosted run](https://github.com/hvckfy/Rattle-Fang/actions/runs/52601727874)
at `86b38b6aa0a173aefc68c9c1e8aad3e894bdf834`. The complete Git tree
`a20d740ba3ca7b892766a1cfb0955aaf011c9327` is also identical, including the
separate tool checkout's local Fang dependency. The generator's existing
standalone module points to its own checkout of Fang, not the Atuin
consumer. It uses the same pinned Rattle revision and Bazel 9.3.1.
This is tool qualification evidence, not an earlier result for the
Atuin health schema.

1. Check the exact app and tool revisions and the shared Bazel version.
   Build the tool using the existing pinned GitHub-hosted Ubuntu 24.04
   setup action, its ordinary proof-enabled `fallback = False` target,
   and network-disabled build sandbox. Build in Bazel batch mode, with no
   new proof-cache policy, network service or runtime dependency.
2. Run the actual `--json-codecs` tool twice with the exact committed
   ordinary health schema. Both exits must be successful, both stderr
   streams empty, and the complete generated source bytes nonempty and
   identical. Each native invocation has a 20-second timeout; the
   fixture accepts at most 64 KiB of output after successful execution
   and refuses larger documents or any stderr. The generator has its
   own documented bounded output profile. No submitted user schema or
   manually authored generated output is admitted.
3. In a separate disposable detached worktree of the exact app commit,
   stage only the two visible untracked files:
   `fixtures/openapi-health/generated/health.rt` (the actual output),
   and `fixtures/openapi-health/BUILD.bazel` copied from the committed
   [ordinary target template](BUILD.hosted.bazel). No tracked source,
   module or existing pin checker is changed. The template is not
   an active package in the normal checkout; its targets are private
   and test-only. It uses the existing root Fang-Atuin module and the
   existing coherent Fang pin, not the generator's separate tool
   checkout. Run the unchanged module pin checker in the worktree and
   build the precise consumer target
   `//fixtures/openapi-health:openapi_health_fixture` with
   `fallback = False`. Keep the actual public `HEALTH_BODY` constant
   comparison and all original health wire checks.
4. Run the normally built proof-enabled consumer. It must successfully
   execute all existing finite assertions and emit exactly the 20
   committed expected health JSON bytes, without newline or stderr.
   This is a finite ordinary fixture, not a complete proof of all
   JSON/OpenAPI behavior.
5. Check the staged source bytes and tracked source identity again,
   remove only the owned detached worktree and private scratch, and
   retain the generated source, exact consumer stdout and a small
   receipt with source revisions, consumer module identity, version,
   normal pin-check result and generated/output byte counts and digests.
   A refusal fails the job; no success receipt is written before owned
   cleanup.

The additive job is limited to the fixture and relevant ordinary root
build/pin inputs; all existing workflows, module pin checks, app code,
HTTP fixtures and required tests remain unchanged. No new runtime module
is imported. The actual generated Atuin schema output and its old-pin
consumer have **not** been built or executed for this proposal. Fresh
exact hosted results and independent review remain mandatory. No
application adoption, stock route behavior, generated HTTP handler,
deployment or performance result is claimed, and #83 remains open.
