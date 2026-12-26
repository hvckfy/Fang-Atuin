#!/usr/bin/env python3
"""Hosted disposable SQL catalogue evidence only; not a native auth owner."""
import argparse
import contextlib
import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import stat
import subprocess
import sys
import tarfile
import time
from urllib.parse import urlencode

IMAGE="postgres:17.6-bookworm@sha256:f3bd19c606e442c3d7bdfa8002e03fe260a1023351e0ea4598032022b68dd6e3"
UPSTREAM="d57805f70157da858c3d7fb6644315cc7720f1dc"
STOCK_ARCHIVE="ed0031df2c4b641b9b172c92fdcb46fa03a2abb330024d910b3f9805f4fe0b45"
STOCK_LEDGER="c5817097c29de923873574322234ece98bc1d0d1fdb3431751d43027943aab97"
SOURCE_MARKER="4d4ad578453588c0e55efb2cfdfd35db1e29620c45198d682dc0976a9202690e"
ROOT="packages/atuin-protected-auth-v2-schema"
FILES=("fresh-guard.sql","schema.sql","grants.sql","empty-markers.sql","catalogue-expected.json",
       "catalogue.sql","stock-face.sql","marker-read.sql","verify-empty.sql")
ADMIN="fang_at_v2_bootstrap"
OWNER="fang_at_v2_owner"
REFERENCE_OWNER="fang_at_v2_stock_oracle"
DB="fang_atuin_v2_ci"
REFERENCE_DB="fang_atuin_v2_stock_oracle"
ROLES=tuple("fang_at_v2_"+x for x in ("credential","preview","issue","record_read","record_write",
     "record_reset","password_change","self_revoke"))
A3_ROLES=(OWNER,)+ROLES
ALL_ROLES=(OWNER,REFERENCE_OWNER)+ROLES
PG_NAME="fang-atuin-a3-catalogue-pg"
PG_PORT=15445
HOST="127.0.0.1"
MAINTENANCE=5062413524388757809
LIMIT=2*1024*1024
BASE=Path("fang-a3-empty-catalogue")
STAGE="entry"
COMMAND_ENV=None
READINESS=None
PROVISION_DIAGNOSTIC=None
FRESH_DIAGNOSTIC=None
ROLE_DRIFT_DIAGNOSTIC=None


class Refused(ValueError):
    pass


def need(ok):
    if not ok:
        raise Refused("fixed scope refused")


def stage(value):
    global STAGE
    need(re.fullmatch(r"[a-z0-9-]{1,60}",value) is not None)
    STAGE=value


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def unique(rows):
    result={}
    for k,v in rows:
        need(k not in result)
        result[k]=v
    return result


def decode(raw):
    return json.loads(raw.decode("utf-8",errors="strict"),object_pairs_hook=unique)


def regular(path,maximum):
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and not path.is_symlink() and 0<info.st_size<=maximum)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and (before.st_dev,before.st_ino,before.st_size)==
             (info.st_dev,info.st_ino,info.st_size))
        with os.fdopen(fd,"rb",closefd=False) as file:
            data=file.read(maximum+1)
        after=os.fstat(fd)
        need(len(data)==info.st_size and (before.st_dev,before.st_ino,before.st_size,before.st_ctime_ns,
             before.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_ctime_ns,after.st_mtime_ns))
        need(path.lstat().st_ino==before.st_ino)
        return data
    finally:
        os.close(fd)


def write_new(path,data,mode=0o600):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"wb") as file:
        file.write(data)


def private_command_env(directory):
    home=directory/"tool-home"
    docker_config=directory/"docker-config"
    home.mkdir(mode=0o700)
    docker_config.mkdir(mode=0o700)
    # Exact GitHub-hosted local Docker socket; no ambient context, remote
    # endpoint, auth config, action token, SSH agent, or proxy credentials.
    need(stat.S_ISSOCK(Path("/var/run/docker.sock").stat().st_mode))
    return {"PATH":"/usr/bin:/bin:/usr/sbin:/sbin","HOME":str(home),
            "XDG_CONFIG_HOME":str(home),"DOCKER_CONFIG":str(docker_config),
            "DOCKER_HOST":"unix:///var/run/docker.sock","LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC",
            "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0",
            "GIT_OPTIONAL_LOCKS":"0"}


def command(args,*,env=None,cwd=None,stdin=None,timeout=60,ok=True):
    # No subprocess output, argv, exception, password, path or SQL is ever
    # printed or included in evidence. Hosted commands only; fixed scope.
    selected=COMMAND_ENV if env is None else env
    need(selected is not None)
    p=subprocess.run(args,env=selected,cwd=cwd,input=stdin,stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE,timeout=timeout,check=False)
    need(type(p.returncode) is int and len(p.stdout)<=8*LIMIT and len(p.stderr)<=8*LIMIT)
    if ok:
        need(p.returncode==0)
    return p


def git(work,*args):
    return command(["git","-C",str(work),*args],timeout=30).stdout


def source_identity(work,reference,head):
    need(git(work,"rev-parse","HEAD").strip()==head.encode())
    need(git(reference,"rev-parse","HEAD").strip()==UPSTREAM.encode())
    need(not git(work,"diff","--name-only","HEAD","--"))
    need(not git(reference,"diff","--name-only","HEAD","--"))
    rows=git(work,"ls-tree","-r","HEAD","--",ROOT).splitlines()
    expected=[]
    for row in rows:
        left,sep,path=row.partition(b"\t")
        need(sep==b"\t" and left.startswith(b"100644 blob ") and
             re.fullmatch(rb"[0-9a-f]{40}",left.split()[-1]) is not None)
        rel=path.decode("utf-8")
        raw=regular(work/rel,128*1024)
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        need(blob==left.split()[-1].decode("ascii"))
        expected.append(rel)
    need(set(expected)=={ROOT+"/fixtures/"+p for p in FILES}|
         {ROOT+"/README.md",ROOT+"/ci/ACCEPTANCE.md",ROOT+"/ci/check-pg.py"})
    need(not git(work,"ls-files","--others","--exclude-standard","--",ROOT))
    # Existing independently reviewed stock source aligner and its
    # manifest/ledger inputs are fixed, not self-authenticating PR code.
    for rel,expected_blob in (
        ("fixtures/sqlx-oracle/verify-source-alignment.py","127dfb36d04e2248224545cc7f1f9f803a6f8996"),
        ("fixtures/sqlx-oracle/atuin-v1829-span-witness.json","83c89011ec7ab3fbc100f2d949e9de6d322352fa"),
        ("packages/atuin-postgres-schema/fixtures/upstream-ledger.json","8018bf3b1aa21b74f4c0b4897da3b6f327d71f05"),
        ("packages/atuin-postgres-schema/src/ledger.rt","82a47722a3eb7457fc4aa6ad07747c5f24101f14"),
    ):
        raw=regular(work/rel,128*1024)
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        need(blob==expected_blob and git(work,"rev-parse","HEAD:"+rel).strip()==expected_blob.encode())
    ledger_path=work/"packages/atuin-postgres-schema/fixtures/upstream-ledger.json"
    ledger_raw=regular(ledger_path,64*1024)
    need(sha(ledger_raw)==STOCK_LEDGER)
    # This pinned existing source alignment binds all22 original blobs,
    # native ledger, SQLx lockfile and ranges. It executes no project build.
    check=command(["python3","-I","-B",str(work/"fixtures/sqlx-oracle/verify-source-alignment.py"),
                   str(reference),str(work),head],timeout=45)
    need(check.stdout.startswith(b"Aligned 22 native ledger entries,"))
    source=b"".join((ROOT+"/fixtures/"+p).encode()+b"\0"+regular(work/ROOT/"fixtures"/p,128*1024)+b"\0"
                    for p in FILES)
    ledger=decode(ledger_raw)
    need(ledger["commit"]==UPSTREAM and ledger["sqlx"]=="0.9.1" and len(ledger["migrations"])==22)
    need(sha(source)==SOURCE_MARKER)
    return SOURCE_MARKER,ledger


def stock_executable(archive,directory):
    raw=regular(archive,64*LIMIT)
    need(sha(raw)==STOCK_ARCHIVE)
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as packed:
        members=[m for m in packed.getmembers() if Path(m.name).name=="atuin-server"]
        need(len(members)==1 and members[0].isfile() and 0<members[0].size<=128*LIMIT and
             not Path(members[0].name).is_absolute() and ".." not in Path(members[0].name).parts)
        with packed.extractfile(members[0]) as member:
            data=member.read(128*LIMIT+1)
        need(len(data)==members[0].size and data.startswith(b"\x7fELF\x02\x01"))
    binary=directory/"atuin-server"
    write_new(binary,data,0o700)
    env={"PATH":"/usr/bin:/bin","HOME":str(directory),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC"}
    version=command([str(binary),"-V"],env=env,cwd=directory,timeout=10)
    need(re.fullmatch(rb"atuin-server 18\.29\.0\s*",version.stdout) is not None)
    return binary,{"archive_sha256":sha(raw),"executable_sha256":sha(data),"bytes":len(data),"version":"18.29.0"}


def image_identity(cid,label):
    need(re.fullmatch(r"[a-f0-9]{64}",cid) is not None)
    info=decode(command(["docker","inspect",cid]).stdout)
    need(type(info) is list and len(info)==1)
    item=info[0]
    need(item["Id"]==cid and item["Name"]=="/"+PG_NAME and item["Config"]["Image"]==IMAGE and
         item["Config"]["Labels"]["io.fang.atuin.a3"]==label and item["State"]["Running"] is True)
    need(item["NetworkSettings"]["Ports"]["5432/tcp"]==[{"HostIp":HOST,"HostPort":str(PG_PORT)}])
    networks=item["NetworkSettings"]["Networks"]
    need(set(networks)=={"bridge"})
    gateway=ipaddress.IPv4Address(networks["bridge"]["Gateway"])
    need(gateway.is_private)
    return str(gateway)


def prepare_container(directory,label):
    global READINESS
    stage("postgres-reserved-name")
    need(not command(["docker","container","ls","-a","--filter","name=^/"+PG_NAME+"$","--format","{{.Names}}"]).stdout)
    stage("postgres-network-gateway")
    gateway_raw=command(["docker","network","inspect","bridge","--format",
                "{{(index .IPAM.Config 0).Gateway}}"]).stdout.strip().decode("ascii")
    gateway=ipaddress.IPv4Address(gateway_raw)
    need(str(gateway)==gateway_raw and gateway.is_private and not gateway.is_loopback)
    stage("postgres-private-mount-sources")
    certs=directory/"certs"
    certs.mkdir(mode=0o755)
    # The fixture umask is deliberately 077. An explicit mkdir mode is
    # filtered by that umask; the PostgreSQL UID behind the bind mount
    # must traverse this public-certificate directory. Its host parent
    # remains private (0700); no credential directory is relaxed.
    certs.chmod(0o755)
    creds=directory/"credentials"
    creds.mkdir(mode=0o700)
    bootstrap=secrets.token_hex(32)
    write_new(directory/"bootstrap-password",bootstrap.encode())
    passwords={role:secrets.token_hex(32) for role in ALL_ROLES}
    for role,value in passwords.items():
        write_new(creds/(role+".password"),value.encode())
    # For every real denial supply the actual correct synthetic password
    # for the attempted fixed role/database. Even the bootstrap witness
    # has a fixture-only pgpass; the HBA must reject its TCP connection.
    for role,value in {**passwords,ADMIN:bootstrap}.items():
        write_new(creds/(role+".pgpass"),"".join(
            host+":5432:"+db+":"+role+":"+value+"\n" for host in ("localhost","/var/run/postgresql")
            for db in (DB,REFERENCE_DB,"postgres")).encode())
    stage("postgres-ca-and-server-cert")
    command(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj",
             "/CN=Fang Atuin A3 disposable CA","-keyout",str(directory/"ca.key"),"-out",str(certs/"ca.pem")])
    command(["openssl","req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=localhost",
             "-keyout",str(certs/"server.key"),"-out",str(directory/"server.csr")])
    write_new(directory/"extensions",b"subjectAltName=DNS:localhost\nextendedKeyUsage=serverAuth\n")
    command(["openssl","x509","-req","-in",str(directory/"server.csr"),"-CA",str(certs/"ca.pem"),
        "-CAkey",str(directory/"ca.key"),"-CAcreateserial","-days","1","-extfile",str(directory/"extensions"),
        "-out",str(certs/"server.crt")])
    os.chmod(certs/"ca.pem",0o644)
    os.chmod(certs/"server.crt",0o644)
    os.chmod(certs/"server.key",0o600)
    # Only the actual isolated host gateway and in-container TCP loopback
    # can authenticate, and only TLS/SCRAM on the two reserved databases.
    a3_roles=",".join(A3_ROLES)
    hba=("local all "+ADMIN+" trust\nlocal all all reject\n"
         "hostssl "+DB+" "+a3_roles+" 127.0.0.1/32 scram-sha-256\n"
         "hostssl "+DB+" "+a3_roles+" "+str(gateway)+"/32 scram-sha-256\n"
         "hostssl "+REFERENCE_DB+" "+REFERENCE_OWNER+" 127.0.0.1/32 scram-sha-256\n"
         "hostssl "+REFERENCE_DB+" "+REFERENCE_OWNER+" "+str(gateway)+"/32 scram-sha-256\n"
         "host all all 0.0.0.0/0 reject\nhost all all ::0/0 reject\n").encode()
    stage("postgres-hba-file")
    write_new(certs/"pg_hba.conf",hba,0o644)
    # As with the directory, make the nonsecret HBA readable under the
    # actual umask; it contains only fixed role names and network rules.
    (certs/"pg_hba.conf").chmod(0o644)
    stage("postgres-pinned-image-pull")
    command(["docker","pull",IMAGE],timeout=180)
    stage("postgres-image-identity")
    uid=command(["docker","run","--rm","--network","none",IMAGE,"id","-u","postgres"]).stdout.strip()
    gid=command(["docker","run","--rm","--network","none",IMAGE,"id","-g","postgres"]).stdout.strip()
    need(re.fullmatch(rb"[1-9][0-9]{0,8}",uid) is not None and re.fullmatch(rb"[1-9][0-9]{0,8}",gid) is not None)
    stage("postgres-private-key-owner")
    owner=uid.decode()+":"+gid.decode()
    command(["sudo","chown",owner,str(certs/"server.key"),str(directory/"bootstrap-password")])
    stage("postgres-host-mount-modes")
    for path,mode in ((directory,0o700),(creds,0o700),(certs,0o755),(certs/"ca.pem",0o644),
                      (certs/"server.crt",0o644),(certs/"pg_hba.conf",0o644),
                      (certs/"server.key",0o600),(directory/"bootstrap-password",0o600)):
        info=path.lstat()
        need(not path.is_symlink() and stat.S_IMODE(info.st_mode)==mode)
        if path in (certs/"server.key",directory/"bootstrap-password"):
            need(stat.S_ISREG(info.st_mode) and info.st_uid==int(uid) and info.st_gid==int(gid))
    stage("postgres-actual-mounted-access")
    # Same pinned image, same numeric nonroot identity, same readonly
    # mount paths. This no-network preflight checks real permissions
    # without reading or printing the key or bootstrap password bytes.
    access=command(["docker","run","--rm","--network","none","--user",owner,
        "--mount","type=bind,source="+str(certs)+",target=/certs,readonly",
        "--mount","type=bind,source="+str(directory/"bootstrap-password")+",target=/pg-password,readonly",
        "--entrypoint","/bin/sh",IMAGE,"-ec",
        'test "$(id -u):$(id -g)" = "$1"; '
        'test -d /certs; test -r /certs; test -x /certs; test "$(stat -c %a /certs)" = 755; '
        'for f in /certs/ca.pem /certs/server.crt /certs/pg_hba.conf; do '
        'test -f "$f"; test ! -L "$f"; test -r "$f"; test "$(stat -c %a "$f")" = 644; done; '
        'for f in /certs/server.key /pg-password; do '
        'test -f "$f"; test ! -L "$f"; test -r "$f"; '
        'test "$(stat -c %a:%u:%g "$f")" = "600:$1"; done',
        "fang-a3-mount-access",owner],timeout=30)
    need(access.stdout==b"" and access.stderr==b"")
    stage("postgres-container-launch")
    run=command(["docker","run","--detach","--cidfile",str(directory/"pg.cid"),"--name",PG_NAME,
        "--label","io.fang.atuin.a3="+label,"--network","bridge","--publish",HOST+":"+str(PG_PORT)+":5432",
        "--mount","type=bind,source="+str(certs)+",target=/certs,readonly",
        "--mount","type=bind,source="+str(creds)+",target=/credentials,readonly",
        "--mount","type=bind,source="+str(directory/"bootstrap-password")+",target=/pg-password,readonly",
        "-e","POSTGRES_USER="+ADMIN,"-e","POSTGRES_DB=postgres","-e","POSTGRES_PASSWORD_FILE=/pg-password",
        "-e","POSTGRES_HOST_AUTH_METHOD=scram-sha-256",
        "-e","POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=trust",IMAGE,
        "-c","ssl=on","-c","ssl_cert_file=/certs/server.crt","-c","ssl_key_file=/certs/server.key",
        "-c","hba_file=/certs/pg_hba.conf","-c","password_encryption=scram-sha-256",
        "-c","log_statement=none","-c","log_min_messages=panic","-c","log_error_verbosity=terse",
        "-c","log_min_error_statement=panic","-c","log_parameter_max_length=0",
        "-c","log_parameter_max_length_on_error=0"],timeout=60)
    stage("postgres-container-inspect")
    cid=regular(directory/"pg.cid",128).decode("ascii").strip()
    need(run.stdout.strip()==cid.encode() and image_identity(cid,label)==str(gateway))
    stage("postgres-final-readiness")
    READINESS={"socket":[0,0,0,0,0],"tcp":[0,0,0,0,0],"state":"unobserved"}
    for _ in range(90):
        ready=command(["docker","exec",cid,"pg_isready","-U",ADMIN,"-d","postgres"],timeout=5,ok=False)
        READINESS["socket"][ready.returncode if 0<=ready.returncode<=3 else 4]+=1
        if ready.returncode==0:
            # The initdb temporary socket can briefly answer. Verify the
            # actual final TLS-ready TCP listener before provisioning.
            tcp=command(["docker","exec",cid,"pg_isready","-h",HOST,"-U",ADMIN,"-d","postgres"],timeout=5,ok=False)
            READINESS["tcp"][tcp.returncode if 0<=tcp.returncode<=3 else 4]+=1
            if tcp.returncode==0:
                break
        time.sleep(1)
    else:
        # Diagnostic only, after refusal is certain. Keep fixed state
        # vocabulary and finite probe counters, never child output.
        try:
            state=command(["docker","inspect","--format","{{.State.Status}}",cid],timeout=5,ok=False)
            known={b"created\n":"created",b"running\n":"running",b"paused\n":"paused",
                   b"restarting\n":"restarting",b"removing\n":"removing",b"exited\n":"exited",b"dead\n":"dead"}
            READINESS["state"]=known.get(state.stdout,"unknown") if state.returncode==0 else "inspect-refused"
        except Exception:
            READINESS["state"]="inspect-unavailable"
        raise Refused("fixed readiness refused")
    READINESS=None
    return cid,str(gateway),passwords,sha(hba)


def admin(cid,sql,db="postgres"):
    # Local socket bootstrap only: this role is never a service connection.
    return command(["docker","exec","-i",cid,"psql","-X","-qAt","-w","-v","ON_ERROR_STOP=1",
        "-U",ADMIN,"-d",db],stdin=sql.encode(),timeout=30).stdout


def provision_command(args,stdin=None,timeout=30):
    global PROVISION_DIAGNOSTIC
    PROVISION_DIAGNOSTIC={}
    p=command(args,stdin=stdin,timeout=timeout,ok=False)
    # Error contents (which may contain SQL or credential bytes) remain
    # private. Retain only bounded process metadata and an anchored
    # PostgreSQL verbose SQLSTATE token, never error text.
    states=set(re.findall(rb"(?m)^(?:ERROR|FATAL|PANIC):  ([0-9A-Z]{5}): ",p.stderr))
    PROVISION_DIAGNOSTIC={
        "exit":p.returncode if -255<=p.returncode<=255 else "other",
        "stdout_bytes_capped4097":min(len(p.stdout),4097),
        "stderr_bytes_capped4097":min(len(p.stderr),4097),
        "sqlstate":next(iter(states)).decode("ascii") if len(states)==1 else
            ("none" if not states else "multiple")}
    need(p.returncode==0)
    return p.stdout


def provision_admin(cid,sql):
    # Same exact bootstrap local-socket invocation and SQL as admin().
    # Verbose error rendering exposes only the structured SQLSTATE to
    # the private fixed diagnostic parser above; no raw output is shown.
    return provision_command(["docker","exec","-i",cid,"psql","-X","-qAt","-w",
        "-v","ON_ERROR_STOP=1","-v","VERBOSITY=verbose","-U",ADMIN,"-d","postgres"],sql.encode())


def hba_field_kind(value):
    # No actual string, number, array members, role, address, path, or
    # error from a row is returned. A finite shape vocabulary only.
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int:
        return "int"
    if type(value) is str:
        return "empty-string" if not value else "string"
    if type(value) is list:
        return "empty-array" if not value else "array"
    return "other"


def provision(cid,gateway,passwords):
    global PROVISION_DIAGNOSTIC
    stage("postgres-provision-server-version")
    need(provision_admin(cid,"SHOW server_version_num;")==b"170006\n")
    stage("postgres-provision-password-encryption")
    need(provision_admin(cid,"SHOW password_encryption;")==b"scram-sha-256\n")
    stage("postgres-provision-client-version")
    version=provision_command(["docker","exec",cid,"psql","--version"],timeout=60)
    PROVISION_DIAGNOSTIC["expected_version_prefix"]=version.startswith(b"psql (PostgreSQL) 17.6")
    PROVISION_DIAGNOSTIC["expected_debian_prefix"]=version.startswith(b"psql (PostgreSQL) 17.6 (Debian 17.6-")
    need(re.fullmatch(rb"psql \(PostgreSQL\) 17\.6(?: \(Debian 17\.6-[0-9]+\.pgdg12[0-9]?\+[0-9]+\))?\n",
         version) is not None)
    for index,(role,pw) in enumerate(passwords.items(),1):
        stage("postgres-provision-role-input-"+str(index))
        PROVISION_DIAGNOSTIC={}
        need(role in ALL_ROLES and re.fullmatch(r"[0-9a-f]{64}",pw) is not None)
        stage("postgres-provision-role-create-"+str(index))
        need(provision_admin(cid,"CREATE ROLE "+role+" LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOREPLICATION NOBYPASSRLS PASSWORD '"+pw+"';")==b"")
    for index,(db,owner) in enumerate(((DB,OWNER),(REFERENCE_DB,REFERENCE_OWNER)),1):
        stage("postgres-provision-database-create-"+str(index))
        need(provision_admin(cid,"CREATE DATABASE "+db+" OWNER "+owner+";")==b"")
        stage("postgres-provision-database-revoke-"+str(index))
        need(provision_admin(cid,"REVOKE ALL ON DATABASE "+db+" FROM PUBLIC;")==b"")
    names=",".join("'"+role+"'" for role in ALL_ROLES)
    stage("postgres-provision-verifier-census")
    need(provision_admin(cid,"SELECT count(*)=10 AND bool_and(rolcanlogin AND NOT rolinherit AND NOT rolsuper "
        "AND NOT rolcreatedb AND NOT rolcreaterole AND NOT rolreplication AND NOT rolbypassrls "
        "AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_db_role_setting s WHERE s.setrole=a.oid) "
        "AND (a.rolpassword LIKE 'SCRAM-SHA-256$%') IS TRUE) FROM pg_catalog.pg_authid a "
        "WHERE rolname IN ("+names+");")==b"t\n")
    # Exact current HBA file, rule order and both distinct DB/role
    # rosters. Inspect privately; retain only the source digest/counts.
    stage("postgres-provision-hba-query")
    raw=provision_admin(cid,"SELECT pg_catalog.json_build_array(rule_number,line_number,type,database,user_name,"
        "address,netmask,auth_method,options,error,file_name='/certs/pg_hba.conf')::text "
        "FROM pg_catalog.pg_hba_file_rules ORDER BY line_number;")
    stage("postgres-provision-hba-json")
    rows=[decode(row) for row in raw.splitlines()]
    expected=[
        [1,1,"local",["all"],[ADMIN],None,None,"trust",None,None,True],
        [2,2,"local",["all"],["all"],None,None,"reject",None,None,True],
        [3,3,"hostssl",[DB],list(A3_ROLES),"127.0.0.1","255.255.255.255","scram-sha-256",None,None,True],
        [4,4,"hostssl",[DB],list(A3_ROLES),gateway,"255.255.255.255","scram-sha-256",None,None,True],
        [5,5,"hostssl",[REFERENCE_DB],[REFERENCE_OWNER],"127.0.0.1","255.255.255.255","scram-sha-256",None,None,True],
        [6,6,"hostssl",[REFERENCE_DB],[REFERENCE_OWNER],gateway,"255.255.255.255","scram-sha-256",None,None,True],
        [7,7,"host",["all"],["all"],"0.0.0.0","0.0.0.0","reject",None,None,True],
        [8,8,"host",["all"],["all"],"::","::","reject",None,None,True],
    ]
    stage("postgres-provision-hba-exact")
    PROVISION_DIAGNOSTIC["hba_rows_capped9"]=min(len(rows),9)
    mismatches=[]
    for index,(observed,want) in enumerate(zip(rows,expected),1):
        if type(observed) is not list or len(observed)!=len(want):
            mismatches.append([index,0,hba_field_kind(observed)])
        else:
            for field,(actual,required) in enumerate(zip(observed,want),1):
                if actual!=required:
                    mismatches.append([index,field,hba_field_kind(actual)])
    # At most eight rows × eleven fields; does not decide admission.
    PROVISION_DIAGNOSTIC["hba_mismatch_row_field_kind"]=mismatches
    need(rows==expected)
    stage("postgres-provision-socket-directory")
    need(provision_admin(cid,"SHOW unix_socket_directories;")==b"/var/run/postgresql\n")
    PROVISION_DIAGNOSTIC=None

def hba_denials(cid):
    # Every disallowed existing role uses its actual correct synthetic
    # password file. Exact explicit HBA rejection is required, not a bad
    # password, missing database/role, TLS error, or connection timeout.
    trials=[]
    for db in (DB,REFERENCE_DB,"postgres"):
        for transport in ("tls","tcp-plaintext"):
            trials.append((ADMIN,db,transport))
    for role in ALL_ROLES:
        own=REFERENCE_DB if role==REFERENCE_OWNER else DB
        other=DB if own==REFERENCE_DB else REFERENCE_DB
        trials.extend(((role,other,"tls"),(role,"postgres","tls"),
                       (role,own,"tcp-plaintext"),(role,own,"socket")))
    need(len(trials)==46 and len(set(trials))==46)
    for role,db,transport in trials:
        need(role in ALL_ROLES+(ADMIN,) and db in (DB,REFERENCE_DB,"postgres"))
        socket_mode=transport=="socket"
        connection=(f"host=/var/run/postgresql port=5432 dbname={db} user={role} sslmode=disable gssencmode=disable"
                    if socket_mode else
                    f"host=localhost hostaddr=127.0.0.1 port=5432 dbname={db} user={role} "
                    +("sslmode=verify-full sslrootcert=/certs/ca.pem" if transport=="tls" else "sslmode=disable")
                    +" gssencmode=disable")
        result=command(["docker","exec","-i","-u","0:0","-e","PGPASSFILE=/credentials/"+role+".pgpass",
            "-e","PGCONNECT_TIMEOUT=5","-e","LANG=C","-e","LC_ALL=C",cid,"psql","-X","-qAt","-w",
            "-v","ON_ERROR_STOP=1","-d",connection,"-c","SELECT 1;"],timeout=10,ok=False)
        host="[local]" if socket_mode else HOST
        encrypted="SSL encryption" if transport=="tls" else "no encryption"
        # PostgreSQL17.6 auth.c explicit uaReject wording and libpq
        # fe-connect.c transport identity; no generic failure matching.
        reason=f'FATAL:  pg_hba.conf rejects connection for host "{host}", user "{role}", database "{db}", {encrypted}\n'
        prefix=('psql: error: connection to server on socket "/var/run/postgresql/.s.PGSQL.5432" failed: '
                if socket_mode else 'psql: error: connection to server at "127.0.0.1", port 5432 failed: ')
        need(result.returncode==2 and result.stdout==b"" and result.stderr==(prefix+reason).encode())
    return {"bootstrap_tcp_rejections":6,"cross_database_and_default_database_rejections":20,
            "non_tls_role_rejections":10,"nonbootstrap_socket_rejections":10,"total_explicit_hba_rejections":46}



def listener_rows(port):
    return command(["ss","-H","-ltnp",f"sport = :{port}"],timeout=5).stdout.decode("utf-8").splitlines()


def listener_owned(proc,port,allow_absent=False):
    need(proc.poll() is None)
    rows=listener_rows(port)
    if not rows and allow_absent:
        return False
    need(len(rows)==1 and rows[0].split()[0]=="LISTEN" and rows[0].split()[3]==f"{HOST}:{port}" and
         re.search(r"\bpid="+str(proc.pid)+r",",rows[0]) is not None)
    return True


def seed_stock(binary,directory,cid,gateway,role,db):
    # The unchanged official stock server, not a local imitation of SQLx,
    # independently seeds each empty DB and is stopped before A3.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind((HOST,0))
        port=listener.getsockname()[1]
    need(not listener_rows(port))
    config=directory/(role+"-config")
    home=directory/(role+"-home")
    config.mkdir(mode=0o700)
    home.mkdir(mode=0o700)
    uri=f"postgres://{role}@localhost:{PG_PORT}/{db}?"+urlencode(
        {"sslmode":"verify-full","sslrootcert":str(directory/"certs/ca.pem")})
    data=(f'host = "{HOST}"\nport = {port}\npath = ""\nopen_registration = false\n'
          f'db_uri = {json.dumps(uri)}\ndb_password_file = {json.dumps(str(directory/"credentials"/(role+".password")))}\n'
          '[metrics]\nenable = false\n').encode()
    write_new(config/"server.toml",data)
    env={"PATH":"/usr/bin:/bin","HOME":str(home),"ATUIN_HOME":str(home),"ATUIN_CONFIG_DIR":str(config),
         "XDG_CONFIG_HOME":str(config),"XDG_DATA_HOME":str(home),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
         "RUST_LOG":"off","TOKIO_WORKER_THREADS":"2","TZ":"UTC"}
    with (directory/(role+"-stock.log")).open("xb") as log:
        proc=subprocess.Popen([str(binary),"start","--host",HOST,"--port",str(port)],
                              cwd=directory,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            until=time.monotonic()+60
            while time.monotonic()<until:
                if not listener_owned(proc,port,allow_absent=True):
                    time.sleep(.1)
                    continue
                try:
                    with contextlib.closing(http.client.HTTPConnection(HOST,port,timeout=1)) as c:
                        c.request("GET","/healthz");reply=c.getresponse();reply.read(4096)
                    if reply.status==200:
                        break
                except (OSError,http.client.HTTPException):
                    pass
                time.sleep(.1)
            else:
                raise Refused("fixed stock readiness refused")
            need(admin(cid,"SELECT count(*)>0 AND bool_and(s.ssl AND s.version IN ('TLSv1.2','TLSv1.3') "
                "AND a.client_addr='"+gateway+"'::inet) FROM pg_catalog.pg_stat_activity a "
                "JOIN pg_catalog.pg_stat_ssl s USING(pid) WHERE a.usename='"+role+"' AND a.datname='"+db+
                "' AND a.backend_type='client backend';")==b"t\n")
        finally:
            need(proc.poll() is None)
            proc.terminate()
            try:
                rc=proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait(timeout=5)
                raise Refused("fixed stock stop refused") from None
            need(rc==0)
    need(not listener_rows(port))
    for _ in range(20):
        if admin(cid,"SELECT count(*) FROM pg_catalog.pg_stat_activity WHERE usename='"+role+"' AND datname='"+db+"';")==b"0\n":
            break
        time.sleep(.1)
    else:
        raise Refused("fixed residual stock connection")


def stderr_frame(raw,marker,expect,sqlstate_only):
    # Return None only for a not-yet-complete stream. An exact terminal
    # marker cannot satisfy the real server-error condition.
    need(re.fullmatch(rb"FANG_A3_ERR_[0-9a-f]{32}",marker) is not None and
         re.fullmatch(r"[0-9A-Z]{5}",expect) is not None and len(raw)<=LIMIT)
    terminal=marker+b"\n"
    found=re.findall(rb"(?m)^FANG_A3_ERR_[0-9a-f]{32}\n",raw)
    need(not found or found==[terminal])
    if not found:
        return None
    need(raw.endswith(terminal))
    prefix=raw[:-len(terminal)]
    need(re.search(rb"(?m)^FANG_A3_ERR_",prefix) is None)
    if expect=="00000":
        need(prefix==b"")
    elif sqlstate_only:
        need(prefix==b"ERROR:  "+expect.encode()+b"\n")
    else:
        # Ordinary TERSE diagnostics stay private and separate from the
        # framing marker. Require a real ERROR record and complete LF;
        # the caller still checks exact named constraints where required.
        need(re.fullmatch(
            rb"(?:psql:<stdin>:[1-9][0-9]{0,8}: )?ERROR:  [^\n]+\n",prefix) is not None)
    return prefix


def frame_pair_ready(stdout_result,stderr_result):
    return stdout_result is not None and stderr_result is not None


def stderr_frame_controls():
    # Hosted finite parser controls, no subprocess/SQL input, no raw
    # diagnostics. A missing side is never a completed frame.
    marker=b"FANG_A3_ERR_"+b"a"*32
    other=b"FANG_A3_ERR_"+b"b"*32
    terminal=marker+b"\n"
    error=b"ERROR:  P0001\n"
    terse=b'ERROR:  fixture violates constraint "a3_example"\n'
    need(stderr_frame(terminal,marker,"00000",True)==b"")
    need(stderr_frame(error+terminal,marker,"P0001",True)==error)
    need(stderr_frame(terse+terminal,marker,"23514",False)==terse)
    need(stderr_frame(error,marker,"P0001",True) is None)
    need(stderr_frame(error+terminal[:-1],marker,"P0001",True) is None)
    need(not frame_pair_ready(([],0),None) and not frame_pair_ready(None,error) and
         not frame_pair_ready(None,None) and frame_pair_ready(([],0),error) and
         frame_pair_ready(([],0),b""))
    rejects=((terminal,other,"00000",True),(terminal+terminal,marker,"00000",True),
             (terminal+b"extra\n",marker,"00000",True),(error+terminal,marker,"00000",True),
             (terminal,marker,"P0001",True),(b"ERROR:  P0002\n"+terminal,marker,"P0001",True),
             (error+error+terminal,marker,"P0001",True),(other+b"\n"+error+terminal,marker,"P0001",True),
             (b"WARNING:  P0001\n"+terminal,marker,"P0001",True),
             (b"WARNING:  fixture\n"+terminal,marker,"23514",False),
             (terse+terminal+b"extra\n",marker,"23514",False),
             (terse+terse+terminal,marker,"23514",False),
             (b"FANG_A3_ERR_malformed\n"+terse+terminal,marker,"23514",False),
             (b"ERROR:  P0001\n"+marker+b"\n"+other+b"\n",marker,"P0001",True))
    for raw,nonce,state,only in rejects:
        try:
            stderr_frame(raw,nonce,state,only)
        except Refused:
            pass
        else:
            raise Refused("fixed dual-frame corruption accepted")


class Psql:
    """One exact TLS psql connection; ordered per-stream sentinels and real SQLSTATE."""
    def __init__(self,cid,role,db,directory,*,fresh_diagnostic=False):
        self.fresh_diagnostic=fresh_diagnostic
        need(role in ALL_ROLES and db==(REFERENCE_DB if role==REFERENCE_OWNER else DB))
        self.logpath=directory/(role+"-"+secrets.token_hex(8)+".psql-private")
        self.err=self.logpath.open("xb")
        self.proc=subprocess.Popen(["docker","exec","-i","-u","0:0","-e","PGPASSFILE=/credentials/"+role+".pgpass",
            "-e","PGCONNECT_TIMEOUT=5","-e","LANG=C","-e","LC_ALL=C",cid,"psql","-X","-A","-t","-F","\t","-w",
            "-v","ON_ERROR_STOP=1","-v","VERBOSITY="+("sqlstate" if fresh_diagnostic else "terse"),"-v","SHOW_CONTEXT=never",
            "-d",f"host=localhost hostaddr=127.0.0.1 port=5432 dbname={db} user={role} sslmode=verify-full sslrootcert=/certs/ca.pem gssencmode=disable"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=COMMAND_ENV)
        self.pending=b""
        self.stderr_end=0
        self.last_stderr=b""
        self.role=role
        self.db=db

    def __enter__(self):
        return self

    def stop_after_failure(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill();self.proc.wait(timeout=5)

    def __exit__(self,kind,value,trace):
        try:
            if kind is None:
                try:
                    need(self.proc.poll() is None and not self.pending)
                    self.proc.stdin.write(b"\\q\n");self.proc.stdin.flush();self.proc.stdin.close()
                    until=time.monotonic()+10
                    streams=[self.proc.stdout,self.proc.stderr]
                    while streams:
                        ready,_,_=select.select(streams,[],[],max(0,until-time.monotonic()))
                        need(bool(ready))
                        for stream in ready:
                            need(os.read(stream.fileno(),1)==b"")
                            streams.remove(stream)
                    need(self.proc.wait(timeout=max(0,until-time.monotonic()))==0 and
                         self.logpath.stat().st_size==self.stderr_end)
                except Exception:
                    self.stop_after_failure()
                    raise
            else:
                self.stop_after_failure()
        finally:
            self.proc.stdout.close()
            self.proc.stderr.close()
            self.err.close()

    def fresh_observe(self,phase,**fields):
        if self.fresh_diagnostic:
            FRESH_DIAGNOSTIC.update(probe=phase,**fields)

    def fresh_failure(self,offset):
        # Fresh controls require no named-error text. PG17.6 sqlstate
        # verbosity renders a server error as severity + five ASCII
        # SQLSTATE characters; any other bytes stay private.
        try:
            rc=self.proc.poll()
            with self.logpath.open("rb") as log:
                log.seek(offset)
                raw=log.read(8193)
            states=set(re.findall(rb"(?m)^(?:psql:<stdin>:[1-9][0-9]{0,8}: )?(?:ERROR|FATAL|PANIC):  ([0-9A-Z]{5})$",raw))
            FRESH_DIAGNOSTIC.update(process_exit=(rc if rc is not None and -255<=rc<=255 else
                ("running" if rc is None else "other")),stderr_failure_delta_capped8193=len(raw),
                stderr_sqlstate=next(iter(states)).decode("ascii") if len(states)==1 else
                    ("none" if not states else "multiple"))
        except Exception:
            FRESH_DIAGNOSTIC["stderr_probe"]="unavailable"

    def frame(self,sql,expect="00000",timeout=30):
        global FRESH_DIAGNOSTIC
        if not self.fresh_diagnostic:
            return self._frame(sql,expect,timeout)
        # Expected SQLSTATE is a fixed fixture choice, not a row value.
        FRESH_DIAGNOSTIC={"probe":"frame-start","expected_sqlstate":expect}
        offset=self.logpath.stat().st_size
        try:
            return self._frame(sql,expect,timeout)
        except Exception:
            self.fresh_failure(offset)
            raise

    def _frame(self,sql,expect="00000",timeout=30):
        need(self.proc.poll() is None and "\0" not in sql and len(sql.encode())<=256*1024)
        nonce=secrets.token_hex(16).encode()
        marker=b"FANG_A3_"+nonce
        error_marker=b"FANG_A3_ERR_"+nonce
        before=self.logpath.stat().st_size
        streams=[self.proc.stdout,self.proc.stderr]
        need(before==self.stderr_end and not self.pending and not select.select(streams,[],[],0)[0])
        # psql performs the backslash commands after executing the SQL.
        # \\warn writes a literal to stderr, \\echo to stdout, without
        # changing the last query's result variables. Transport may
        # deliver these streams in either order. Admit neither alone.
        payload=sql.encode()+b"\n\\warn "+error_marker+b"\n\\echo "+marker+b" :SQLSTATE :ROW_COUNT :ERROR\n"
        self.last_stderr=b""
        self.fresh_observe("frame-send")
        need(self.proc.stdin.write(payload)==len(payload))
        self.proc.stdin.flush()
        self.fresh_observe("frame-wait")
        until=time.monotonic()+timeout
        lines=[]
        stdout_result=None
        stderr_result=None
        stderr_pending=b""
        total=0
        while time.monotonic()<until:
            while b"\n" in self.pending:
                line,_,self.pending=self.pending.partition(b"\n")
                if line.startswith(marker+b" "):
                    parts=line.split(b" ")
                    if self.fresh_diagnostic:
                        observed_state=(parts[1].decode("ascii") if len(parts)>1 and
                            re.fullmatch(rb"[0-9A-Z]{5}",parts[1]) is not None else "invalid")
                        observed_count=(min(int(parts[2]),10001) if len(parts)>2 and
                            re.fullmatch(rb"(0|[1-9][0-9]{0,8})",parts[2]) is not None else "invalid")
                        observed_flag=("true" if len(parts)>3 and parts[3]==b"true" else
                            "false" if len(parts)>3 and parts[3]==b"false" else "invalid")
                        self.fresh_observe("frame-marker",marker_fields_capped5=min(len(parts),5),
                            actual_sqlstate=observed_state,row_count_capped10001=observed_count,
                            error_flag=observed_flag,stdout_rows_capped10001=min(len(lines),10001))
                    need(stdout_result is None and len(parts)==4 and parts[0]==marker and parts[1]==expect.encode() and
                         re.fullmatch(rb"(0|[1-9][0-9]{0,8})",parts[2]) is not None and
                         parts[3]==(b"false" if expect=="00000" else b"true"))
                    self.fresh_observe("frame-tail",pending_bytes_capped4097=min(len(self.pending),4097))
                    need(not self.pending)
                    stdout_result=(lines,int(parts[2]))
                    break
                self.fresh_observe("frame-row",stdout_rows_capped10001=min(len(lines),10001))
                need(stdout_result is None and not line.startswith(b"FANG_A3_") and len(lines)<10000)
                lines.append(line)
            if stderr_result is None:
                self.fresh_observe("frame-stderr",stderr_buffer_bytes_capped8193=min(len(stderr_pending),8193))
                stderr_result=stderr_frame(stderr_pending,error_marker,expect,self.fresh_diagnostic)
            if frame_pair_ready(stdout_result,stderr_result):
                need(not self.pending and self.logpath.stat().st_size==before+len(stderr_pending) and
                     not select.select(streams,[],[],0)[0])
                self.stderr_end=before+len(stderr_pending)
                self.last_stderr=stderr_result
                return stdout_result
            ready,_,_=select.select(streams,[],[],max(0,until-time.monotonic()))
            if not ready:
                break
            # Read available stderr first so a simultaneous EOF on
            # stdout cannot hide its already-readable private diagnostic.
            for stream in sorted(ready,key=lambda v:v is self.proc.stdout):
                block=os.read(stream.fileno(),65536)
                self.fresh_observe("frame-read",last_block_bytes_capped4097=min(len(block),4097))
                need(bool(block))
                if stream is self.proc.stdout:
                    need(stdout_result is None)
                    total+=len(block)
                    need(total<=4*LIMIT)
                    self.pending+=block
                else:
                    need(stderr_result is None and before+len(stderr_pending)+len(block)<=LIMIT)
                    need(self.err.write(block)==len(block))
                    self.err.flush()
                    stderr_pending+=block
        self.fresh_observe("frame-timeout",stdout_marker_seen=stdout_result is not None,
            stderr_marker_seen=stderr_result is not None)
        raise Refused("fixed dual SQL framing timeout")
    def tags(self,sql,tags):
        rows,_=self.frame(sql)
        if self.fresh_diagnostic:
            self.fresh_observe("tags-exact",expected_tags=len(tags),actual_rows_capped10001=min(len(rows),10001),
                differing_positions=[i for i,(a,b) in enumerate(zip(rows,tags)) if a!=b.encode()][:32])
        need(rows==[x.encode() for x in tags])

    def query(self,sql,count=None):
        rows,n=self.frame(sql)
        self.fresh_observe("query-count",expected_count=count,marker_count_capped10001=min(n,10001),
            actual_rows_capped10001=min(len(rows),10001))
        need(n==len(rows) and (count is None or n==count))
        return rows

    def begin(self,*,shared=False,maintenance=True):
        self.tags("BEGIN;",["BEGIN"])
        self.tags("SET LOCAL search_path TO pg_catalog; SET LOCAL row_security TO off;"
                  " SET LOCAL lock_timeout TO '5s'; SET LOCAL statement_timeout TO '20s';",["SET"]*4)
        if maintenance:
            func="pg_try_advisory_xact_lock_shared" if shared else "pg_try_advisory_xact_lock"
            need(self.query(f"SELECT pg_catalog.{func}({MAINTENANCE}::pg_catalog.int8);",1)==[b"t"])
        row=self.query("SELECT pg_backend_pid(),pg_current_xact_id()::text,current_user,current_database(),"
                       "inet_client_addr()='127.0.0.1'::inet,"
                       "EXISTS(SELECT 1 FROM pg_catalog.pg_stat_ssl WHERE pid=pg_backend_pid() "
                       "AND ssl AND version IN ('TLSv1.2','TLSv1.3'));",1)[0].split(b"\t")
        if self.fresh_diagnostic:
            self.fresh_observe("identity-shape",fields_capped7=min(len(row),7),
                expected_peer_role_db_tls=(len(row)==6 and row[2:]==[self.role.encode(),self.db.encode(),b"t",b"t"]))
        need(len(row)==6 and re.fullmatch(rb"[1-9][0-9]*",row[0]) is not None and
             re.fullmatch(rb"[1-9][0-9]*",row[1]) is not None and row[2:]==
             [self.role.encode(),self.db.encode(),b"t",b"t"])
        return tuple(row[:2])

    def identity(self,identity):
        rows=self.query("SELECT pg_backend_pid(),pg_current_xact_id()::text;",1)
        need(tuple(rows[0].split(b"\t"))==identity)

    def negative(self,sql,state,constraint=None):
        self.tags("SAVEPOINT a3_negative;",["SAVEPOINT"])
        rows,n=self.frame("\\set ON_ERROR_STOP off\n"+sql,expect=state)
        self.fresh_observe("negative-empty",actual_rows_capped10001=min(len(rows),10001),marker_count_capped10001=min(n,10001))
        need(rows==[] and n==0)
        if constraint is not None:
            need(re.fullmatch(r"[a-z0-9_]{1,63}",constraint) is not None)
            # Exact actual current-frame stderr, without its structural
            # terminal marker; retain the named constraint requirement.
            raw=self.last_stderr
            need(len(raw)<=LIMIT and raw.count(("constraint \""+constraint+"\"").encode())==1)
        self.tags("\\set ON_ERROR_STOP on\nROLLBACK TO SAVEPOINT a3_negative; RELEASE SAVEPOINT a3_negative;",
                  ["ROLLBACK","RELEASE"])


def actual_ledger_rows(conn):
    return conn.query("SELECT version,success,pg_catalog.encode(checksum,'hex'),description "
                      "FROM public._sqlx_migrations ORDER BY version;",22)


def expected_ledger_rows(ledger,changed_version=None):
    return [str(row["version"]).encode()+b"\tt\t"+
            (b"0"*96 if row["version"]==changed_version else row["sha384"].encode())+
            b"\t"+row["description"].encode() for row in ledger["migrations"]]


def ledger_rows(conn,ledger):
    rows=actual_ledger_rows(conn)
    need(rows==expected_ledger_rows(ledger))
    return sha(b"\n".join(rows)+b"\n")


def stock_face(conn,files):
    rows=conn.query(files["stock-face.sql"])
    result={}
    for row in rows:
        pieces=row.split(b"\t")
        need(len(pieces)==3 and pieces[0] in
             (b"relation",b"column",b"constraint",b"index",b"sequence",b"sequence-owner",b"trigger",b"type"))
        key=tuple(pieces[:2])
        need(key not in result)
        result[key]=decode(pieces[2])
    need(len(result)>60 and sum(k[0]==b"relation" for k in result)==26)
    return result,sha(b"\n".join(rows)+b"\n")


def compare_post_stock(pre,post):
    need(set(pre)<=set(post) and all(post[key]==value for key,value in pre.items()))
    added=set(post)-set(pre)
    need(len(added)==2)
    functions=set()
    for key in added:
        value=post[key]
        need(key[0]==b"trigger" and re.fullmatch(rb"users:RI_ConstraintTrigger_a_[1-9][0-9]*",key[1]) is not None and
             value["function_schema"]=="pg_catalog" and value["function"] in ("RI_FKey_restrict_del","RI_FKey_restrict_upd") and
             value["type"]==(9 if value["function"].endswith("_del") else 17) and value["internal"] is True and
             value["enabled"]=="O" and value["deferrable"] is False and value["deferred"] is False and
             value["nargs"]==0 and value["columns"]=="" and value["has_qualifier"] is False and
             value["constraint"]=="user_binding_stock" and value["constraint_relation"]=="fang_atuin_protected_auth_v2.user_binding")
        functions.add(value["function"])
    need(functions=={"RI_FKey_restrict_del","RI_FKey_restrict_upd"})


def catalogue(conn,files,expected=None,*,role_drift=False):
    rows=conn.query(files["catalogue.sql"],1)
    fields=rows[0].split(b"\t")
    if role_drift:
        # Fixed field positions only, never actual row bytes.
        ROLE_DRIFT_DIAGNOSTIC.update(fields_capped11=min(len(fields),11),
            expected_false=[] if expected is None else list(expected),
            observed_false=[i for i,v in enumerate(fields[:11]) if v==b"f"],
            invalid_positions=[i for i,v in enumerate(fields[:11]) if v not in (b"t",b"f")])
    need(len(fields)==10 and all(value in (b"t",b"f") for value in fields))
    if expected is not None:
        need([i for i,v in enumerate(fields) if v==b"f"]==expected)
    else:
        need(fields==[b"t"]*10)


def marker(conn,files,source_digest):
    rows=conn.query(files["marker-read.sql"],1)
    need(rows==[b"\t".join((b"1",b"2",b"\\x"+source_digest.encode(),b"\\x"+STOCK_LEDGER.encode(),
                          b"1",b"3",b"71",b"13",b"32",b"8",b"600",b"2",b"7",b"11"))])


def empty(conn,files):
    need(conn.query(files["verify-empty.sql"],1)==[b"\t".join([b"t"]*6)])


def fresh_step(value):
    global FRESH_DIAGNOSTIC
    stage("actual-fresh-"+value)
    FRESH_DIAGNOSTIC={}


def fresh_guard_controls(cid,directory,files,ledger):
    fresh_step("source-shape")
    fresh=files["fresh-guard.sql"]
    blocks=re.findall(r"(?ms)^DO \$guard\$\n.*?^\$guard\$;\n",fresh)
    schema_guard=re.findall(r"(?ms)^DO \$fixture_guard\$\n.*?^\$fixture_guard\$;\n",files["schema.sql"])
    need(len(blocks)==2 and len(schema_guard)==1)
    first,second=blocks
    tested=[]
    fresh_step("wrong-db-begin")
    with Psql(cid,REFERENCE_OWNER,REFERENCE_DB,directory,fresh_diagnostic=True) as ref:
        ident=ref.begin(maintenance=False)
        fresh_step("wrong-db-refusal")
        ref.negative(first,"P0001")
        fresh_step("wrong-db-restore")
        ref.identity(ident)
        ref.tags("ROLLBACK;",["ROLLBACK"])
        tested.append("wrong-database-and-owner")
    fresh_step("missing-lock-begin")
    with Psql(cid,OWNER,DB,directory,fresh_diagnostic=True) as owner:
        ident=owner.begin(maintenance=False)
        fresh_step("missing-lock-refusal")
        owner.negative(schema_guard[0],"P0001")
        fresh_step("missing-lock-restore")
        owner.identity(ident)
        owner.tags("ROLLBACK;",["ROLLBACK"])
        tested.append("missing-maintenance-and-stock-lock")
    fresh_step("holder-begin")
    with Psql(cid,OWNER,DB,directory,fresh_diagnostic=True) as holder:
        held=holder.begin()
        fresh_step("holder-refusal")
        holder.negative(first,"P0001")
        tested.append("preexisting-advisory-lock")
        # A distinct actual owned backend cannot claim maintenance while
        # the holder is still alive with its exact transaction lock.
        fresh_step("contender-begin")
        with Psql(cid,OWNER,DB,directory,fresh_diagnostic=True) as contender:
            other=contender.begin(maintenance=False)
            fresh_step("contender-distinct-owner-lock")
            need(other[0]!=held[0])
            need(contender.query("SELECT count(*)=1 FROM pg_catalog.pg_locks WHERE "
                "pid="+held[0].decode("ascii")+"::pg_catalog.int4 AND locktype='advisory' AND "
                "database=(SELECT oid FROM pg_catalog.pg_database WHERE datname=current_database()) AND "
                "classid=1178684999::pg_catalog.oid AND objid=1397965105::pg_catalog.oid AND objsubid=1 "
                "AND mode='ExclusiveLock' AND granted;",1)==[b"t"])
            fresh_step("contender-refusal")
            contender.negative(first,"P0001")
            fresh_step("contender-restore")
            contender.identity(other)
            contender.tags("ROLLBACK;",["ROLLBACK"])
            tested.append("actual-maintenance-contention")
        fresh_step("holder-restore")
        holder.identity(held)
        holder.tags("ROLLBACK;",["ROLLBACK"])
    fresh_step("positive-begin")
    with Psql(cid,OWNER,DB,directory,fresh_diagnostic=True) as owner:
        ident=owner.begin(maintenance=False)
        fresh_step("positive-guard")
        owner.tags(fresh,["SET"]*4+["DO","LOCK TABLE","DO"])
        fresh_step("positive-ledger")
        clean_ledger=ledger_rows(owner,ledger)
        fresh_step("nonempty-stock-plant")
        owner.tags("SAVEPOINT a3_fresh_drift;",["SAVEPOINT"])
        owner.tags("INSERT INTO public.users(id,username,email,password) VALUES"
                   "(109,'a3-ci-unused-guard','a3-ci-unused-guard@example.invalid','synthetic-unused-guard');",["INSERT 0 1"])
        fresh_step("nonempty-stock-refusal")
        owner.negative(second,"P0001")
        fresh_step("nonempty-stock-restore")
        owner.tags("ROLLBACK TO SAVEPOINT a3_fresh_drift; RELEASE SAVEPOINT a3_fresh_drift;",["ROLLBACK","RELEASE"])
        tested.append("nonempty-original-stock")
        version=ledger["migrations"][0]["version"]
        need(type(version) is int and version>0)
        owner.tags("SAVEPOINT a3_ledger_drift;",["SAVEPOINT"])
        fresh_step("ledger-count-plant")
        owner.tags(f"DELETE FROM public._sqlx_migrations WHERE version={version};",["DELETE 1"])
        fresh_step("ledger-count-refusal")
        owner.negative(second,"P0001")
        fresh_step("ledger-count-restore")
        owner.tags("ROLLBACK TO SAVEPOINT a3_ledger_drift; RELEASE SAVEPOINT a3_ledger_drift;",["ROLLBACK","RELEASE"])
        tested.append("wrong-ledger-count")
        fresh_step("ledger-digest-plant")
        owner.tags("SAVEPOINT a3_ledger_drift;",["SAVEPOINT"])
        owner.tags(f"UPDATE public._sqlx_migrations SET checksum=pg_catalog.decode(pg_catalog.repeat('00',48),'hex') WHERE version={version};",
                   ["UPDATE 1"])
        # Exact target control: all22 ordered actual rows and success
        # flags/descriptions remain identical except the selected exact
        # version's SHA-384 bytes. A transport/framing/count failure
        # cannot satisfy the expected digest-mismatch witness.
        fresh_step("ledger-digest-exact")
        observed_drift=actual_ledger_rows(owner)
        expected_drift=expected_ledger_rows(ledger,changed_version=version)
        need(observed_drift==expected_drift and observed_drift!=expected_ledger_rows(ledger) and
             sha(b"\n".join(observed_drift)+b"\n")!=clean_ledger)
        fresh_step("ledger-digest-restore")
        owner.tags("ROLLBACK TO SAVEPOINT a3_ledger_drift; RELEASE SAVEPOINT a3_ledger_drift;",["ROLLBACK","RELEASE"])
        need(ledger_rows(owner,ledger)==clean_ledger)
        tested.append("same-count-wrong-ledger-digest")
        owner.identity(ident)
        owner.tags("ROLLBACK;",["ROLLBACK"])
    return tested


def apply_empty(cid,directory,files,ledger,source_digest):
    with Psql(cid,REFERENCE_OWNER,REFERENCE_DB,directory) as ref:
        identity=ref.begin(maintenance=False)
        expected_ledger=ledger_rows(ref,ledger)
        expected_face,pre_hash=stock_face(ref,files)
        need(ref.query("SELECT NOT EXISTS(SELECT 1 FROM public.users) AND NOT EXISTS(SELECT 1 FROM public.sessions)"
                       " AND NOT EXISTS(SELECT 1 FROM public.history) AND NOT EXISTS(SELECT 1 FROM public.store)"
                       " AND NOT EXISTS(SELECT 1 FROM public.records);",1)==[b"t"])
        ref.identity(identity)
        ref.tags("ROLLBACK;",["ROLLBACK"])
    with Psql(cid,OWNER,DB,directory) as owner:
        # fresh-guard acquires the actual exclusive maintenance/table locks.
        identity=owner.begin(maintenance=False)
        owner.tags(files["fresh-guard.sql"],["SET"]*4+["DO","LOCK TABLE","DO"])
        owner.identity(identity)
        need(ledger_rows(owner,ledger)==expected_ledger)
        actual_face,actual_hash=stock_face(owner,files)
        need(actual_face==expected_face and actual_hash==pre_hash)
        owner.tags(files["schema.sql"],["DO","CREATE SCHEMA","CREATE SCHEMA","REVOKE",
            "CREATE TABLE","CREATE TABLE","CREATE TABLE","CREATE INDEX","CREATE TABLE","CREATE TABLE","REVOKE"])
        grant_tags=["DO"]+[line.split(" ",1)[0] for line in files["grants.sql"].splitlines()
                           if line.startswith(("REVOKE ","GRANT "))]
        owner.tags(files["grants.sql"],grant_tags)
        owner.tags("\\set a3_source_sha256 "+source_digest+"\n"+files["empty-markers.sql"],
                   ["DO","INSERT 0 1","INSERT 0 1"])
        catalogue(owner,files)
        marker(owner,files,source_digest)
        empty(owner,files)
        need(ledger_rows(owner,ledger)==expected_ledger)
        actual_post,post_hash=stock_face(owner,files)
        compare_post_stock(expected_face,actual_post)
        owner.identity(identity)
        owner.tags("COMMIT;",["COMMIT"])
    return expected_ledger,pre_hash,post_hash


def role_projection_controls(owner,files):
    # Read-only query mutation; preserve real 20 total/distinct OIDs while
    # substituting only the exact logical role of one existing FK.
    query=files["catalogue.sql"]
    anchor="matched_trigger AS ("
    following="db_acl AS ("
    need(query.count(anchor)==1 and query.count(following)==1)
    raw=query.replace(anchor,"actual_matched_trigger AS (",1)
    selected=("SELECT constraint_oid FROM actual_matched_trigger WHERE function_name='RI_FKey_restrict_upd' "
              "ORDER BY constraint_oid LIMIT 1")
    keep="constraint_oid=("+selected+") AND function_name='RI_FKey_restrict_upd'"
    src=("SELECT trigger_oid,constraint_oid,function_name,trigger_type,referencing_side FROM actual_matched_trigger ")
    cases=(
        ("missing",src+"WHERE NOT ("+keep+")"),
        ("duplicate",src+"UNION ALL "+src+"WHERE "+keep),
        ("same-count-role-substitution",src+"WHERE NOT ("+keep+") UNION ALL "
         "SELECT trigger_oid,constraint_oid,'RI_FKey_check_ins',5,true FROM actual_matched_trigger WHERE "+keep),
    )
    accepted=[]
    for name,replacement in cases:
        patched=raw.replace(following,"matched_trigger AS ("+replacement+"),\n"+following,1)
        need(patched!=query)
        rows=owner.query(patched,1)
        expected=[b"t"]*10
        expected[6]=b"f"
        need(rows==[b"\t".join(expected)])
        catalogue(owner,files)
        accepted.append(name)
    # Each perturbation exposes a different actual predicate, with the
    # source-selected FK/constraint/role's exact OID, not a fake trigger.
    selected_trigger=("SELECT trigger_oid FROM matched_trigger WHERE function_name='RI_FKey_restrict_upd' "
        "ORDER BY constraint_oid LIMIT 1")
    rows=owner.query(query[:query.index("triggers_ok AS (")].rstrip().removesuffix(",")+
                      "\n"+selected_trigger+";",1)
    need(re.fullmatch(rb"[1-9][0-9]{0,9}",rows[0]) is not None)
    selected_oid=rows[0].decode("ascii")+"::pg_catalog.oid"
    for name,anchor,changed in (
        ("wrong-supporting-index","tr.tgconstrindid=f.conindid",
         "(CASE WHEN tr.oid="+selected_oid+" THEN 0::pg_catalog.oid ELSE tr.tgconstrindid END)=f.conindid"),
        ("nonempty-trigger-arguments","pg_catalog.octet_length(tr.tgargs)=0",
         "pg_catalog.octet_length(CASE WHEN tr.oid="+selected_oid+" THEN pg_catalog.decode('01','hex') ELSE tr.tgargs END)=0"),
        ("old-transition-name","tr.tgoldtable IS NULL",
         "(CASE WHEN tr.oid="+selected_oid+" THEN 'bad_a3'::pg_catalog.name ELSE tr.tgoldtable END) IS NULL"),
        ("new-transition-name","tr.tgnewtable IS NULL",
         "(CASE WHEN tr.oid="+selected_oid+" THEN 'bad_a3'::pg_catalog.name ELSE tr.tgnewtable END) IS NULL"),
    ):
        need(query.count(anchor)==1)
        rows=owner.query(query.replace(anchor,changed,1),1)
        expected=[b"t"]*10
        expected[6]=b"f"
        need(rows==[b"\t".join(expected)])
        catalogue(owner,files)
        accepted.append(name)
    return accepted


def ddl_drift(cid,directory,files,source_digest):
    # Actual DDL, exact catalogue refusal and savepoint restore.
    controls=(
        ("extra-column","ALTER TABLE fang_session_store_a3.account_scope ADD COLUMN bad_a3 int4;",[3]),
        ("missing-fk","ALTER TABLE fang_atuin_protected_auth_v2.user_binding DROP CONSTRAINT user_binding_stock;",[5,6]),
        ("extra-index","CREATE INDEX bad_a3_index ON fang_session_store_a3.account_scope(credential_epoch);",[1,4]),
        ("wrong-acl","GRANT SELECT(password) ON public.users TO fang_at_v2_record_read;",[7]),
        ("missing-acl","REVOKE UPDATE(clock_floor_seconds) ON fang_session_store_a3.account_scope FROM fang_at_v2_record_read;",[7]),
        ("forbidden-stock-read","GRANT SELECT(token) ON public.sessions TO fang_at_v2_self_revoke;",[7]),
        ("default-acl","ALTER DEFAULT PRIVILEGES IN SCHEMA fang_session_store_a3 GRANT SELECT ON TABLES TO fang_at_v2_record_read;",[0]),
    )
    with Psql(cid,OWNER,DB,directory) as owner:
        identity=owner.begin()
        catalogue(owner,files)
        projected=role_projection_controls(owner,files)
        # Real supported ALTER TRIGGER of the exact selected internal
        # parent RI trigger, not a pg_catalog update. Identity is private.
        rows=owner.query("SELECT tr.tgname FROM pg_catalog.pg_trigger tr JOIN pg_catalog.pg_constraint c "
            "ON c.oid=tr.tgconstraint JOIN pg_catalog.pg_proc p ON p.oid=tr.tgfoid "
            "WHERE c.conrelid='fang_atuin_protected_auth_v2.user_binding'::regclass "
            "AND c.conname='user_binding_stock' AND tr.tgrelid='public.users'::regclass "
            "AND p.proname='RI_FKey_restrict_upd';",1)
        need(re.fullmatch(rb"RI_ConstraintTrigger_a_[1-9][0-9]{0,9}",rows[0]) is not None)
        trigger=rows[0].decode("ascii")
        controls+=(("renamed-actual-ri-trigger",'ALTER TRIGGER "'+trigger+'" ON public.users RENAME TO bad_a3_internal_ri;',[6]),)
        actual=[]
        for name,sql,failed in controls:
            owner.tags("SAVEPOINT a3_drift;",["SAVEPOINT"])
            owner.tags(sql,["ALTER DEFAULT PRIVILEGES" if sql.startswith("ALTER DEFAULT PRIVILEGES ") else
                sql.split(" ",2)[0]+" "+sql.split(" ",2)[1] if sql.startswith(("ALTER TABLE ","CREATE INDEX ","ALTER TRIGGER ")) else sql.split(" ",1)[0]])
            catalogue(owner,files,failed)
            owner.tags("ROLLBACK TO SAVEPOINT a3_drift; RELEASE SAVEPOINT a3_drift;",["ROLLBACK","RELEASE"])
            catalogue(owner,files)
            marker(owner,files,source_digest)
            empty(owner,files)
            owner.identity(identity)
            actual.append(name)
        owner.tags("ROLLBACK;",["ROLLBACK"])
    return actual,projected


def role_drift_step(value):
    global ROLE_DRIFT_DIAGNOSTIC
    stage("actual-role-drift-"+value)
    ROLE_DRIFT_DIAGNOSTIC={}


def role_drift_admin(cid,sql,expected):
    # Same exact local socket bootstrap authorization. Expose only the
    # already bounded fixed SQLSTATE/length/exit metadata on refusal.
    try:
        raw=provision_admin(cid,sql)
    finally:
        ROLE_DRIFT_DIAGNOSTIC["admin"]=PROVISION_DIAGNOSTIC
    need(raw==expected)


def actual_role_drift(cid,directory,files,source_digest):
    global ROLE_DRIFT_DIAGNOSTIC
    # The disposable local bootstrap admin is not a service identity.
    # Actual role/catalogue drift is short-lived, restored even on error.
    # Bound exact catalogue invalidation to the actual case: role config
    # filters the affected service out of role_rows/services, and hence
    # out of its 43 expected_column_acl entries. The actual grants are
    # unchanged: roles_ok AND acl_ok must each independently refuse.
    membership_scope=(
        " FROM pg_catalog.pg_auth_members m JOIN pg_catalog.pg_roles r ON r.oid=m.roleid"
        " JOIN pg_catalog.pg_roles mr ON mr.oid=m.member"
        " JOIN pg_catalog.pg_roles g ON g.oid=m.grantor"
        " WHERE r.rolname='fang_at_v2_preview' AND mr.rolname='fang_at_v2_credential'")
    setting_scope=(
        " FROM pg_catalog.pg_db_role_setting s JOIN pg_catalog.pg_roles r ON r.oid=s.setrole"
        " WHERE r.rolname='fang_at_v2_record_read'")
    cases=(
        ("membership","unexpected-role-membership",
         "GRANT fang_at_v2_preview TO fang_at_v2_credential WITH INHERIT FALSE, SET TRUE;",
         "REVOKE fang_at_v2_preview FROM fang_at_v2_credential;",
         "SELECT count(*)=1 AND bool_and(NOT m.admin_option AND NOT m.inherit_option AND m.set_option "
         "AND g.rolname='"+ADMIN+"')"+membership_scope+";",
         "SELECT NOT EXISTS(SELECT 1"+membership_scope+");",[0]),
        ("setting","unexpected-role-setting","ALTER ROLE fang_at_v2_record_read SET search_path TO pg_catalog;",
         "ALTER ROLE fang_at_v2_record_read RESET search_path;",
         "SELECT count(*)=1 AND bool_and((s.setdatabase=0 AND "
         "s.setconfig=ARRAY['search_path=pg_catalog']::pg_catalog.text[]) IS TRUE)"+setting_scope+";",
         "SELECT NOT EXISTS(SELECT 1"+setting_scope+");",[0,7]),
    )
    result=[]
    for label,name,change,restore,planted,absent,failed in cases:
        role_drift_step(label+"-baseline")
        role_drift_admin(cid,absent,b"t\n")
        role_drift_step(label+"-plant")
        role_drift_admin(cid,change,b"")
        try:
            role_drift_step(label+"-actual-witness")
            role_drift_admin(cid,planted,b"t\n")
            role_drift_step(label+"-owner-begin")
            with Psql(cid,OWNER,DB,directory) as owner:
                ident=owner.begin()
                role_drift_step(label+"-exact-catalogue")
                catalogue(owner,files,failed,role_drift=True)
                role_drift_step(label+"-owner-retire")
                owner.identity(ident)
                owner.tags("ROLLBACK;",["ROLLBACK"])
        finally:
            # Successful emergency restore must not hide the earlier
            # fixed refusal stage. A restore failure itself takes priority.
            prior_failure=sys.exc_info()[0] is not None
            previous_stage,previous_diagnostic=STAGE,ROLE_DRIFT_DIAGNOSTIC
            role_drift_step(label+"-restore")
            role_drift_admin(cid,restore,b"")
            role_drift_step(label+"-restored-witness")
            role_drift_admin(cid,absent,b"t\n")
            if prior_failure:
                stage(previous_stage)
                ROLE_DRIFT_DIAGNOSTIC=previous_diagnostic
        role_drift_step(label+"-restored-owner-begin")
        with Psql(cid,OWNER,DB,directory) as owner:
            ident=owner.begin()
            role_drift_step(label+"-restored-catalogue")
            catalogue(owner,files,role_drift=True)
            role_drift_step(label+"-restored-marker-empty")
            marker(owner,files,source_digest)
            empty(owner,files)
            owner.identity(ident)
            owner.tags("ROLLBACK;",["ROLLBACK"])
        result.append(name)
    return result

A3="fang_session_store_a3"
APP="fang_atuin_protected_auth_v2"
DIGEST="pg_catalog.decode(pg_catalog.repeat('11',32),'hex')"
DIGEST_SECOND="pg_catalog.decode(pg_catalog.repeat('22',32),'hex')"
STOCK_ROW="00000000-0000-0000-0000-000000000101"
STOCK_CLIENT="00000000-0000-0000-0000-000000000102"
STOCK_HOST="00000000-0000-0000-0000-000000000103"


def account_sql(tenant,account):
    return f"INSERT INTO {A3}.account_scope VALUES({tenant},{account},1,1,100,0);"


def digest_sql(tenant=13,account=101,digest=DIGEST_SECOND):
    return f"INSERT INTO {A3}.session_digest VALUES(2,7,{digest},{tenant},{account},100,160,600,1,false);"


def store_sql(key,idx=0):
    return ("INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)"
            f" VALUES('{key}','{STOCK_CLIENT}','{STOCK_HOST}',{idx},100,'v0','history','synthetic','synthetic',101)")


def seed_relational(cid,directory,files,source_digest,manifest):
    # The exact fixture owner creates only synthetic positive IDs/digest
    # bytes in this disposable database; no bearer or usable password.
    # This committed seed exists only for actual separate role ACL probes.
    with Psql(cid,OWNER,DB,directory) as owner:
        ident=owner.begin()
        catalogue(owner,files)
        marker(owner,files,source_digest)
        empty(owner,files)
        owner.tags("INSERT INTO public.users(id,username,email,password) VALUES"
                   "(101,'a3-ci-unused-a','a3-ci-unused-a@example.invalid','synthetic-unused-verifier-a'),"
                   "(102,'a3-ci-unused-b','a3-ci-unused-b@example.invalid','synthetic-unused-verifier-b');",
                   ["INSERT 0 2"])
        owner.tags(account_sql(13,101),["INSERT 0 1"])
        owner.tags(f"INSERT INTO {APP}.user_binding VALUES(13,101,101);",["INSERT 0 1"])
        owner.tags(digest_sql(digest=DIGEST),["INSERT 0 1"])
        owner.tags(f"UPDATE {A3}.account_scope SET retained_count=1 WHERE tenant_id=13 AND account_id=101;"
                   f"UPDATE {A3}.store_meta SET total_retained=1 WHERE singleton=1;",["UPDATE 1","UPDATE 1"])
        owner.tags(store_sql(STOCK_ROW)+";",["INSERT 0 1"])

        tables={"store_meta":A3+".store_meta","account_scope":A3+".account_scope",
                "session_digest":A3+".session_digest","schema_version":APP+".schema_version","user_binding":APP+".user_binding"}
        manifest_checks={row["name"]:row["table"] for row in manifest["constraints"]["checks"]}
        manifest_keys={row["name"]:row["table"] for row in manifest["constraints"]["keys"]}
        manifest_fk={row["name"]:row["table"] for row in manifest["constraints"]["foreign_keys"]}
        need(len(manifest_checks)==37 and len(manifest_keys)==7 and len(manifest_fk)==5)
        check_changes={
            "store_meta_singleton":("singleton=2",()),
            "store_meta_version":("schema_version=4",()),
            "store_meta_installation":("installation_id=0",()),
            "store_meta_tenant":("tenant_id=0",()),
            "store_meta_retained":("total_retained=-1",()),
            "store_meta_total_limit_positive":("max_total_retained=0",("store_meta_limit_order","store_meta_charge_bounded")),
            "store_meta_account_limit_positive":("max_account_retained=0",()),
            "store_meta_limit_order":("max_account_retained=33",()),
            "store_meta_charge_bounded":("total_retained=33",()),
            "store_meta_lifetime_positive":("max_lifetime_seconds=0",()),
            "store_meta_cli_profile":("active_profile=1",()),
            "store_meta_key":("active_key_id=0",()),
            "store_meta_generation":("config_generation=0",()),
            "account_scope_tenant":("tenant_id=0",()),
            "account_scope_account":("account_id=0",()),
            "account_scope_epoch":("credential_epoch=0",()),
            "account_scope_revision":("verifier_revision=0",()),
            "account_scope_floor":("clock_floor_seconds=-1",()),
            "account_scope_retained":("retained_count=-1",()),
            "session_digest_cli_profile":("session_profile=1",()),
            "session_digest_key":("key_id=0",()),
            "session_digest_width":("token_digest=pg_catalog.decode('01','hex')",()),
            "session_digest_tenant":("tenant_id=0",()),
            "session_digest_account":("account_id=0",()),
            "session_digest_issued":("issued_at_seconds=-1",()),
            "session_digest_expiry":("expires_at_seconds=100",()),
            "session_digest_limit":("issued_limit_seconds=0",("session_digest_window",)),
            "session_digest_window":("expires_at_seconds=701",()),
            "session_digest_epoch":("credential_epoch=0",()),
            "schema_version_singleton":("singleton=2",()),
            "schema_version_v2":("version=1",()),
            "schema_version_source_width":("source_sha256=pg_catalog.decode('01','hex')",()),
            "schema_version_ledger_width":("stock_ledger_sha256=pg_catalog.decode('01','hex')",()),
            "user_binding_tenant":("tenant_id=0",()),
            "user_binding_account":("account_id=0",("user_binding_exact_id",)),
            "user_binding_stock_positive":("stock_user_id=0",("user_binding_exact_id",)),
            "user_binding_exact_id":("stock_user_id=102",()),
        }
        need(set(check_changes)==set(manifest_checks))

        def case(name,statement,state,setup=(),drop=()):
            owner.tags("SAVEPOINT a3_case;",["SAVEPOINT"])
            for table,other in drop:
                # A logically redundant independent CHECK/unique can
                # share the same invalid row. Remove only the competing
                # clause inside the rollback fixture, never from the
                # installed catalogue. The named target must refuse.
                need(table in tables and re.fullmatch(r"[a-z0-9_]{1,63}",other) is not None)
                owner.tags(f"ALTER TABLE {tables[table]} DROP CONSTRAINT {other};",["ALTER TABLE"])
            for sql in setup:
                owner.tags(sql,["INSERT 0 1"])
            owner.negative(statement,state,name)
            owner.tags("ROLLBACK TO SAVEPOINT a3_case; RELEASE SAVEPOINT a3_case;",["ROLLBACK","RELEASE"])
            catalogue(owner,files)

        for name,(field,others) in check_changes.items():
            table=manifest_checks[name]
            case(name,f"UPDATE {tables[table]} SET {field};","23514",
                 drop=tuple((table,other) for other in others))

        keys={
            "store_meta_pkey":(f"INSERT INTO {A3}.store_meta VALUES(1,3,71,14,0,32,8,600,2,7,11);",(),()),
            "store_meta_tenant_key":(f"INSERT INTO {A3}.store_meta VALUES(2,3,71,13,0,32,8,600,2,7,11);",
                                    (), (("store_meta","store_meta_singleton"),)),
            "account_scope_pkey":(account_sql(13,101),(),()),
            "session_digest_pkey":(digest_sql(digest=DIGEST),(),()),
            "schema_version_pkey":(f"INSERT INTO {APP}.schema_version SELECT * FROM {APP}.schema_version;",(),()),
            "user_binding_pkey":(f"INSERT INTO {APP}.user_binding VALUES(13,101,101);",
                                 (), (("user_binding","user_binding_stock_key"),)),
            "user_binding_stock_key":(f"INSERT INTO {APP}.user_binding VALUES(13,102,101);",
                (account_sql(13,102),), (("user_binding","user_binding_exact_id"),)),
        }
        need(set(keys)==set(manifest_keys))
        for name,(sql,setup,drop) in keys.items():
            case(name,sql,"23505",setup,drop)
        foreign={
            "account_scope_store_tenant":(account_sql(14,101),(),()),
            "session_digest_scope":(digest_sql(account=999),(),()),
            "schema_version_store":(f"INSERT INTO {APP}.schema_version SELECT 2,version,source_sha256,stock_ledger_sha256 FROM {APP}.schema_version;",
                                    (), (("schema_version","schema_version_singleton"),)),
            "user_binding_scope":(f"INSERT INTO {APP}.user_binding VALUES(13,102,102);",(),()),
            "user_binding_stock":(f"INSERT INTO {APP}.user_binding VALUES(13,103,103);",
                                  (account_sql(13,103),),()),
        }
        need(set(foreign)==set(manifest_fk))
        for name,(sql,setup,drop) in foreign.items():
            case(name,sql,"23503",setup,drop)
        # Exact parent update/delete RESTRICT witnesses; isolate competing
        # FKs/checks only inside the rollback case if necessary.
        restrictions=(
            ("account_scope_store_tenant",f"UPDATE {A3}.store_meta SET tenant_id=14;",()),
            ("account_scope_store_tenant",f"DELETE FROM {A3}.store_meta;",(("schema_version","schema_version_store"),)),
            ("session_digest_scope",f"UPDATE {A3}.account_scope SET account_id=103;",(("user_binding","user_binding_scope"),)),
            ("session_digest_scope",f"DELETE FROM {A3}.account_scope;",(("user_binding","user_binding_scope"),)),
            ("schema_version_store",f"UPDATE {A3}.store_meta SET singleton=2;",(("store_meta","store_meta_singleton"),)),
            ("schema_version_store",f"DELETE FROM {A3}.store_meta;",(("account_scope","account_scope_store_tenant"),)),
            ("user_binding_scope",f"UPDATE {A3}.account_scope SET account_id=103;",(("session_digest","session_digest_scope"),)),
            ("user_binding_scope",f"DELETE FROM {A3}.account_scope;",(("session_digest","session_digest_scope"),)),
            ("user_binding_stock","UPDATE public.users SET id=103 WHERE id=101;",()),
            ("user_binding_stock","DELETE FROM public.users WHERE id=101;",()),
        )
        for name,sql,drop in restrictions:
            case(name,sql,"23503",drop=drop)
        # Retention is intentional across credential epochs/key generation;
        # this DDL observation is NOT a native password-change transaction.
        owner.tags("SAVEPOINT a3_retention;",["SAVEPOINT"])
        owner.tags(f"UPDATE {A3}.account_scope SET credential_epoch=2,verifier_revision=2 WHERE tenant_id=13 AND account_id=101;"
                   f"UPDATE {A3}.store_meta SET config_generation=12,active_key_id=8 WHERE singleton=1;"
                   f"UPDATE {A3}.session_digest SET revoked=true WHERE key_id=7 AND credential_epoch=1;",
                   ["UPDATE 1","UPDATE 1","UPDATE 1"])
        need(owner.query(f"SELECT count(*)=1 AND bool_and(revoked AND credential_epoch=1 AND key_id=7) FROM {A3}.session_digest;",1)==[b"t"])
        need(owner.query(f"SELECT total_retained=1 FROM {A3}.store_meta;",1)==[b"t"])
        need(owner.query(f"SELECT retained_count=1 FROM {A3}.account_scope;",1)==[b"t"])
        owner.tags("ROLLBACK TO SAVEPOINT a3_retention; RELEASE SAVEPOINT a3_retention;",["ROLLBACK","RELEASE"])
        catalogue(owner,files)
        marker(owner,files,source_digest)
        owner.identity(ident)
        owner.tags("COMMIT;",["COMMIT"])
        return {"check_constraints":len(check_changes),"unique_keys":len(keys),"foreign_keys":len(foreign),
                "parent_restrict":len(restrictions),"old_revoked_digest_retained":True}


def cleanup_seed(cid,directory,files,source_digest):
    with Psql(cid,OWNER,DB,directory) as owner:
        ident=owner.begin()
        catalogue(owner,files)
        # Role cases must all have rolled back exactly. No generic wipe.
        need(owner.query(f"SELECT count(*)=1 AND bool_and(NOT revoked AND credential_epoch=1 AND key_id=7) FROM {A3}.session_digest;",1)==[b"t"])
        need(owner.query(f"SELECT clock_floor_seconds=100 AND credential_epoch=1 AND verifier_revision=1 AND retained_count=1 FROM {A3}.account_scope;",1)==[b"t"])
        need(owner.query(f"SELECT total_retained=1 FROM {A3}.store_meta;",1)==[b"t"])
        need(owner.query("SELECT count(*)=2 AND count(*) FILTER(WHERE id=101 AND password='synthetic-unused-verifier-a')=1 "
                         "FROM public.users;",1)==[b"t"])
        owner.tags("DELETE FROM public.store WHERE user_id=101 AND id='"+STOCK_ROW+"';",["DELETE 1"])
        owner.tags(f"DELETE FROM {A3}.session_digest WHERE tenant_id=13 AND account_id=101 AND token_digest={DIGEST};"
                   f"DELETE FROM {APP}.user_binding WHERE tenant_id=13 AND account_id=101 AND stock_user_id=101;"
                   f"DELETE FROM {A3}.account_scope WHERE tenant_id=13 AND account_id=101;",
                   ["DELETE 1","DELETE 1","DELETE 1"])
        owner.tags("DELETE FROM public.users WHERE id IN (101,102);",["DELETE 2"])
        owner.tags(f"UPDATE {A3}.store_meta SET total_retained=0 WHERE singleton=1 AND total_retained=1;",
                   ["UPDATE 1"])
        catalogue(owner,files)
        marker(owner,files,source_digest)
        empty(owner,files)
        owner.identity(ident)
        owner.tags("COMMIT;",["COMMIT"])


def role_acl(cid,directory,files,source_digest):
    # Real restricted connections, each exact positive current catalogue;
    # SQL grants tested separately from production authorization claims.
    # Each allowed positive actually sees or changes one synthetic row
    # under its own SCRAM/TLS connection and is explicitly rolled back.
    positives={
        "credential":[("query","SELECT 1 FROM public.users WHERE id=101 AND username='a3-ci-unused-a' AND password='synthetic-unused-verifier-a';",b"1")],
        "preview":[("tag",f"UPDATE {A3}.account_scope SET clock_floor_seconds=101 WHERE tenant_id=13 AND account_id=101;", "UPDATE 1")],
        "issue":[("query",f"SELECT 1 FROM {A3}.store_meta WHERE singleton=1 AND total_retained=1 FOR UPDATE;",b"1"),
                 ("query",f"SELECT 1 FROM {A3}.account_scope WHERE tenant_id=13 AND account_id=101 FOR UPDATE;",b"1"),
                 ("tag",digest_sql(),"INSERT 0 1"),
                 ("tag",f"UPDATE {A3}.account_scope SET retained_count=2,clock_floor_seconds=101 WHERE tenant_id=13 AND account_id=101;","UPDATE 1"),
                 ("tag",f"UPDATE {A3}.store_meta SET total_retained=2 WHERE singleton=1;","UPDATE 1")],
        "record_read":[("query","SELECT 1 FROM public.store WHERE user_id=101 AND client_id='"+STOCK_CLIENT+
                       "' AND host='"+STOCK_HOST+"' AND idx=0 AND timestamp=100 AND version='v0' AND tag='history'"
                       " AND data='synthetic' AND cek='synthetic';",b"1")],
        "record_write":[("tag",store_sql("00000000-0000-0000-0000-000000000104",1)+" ON CONFLICT(user_id,host,tag,idx) DO NOTHING;","INSERT 0 1"),
                        ("tag",store_sql("00000000-0000-0000-0000-000000000105",1)+" ON CONFLICT(user_id,host,tag,idx) DO NOTHING;","INSERT 0 0"),
                        ("query","SELECT 1 FROM public.store WHERE id='00000000-0000-0000-0000-000000000104' AND user_id=101 AND host='"+STOCK_HOST+"' AND tag='history' AND idx=1;",b"1")],
        "record_reset":[("tag","DELETE FROM public.store WHERE user_id=101;","DELETE 1")],
        "password_change":[("tag","UPDATE public.users SET password='synthetic-unused-verifier-change' WHERE id=101;","UPDATE 1"),
                           ("tag",f"UPDATE {A3}.account_scope SET clock_floor_seconds=101,credential_epoch=2,verifier_revision=2 WHERE tenant_id=13 AND account_id=101;","UPDATE 1"),
                           ("tag",f"UPDATE {A3}.session_digest SET revoked=true WHERE tenant_id=13 AND account_id=101 AND token_digest={DIGEST};","UPDATE 1"),
                           ("query",f"SELECT 1 FROM {A3}.account_scope WHERE tenant_id=13 AND account_id=101 AND retained_count=1;",b"1")],
        "self_revoke":[("tag",f"UPDATE {A3}.session_digest SET revoked=true WHERE tenant_id=13 AND account_id=101 AND token_digest={DIGEST};","UPDATE 1")],
    }
    common=(
        "SELECT token FROM public.sessions WHERE false;",
        "SELECT data FROM public.history WHERE false;",
        "SELECT id FROM public.records WHERE false;",
        "SELECT version FROM public._sqlx_migrations WHERE false;",
        "SELECT nextval('public.users_id_seq'::regclass);",
        "CREATE TEMP TABLE bad_a3_temp(value int4);",
        "CREATE TABLE fang_session_store_a3.bad_a3(value int4);",
        "SET ROLE "+OWNER+";",
        "DELETE FROM fang_session_store_a3.session_digest WHERE false;",
        "DELETE FROM fang_session_store_a3.account_scope WHERE false;",
    )
    result=[]
    for role in ROLES:
        suffix=role.removeprefix("fang_at_v2_")
        with Psql(cid,role,DB,directory) as conn:
            ident=conn.begin(shared=True)
            catalogue(conn,files)
            marker(conn,files,source_digest)
            for kind,sql,want in positives[suffix]:
                if kind=="query":
                    need(conn.query(sql,1)==[want])
                else:
                    need(kind=="tag")
                    conn.tags(sql,[want])
            negatives=list(common)
            if suffix!="issue":
                negatives.extend(("UPDATE fang_session_store_a3.store_meta SET total_retained=0 WHERE false;",digest_sql()))
            if suffix!="password_change":
                negatives.extend(("UPDATE public.users SET password='synthetic-unused' WHERE false;",
                   "UPDATE fang_session_store_a3.account_scope SET credential_epoch=1 WHERE false;"))
            if suffix not in ("password_change","self_revoke"):
                negatives.append("UPDATE fang_session_store_a3.session_digest SET revoked=true WHERE false;")
            if suffix!="record_reset":
                negatives.append("DELETE FROM public.store WHERE false;")
            if suffix!="record_write":
                negatives.append(store_sql("00000000-0000-0000-0000-000000000106",2)+";")
            if suffix!="record_read":
                negatives.append("SELECT data FROM public.store WHERE false;")
            if suffix not in ("credential","issue","password_change"):
                negatives.append("SELECT password FROM public.users WHERE false;")
            if suffix=="credential":
                negatives.append("SELECT token_digest FROM fang_session_store_a3.session_digest WHERE false;")
            for sql in negatives:
                conn.negative(sql,"42501")
            conn.identity(ident)
            catalogue(conn,files)
            conn.tags("ROLLBACK;",["ROLLBACK"])
            result.append({"role":suffix,"positive_actual_statements":len(positives[suffix]),"negative_permissions":len(negatives)})
    return result


def main(args):
    global COMMAND_ENV
    workspace=Path(args.workspace).resolve()
    reference=Path(args.reference).resolve()
    directory=Path(args.private_dir)
    evidence=Path(args.output)
    need(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and
         re.fullmatch(r"[1-9][0-9]{0,19}-[1-9][0-9]{0,7}",args.label) is not None and
         re.fullmatch(r"[0-9a-f]{40}",args.head) is not None and
         (not args.base or re.fullmatch(r"[0-9a-f]{40}",args.base) is not None))
    need(directory==Path(os.environ["RUNNER_TEMP"])/BASE and not directory.exists() and not directory.is_symlink())
    need(evidence.parent==Path(os.environ["RUNNER_TEMP"])/(str(BASE)+"-evidence") and not evidence.exists())
    directory.mkdir(mode=0o700)
    evidence.parent.mkdir(mode=0o700)
    os.umask(0o077)
    stage("private-command-environment")
    COMMAND_ENV=private_command_env(directory)
    stage("source-pin")
    source_digest,ledger=source_identity(workspace,reference,args.head)
    files={p:regular(workspace/ROOT/"fixtures"/p,128*1024).decode("utf-8") for p in FILES if p.endswith(".sql")}
    stage("dual-sql-framing-controls")
    stderr_frame_controls()
    stage("postgres-disposable")
    cid,gateway,passwords,hba_digest=prepare_container(directory,args.label)
    stage("postgres-role-provision")
    provision(cid,gateway,passwords)
    del passwords
    stage("actual-hba-role-denials")
    denied_hba=hba_denials(cid)
    stage("stock-archive")
    archive=directory/"stock-server.tar.gz"
    command(["curl","--disable","--fail","--location","--silent","--show-error","--proto","=https","--tlsv1.2","--max-time","120",
       "https://github.com/atuinsh/atuin/releases/download/v18.29.0/atuin-server-x86_64-unknown-linux-gnu.tar.gz",
       "-o",str(archive)],timeout=130)
    binary,stock=stock_executable(archive,directory)
    stage("stock-independent-sqlx-seed")
    seed_stock(binary,directory,cid,gateway,REFERENCE_OWNER,REFERENCE_DB)
    stage("stock-candidate-sqlx-seed")
    seed_stock(binary,directory,cid,gateway,OWNER,DB)
    stage("actual-fresh-guard-controls")
    fresh_controls=fresh_guard_controls(cid,directory,files,ledger)
    stage("empty-a3-install")
    ledger_digest,pre,post=apply_empty(cid,directory,files,ledger,source_digest)
    stage("real-catalogue-drift")
    drift,projected=ddl_drift(cid,directory,files,source_digest)
    stage("actual-role-drift")
    role_drift=actual_role_drift(cid,directory,files,source_digest)
    stage("actual-relational-controls")
    manifest=decode(regular(workspace/ROOT/"fixtures/catalogue-expected.json",128*1024))
    relational=seed_relational(cid,directory,files,source_digest,manifest)
    stage("actual-restricted-role-acl")
    roles=role_acl(cid,directory,files,source_digest)
    stage("exact-synthetic-cleanup")
    cleanup_seed(cid,directory,files,source_digest)
    stage("restored-empty-catalogue")
    with Psql(cid,OWNER,DB,directory) as conn:
        ident=conn.begin()
        catalogue(conn,files)
        marker(conn,files,source_digest)
        empty(conn,files)
        need(ledger_rows(conn,ledger)==ledger_digest)
        _,restored=stock_face(conn,files)
        need(restored==post)
        conn.identity(ident)
        conn.tags("ROLLBACK;",["ROLLBACK"])
    need(image_identity(cid,args.label)==gateway)
    stage("safe-evidence")
    report={"scope":"disposable A3 SQL catalogue and restricted SQL role evidence only; no native authority, production startup or benchmark",
        "head":args.head,"base":args.base,"run_attempt":args.label,"stock":stock,"upstream":UPSTREAM,
        "postgres_image":IMAGE,"postgres_version_num":170006,"actual_hba_sha256":hba_digest,
        "actual_secure_roles":10,"actual_hba_role_denials":denied_hba,"actual_stock_sqlx_seeds":2,"actual_ledger_rows":22,"actual_ledger_digest":ledger_digest,
        "source_digest":source_digest,"stock_face_before":pre,"stock_face_after":post,"restored_stock_face":restored,
        "catalogue_fields":10,"empty_fields":6,"actual_fresh_guard_controls":fresh_controls,
        "actual_ddl_drift":drift,"actual_role_drift":role_drift,"ri_role_projection_controls":projected,
        "actual_roles":roles,"actual_relational_controls":relational,"actual_same_owner_install_transaction":True}
    write_new(evidence,canonical(report))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--reference",required=True)
    parser.add_argument("--private-dir",required=True)
    parser.add_argument("--output",required=True)
    parser.add_argument("--head",required=True)
    parser.add_argument("--base",default="")
    parser.add_argument("--label",required=True)
    args=parser.parse_args()
    try:
        main(args)
    except Exception:
        detail=""
        if STAGE=="postgres-final-readiness" and READINESS is not None:
            # These are numeric process exit-code buckets (0,1,2,3,other)
            # from at most 90 probes per kind, not interpreted server
            # status or raw Docker/PostgreSQL diagnostics.
            detail=" socket-rc="+",".join(map(str,READINESS["socket"]))+" tcp-rc="+",".join(
                map(str,READINESS["tcp"]))+" container-state="+READINESS["state"]
        elif STAGE.startswith("postgres-provision-") and PROVISION_DIAGNOSTIC is not None:
            detail=" fixed-provision-diagnostic="+json.dumps(PROVISION_DIAGNOSTIC,separators=(",",":"),sort_keys=True)
        elif STAGE.startswith("actual-fresh-") and FRESH_DIAGNOSTIC is not None:
            detail=" fixed-fresh-diagnostic="+json.dumps(FRESH_DIAGNOSTIC,separators=(",",":"),sort_keys=True)
        elif STAGE.startswith("actual-role-drift-") and ROLE_DRIFT_DIAGNOSTIC is not None:
            detail=" fixed-role-drift-diagnostic="+json.dumps(ROLE_DRIFT_DIAGNOSTIC,separators=(",",":"),sort_keys=True)
        raise SystemExit("A3 disposable SQL fixture refused at "+STAGE+detail) from None
