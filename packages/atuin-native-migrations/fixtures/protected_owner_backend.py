"""Hosted disposable protected owner readiness cases. No settings from users."""
import hashlib
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[3]
PACKAGE=ROOT/"packages/atuin-native-migrations"
SIDECAR=ROOT/"packages/atuin-protected-auth-schema"
ADMIN="fang_protected_startup_admin"
OWNER="fang_protected_startup_owner"
OUTSIDER="fang_protected_startup_outsider"
DB="fang_protected_startup_ci"
NAME="/fang-atuin-protected-startup-pg"
SCHEMA="fang_atuin_protected_auth"
DDL_SHA="1d0b9e4891d3ec8b8de41194fc55d935d40381cedcd35d2eb936a5c378dbfb1c"
GUARD_SHA="5bf97a9d4a1b600513fb2920033d6cb8044da3200672d6316c8c007b64be8521"
STOCK_REF="d57805f70157da858c3d7fb6644315cc7720f1dc"

def require(condition,reason):
    if not condition:raise SystemExit(reason)

def run(command,**kwargs):
    try:return subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90,check=False,**kwargs)
    except (OSError,subprocess.TimeoutExpired):raise SystemExit("Protected startup fixture subprocess unavailable or timed out") from None

def exact_file(path,hash_value):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=8192,"Missing exact startup fixture source")
    data=path.read_bytes()
    require(hashlib.sha256(data).hexdigest()==hash_value,"Wrong protected startup fixture source")
    return data

def container():
    require(os.environ.get("FANG_ATUIN_DISPOSABLE_PROTECTED_STARTUP")=="yes","Disposable owner startup fixture not authorized")
    root=Path(os.environ["RUNNER_TEMP"])/"fang-atuin-protected-startup"
    require(root.is_dir() and not root.is_symlink() and root.stat().st_mode&0o077==0,"Wrong private fixture directory")
    cidfile=root/"pg.cid"
    require(cidfile.is_file() and not cidfile.is_symlink(),"Missing exact fixture container ID")
    cid=cidfile.read_text(encoding="ascii").strip()
    require(re.fullmatch(r"[a-f0-9]{64}",cid) is not None,"Wrong exact fixture container ID")
    found=run(["docker","inspect","--format","{{.Name}}",cid])
    require(found.returncode==0 and found.stdout.strip()==NAME.encode(),"Wrong disposable container identity")
    return cid

def psql(cid,sql,user=OWNER,database=DB):
    data=sql.encode("utf-8") if isinstance(sql,str) else sql
    require(user in (OWNER,ADMIN) and database in (DB,"postgres"),"Wrong fixed fixture target")
    q=run(["docker","exec","-i","-e","PGOPTIONS=-c client_min_messages=warning",cid,
           "psql","-X","-qAt","-v","ON_ERROR_STOP=1","-U",user,"-d",database],input=data)
    require(q.returncode==0 and q.stderr==b"","Fixed protected startup PG statement failed")
    return q.stdout.strip()

def native(case):
    require(case in ("stock","protected","drift","legacy-ledger","cancel","late-cancel","deadline","scope","lock"),
            "Unknown owner readiness case")
    q=run([str(PACKAGE/"bazel-bin/protected_owner_fixture"),case])
    require(q.returncode==0 and q.stdout==b"" and q.stderr==b"","Actual protected owner startup case refused: "+case)

def ledger(cid):
    data=psql(cid,"SELECT version,description,installed_on::text,success,pg_catalog.encode(checksum,'hex'),execution_time "
             "FROM public._sqlx_migrations ORDER BY version;")
    require(0<len(data)<=32768,"Wrong bounded original ledger census")
    return data

def census(cid,installed):
    # Only counts, never password/PHC/token/digest/sample history data.
    sql=("SELECT (SELECT count(*) FROM public.users),(SELECT count(*) FROM public.sessions),"
         "(SELECT count(*) FROM public.history),(SELECT count(*) FROM public.store),(SELECT count(*) FROM public.records)")
    if installed:
        sql+=(","+"(SELECT count(*) FROM "+SCHEMA+".account_epoch),"
            "(SELECT count(*) FROM "+SCHEMA+".session_digest),"
            "(SELECT count(*) FROM "+SCHEMA+".schema_version)")
    counts=psql(cid,sql+";")
    pattern=rb"[0-9]+(?:\|[0-9]+){7}" if installed else rb"[0-9]+(?:\|[0-9]+){4}"
    require(re.fullmatch(pattern,counts) is not None,"Wrong bounded startup census")
    return counts

def observe(cid,case,installed):
    before=(ledger(cid),census(cid,installed))
    native(case)
    require((ledger(cid),census(cid,installed))==before,"Owner readiness changed durable fixture census")

def seed(cid):
    require(psql(cid,"SHOW server_version_num;",user=ADMIN,database="postgres")==b"170006","Wrong actual PG version")
    psql(cid,f"CREATE ROLE {OWNER} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;\n"
             f"CREATE ROLE {OUTSIDER} NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;\n"
             f"CREATE DATABASE {DB} OWNER {OWNER};\nREVOKE ALL ON DATABASE {DB} FROM PUBLIC;",
             user=ADMIN,database="postgres")
    upstream=ROOT/"atuin-reference"
    ref=run(["git","-C",str(upstream),"rev-parse","HEAD"])
    require(ref.returncode==0 and ref.stdout.strip()==STOCK_REF.encode(),"Wrong exact stock reference")
    payload=run(["python3","-I","fixtures/seed.py",str(upstream)],cwd=ROOT/"packages/atuin-postgres-schema")
    require(payload.returncode==0 and 0<len(payload.stdout)<=131072,"Pinned stock source seed failed")
    psql(cid,payload.stdout)
    old=ledger(cid)
    require(len(old.splitlines())==22 and census(cid,False)==b"0|0|0|0|0","Wrong newly stock-seeded database")
    observe(cid,"stock",False)
    ddl=exact_file(SIDECAR/"migrations/001-protected-auth.sql",DDL_SHA)
    guard=exact_file(SIDECAR/"fixtures/fresh-guard.sql",GUARD_SHA)
    # This is the existing immutable CI-only fresh installation witness, not
    # a startup write. The actual readiness binary never executes it.
    psql(cid,b"BEGIN;\n"+guard+ddl+(
        f"INSERT INTO {SCHEMA}.schema_version VALUES(1,1,pg_catalog.decode('{DDL_SHA}','hex'));\nCOMMIT;\n"
    ).encode("ascii"))
    observe(cid,"protected",True)
    require(ledger(cid)==old and census(cid,True)==b"0|0|0|0|0|0|0|1","Fresh marks or original stock ledger differs")
    return old

def populated(cid):
    psql(cid,"INSERT INTO public.users(id,username,email,password) VALUES"
             "(1,'fixture-a','a@example.invalid','inert-verifier-a'),(2,'fixture-b','b@example.invalid','inert-verifier-b');"
             f"INSERT INTO {SCHEMA}.account_epoch VALUES(1,1),(2,2);"
             f"INSERT INTO {SCHEMA}.session_digest VALUES"
             "(1,decode(repeat('11',32),'hex'),1,1,1,10),(2,decode(repeat('22',32),'hex'),2,2,2,20);")
    require(census(cid,True)==b"2|0|0|0|0|2|2|1","Wrong inert protected fixture census")
    observe(cid,"protected",True)

def drifts(cid):
    cases=(
        ("inherited-column","ALTER TABLE public.history ALTER COLUMN hostname DROP NOT NULL;",
         "ALTER TABLE public.history ALTER COLUMN hostname SET NOT NULL;",OWNER),
        ("inherited-index","ALTER TABLE public.users RENAME CONSTRAINT users_password_key TO unexpected_password_key;",
         "ALTER TABLE public.users RENAME CONSTRAINT unexpected_password_key TO users_password_key;",OWNER),
        ("inherited-default-sequence","ALTER SEQUENCE public.history_id_seq CACHE 2;",
         "ALTER SEQUENCE public.history_id_seq CACHE 1;",OWNER),
        ("inherited-public-function","CREATE FUNCTION public.unexpected() RETURNS integer LANGUAGE sql AS 'SELECT 1';",
         "DROP FUNCTION public.unexpected();",OWNER),
        ("unrelated-public-trigger",
         "CREATE TRIGGER unexpected BEFORE UPDATE ON public.history FOR EACH ROW EXECUTE FUNCTION pg_catalog.suppress_redundant_updates_trigger();",
         "DROP TRIGGER unexpected ON public.history;",OWNER),
        ("external-public-fk","CREATE SCHEMA fang_protected_extra; CREATE TABLE fang_protected_extra.wrong(id bigint REFERENCES public.history(id));",
         "DROP TABLE fang_protected_extra.wrong;DROP SCHEMA fang_protected_extra;",OWNER),
        ("missing-allowed-fk",f"ALTER TABLE {SCHEMA}.account_epoch DROP CONSTRAINT account_epoch_stock_user;",
         f"ALTER TABLE {SCHEMA}.account_epoch ADD CONSTRAINT account_epoch_stock_user FOREIGN KEY(user_id) REFERENCES public.users(id) ON DELETE CASCADE;",OWNER),
        ("changed-private-fk",f"ALTER TABLE {SCHEMA}.session_digest DROP CONSTRAINT session_digest_current_epoch,"
         f"ADD CONSTRAINT session_digest_current_epoch FOREIGN KEY(user_id,credential_epoch) REFERENCES {SCHEMA}.account_epoch(user_id,credential_epoch) ON DELETE CASCADE DEFERRABLE;",
         f"ALTER TABLE {SCHEMA}.session_digest DROP CONSTRAINT session_digest_current_epoch,"
         f"ADD CONSTRAINT session_digest_current_epoch FOREIGN KEY(user_id,credential_epoch) REFERENCES {SCHEMA}.account_epoch(user_id,credential_epoch) ON DELETE CASCADE;",OWNER),
        ("disabled-allowed-trigger","ALTER TABLE public.users DISABLE TRIGGER ALL;",
         "ALTER TABLE public.users ENABLE TRIGGER ALL;",ADMIN),
        ("private-check",f"ALTER TABLE {SCHEMA}.session_digest DROP CONSTRAINT session_digest_width,"
         "ADD CONSTRAINT session_digest_width CHECK(octet_length(digest)>=31);",
         f"ALTER TABLE {SCHEMA}.session_digest DROP CONSTRAINT session_digest_width,"
         "ADD CONSTRAINT session_digest_width CHECK(octet_length(digest)=32);",OWNER),
        ("private-column-acl",f"GRANT SELECT(digest) ON {SCHEMA}.session_digest TO PUBLIC;",
         f"REVOKE SELECT(digest) ON {SCHEMA}.session_digest FROM PUBLIC;",OWNER),
        ("stock-column-acl",f"GRANT SELECT(password) ON public.users TO {OUTSIDER};",
         f"REVOKE SELECT(password) ON public.users FROM {OUTSIDER};",OWNER),
        ("stock-table-acl",f"GRANT SELECT ON public.sessions TO {OUTSIDER};",
         f"REVOKE SELECT ON public.sessions FROM {OUTSIDER};",OWNER),
        ("owner-membership",f"GRANT {OWNER} TO {OUTSIDER};",
         f"REVOKE {OWNER} FROM {OUTSIDER};",ADMIN),
        ("marker",f"UPDATE {SCHEMA}.schema_version SET source_sha256=decode(repeat('ee',32),'hex');",
         f"UPDATE {SCHEMA}.schema_version SET source_sha256=decode('{DDL_SHA}','hex');",OWNER),
        ("legacy-raw-row","INSERT INTO public.sessions(id,user_id,token) VALUES(99,99,'inert-legacy-marker');",
         "DELETE FROM public.sessions WHERE id=99;",OWNER),
        ("orphan-user","INSERT INTO public.users(id,username,email,password) VALUES(99,'old-fixture','old@example.invalid','inert-old-verifier');",
         "DELETE FROM public.users WHERE id=99;",OWNER),
    )
    for name,change,restore,user in cases:
        psql(cid,change,user=user);observe(cid,"drift",True)
        psql(cid,restore,user=user);observe(cid,"protected",True)
        print("Exact protected owner readiness refused and restored: "+name,flush=True)
    # Preserve the complete original row, including its creation timestamp.
    psql(cid,"CREATE SCHEMA fang_protected_saved;"
             "CREATE TABLE fang_protected_saved.ledger AS SELECT * FROM public._sqlx_migrations "
             "WHERE version=(SELECT max(version) FROM public._sqlx_migrations);"
             "DELETE FROM public._sqlx_migrations WHERE version=(SELECT version FROM fang_protected_saved.ledger);")
    observe(cid,"legacy-ledger",True)
    psql(cid,"INSERT INTO public._sqlx_migrations SELECT * FROM fang_protected_saved.ledger;"
             "DROP TABLE fang_protected_saved.ledger;DROP SCHEMA fang_protected_saved;")
    observe(cid,"protected",True)
    print("Exact prior original ledger prefix refused and restored",flush=True)
    return len(cases)

def main():
    cid=container()
    old=seed(cid);populated(cid)
    count=drifts(cid)
    for case in ("cancel","late-cancel","deadline","scope","lock"):
        observe(cid,case,True)
    observe(cid,"protected",True)
    require(ledger(cid)==old and census(cid,True)==b"2|0|0|0|0|2|2|1","Protected startup changed original ledger or inert rows")
    psql(cid,"DELETE FROM public.users WHERE id IN (1,2);")
    observe(cid,"protected",True)
    require(ledger(cid)==old and census(cid,True)==b"0|0|0|0|0|0|0|1","Wrong final disposable row census")
    print("Protected owner readiness: %d reversible relational/catalog/ACL drifts, original prefix, bounded lock/cancel/deadline/identity cases and unchanged original ledger"%count,flush=True)

if __name__=="__main__":
    main()
