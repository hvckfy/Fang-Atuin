#!/usr/bin/env python3
"""Hosted staged native fixture; requires independently graph-admitted ELF.

This is not a standalone approval or a workflow. Exact source/proof/ELF
admission, same-run provider association and always-on exact container
cleanup must be supplied by the independently reviewed CI envelope.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess
import sys
import time
from types import SimpleNamespace


STAGE="entry"
SQL_CHECKER_SHA="1d98a13d3526e9e8b7e55963dd78754f0a07db0b205e2cbd1353c418110b93f0"


def need(ok):
    if not ok:
        raise ValueError("fixed native fixture refused")


def stage(value):
    global STAGE
    STAGE=value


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
        need(len(data)==info.st_size and (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==
             (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns))
        need(path.lstat().st_ino==before.st_ino)
        return data,info
    finally:
        os.close(fd)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def capped():
    resource.setrlimit(resource.RLIMIT_FSIZE,(2*1024*1024,2*1024*1024))


def main(args):
    need(os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted" and
         re.fullmatch(r"[0-9a-f]{40}",args.head) is not None and
         (not args.base or re.fullmatch(r"[0-9a-f]{40}",args.base) is not None) and
         re.fullmatch(r"[1-9][0-9]{0,19}-[1-9][0-9]{0,7}",args.label) is not None and
         re.fullmatch(r"[0-9a-f]{64}",args.native_sha256) is not None and
         re.fullmatch(r"[0-9a-f]{64}",args.harness_sha256) is not None and
         re.fullmatch(r"[0-9a-f]{16}",args.ignored_test_id) is not None)
    work=Path(args.workspace).resolve()
    reference=Path(args.reference).resolve()
    runner=Path(os.environ["RUNNER_TEMP"])
    stage("verified-native-elf")
    # Trusted CI must materialize only the selected proof-bound executable
    # here, associated with actual current head/provider. This assertion
    # confirms bytes; it is not itself proof-graph admission.
    verified=runner/"fang-a3-native-verified"
    binary=verified/"status_owner_fixture"
    need(not verified.is_symlink() and verified.is_dir())
    data,meta=regular(binary,128*1024*1024)
    need(stat.S_IMODE(meta.st_mode)==0o700 and data.startswith(b"\x7fELF\x02\x01") and sha(data)==args.native_sha256)
    del data
    harness=verified/"protected_record_owner_test_harness"
    hdata,hmeta=regular(harness,128*1024*1024)
    need(stat.S_IMODE(hmeta.st_mode)==0o700 and hdata.startswith(b"\x7fELF\x02\x01") and
         sha(hdata)==args.harness_sha256 and (hmeta.st_dev,hmeta.st_ino)!=(meta.st_dev,meta.st_ino))
    del hdata

    stage("exact-merged-sql-fixture")
    checker=work/"packages/atuin-protected-auth-v2-schema/ci/check-pg.py"
    source,_=regular(checker,131072)
    need(sha(source)==SQL_CHECKER_SHA and len(source)==91260 and
         hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source).hexdigest()=="32cb0fbc271ea5a081471ac3dcbe5a0f55edcaca")
    spec=importlib.util.spec_from_file_location("exact_a3_sql_fixture",checker)
    need(spec is not None and spec.loader is not None)
    pg=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pg)
    directory=runner/"fang-a3-empty-catalogue"
    evidence=runner/"fang-a3-empty-catalogue-evidence"
    # Run the entire exact prior SQL oracle, including restored empty
    # installation, real ACL/RI/role/relational controls and stock seeds.
    # It leaves the known disposable container for the existing verified
    # cleanup semantics; no unknown container deletion.
    stage("actual-sql-preconditions")
    pg.main(SimpleNamespace(workspace=str(work),reference=str(reference),private_dir=str(directory),
        output=str(evidence/"report.json"),head=args.head,base=args.base,label=args.label))
    sql_raw,_=regular(evidence/"report.json",131072)
    sql=pg.decode(sql_raw)
    need(sql["head"]==args.head and sql["base"]==args.base and sql["run_attempt"]==args.label and
         sql["source_digest"]==pg.SOURCE_MARKER and sql["actual_secure_roles"]==10 and
         sql["actual_hba_role_denials"]["total_explicit_hba_rejections"]==46 and
         sql["actual_stock_sqlx_seeds"]==2 and sql["actual_ledger_rows"]==22)
    cid=pg.regular(directory/"pg.cid",128).decode("ascii").strip()
    gateway=pg.image_identity(cid,args.label)

    stage("actual-native-status-owner")
    # Scope is exact same disposable endpoint and role secrets only.
    # Native fixture receives no arbitrary command, DB, server token or
    # data input. Stdout/stderr remain private, bounded, and must be empty.
    native_env={"PATH":"/usr/bin:/bin","HOME":str(directory/"tool-home"),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC"}
    with (directory/"native-status.stdout").open("xb") as out,(directory/"native-status.stderr").open("xb") as err:
        proc=subprocess.run([str(binary),"--disposable-ci",str(directory/"credentials"/(pg.OWNER+".password")),
            str(directory/"credentials"/("fang_at_v2_record_read.password")),str(directory/"certs"/"ca.pem")],
            cwd=directory,env=native_env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
            preexec_fn=capped,timeout=180,check=False)
    need(proc.returncode==0 and (directory/"native-status.stdout").stat().st_size==0 and
         (directory/"native-status.stderr").stat().st_size==0)
    data,after=regular(binary,128*1024*1024)
    need(sha(data)==args.native_sha256 and (meta.st_dev,meta.st_ino,meta.st_size,meta.st_mtime_ns,meta.st_ctime_ns)==
        (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns))
    del data

    stage("actual-native-owner-retirement")
    for _ in range(50):
        if pg.admin(cid,"SELECT count(*)=0 FROM pg_catalog.pg_stat_activity WHERE datname='"+pg.DB+
            "' AND usename IN ('"+pg.OWNER+"','fang_at_v2_record_read');")==b"t\n":
            break
        time.sleep(.1)
    else:
        raise ValueError("fixed native backend retirement refused")
    need(pg.image_identity(cid,args.label)==gateway)

    stage("actual-native-advanced")
    advanced_file=work/"packages/atuin-protected-record-owner/ci/advanced_pg.py"
    raw,_=regular(advanced_file,65536)
    need(sha(raw)=="127eaa73dca1bc2648830cedf4238f9e7fe54bc2adeef47776d3f4749d18461e")
    advanced_spec=importlib.util.spec_from_file_location("exact_native_advanced",advanced_file)
    need(advanced_spec is not None and advanced_spec.loader is not None)
    advanced=importlib.util.module_from_spec(advanced_spec)
    advanced_spec.loader.exec_module(advanced)
    try:
        cases=advanced.hosted(pg,cid,directory,harness,args.ignored_test_id,capped)
    except Exception:
        stage("advanced-"+advanced.STAGE)
        raise
    need([case["case"] for case in cases]==list(advanced.CASES))
    hdata,hafter=regular(harness,128*1024*1024)
    need(sha(hdata)==args.harness_sha256 and (hmeta.st_dev,hmeta.st_ino,hmeta.st_size,hmeta.st_mtime_ns,hmeta.st_ctime_ns)==
         (hafter.st_dev,hafter.st_ino,hafter.st_size,hafter.st_mtime_ns,hafter.st_ctime_ns))
    del hdata
    need(pg.image_identity(cid,args.label)==gateway)

    stage("actual-native-restored-catalogue")
    files={p:pg.regular(work/pg.ROOT/"fixtures"/p,131072).decode("utf-8") for p in pg.FILES if p.endswith(".sql")}
    ledger=pg.decode(pg.regular(work/"packages/atuin-postgres-schema/fixtures/upstream-ledger.json",65536))
    with pg.Psql(cid,pg.OWNER,pg.DB,directory) as owner:
        ident=owner.begin()
        pg.catalogue(owner,files)
        pg.marker(owner,files,pg.SOURCE_MARKER)
        pg.empty(owner,files)
        need(pg.ledger_rows(owner,ledger)==sql["actual_ledger_digest"])
        _,stock=pg.stock_face(owner,files)
        need(stock==sql["stock_face_after"])
        owner.identity(ident)
        owner.tags("ROLLBACK;",["ROLLBACK"])
    stage("safe-native-receipt")
    # Actual source-bound native fixture plus six separate verified
    # advanced private tests. This is not a production route or network
    # liveness guarantee; the CI envelope must bind exact graph/ELFs.
    receipt={"scope":"disposable native A3 status-owner and private PG phase witnesses; no HTTP/production/benchmark",
        "head":args.head,"base":args.base,"run_attempt":args.label,"native_sha256":args.native_sha256,
        "sql_fixture_report_sha256":sha(sql_raw),"actual_native_exit":0,"actual_stdout_bytes":0,"actual_stderr_bytes":0,
        "harness_sha256":args.harness_sha256,"ignored_direct_test_id":args.ignored_test_id,"advanced_actual_cases":cases,
        "actual_backend_absence_observed":True,"actual_restored_empty_catalogue":True,
        "source_digest":pg.SOURCE_MARKER,"stock_ledger_digest":sql["actual_ledger_digest"]}
    pg.write_new(evidence/"native-report.json",pg.canonical(receipt))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--reference",required=True)
    parser.add_argument("--head",required=True)
    parser.add_argument("--base",default="")
    parser.add_argument("--label",required=True)
    parser.add_argument("--native-sha256",required=True)
    parser.add_argument("--harness-sha256",required=True)
    parser.add_argument("--ignored-test-id",required=True)
    args=parser.parse_args()
    try:
        main(args)
    except Exception:
        raise SystemExit("fixed A3 native fixture refused at "+STAGE) from None
