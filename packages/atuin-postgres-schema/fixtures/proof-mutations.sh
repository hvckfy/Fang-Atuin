#!/usr/bin/env bash
# Run only after the unchanged source passes its proof and actual tests.
set -euo pipefail
python3 -I - <<'PY2'
import os
import re
import subprocess
from pathlib import Path

source = Path("src/policy.rt")
original = source.read_bytes()
mutations = [
    ("ledger_count", b"{ rows <= 22 }", (b"{ rows < 22 }", b"{ rows <= 23 }")),
    ("store_fact_count", b"{ 8 <= fields && fields <= 8 }",
        (b"{ 7 <= fields && fields <= 8 }", b"{ 8 <= fields && fields <= 9 }")),
    ("account_fact_count", b"{ 10 <= fields && fields <= 10 }",
        (b"{ 9 <= fields && fields <= 10 }", b"{ 10 <= fields && fields <= 11 }")),
    ("history_fact_count", b"{ 11 <= fields && fields <= 11 }",
        (b"{ 10 <= fields && fields <= 11 }", b"{ 11 <= fields && fields <= 12 }")),
]
command = [
    "bazel", "build", "--color=no", "--sandbox_default_allow_network=false",
    "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
    "//:atuin_postgres_schema",
]
# Match the pinned Rattle CLI diagnostic, as exercised by the Fang RESP proof
# mutation control at https://github.com/hvckfy/Rattle-Fang/pull/468.
def attempt(name, needle, body):
    expected = "error: `policy-" + name + "` has goals that its tactic doesn't prove"
    theorem = re.compile(
        "^" + re.escape(expected) + r"\n +--> src/policy\.rt:\d+:\d+$",
        re.MULTILINE,
    )
    source.write_bytes(original.replace(needle, body))
    print("Checking invalid body:", body.decode("ascii"), flush=True)
    run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(run.stdout, flush=True)
    matches = theorem.findall(run.stdout)
    errors = re.findall(r"^error: .*", run.stdout, re.MULTILINE)
    failures = [
        line for line in run.stdout.splitlines()
        if line.startswith("ERROR: ") and line != "ERROR: Build did NOT complete successfully"
    ]
    if not (
        run.returncode == 1 and matches and len(matches) == len(errors)
        and failures
        and all("error executing RattleTheorem command" in line for line in failures)
    ):
        raise SystemExit("Mutation not rejected by the exact production theorem")
    source.write_bytes(original)

try:
    for name, needle, bodies in mutations:
        if original.count(needle) != 1:
            raise SystemExit("Expected the exact production " + name + " body")
        for body in bodies:
            attempt(name, needle, body)
finally:
    source.write_bytes(original)

if source.read_bytes() != original:
    raise SystemExit("Source restoration failed")
# Restore and build the exact original production source after all failures.
subprocess.run(command, check=True)
if source.read_bytes() != original:
    raise SystemExit("Restored proof build changed the source")
PY2
