"""Hosted command witness for actual prefix mounting, not a benchmark."""
import http.client
from pathlib import Path
import re
import socket
import subprocess
import time

BINARY = Path("bazel-bin/fang_atuin").absolute()
HOST = "127.0.0.1"
PORT = 8888
NAME = b"FANG_ATUIN_PATH_PREFIX"
ENV = {b"PATH": b"/usr/bin:/bin", b"LANG": b"C.UTF-8", b"LC_ALL": b"C.UTF-8"}
HEALTH = b'{"status":"healthy"}'
OUTER = {"atuin-version": "18.29.0",
         "x-clacks-overhead": "GNU Terry Pratchett, Kris Nova"}
FALLBACK = b"404 not found"


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def listeners():
    result = subprocess.run(["ss", "-H", "-ltnp", "sport = :8888"], capture_output=True,
                            text=True, timeout=5, check=False)
    require(result.returncode == 0, "could not inspect loopback listener")
    return result.stdout.splitlines()


def is_owned(proc, absent=False):
    require(proc.poll() is None, "command exited before serving")
    rows = listeners()
    if not rows and absent:
        return False
    require(len(rows) == 1, "missing or competing loopback listener")
    columns = rows[0].split()
    require(len(columns) >= 5 and columns[0] == "LISTEN"
            and columns[3] == "127.0.0.1:8888"
            and re.search(r"\bpid=" + str(proc.pid) + r",", rows[0]) is not None,
            "listener is not the owned command")
    return True


def request(method, path, timeout=2):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    try:
        conn.request(method, path, headers={"Connection": "close",
                     "X-Atuin-Capabilities-Known": "stale", "X-Atuin-Capabilities-Enforce": "1"})
        response = conn.getresponse()
        data = response.read(4097)
        require(len(data) <= 4096, "response exceeds finite witness bound")
        return response.status, tuple(response.getheaders()), data
    finally:
        conn.close()


def field(headers, name):
    return [value for key, value in headers if key.lower() == name]


def verify_outer(headers):
    for key, value in OUTER.items():
        require(field(headers, key) == [value], "wrong or repeated outer metadata")
    require(not field(headers, "x-atuin-capabilities-available"), "unexpected capability header")


def verify_health(method, result):
    status, headers, body = result
    require(status == 200, "wrong health status")
    verify_outer(headers)
    require(field(headers, "content-type") == ["application/json"]
            and not field(headers, "allow"), "wrong health response fields")
    if method == "GET":
        require(body == HEALTH and field(headers, "content-length") == ["20"], "wrong health GET body/length")
    else:
        # Preserve the existing known HEAD Content-Length difference
        # from stock; the Python HEAD reader is not a raw-wire body proof.
        require(body == b"" and field(headers, "content-length") == [], "changed HEAD metadata")


def verify_miss(method, expected, result):
    status, headers, body = result
    require(status == expected, "wrong command route miss status")
    verify_outer(headers)
    if expected == 404:
        require(field(headers, "content-type") == ["text/plain; charset=utf-8"]
                and not field(headers, "allow"), "wrong path-miss metadata")
        if method == "HEAD":
            require(body == b"" and field(headers, "content-length") == [], "changed HEAD miss metadata")
        else:
            require(body == FALLBACK and field(headers, "content-length") == ["13"],
                    "wrong path-miss body or length")
    else:
        # Preserve the actual pinned Fang method list, including its
        # spacing. Stock Axum spells this list GET,HEAD.
        require(expected == 405 and field(headers, "allow") == ["GET, HEAD"]
                and not field(headers, "content-type") and body == b"",
                "wrong method-miss body or metadata")


def parse_wire_response(raw):
    require(type(raw) is bytes and 0 < len(raw) <= 4096,
            "wrong bounded raw response")
    head, separator, body = raw.partition(b"\r\n\r\n")
    require(separator == b"\r\n\r\n", "missing raw response header boundary")
    lines = head.split(b"\r\n")
    status = re.fullmatch(rb"HTTP/1\.1 ([0-9]{3}) [\x20-\x7e]*", lines[0])
    require(status is not None, "wrong raw HTTP/1.1 status")
    headers = []
    for line in lines[1:]:
        key, colon, value = line.partition(b":")
        require(colon == b":" and re.fullmatch(rb"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+", key) is not None
                and re.fullmatch(rb"[\t\x20-\x7e]*", value) is not None,
                "wrong raw response header shape")
        headers.append((key.decode("ascii"), value.strip(b" \t").decode("ascii")))
    require(not field(headers, "transfer-encoding"), "unexpected raw transfer coding")
    return int(status.group(1)), tuple(headers), body


def wire_request(method, target):
    # Only ordinary synthetic health and path-miss requests to this owned
    # loopback command. Do not rely on an HTTP client's HEAD body handling.
    require(method in ("GET", "HEAD") and
            re.fullmatch(r"(?:/sync-ci|/v1/team-A_2)?/(?:healthz|ci-reference-no-route)", target) is not None,
            "wrong bounded ordinary raw target")
    request_bytes = (method + " " + target + " HTTP/1.1\r\nHost: 127.0.0.1:8888\r\n"
                     "Connection: close\r\n\r\n").encode("ascii")
    deadline = time.monotonic() + 3
    with socket.create_connection((HOST, PORT), timeout=2) as connection:
        remaining = deadline - time.monotonic()
        require(remaining > 0, "ordinary raw request deadline expired")
        connection.settimeout(remaining)
        connection.sendall(request_bytes)
        raw = bytearray()
        while True:
            remaining = deadline - time.monotonic()
            require(remaining > 0, "ordinary raw response deadline expired")
            connection.settimeout(remaining)
            piece = connection.recv(4097 - len(raw))
            if not piece:
                require(time.monotonic() <= deadline, "ordinary raw response deadline expired")
                break
            raw.extend(piece)
            require(len(raw) <= 4096, "ordinary raw response exceeds bound")
    return parse_wire_response(bytes(raw))


def raw_body_controls():
    # A finite positive parser control plus a synthetic extra-body refusal.
    # This proves the witness does not silently suppress HEAD wire bytes.
    header = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
              b"Atuin-Version: 18.29.0\r\nX-Clacks-Overhead: GNU Terry Pratchett, Kris Nova\r\n"
              b"Connection: close\r\n\r\n")
    verify_health("HEAD", parse_wire_response(header))
    try:
        verify_health("HEAD", parse_wire_response(header + HEALTH))
    except AssertionError:
        pass
    else:
        raise AssertionError("ordinary raw HEAD witness accepted extra body bytes")


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
            raise AssertionError("command did not terminate after fixture")
    require(not listeners(), "listener survived fixture")


def run_profile(prefix):
    require(not listeners(), "fixture port is occupied")
    env = dict(ENV)
    if prefix is not None:
        env[NAME] = prefix
    root = "" if prefix is None else prefix.decode("ascii")
    path = root + "/healthz"
    with subprocess.Popen([str(BINARY)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, env=env) as proc:
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if is_owned(proc, absent=True):
                    try:
                        result = request("GET", path, timeout=0.5)
                    except (OSError, http.client.HTTPException):
                        time.sleep(0.1)
                        continue
                    verify_health("GET", result)
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("command health readiness expired")
            checks = [("GET", path, 200), ("HEAD", path, 200), ("GET", path + "?probe=1", 200),
                      ("POST", path, 405), ("OPTIONS", path, 405), ("PUT", path, 405),
                      ("GET", path + "/", 404), ("HEAD", path + "/", 404)]
            for route in ("/api/v0/capabilities", "/api/v0/record", "/login", "/register"):
                checks.append(("GET", root + route, 404))
                checks.append(("POST", root + route, 404))
                checks.append(("HEAD", root + route, 404))
            if root:
                checks.extend((("GET", "/healthz", 404), ("HEAD", "/healthz", 404),
                               ("GET", root + "//healthz", 404), ("GET", root + "X/healthz", 404),
                               ("GET", "/", 404), ("GET", root, 404)))
            for method, target, expected in checks:
                is_owned(proc)
                result = request(method, target)
                require(result[0] == expected, "wrong command route status")
                if expected == 200:
                    verify_health(method, result)
                else:
                    verify_miss(method, expected, result)
            # Keep all existing decoded response checks. Add only four
            # ordinary raw HTTP/1.1 cases for this already-owned profile.
            for method in ("GET", "HEAD"):
                is_owned(proc)
                verify_health(method, wire_request(method, path))
                is_owned(proc)
                verify_miss(method, 404, wire_request(method, root + "/ci-reference-no-route"))
            require(proc.poll() is None, "command stopped during fixture")
        finally:
            stop(proc)


def invalid_profile(prefix):
    require(not listeners(), "fixture port is occupied before invalid config")
    env = dict(ENV)
    env[NAME] = prefix
    # Deliberately pass bytes, including non-UTF-8; a malformed setting may
    # never silently become an absent/default root prefix. No caller-supplied
    # env or payload appears in the fixture log.
    result = subprocess.run([str(BINARY)], stdin=subprocess.DEVNULL, capture_output=True,
                            env=env, timeout=3, check=False)
    require(result.returncode == 1 and
            b"invalid mount path prefix" in result.stderr + result.stdout,
            "invalid configuration did not fail before serving")
    require(not listeners(), "invalid configuration left a listener")


def main():
    require(BINARY.is_file(), "native command not built")
    raw_body_controls()
    for prefix in (None, b"", b"/sync-ci", b"/v1/team-A_2"):
        run_profile(prefix)
    for prefix in (b"/", b"relative", b"/a//b", b"/a/", b"/a%2fb", b"/a?b",
                   b"/a\\b", b"/\xff", b"/" + b"a" * 33, b"/a/b/c/d/e/f/g/h/i",
                   (b"/" + b"a" * 31) * 4 + b"a"):
        invalid_profile(prefix)
    print("Actual command prefix and outer-response witnesses: four mounted profiles, sixteen ordinary raw-wire cases, eleven malformed settings rejected",
          flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Assertions are static; do not dump process output or environment.
        if isinstance(exc, AssertionError):
            print("Prefix command witness failed: " + str(exc), flush=True)
        else:
            print("Prefix command witness infrastructure failure: " + type(exc).__name__, flush=True)
        raise SystemExit(1) from None
