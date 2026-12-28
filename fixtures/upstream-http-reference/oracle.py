"""CI-only HTTP reference observations from the pinned original Atuin server.

No Fang process, benchmark, account creation, real credentials or DB parity.
The stock binary is the oracle; this validator checks finite HTTP observations
and refuses scope drift. All server state and raw logs stay in disposable dirs.
"""
import argparse
from contextlib import closing
from dataclasses import dataclass
import hashlib
import http.client
import json
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import tarfile
import tempfile
import time


VERSION = "18.29.0"
UPSTREAM_COMMIT = "d57805f70157da858c3d7fb6644315cc7720f1dc"
ARCHIVE_SHA256 = "ed0031df2c4b641b9b172c92fdcb46fa03a2abb330024d910b3f9805f4fe0b45"
HOST = "127.0.0.1"
KNOWN = "X-Atuin-Capabilities-Known"
ENFORCE = "X-Atuin-Capabilities-Enforce"
AVAILABLE = "X-Atuin-Capabilities-Available"
CLACKS = "GNU Terry Pratchett, Kris Nova"
CAPS = {
    "sh.atuin.server/capabilities": {"version": 1},
    "sh.atuin.server/records.page_size": {"version": 1, "page_size": 100},
}
TABLES = ("users", "sessions", "history", "store")
DOCUMENT_LIMIT = 16384
MISSING_AUTH = "missing authorization header"
INVALID_AUTH = "invalid authorization header encoding"
MISSING_SESSION = "session not found"
CLOSED_REGISTRATION = "this server is not open for registrations"
USER_NOT_FOUND = "user not found"
STALE_BODY = b"capabilities out of date"
FALLBACK_BODY = b"404 not found"
AUTH_MISSING = (("Authorization", b"Token ci-reference-missing"),)
AUTH_BAD = (("Authorization", b"Bearer ci-reference-missing"),)
JSON_HEADER = (("Content-Type", b"application/json"),)
VALID_REGISTER = b'{"username":"bad name","email":"unused@example.invalid","password":"ci-placeholder"}'
VALID_LOGIN = b'{"username":"ci-reference-missing","password":"ci-placeholder"}'
VALID_QUERY = "?host=00000000-0000-0000-0000-000000000001&tag=a%2Bb&count=01"


class OracleFailure(Exception):
    """Only fixed fixture labels and static conditions, never response data."""


def require(condition, label):
    if not condition:
        raise OracleFailure(label)


def digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class Reply:
    status: int
    headers: tuple
    body: bytes


@dataclass(frozen=True)
class Case:
    name: str
    method: str
    target: str
    status: int
    kind: str
    advertised: bool = False
    headers: tuple = ()
    body: bytes = b""
    reason: str = ""
    allow: str | None = None


def values(reply, name):
    return [value for key, value in reply.headers if key.lower() == name.lower()]


def field(reply, name, wanted, label):
    expected = [] if wanted is None else [wanted]
    require(values(reply, name) == expected, label + ": missing, wrong or repeated response header")


def strict_json(data, label):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, label + ": duplicate JSON field")
            result[key] = value
        return result

    def constant(_):
        raise OracleFailure(label + ": non-finite JSON")

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeError, ValueError):
        raise OracleFailure(label + ": invalid JSON") from None


def outer(reply, label):
    field(reply, "Atuin-Version", VERSION, label)
    field(reply, "X-Clacks-Overhead", CLACKS, label)
    require(len(reply.body) <= DOCUMENT_LIMIT, label + ": response exceeds oracle bound")


def parse_capabilities(reply, label):
    outer(reply, label)
    require(reply.status == 200, label + ": capabilities did not succeed")
    field(reply, "Content-Type", "application/json", label)
    field(reply, "Content-Length", str(len(reply.body)), label)
    field(reply, AVAILABLE, None, label)
    document = strict_json(reply.body, label)
    require(isinstance(document, dict) and set(document) == {"version", "capabilities"},
            label + ": wrong capability envelope")
    token = document["version"]
    require(isinstance(token, str) and re.fullmatch(r"[0-9a-f]{16}", token),
            label + ": wrong pinned-stock token shape")
    # JSON booleans compare equal to integers in Python; require exact
    # integers to prevent a malformed capability map passing by coercion.
    caps = document["capabilities"]
    require(isinstance(caps, dict) and set(caps) == set(CAPS), label + ": unexpected capabilities")
    for capability, expected in CAPS.items():
        value = caps[capability]
        require(isinstance(value, dict) and set(value) == set(expected)
                and all(type(value[key]) is int and value[key] == expected[key] for key in expected),
                label + ": wrong capability version or value")
    return token


def validate(reply, case, token, capability_body):
    label = case.name
    outer(reply, label)
    require(reply.status == case.status, label + ": unexpected status")
    field(reply, AVAILABLE, token if case.advertised else None, label)
    field(reply, "Allow", case.allow, label)
    kind = case.kind
    if kind == "caps":
        require(parse_capabilities(reply, label) == token and reply.body == capability_body,
                label + ": capability token/body instability")
    elif kind == "health":
        field(reply, "Content-Type", "application/json", label)
        field(reply, "Content-Length", "20", label)
        require(reply.body == b'{"status":"healthy"}' and
                strict_json(reply.body, label) == {"status": "healthy"},
                label + ": wrong health body")
    elif kind in ("health-head", "caps-head"):
        field(reply, "Content-Type", "application/json", label)
        expected = 20 if kind == "health-head" else len(capability_body)
        field(reply, "Content-Length", str(expected), label)
        # http.client enforces HEAD response semantics; this is a metadata
        # check, not an assertion about bytes physically sent on the wire.
        require(reply.body == b"", label + ": HEAD reader returned a body")
    elif kind == "index":
        field(reply, "Content-Type", "application/json", label)
        obj = strict_json(reply.body, label)
        require(isinstance(obj, dict) and set(obj) == {"homage", "version"}
                and obj["version"] == VERSION and isinstance(obj["homage"], str) and obj["homage"],
                label + ": wrong index envelope")
    elif kind == "error":
        field(reply, "Content-Type", "application/json", label)
        require(strict_json(reply.body, label) == {"reason": case.reason}, label + ": wrong API error")
    elif kind == "stale":
        field(reply, "Content-Type", "text/plain; charset=utf-8", label)
        require(reply.body == STALE_BODY, label + ": wrong stale-token body")
    elif kind == "fallback":
        field(reply, "Content-Type", "text/plain; charset=utf-8", label)
        require(reply.body == FALLBACK_BODY, label + ": wrong fallback body")
    elif kind == "extractor":
        # The rejection's message can include serde diagnostics. Its exact
        # human-readable text is deliberately not retained or asserted here.
        field(reply, "Content-Type", "text/plain; charset=utf-8", label)
        require(bool(reply.body), label + ": missing extractor rejection body")
    elif kind == "empty":
        field(reply, "Content-Type", None, label)
        require(reply.body == b"", label + ": expected empty method rejection")
    else:
        raise OracleFailure(label + ": unknown fixture kind")
    # Only small fixed labels and validated status/availability are retained,
    # never raw response bodies, headers, query strings, logs or credentials.
    return {"case": label, "status": reply.status, "body_contract": kind,
            "capabilities_available": case.advertised, "allow": case.allow}


def cases(token):
    good = token.encode("ascii")
    stale = (b"1111111111111111" if good == b"0000000000000000" else b"0000000000000000")
    current = ((KNOWN, good),)
    old = ((KNOWN, stale),)
    old_enforce = old + ((ENFORCE, b"1"),)
    enforce_zero = ((ENFORCE, b"0"),)
    return (
        Case("capabilities-bypasses-negotiation", "GET", "/api/v0/capabilities", 200, "caps",
               headers=old_enforce),
        Case("health-bypasses-negotiation", "GET", "/healthz", 200, "health",
               headers=old_enforce),
        Case("capabilities-head-bypasses-negotiation", "HEAD", "/api/v0/capabilities", 200,
             "caps-head", headers=old_enforce),
        Case("health-head-bypasses-negotiation", "HEAD", "/healthz", 200, "health-head",
             headers=old_enforce),
        Case("fallback-bypasses-negotiation", "GET", "/ci-reference-no-route", 404, "fallback",
               headers=old_enforce),
        Case("fallback-no-prefix-rematch", "GET", "/api/v0/record/next/not-a-route", 404, "fallback",
               headers=old_enforce),
        Case("index-absent-known", "GET", "/", 200, "index"),
        Case("index-absent-known-enforce", "GET", "/", 200, "index", headers=enforce_zero),
        Case("index-current-known-enforce", "GET", "/", 200, "index", headers=current + enforce_zero),
        Case("index-current-case-insensitive-header", "GET", "/", 200, "index",
               headers=(("x-ATUIN-Capabilities-Known", good),) + enforce_zero),
        Case("index-stale-continues", "GET", "/", 200, "index", True, old),
        Case("index-stale-enforce-one", "GET", "/", 412, "stale", True, old_enforce),
        Case("index-stale-enforce-zero", "GET", "/", 412, "stale", True, old + enforce_zero),
        Case("index-stale-enforce-empty", "GET", "/", 412, "stale", True, old + ((ENFORCE, b""),)),
        Case("index-empty-known-is-stale", "GET", "/", 412, "stale", True,
               ((KNOWN, b""), (ENFORCE, b"1"))),
        Case("index-invalid-ascii-known-is-absent", "GET", "/", 200, "index",
               headers=((KNOWN, b"\xff\xfe"), (ENFORCE, b"1"))),
        Case("index-duplicate-known-first-current", "GET", "/", 200, "index",
               headers=current + old + enforce_zero),
        Case("index-duplicate-known-first-stale", "GET", "/", 412, "stale", True,
               old + current + enforce_zero),
        Case("capabilities-wrong-method", "POST", "/api/v0/capabilities", 405, "empty",
             headers=old_enforce, allow="GET,HEAD"),
        Case("health-wrong-method", "POST", "/healthz", 405, "empty", headers=old_enforce,
             allow="GET,HEAD"),
        Case("login-wrong-method-current", "GET", "/login", 405, "empty", headers=current, allow="POST"),
        Case("login-wrong-method-stale-enforced", "GET", "/login", 412, "stale", True, old_enforce,
             allow="POST"),
        Case("user-absent", "GET", "/user/ci-reference-missing", 404, "error", reason=USER_NOT_FOUND),
        Case("user-stale-enforced-before-lookup", "GET", "/user/ci-reference-missing", 412, "stale",
               True, old_enforce),
        Case("me-missing-auth", "GET", "/api/v0/me", 400, "error", reason=MISSING_AUTH),
        Case("me-stale-continues-before-auth", "GET", "/api/v0/me", 400, "error", True, old,
               reason=MISSING_AUTH),
        Case("me-stale-enforced-before-auth", "GET", "/api/v0/me", 412, "stale", True, old_enforce),
        Case("me-malformed-auth", "GET", "/api/v0/me", 400, "error", headers=AUTH_BAD,
               reason=INVALID_AUTH),
        Case("me-unknown-synthetic-session", "GET", "/api/v0/me", 403, "error",
               headers=AUTH_MISSING, reason=MISSING_SESSION),
        Case("register-closed-before-name-validation", "POST", "/register", 400, "error",
               headers=JSON_HEADER, body=VALID_REGISTER, reason=CLOSED_REGISTRATION),
        Case("register-stale-before-closed-registration", "POST", "/register", 412, "stale", True,
               old_enforce + JSON_HEADER, VALID_REGISTER),
        Case("register-malformed-json-before-closed-registration", "POST", "/register", 400,
               "extractor", headers=JSON_HEADER, body=b"{"),
        Case("register-stale-before-json-extractor", "POST", "/register", 412, "stale", True,
               old_enforce + JSON_HEADER, b"{"),
        Case("register-missing-json-content-type", "POST", "/register", 415, "extractor", body=b"{}"),
        Case("register-missing-json-fields", "POST", "/register", 422, "extractor",
               headers=JSON_HEADER, body=b"{}"),
        Case("login-absent-user", "POST", "/login", 404, "error", headers=JSON_HEADER,
               body=VALID_LOGIN, reason=USER_NOT_FOUND),
        Case("login-stale-before-json-extractor", "POST", "/login", 412, "stale", True,
               old_enforce + JSON_HEADER, b"{"),
        Case("record-index-missing-auth", "GET", "/api/v0/record", 400, "error", reason=MISSING_AUTH),
        Case("record-index-stale-before-auth", "GET", "/api/v0/record", 412, "stale", True, old_enforce),
        Case("record-post-auth-before-malformed-json", "POST", "/api/v0/record", 400, "error",
               headers=JSON_HEADER, body=b"{", reason=MISSING_AUTH),
        Case("record-post-stale-before-auth", "POST", "/api/v0/record", 412, "stale", True,
               old_enforce + JSON_HEADER, b"{"),
        Case("next-query-valid-before-missing-auth", "GET", "/api/v0/record/next" + VALID_QUERY,
               400, "error", reason=MISSING_AUTH),
        Case("next-query-unknown-field-before-auth", "GET",
               "/api/v0/record/next" + VALID_QUERY + "&unknown=ignored", 400, "error", reason=MISSING_AUTH),
        Case("next-query-count101-parser-before-auth", "GET",
               "/api/v0/record/next" + VALID_QUERY.replace("count=01", "count=101"),
               400, "error", reason=MISSING_AUTH),
        Case("next-query-missing-host-before-auth", "GET", "/api/v0/record/next?tag=x&count=1",
               400, "extractor", headers=AUTH_BAD),
        Case("next-query-negative-count-before-auth", "GET",
               "/api/v0/record/next" + VALID_QUERY.replace("count=01", "count=-1"),
               400, "extractor", headers=AUTH_BAD),
        Case("next-query-duplicate-count-before-auth", "GET",
               "/api/v0/record/next" + VALID_QUERY + "&count=2", 400, "extractor", headers=AUTH_BAD),
        Case("next-query-stale-before-invalid-query", "GET", "/api/v0/record/next?tag=x&count=1",
               412, "stale", True, old_enforce + AUTH_BAD),
        Case("account-delete-auth-before-malformed-json", "DELETE", "/account", 400, "error",
               headers=JSON_HEADER, body=b"{", reason=MISSING_AUTH),
        Case("account-delete-stale-before-auth", "DELETE", "/account", 412, "stale", True,
               old_enforce + JSON_HEADER, b"{"),
        Case("account-password-auth-before-malformed-json", "PATCH", "/account/password", 400, "error",
               headers=JSON_HEADER, body=b"{", reason=MISSING_AUTH),
        Case("account-password-stale-before-auth", "PATCH", "/account/password", 412, "stale", True,
               old_enforce + JSON_HEADER, b"{"),
        Case("store-delete-missing-auth", "DELETE", "/api/v0/store", 400, "error", reason=MISSING_AUTH),
        Case("store-delete-stale-before-auth", "DELETE", "/api/v0/store", 412, "stale", True, old_enforce),
    )


def verify_case_list(entries):
    require(len(entries) == 54 and len({case.name for case in entries}) == 54,
            "unexpected or repeated fixed reference cases")


def raw_request(port, prefix, case, timeout=4):
    # Explicit HTTP/1.1 fields preserve case-insensitive names, separate
    # duplicate fields and obs-text header bytes. No requests are retried.
    require(0 < port <= 65535 and case.target.startswith("/") and prefix in ("", "/sync-ci"),
            "invalid loopback reference request target")
    require(case.method in ("GET", "HEAD", "POST", "DELETE", "PATCH"), "invalid reference method")
    connection = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        # A non-trailing-slash Axum nest maps its inner "/" to the
        # prefix itself, not prefix + "/". Probe that exact winning path.
        target = prefix if prefix and case.target == "/" else prefix + case.target
        connection.putrequest(case.method, target, skip_host=True, skip_accept_encoding=True)
        connection.putheader("Host", f"{HOST}:{port}")
        connection.putheader("Connection", "close")
        for key, value in case.headers:
            connection.putheader(key, value)
        if case.body or case.method in ("POST", "PATCH", "DELETE"):
            connection.putheader("Content-Length", str(len(case.body)))
        connection.endheaders(case.body)
        response = connection.getresponse()
        require(response.version == 11, "reference transport did not return HTTP/1.1")
        body = response.read(DOCUMENT_LIMIT + 1)
        require(len(body) <= DOCUMENT_LIMIT, "reference response exceeded finite body bound")
        return Reply(response.status, tuple(response.getheaders()), body)
    finally:
        connection.close()


# Separate from the existing 110 decoded observations. These requests are
# ordinary, unauthenticated, fixed GET/HEAD health and fallback exchanges.
ORDINARY_WIRE_CASES = (
    Case("raw-health-get", "GET", "/healthz", 200, "health"),
    Case("raw-health-head", "HEAD", "/healthz", 200, "health-head"),
    Case("raw-fallback-get", "GET", "/ci-reference-no-route", 404, "fallback"),
    Case("raw-fallback-head", "HEAD", "/ci-reference-no-route", 404, "fallback-head"),
)
ORDINARY_WIRE_LIMIT = 4096
ORDINARY_WIRE_SECONDS = 3


def ordinary_wire_reply(raw):
    require(type(raw) is bytes and 0 < len(raw) <= ORDINARY_WIRE_LIMIT,
            "wrong bounded ordinary wire response")
    head, separator, body = raw.partition(b"\r\n\r\n")
    require(separator == b"\r\n\r\n", "missing ordinary wire response boundary")
    lines = head.split(b"\r\n")
    statuses = {b"HTTP/1.1 200 OK": 200, b"HTTP/1.1 404 Not Found": 404}
    require(lines[0] in statuses, "unexpected ordinary wire status")
    headers = []
    for line in lines[1:]:
        key, colon, value = line.partition(b":")
        require(colon == b":" and re.fullmatch(rb"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+", key) is not None
                and re.fullmatch(rb"[\t\x20-\x7e]*", value) is not None,
                "wrong ordinary wire header shape")
        headers.append((key.decode("ascii"), value.strip(b" \t").decode("ascii")))
    return Reply(statuses[lines[0]], tuple(headers), body)


def ordinary_representation(case):
    require(case in ORDINARY_WIRE_CASES, "unexpected ordinary wire case")
    if case.target == "/healthz":
        return b'{"status":"healthy"}', "application/json"
    return FALLBACK_BODY, "text/plain; charset=utf-8"


def validate_ordinary_wire(raw, case):
    representation, media = ordinary_representation(case)
    reply = ordinary_wire_reply(raw)
    label = case.name
    outer(reply, label)
    require(reply.status == case.status, label + ": unexpected ordinary status")
    field(reply, "Content-Type", media, label)
    field(reply, "Content-Length", str(len(representation)), label)
    field(reply, "Transfer-Encoding", None, label)
    field(reply, AVAILABLE, None, label)
    field(reply, "Allow", None, label)
    connection = values(reply, "Connection")
    require(not connection or (len(connection) == 1 and connection[0].lower() == "close"),
            label + ": unexpected ordinary connection header")
    expected = b"" if case.method == "HEAD" else representation
    require(reply.body == expected, label + ": unexpected ordinary wire body")
    return {"case": label, "method": case.method, "status": reply.status,
            "representation_length": len(representation), "wire_body_bytes": len(reply.body),
            "connection_close_header": bool(connection), "transfer_encoding_absent": True}


def ordinary_wire_request(port, prefix, case):
    # The caller already proved ownership of this exact disposable listener.
    # No HTTP client decoding: HEAD must observe the complete bytes to EOF.
    require(type(port) is int and 0 < port <= 65535 and prefix in ("", "/sync-ci")
            and case in ORDINARY_WIRE_CASES, "unexpected ordinary wire target")
    request_bytes = (f"{case.method} {prefix}{case.target} HTTP/1.1\r\n"
                     f"Host: {HOST}:{port}\r\nConnection: close\r\n\r\n").encode("ascii")
    deadline = time.monotonic() + ORDINARY_WIRE_SECONDS

    def remaining():
        seconds = deadline - time.monotonic()
        require(seconds > 0, "ordinary wire deadline expired")
        return seconds

    raw = bytearray()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            connection.settimeout(remaining())
            connection.connect((HOST, port))
            connection.settimeout(remaining())
            connection.sendall(request_bytes)
            while True:
                connection.settimeout(remaining())
                piece = connection.recv(ORDINARY_WIRE_LIMIT + 1 - len(raw))
                if not piece:
                    require(time.monotonic() <= deadline, "ordinary wire EOF after deadline")
                    break
                raw.extend(piece)
                require(len(raw) <= ORDINARY_WIRE_LIMIT, "ordinary wire response exceeds bound")
    except OSError:
        raise OracleFailure("ordinary wire loopback exchange failed") from None
    checked = validate_ordinary_wire(bytes(raw), case)
    checked["eof_within_deadline"] = True
    return checked


def ordinary_wire_self_check(rejected):
    # Synthetic ordinary response bytes only; no request is sent.
    require(len(ORDINARY_WIRE_CASES) == 4 and len({case.name for case in ORDINARY_WIRE_CASES}) == 4
            and {(case.method, case.target) for case in ORDINARY_WIRE_CASES}
            == {(method, target) for method in ("GET", "HEAD")
                for target in ("/healthz", "/ci-reference-no-route")}, "wrong ordinary wire case roster")
    for case in ORDINARY_WIRE_CASES:
        representation, media = ordinary_representation(case)
        reason = "200 OK" if case.status == 200 else "404 Not Found"
        header = (f"HTTP/1.1 {reason}\r\nContent-Type: {media}\r\n"
                  f"Content-Length: {len(representation)}\r\nAtuin-Version: {VERSION}\r\n"
                  f"X-Clacks-Overhead: {CLACKS}\r\nConnection: close\r\n\r\n").encode("ascii")
        body = b"" if case.method == "HEAD" else representation
        checked = validate_ordinary_wire(header + body, case)
        require(checked["wire_body_bytes"] == len(body), "ordinary wire fixture length mismatch")
        if case.method == "HEAD":
            rejected(lambda: validate_ordinary_wire(header + representation, case))
        else:
            rejected(lambda: validate_ordinary_wire(header + representation[:-1], case))
        declared = f"Content-Length: {len(representation)}\r\n".encode("ascii")
        rejected(lambda: validate_ordinary_wire(header.replace(declared, b"", 1) + body, case))


def listener_rows(port):
    command = ["ss", "-H", "-ltnp", f"sport = :{port}"]
    completed = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
    require(completed.returncode == 0, "could not inspect loopback listener")
    return completed.stdout.splitlines()


def listener_owned(proc, port, allow_absent=False):
    require(proc.poll() is None, "reference process exited before probe")
    rows = listener_rows(port)
    if not rows and allow_absent:
        return False
    require(len(rows) == 1, "reference listener missing or competing")
    row = rows[0]
    columns = row.split()
    require(len(columns) >= 5 and columns[0] == "LISTEN" and columns[3] == f"{HOST}:{port}"
            and re.search(r"\bpid=" + str(proc.pid) + r",", row) is not None,
            "reference listener is not the owned loopback process")
    return True


def choose_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    require(not listener_rows(port), "allocated loopback port is not empty")
    return port


def test_env(directory):
    home = directory / "home"
    config = directory / "config"
    for path in (home, config):
        path.mkdir(mode=0o700)
    # No inherited CI secrets, proxy policy, local config or telemetry
    # environment. No live credentials are provided to the stock process.
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "XDG_CONFIG_HOME": str(config),
            "XDG_DATA_HOME": str(home), "ATUIN_HOME": str(home), "ATUIN_CONFIG_DIR": str(config),
            "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "RUST_LOG": "off", "TOKIO_WORKER_THREADS": "2"}


def empty_database(path):
    require(path.is_file() and not path.is_symlink(), "disposable SQLite file missing or redirected")
    # Read-only verification of the known four synthetic tables, no row
    # contents or credentials queried and no direct SQL mutations.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.execute("PRAGMA query_only=ON")
        counts = {table: db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] for table in TABLES}
    require(counts == {table: 0 for table in TABLES}, "synthetic database was not empty")
    return counts


def stop_process(proc):
    if proc.poll() is not None:
        raise OracleFailure("reference process exited before graceful shutdown")
    proc.terminate()
    try:
        rc = proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
        raise OracleFailure("reference process did not shut down gracefully") from None
    require(rc == 0, "reference process returned a shutdown error")


def wait_ready(proc, port, prefix):
    health = Case("reference-readiness", "GET", "/healthz", 200, "health")
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if listener_owned(proc, port, allow_absent=True):
            try:
                reply = raw_request(port, prefix, health, timeout=0.5)
            except (OSError, http.client.HTTPException):
                time.sleep(0.1)
                continue
            validate(reply, health, "", b"")
            return
        time.sleep(0.1)
    raise OracleFailure("reference health readiness expired")


def run_profile(binary, prefix):
    summary = None
    with tempfile.TemporaryDirectory(prefix="atuin-reference-oracle-") as name:
        temporary = Path(name)
        env = test_env(temporary)
        db_path = temporary / "oracle.sqlite3"
        port = choose_port()
        config = Path(env["ATUIN_CONFIG_DIR"]) / "server.toml"
        config.write_text(
            'host = "127.0.0.1"\nport = ' + str(port) + '\npath = "' + prefix + '"\n'
            'open_registration = false\n'
            'db_uri = "sqlite://' + str(db_path) + '"\n[metrics]\nenable = false\n',
            encoding="utf-8",
        )
        with (temporary / "server.log").open("xb") as log:
            proc = subprocess.Popen([str(binary), "start", "--host", HOST, "--port", str(port)],
                                    cwd=temporary, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                wait_ready(proc, port, prefix)
                initial_counts = empty_database(db_path)
                bootstrap = Case("capability-bootstrap", "GET", "/api/v0/capabilities", 200, "caps")
                listener_owned(proc, port)
                caps = raw_request(port, prefix, bootstrap)
                token = parse_capabilities(caps, bootstrap.name)
                entries = cases(token)
                verify_case_list(entries)
                checked = []
                index_body = None
                for case in entries:
                    listener_owned(proc, port)
                    reply = raw_request(port, prefix, case)
                    checked.append(validate(reply, case, token, caps.body))
                    if case.kind == "index":
                        if index_body is None:
                            index_body = reply.body
                        require(reply.body == index_body, case.name + ": continued response changed")
                if prefix:
                    # No fallback path re-match from a route registered only
                    # under the configured prefix.
                    wrong = Case("unprefixed-capabilities-outside-router", "GET",
                                 "/api/v0/capabilities", 404, "fallback",
                                 headers=((KNOWN, token.encode("ascii") + b"-old"), (ENFORCE, b"1")))
                    listener_owned(proc, port)
                    checked.append(validate(raw_request(port, "", wrong), wrong, token, caps.body))
                    slash = Case("nested-root-trailing-slash-not-rematched", "GET", "/sync-ci/", 404,
                                 "fallback", headers=wrong.headers)
                    listener_owned(proc, port)
                    checked.append(validate(raw_request(port, "", slash), slash, token, caps.body))
                require(len(checked) == 54 + 2 * int(bool(prefix)), "missing reference observations")
                ordinary_wire = []
                for case in ORDINARY_WIRE_CASES:
                    listener_owned(proc, port)
                    ordinary_wire.append(ordinary_wire_request(port, prefix, case))
                require(len(ordinary_wire) == 4 and len({row["case"] for row in ordinary_wire}) == 4
                        and [row["case"] for row in ordinary_wire] == [case.name for case in ORDINARY_WIRE_CASES],
                        "missing ordinary wire observations")
                summary = {"profile": "nested" if prefix else "root", "capability_version": token,
                           "advertised_map": CAPS, "checks": checked, "empty_before": initial_counts,
                           "ordinary_raw_wire": ordinary_wire}
            finally:
                stop_process(proc)
        require(not listener_rows(port), "reference listener survived shutdown")
        summary["empty_after"] = empty_database(db_path)
        summary["graceful_shutdown"] = True
        capability_body = caps.body
    require(not temporary.exists(), "temporary stock server state survived cleanup")
    summary["temporary_state_removed"] = True
    return summary, capability_body


def verify_binary(binary, archive):
    require(binary.is_file() and not binary.is_symlink() and archive.is_file() and not archive.is_symlink(),
            "reference binary or archive not a regular file")
    require(digest_file(archive) == ARCHIVE_SHA256, "reference archive checksum mismatch")
    executable_sha = digest_file(binary)
    # Bind the actual invoked file to the verified release archive, not
    # only a version string from an unrelated binary.
    with tarfile.open(archive, "r:gz") as packed:
        members = [member for member in packed.getmembers()
                   if Path(member.name).name == "atuin-server"]
        require(len(members) == 1 and members[0].isfile()
                and not Path(members[0].name).is_absolute()
                and ".." not in Path(members[0].name).parts,
                "reference archive binary member ambiguous or unsafe")
        encoded = hashlib.sha256()
        with packed.extractfile(members[0]) as member:
            for block in iter(lambda: member.read(1024 * 1024), b""):
                encoded.update(block)
        require(encoded.hexdigest() == executable_sha, "invoked binary differs from pinned archive member")
    with tempfile.TemporaryDirectory(prefix="atuin-reference-version-") as name:
        directory = Path(name)
        check = subprocess.run([str(binary), "--version"], env=test_env(directory), cwd=directory,
                               capture_output=True, timeout=10, check=False)
        require(check.returncode == 0 and
                re.fullmatch(rb"atuin-server 18\.29\.0\s*", check.stdout) is not None,
                "reference executable version mismatch")
    return executable_sha


def self_check():
    # Finite validator controls, not evidence that the upstream process
    # ran. Keep the fixture data and failure messages entirely synthetic.
    token = "1234567890abcdef"
    document = json.dumps({"version": token, "capabilities": CAPS}, separators=(",", ":")).encode()
    base = (("Atuin-Version", VERSION), ("X-Clacks-Overhead", CLACKS))
    h = base + (("Content-Type", "application/json"),)
    caps_headers = h + (("Content-Length", str(len(document))),)
    good = Reply(200, caps_headers, document)
    require(parse_capabilities(good, "fixture-capabilities") == token, "fixture token mismatch")
    verify_case_list(cases(token))
    stale = Case("fixture-stale", "GET", "/", 412, "stale", True)
    stale_h = base + (("Content-Type", "text/plain; charset=utf-8"), (AVAILABLE, token))
    stale_reply = Reply(412, stale_h, STALE_BODY)
    validate(stale_reply, stale, token, document)

    def rejected(control):
        try:
            control()
        except OracleFailure:
            return
        raise OracleFailure("planted reference validator defect was accepted")

    for bad in (
        Reply(412, stale_h[:-1], STALE_BODY),
        Reply(412, stale_h + ((AVAILABLE, token),), STALE_BODY),
        Reply(412, stale_h[:-1] + ((AVAILABLE, "wrong"),), STALE_BODY),
        Reply(200, stale_h, STALE_BODY),
        Reply(412, stale_h, b"wrong"),
        Reply(412, stale_h + (("Atuin-Version", VERSION),), STALE_BODY),
        Reply(412, tuple(pair for pair in stale_h if pair[0] != "Atuin-Version"), STALE_BODY),
        Reply(412, (("Atuin-Version", "wrong"),) + stale_h[1:], STALE_BODY),
        Reply(412, tuple(pair for pair in stale_h if pair[0] != "X-Clacks-Overhead"), STALE_BODY),
        Reply(412, stale_h + (("X-Clacks-Overhead", CLACKS),), STALE_BODY),
        Reply(412, (stale_h[0], ("X-Clacks-Overhead", "wrong")) + stale_h[2:], STALE_BODY),
        Reply(412, stale_h, b"x" * (DOCUMENT_LIMIT + 1)),
        Reply(412, stale_h + (("Allow", "POST"),), STALE_BODY),
    ):
        rejected(lambda value=bad: validate(value, stale, token, document))
    head = Case("fixture-head", "HEAD", "/healthz", 200, "health-head")
    head_headers = h + (("Content-Length", "20"),)
    validate(Reply(200, head_headers, b""), head, token, document)
    rejected(lambda: validate(Reply(200, h, b""), head, token, document))
    rejected(lambda: validate(Reply(200, h + (("Content-Length", "0"),), b""), head, token, document))
    rejected(lambda: validate(Reply(200, head_headers + (("Content-Length", "20"),), b""),
                              head, token, document))
    method = Case("fixture-method", "POST", "/healthz", 405, "empty", allow="GET,HEAD")
    validate(Reply(405, base + (("Allow", "GET,HEAD"),), b""), method, token, document)
    rejected(lambda: validate(Reply(405, base, b""), method, token, document))
    rejected(lambda: validate(Reply(405, base + (("Allow", "POST"),), b""), method, token, document))
    rejected(lambda: validate(Reply(405, base + (("Allow", "GET,HEAD"), ("Allow", "GET,HEAD")), b""),
                              method, token, document))
    variants = [
        {"version": token, "capabilities": {}},
        {"version": "wrong", "capabilities": CAPS},
        {"version": token, "capabilities": {**CAPS, "unexpected": {"version": 1}}},
        {"version": token, "capabilities": {**CAPS, "sh.atuin.server/capabilities": {"version": True}}},
        {"version": token, "capabilities": {**CAPS, "sh.atuin.server/records.page_size":
                                           {"version": 1, "page_size": 64}}},
    ]
    def cap_reply(data):
        return Reply(200, h + (("Content-Length", str(len(data))),), data)
    for variant in variants:
        rejected(lambda value=variant: parse_capabilities(
            cap_reply(json.dumps(value).encode()), "fixture-capabilities"))
    rejected(lambda: parse_capabilities(cap_reply(b'{"version":"a","version":"b"}'),
                                        "fixture-capabilities"))
    rejected(lambda: parse_capabilities(cap_reply(b"{"), "fixture-capabilities"))
    rejected(lambda: parse_capabilities(Reply(200, caps_headers + ((AVAILABLE, token),), document),
                                        "fixture-capabilities"))
    rejected(lambda: parse_capabilities(Reply(200, h + (("Content-Length", "0"),), document),
                                        "fixture-capabilities"))
    rejected(lambda: verify_case_list(cases(token)[:-1]))
    rejected(lambda: verify_case_list(cases(token)[:-1] + cases(token)[:1]))
    ordinary_wire_self_check(rejected)
    print("Finite reference validator controls passed; no upstream process was run", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--head")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.self_check:
        require(not any((args.binary, args.archive, args.head, args.output)), "ambiguous oracle mode")
        self_check()
        return
    require(all((args.binary, args.archive, args.head, args.output)) and
            re.fullmatch(r"[0-9a-f]{40}", args.head), "missing exact reference association")
    binary, archive = args.binary.absolute(), args.archive.absolute()
    executable_sha = verify_binary(binary, archive)
    root, body = run_profile(binary, "")
    nested, nested_body = run_profile(binary, "/sync-ci")
    require(root["capability_version"] == nested["capability_version"] and body == nested_body,
            "stock capability token/document changed under the configured route prefix")
    report = {"scope": "stock reference only; no Fang implementation, proof, parity or benchmark",
              "head": args.head, "upstream_commit": UPSTREAM_COMMIT, "upstream_version": VERSION,
              "archive_sha256": ARCHIVE_SHA256, "executable_sha256": executable_sha,
              "profiles": [root, nested], "total_cases": 110, "total_ordinary_raw_wire_cases": 8}
    require(sum(len(profile["checks"]) for profile in report["profiles"]) == report["total_cases"],
            "incomplete stock reference case corpus")
    require(sum(len(profile["ordinary_raw_wire"]) for profile in report["profiles"])
            == report["total_ordinary_raw_wire_cases"], "incomplete ordinary wire case corpus")
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, sort_keys=True)
        file.write("\n")
    print("Stock HTTP reference: 110 decoded and eight ordinary raw-wire cases, "
          "two empty disposable SQLite profiles and cleanup passed", flush=True)


if __name__ == "__main__":
    try:
        main()
    except OracleFailure as failure:
        print("Reference oracle failed: " + str(failure), flush=True)
        raise SystemExit(1) from None
    except Exception as failure:
        # Never print raw server/HTTP/SQLite errors, logs, arguments or env.
        print("Reference oracle infrastructure failure: " + type(failure).__name__, flush=True)
        raise SystemExit(1) from None
