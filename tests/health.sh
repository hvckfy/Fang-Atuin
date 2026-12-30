#!/usr/bin/env bash
set -euo pipefail

# Qualify non-serving CLI forms on the same built executable first.
bash tests/cli-presentation.sh
# Qualify the explicit start listener on owned ephemeral loopback ports.
python3 -I tests/start-loopback.py

tmp=$(mktemp -d)
pid=
cleanup() {
  test -z "$pid" || kill "$pid" 2>/dev/null || true
  test -z "$pid" || wait "$pid" 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT
env -u ATUIN_HOST -u ATUIN_PORT -u FANG_ATUIN_PATH_PREFIX -u FANG_ATUIN_LISTEN_BACKLOG \
  ./bazel-bin/fang_atuin > "$tmp/server.log" 2>&1 &
pid=$!
for i in $(seq 1 50); do
  if curl --noproxy '*' --silent --fail --max-time 1 --output /dev/null http://127.0.0.1:8888/healthz; then break; fi
  kill -0 "$pid"
  sleep .1
done
kill -0 "$pid"
curl --noproxy '*' --silent --show-error --fail --max-time 3 --http1.1 -D "$tmp/headers" -o "$tmp/body" http://127.0.0.1:8888/healthz
printf '%s' '{"status":"healthy"}' > "$tmp/expected"
cmp "$tmp/body" "$tmp/expected"
tr -d '\r' < "$tmp/headers" > "$tmp/headers.lf"
curl --noproxy '*' --silent --show-error --fail --max-time 3 --http1.1 --head http://127.0.0.1:8888/healthz > "$tmp/head"
tr -d '\r' < "$tmp/head" > "$tmp/head.lf"
for headers in "$tmp/headers.lf" "$tmp/head.lf"; do
  grep -Eiq '^HTTP/1\.1 200' "$headers"
  for header in 'content-type: application/json' 'atuin-version: 18.29.0' 'x-clacks-overhead: GNU Terry Pratchett, Kris Nova'; do
    grep -Fxiq "$header" "$headers"
  done
done
grep -Fxiq 'content-length: 20' "$tmp/headers.lf"
# The pinned Fang HEAD serializer omits Content-Length. Do not equate it
# with the upstream GET metadata until the transport behavior is reconciled.
if grep -Eiq '^content-length:' "$tmp/head.lf"; then
  echo 'HEAD length behavior changed; update the compatibility witness'
  exit 1
fi
for path in /api/v0/capabilities /api/v0/record /login; do
  test "$(curl --noproxy '*' --silent --show-error --max-time 3 -o "$tmp/miss" -w '%{http_code}' "http://127.0.0.1:8888$path")" = 404
done
for path in /login /register /api/v0/record; do
  test "$(curl --noproxy '*' --silent --show-error --max-time 3 -X POST -H 'Content-Type: application/json' --data '{}' -o "$tmp/miss" -w '%{http_code}' "http://127.0.0.1:8888$path")" = 404
done
kill -0 "$pid"
printf 'Health GET/HEAD and unimplemented sync route witnesses passed\n'

# Exercise the actual alternate loopback listener without accepting any
# non-loopback bind or changing the ordinary response envelope.
kill "$pid"
wait "$pid" 2>/dev/null || true
pid=
env -u FANG_ATUIN_PATH_PREFIX ATUIN_HOST=127.0.0.1 ATUIN_PORT=18888 FANG_ATUIN_LISTEN_BACKLOG=4096 \
  ./bazel-bin/fang_atuin > "$tmp/alternate.log" 2>&1 &
pid=$!
for i in $(seq 1 50); do
  if curl --noproxy '*' --silent --fail --max-time 1 --output /dev/null http://127.0.0.1:18888/healthz; then break; fi
  kill -0 "$pid"
  sleep .1
done
kill -0 "$pid"
curl --noproxy '*' --silent --show-error --fail --max-time 3 --http1.1 -D "$tmp/alternate.headers" \
  -o "$tmp/alternate.body" http://127.0.0.1:18888/healthz
cmp "$tmp/body" "$tmp/alternate.body"
tr -d '\r' < "$tmp/alternate.headers" > "$tmp/alternate.headers.lf"
for header in 'content-type: application/json' 'atuin-version: 18.29.0' 'content-length: 20'; do
  grep -Fxiq "$header" "$tmp/alternate.headers.lf"
done
test "$(curl --noproxy '*' --silent --show-error --max-time 3 -o "$tmp/miss" -w '%{http_code}' \
  http://127.0.0.1:18888/api/v0/record)" = 404
kill "$pid"
wait "$pid" 2>/dev/null || true
pid=

# Like the stock environment source, empty host and port are unset.
env -u FANG_ATUIN_PATH_PREFIX -u FANG_ATUIN_LISTEN_BACKLOG ATUIN_HOST= ATUIN_PORT= \
  ./bazel-bin/fang_atuin > "$tmp/empty.log" 2>&1 &
pid=$!
for i in $(seq 1 50); do
  if curl --noproxy '*' --silent --fail --max-time 1 --output /dev/null http://127.0.0.1:8888/healthz; then break; fi
  kill -0 "$pid"
  sleep .1
done
kill -0 "$pid"
curl --noproxy '*' --silent --show-error --fail --max-time 3 -o "$tmp/empty.body" http://127.0.0.1:8888/healthz
cmp "$tmp/body" "$tmp/empty.body"
kill "$pid"
wait "$pid" 2>/dev/null || true
pid=

# All inputs are synthetic. A malformed present value must exit promptly
# with the static category; a timeout, signal or unrelated bind failure is
# not a passing refusal. Never print the supplied input or error stream.
expect_config_refusal() {
  local expected="$1"
  shift
  local code=0
  timeout 3 env -u ATUIN_HOST -u ATUIN_PORT -u FANG_ATUIN_PATH_PREFIX -u FANG_ATUIN_LISTEN_BACKLOG \
    "$@" ./bazel-bin/fang_atuin > "$tmp/refused.log" 2>&1 || code=$?
  test "$code" -eq 1
  grep -aFq "$expected" "$tmp/refused.log"
  if grep -aFq 'synthetic-config-marker' "$tmp/refused.log"; then
    echo 'Standalone configuration diagnostic exposed a supplied value'
    exit 1
  fi
}
expect_config_refusal 'unsupported listen host' ATUIN_HOST=0.0.0.0
expect_config_refusal 'unsupported listen host' ATUIN_HOST=synthetic-config-marker
expect_config_refusal 'unsupported listen host' ATUIN_HOST=$'\xff'
expect_config_refusal 'listen port out of range' ATUIN_PORT=0
expect_config_refusal 'listen port out of range' ATUIN_PORT=65536
expect_config_refusal 'invalid listen port' ATUIN_PORT=08888
expect_config_refusal 'invalid listen port' ATUIN_PORT=synthetic-config-marker
expect_config_refusal 'invalid listen port' 'ATUIN_PORT=tcp://127.0.0.1:8888'
expect_config_refusal 'invalid listen port' ATUIN_PORT=$'\xff'
expect_config_refusal 'invalid listen backlog' FANG_ATUIN_LISTEN_BACKLOG=
expect_config_refusal 'invalid listen backlog' FANG_ATUIN_LISTEN_BACKLOG=synthetic-config-marker
expect_config_refusal 'listen backlog out of range' FANG_ATUIN_LISTEN_BACKLOG=0
expect_config_refusal 'invalid listen backlog' FANG_ATUIN_LISTEN_BACKLOG=$'\xff'
expect_config_refusal 'listen backlog out of range' FANG_ATUIN_LISTEN_BACKLOG=4097
printf 'Standalone loopback listener environment witnesses passed\n'
