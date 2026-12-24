#!/usr/bin/env bash
set -euo pipefail

tmp=$(mktemp -d)
pid=
cleanup() {
  test -z "$pid" || kill "$pid" 2>/dev/null || true
  test -z "$pid" || wait "$pid" 2>/dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT
./bazel-bin/fang_atuin > "$tmp/server.log" 2>&1 &
pid=$!
for i in $(seq 1 50); do
  if curl --silent --fail --max-time 1 --output /dev/null http://127.0.0.1:8888/healthz; then break; fi
  kill -0 "$pid"
  sleep .1
done
kill -0 "$pid"
curl --silent --show-error --fail --max-time 3 --http1.1 -D "$tmp/headers" -o "$tmp/body" http://127.0.0.1:8888/healthz
printf '%s' '{"status":"healthy"}' > "$tmp/expected"
cmp "$tmp/body" "$tmp/expected"
tr -d '\r' < "$tmp/headers" > "$tmp/headers.lf"
curl --silent --show-error --fail --max-time 3 --http1.1 --head http://127.0.0.1:8888/healthz > "$tmp/head"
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
  test "$(curl --silent --show-error --max-time 3 -o "$tmp/miss" -w '%{http_code}' "http://127.0.0.1:8888$path")" = 404
done
for path in /login /register /api/v0/record; do
  test "$(curl --silent --show-error --max-time 3 -X POST -H 'Content-Type: application/json' --data '{}' -o "$tmp/miss" -w '%{http_code}' "http://127.0.0.1:8888$path")" = 404
done
kill -0 "$pid"
printf 'Health GET/HEAD and unimplemented sync route witnesses passed\n'
