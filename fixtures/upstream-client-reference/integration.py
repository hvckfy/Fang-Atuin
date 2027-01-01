"""Disposable Stage 3 launcher. No user-controlled connection or host arguments."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from urllib.parse import urlencode

import oracle as ref
import candidate
from oracle import need

ROOT = Path(os.environ["RUNNER_TEMP"]) / "fang-atuin-stock-client"
CID = (ROOT / "pg.cid").read_text().strip()
CANDIDATE = Path("bazel-bin/fang_atuin").resolve(strict=True)
EVIDENCE = ROOT.parent / "fang-atuin-stock-client-evidence"


def database_env():
    return dict(FANG_ATUIN_SYNC_DIR=str(ROOT), FANG_ATUIN_PG_DATABASE=ref.DB,
                FANG_ATUIN_PG_CERT_IDENTITY="localhost", FANG_ATUIN_PG_ADDRESS=f"127.0.0.1:{ref.PG_PORT}")


def install():
    password = secrets.token_hex(32)
    (ROOT / "sync-password").write_text(password)
    (ROOT / "session-key").write_bytes(secrets.token_bytes(32))
    ref.pg_identity(CID)
    need(not any(ref.pg_counts(CID).values()), "fixture must be fresh")
    ref.pg(CID, """
    BEGIN;
    CREATE ROLE fang_sync LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '""" + password + """';
    COMMIT;
    """)
    ref.pg(CID, Path("docs/sync-role.sql").read_text())
    # No scoped pool on an ordinary role. Check refusal before changing only
    # the isolated fixture login. Both targets still use the same schema.
    env = dict(database_env(), FANG_ATUIN_SCOPED_INSERTS="1", ATUIN_PORT=str(ref.choose_port()))
    refusal = subprocess.run([str(CANDIDATE)], env=env, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=15)
    need(refusal.returncode > 0, "unaudited writer defaults accepted")
    scoped_role()


def scoped_role():
    ref.pg(CID, """
    ALTER ROLE fang_sync SET search_path = pg_catalog;
    ALTER ROLE fang_sync SET row_security = off;
    """)


@contextlib.contextmanager
def process(stock, port, scoped=True, *, trace_file=None):
    home = ROOT / ("stock" if stock else "candidate")
    home.mkdir(mode=0o700, exist_ok=True)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
           "ATUIN_CONFIG_DIR": str(home), "ATUIN_HOME": str(home), "RUST_LOG": "off",
           "TOKIO_WORKER_THREADS": "2"}
    if stock:
        uri = f"postgres://{ref.PG_OWNER}@localhost:{ref.PG_PORT}/{ref.DB}?" + urlencode(
            {"sslmode": "verify-full", "sslrootcert": str(ROOT / "ca.pem")})
        (home / "server.toml").write_text(
            f'host = "127.0.0.1"\nport = {port}\npath = ""\nopen_registration = true\n'
            f'db_uri = {json.dumps(uri)}\ndb_password_file = {json.dumps(str(ROOT / "service-password"))}\n'
            '[metrics]\nenable = false\n')
        args = [str(ROOT / "atuin-server"), "start", "--host", ref.HOST, "--port", str(port)]
    else:
        env.update(database_env(), ATUIN_PORT=str(port))
        if scoped:
            env["FANG_ATUIN_SCOPED_INSERTS"] = "1"
        if trace_file is not None or "--compare" not in sys.argv:
            env["FANG_ATUIN_TRACE_STAGES"] = "1"
        args = [str(CANDIDATE)]
    with subprocess.Popen(args, cwd=home, env=env, stdout=trace_file if "FANG_ATUIN_TRACE_STAGES" in env else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            ref.wait_ready(proc, port)
            need(Path(f"/proc/{proc.pid}/exe").resolve() == Path(args[0]), "listener binary mismatch")
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def call(port, method, path, status, token=None, data=None, *, check_session=False):
    headers = {"Content-Type": "application/json", "Atuin-Version": ref.VERSION}
    if token:
        headers["Authorization"] = "Token " + token
    body = None if data is None else json.dumps(data).encode()
    with contextlib.closing(http.client.HTTPConnection(ref.HOST, port, timeout=15)) as conn:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        payload = response.read(ref.LIMIT + 1)
        need(response.status == status and len(payload) <= ref.LIMIT,
             f"{method} {path} expected {status}, received {response.status}")
        result = json.loads(payload) if payload else None
        if check_session:
            # Candidate only. Never include a token in the diagnostic.
            session = result.get("session") if isinstance(result, dict) else None
            need(isinstance(session, str) and len(session) == 32 and session.isascii()
                 and payload == b'{"session":"' + session.encode("ascii") + b'","auth":"cli"}',
                 "unexpected CLI session envelope")
        return result


def backends():
    rows = ref.pg(CID, "SELECT pid FROM pg_catalog.pg_stat_activity WHERE usename='fang_sync' ORDER BY pid;")
    return set(rows.split())


def interrupt(port, user):
    # A session that failed is not reused: each one fails a single request.
    broken = backends()
    ref.pg(CID, "SELECT pg_terminate_backend(pid,5000) FROM pg_catalog.pg_stat_activity WHERE usename='fang_sync';")
    for _ in broken:
        call(port, "GET", "/user/" + user, 500)
    call(port, "GET", "/user/" + user, 200)
    need(len(backends()) == 1 and not broken & backends(), "a failed database session stayed in the pool")


def lost_settings(port, source):
    # The scoped writer refuses a session without the role settings. The
    # service must not keep it once the settings are back.
    account = dict(username="settings", password=secrets.token_hex(24))
    live = call(port, "POST", "/register", 200, data=dict(account, email="s@example.invalid"))["session"]
    before = ref.pg_state(CID)
    ref.pg(CID, "ALTER ROLE fang_sync RESET ALL;")
    interrupt(port, account["username"])
    call(port, "POST", "/api/v0/record", 500, live, source[:1])
    need(ref.pg_state(CID) == before, "a refused writer changed the store")
    scoped_role()
    call(port, "POST", "/api/v0/record", 200, live, source[:1])
    call(port, "DELETE", "/account", 200, live, dict(password=account["password"]))


def lifecycle(port, source):
    user = "lifecycle"
    taken = ref.pg(CID, "SELECT min(username) FROM public.users;").decode().strip()
    taken_email = ref.pg(CID, "SELECT min(email) FROM public.users;").decode().strip()
    password = secrets.token_hex(24)
    new = secrets.token_hex(24)
    credentials = dict(username=user, password=password)
    def login():
        return call(port, "POST", "/login", 200, data=credentials, check_session=True)["session"]
    page = f"/api/v0/record/next?host={source[0]['host']['id']}&tag=history&start=0&count=100"
    def refused(token):
        before, sessions = ref.pg_state(CID), backends()
        for method, path, data in (("GET", "/api/v0/me", None), ("GET", "/api/v0/record", None),
                                   ("GET", page, None), ("POST", "/api/v0/record", source[:1]),
                                   ("POST", "/api/v0/record", [])):
            call(port, method, path, 403, token, data)
        # Refusals before and after a statement, the last one in a transaction.
        call(port, "GET", "/user/missing", 404)
        call(port, "POST", "/login", 500, data=dict(credentials, username="a\0b"))
        call(port, "POST", "/login", 404, data=dict(credentials, username="missing"))
        call(port, "DELETE", "/account", 403, token, dict(password=password))
        call(port, "POST", "/register", 400, data=dict(credentials, username=taken, email="t@example.invalid"))
        call(port, "POST", "/register", 400, data=dict(credentials, username="unused", email=taken_email))
        need(ref.pg_state(CID) == before, "a refused session changed the store")
        need(sessions and backends() == sessions, "a refusal replaced a healthy database session")
    a = call(port, "POST", "/register", 200, data=dict(credentials, email="d@example.invalid"),
             check_session=True)["session"]
    b = login()
    need(a != b, "login reused a token")
    call(port, "POST", "/login", 401, data=dict(credentials, password=new))
    call(port, "GET", "/api/v0/me", 400)
    need(call(port, "GET", "/api/v0/me", 200, a) == {"username": user}, "wrong account identity")
    need(call(port, "POST", "/logout", 200, a) == {}, "unexpected logout response")
    refused(a)
    c = login()
    call(port, "PATCH", "/account/password", 200, b, dict(current_password=password, new_password=new))
    for old in (b, c):
        refused(old)
    call(port, "POST", "/login", 401, data=credentials)
    credentials["password"] = new
    d = login()
    ref.pg(CID, "UPDATE sync_private.sessions SET expires_at=now() WHERE user_id="
                "(SELECT id FROM public.users WHERE username='lifecycle');")
    refused(d)
    live = login()
    original = ref.pg_state(CID)
    call(port, "POST", "/api/v0/record", 400, live, [source[0], {}])
    need(ref.pg_state(CID) == original, "invalid batch was partially persisted")
    call(port, "POST", "/api/v0/record", 200, live, source)
    need(ref.pg_counts(CID)["store"] == 301, "separate account write was lost")
    need(call(port, "GET", "/api/v0/record", 200, live)["hosts"], "missing per-user index")
    need(len(call(port, "GET", page, 200, live)) == 100, "incomplete page")
    call(port, "DELETE", "/api/v0/store", 200, live)
    need(ref.pg_state(CID) == original, "reset changed another account")
    call(port, "POST", "/api/v0/record", 200, live, source[:1])
    call(port, "DELETE", "/account", 200, live, {"password": new})
    refused(live)
    need(ref.pg_state(CID) == original and ref.pg_counts(CID)["users"] == 2, "lifecycle crossed accounts")
    need(ref.pg_counts(CID)["sessions"] == 0, "raw stock sessions present")
    interrupt(port, taken)


def main():
    os.umask(0o077)
    ref.prepare_pg(CID, (ROOT / "service-password").read_bytes())
    ref.executable(ROOT / "server.tar.gz", "atuin-server", ROOT)
    ref.command([str(CANDIDATE)], env=dict(database_env(), FANG_ATUIN_INIT_EMPTY="1",
                                         FANG_ATUIN_PG_SCHEMA_OWNER=ref.PG_OWNER), timeout=150)
    need(ref.pg(CID, "SELECT count(*) FROM public._sqlx_migrations WHERE success;") == b"22\n",
         "native migration count mismatch")
    with process(True, ref.choose_port()):
        print("Official server admitted native migrations", flush=True)
    install()
    source = []
    port = ref.choose_port()
    with process(False, port) as server:
        print("Verified candidate PID and executable", flush=True)
        result = candidate.check_candidate(ROOT / "client.tar.gz", ROOT, server, port, CID, source)
        print("Original CLI completed sync and isolation checks", flush=True)
        lifecycle(port, source)
        lost_settings(port, source)
        result.update(head=os.environ["GITHUB_SHA"], server_sha256=ref.sha(CANDIDATE.read_bytes()),
                      pool_limit=100, lifecycle=True, scoped_inserts=True)
    # The default writer must work without the role settings of the scoped one.
    ref.pg(CID, "ALTER ROLE fang_sync RESET ALL;")
    port = ref.choose_port()
    with process(False, port, scoped=False):
        lifecycle(port, source)
        print("Default writer completed the account lifecycle", flush=True)
    result["strict_default"] = True
    scoped_role()
    (EVIDENCE / "candidate.json").write_text(json.dumps(result))
    if sys.argv[1:] == ["--compare"]:
        import compare
        need(len(source) == 100, "missing accepted source page")
        compare.compare(source)
    return source


if __name__ == "__main__":
    main()
