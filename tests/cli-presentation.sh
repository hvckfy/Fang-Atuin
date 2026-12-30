#!/usr/bin/env bash
set -euo pipefail

# Exact non-serving process cases against the already-built binary. No
# inherited application configuration; the synthetic invalid listener
# settings also make any accidental entry into service setup fail.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

expect_presentation() {
  local expected="$1"
  local label="$2"
  shift 2
  local code=0
  (
    ulimit -S -f 64 || exit 1
    timeout --kill-after=1s 3s env -i \
      ATUIN_HOST=synthetic-cli-presentation-marker ATUIN_PORT=0 \
      ./bazel-bin/fang_atuin "$@"
  ) > "$tmp/stdout" 2> "$tmp/stderr" || code=$?
  if test "$code" -ne 0 || test -s "$tmp/stderr" ||
     ! cmp -s "$tmp/stdout" "fixtures/cli-presentation/$expected"; then
    printf 'CLI presentation mismatch: %s (exit %s); expected exact stdout and empty stderr\n' "$label" "$code" >&2
    exit 1
  fi
  printf 'CLI presentation passed: %s\n' "$label"
}

expect_presentation expected-help.txt help-short -h
expect_presentation expected-help.txt help-long --help
expect_presentation expected-version.txt version-short -V
expect_presentation expected-version.txt version-long --version
expect_presentation expected-start-help.txt start-help-short start -h
expect_presentation expected-start-help.txt start-help-long start --help
