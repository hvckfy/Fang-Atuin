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
needle = b"{ rows <= 22 }"
if original.count(needle) != 1:
    raise SystemExit("Expected the exact production ledger_count body")
command = [
    "bazel", "build", "--color=no", "--sandbox_default_allow_network=false",
    "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
    "//:atuin_postgres_schema",
]
# Match the pinned Rattle CLI diagnostic, as exercised by the Fang RESP proof
# mutation control at https://github.com/hvckfy/Rattle-Fang/pull/468.
expected = "error: `policy-ledger_count` has goals that its tactic doesn't prove"
theorem = re.compile(
    "^" + re.escape(expected) + r"\n +--> src/policy\.rt:\d+:\d+$",
    re.MULTILINE,
)
try:
    for body in (b"{ rows < 22 }", b"{ rows <= 23 }"):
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
finally:
    source.write_bytes(original)

if source.read_bytes() != original:
    raise SystemExit("Source restoration failed")
# Restore and build the exact original production source after both failures.
subprocess.run(command, check=True)
if source.read_bytes() != original:
    raise SystemExit("Restored proof build changed the source")
PY2
