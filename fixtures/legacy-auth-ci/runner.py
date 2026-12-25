"""Hosted-only synthetic PostgreSQL fixture; never log credentials or row values."""
import os
from pathlib import Path
import subprocess
import sys
import time
import resource
import tempfile
import stat

NAME = "fang-atuin-legacy-auth-pg"
ADMIN = "fang_auth_fixture_admin"
OWNER = "fang_auth_fixture_owner"
SERVICE = "fang_auth_fixture_service"
DATABASE = "fang_auth_fixture_ci"
ROOT = Path(__file__).resolve().parents[2]


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def runner_dir():
    require(os.environ.get("FANG_ATUIN_DISPOSABLE_LEGACY_AUTH") == "yes",
            "Disposable auth fixture not authorized")
    root = Path(os.environ["RUNNER_TEMP"]) / "fang-atuin-legacy-auth"
    require(str(root) == os.environ.get("FANG_ATUIN_LEGACY_AUTH_DIR"),
            "Wrong disposable auth fixture path")
    require(root.is_dir() and not root.is_symlink() and (root.stat().st_mode & 0o077) == 0,
            "Wrong disposable auth fixture directory")
    cid = (root / "pg.cid").read_text(encoding="ascii").strip()
    require(len(cid) == 64 and all(c in "0123456789abcdef" for c in cid), "Wrong disposable container ID")
    check = subprocess.run(["docker", "inspect", "--format", "{{.Name}}", cid],
                           capture_output=True, timeout=15, check=False)
    require(check.returncode == 0 and check.stdout.strip() == f"/{NAME}".encode(),
            "Wrong disposable container identity")
    return root, cid


def fixed_file(root, name):
    path = root / name
    require(path.is_file() and not path.is_symlink() and (path.stat().st_mode & 0o077) == 0,
            "Wrong private synthetic input file")
    require(path.stat().st_size == 64, "Wrong synthetic input length")
    with path.open("rb") as stream:
        data = stream.read(65)
    require(len(data) == 64 and all(c in b"0123456789abcdef" for c in data),
            "Wrong synthetic input shape")
    return data


def psql(cid, database, sql):
    run = subprocess.run(["docker", "exec", "-i", cid, "psql", "-X", "-qAt",
                          "-v", "ON_ERROR_STOP=1", "-U", ADMIN, "-d", database],
                         input=sql.encode("utf-8"), stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, timeout=45, check=False)
    require(run.returncode == 0, "Fixed disposable PG command failed")
    return run.stdout.strip()


def state(cid):
    got = psql(cid, DATABASE,
               "SELECT (SELECT count(*) FROM public.users),"
               "(SELECT count(*) FROM public.sessions),"
               "(SELECT count(*) FROM public.history),"
               "(SELECT count(*) FROM public.store);")
    return got


def prepare(root, cid):
    require(psql(cid, "postgres", "SHOW server_version_num;") == b"170006", "Wrong PostgreSQL version")
    require(psql(cid, "postgres", "SHOW ssl;") == b"on", "TLS not enabled")
    require(psql(cid, "postgres",
                 "SELECT EXISTS(SELECT 1 FROM pg_hba_file_rules WHERE type LIKE 'host%' AND auth_method='scram-sha-256')"
                 " AND NOT EXISTS(SELECT 1 FROM pg_hba_file_rules WHERE type LIKE 'host%' AND auth_method NOT IN ('scram-sha-256','reject'));") == b"t",
            "Unexpected PostgreSQL host auth profile")
    for setting, expected in (("log_statement", b"none"), ("log_min_messages", b"panic"),
                              ("log_error_verbosity", b"terse"), ("log_min_error_statement", b"panic"),
                              ("log_parameter_max_length", b"0"), ("log_parameter_max_length_on_error", b"0")):
        require(psql(cid, "postgres", f"SHOW {setting};") == expected, "Unsafe fixture log configuration")
    secret = fixed_file(root, "service-password").decode("ascii")
    marker = fixed_file(root, "marker").decode("ascii")
    psql(cid, "postgres",
         f"CREATE ROLE {OWNER} NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;"
         f"CREATE ROLE {SERVICE} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD '{secret}';"
         f"CREATE DATABASE {DATABASE} OWNER {OWNER};"
         f"REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC;"
         f"GRANT CONNECT ON DATABASE {DATABASE} TO {SERVICE};")
    seed = subprocess.run([sys.executable, "-I", "fixtures/seed.py", str(ROOT / "atuin-reference")],
                          cwd=ROOT / "packages/atuin-postgres-schema",
                          capture_output=True, timeout=30, check=False)
    require(seed.returncode == 0, "Pinned migration source fixture failed")
    try:
        ddl = seed.stdout.decode("utf-8")
    except UnicodeError:
        raise SystemExit("Pinned migration source fixture encoding failed") from None
    psql(cid, DATABASE, f"SET ROLE {OWNER};\n" + ddl + "\nRESET ROLE;\n")
    psql(cid, DATABASE,
         f"REVOKE ALL ON SCHEMA public FROM PUBLIC;"
         f"GRANT USAGE ON SCHEMA public TO {SERVICE};"
         f"GRANT SELECT, INSERT ON public.users,public.sessions TO {SERVICE};"
         f"GRANT USAGE ON SEQUENCE public.users_id_seq, public.sessions_id_seq TO {SERVICE};"
         "CREATE SCHEMA ci_fixture_guard;"
         "CREATE TABLE ci_fixture_guard.marker(nonce text NOT NULL);"
         f"INSERT INTO ci_fixture_guard.marker VALUES ('{marker}');"
         "REVOKE ALL ON SCHEMA ci_fixture_guard FROM PUBLIC;"
         f"GRANT USAGE ON SCHEMA ci_fixture_guard TO {SERVICE};"
         f"GRANT SELECT ON ci_fixture_guard.marker TO {SERVICE};")
    require(psql(cid, DATABASE, "SELECT count(*) FROM public._sqlx_migrations;") == b"22",
            "Wrong disposable migration ledger")
    require(state(cid) == b"0|0|0|0", "Disposable database not empty")
    print("Prepared exact fresh upstream synthetic PG schema and CI-only guard")


FAULTS = {
    "cancel-delivery": ((0,0), None),
    "commit-disconnect": ((0,0), "terminate"),
    "late-commit": ((1,1), None),
    "stale-verifier": ((1,1), "WITH changed AS (UPDATE public.users SET password='fixture-invalid-after-verify' WHERE username='ci-alpha' RETURNING 1) SELECT count(*) FROM changed;"),
    "stale-session": ((1,1), "WITH changed AS (UPDATE public.sessions SET id=id+1000000 RETURNING 1) SELECT count(*) FROM changed;"),
    "stale-token": ((1,1), "WITH changed AS (UPDATE public.sessions SET token=CASE WHEN token=repeat('A',32) THEN repeat('B',32) ELSE repeat('A',32) END RETURNING 1) SELECT count(*) FROM changed;"),
    "stale-binding": ((1,1), "WITH changed AS (UPDATE public.sessions SET user_id=user_id+1000000 RETURNING 1) SELECT count(*) FROM changed;"),
    "missing-session": ((1,0), "WITH changed AS (DELETE FROM public.sessions RETURNING 1) SELECT count(*) FROM changed;"),
    "ambiguous-session": ((1,2), "WITH changed AS (INSERT INTO public.sessions(user_id,token) SELECT user_id,CASE WHEN token=repeat('A',32) THEN repeat('B',32) ELSE repeat('A',32) END FROM public.sessions RETURNING 1) SELECT count(*) FROM changed;"),
    "malformed-verifier": ((1,1), "WITH changed AS (UPDATE public.users SET password='fixture-invalid-before-verify' WHERE username='ci-alpha' RETURNING 1) SELECT count(*) FROM changed;"),
    "malformed-token": ((1,1), "WITH changed AS (UPDATE public.sessions SET token='fixture-invalid-token' RETURNING 1) SELECT count(*) FROM changed;"),
    "two-tenants": ((2,2), None),
}


def no_service_sessions(cid):
    for _ in range(50):
        if psql(cid,"postgres",
                f"SELECT count(*) FROM pg_stat_activity WHERE usename='{SERVICE}' AND datname='{DATABASE}';")==b"0":
            return
        time.sleep(0.1)
    raise SystemExit("Synthetic auth session did not retire")


def private_limit():
    # Fixed redacted stdout/stderr markers only. A wrong/bloated transcript
    # never enters logs, artifacts or a Python exception containing raw bytes.
    resource.setrlimit(resource.RLIMIT_FSIZE,(16_385,16_385))


def write_go(root,nonce):
    temporary=root/"fault-go.tmp"
    destination=root/"fault-go"
    require(not destination.exists() and not destination.is_symlink(),"Unexpected fault-go marker")
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,"wb",closefd=False) as handle:
            handle.write(nonce);handle.flush();os.fsync(fd)
        # Create final name exactly once, with its complete bytes, not a
        # partial file or a replaced unexpected alias.
        os.link(temporary,destination,follow_symlinks=False)
        require(destination.samefile(temporary),"Detached private fault marker")
    finally:
        os.close(fd)
        temporary.unlink()


def rendezvous(root,cid,process,change,mode):
    ready=root/"fault-ready"
    end=time.monotonic()+15
    nonce=fixed_file(root,"marker")
    while time.monotonic()<end:
        require(process.poll() is None,"Synthetic fault process exited before actual barrier")
        if ready.exists() or ready.is_symlink():
            st=ready.lstat()
            require(stat.S_ISREG(st.st_mode) and not ready.is_symlink() and (st.st_mode&0o077)==0
                    and st.st_size<=64,"Wrong private fault-ready marker")
            if st.st_size==64:
                require(fixed_file(root,"fault-ready")==nonce,"Wrong exact fault-ready nonce")
                break
        time.sleep(0.005)
    else:
        raise SystemExit("Synthetic fault barrier did not arrive")

    require(mode in FAULTS and FAULTS[mode][1]==change,"Wrong fixed disposable fault selection")
    if change=="terminate":
        require(state(cid)==b"0|0|0|0","Uncommitted rows visible to independent session")
        # At this exact stage the authenticated fixture owns one connection
        # with its acknowledged writes, but it has not sent COMMIT. Terminate
        # only that unique disposable service backend, then wait for exit.
        ready_backend=False
        for _ in range(25):
            who=psql(cid,"postgres",
                f"SELECT count(*) FROM pg_stat_activity WHERE usename='{SERVICE}' AND datname='{DATABASE}' AND state='idle in transaction';")
            if who==b"1":
                ready_backend=True
                break
            time.sleep(0.02)
        require(ready_backend and psql(cid,"postgres",
                f"SELECT count(*) FROM pg_stat_activity WHERE usename='{SERVICE}' AND datname='{DATABASE}';")==b"1",
                "Wrong exact precommit synthetic backend")
        require(psql(cid,"postgres",
                f"SELECT pg_terminate_backend(pid,5000) FROM pg_stat_activity WHERE usename='{SERVICE}' AND datname='{DATABASE}' AND state='idle in transaction';")==b"t",
                "Exact synthetic precommit disconnect refused")
        no_service_sessions(cid)
        require(state(cid)==b"0|0|0|0","Precommit disconnect retained unexpected rows")
    else:
        require(state(cid)==b"1|1|0|0","Wrong exact pre-fault synthetic rows")
        # The fixed admin changes one actual disposable row. The service
        # remains SELECT/INSERT-only; no DDL, extra grants or raw result.
        require(psql(cid,DATABASE,change)==b"1","Wrong exact disposable fault mutation count")
    write_go(root,nonce)


def invoke(root,mode,marker=True,fault=None,cid=None):
    env={"PATH":os.environ["PATH"],"RUNNER_TEMP":os.environ["RUNNER_TEMP"],
         "FANG_ATUIN_LEGACY_AUTH_DIR":str(root),"FANG_ATUIN_LEGACY_AUTH_PROVIDER":mode}
    if marker:env["FANG_ATUIN_DISPOSABLE_LEGACY_AUTH"]="yes"
    if fault is not None:
        require(mode=="isolated" and marker and fault in FAULTS and cid is not None,
                "Wrong disposable fault invocation")
        env["FANG_ATUIN_LEGACY_AUTH_FAULT"]=fault
        for name in ("fault-ready","fault-go","fault-go.tmp"):
            path=root/name
            require(not path.exists() and not path.is_symlink(),"Unexpected existing private fault marker")
    command=[str(ROOT/"fixtures/legacy-auth-ci/bazel-bin/legacy_auth_fixture")]
    try:
        with tempfile.TemporaryFile(dir=root) as out,tempfile.TemporaryFile(dir=root) as err:
            process=subprocess.Popen(command,env=env,stdout=out,stderr=err,
                                     preexec_fn=private_limit)
            try:
                if fault is not None and FAULTS[fault][1] is not None:
                    rendezvous(root,cid,process,FAULTS[fault][1],fault)
                process.wait(timeout=120)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=15)
            out.seek(0);err.seek(0)
            stdout=out.read(16_385);stderr=err.read(16_385)
            require(len(stdout)<=16_384 and len(stderr)<=16_384,"Synthetic process output refused")
            return subprocess.CompletedProcess(command,process.returncode,stdout,stderr)
    except (OSError,subprocess.TimeoutExpired):
        raise SystemExit("Synthetic auth process refused or exceeded its disposable deadline") from None
    finally:
        if fault is not None:
            for name in ("fault-ready","fault-go","fault-go.tmp"):
                path=root/name
                if path.exists() or path.is_symlink():
                    require(path.is_file() and not path.is_symlink(),"Wrong private synthetic fault marker cleanup")
                    path.unlink()


def fault_matrix(root,cid):
    require(state(cid)==b"0|0|0|0","Wrong fault-matrix start")
    for mode,(expected,change) in FAULTS.items():
        run=invoke(root,"isolated",fault=mode,cid=cid)
        exact=("synthetic typed auth fault passed: "+mode+"\n").encode("ascii")
        require(run.returncode==0 and run.stdout==exact and run.stderr==b"",
                "Exact typed synthetic fault witness refused: "+mode)
        no_service_sessions(cid)
        users,sessions=expected
        require(state(cid)==f"{users}|{sessions}|0|0".encode("ascii"),
                "Wrong independent durable synthetic fault rows: "+mode)
        if mode=="two-tenants":
            require(psql(cid,DATABASE,
                "SELECT count(*)=2 AND count(DISTINCT user_id)=2 FROM public.sessions;")==b"t",
                "Wrong independent two-tenant row binding")
        # All rows here were created by this exact ephemeral fixture;
        # only after the independently counted witness may we reset these
        # two disposable tables. Never touch production or history/store.
        require(psql(cid,DATABASE,"WITH gone AS (DELETE FROM public.sessions RETURNING 1) SELECT count(*) FROM gone;")
                ==str(sessions).encode("ascii"),"Wrong disposable session reset count")
        require(psql(cid,DATABASE,"WITH gone AS (DELETE FROM public.users RETURNING 1) SELECT count(*) FROM gone;")
                ==str(users).encode("ascii"),"Wrong disposable user reset count")
        require(state(cid)==b"0|0|0|0","Incomplete exact fault reset")
    print("Exact isolated typed auth fault controls: 12 synthetic cases and independent durable state",flush=True)

def refused(run, reason, cid):
    require(run.returncode != 0 and run.stdout == b"" and reason in run.stderr,
            "Expected fixed synthetic auth refusal was not observed")
    require(state(cid) == b"0|0|0|0", "Refused synthetic auth changed database rows")


def probe(root, cid):
    mode = os.environ.get("MODE")
    require(mode in ("isolated", "system"), "Unknown provider mode")
    require(state(cid) == b"0|0|0|0", "Disposable database not empty")
    refused(invoke(root, mode, marker=False), b"legacy auth CI configuration refused", cid)
    marker = fixed_file(root, "marker")
    wrong = (b"0" if marker[:1] != b"0" else b"1") + marker[1:]
    try:
        (root / "marker").write_bytes(wrong)
        refused(invoke(root, mode), b"legacy auth CI synthetic database guard refused", cid)
    finally:
        (root / "marker").write_bytes(marker)
    cert = (root / "ca.pem").read_bytes()
    try:
        (root / "ca.pem").write_bytes((root / "wrong.pem").read_bytes())
        refused(invoke(root, mode), b"legacy auth CI TLS/SCRAM transport refused", cid)
    finally:
        (root / "ca.pem").write_bytes(cert)
    try:
        psql(cid, "postgres", f"ALTER ROLE {SERVICE} CREATEDB;")
        refused(invoke(root, mode), b"legacy auth CI synthetic database guard refused", cid)
    finally:
        psql(cid, "postgres", f"ALTER ROLE {SERVICE} NOCREATEDB;")
    if mode == "isolated":
        fault_matrix(root,cid)
    run = invoke(root, mode)
    require(run.returncode == 0 and run.stderr == b"", "Synthetic auth fixture did not pass")
    if mode == "isolated":
        expected = b"synthetic strict commit wire controls: 5 exact cases\nsynthetic typed stock registration, same-token login, wrong password, duplicate rollback and session lookup passed"
        require(run.stdout.strip() == expected, "Wrong isolated fixture output")
        require(state(cid) == b"1|1|0|0", "Synthetic registration/rollback state differs")
        require(psql(cid, DATABASE,
                     "SELECT count(*)=1 AND bool_and(u.username='ci-alpha' AND u.id=s.user_id AND s.id>0) FROM public.users u INNER JOIN public.sessions s ON u.id=s.user_id;") == b"t",
                "Synthetic user/session tenant association differs")
        require(psql(cid, DATABASE,
                     "SELECT count(*)=1 AND bool_and(octet_length(token)=32 AND token ~ '^[A-Za-z0-9_-]+$') FROM public.sessions;") == b"t",
                "New synthetic stock token shape differs")
        require(psql(cid, DATABASE,
                     "SELECT count(*)=1 AND bool_and(octet_length(password)=97 AND left(password,31)='$argon2id$v=19$m=19456,t=2,p=1$') FROM public.users;") == b"t",
                "New synthetic stock PHC shape differs")
    else:
        require(run.stdout.strip() == b"synthetic strict commit wire controls: 5 exact cases\nsystem Argon2id unavailable; synthetic database unchanged",
                "Wrong system provider refusal")
        require(state(cid) == b"0|0|0|0", "Unavailable system provider wrote rows")
    for _ in range(50):
        if psql(cid, "postgres",
                f"SELECT count(*) FROM pg_stat_activity WHERE usename='{SERVICE}'") == b"0":
            break
        time.sleep(0.1)
    else:
        raise SystemExit("Synthetic auth session did not retire")
    print("Independent disposable auth guard, bounded profile and row-count checks passed:", mode)


def main():
    root, cid = runner_dir()
    if sys.argv[1:] == ["prepare"]:
        prepare(root, cid)
    elif sys.argv[1:] == ["probe"]:
        probe(root, cid)
    else:
        raise SystemExit("Expected prepare or probe")


if __name__ == "__main__":
    main()
