# Health response OpenAPI JSON codec pilot

This is independent preparation for [Fang-Atuin #83](https://github.com/hvckfy/Fang-Atuin/issues/83).
It uses the actual existing health response: [`HEALTH_BODY`](../../src/lib.rt)
is exactly the 20 bytes in [expected-health.json](expected-health.json),
with no newline. The existing [health wire fixture](../../tests/health.sh)
already checks the response body and headers. No application route, response,
HTTP behavior, dependency version, workflow or existing test changes here.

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

## Minimal future hosted integration

This is source preparation only. There is intentionally no generated
`health.rt` file, no active target that depends on a missing file and no
new workflow. To qualify the adoption:

1. Build the actual #701 generator in its isolated, exact Fang checkout
   with the normal hosted pinned toolchain. Feed this exact schema to its
   native `--json-codecs` mode. Generate twice; require identical
   complete output and record the actual output SHA-256 and revision.
   Do not substitute manually written output.
2. Place the actual generated source in a disposable fixture output
   location. Add the separate native fixture targets in the existing
   Fang-Atuin module only when that source is available. The intended root
   Bazel rules, shown here as an inactive example, use the existing
   dependencies and do not link the generator into the application:

   ```starlark
   rattle_library(
       name = "openapi_health_model",
       root = "fixtures/openapi-health/generated/health.rt",
       srcs = ["fixtures/openapi-health/generated/health.rt"],
       proofs = [],
       deps = ["@fang//:fang", "@rattle//library/std"],
   )

   rattle_binary(
       name = "openapi_health_fixture",
       root = "fixtures/openapi-health/consumer.rt",
       srcs = ["fixtures/openapi-health/consumer.rt"],
       proofs = [],
       deps = [":openapi_health_model", ":fang_atuin_core",
               "@fang//:fang", "@rattle//library/std"],
       fallback = False,
   )
   ```

3. In the separately reviewed ordinary hosted test lane, build and run
   that fixture with the **existing** Fang-Atuin module pin, compare its
   complete stdout with `expected-health.json` and retain the actual
   generation/compile/consumer receipt. Keep the existing health HTTP
   wire checks unchanged. Repeat against the coherent updated pin when
   it is adopted.

The missing qualification is actual hosted generation of this schema and
compilation/execution of the actual generated source. It needs a separately
reviewed isolated generation/consumer step, not a new runtime dependency
version, custom serializer, additional service or manual confirmation.
No generator or consumer has been executed for this source candidate.
Do not claim generated bytes, a passed fixture, an implemented application
adoption, or completed #83.
