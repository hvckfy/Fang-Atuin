# Deployment configuration

[#5](https://github.com/hvckfy/Fang-Atuin/issues/5) tracks operational parity
with [Atuin v18.29.0](https://github.com/atuinsh/atuin/releases/tag/v18.29.0).
Fang-Atuin is an experimental loopback service, not a production configuration
replacement. This inventory separates the current executable from a test-only
prerequisite for the explicit start command.

## Current executable

The existing health entry point defaults to `127.0.0.1:8888`. The same
command can select the already documented [PostgreSQL sync profile](STAGE3.md).
An argument-based listener configuration is not implemented by this slice.

| Setting | Existing bounded profile |
| --- | --- |
| `ATUIN_HOST` | Unset/empty means IPv4 loopback; otherwise only `127.0.0.1` is accepted. |
| `ATUIN_PORT` | Unset/empty means 8888; otherwise canonical positive ASCII decimal in 1–65535. |
| `FANG_ATUIN_PATH_PREFIX` | Existing bounded literal mount prefix in health mode only; see [protocol inventory](PROTOCOL.md). |
| `FANG_ATUIN_LISTEN_BACKLOG` | Existing health/benchmark-only optional numeric range 1–4096; not an upstream setting. |
| PostgreSQL sync/profile-specific settings | Existing [Stage 3 instructions](STAGE3.md) remain the separate source of truth. |

Current valid no-argument health invocations use the existing environment
configuration; an operating-system bind failure is still possible. The
health endpoint is not a database readiness probe.

### Local health smoke test

With Bazel 9.3.1 and `RATTLE_WORKSPACE` pointing to the Rattle sources at
`3237c1496bb7566637d2bacf51c67d8c984d4e56`, run from the repository root in
a fresh shell without sync-profile or listener environment overrides:

```sh
bazel build --override_module="rattle=$RATTLE_WORKSPACE" //:fang_atuin
./bazel-bin/fang_atuin
# In another terminal:
curl --fail http://127.0.0.1:8888/healthz
```

This is a loopback health smoke test, not a PostgreSQL sync or database
readiness check. The explicit `start` argument syntax below is not yet a
live command. For the disposable PostgreSQL sync exercise, see
[Stage 3](STAGE3.md).

## Test-only listener parser prerequisite

The [upstream server CLI](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/bin/main.rs)
loads settings first; the optional start host and port then override them.
The [upstream settings source](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/settings.rs)
also defines server.toml and environment sources.

The proposed [pure listener parser](../src/listener_config.rt) accepts
borrowed environment and argument bytes, excluding the executable name.
It does not read process settings, bind a socket, construct a service, or
modify a route. It is included only by the existing health test target
through a test-only module declaration; the live command remains unchanged.

| Input to the parser | Intended result |
| --- | --- |
| Empty environment and argument list | Port 8888. |
| Valid environment port 18888; no options or just `start` | Port 18888. |
| Valid environment port 18888; `start --host 127.0.0.1 --port 18889` | Port 18889. |
| Empty environment; `start -p 18889` | Port 18889. |
| Present malformed environment with valid CLI override | Refuse the malformed environment. |
| Other host, invalid port, unsupported or duplicate argument, missing value | Refuse with a fixed category. |

The intended valid precedence is explicit CLI port, then valid environment
port, then default. The current bounded host rule is retained. The parser
accepts one each of `--host 127.0.0.1` and `--port PORT` (or `-p PORT`),
in either order as separate arguments. The port uses the same canonical
1–65535 ASCII decimal range. Missing values, unknown commands/options,
non-UTF-8 bytes, joined spellings, and repeated options are refused; the
fixed categories do not contain the input. This is a deliberately bounded
subset rather than complete upstream CLI parity.

The [standalone native fixture](../src/listener_config_tests.rt) exercises
defaults, boundaries, valid precedence, invalid environment despite an
override, missing/duplicate/unknown command arguments, malformed input bytes
and fixed diagnostics through the existing `//:health_test` target. The
[ordinary hosted health job](https://github.com/hvckfy/Fang-Atuin/actions/runs/52435080706/job/162204026455)
completed successfully at exact candidate revision `f048b9ed`. Its green
result does not identify each of the six test functions or 54 source cases
separately. This remains a test-only prerequisite; it does not exercise the
actual process argument adapter, listener address, HTTP response or sync dispatch.

A separate reviewed integration must use the pinned byte-preserving
[Rattle argument API](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/env.rt),
bound the admitted argument roster before adapting it, reuse the parser as
the single listener configuration source instead of duplicating it, and
preserve the current no-argument invocation, loopback and sync-profile
dispatch. Then extend the existing ordinary command fixture to exercise
actual loopback precedence and refusal, exact status/health body and headers,
and retain the existing PostgreSQL and original-client regressions.
No live CLI behavior or compatibility is claimed before that integration.

## Remaining Stage 4 configuration and observability

General server.toml parsing, stock environment-source/CLI parity (including
service links and default-config/admin), non-loopback/TLS and reverse-proxy
policy, metrics listener, operational log configuration, graceful service
lifecycle, optional registration webhooks, and other deployment settings
remain separate work under [#5](https://github.com/hvckfy/Fang-Atuin/issues/5).
Backend migration/SQLite/MySQL parity remains under
[#6](https://github.com/hvckfy/Fang-Atuin/issues/6).
No new dependency, foreign import, workflow, benchmark, route, or runtime
network exposure is introduced by this test-only prerequisite.
