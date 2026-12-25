"""Prepare only the explicitly disposable authenticated PostgreSQL fixture.

The existing read-only schema seed script supplies exact original SQL and
canonical SQLx metadata. It is not a replacement for the separate real SQLx
migration oracle; #24/#25/#26 retain that evidence. No live DB or secret logs.
"""
import http.client
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = Path(__file__).resolve().parents[2].parent
SCHEMA = ROOT / "packages/atuin-postgres-schema"
REFERENCE = ROOT / "atuin-reference"
FIXTURE_NAME = "fang-atuin-startup-pg"

def fixture_dir():
    if os.environ.get("FANG_ATUIN_DISPOSABLE_SECURE_STARTUP") != "yes":
        raise RuntimeError("disposable fixture permission required")
    root = Path(os.environ["RUNNER_TEMP"]).resolve()
    directory = Path(os.environ["FANG_ATUIN_STARTUP_FIXTURE_DIR"]).resolve()
    if directory.parent != root or directory.name != "fang-atuin-secure-startup":
        raise RuntimeError("unexpected disposable fixture directory")
    return directory

def container(directory):
    cid = (directory / "tls.cid").read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{64}", cid):
        raise RuntimeError("invalid disposable container id")
    name = subprocess.check_output(["docker", "inspect", "--format", "{{.Name}}", cid],
                                   text=True, timeout=10).strip()
    if name != "/" + FIXTURE_NAME:
        raise RuntimeError("wrong disposable backend")
    return cid

def psql(cid, database, sql):
    if database not in ("postgres", "fang_atuin_ready", "fang_atuin_partial", "fang_atuin_empty"):
        raise RuntimeError("unexpected disposable database")
    run = subprocess.run(["docker", "exec", "-i", cid, "psql", "-X", "-v", "ON_ERROR_STOP=1",
                          "-U", "fang_admin", "-d", database],
                         input=sql, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if run.returncode != 0:
        raise RuntimeError("disposable fixture SQL preparation failed")

def source_sql(prefix):
    # Reuse the exact existing independent source/ledger generator. The
    # workflow verified the complete original 22-file source manifest
    # beforehand. For a genuine historical prefix, give it only that exact
    # original prefix and corresponding checksum entries, not a shortened
    # final ledger or a semicolon-split reconstruction.
    if prefix == 22:
        return subprocess.check_output([sys.executable, "-I", str(SCHEMA / "fixtures/seed.py"),
                                        str(REFERENCE)], cwd=SCHEMA, text=True, timeout=20)
    if prefix != 3:
        raise RuntimeError("unsupported disposal fixture prefix")
    manifest = json.loads((SCHEMA / "fixtures/upstream-ledger.json").read_text())
    if len(manifest["migrations"]) != 22:
        raise RuntimeError("expected exact original source count")
    manifest["migrations"] = manifest["migrations"][:prefix]
    with tempfile.TemporaryDirectory(prefix="fang-atuin-startup-seed-") as tmp:
        tmp = Path(tmp)
        (tmp / "fixtures").mkdir()
        (tmp / "fixtures/upstream-ledger.json").write_text(json.dumps(manifest), encoding="utf-8")
        upstream = tmp / "upstream"
        suffix = Path("crates/atuin-server/src/db/postgres/migrations")
        (upstream / suffix).mkdir(parents=True)
        for migration in manifest["migrations"]:
            name = migration["filename"]
            if Path(name).name != name or not name.endswith(".sql"):
                raise RuntimeError("unexpected pinned filename")
            shutil.copyfile(REFERENCE / suffix / name, upstream / suffix / name)
        return subprocess.check_output([sys.executable, "-I", str(SCHEMA / "fixtures/seed.py"),
                                        str(upstream)], cwd=tmp, text=True, timeout=20)

def prepare():
    directory = fixture_dir()
    cid = container(directory)
    owner = (directory / "owner-password").read_text(encoding="ascii")
    reader = (directory / "reader-password").read_text(encoding="ascii")
    if not all(re.fullmatch(r"[0-9a-f]{64}", value) for value in (owner, reader)):
        raise RuntimeError("invalid generated fixture credential shape")
    # Pipe SQL only into the local Unix socket of this exact disposable
    # container. Never include a password in argv, stdout or exceptions.
    psql(cid, "postgres", f"""SET password_encryption='scram-sha-256';
CREATE ROLE fang_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '{owner}';
CREATE ROLE fang_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD '{reader}';
CREATE DATABASE fang_atuin_ready OWNER fang_owner;
CREATE DATABASE fang_atuin_partial OWNER fang_owner;
CREATE DATABASE fang_atuin_empty OWNER fang_owner;
""")
    psql(cid, "fang_atuin_ready", "GRANT USAGE, CREATE ON SCHEMA public TO fang_owner;\nSET ROLE fang_owner;\n" + source_sql(22))
    psql(cid, "fang_atuin_partial", "GRANT USAGE, CREATE ON SCHEMA public TO fang_owner;\nSET ROLE fang_owner;\n" + source_sql(3))
    # Synthetic data only. Original final schema and all checksums are from
    # the existing independent generator. Keep retained legacy records.
    psql(cid, "fang_atuin_ready", """SET ROLE fang_owner;
INSERT INTO public.users(username,email,password) VALUES ('fixture-a','a@example.invalid','synthetic-hash');
INSERT INTO public.sessions(user_id,token) VALUES (1,'synthetic-token');
INSERT INTO public.history(client_id,user_id,hostname,timestamp,data) VALUES ('fixture-h',1,'fixture-host','2024-01-02','synthetic-opaque');
INSERT INTO public.records(id,client_id,host,parent,timestamp,version,tag,data,cek,user_id)
VALUES ('00000000-0000-7000-8000-000000000001','00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000021',NULL,1700000000000000001,'v1','history','synthetic-legacy','synthetic-cek',1);
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
VALUES ('00000000-0000-7000-8000-000000000031','00000000-0000-4000-8000-000000000041','00000000-0000-4000-8000-000000000021',0,1700000000000000002,'v1','history','synthetic-store','synthetic-cek',1);
GRANT USAGE ON SCHEMA public TO fang_reader;
GRANT SELECT ON public._sqlx_migrations TO fang_reader;
""")
    psql(cid, "fang_atuin_partial", """SET ROLE fang_owner;
INSERT INTO public.users(username,email,password) VALUES ('fixture-old','old@example.invalid','synthetic-old');
INSERT INTO public.history(client_id,user_id,hostname,timestamp,data) VALUES ('fixture-old-h',1,'fixture-host','2024-01-02','synthetic-old-history');
""")
    print("Disposable exact full/original-three/empty schema fixtures prepared; separate non-superuser owner and restricted reader")


HOST = "127.0.0.1"
PORT = 8888
STARTUP_ENV = "FANG_ATUIN_"
READY = "fang_atuin_ready"
PARTIAL = "fang_atuin_partial"
EMPTY = "fang_atuin_empty"
DB_ADDRESS = "127.0.0.1:15434"

def sql(cid, database, statement):
    if database not in (READY, PARTIAL, EMPTY):
        raise RuntimeError("unexpected disposable database")
    return subprocess.check_output(["docker", "exec", cid, "psql", "-X", "-v", "ON_ERROR_STOP=1",
                                    "-U", "fang_admin", "-d", database, "-Atc", statement],
                                   text=True, timeout=20).strip()

def port_open():
    try:
        with socket.create_connection((HOST, PORT), timeout=0.1):
            return True
    except OSError:
        return False

def wait_closed():
    deadline = time.monotonic() + 5.0
    while port_open():
        if time.monotonic() >= deadline:
            raise RuntimeError("loopback listener remains open")
        time.sleep(0.02)

def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    wait_closed()

def bounded_log(handle, secrets):
    handle.flush()
    handle.seek(0)
    data = handle.read(8193)
    if len(data) > 8192 or any(secret and secret in data for secret in secrets):
        raise RuntimeError("startup output exceeded redaction boundary")
    return data

def process_env(base, changes):
    env = {k:v for k,v in os.environ.items() if not k.startswith(STARTUP_ENV)}
    env.update(base)
    env.update({k:v for k,v in changes.items() if v is not None})
    for k,v in changes.items():
        if v is None:
            env.pop(k,None)
    return env

def negative(binary, base, changes, label, expected, secrets):
    wait_closed()
    with tempfile.TemporaryFile() as output:
        child = subprocess.Popen([str(binary)], env=process_env(base,changes),
                                 stdout=output, stderr=output)
        try:
            deadline = time.monotonic() + 80
            while child.poll() is None:
                if port_open():
                    raise RuntimeError("unexpected accepted listener for " + label)
                if time.monotonic() >= deadline:
                    raise RuntimeError("secure refusal exceeded bounded fixture time: " + label)
                time.sleep(0.015)
            if child.returncode == 0 or port_open():
                raise RuntimeError("secure startup did not refuse: " + label)
            data = bounded_log(output,secrets)
            if expected.encode() not in data:
                raise RuntimeError("unexpected redacted error class for " + label)
        finally:
            stop(child)
    print("Secure startup refused before listener:", label, flush=True)

def request(method,path,body=None):
    connection=http.client.HTTPConnection(HOST,PORT,timeout=3)
    try:
        headers={"Connection":"close","X-Atuin-Capabilities-Known":"stale",
                 "X-Atuin-Capabilities-Enforce":"1"}
        if body is not None:
            headers["Content-Type"]="application/json"
        connection.request(method,path,body=body,headers=headers)
        response=connection.getresponse()
        data=response.read(4097)
        assert len(data)<=4096
        return response.status,tuple(response.getheaders()),data
    finally:
        connection.close()

def field(headers,name):
    return [value for key,value in headers if key.lower()==name]

def verify_outer(headers):
    # Preserve exact occurrence counts; a merged dictionary could hide
    # a duplicate public field. No raw headers or response data are logged.
    assert field(headers,"atuin-version")==["18.29.0"]
    assert field(headers,"x-clacks-overhead")==["GNU Terry Pratchett, Kris Nova"]
    assert not field(headers,"x-atuin-capabilities-available")

def verify_health(method):
    status,headers,body=request(method,"/healthz")
    assert status==200
    verify_outer(headers)
    assert field(headers,"content-type")==["application/json"]
    assert not field(headers,"allow")
    if method=="GET":
        assert body==b'{"status":"healthy"}' and field(headers,"content-length")==["20"]
    else:
        # The pinned Fang HEAD serializer still omits Content-Length.
        assert method=="HEAD" and body==b"" and not field(headers,"content-length")

def verify_miss(method,path,expected,body=None):
    status,headers,data=request(method,path,body)
    assert status==expected
    verify_outer(headers)
    if expected==404:
        assert field(headers,"content-type")==["text/plain; charset=utf-8"]
        assert not field(headers,"allow")
        if method=="HEAD":
            assert data==b"" and not field(headers,"content-length")
        else:
            assert data==b"404 not found" and field(headers,"content-length")==["13"]
    else:
        # Preserve the compiled Fang list (stock Axum spells GET,HEAD).
        assert expected==405 and field(headers,"allow")==["GET, HEAD"]
        assert not field(headers,"content-type") and data==b""

def owner_sessions(cid):
    return int(sql(cid,READY,"SELECT count(*) FROM pg_stat_activity WHERE usename='fang_owner' AND datname=current_database() AND backend_type='client backend'"))

def positive(binary,cid,base,secrets,changes=None,expected_pool=0):
    wait_closed()
    with tempfile.TemporaryFile() as output:
        child=subprocess.Popen([str(binary)],env=process_env(base,changes or {}),stdout=output,stderr=output)
        try:
            deadline=time.monotonic()+80
            while not port_open():
                if child.poll() is not None or time.monotonic()>=deadline:
                    raise RuntimeError("secure startup did not admit exact final profile")
                time.sleep(.02)
            verify_health("GET")
            verify_health("HEAD")
            for path in ("/api/v0/capabilities","/api/v0/record","/login"):
                verify_miss("GET",path,404)
                verify_miss("HEAD",path,404)
            for path in ("/login","/register","/api/v0/record"):
                verify_miss("POST",path,404,b"{}")
            for method in ("POST","OPTIONS","PUT"):
                verify_miss(method,"/healthz",405)
            deadline=time.monotonic()+10
            while owner_sessions(cid)!=0:
                if child.poll() is not None or time.monotonic()>=deadline:
                    raise RuntimeError("schema-owner connection not retired")
                time.sleep(.02)
            assert child.poll() is None
            wait_pool(cid,expected_pool,child)
            bounded_log(output,secrets)
        finally:
            stop(child)
    wait_pool(cid,0)
    if expected_pool:
        print("Secure explicit production pool retained one lazy idle TLS session; health and outer 404/405 envelope; owner retired",flush=True)
    else:
        print("Secure exact final startup admitted health and outer 404/405 envelope; owner session retired",flush=True)

def pool_state(cid):
    # Independent admin observer on this exact disposable container, never the
    # service's owner/reader credentials or a production DB. Return only pids
    # and readiness flags; do not log queries, rows, passwords or token data.
    raw=sql(cid,READY,"""SELECT COALESCE(jsonb_agg(jsonb_build_array(a.pid,s.ssl,a.state) ORDER BY a.pid),'[]'::jsonb)::text
        FROM pg_catalog.pg_stat_activity a LEFT JOIN pg_catalog.pg_stat_ssl s ON s.pid=a.pid
        WHERE a.datname=current_database() AND a.usename='fang_reader' AND a.backend_type='client backend'""")
    rows=json.loads(raw)
    if not isinstance(rows,list) or any(not isinstance(row,list) or len(row)!=3 or type(row[0]) is not int or row[0]<=0 for row in rows):
        raise RuntimeError("unexpected disposable pool observer shape")
    return rows

def wait_pool(cid,expected,child=None):
    deadline=time.monotonic()+15
    while True:
        rows=pool_state(cid)
        if len(rows)==expected and all(row[1] is True and row[2]=="idle" for row in rows):
            pids={row[0] for row in rows}
            if len(pids)!=expected:
                raise RuntimeError("duplicate disposable backend identity")
            return pids
        if time.monotonic()>=deadline or (child is not None and child.poll() is not None):
            raise RuntimeError("unexpected held/idle secure pool count or TLS state")
        time.sleep(.025)

def expect_marker(child,expected,buffer):
    # Bounded exact fixture protocol over a local CI-only pipe. Do not wait
    # unboundedly for a line or print child output. A normal service never
    # reads stdin or exposes this test control channel.
    deadline=time.monotonic()+90
    while b"\n" not in buffer:
        remaining=deadline-time.monotonic()
        if remaining<=0 or not select.select([child.stdout],[],[],remaining)[0]:
            raise RuntimeError("pool fixture control timeout")
        block=os.read(child.stdout.fileno(),min(4096,8193-len(buffer)))
        if not block:
            raise RuntimeError("pool fixture closed before expected marker")
        buffer+=block
        if len(buffer)>8192:
            raise RuntimeError("pool fixture control output exceeded bound")
    line,buffer=buffer.split(b"\n",1)
    if line!=expected:
        raise RuntimeError("unexpected pool fixture marker")
    return buffer

def send_marker(child,byte):
    if child.stdin is None:
        raise RuntimeError("missing fixture control pipe")
    child.stdin.write(byte)
    child.stdin.flush()

def retained_pool_fixture(binary,cid,base,changes,secrets):
    wait_closed()
    wait_pool(cid,0)
    assert owner_sessions(cid)==0
    with tempfile.TemporaryFile() as output:
        child=subprocess.Popen([str(binary)],env=process_env(base,changes),
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=output)
        buffer=b""
        try:
            buffer=expect_marker(child,b"pool-held-100",buffer)
            held=wait_pool(cid,100,child)
            assert not port_open() and owner_sessions(cid)==0
            send_marker(child,b"R")
            buffer=expect_marker(child,b"pool-replaced-100",buffer)
            replaced=wait_pool(cid,100,child)
            assert len(held & replaced)==99 and len(replaced-held)==1
            assert not port_open() and owner_sessions(cid)==0
            send_marker(child,b"I")
            buffer=expect_marker(child,b"pool-idle-100",buffer)
            assert wait_pool(cid,100,child)==replaced
            send_marker(child,b"G")
            deadline=time.monotonic()+30
            while not port_open():
                if child.poll() is not None or time.monotonic()>=deadline:
                    raise RuntimeError("admitted pooled service did not start")
                time.sleep(.025)
            for _ in range(3):
                verify_health("GET")
                verify_health("HEAD")
            verify_miss("GET","/api/v0/record",404)
            verify_miss("HEAD","/api/v0/record",404)
            verify_miss("POST","/api/v0/record",404,b"{}")
            verify_miss("POST","/healthz",405)
            verify_miss("OPTIONS","/healthz",405)
            assert wait_pool(cid,100,child)==replaced and owner_sessions(cid)==0
            send_marker(child,b"S")
            buffer=expect_marker(child,b"pool-graceful-stop",buffer)
            assert buffer==b"" and child.wait(timeout=15)==0
            assert child.stdout.read(1)==b""
            bounded_log(output,secrets)
            wait_closed()
            wait_pool(cid,0)
            assert owner_sessions(cid)==0
        finally:
            if child.stdin is not None:
                child.stdin.close()
            stop(child)
            if child.stdout is not None:
                child.stdout.close()
    print("Real 100 distinct held TLS/SCRAM service leases, exact three saturation refusals, reset reuse and one retired replacement; same pool retained during health and outer 404/405 envelope, ordinary cooperative shutdown and all sessions gone",flush=True)

def snapshot(cid):
    return sql(cid,READY,"""SELECT jsonb_build_object(
        'ledger',(SELECT jsonb_agg(to_jsonb(t) ORDER BY version) FROM public._sqlx_migrations t),
        'users',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.users t),
        'sessions',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.sessions t),
        'history',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.history t),
        'records',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.records t),
        'store',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.store t),
        'sequence_states',jsonb_build_array(
          (SELECT jsonb_build_array(last_value,is_called) FROM public.users_id_seq),
          (SELECT jsonb_build_array(last_value,is_called) FROM public.sessions_id_seq),
          (SELECT jsonb_build_array(last_value,is_called) FROM public.sessions_user_id_seq),
          (SELECT jsonb_build_array(last_value,is_called) FROM public.history_id_seq),
          (SELECT jsonb_build_array(last_value,is_called) FROM public.history_user_id_seq)))::text""")

def partial_snapshot(cid):
    return sql(cid,PARTIAL,"""SELECT jsonb_build_object(
        'ledger',(SELECT jsonb_agg(to_jsonb(t) ORDER BY version) FROM public._sqlx_migrations t),
        'users',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.users t),
        'history',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.history t))::text""")

def probe():
    directory=fixture_dir()
    cid=container(directory)
    binary=Path(os.environ["FANG_ATUIN_STARTUP_BINARY"]).resolve()
    if binary.name!="fang_atuin_secure" or not binary.is_file():
        raise RuntimeError("wrong actual startup executable")
    pool_binary=Path(os.environ["FANG_ATUIN_POOL_FIXTURE_BINARY"]).resolve()
    if pool_binary.name!="pool_fixture" or not pool_binary.is_file():
        raise RuntimeError("wrong actual hosted pool fixture executable")
    owner=directory/"owner-password"
    reader=directory/"reader-password"
    wrong=directory/"wrong-password"
    bootstrap=directory/"bootstrap-password"
    # Synthetic secret files only; check output for accidental secret bytes.
    secrets=[p.read_bytes() for p in (owner,reader,wrong,bootstrap)]
    if not all(re.fullmatch(b"[0-9a-f]{64}",s) for s in secrets):
        raise RuntimeError("unexpected generated credential shape")
    base={
        "FANG_ATUIN_PG_ADDRESS":DB_ADDRESS,
        "FANG_ATUIN_PG_CERT_IDENTITY":"localhost",
        "FANG_ATUIN_PG_CA_FILE":str(directory/"ca.pem"),
        "FANG_ATUIN_PG_DATABASE":READY,
        "FANG_ATUIN_PG_SCHEMA_OWNER":"fang_owner",
        "FANG_ATUIN_PG_PASSWORD_FILE":str(owner),
    }
    before=snapshot(cid)
    incomplete=partial_snapshot(cid)
    assert sql(cid,READY,"SELECT count(*) FROM public._sqlx_migrations")=="22"
    assert sql(cid,PARTIAL,"SELECT count(*) FROM public._sqlx_migrations")=="3"
    assert sql(cid,EMPTY,"SELECT to_regclass('public._sqlx_migrations') IS NULL")=="t"
    assert sql(cid,READY,"SELECT NOT rolsuper FROM pg_roles WHERE rolname='fang_owner'")=="t"
    positive(binary,cid,base,secrets)
    bad_mode=directory/"insecure-password"
    bad_mode.write_bytes(secrets[0]);bad_mode.chmod(0o644)
    long_file=directory/"long-password"
    long_file.write_bytes(b"x"*1025);long_file.chmod(0o600)
    empty_file=directory/"empty-password"
    empty_file.write_bytes(b"");empty_file.chmod(0o600)
    symlink=directory/"linked-password"
    symlink.symlink_to(owner)
    configuration="invalid secure startup configuration"
    credential="secure startup credential refused"
    transport="authenticated PostgreSQL connection refused"
    schema="final PostgreSQL readiness refused"
    pool_refused="authenticated PostgreSQL service pool refused"
    pool_changes={
        "FANG_ATUIN_PG_POOL_CAPACITY":"100",
        "FANG_ATUIN_PG_POOL_USER":"fang_reader",
        "FANG_ATUIN_PG_POOL_PASSWORD_FILE":str(reader),
    }
    # No selected protected or unknown profile can enter the existing
    # health witness. All these real executable refusals have valid stock
    # settings except the deliberately missing credential priority witness.
    for label,profile,changes in [
        ("protected profile unavailable", "protected-v1", {}),
        ("protected profile cannot select existing pool", "protected-v1", pool_changes),
        ("protected profile refused before password file", "protected-v1",
         {"FANG_ATUIN_PG_PASSWORD_FILE":str(directory/"missing")}),
        ("empty explicit auth profile", "", {}),
        ("stock auth alias forbidden", "stock", {}),
        ("legacy CI profile forbidden", "legacy-ci", {}),
        ("unknown future protected profile", "protected-v2", {}),
        ("noncanonical auth profile case", "Protected-v1", {}),
        ("leading auth profile whitespace", " protected-v1", {}),
        ("trailing auth profile whitespace", "protected-v1 ", {}),
        ("overlong unknown auth profile", "x"*128, {}),
    ]:
        negative(binary,base,{**changes,"FANG_ATUIN_AUTH_PROFILE":profile},label,configuration,secrets)

    # Real connection-attempt witness, not a SQL or TLS imitation. The
    # disposable loopback socket is demonstrably accepting before the
    # selected profile is refused. No bytes are exchanged or logged.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as untouched:
        untouched.bind((HOST,0))
        untouched.listen(4)
        untouched.settimeout(2)
        address=untouched.getsockname()
        if address[1]==PORT:
            raise RuntimeError("unexpected disposable connection trap overlaps health listener")
        with socket.create_connection(address,timeout=2):
            accepted,_=untouched.accept()
            accepted.close()
        negative(binary,base,{**pool_changes,
                 "FANG_ATUIN_AUTH_PROFILE":"protected-v1",
                 "FANG_ATUIN_PG_ADDRESS":f"{HOST}:{address[1]}"},
                 "protected profile refused before owner connection",configuration,secrets)
        untouched.setblocking(False)
        try:
            accepted,_=untouched.accept()
        except BlockingIOError:
            pass
        else:
            accepted.close()
            raise RuntimeError("protected profile unexpectedly attempted a connection")
    wait_pool(cid,0)
    assert owner_sessions(cid)==0 and snapshot(cid)==before
    print("Twelve explicit auth-profile refusals, credential priority and zero connection/listener observation",flush=True)

    for label,changes,error in [
        ("missing explicit configuration",{"FANG_ATUIN_PG_ADDRESS":None},configuration),
        ("invalid listener backlog",{"FANG_ATUIN_LISTEN_BACKLOG":"4097"},configuration),
        ("relative credential path",{"FANG_ATUIN_PG_PASSWORD_FILE":"relative-password"},configuration),
        ("missing credential file",{"FANG_ATUIN_PG_PASSWORD_FILE":str(directory/"missing")},credential),
        ("non-regular credential path",{"FANG_ATUIN_PG_PASSWORD_FILE":str(directory)},credential),
        ("insecure file mode",{"FANG_ATUIN_PG_PASSWORD_FILE":str(bad_mode)},credential),
        ("overflow credential",{"FANG_ATUIN_PG_PASSWORD_FILE":str(long_file)},credential),
        ("empty credential",{"FANG_ATUIN_PG_PASSWORD_FILE":str(empty_file)},credential),
        ("symlink credential",{"FANG_ATUIN_PG_PASSWORD_FILE":str(symlink)},credential),
        ("wrong verified identity",{"FANG_ATUIN_PG_CERT_IDENTITY":"wrong.invalid"},transport),
        ("wrong CA",{"FANG_ATUIN_PG_CA_FILE":str(directory/"wrong.pem")},transport),
        ("wrong SCRAM password",{"FANG_ATUIN_PG_PASSWORD_FILE":str(wrong)},transport),
        ("refuse server without TLS",{"FANG_ATUIN_PG_ADDRESS":"127.0.0.1:15435"},transport),
        ("refuse TLS trust instead of SCRAM",{"FANG_ATUIN_PG_ADDRESS":"127.0.0.1:15436"},transport),
        ("authenticated role not schema owner",{"FANG_ATUIN_PG_SCHEMA_OWNER":"fang_reader",
          "FANG_ATUIN_PG_PASSWORD_FILE":str(reader)},schema),
        ("original incomplete prefix three",{"FANG_ATUIN_PG_DATABASE":PARTIAL},schema),
        ("absent ledger",{"FANG_ATUIN_PG_DATABASE":EMPTY},schema),
        ("pool role without explicit cap",{"FANG_ATUIN_PG_POOL_USER":"fang_reader"},configuration),
        ("pool cap without role/password",{"FANG_ATUIN_PG_POOL_CAPACITY":"100"},configuration),
        ("pool zero slots",{**pool_changes,"FANG_ATUIN_PG_POOL_CAPACITY":"0"},configuration),
        ("pool excessive cap",{**pool_changes,"FANG_ATUIN_PG_POOL_CAPACITY":"101"},configuration),
        ("pool noncanonical cap",{**pool_changes,"FANG_ATUIN_PG_POOL_CAPACITY":"01"},configuration),
        ("pool owner instead of service role",{**pool_changes,"FANG_ATUIN_PG_POOL_USER":"fang_owner"},configuration),
        ("pool owner password file reused",{**pool_changes,"FANG_ATUIN_PG_POOL_PASSWORD_FILE":str(owner)},configuration),
        ("pool relative password file",{**pool_changes,"FANG_ATUIN_PG_POOL_PASSWORD_FILE":"relative-password"},configuration),
        ("pool unsafe password file",{**pool_changes,"FANG_ATUIN_PG_POOL_PASSWORD_FILE":str(bad_mode)},credential),
        ("pool wrong SCRAM password",{**pool_changes,"FANG_ATUIN_PG_POOL_PASSWORD_FILE":str(wrong)},pool_refused),
        ("pool cannot bypass incomplete owner readiness",{**pool_changes,"FANG_ATUIN_PG_DATABASE":PARTIAL},schema),
    ]:
        negative(binary,base,changes,label,error,secrets)
    wait_pool(cid,0)
    # All alterations are limited to the exact disposable synthetic role.
    sql(cid,READY,"GRANT fang_owner TO fang_reader")
    try:
        negative(binary,base,pool_changes,"service role member of schema owner",pool_refused,secrets)
    finally:
        sql(cid,READY,"REVOKE fang_owner FROM fang_reader")
    wait_pool(cid,0)
    # A hostile equality operator in a role's explicitly earlier search-path
    # schema can mask only the service's OID membership while leaving the
    # database-owner comparison intact. The original owner profile checks
    # public and uses its own safe path; avoid touching public schema objects.
    psql(cid,READY,"""CREATE SCHEMA fang_pool_shadow;
GRANT USAGE ON SCHEMA fang_pool_shadow TO fang_reader;
CREATE FUNCTION fang_pool_shadow.member_equal(pg_catalog.oid,pg_catalog.oid)
RETURNS boolean LANGUAGE sql STABLE AS $fixture$
  SELECT CASE WHEN $1 OPERATOR(pg_catalog.=) $2
     AND $1 OPERATOR(pg_catalog.=) (SELECT oid FROM pg_catalog.pg_roles
          WHERE rolname OPERATOR(pg_catalog.=) 'fang_reader'::pg_catalog.name)
  THEN false ELSE $1 OPERATOR(pg_catalog.=) $2 END;
$fixture$;
CREATE OPERATOR fang_pool_shadow.= (
  LEFTARG = pg_catalog.oid, RIGHTARG = pg_catalog.oid,
  FUNCTION = fang_pool_shadow.member_equal);
ALTER ROLE fang_reader IN DATABASE fang_atuin_ready SET search_path TO fang_pool_shadow,pg_catalog,public;
""")
    try:
        # Positive control: this path cannot mask the exact admitted probe.
        positive(binary,cid,base,secrets,pool_changes,1)
        sql(cid,READY,"GRANT fang_owner TO fang_reader")
        try:
            # Independently demonstrate the unqualified comparison can see no
            # membership while the real catalog-qualified comparison sees it.
            witness=sql(cid,READY,"""SET ROLE fang_reader;
SET search_path TO fang_pool_shadow,pg_catalog,public;
SELECT NOT EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members m
  WHERE m.member=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname OPERATOR(pg_catalog.=) current_user))
AND EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members m
  WHERE m.member OPERATOR(pg_catalog.=) (SELECT oid FROM pg_catalog.pg_roles WHERE rolname OPERATOR(pg_catalog.=) current_user));
""")
            assert witness.splitlines()[-1]=="t"
            negative(binary,base,pool_changes,"service role membership hidden by shadow OID equality",pool_refused,secrets)
        finally:
            sql(cid,READY,"REVOKE fang_owner FROM fang_reader")
    finally:
        psql(cid,READY,"""ALTER ROLE fang_reader IN DATABASE fang_atuin_ready RESET search_path;
DROP OPERATOR fang_pool_shadow.= (pg_catalog.oid, pg_catalog.oid);
DROP FUNCTION fang_pool_shadow.member_equal(pg_catalog.oid,pg_catalog.oid);
DROP SCHEMA fang_pool_shadow;
""")
    assert sql(cid,READY,"SELECT NOT EXISTS(SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname='fang_pool_shadow')")=="t"
    wait_pool(cid,0)
    sql(cid,READY,"ALTER ROLE fang_reader BYPASSRLS")
    try:
        negative(binary,base,pool_changes,"service role BYPASSRLS",pool_refused,secrets)
    finally:
        sql(cid,READY,"ALTER ROLE fang_reader NOBYPASSRLS")
    wait_pool(cid,0)
    positive(binary,cid,base,secrets,pool_changes,1)
    retained_pool_fixture(pool_binary,cid,base,pool_changes,secrets)
    assert snapshot(cid)==before
    assert snapshot(cid)==before
    assert partial_snapshot(cid)==incomplete
    assert sql(cid,EMPTY,"SELECT to_regclass('public._sqlx_migrations') IS NULL")=="t"

    # Explicit fixture-only mutations, independently observe that rejection
    # does not repair or migrate anything, then restore exact baseline.
    sql(cid,READY,"UPDATE public._sqlx_migrations SET success=false WHERE version=20210425153745")
    dirty=snapshot(cid)
    assert dirty!=before
    negative(binary,base,{},"dirty ledger",schema,secrets)
    assert snapshot(cid)==dirty
    sql(cid,READY,"UPDATE public._sqlx_migrations SET success=true WHERE version=20210425153745")
    assert snapshot(cid)==before
    sql(cid,READY,"ALTER TABLE public.store ALTER COLUMN tag DROP NOT NULL")
    assert sql(cid,READY,"SELECT NOT attnotnull FROM pg_attribute WHERE attrelid='public.store'::regclass AND attname='tag'")=="t"
    negative(binary,base,{},"catalog drift",schema,secrets)
    assert sql(cid,READY,"SELECT NOT attnotnull FROM pg_attribute WHERE attrelid='public.store'::regclass AND attname='tag'")=="t"
    sql(cid,READY,"ALTER TABLE public.store ALTER COLUMN tag SET NOT NULL")
    assert snapshot(cid)==before

    # Hold the exact original SQLx advisory key on a separate admin
    # connection. The real startup must refuse instead of waiting, serving,
    # applying or stealing the lock. Only this disposable helper is ended.
    key=0x3d32ad9e * zlib.crc32(READY.encode("utf-8"))
    holder=subprocess.Popen(["docker","exec","-i","-e","PGAPPNAME=fang-startup-lock",cid,
        "psql","-X","-v","ON_ERROR_STOP=1","-U","fang_admin","-d",READY,"-At"],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    observed_lock="SELECT EXISTS(SELECT 1 FROM pg_locks l JOIN pg_stat_activity a ON a.pid=l.pid WHERE l.locktype='advisory' AND l.granted AND a.application_name='fang-startup-lock' AND a.datname=current_database())"
    try:
        # Keep the separate session alive until the exact tested process has
        # refused; do not make admission depend on a fixed sleep duration.
        holder.stdin.write(f"SELECT pg_advisory_lock({key});\n")
        holder.stdin.flush()
        deadline=time.monotonic()+5
        while sql(cid,READY,observed_lock)!="t":
            if holder.poll() is not None or time.monotonic()>=deadline:
                raise RuntimeError("independent startup lock was not held")
            time.sleep(.02)
        negative(binary,base,{},"held SQLx advisory lock",schema,secrets)
        assert sql(cid,READY,observed_lock)=="t"
        holder.stdin.write(f"SELECT pg_advisory_unlock({key});\n\\q\n")
        holder.stdin.flush()
        holder.stdin.close()
        assert holder.wait(timeout=15)==0
        assert holder.stdout.read().strip()=="t"
        assert sql(cid,READY,observed_lock)=="f"
    finally:
        if holder.poll() is None:
            try:
                holder.stdin.close()
            except OSError:
                pass
            try:
                holder.wait(timeout=5)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.wait(timeout=5)
    assert snapshot(cid)==before
    positive(binary,cid,base,secrets)
    assert snapshot(cid)==before and partial_snapshot(cid)==incomplete
    assert sql(cid,EMPTY,"SELECT to_regclass('public._sqlx_migrations') IS NULL")=="t"
    print("All authenticated startup refusals, exact restored readiness and synthetic data/ledger preservation passed",flush=True)


if __name__=="__main__":
    if sys.argv[1:]==["prepare"]:
        prepare()
    elif sys.argv[1:]==["probe"]:
        probe()
    else:
        raise SystemExit("usage: startup.py prepare|probe")
