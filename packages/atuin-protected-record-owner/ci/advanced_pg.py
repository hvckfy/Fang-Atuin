#!/usr/bin/env python3
"""Actual disposable PG17.6 phase observer, isolated from production.

No arbitrary SQL/target input, raw secret, fake time or synthetic ack.
The strict hosted envelope binds the exact ignored native test and ELF.
Only the already provisioned exact disposable image/role is eligible.
"""
import contextlib
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import time

CASES=("late-expiry","late-cancel","precommit-cancel","precommit-loss","commit-uncertain","local-deadline")
ROLE="fang_at_v2_record_read"
DB="fang_atuin_v2_ci"
ACCOUNT=201
LOCK_KEY=5062413524388757809
STANDBY="FIRST 1 (fang_a3_never)"
STAGE="entry"


def require(ok):
    if not ok:
        raise ValueError("fixed advanced native witness refused")


def stage(value):
    global STAGE
    STAGE=value


def regular(path,maximum):
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and
            0<info.st_size<=maximum and stat.S_IMODE(info.st_mode)==0o600)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        actual=os.fstat(fd)
        require(stat.S_ISREG(actual.st_mode) and (actual.st_dev,actual.st_ino,actual.st_size)==
                (info.st_dev,info.st_ino,info.st_size))
        data=os.read(fd,maximum+1)
        require(len(data)==info.st_size and os.read(fd,1)==b"")
        final=os.fstat(fd)
        require((actual.st_dev,actual.st_ino,actual.st_size,actual.st_mtime_ns,actual.st_ctime_ns)==
                (final.st_dev,final.st_ino,final.st_size,final.st_mtime_ns,final.st_ctime_ns))
        require(path.lstat().st_ino==actual.st_ino)
        return data
    finally:
        os.close(fd)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def wait_until(check,deadline,process=None):
    while time.monotonic()<deadline:
        if process is not None:
            require(process.poll() is None)
        value=check()
        require(time.monotonic()<deadline and (process is None or process.poll() is None))
        if value is not None:
            return value
        time.sleep(.025)
    raise ValueError("fixed actual witness deadline")


def frame(directory,name,deadline,process):
    require(re.fullmatch(r"[a-z-]+",name) is not None)
    def observed():
        file=directory/name
        if not file.exists() and not file.is_symlink():
            return None
        return regular(file,256)
    return wait_until(observed,deadline,process)


def signal(directory,name):
    require(name in ("locked-observer","retired-observer","deadline-observer","cleanup-observer"))
    target=directory/name
    temporary=directory/(name+".tmp")
    require(not target.exists() and not target.is_symlink())
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(b"ok\n")
    # The private directory has no hostile writers; exclusive temporary
    # creation and atomic publication prevent partial phase messages.
    os.rename(temporary,target)


def positive(raw,limit):
    require(re.fullmatch(rb"[1-9][0-9]{0,19}",raw) is not None)
    value=int(raw)
    require(0<value<=limit)
    return value


def locked_values(raw):
    match=re.fullmatch(rb"([1-9][0-9]{0,9}) ([1-9][0-9]{0,19}) ([1-9][0-9]{0,18}) ([1-9][0-9]{0,18})\n",raw)
    require(match is not None)
    pid=positive(match[1],2**31-1)
    # This fresh disposable cluster cannot have wrapped xid8; explicit
    # reject rather than confusing backend_xid (32-bit) with xid8.
    xid=positive(match[2],2**32-1)
    now=positive(match[3],2**63-1)
    expiry=positive(match[4],2**63-1)
    require(now<expiry and expiry-now<=600)
    return pid,xid,now,expiry


def locked_controls(raw):
    baseline=locked_values(raw)
    pid,xid,floor,expiry=baseline
    variants=(b"",raw[:-1],raw+raw,raw.replace(b"\n",b"\r\n"),
        f"0 {xid} {floor} {expiry}\n".encode(),f"0{pid} {xid} {floor} {expiry}\n".encode(),
        f"{pid} 4294967296 {floor} {expiry}\n".encode(),
        f"{pid} {xid} {floor} {floor}\n".encode(),f"{pid} {xid} {floor} {floor+601}\n".encode(),
        f"{pid} {xid} {floor} {expiry} 1\n".encode(),raw.replace(b" ",b"\t",1))
    require(len(variants)==len(set(variants))==11)
    for changed in variants:
        require(changed!=raw)
        try:
            locked_values(changed)
        except ValueError:
            pass
        else:
            raise ValueError("fixed corrupt lock-frame control accepted")
    require(locked_values(raw)==baseline)
    return 11


def integer_line(raw):
    require(re.fullmatch(rb"(?:0|[1-9][0-9]{0,18})\n",raw) is not None)
    value=int(raw)
    require(0<=value<=2**63-1)
    return value


def strict_admin(pg,cid,sql,db=DB,timeout=5):
    # Exact same reviewed bootstrap local socket, no TCP superuser access.
    require(db in (DB,"postgres"))
    actual=pg.command(["docker","exec","-i",cid,"psql","-X","-qAt","-w","-v","ON_ERROR_STOP=1",
        "-U",pg.ADMIN,"-d",db],stdin=sql.encode(),timeout=timeout)
    require(actual.stderr==b"")
    return actual.stdout


def query(pg,cid,sql):
    return strict_admin(pg,cid,sql)


def floor(pg,cid):
    return integer_line(query(pg,cid,
        "SELECT clock_floor_seconds FROM fang_session_store_a3.account_scope WHERE tenant_id=13 AND account_id=201;"))


def absent(pg,cid,pid):
    require(type(pid) is int and 0<pid<2**31)
    return query(pg,cid,f"SELECT count(*) FROM pg_catalog.pg_stat_activity WHERE pid={pid};")==b"0\n"


def zero_reader(pg,cid):
    return query(pg,cid,"SELECT count(*) FROM pg_catalog.pg_stat_activity WHERE datname='"+DB+
        "' AND usename='"+ROLE+"';")==b"0\n"


def zero_owner_and_reader(pg,cid):
    return query(pg,cid,"SELECT count(*) FROM pg_catalog.pg_stat_activity WHERE datname='"+DB+
        "' AND usename IN ('"+ROLE+"','"+pg.OWNER+"');")==b"0\n"


def retained_one(pg,cid):
    return query(pg,cid,"SELECT (SELECT count(*)=1 FROM fang_session_store_a3.session_digest WHERE tenant_id=13 AND account_id=201) AND "
        "(SELECT count(*)=1 FROM fang_session_store_a3.session_digest) AND "
        "(SELECT count(*)=1 FROM fang_session_store_a3.account_scope WHERE tenant_id=13 AND account_id=201 AND retained_count=1) AND "
        "(SELECT count(*)=1 FROM fang_session_store_a3.store_meta WHERE singleton=1 AND total_retained=1);")==b"t\n"


def locked_identity(pg,cid,pid,xid):
    # Same exact active backend/xid and granted shared maintenance lock;
    # all names fixed, no query text or raw contents returned.
    hi=LOCK_KEY>>32
    lo=LOCK_KEY&0xffffffff
    actual=query(pg,cid,f"""
SELECT count(*)=1 AND bool_and(a.pid={pid} AND a.backend_xid::text='{xid}' AND a.state='idle in transaction'
 AND EXISTS(SELECT 1 FROM pg_catalog.pg_locks l WHERE l.pid=a.pid AND l.locktype='transactionid'
  AND l.transactionid::text='{xid}' AND l.mode='ExclusiveLock' AND l.granted)
 AND EXISTS(SELECT 1 FROM pg_catalog.pg_locks l WHERE l.pid=a.pid AND l.locktype='advisory'
  AND l.classid={hi}::oid AND l.objid={lo}::oid AND l.objsubid=1 AND l.mode='ShareLock' AND l.granted))
FROM pg_catalog.pg_stat_activity a WHERE a.datname='{DB}' AND a.usename='{ROLE}';
""")
    require(actual in (b"t\n",b"f\n"))
    return actual


def actual_locked(pg,cid,pid,xid,mode):
    require(floor(pg,cid)==0 and retained_one(pg,cid) and locked_identity(pg,cid,pid,xid)==b"t\n")
    # Independently prove the particular account row is *actually* locked
    # by the sole identified native transaction, via real PG NOWAIT SQLSTATE.
    refusal=pg.command(["docker","exec","-i",cid,"psql","-X","-qAt","-w","-v","ON_ERROR_STOP=1",
        "-v","VERBOSITY=sqlstate","-U",pg.ADMIN,"-d",DB],stdin=(
        "SELECT account_id FROM fang_session_store_a3.account_scope WHERE tenant_id=13 AND account_id=201 FOR UPDATE NOWAIT;\n").encode(),
        timeout=5,ok=False)
    require(refusal.returncode==3 and refusal.stdout==b"" and refusal.stderr==b"ERROR:  55P03\n")
    require(query(pg,cid,f"SELECT count(*)=1 FROM pg_catalog.pg_stat_activity WHERE pid={pid} AND "
        f"datname='{DB}' AND usename='{ROLE}' AND backend_xid::text='{xid}' AND state='idle in transaction';")==b"t\n")


def kill(pg,cid,pid,xid,mode):
    require(mode in ("precommit-loss","commit-uncertain"))
    wanted="state='idle in transaction'" if mode=="precommit-loss" else "state='active' AND wait_event_type='IPC' AND wait_event='SyncRep' AND query='COMMIT'"
    require(query(pg,cid,f"SELECT count(*)=1 FROM pg_catalog.pg_stat_activity WHERE pid={pid} AND "
        f"datname='{DB}' AND usename='{ROLE}' AND backend_xid::text='{xid}' AND {wanted};")==b"t\n")
    # No arbitrary backend selection: this is the exact witness role/database
    # PID/XID after the preceding independent held/durable-wait observation.
    require(strict_admin(pg,cid,f"SELECT pg_catalog.pg_terminate_backend(pid,5000) FROM pg_catalog.pg_stat_activity WHERE pid={pid} "
        f"AND datname='{DB}' AND usename='{ROLE}' AND backend_xid::text='{xid}' AND {wanted};",timeout=8)==b"t\n")
    wait_until(lambda: True if absent(pg,cid,pid) else None,time.monotonic()+8)


def settings(pg,cid):
    raw=query(pg,cid,"SELECT name,setting,source FROM pg_catalog.pg_settings WHERE name IN "
        "('synchronous_commit','synchronous_standby_names') ORDER BY name;")
    return raw


def reloaded(pg,cid,wanted):
    return wait_until(lambda: True if settings(pg,cid)==wanted else None,time.monotonic()+12)


@contextlib.contextmanager
def sync_wait(pg,cid):
    # Fresh fixture only. PG17.6 xact.c 4cecf630, RecordTransactionCommit
    # flushes local WAL and transaction status before SyncRepWaitForLSN.
    # syncrep.c e6df5281, ProcDiePending shuts further output/no COMMIT ack.
    # At wait, procarray/locks can still hide committed row from observers;
    # verify the durable floor only after the actual backend exits.
    before=b"synchronous_commit|on|default\nsynchronous_standby_names||default\n"
    after=(b"synchronous_commit|local|configuration file\nsynchronous_standby_names|"+
           STANDBY.encode()+b"|configuration file\n")
    require(settings(pg,cid)==before and
            query(pg,cid,"SELECT count(*) FROM pg_catalog.pg_stat_replication;")==b"0\n" and
            query(pg,cid,"SELECT current_setting('fsync')='on' AND EXISTS(SELECT 1 FROM pg_catalog.pg_class c "
                "JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='fang_session_store_a3' "
                "AND c.relname='account_scope' AND c.relpersistence='p');")==b"t\n")
    changed=[]
    try:
        # Record intent before the command because lost command ack cannot
        # justify skipping reset. All commands are exact isolated fixture
        # cluster settings through existing bootstrap socket, no privileges
        # or production database changes.
        changed.append("synchronous_commit")
        require(strict_admin(pg,cid,"ALTER SYSTEM SET synchronous_commit = 'local';",db="postgres")==b"")
        changed.append("synchronous_standby_names")
        require(strict_admin(pg,cid,"ALTER SYSTEM SET synchronous_standby_names = '"+STANDBY+"';",db="postgres")==b"")
        require(strict_admin(pg,cid,"SELECT pg_catalog.pg_reload_conf();",db="postgres")==b"t\n")
        reloaded(pg,cid,after)
        require(query(pg,cid,"SELECT count(*) FROM pg_catalog.pg_stat_replication;")==b"0\n")
        yield
    finally:
        failed=False
        for name in reversed(changed):
            try:
                require(strict_admin(pg,cid,"ALTER SYSTEM RESET "+name+";",db="postgres")==b"")
            except Exception:
                failed=True
        try:
            require(strict_admin(pg,cid,"SELECT pg_catalog.pg_reload_conf();",db="postgres")==b"t\n")
            reloaded(pg,cid,before)
        except Exception:
            failed=True
        require(not failed)


def deadline_observer(pg,cid,directory,process,deadline):
    holder_frame=frame(directory,"blocked-holder",deadline,process)
    require(re.fullmatch(rb"[1-9][0-9]{0,9}\n",holder_frame) is not None)
    holder=positive(holder_frame[:-1],2**31-1)
    require(query(pg,cid,f"SELECT count(*)=1 FROM pg_catalog.pg_stat_activity WHERE pid={holder} "
        f"AND datname='{DB}' AND usename='{pg.OWNER}' AND state='idle in transaction';")==b"t\n")
    def blocked():
        value=query(pg,cid,f"""
SELECT a.pid,a.backend_xid::text FROM pg_catalog.pg_stat_activity a
WHERE a.datname='{DB}' AND a.usename='{ROLE}' AND a.wait_event_type='Lock'
 AND {holder}=ANY(pg_catalog.pg_blocking_pids(a.pid));
""")
        if value==b"":
            return None
        m=re.fullmatch(rb"([1-9][0-9]{0,9})\|([1-9][0-9]{0,9})\n",value)
        require(m is not None)
        return positive(m[1],2**31-1),positive(m[2],2**32-1)
    pid,xid=wait_until(blocked,deadline,process)
    require(pid!=holder)
    require(frame(directory,"deadline-returned",deadline,process)==b"ok\n")
    wait_until(lambda: True if absent(pg,cid,pid) and absent(pg,cid,holder) and zero_reader(pg,cid) else None,deadline,process)
    require(floor(pg,cid)==0 and retained_one(pg,cid))
    signal(directory,"deadline-observer")
    return {"actual_blocked_reader_pid":pid,"actual_holder_pid":holder,"actual_reader_xid":xid,
            "actual_floor_before_reuse":0,"actual_local_deadline_and_eventual_backend_absence":True,
            "server_cancellation_latency_claim":False}


def locked_observer(pg,cid,directory,process,mode,deadline):
    raw=frame(directory,"locked",deadline,process)
    pid,xid,final_floor,expiry=locked_values(raw)
    controls=locked_controls(raw)
    actual_locked(pg,cid,pid,xid,mode)
    # Actual independent observer wrong-identity controls, never terminate
    # or mutate another backend. Same actual locked row remains held.
    for wrong_pid,wrong_xid in ((pid+1 if pid<2**31-1 else pid-1,xid),
            (pid,xid+1 if xid<2**32-1 else xid-1)):
        require(locked_identity(pg,cid,wrong_pid,wrong_xid)==b"f\n")
    # A private transaction must still be logically eligible at the second
    # locked sample, before any post-commit phase delay.
    observed_clock=integer_line(query(pg,cid,"SELECT floor(extract(epoch from clock_timestamp()))::bigint;"))
    require(final_floor<=observed_clock<expiry)
    if mode=="precommit-loss":
        kill(pg,cid,pid,xid,mode)
        require(floor(pg,cid)==0)
    signal(directory,"locked-observer")
    if mode=="commit-uncertain":
        def sync():
            value=query(pg,cid,f"SELECT count(*)=1 FROM pg_catalog.pg_stat_activity WHERE pid={pid} "
                f"AND datname='{DB}' AND usename='{ROLE}' AND backend_xid::text='{xid}' "
                "AND state='active' AND wait_event_type='IPC' AND wait_event='SyncRep' AND query='COMMIT';")
            require(value in (b"t\n",b"f\n"))
            return True if value==b"t\n" else None
        wait_until(sync,deadline,process)
        kill(pg,cid,pid,xid,mode)
    terminal=("cancelled-before-commit" if mode=="precommit-cancel" else
              "commit-no-ack" if mode in ("precommit-loss","commit-uncertain") else "committed-retired")
    require(frame(directory,terminal,deadline,process)==b"ok\n")
    wait_until(lambda: True if absent(pg,cid,pid) and zero_reader(pg,cid) else None,deadline,process)
    expected=0 if mode in ("precommit-loss","precommit-cancel") else final_floor
    require(floor(pg,cid)==expected and retained_one(pg,cid))
    if mode in ("late-expiry","late-cancel"):
        require(integer_line(query(pg,cid,"SELECT floor(extract(epoch from clock_timestamp()))::bigint;"))<expiry)
    signal(directory,"retired-observer")
    return {"actual_locked_reader_pid":pid,"actual_locked_xid":xid,"actual_locked_second_floor":final_floor,"locked_frame_controls":controls,"wrong_actual_pid_xid_controls":2,
            "actual_expiry":expiry,"actual_row_lock_nowait_55P03":True,"actual_backend_absence":True,
            "observed_floor_after_backend_exit":expected,
            "actual_commit_ack":mode not in ("precommit-loss","precommit-cancel","commit-uncertain"),
            "actual_cancel_after_data_before_commit":mode=="precommit-cancel",
            "actual_sync_rep_wait_terminated":mode=="commit-uncertain",
            "actual_precommit_transport_kill":mode=="precommit-loss"}


def hosted(pg,cid,root,harness,identifier,capped):
    require(re.fullmatch(r"[0-9a-f]{16}",identifier) is not None)
    receipts=[]
    for mode in CASES:
        stage(mode)
        require(zero_reader(pg,cid))
        directory=root/("advanced-"+mode)
        directory.mkdir(mode=0o700)
        env={"PATH":"/usr/bin:/bin","HOME":str(root/"tool-home"),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8","TZ":"UTC",
             "FANG_A3_ADVANCED_CASE":mode,"FANG_A3_ADVANCED_PHASE_DIR":str(directory),
             "FANG_A3_ADVANCED_OWNER_FILE":str(root/"credentials"/(pg.OWNER+".password")),
             "FANG_A3_ADVANCED_READER_FILE":str(root/"credentials"/(ROLE+".password")),
             "FANG_A3_ADVANCED_CA":str(root/"certs"/"ca.pem")}
        # Original private exact disposable owner fixture has already
        # restored empty state. Synchronous replication config only wraps
        # one isolated case and restores before leaving even upon refusal.
        special=sync_wait(pg,cid) if mode=="commit-uncertain" else contextlib.nullcontext()
        with special:
            with (directory/"stdout").open("xb") as out,(directory/"stderr").open("xb") as err:
                proc=subprocess.Popen([str(harness),identifier],cwd=directory,env=env,
                    stdin=subprocess.DEVNULL,stdout=out,stderr=err,preexec_fn=capped)
                try:
                    deadline=time.monotonic()+50
                    evidence=(deadline_observer(pg,cid,directory,proc,deadline) if mode=="local-deadline"
                              else locked_observer(pg,cid,directory,proc,mode,deadline))
                    require(frame(directory,"action-finished",deadline,proc)==b"ok\n")
                    wait_until(lambda: True if zero_reader(pg,cid) else None,deadline,proc)
                    post_floor=floor(pg,cid)
                    require(retained_one(pg,cid) and (post_floor>0 if mode=="local-deadline" else
                        post_floor==evidence["observed_floor_after_backend_exit"]))
                    evidence["independent_post_action_floor"]=post_floor
                    evidence["independent_retained_count_unchanged"]=True
                    signal(directory,"cleanup-observer")
                    code=proc.wait(timeout=max(1,deadline-time.monotonic()))
                    require(code==50 and (directory/"stdout").stat().st_size==0 and
                            (directory/"stderr").stat().st_size==0 and regular(directory/"restored",3)==b"ok\n")
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=10)
        actual_names={"stdout","stderr","restored","action-finished","cleanup-observer"}
        if mode=="local-deadline":
            actual_names.update(("blocked-holder","deadline-returned","deadline-observer"))
        else:
            actual_names.update(("locked","locked-observer","retired-observer",
                "cancelled-before-commit" if mode=="precommit-cancel" else
                "commit-no-ack" if mode in ("precommit-loss","commit-uncertain") else "committed-retired"))
        wait_until(lambda: True if zero_owner_and_reader(pg,cid) else None,time.monotonic()+8)
        require({x.name for x in directory.iterdir()}==actual_names)
        require(query(pg,cid,"SELECT (SELECT count(*) FROM public.users)=0 AND "
            "(SELECT count(*) FROM public.store)=0 AND "
            "(SELECT count(*) FROM fang_session_store_a3.account_scope)=0 AND "
            "(SELECT count(*) FROM fang_session_store_a3.session_digest)=0 AND "
            "(SELECT count(*) FROM fang_atuin_protected_auth_v2.user_binding)=0 AND "
            "(SELECT count(*)=1 FROM fang_session_store_a3.store_meta WHERE singleton=1 AND total_retained=0) AS empty;")==b"t\n")
        receipts.append({"case":mode,"actual_direct_exit":50,"actual_native_stdout_bytes":0,
            "actual_native_stderr_bytes":0,"actual_empty_after":True,"actual_native_capacity_one_reuse":True,**evidence})
    require(tuple(x["case"] for x in receipts)==CASES)
    return receipts
