"""Exact disposable PG17.6 witness; never use a real database or print data rows."""
import hashlib
import os
from pathlib import Path
import re
import selectors
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parents[1]
ADMIN="fang_protected_admin"
OWNER="fang_protected_owner"
DB="fang_protected_ci"
NAME="/fang-atuin-protected-auth-pg"
SCHEMA="fang_atuin_protected_auth"
DDL_SHA="1d0b9e4891d3ec8b8de41194fc55d935d40381cedcd35d2eb936a5c378dbfb1c"
GUARD_SHA="5bf97a9d4a1b600513fb2920033d6cb8044da3200672d6316c8c007b64be8521"
STOCK_REF="d57805f70157da858c3d7fb6644315cc7720f1dc"

def require(condition,reason):
    if not condition:raise SystemExit(reason)

def run(command,**kwargs):
    try:return subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,check=False,**kwargs)
    except (OSError,subprocess.TimeoutExpired):raise SystemExit("Protected fixture subprocess unavailable or timed out") from None

def exact_file(path,limit):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=limit,"Wrong protected fixture source")
    return path.read_bytes()

def container():
    require(os.environ.get("FANG_ATUIN_DISPOSABLE_PROTECTED_SCHEMA")=="yes","Disposable protected fixture not authorized")
    root=Path(os.environ["RUNNER_TEMP"])/"fang-atuin-protected-auth"
    require(root.is_dir() and not root.is_symlink() and root.stat().st_mode&0o077==0,"Wrong private fixture directory")
    cidfile=root/"pg.cid"
    require(cidfile.is_file() and not cidfile.is_symlink(),"Missing exact fixture container ID")
    cid=cidfile.read_text(encoding="ascii").strip()
    require(re.fullmatch(r"[a-f0-9]{64}",cid) is not None,"Wrong exact fixture container ID")
    found=run(["docker","inspect","--format","{{.Name}}",cid])
    require(found.returncode==0 and found.stdout.strip()==NAME.encode(),"Wrong disposable container identity")
    return cid

def command(cid,user,database,app=None):
    cmd=["docker","exec","-i","-e","PGOPTIONS=-c client_min_messages=warning"]
    if app is not None:
        require(app in ("fang_protected_writer","fang_protected_stale"),"Wrong fixed fixture application name")
        cmd+=["-e","PGAPPNAME="+app]
    return cmd+[cid,"psql","-X","-qAt","-v","ON_ERROR_STOP=1","-v","VERBOSITY=verbose","-U",user,"-d",database]

def psql(cid,sql,user=OWNER,database=DB,refuse=None):
    raw=sql.encode("utf-8") if isinstance(sql,str) else sql
    result=run(command(cid,user,database),input=raw)
    if refuse is None:
        require(result.returncode==0 and result.stderr==b"","Fixed protected PG statement failed")
        return result.stdout.strip()
    # Exact SQLSTATE only. Never print diagnostic values or commands.
    require(result.returncode!=0 and re.search(rb"(?m)^ERROR:\s+"+refuse.encode()+rb":",result.stderr) is not None,
            "Expected exact protected SQLSTATE refusal missing: "+refuse)
    return b""

def native(case):
    require(case in ("stock","protected","drift"),"Unknown native case")
    result=run([str(ROOT/"bazel-bin/protected_schema_fixture"),case])
    require(result.returncode==0 and result.stdout==b"" and result.stderr==b"","Native protected catalog case refused: "+case)

def ledger(cid):
    result=psql(cid,"SELECT version, success, pg_catalog.encode(checksum,'hex') FROM public._sqlx_migrations ORDER BY version;")
    rows=result.splitlines()
    require(len(rows)==22 and all(re.fullmatch(rb"[0-9]+\|t\|[a-f0-9]{96}",r) is not None for r in rows),
            "Wrong original migration ledger witness")
    return result

def absent(cid):
    require(psql(cid,"SELECT NOT EXISTS(SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname='"+SCHEMA+"');")==b"t",
            "Unacknowledged or failed migration created protected namespace")

def install(cid,user=OWNER,marker_version=1,refuse=None):
    require(marker_version in (1,2),"Wrong fixed marker control")
    ddl=exact_file(ROOT/"migrations/001-protected-auth.sql",8192)
    require(hashlib.sha256(ddl).hexdigest()==DDL_SHA,"Protected DDL source digest mismatch")
    guard=exact_file(ROOT/"fixtures/fresh-guard.sql",8192)
    require(hashlib.sha256(guard).hexdigest()==GUARD_SHA,"Protected fresh guard source digest mismatch")
    source=b"BEGIN;\n"+guard+ddl+(
        f"INSERT INTO {SCHEMA}.schema_version VALUES(1,{marker_version},pg_catalog.decode('{DDL_SHA}','hex'));\nCOMMIT;\n"
    ).encode("ascii")
    psql(cid,source,user=user,refuse=refuse)

def unchanged_stock(cid,old):
    require(ledger(cid)==old,"Original stock SQLx ledger changed")
    require(psql(cid,"SELECT NOT EXISTS(SELECT 1 FROM public.users) AND NOT EXISTS(SELECT 1 FROM public.sessions) AND NOT EXISTS(SELECT 1 FROM public.history) AND NOT EXISTS(SELECT 1 FROM public.store) AND NOT EXISTS(SELECT 1 FROM public.records);")==b"t","Original stock application tables were populated")

def fresh(cid):
    require(psql(cid,"SHOW server_version_num;",user=ADMIN,database="postgres")==b"170006","Wrong disposable PostgreSQL version")
    psql(cid,f"CREATE ROLE {OWNER} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;\n"
         f"CREATE DATABASE {DB} OWNER {OWNER};\nREVOKE ALL ON DATABASE {DB} FROM PUBLIC;",
         user=ADMIN,database="postgres")
    upstream=REPO/"atuin-reference"
    ref=run(["git","-C",str(upstream),"rev-parse","HEAD"])
    require(ref.returncode==0 and ref.stdout.strip()==STOCK_REF.encode(),"Wrong exact stock reference")
    seed=run(["python3","-I","fixtures/seed.py",str(upstream)],cwd=REPO/"packages/atuin-postgres-schema")
    require(seed.returncode==0 and 0<len(seed.stdout)<=131072,"Pinned stock source seed failed")
    psql(cid,seed.stdout)
    old=ledger(cid)
    native("stock")
    return old

def migration_controls(cid,old):
    absent(cid)
    install(cid,user=ADMIN,refuse="P0001")
    absent(cid)
    psql(cid,"INSERT INTO public.users(id,username,email,password) VALUES(99,'old-fixture','old@example.invalid','not-a-password-verifier');")
    install(cid,refuse="P0001")
    require(psql(cid,"SELECT count(*) FROM public.users WHERE id=99;")==b"1","Refused migration touched stock user")
    psql(cid,"DELETE FROM public.users WHERE id=99;")
    psql(cid,"INSERT INTO public.sessions(id,user_id,token) VALUES(99,99,'inert-legacy-marker');")
    install(cid,refuse="P0001")
    require(psql(cid,"SELECT count(*) FROM public.sessions;")==b"1","Refused migration touched stock session")
    psql(cid,"DELETE FROM public.sessions WHERE id=99;")
    # The pinned stock records relation still exists independently of
    # users/store. It has no account FK, so a separate inert orphan must
    # refuse installation even when all other application tables are empty.
    psql(cid,"INSERT INTO public.records(id,client_id,host,timestamp,version,tag,data,cek,user_id) VALUES"
             "('00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000002',"
             "'00000000-0000-0000-0000-000000000003',1,'fixture-v1','fixture','inert-data','inert-cek',99);")
    install(cid,refuse="P0001")
    absent(cid)
    require(psql(cid,"SELECT count(*) FROM public.records WHERE id='00000000-0000-0000-0000-000000000001';")==b"1",
            "Refused migration touched stock records")
    require(ledger(cid)==old,"Refused records migration touched original stock ledger")
    psql(cid,"DELETE FROM public.records WHERE id='00000000-0000-0000-0000-000000000001';")
    unchanged_stock(cid,old)
    install(cid,marker_version=2,refuse="23514")
    absent(cid)
    native("stock")
    install(cid)
    native("protected")
    install(cid,refuse="P0001")
    unchanged_stock(cid,old)
    print("Exact protected migration: owner/nonempty/legacy/records/replay refusals, transactional DDL rollback, separate version and stock ledger unchanged",flush=True)

def session_insert(key,digest,user,epoch,issued=10,expires=20):
    # All arguments are fixed inert fixture numbers or a single known hex
    # pair; these are synthetic digest-shaped bytes, never token material.
    require(type(key) is int and type(user) is int and type(epoch) is int and type(issued) is int and type(expires) is int
            and re.fullmatch(r"[a-f0-9]{2}",digest) is not None,"Wrong fixed digest fixture")
    return (f"INSERT INTO {SCHEMA}.session_digest VALUES"
            f"({key},pg_catalog.decode(repeat('{digest}',32),'hex'),{user},{epoch},{issued},{expires});")

def count_rows(cid):
    return psql(cid,f"SELECT (SELECT count(*) FROM {SCHEMA}.account_epoch),"
        f"(SELECT count(*) FROM {SCHEMA}.session_digest WHERE user_id=1),"
        f"(SELECT count(*) FROM {SCHEMA}.session_digest WHERE user_id=2),"
        "(SELECT count(*) FROM public.sessions);")

def password_change():
    return (f"SELECT id FROM public.users WHERE id=1 FOR UPDATE;\n"
            f"SELECT user_id FROM {SCHEMA}.account_epoch WHERE user_id=1 FOR UPDATE;\n"
            f"DELETE FROM {SCHEMA}.session_digest WHERE user_id=1;\n"
            "UPDATE public.users SET password='fixture-verified-replacement' WHERE id=1 AND password='fixture-original-a';\n"
            f"UPDATE {SCHEMA}.account_epoch SET credential_epoch=2 WHERE user_id=1 AND credential_epoch=1;\n")

def observed_change(cid,changed):
    sql=("SELECT (SELECT count(*) FROM public.users WHERE id=1 AND password='"+("fixture-verified-replacement" if changed else "fixture-original-a")+"'),"
         f"(SELECT count(*) FROM {SCHEMA}.account_epoch WHERE user_id=1 AND credential_epoch="+("2" if changed else "1")+"),"
         "(SELECT count(*) FROM public.users WHERE id=2 AND password='fixture-original-b');")
    require(psql(cid,sql)==b"1|1|1","Atomic scoped password/epoch witness differs")

def bounded_line(process,expected):
    # Small fixed stdout, no credentials. Unbuffered reads cannot hide a
    # prefetched line from the selector. No arbitrary diagnostic output.
    end=time.monotonic()+10
    pending=b""
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout,selectors.EVENT_READ)
        while time.monotonic()<end:
            if not selector.select(max(0,end-time.monotonic())):break
            chunk=os.read(process.stdout.fileno(),4096)
            if not chunk:break
            pending+=chunk
            require(len(pending)<=4096,"Protected writer output exceeded its fixed bound")
            while b"\n" in pending:
                line,pending=pending.split(b"\n",1)
                if line+b"\n"==expected:
                    require(not pending,"Unexpected additional protected writer output")
                    return
                require(line==b"1","Wrong private writer synchronization output")
    raise SystemExit("Exact protected writer barrier did not arrive")

def concurrent_stale(cid):
    # Hold the real account row/epoch locks across the synthetic change.
    # A second PostgreSQL session inserts the old epoch and must wait on
    # the FK/owner before being refused after committed epoch advance.
    writer=subprocess.Popen(command(cid,OWNER,DB,"fang_protected_writer"),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
    stale=None
    try:
        writer.stdin.write(("BEGIN; SET LOCAL statement_timeout='15s';\n"+password_change()+"SELECT 'held';\n").encode())
        writer.stdin.flush()
        bounded_line(writer,b"held\n")
        stale=subprocess.Popen(command(cid,OWNER,DB,"fang_protected_stale"),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        stale.stdin.write(("SET statement_timeout='12s';\n"+session_insert(1,"44",1,1)).encode())
        stale.stdin.close()
        stale.stdin=None
        end=time.monotonic()+8
        blocked=False
        while time.monotonic()<end and stale.poll() is None:
            row=psql(cid,"SELECT count(*) FROM pg_catalog.pg_stat_activity WHERE application_name='fang_protected_stale' "
                f"AND datname='{DB}' AND usename='{OWNER}' AND wait_event_type='Lock';",user=ADMIN,database="postgres")
            if row==b"1":blocked=True;break
            time.sleep(.025)
        require(blocked,"Stale epoch insert did not wait on actual relational lock")
        writer.stdin.write(b"COMMIT; SELECT 'committed';\n")
        writer.stdin.flush()
        bounded_line(writer,b"committed\n")
        writer.stdin.close();writer.stdin=None
        out,err=writer.communicate(timeout=10)
        require(writer.returncode==0 and out==b"" and err==b"","Exact synthetic writer commit refused")
        out,err=stale.communicate(timeout=15)
        require(stale.returncode!=0 and out==b"" and re.search(rb"(?m)^ERROR:\s+23503:",err) is not None,
                "Concurrent stale epoch was not rejected by exact FK")
    finally:
        for process in (writer,stale):
            if process is not None and process.poll() is None:
                process.kill();process.wait(timeout=10)

def transaction_controls(cid):
    psql(cid,"INSERT INTO public.users(id,username,email,password) VALUES"
             "(1,'fixture-a','a@example.invalid','fixture-original-a'),(2,'fixture-b','b@example.invalid','fixture-original-b');"
             f"INSERT INTO {SCHEMA}.account_epoch VALUES(1,1),(2,1);")
    for key,digest,user in ((1,"11",1),(1,"22",1),(2,"33",2)):
        psql(cid,session_insert(key,digest,user,1))
    require(count_rows(cid)==b"2|2|1|0","Wrong synthetic protected row census")
    psql(cid,session_insert(1,"11",1,1),refuse="23505")
    psql(cid,session_insert(0,"44",1,1),refuse="23514")
    psql(cid,session_insert(1,"44",1,1,-1,20),refuse="23514")
    psql(cid,session_insert(1,"44",1,1,20,20),refuse="23514")
    psql(cid,session_insert(1,"44",1,2),refuse="23503")
    psql(cid,session_insert(1,"44",99,1),refuse="23503")
    psql(cid,f"INSERT INTO {SCHEMA}.session_digest VALUES(1,decode('11','hex'),1,1,10,20);",refuse="23514")
    psql(cid,f"UPDATE {SCHEMA}.account_epoch SET credential_epoch=2 WHERE user_id=1;",refuse="23503")
    psql(cid,"BEGIN;\n"+password_change()+"ROLLBACK;")
    require(count_rows(cid)==b"2|2|1|0","Rolled-back credential change lost a session")
    observed_change(cid,False)
    concurrent_stale(cid)
    require(count_rows(cid)==b"2|0|1|0","Committed credential change did not revoke exactly one account's sessions")
    observed_change(cid,True)
    psql(cid,session_insert(1,"44",1,1),refuse="23503")
    psql(cid,session_insert(1,"44",1,2))
    psql(cid,"DELETE FROM public.users WHERE id=1;")
    require(count_rows(cid)==b"1|0|1|0","Account cascade changed another account or retained deleted scope")
    native("protected")
    print("Exact protected relational controls: digest/expiry/key/FK/duplicate, rollback, actual concurrent stale epoch, acknowledged scoped revocation and account delete",flush=True)

def drift_controls(cid,old):
    # Each mutation has one precise restoration; no verifier reads digests.
    cases=(
        ("CREATE TABLE "+SCHEMA+".unexpected(id int);","DROP TABLE "+SCHEMA+".unexpected;",OWNER),
        ("ALTER TABLE "+SCHEMA+".session_digest RENAME CONSTRAINT session_digest_pkey TO unexpected_pkey;",
         "ALTER TABLE "+SCHEMA+".session_digest RENAME CONSTRAINT unexpected_pkey TO session_digest_pkey;",OWNER),
        ("ALTER TABLE "+SCHEMA+".session_digest DROP CONSTRAINT session_digest_width, ADD CONSTRAINT session_digest_width CHECK(octet_length(digest)>=31);",
         "ALTER TABLE "+SCHEMA+".session_digest DROP CONSTRAINT session_digest_width, ADD CONSTRAINT session_digest_width CHECK(octet_length(digest)=32);",OWNER),
        ("ALTER TABLE "+SCHEMA+".session_digest DISABLE TRIGGER ALL;",
         "ALTER TABLE "+SCHEMA+".session_digest ENABLE TRIGGER ALL;",ADMIN),
        ("GRANT USAGE ON SCHEMA "+SCHEMA+" TO PUBLIC;","REVOKE USAGE ON SCHEMA "+SCHEMA+" FROM PUBLIC;",OWNER),
        ("GRANT SELECT ON "+SCHEMA+".session_digest TO PUBLIC;","REVOKE SELECT ON "+SCHEMA+".session_digest FROM PUBLIC;",OWNER),
        ("GRANT SELECT(digest) ON "+SCHEMA+".session_digest TO PUBLIC;","REVOKE SELECT(digest) ON "+SCHEMA+".session_digest FROM PUBLIC;",OWNER),
        ("CREATE DOMAIN "+SCHEMA+".unexpected_type AS bigint;","DROP DOMAIN "+SCHEMA+".unexpected_type;",OWNER),
        ("UPDATE "+SCHEMA+".schema_version SET source_sha256=decode(repeat('ee',32),'hex');",
         "UPDATE "+SCHEMA+".schema_version SET source_sha256=decode('"+DDL_SHA+"','hex');",OWNER),
        ("INSERT INTO public.sessions(id,user_id,token) VALUES(99,99,'inert-legacy-marker');",
         "DELETE FROM public.sessions WHERE id=99;",OWNER),
    )
    for change,restore,user in cases:
        psql(cid,change,user=user);native("drift");psql(cid,restore,user=user);native("protected")
    # PostgreSQL deliberately retains a dropped physical column slot. Refuse
    # raw-shaped column drift and its drop rather than treating it as restored.
    psql(cid,"ALTER TABLE "+SCHEMA+".session_digest ADD COLUMN raw_token bytea;")
    native("drift")
    psql(cid,"ALTER TABLE "+SCHEMA+".session_digest DROP COLUMN raw_token;")
    native("drift")
    # This is ONLY the disposable exact fixture. No arbitrary schema names,
    # no production reset. Remove the final synthetic user (cascade), confirm
    # all protected rows empty and rebuild the known exact new-empty profile.
    psql(cid,"DELETE FROM public.users WHERE id=2;")
    require(count_rows(cid)==b"0|0|0|0","Fixture data not empty before disposable reset")
    psql(cid,"DROP SCHEMA "+SCHEMA+" CASCADE;")
    absent(cid);native("stock");install(cid);native("protected")
    unchanged_stock(cid,old)
    print("Exact protected catalog drift: ten reversible cases, raw-shaped added/dropped attribute refused, fresh exact restoration",flush=True)

def main():
    cid=container()
    old=fresh(cid)
    migration_controls(cid,old)
    transaction_controls(cid)
    drift_controls(cid,old)
    print("Protected auth sidecar witness complete; no runtime store, auth or stock client claim",flush=True)

if __name__=="__main__":
    main()
