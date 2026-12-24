"""Hosted negative controls of the production admission theorems."""

import os
import re
import subprocess
from pathlib import Path

source = Path("src/policy.rt")
original = source.read_bytes()
command = [
    "bazel", "build", "--color=no", "--sandbox_default_allow_network=false",
    "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
    "//:atuin_record_codec",
]
cases = [
    ("document_bytes", b"{ size <= 65536 }", b"{ size < 65536 }"),
    ("document_bytes", b"{ size <= 65536 }", b"{ size <= 65537 }"),
    ("record_count", b"{ count <= 128 }", b"{ count < 128 }"),
    ("record_count", b"{ count <= 128 }", b"{ count <= 129 }"),
    ("field_bytes", b"{ size <= limit }", b"{ size < limit }"),
]
# Same exact pinned diagnostic gate used by the schema snapshot package.
try:
    for name, old, new in cases:
        assert original.count(old) == 1
        source.write_bytes(original.replace(old, new))
        print(f"Checking {name}: {new!r}", flush=True)
        run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(run.stdout, flush=True)
        expected = "error: " + chr(96) + f"policy-{name}" + chr(96) + " has goals that its tactic doesn't prove"
        matches = re.findall(
            "^" + re.escape(expected) + r"\n +--> src/policy\.rt:\d+:\d+$", run.stdout, re.MULTILINE
        )
        errors = re.findall(r"^error: .*", run.stdout, re.MULTILINE)
        failures = [
            line for line in run.stdout.splitlines()
            if line.startswith("ERROR: ") and line != "ERROR: Build did NOT complete successfully"
        ]
        if not (
            run.returncode == 1 and matches and len(matches) == len(errors)
            and failures and all("error executing RattleTheorem command" in line for line in failures)
        ):
            raise SystemExit("Mutation not rejected by the exact production theorem")
        source.write_bytes(original)
finally:
    source.write_bytes(original)

assert source.read_bytes() == original
subprocess.run(command, check=True)
assert source.read_bytes() == original
