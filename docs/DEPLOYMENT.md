# Deployment configuration

[#5](https://github.com/hvckfy/Fang-Atuin/issues/5) tracks operational parity
with [Atuin v18.29.0](https://github.com/atuinsh/atuin/releases/tag/v18.29.0).
Fang-Atuin is an experimental loopback service, not a production configuration
replacement. This inventory separates the current executable profiles, the
source-integrated bounded loopback start command, and remaining operational work.

## Current executable

The existing health entry point defaults to `127.0.0.1:8888`. The same
command can select the already documented [PostgreSQL sync profile](STAGE3.md).
The explicit `start` subset selects a bounded loopback port using the same
listener path; the [hosted explicit-start witness](https://github.com/hvckfy/Fang-Atuin/actions/runs/52721188988/job/163167120217) passed the six supported launch forms and ten fixed refusals.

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

### Current profile and evidence summary

| Profile | Status and scope |
| --- | --- |
| Default health invocation | Loopback health only, with the bounded host/port and optional health mount profile above. Not a database readiness probe. |
| Explicit PostgreSQL sync profile | Selected by `FANG_ATUIN_SYNC_DIR` under the documented [isolated PostgreSQL 17.6 setup](STAGE3.md). The [Stage 3 hosted exercise](../benchmarks/stage3-52232371509/README.md) and [hosted release repeat](../benchmarks/stage3-52423002735/README.md) establish the specific measured sync workloads, not a general production configuration or Stage 5 parity. The default writer and opt-in `FANG_ATUIN_SCOPED_INSERTS=1` writer remain separate profiles. |
| SQLite | [#78 selected-record witness](../packages/atuin-sqlite-ordinary/README.md#exact-hosted-result) passed on separate owned synthetic databases. It is an optional test root, not a selectable sync backend. |
| MySQL | Ordinary backend and deployment compatibility remain under [#6](https://github.com/hvckfy/Fang-Atuin/issues/6); no service backend result is claimed. |
| Explicit start arguments | The bounded listener parser below is integrated into the executable's explicit `start` path; the [exact hosted process witness](https://github.com/hvckfy/Fang-Atuin/actions/runs/52721188988/job/163167120217) passed. |

These are separate evidence scopes, not alternative server binaries. The
ordinary health invocation remains available without the sync profile.
Do not point the documented experimental profiles at an existing live
upstream database. Complete backend and deployment parity remains open.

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
readiness check. The default no-argument invocation above remains unchanged.
For the disposable PostgreSQL sync exercise, see [Stage 3](STAGE3.md).

## Explicit loopback-only start subset

The [upstream server CLI](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/bin/main.rs)
declares `start` with optional long `--host` and long/short `--port`/`-p`
options. It loads settings first; the supplied start host and port then
override them. The [upstream settings source](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/settings.rs)
also defines server.toml and environment sources.

The narrow source integration reuses the already tested
[pure listener parser](../src/listener_config.rt) for exactly the first
argument `start`. The current environment validation and no-argument
behavior remain unchanged. After the same validated environment port,
an explicit start port can override it; the final listener address is
still constructed with the fixed loopback host `127.0.0.1`. Both existing
server paths retain their prior setup and invocation. No other argv
roster is given new behavior.

| Input | Intended result |
| --- | --- |
| Empty environment and no arguments | Existing port 8888. |
| Valid environment port 18888; no options or just `start` | Port 18888. |
| Valid environment port 18888; `start --host 127.0.0.1 --port 18889` | Port 18889. |
| Empty environment; `start -p 18889` | Port 18889. |
| Present malformed environment with valid CLI override | Refuse the malformed environment. |
| Other host, invalid port, unsupported or duplicate explicit start argument, missing value | Refuse with a fixed category. |

The supported explicit precedence is CLI port, then valid environment
port, then default. Only `--host 127.0.0.1` and `--port PORT` (or
`-p PORT`) are accepted, each at most once in either order as separate
argument tokens. The existing canonical positive decimal port range
1–65535 is retained. Joined spellings, other hosts, port zero, repeated
options, malformed bytes and additional explicit start options are
outside this bounded subset and refused. Exact non-serving `start --help`
and `start -h` are intercepted before this parser; mixed presentation
flags are not admitted. This is not general Clap, server.toml or complete
upstream CLI parity. The separate presentation path is described below.

The [entry-point adapter](../cmd/main.rt) uses pinned Rattle's
[byte-preserving argument API](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/env.rt).
It skips the executable name and examines the exact first argument.
Only for `start` does it retain up to six borrowed byte slices: the
command, two allowed option/value pairs, and one extra token that makes
the grammar invalid. A longer argument roster cannot be accepted by
truncation. There is no UTF-8 conversion, allocation of an argument list,
partial option match or change to the listener host. The old environment
validation runs first, preserving its error ordering. The pure parser
also validates those same environment values for the explicit path.

The original [native parser fixture](../src/listener_config_tests.rt)
exercises defaults, boundaries, valid precedence, invalid environment
despite an override, missing/duplicate/unknown command arguments,
malformed bytes and fixed diagnostics. Its historical [ordinary hosted
health job](https://github.com/hvckfy/Fang-Atuin/actions/runs/52435080706/job/162204026455)
completed at `f048b9ed` before this integration. The same ordinary native
test declarations now additionally check the live parser wrapper,
non-start rosters, the overfull six-token prefix and fixed refusal
messages. The [ordinary health smoke script](../tests/health.sh) now
invokes the [standalone explicit-start witness](../tests/start-loopback.py)
on the same built executable before the existing fixed-port health cases.
No workflow, existing health case or serving branch is changed.

The witness checks six successful actual argument rosters on disposable
OS-selected IPv4 loopback ports: bare `start`, `--host` alone with the
valid environment port, short and long explicit port options, and both
orders of host and port. For an explicit override a separate valid
environment port stays reserved but not listening, so falling back to it
cannot pass. The fixture closes the selected port reservation immediately
before starting its child, and requires the actual loopback listener to
belong to that child before and after a bounded HTTP GET. On the
single-threaded Linux fixture, a one-shot three-second real-time alarm
bounds the complete request, including headers and body, with a final
monotonic deadline check. The socket's two-second inactivity timeout is
separate. The alarm is canceled and its handler restored on exit; the
HTTP connection is closed even on failure, before owned-child cleanup.
The exact independent health body (20 bytes), status and documented
headers are checked. A detected port race or competing listener fails the fixture without
requesting an identified competing listener. The reservation-to-start gap
is why ownership is checked on both sides of the GET. Only the owned child
is terminated and reaped, and its selected listener must be gone afterward. These are parsed HTTP observations, not
new raw-wire framing checks.

Ten fixed refusal cases exercise missing, duplicate, joined and additional
arguments, mixed help, invalid host/port, range and malformed environment
before a CLI override. Host values are either fixed IPv4 loopback or a
synthetic non-address marker. Exit must be 1 with the expected static refusal category, not
a timeout or unrelated bind failure. The child environment contains only
the fixed listener settings; no application database/profile is selected.
The diagnostic capture is bounded and not printed. Existing no-argument,
environment, native parser, health wire and original-client regressions
remain unchanged. The [exact candidate hosted health job](https://github.com/hvckfy/Fang-Atuin/actions/runs/52721188988/job/163167120217)
passed on `08dcff5a`, including all six supported launch forms, ten fixed
refusals and the original-client regression. [#94](https://github.com/hvckfy/Fang-Atuin/pull/94)
merged at `7c0500e4`; no full deployment claim is made.

## Ordinary top-level help and reference version

The [pinned upstream server command](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/bin/main.rs#L15-L39)
declares Clap help and version behavior for `atuin-server`. Parsing occurs
before settings loading ([entry point](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/bin/main.rs#L48-L51)).
Its [package manifest](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/Cargo.toml)
inherits [workspace version 18.29.0](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/Cargo.toml).
Replicating every upstream command or the complete generated help text is
outside this slice.

The [pure presentation helper](../src/cli_presentation.rt) accepts one
borrowed argument (excluding the executable name), choosing top-level
help for `-h` or `--help` and reference-version presentation for `-V` or
`--version`. It also accepts exactly two arguments, `start --help` or
`start -h`, for non-serving help about the supported start subset.
It returns complete stdout bytes without reading process state,
performing I/O or echoing argument text. The version uses the
existing public reference-version constant; it identifies Fang-Atuin,
not a released original Atuin binary:

```text
fang_atuin (Atuin reference 18.29.0)
```

The narrow [entry-point integration](../cmd/main.rt) uses pinned Rattle's
[byte-preserving argument API](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/env.rt).
It skips the executable name, examines at most three subsequent arguments
and returns with a complete stdout write only for an exact recognized
singleton or exact start-help pair. A third argument disqualifies the
pair. It does not interpret UTF-8 or collect the argument list.
All other argument rosters, including no arguments, preserve the
previous entry-point path. The earlier listener parser and live serving
configuration are untouched; this is not general command dispatch.

The existing top-level help and version bytes remain unchanged. The new
start help lists the actual separated loopback host and canonical port
options, rather than unsupported commands or broader stock behavior. The
[ordinary test fixture](../src/cli_presentation_tests.rt) checks the
short and long flags, intentionally unrecognized argument rosters,
and independent literal output bytes. The
[help](../fixtures/cli-presentation/expected-help.txt) and
[version](../fixtures/cli-presentation/expected-version.txt) and
[start help](../fixtures/cli-presentation/expected-start-help.txt) files
provide complete independent expected stdout for an ordinary process
comparison. Each of the four singleton commands and two exact start-help
commands must exit successfully with exactly those bytes and no stderr on
a successful write; none should reach service setup. Invalid or combined
forms remain outside this presentation subset and preserve their prior
handling; in particular, mixed explicit start options or help flags are
not accepted as a non-serving presentation.

The pure tests are included by the existing health test target. The
[ordinary health smoke script](../tests/health.sh) now calls the
[standalone CLI process witness](../tests/cli-presentation.sh) before
starting its existing health server. The witness invokes the same built
executable for the six fixed forms, with an empty inherited environment
and intentionally invalid synthetic listener settings. Exit status zero,
empty stderr and byte-for-byte equality to the corresponding independent
golden stdout are required in each case. Each child has a three-second
timeout, one-second kill grace and a bounded output-file limit. Failures
report only the fixed case label and exit status; no captured bytes are
printed. The witness itself starts no test server or database. It can also
be invoked alone from the repository root after the existing binary is
built. No workflow, prior health case or serving branch is changed. The
[exact candidate hosted health job](https://github.com/hvckfy/Fang-Atuin/actions/runs/52716952262/job/163152870245)
passed on `8e6eed50`, including the six fixed presentation forms and the
original-client regression. [#93](https://github.com/hvckfy/Fang-Atuin/pull/93)
merged at `db95d776`; full upstream CLI/configuration parity remains open.

## Already-decoded file-field reference (test only)

The pinned stock [server.toml example](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/server.toml#L1-L8)
(Git blob `d1aaee5413027455d052769b6b577661b962cc3c`) shows commented
defaults for host and port. The corresponding [stock Settings fields](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/settings.rs#L41-L44)
are a string and a u16. Its [built-in defaults](https://github.com/atuinsh/atuin/blob/d57805f70157da858c3d7fb6644315cc7720f1dc/crates/atuin-server/src/settings.rs#L120-L122)
are IPv4 loopback `127.0.0.1` and port `8888` (settings Git blob
`48c3a8beceebb8ffdbb3cc57031acd31906e5cd1`). These are source facts,
not observed stock parser behavior.

The new pure reference in [the existing test-only module](../src/listener_config_tests.rt)
takes only an already-decoded optional borrowed string and optional i64
scalar. It never accepts a file path, reads a configuration or process
environment, constructs a listener, or changes the application. The
integer scalar is deliberately checked before conversion to the existing
ordinary u32 port result; a successful result always assumes the fixed
loopback host. Each field is already typed and supplied at most once.
Unknown keys, duplicate fields, other scalar types, TOML syntax and any
file/environment/CLI layering remain the responsibility of a later
separately qualified adapter.

| Already-decoded field | Reference behavior |
| --- | --- |
| Host absent | Fixed loopback default. |
| Host present | Only the exact string `127.0.0.1`; an explicitly empty or different string is refused. |
| Port absent | Default 8888. |
| Port present | Integer 1–65535, otherwise fixed out-of-range refusal. |

This intentionally narrower reference does not claim that stock refuses
all of these out-of-subset inputs. In particular, it does not map a
present empty file host to an absent value; existing empty-environment
behavior remains untouched. It does not admit port zero, even though
stock's u16 type can represent it. The reference does not copy the host or allocate an input buffer for
these two already-decoded fields. The three new
native reference cases compare pinned default/boundary arithmetic and
the existing canonical loopback parser, check explicit absence versus
refusal and fixed host-before-port error ordering. They are in the
existing ordinary `//:health_test` proof-enabled target; no workflow,
test gate, source pin, production module, native entry point or
dependency changes. The fresh hosted result has not yet been observed.

The existing Fang pin `3ff181b7f5d45a7ae5ef292235bf886aa212ddbc` does
not contain the optional configuration parser merged in
[Fang #711](https://github.com/hvckfy/Rattle-Fang/pull/711).
The reference neither imports it nor duplicates a TOML parser. Actual
stock parser/source precedence and Fang's optional parser qualification
require a separately reviewed coherent dependency update. The existing
ordinary hosted lane also has no pinned direct stock recorder/exposition
reference execution; the HTTP metrics profile remains source-only.

## Remaining Stage 4 configuration and observability

General server.toml parsing, stock environment-source/CLI parity (including
service links and default-config/admin), non-loopback/TLS and reverse-proxy
policy, metrics listener, operational log configuration, graceful service
lifecycle, optional registration webhooks, and other deployment settings
remain separate work under [#5](https://github.com/hvckfy/Fang-Atuin/issues/5).
Backend migration/SQLite/MySQL parity remains under
[#6](https://github.com/hvckfy/Fang-Atuin/issues/6).

The [ordinary HTTP metrics compatibility profile](../fixtures/http-metrics-profile/README.md)
freezes the pinned stock metric families, matched-path label schema and
synthetic cumulative-bucket expectations. This is source-only preparation;
no recorder, exporter or listener is implemented, and no hosted observation result exists.

The pinned Fang revision provides [cooperative wakeable shutdown](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/docs/DESIGN.md#wakeable-shutdown)
and a public [dispatch-log hook](https://github.com/hvckfy/Rattle-Fang/blob/3ff181b7f5d45a7ae5ef292235bf886aa212ddbc/docs/DESIGN.md#structured-dispatch-logging).
The former does not install a process signal handler or guarantee a hard
stop deadline. The latter is opt-in and synchronous, observes a response
draft rather than a delivered HTTP response, and excludes raw paths, headers
and request bodies. These framework APIs are not evidence of an Atuin
process-level graceful-stop or configured logging result. Production-facing
server counters and an exporter remain [Fang #213](https://github.com/hvckfy/Rattle-Fang/issues/213)
and [#382](https://github.com/hvckfy/Rattle-Fang/issues/382); the bounded
nonblocking log adapter remains [#138](https://github.com/hvckfy/Rattle-Fang/issues/138).
The optional outbound client needed for a real configured HTTPS webhook
remains [#288](https://github.com/hvckfy/Rattle-Fang/issues/288). No metrics
listener, log configuration or webhook delivery is claimed here. The
source-integrated explicit start subset retains the existing loopback listener
and does not introduce a new dependency or broader binding. Its bounded
[hosted loopback process qualification](https://github.com/hvckfy/Fang-Atuin/actions/runs/52721188988/job/163167120217)
passed; the remaining deployment work above is not thereby qualified.
