"""Hosted-only synthetic PostgreSQL fixture; never log credentials or row values."""
import os
from pathlib import Path
import subprocess
import sys
import time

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


def invoke(root, mode, marker=True):
    env = {"PATH": os.environ["PATH"], "RUNNER_TEMP": os.environ["RUNNER_TEMP"],
           "FANG_ATUIN_LEGACY_AUTH_DIR": str(root), "FANG_ATUIN_LEGACY_AUTH_PROVIDER": mode}
    if marker:
        env["FANG_ATUIN_DISPOSABLE_LEGACY_AUTH"] = "yes"
    return subprocess.run([str(ROOT / "fixtures/legacy-auth-ci/bazel-bin/legacy_auth_fixture")],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=120, check=False)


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
    run = invoke(root, mode)
    require(run.returncode == 0 and run.stderr == b"", "Synthetic auth fixture did not pass")
    if mode == "isolated":
        expected = b"synthetic stock registration, same-token login, wrong password, duplicate and atomic rollback passed"
        require(run.stdout.strip() == expected, "Wrong isolated fixture output")
        require(state(cid) == b"1|1|0|0", "Synthetic registration/rollback state differs")
        require(psql(cid, DATABASE,
                     "SELECT count(*)=1 AND bool_and(octet_length(token)=32 AND token ~ '^[A-Za-z0-9_-]+$') FROM public.sessions;") == b"t",
                "New synthetic stock token shape differs")
        require(psql(cid, DATABASE,
                     "SELECT count(*)=1 AND bool_and(octet_length(password)=97 AND left(password,31)='$argon2id$v=19$m=19456,t=2,p=1$') FROM public.users;") == b"t",
                "New synthetic stock PHC shape differs")
    else:
        require(run.stdout.strip() == b"system Argon2id unavailable; synthetic database unchanged",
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
