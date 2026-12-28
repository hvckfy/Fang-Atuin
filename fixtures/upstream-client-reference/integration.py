"""Disposable Stage 3 launcher. No user-controlled connection or host arguments."""
import contextlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.parse import urlencode

import oracle as ref
import candidate
from oracle import need

ROOT = Path(os.environ["RUNNER_TEMP"]) / "fang-atuin-stock-client"
CID = (ROOT / "pg.cid").read_text().strip()
CANDIDATE = Path("bazel-bin/fang_atuin").resolve(strict=True)
EVIDENCE = ROOT.parent / "fang-atuin-stock-client-evidence"


def install():
    password = secrets.token_hex(32)
    (ROOT / "sync-password").write_text(password)
    (ROOT / "session-key").write_bytes(secrets.token_bytes(32))
    ref.pg_identity(CID)
    need(not any(ref.pg_counts(CID).values()), "fixture must be fresh")
    ref.pg(CID, """
    BEGIN;
    CREATE ROLE fang_sync LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '""" + password + """';
    CREATE SCHEMA sync_private;
    REVOKE ALL ON SCHEMA sync_private FROM PUBLIC;
    CREATE TABLE sync_private.sessions (
        digest bytea PRIMARY KEY CHECK (octet_length(digest)=32),
        user_id bigint NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
        issued_at timestamptz NOT NULL DEFAULT current_timestamp,
        expires_at timestamptz NOT NULL DEFAULT current_timestamp + interval '30 days'
    );
    CREATE INDEX session_account ON sync_private.sessions(user_id,expires_at);
    GRANT USAGE ON SCHEMA public,sync_private TO fang_sync;
    GRANT SELECT, INSERT, DELETE ON sync_private.sessions TO fang_sync;
    GRANT SELECT, INSERT, UPDATE, DELETE ON public.users,public.store TO fang_sync;
    GRANT SELECT, DELETE ON public.history TO fang_sync;
    GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO fang_sync;
    ALTER ROLE fang_sync SET statement_timeout='5s';
    ALTER ROLE fang_sync SET idle_in_transaction_session_timeout='15s';
    COMMIT;
    """)


@contextlib.contextmanager
def process(stock, port):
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
        env.update(FANG_ATUIN_SYNC_DIR=str(ROOT), ATUIN_PORT=str(port))
        args = [str(CANDIDATE)]
    with subprocess.Popen(args, cwd=home, env=env, stdout=subprocess.DEVNULL,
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


def call(port, method, path, status, token=None, data=None):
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
        return json.loads(payload) if payload else None


def lifecycle(port):
    user = "lifecycle"
    password = secrets.token_hex(24)
    new = secrets.token_hex(24)
    credentials = dict(username=user, password=password)
    def login():
        return call(port, "POST", "/login", 200, data=credentials)["session"]
    a = call(port, "POST", "/register", 200, data=dict(credentials, email="d@example.invalid"))["session"]
    b = login()
    need(a != b, "login reused a token")
    call(port, "POST", "/login", 401, data=dict(credentials, password=new))
    call(port, "GET", "/api/v0/me", 400)
    call(port, "GET", "/api/v0/me", 200, a)
    call(port, "POST", "/logout", 200, a)
    call(port, "GET", "/api/v0/me", 403, a)
    c = login()
    call(port, "PATCH", "/account/password", 200, b, dict(current_password=password, new_password=new))
    for old in (b, c):
        call(port, "GET", "/api/v0/me", 403, old)
    call(port, "POST", "/login", 401, data=credentials)
    credentials["password"] = new
    d = login()
    ref.pg(CID, "UPDATE sync_private.sessions SET expires_at=now() WHERE user_id="
                "(SELECT id FROM public.users WHERE username='lifecycle');")
    call(port, "GET", "/api/v0/me", 403, d)
    live = login()
    original = ref.pg_state(CID)
    call(port, "POST", "/api/v0/record", 400, live, [{}])
    call(port, "DELETE", "/api/v0/store", 200, live)
    call(port, "DELETE", "/account", 200, live, {"password": new})
    call(port, "GET", "/api/v0/me", 403, live)
    need(ref.pg_state(CID) == original and ref.pg_counts(CID)["users"] == 2, "lifecycle crossed accounts")
    need(ref.pg_counts(CID)["sessions"] == 0, "raw stock sessions present")


def main():
    os.umask(0o077)
    ref.prepare_pg(CID, (ROOT / "service-password").read_bytes())
    ref.executable(ROOT / "server.tar.gz", "atuin-server", ROOT)
    with process(True, ref.choose_port()):
        print("Official migrations completed", flush=True)
    install()
    port = ref.choose_port()
    with process(False, port) as server:
        print("Verified candidate PID and executable", flush=True)
        result = candidate.check_candidate(ROOT / "client.tar.gz", ROOT, server, port, CID)
        print("Original CLI completed sync and isolation checks", flush=True)
        lifecycle(port)
        result.update(head=os.environ["GITHUB_SHA"], server_sha256=ref.sha(CANDIDATE.read_bytes()),
                      pool_limit=100, lifecycle=True)
    (EVIDENCE / "candidate.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
