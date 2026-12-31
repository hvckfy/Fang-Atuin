#!/usr/bin/env python3
"""Source-only verifier for fixed A3 query copies; no network or code build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat


def need(ok):
    if not ok:
        raise ValueError("fixed A3 source pin refused")


def read(path,maximum):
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
        need(len(data)==info.st_size and (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==
             (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns))
        need(path.lstat().st_ino==before.st_ino)
        return data
    finally:
        os.close(fd)


def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def exact(data,pin):
    need(blob(data)==pin["git"] and hashlib.sha256(data).hexdigest()==pin["sha256"] and len(data)==pin["len"])


def literal(data,prefix,name):
    # A narrowly accepted actual Rust-dialect string constant spelling:
    # ordinary ASCII/UTF8 content, raw LF, and only the two escapes used
    # here for backslash and double quote. No general source execution.
    pattern=rb"(?m)^"+re.escape(prefix)+re.escape(name)+rb': &str = "((?:\\[\\"]|[^"\\])*)";$'
    matches=re.findall(pattern,data)
    need(len(matches)==1)
    return re.sub(rb'\\([\\"])',rb'\1',matches[0])


def verify(work,fang):
    root=work/"packages/atuin-protected-record-owner"
    pins=json.loads(read(root/"ci/source-pins.json",32768))
    catalog=read(root/"src/catalog.rt",131072)
    for name,key in (("CATALOG","catalogue"),("MARKER","marker")):
        pin=pins[key]
        source=read(work/pin["path"],131072)
        exact(source,pin)
        need(literal(catalog,b"pub(super) const ",name.encode())==source)
    status=pins["status_sql"]
    source=read(work/status["path"],32768)
    need(blob(source)==status["blob"])
    # The server decodes native UUIDs. The isolated A3 consumer still
    # requires bytea. Pin both literals and allow only that projection.
    native=literal(source,b"const ",b"STATUS_SQL")
    need(hashlib.sha256(native).hexdigest()==status["native_sha256"])
    need(native.startswith(b"SELECT user_id, host, tag, "))
    fixed=native.replace(b"SELECT user_id, host, ",b"SELECT user_id, pg_catalog.uuid_send(host) AS host, ",1)
    exact(fixed,status)
    need(literal(catalog,b"pub(super) const ",b"STATUS")==fixed and fixed==status["literal"].encode())
    identity=pins["identity_sql"]
    a2=read(fang/identity["path"],131072)
    need(blob(a2)==identity["blob"])
    fixed=literal(a2,b"pub(super) const ",b"IDENTITY")
    exact(fixed,identity)
    need(literal(catalog,b"pub(super) const ",b"IDENTITY")==fixed and fixed==identity["literal"].encode())
    fixture=pins["merged_sql_fixture"]
    source=read(work/fixture["path"],131072)
    need(blob(source)==fixture["blob"] and len(source)==fixture["len"] and
         hashlib.sha256(source).hexdigest()==fixture["sha256"])
    need(pins["scope"]=="stage3-upload-ff71dfba-v1" and
         pins["base"]=="ff71dfbabeee77678aabcd19f46c9eccc617bb0a" and
         pins["codec_tree"]=="727fad76dc31db90ef8402bf5ebc1f0b6ada99fd" and
         pins["fang"]=="d5c91a7e747cf04868068aad6b9d94c40efdba9e" and
         pins["rattle"]=="3237c1496bb7566637d2bacf51c67d8c984d4e56" and pins["bazel"]=="9.3.1")
    modules=pins["modules"]
    expected={"F:MODULE.bazel","F:packages/fang-uuid/MODULE.bazel","F:packages/fang-api-auth/MODULE.bazel",
        "F:packages/fang-crypto/MODULE.bazel","F:packages/fang-session/MODULE.bazel",
        "F:packages/fang-session-store/MODULE.bazel","F:packages/fang-postgres/MODULE.bazel",
        "F:packages/fang-postgres-secure/MODULE.bazel","F:packages/fang-tls-openssl/MODULE.bazel",
        "F:packages/fang-openssl-backend/MODULE.bazel","A:packages/atuin-postgres-records/MODULE.bazel",
        "A:packages/atuin-record-codec/MODULE.bazel","A:packages/atuin-record-codec/BUILD.bazel",
        "A:packages/atuin-secure-startup/MODULE.bazel","A:packages/atuin-protected-auth-flow/MODULE.bazel"}
    need(len(modules)==15 and {m["path"] for m in modules}==expected)
    for m in modules:
        prefix,sep,relative=m["path"].partition(":")
        need(sep and prefix in ("F","A") and re.fullmatch(r"[a-z0-9_./-]+|MODULE.bazel",relative,re.IGNORECASE)
             and ".." not in relative.split("/") and re.fullmatch(r"[0-9a-f]{40}",m["blob"]))
        item=read((fang if prefix=="F" else work)/relative,131072)
        need(blob(item)==m["blob"])
    return pins


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--verified-fang-source",required=True)
    args=parser.parse_args()
    try:
        verify(Path(args.workspace).resolve(),Path(args.verified_fang_source).resolve())
    except Exception:
        raise SystemExit("fixed A3 query/source pin refused") from None
