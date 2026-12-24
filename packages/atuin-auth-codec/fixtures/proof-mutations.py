"""Hosted exact semantic controls in a disposable committed source snapshot."""
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "packages/atuin-auth-codec"
LIBRARY = "atuin_auth_codec"
CASES = (
    ("document_bytes", "{ size <= 16384 }", "{ size < 16384 }"),
    ("new_username_size", "{ size >= 1 && size <= 32 }", "{ size >= 0 && size <= 32 }"),
    ("new_username_size", "{ size >= 1 && size <= 32 }", "{ size >= 1 && size < 32 }"),
    ("username_byte", "|| byte == 45", "|| byte == 95"),
    ("password_bytes", "{ size <= 1024 }", "{ size < 1024 }"),
    ("password_bytes", "{ size <= 1024 }", "{ size <= 1025 }"),
    ("add_width", "if width > limit - used", "if width >= limit - used"),
    ("bmp_width", "if code <= 127", "if code <= 126"),
    ("surrogate_pair", "low >= 56320 && low <= 57343", "low >= 56319 && low <= 57343"),
    ("header_byte", "|| byte == 9 }", "|| byte == 10 }"),
    ("token_scheme", "a == 84 && b == 111", "a == 116 && b == 111"),
    ("token_scheme", "separator == 32 }", "separator == 9 }"),
    ("header_bytes", "{ size <= 8192 }", "{ size < 8192 }"),
    ("decode_output_size", "expected <= 1024 && expected == supplied", "expected <= 1025 && expected == supplied"),
    ("decode_output_size", "expected <= 1024 && expected == supplied", "expected <= 1024 && expected <= supplied"),
    ("surrogate_scalar", "Some(65536 + (high as u32", "Some(65535 + (high as u32"),
    ("surrogate_scalar", "* 1024 + (low as u32", "* 1023 + (low as u32"),
    ("continuation", "{ (128 + value % 64) as u8 }", "{ (128 + value % 63) as u8 }"),
    ("utf8_lead", "width == 2 && code >= 128", "width == 2 && code >= 129"),
    ("utf8_lead", "Some((192 + code / 64) as u8)", "Some((193 + code / 64) as u8)"),
    ("utf8_lead", "(code <= 55295 || code >= 57344)", "(code <= 55295 || code >= 57343)"),
)
EQUIVALENTS = (
    ("if width > limit - used", "if limit - used < width"),
    ("expected <= 1024 && expected == supplied", "supplied == expected && 1024 >= expected"),
)


def replace_one(source, old, new):
    if old == new or source.count(old) != 1:
        raise AssertionError("ambiguous semantic mutation anchor")
    return source.replace(old, new, 1)


def build(directory, negative=False):
    flags = ["--keep_going"] if negative else []
    command = [
        "bazel", "build", *flags, "--color=no", "--curses=no",
        "--sandbox_default_allow_network=false",
        "--override_module=rattle=" + os.environ["RATTLE_WORKSPACE"],
        "//:" + LIBRARY,
    ]
    completed = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, timeout=1200)
    print(completed.stdout, flush=True)
    return completed


def require_rejection(run, name):
    diagnostic = (r"^error: \x60policy-" + re.escape(name) + r"\x60"
                  + r" has goals that its tactic doesn't prove\n[ ]+--> src/policy\.rt:\d+:\d+$")
    errors = re.findall(r"^error: .*", run.stdout, re.MULTILINE)
    matches = re.findall(diagnostic, run.stdout, re.MULTILINE)
    if run.returncode != 1 or not matches or len(matches) != len(errors):
        raise AssertionError("missing exact semantic proof rejection for " + name)
    action_errors = list(re.finditer(r"^ERROR: .*", run.stdout, re.MULTILINE))
    owners = set()
    for i, error in enumerate(action_errors):
        if error.group() == "ERROR: Build did NOT complete successfully":
            continue
        owner = re.search(
            r"Checking the theorem of (//:" + re.escape(LIBRARY) + r"(?:\.tests)?) failed: .*"
            r"error executing RattleTheorem command \(from _library rule target \1\)",
            error.group())
        end = action_errors[i + 1].start() if i + 1 < len(action_errors) else len(run.stdout)
        if not owner or not re.search(diagnostic, run.stdout[error.end():end], re.MULTILINE):
            raise AssertionError("unattributed theorem/action rejection for " + name)
        owners.add(owner.group(1))
    if owners != {"//:" + LIBRARY, "//:" + LIBRARY + ".tests"}:
        raise AssertionError("both actual theorem owners must reject " + name)


def main():
    snapshot = subprocess.check_output(
        ["git", "archive", "HEAD", "--", PACKAGE], cwd=ROOT.parents[1], timeout=60)
    with tempfile.TemporaryDirectory(prefix="atuin-auth-proof-") as directory:
        root = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(snapshot), mode="r:") as archive:
            archive.extractall(root, filter="data")
        work = root / PACKAGE
        source = work / "src/policy.rt"
        original = source.read_bytes().decode("utf-8")
        try:
            for old, new in EQUIVALENTS:
                source.write_bytes(replace_one(original, old, new).encode("utf-8"))
                if build(work).returncode != 0:
                    raise AssertionError("equivalent checked width/output guard did not prove")
                print("Equivalent checked width/output guard accepted", flush=True)
                source.write_bytes(original.encode("utf-8"))
            for name, old, new in CASES:
                source.write_bytes(replace_one(original, old, new).encode("utf-8"))
                require_rejection(build(work, negative=True), name)
                print("Both production and test theorem reject " + name, flush=True)
                source.write_bytes(original.encode("utf-8"))
            if build(work).returncode != 0:
                raise AssertionError("restored original bounds did not prove")
            print("Restored original bounds accepted", flush=True)
        finally:
            source.write_bytes(original.encode("utf-8"))
            subprocess.run(["bazel", "shutdown"], cwd=work, check=False, timeout=60)


if __name__ == "__main__":
    main()
