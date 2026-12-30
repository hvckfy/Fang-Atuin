#!/usr/bin/env python3
"""Exercise the existing explicit start CLI on owned disposable loopback listeners."""
import http.client
from pathlib import Path
import re
import resource
import signal
import socket
import subprocess
import sys
import tempfile
import time

HOST = "127.0.0.1"
BINARY = "./bazel-bin/fang_atuin"
MARKER = "synthetic-start-marker"


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def reserve():
    # Keep the port allocated until just before the owned process is started.
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((HOST, 0))
        return sock
    except BaseException:
        sock.close()
        raise


def listener_rows(port):
    # Limit inspection to the fixture's selected port on this runner.
    result = subprocess.run(
        ["ss", "-H", "-ltnp", f"sport = :{port}"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=1, check=False,
    )
    require(result.returncode == 0, "could not inspect fixture listener")
    require(len(result.stdout) <= 8192, "unexpected listener output size")
    return result.stdout.splitlines()


def is_owned(proc, port):
    rows = listener_rows(port)
    if not rows:
        return False
    require(len(rows) == 1, "competing fixture listener")
    fields = rows[0].split(None, 5)
    require(len(fields) == 6 and fields[0] == b"LISTEN",
            "unexpected fixture listener shape")
    require(fields[3] == f"{HOST}:{port}".encode("ascii"),
            "fixture listener is not IPv4 loopback")
    pids = set(re.findall(rb"\bpid=(\d+)\b", fields[5]))
    require(pids == {str(proc.pid).encode("ascii")}, "listener is not owned child")
    return True


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


class HealthWallDeadline(Exception):
    pass


def expire_health_request(_signum, _frame):
    raise HealthWallDeadline()


def verify_health(port, expected):
    conn = http.client.HTTPConnection(HOST, port, timeout=2)
    try:
        # This standalone Linux fixture executes requests on its main thread.
        # Unlike the socket's inactivity timeout, a one-shot real-time alarm
        # bounds the whole request, including slow-trickle headers and body.
        require(signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0),
                "unexpected existing health alarm")
        require(signal.SIGALRM not in signal.pthread_sigmask(signal.SIG_BLOCK, set()),
                "health alarm signal is blocked")
        previous_handler = signal.signal(signal.SIGALRM, expire_health_request)
        try:
            try:
                deadline = time.monotonic() + 3.0
                signal.setitimer(signal.ITIMER_REAL, 3.0)
                conn.request("GET", "/healthz", headers={"Connection": "close"})
                reply = conn.getresponse()
                require(reply.status == 200 and reply.version == 11, "start health status/header")
                fields = reply.getheaders()
                for name, value in (
                    ("content-type", "application/json"),
                    ("content-length", "20"),
                    ("atuin-version", "18.29.0"),
                    ("x-clacks-overhead", "GNU Terry Pratchett, Kris Nova"),
                ):
                    require([v for k, v in fields if k.lower() == name] == [value],
                            "start health header mismatch")
                require(not any(k.lower() == "transfer-encoding" for k, _ in fields),
                        "start health unexpected transfer coding")
                require(reply.read(21) == expected, "start health body mismatch")
                require(time.monotonic() < deadline, "start health absolute request deadline")
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0.0)
        except HealthWallDeadline:
            raise AssertionError("start health absolute request deadline") from None
        finally:
            signal.signal(signal.SIGALRM, previous_handler)
    finally:
        conn.close()


def positive(label, args, override, expected):
    with reserve() as fallback, reserve() as target:
        port = target.getsockname()[1]
        fallback_port = fallback.getsockname()[1]
        require(port != fallback_port and not listener_rows(port),
                "selected fixture port occupied")
        env = {"ATUIN_HOST": HOST, "ATUIN_PORT": str(fallback_port if override else port)}
        # For override cases the valid environment port stays reserved but
        # not listening; ignoring the explicit CLI port cannot pass.
        argv = [BINARY, *[str(port) if value == "{port}" else value for value in args]]
        target.close()
        proc = subprocess.Popen(
            argv, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                require(proc.poll() is None, "start exited before readiness")
                if is_owned(proc, port):
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("start loopback readiness timeout")
            verify_health(port, expected)
            require(proc.poll() is None and is_owned(proc, port),
                    "owned start listener disappeared")
            require(not listener_rows(fallback_port), "unexpected fallback listener")
        finally:
            stop(proc)
        require(not listener_rows(port), "owned start listener not released")
    print(f"Explicit start passed: {label}")


def cap_diagnostics():
    # This fixture is a single-threaded Linux process. Bound the disposable
    # diagnostic file even if the child regresses and prints excessively.
    _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    maximum = 65536 if hard == resource.RLIM_INFINITY else min(65536, hard)
    resource.setrlimit(resource.RLIMIT_FSIZE, (maximum, hard))


def negative(label, args, env_overrides, expected):
    # Keep the only valid selected port reserved, not listening, throughout
    # each failure case. No non-loopback address is passed to the executable.
    with reserve() as guard, tempfile.TemporaryFile() as logs:
        port = str(guard.getsockname()[1])
        env = {"ATUIN_HOST": HOST, "ATUIN_PORT": port, **env_overrides}
        argv = [BINARY, *[value.replace("{port}", port) for value in args]]
        proc = subprocess.Popen(
            argv, env=env, stdin=subprocess.DEVNULL, stdout=logs,
            stderr=subprocess.STDOUT, preexec_fn=cap_diagnostics,
        )
        try:
            try:
                code = proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                raise AssertionError("explicit start refusal timed out") from None
        finally:
            stop(proc)
        logs.seek(0)
        data = logs.read(4097)
        require(code == 1 and len(data) <= 4096 and expected in data
                and MARKER.encode("ascii") not in data, "explicit start refusal mismatch")
        require(not listener_rows(int(port)), "refused start left a listener")
    print(f"Explicit start refusal passed: {label}")


def main():
    expected = Path("fixtures/openapi-health/expected-health.json").read_bytes()
    require(expected == b'{"status":"healthy"}', "unexpected health golden")
    for label, args, override in (
        ("bare", ["start"], False),
        ("host-only", ["start", "--host", HOST], False),
        ("short-port", ["start", "-p", "{port}"], True),
        ("long-port", ["start", "--port", "{port}"], True),
        ("host-first", ["start", "--host", HOST, "--port", "{port}"], True),
        ("port-first", ["start", "--port", "{port}", "--host", HOST], True),
    ):
        positive(label, args, override, expected)

    for label, args, overrides, category in (
        ("missing-port", ["start", "--port"], {}, b"invalid listener command"),
        ("duplicate-port", ["start", "--port", "{port}", "-p", "{port}"], {},
         b"invalid listener command"),
        ("joined-port", ["start", "--port={port}"], {}, b"invalid listener command"),
        ("extra-token", ["start", "--host", HOST, "--port", "{port}", "--extra"], {},
         b"invalid listener command"),
        ("mixed-help", ["start", "--port", "{port}", "--help"], {}, b"invalid listener command"),
        ("invalid-host", ["start", "--host", MARKER], {}, b"unsupported listen host"),
        ("invalid-port", ["start", "-p", MARKER], {}, b"invalid listen port"),
        ("out-of-range-port", ["start", "-p", "65536"], {}, b"listen port out of range"),
        ("malformed-env-host", ["start", "--host", HOST, "-p", "{port}"], {"ATUIN_HOST": MARKER},
         b"unsupported listen host"),
        ("malformed-env-port", ["start", "-p", "{port}"], {"ATUIN_PORT": MARKER},
         b"invalid listen port"),
    ):
        negative(label, args, overrides, category)


if __name__ == "__main__":
    try:
        main()
    except AssertionError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from None
    except (OSError, ValueError, subprocess.SubprocessError, http.client.HTTPException):
        print("Explicit start fixture infrastructure failure", file=sys.stderr)
        raise SystemExit(1) from None
