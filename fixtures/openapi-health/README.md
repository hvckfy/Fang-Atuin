# Check the health response against OpenAPI

The [health fixture](https://github.com/hvckfy/Fang-Atuin/issues/83) checks
that a generated Rattle codec agrees with the existing `GET /healthz`
response. The server still serves [`HEALTH_BODY`](../../src/lib.rt)
directly. The generator and generated model run only during qualification,
so this comparison adds no per-request work.

## What must match

| File | Contract |
| --- | --- |
| [schema.json](schema.json) | OpenAPI 3.2.0 with one closed `Health` object and one required string, `status` |
| [health.expected.rt.txt](health.expected.rt.txt) | Complete generated Rattle source, including whitespace and final line endings |
| [expected-health.json](expected-health.json) | Exactly 20 response bytes, `{"status":"healthy"}`, without a newline |

The schema describes the body shape. It leaves `paths` empty and assigns no
meaning to status strings. For example, the codec accepts `"degraded"`,
but the application returns `"healthy"`. The [HTTP tests](../../tests/health.sh)
check GET, HEAD and response headers separately.

## How the check runs

The [reference workflow](../../.github/workflows/openapi-health-reference.yml)
checks out the application and the [OpenAPI generator](https://github.com/hvckfy/Rattle-Fang/tree/eb3c017963684453df0273cc1ec884357ebb72ba/tools/fang-openapi-codegen)
separately. The generator checkout and the application's Fang dependency
use [Fang v0.3.0](https://github.com/hvckfy/Rattle-Fang/tree/v0.3.0)
at `eb3c017963684453df0273cc1ec884357ebb72ba`. Both builds use Rattle
`3237c1496bb7566637d2bacf51c67d8c984d4e56` and Bazel 9.3.1.

1. [qualify.py](qualify.py) verifies the checkout revisions, the generator
   repository tree `e1e1fdfbd4839f946da62ddcaec0e1b108489432` and the
   Bazel versions. It builds `//:fang_openapi_codegen` in the tool's module.
2. The script passes the committed schema to `--json-codecs` twice on
   standard input. Both runs must exit successfully within 20 seconds, with
   empty standard error. Each output must be nonempty, at most 64 KiB and
   identical byte for byte to the other output and the committed reference.
3. In a detached worktree at the exact application revision, the script
   writes the fresh output to `generated/health.rt` and copies
   [BUILD.hosted.bazel](BUILD.hosted.bazel) to `BUILD.bazel`. Only these
   two untracked files are allowed. The script checks the module pins and
   builds the private test target `//fixtures/openapi-health:openapi_health_fixture`
   with fallback disabled.
4. The [native consumer](consumer.rt) constructs `Model_Health`, decodes
   the application body, and checks canonical encoding, escaped names and
   values, missing, duplicate and unexpected fields, wrong types, malformed
   JSON and the 64 KiB input and output limits. Its standard output must
   equal the independent JSON fixture exactly.
5. The script rechecks source identity and removes its detached worktree
   and scratch directory. After cleanup the workflow retains the generated
   source, consumer output and `receipt.json`. The receipt records the
   revisions, module identity, reference Git blob, byte counts and digests.
   A source mismatch fails the job even when both generated copies agree.

## Updating the reference

When the schema or generator changes, run the pinned generator on the
approved Linux runner from the `tools/fang-openapi-codegen` module.
Set `APP` to the absolute path of the application checkout.

```sh
bazel-bin/fang_openapi_codegen --json-codecs < "$APP/fixtures/openapi-health/schema.json" > "$RUNNER_TEMP/health.expected.rt.txt"
```

Review the complete source diff before replacing the reference with the
generated file. Keep the wire fixture independent. The hosted check must
regenerate the model and run the consumer on the candidate revision. This
fixture covers a single response body and makes no claim about generated
handlers or other Atuin routes.
