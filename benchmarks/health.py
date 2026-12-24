"""Matched isolated health calibration, never full Atuin service performance."""
import argparse
import http.client
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
import time

BODY = b'{"status":"healthy"}'
TICKS = os.sysconf("SC_CLK_TCK")
REFERENCE = "18.29.0"
def proc_metrics(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    rss = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith(("VmRSS:", "VmHWM:")):
            key, value, _ = line.split()
            rss[key[:-1]] = int(value)
    return dict(cpu_ticks=int(fields[11])+int(fields[12]), rss_kib=rss["VmRSS"], hwm_kib=rss["VmHWM"])

def queue():
    lines = subprocess.check_output(["ss","-H","-ltn","sport = :8888"], text=True).splitlines()
    if len(lines) != 1:
        raise RuntimeError(f"expected exactly one benchmark listener, found {len(lines)}")
    fields = lines[0].split()
    if fields[0] != "LISTEN" or fields[3] != "127.0.0.1:8888":
        raise RuntimeError(f"unexpected listener: {lines[0]}")
    return int(fields[2])

def health():
    connection = http.client.HTTPConnection("127.0.0.1",8888,timeout=1)
    try:
        connection.request("GET","/healthz",headers={"Connection":"close"})
        reply=connection.getresponse()
        return (reply.status == 200 and reply.read() == BODY
            and reply.getheader("Content-Type") == "application/json"
            and reply.getheader("Atuin-Version") == REFERENCE
            and reply.getheader("X-Clacks-Overhead") == "GNU Terry Pratchett, Kris Nova")
    finally:
        connection.close()

def await_health(proc):
    until=time.monotonic()+15
    while time.monotonic()<until:
        if proc.poll() is not None: raise RuntimeError("server exited before health")
        try:
            if health(): return
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(.1)
    raise RuntimeError("server health witness did not match")

def pin(cpus, command):
    return ["taskset","-c",",".join(map(str,cpus)),*map(str,command)]

def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)

def start(framework, args, server_cpus, temporary, log, backlog):
    env={k:v for k,v in os.environ.items() if not k.startswith(("ATUIN_", "FANG_ATUIN_"))}
    if framework=="atuin":
        config=temporary/"config"; config.mkdir()
        (config/"server.toml").write_text(
            'host = "127.0.0.1"\nport = 8888\nopen_registration = false\n'
            f'db_uri = "sqlite://{temporary}/db.sqlite3"\n[metrics]\nenable = false\n')
        env.update(ATUIN_HOME=str(temporary/"home"),ATUIN_CONFIG_DIR=str(config),TOKIO_WORKER_THREADS="2",RUST_LOG="warn")
        command=[args.upstream,"start","--host","127.0.0.1","--port","8888"]
    else:
        env["FANG_ATUIN_LISTEN_BACKLOG"]=str(backlog)
        command=[args.fang]
    return subprocess.Popen(pin(server_cpus,command),env=env,stdout=log,stderr=subprocess.STDOUT)

def percentile99(values):
    ordered=sorted(values)
    return ordered[math.ceil(.99*len(ordered))-1] if ordered else None

def evaluate(raw,code,clients,per_client,batch,rate,client_cores,backlog,observed_after):
    expected=clients*per_client
    times=raw.get("latency_ns",[])
    elapsed=raw.get("elapsed_ns",0)
    achieved=len(times)*1e9/elapsed if elapsed>0 else None
    cpu_ns=raw.get("cpu_ns",0)
    cpu_fraction=cpu_ns/(elapsed*client_cores) if elapsed>0 else None
    expected_conns = clients*math.ceil(per_client/batch) if rate==0 else sum(
        1 + math.ceil(max(0,per_client-(batch-i*batch//clients))/batch)
        for i in range(clients))
    late=raw.get("late_ns",[]); blocked=raw.get("blocked_ns",[]); dial=raw.get("dial_ns",[])
    late_p99=percentile99(late); blocked_p99=percentile99(blocked); dial_p99=percentile99(dial)
    latency_p99=percentile99(times)
    arrays_complete=(not rate or (len(late)==len(blocked)==len(dial)==expected
        and all(x>=0 for values in (late,blocked,dial) for x in values)))
    complete=bool(code==0 and raw.get("errors")==[] and len(times)==expected
        and all(x>=0 for x in times) and elapsed>0 and observed_after==backlog
        and raw.get("connections")==expected_conns and arrays_complete)
    # Require the attained rate within +/-5% of the target; retain both
    # observed duration and offered duration even in incomplete samples.
    offered_duration_ns=expected*1e9/rate if rate else None
    rate_matched=(achieved is not None and .95<=achieved/rate<=1.05) if rate else None
    tick=1e9/rate if rate else None
    client_limited=bool(not cpu_ns or cpu_fraction is None or cpu_fraction>=.90
        or (rate and (late_p99 is None or late_p99>tick)))
    overloaded=bool(rate and (not rate_matched or blocked_p99 is None or blocked_p99>tick))
    valid=complete and not client_limited and not overloaded
    return dict(validated_requests=len(times),error_count=len(raw.get("errors",[])),
        expected_connections=expected_conns,actual_connections=raw.get("connections"),
        complete=complete,client_limited=client_limited,overloaded=overloaded,valid_for_comparison=valid,
        client_cpu_fraction=cpu_fraction,client_late_p99_ns=late_p99,client_blocked_p99_ns=blocked_p99,
        client_dial_p99_ns=dial_p99,offered_duration_ns=offered_duration_ns,elapsed_ns=elapsed,
        rate_matched=rate_matched,observed_rps=achieved,
        observed_p99_ms=latency_p99/1e6 if latency_p99 is not None else None,
        rps=achieved if valid else None,p99_ms=latency_p99/1e6 if valid else None)

def text_bytes(data):
    if data is None: return b""
    return data.encode("utf-8",errors="replace") if isinstance(data,str) else data

def measure(args,framework,server_cpus,client_cpus,scenario,repeat,backlog,out):
    clients,batch,rate=scenario
    per_client=4096//clients if rate==0 else 250
    expected=clients*per_client
    name=f"{repeat}-{framework}-{clients}-{batch}-{rate}"
    summary=dict(framework=framework,repeat=repeat,clients=clients,batch=batch,offered_rate=rate,
        expected_requests=expected,validated_requests=0,error_count=None,complete=False,
        valid_for_comparison=False,rps=None,p99_ms=None,observed_rps=None,observed_p99_ms=None,
        client_limited=None,overloaded=None,attempts=[])
    proc=None
    with tempfile.TemporaryDirectory(prefix="fang-atuin-") as temp, (out/f"{name}.log").open("w") as log:
        try:
            proc=start(framework,args,server_cpus,Path(temp),log,backlog)
            summary["phase"]="readiness"
            await_health(proc)
            observed=queue()
            summary["backlog"]=observed
            if observed!=backlog: raise RuntimeError(f"unequal effective backlog: {observed} != {backlog}")
            env=dict(os.environ,GOMAXPROCS=str(len(client_cpus)))
            def load(phase,requests,request_rate):
                cmd=pin(client_cpus,[args.client,"-port","8888","-workload","atuin-health",
                    "-clients",clients,"-requests",requests,"-batch",batch,"-rate",request_rate])
                stdout=out/f"{name}-{phase}.stdout"; stderr=out/f"{name}-{phase}.stderr"
                attempt=dict(phase=phase,command=cmd,expected_requests=clients*requests,
                    stdout=stdout.name,stderr=stderr.name,returncode=None,timed_out=False)
                summary["attempts"].append(attempt)
                stdout.touch(); stderr.touch()
                begin=time.monotonic_ns()
                try:
                    p=subprocess.run(cmd,env=env,capture_output=True,timeout=120)
                    attempt["returncode"]=p.returncode
                    stdout.write_bytes(p.stdout); stderr.write_bytes(p.stderr)
                except subprocess.TimeoutExpired as failure:
                    attempt["timed_out"]=True
                    stdout.write_bytes(text_bytes(failure.stdout)); stderr.write_bytes(text_bytes(failure.stderr))
                    raise RuntimeError(f"{phase} client timed out; partial stdout/stderr retained") from failure
                finally:
                    attempt["elapsed_wall_ns"]=time.monotonic_ns()-begin
                try:
                    raw=json.loads(stdout.read_bytes())
                    if not isinstance(raw,dict): raise ValueError("JSON object required")
                except ValueError as failure:
                    raise RuntimeError(f"{phase} client did not emit complete JSON; stdout/stderr retained") from failure
                (out/f"{name}-{phase}.json").write_text(json.dumps(raw,indent=2))
                return p.returncode,raw
            summary["phase"]="warmup"
            code,warm=load("warmup",8,0)
            if code!=0 or warm["errors"] or len(warm["latency_ns"])!=clients*8:
                raise RuntimeError(f"warmup protocol check failed: {warm['errors']}")
            summary["phase"]="measurement"
            before=proc_metrics(proc.pid)
            summary["before"]=before
            code,raw=load("measurement",per_client,rate)
            summary["raw"]=raw
            # Preserve observed metrics from any valid JSON even before the
            # after-state checks (a failed server need not have proc counters).
            summary.update(evaluate(raw,code,clients,per_client,batch,rate,len(client_cpus),backlog,None))
            after=proc_metrics(proc.pid)
            summary["after"]=after
            observed_after=queue()
            summary["backlog_after"]=observed_after
            summary.update(evaluate(raw,code,clients,per_client,batch,rate,len(client_cpus),backlog,observed_after))
            valid=summary["valid_for_comparison"]
            summary.update(server_cpu_us_per_request=(after["cpu_ticks"]-before["cpu_ticks"])*1e6/TICKS/summary["validated_requests"] if valid else None,
                server_rss_before_kib=before["rss_kib"],server_rss_after_kib=after["rss_kib"],server_peak_since_start_kib=after["hwm_kib"])
            summary["phase"]="completed"
        except Exception as failure:
            summary.update(complete=False,valid_for_comparison=False,rps=None,p99_ms=None,
                failure=f"{type(failure).__name__}: {failure}")
        finally:
            if proc is not None:
                try:
                    stop(proc)
                except Exception as failure:
                    summary.update(complete=False,valid_for_comparison=False,rps=None,p99_ms=None,
                        cleanup_failure=f"{type(failure).__name__}: {failure}")
            (out/f"{name}.json").write_text(json.dumps(summary,indent=2))
    return summary

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--fang",required=True,type=Path)
    parser.add_argument("--upstream",required=True,type=Path)
    parser.add_argument("--client",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    args.fang=args.fang.resolve(); args.upstream=args.upstream.resolve(); args.client=args.client.resolve()
    out=args.output; out.mkdir(parents=True,exist_ok=True)
    cpus=sorted(os.sched_getaffinity(0))
    if len(cpus)<4: raise RuntimeError("calibration requires at least four vCPU")
    server_cpus,client_cpus=cpus[:2],cpus[2:4]
    report=dict(scope="health calibration only; upstream SQLite initialized, Fang has no DB; no DB operation",
        reference=REFERENCE,fang_commit=os.environ.get("EXPECTED_HEAD"),runner=dict(zip(("sysname","nodename","release","version","machine"),os.uname())),
        server_cpus=server_cpus,client_cpus=client_cpus,effective_backlog=None,
        cpu_info=Path("/proc/cpuinfo").read_text(),clock_ticks=TICKS,samples=[])
    # Measure upstream's effective accept queue before selecting Fang's explicit queue.
    try:
        with tempfile.TemporaryDirectory(prefix="atuin-queue-") as temp, (out/"upstream-queue.log").open("w") as log:
            proc=start("atuin",args,server_cpus,Path(temp),log,0)
            try:
                await_health(proc); backlog=queue()
                if not 1<=backlog<=4096: raise RuntimeError("unsupported effective backlog")
            finally: stop(proc)
    except Exception as failure:
        report["calibration_failure"]=f"{type(failure).__name__}: {failure}"
        (out/"summary.json").write_text(json.dumps(report,indent=2))
        raise
    report["effective_backlog"]=backlog
    (out/"summary.json").write_text(json.dumps(report,indent=2))
    scenarios=[(c,b,0) for c in (1,16,64) for b in (1,64)]+[(16,64,2000)]
    plan=[(repeat,s) for repeat in range(3) for s in scenarios]
    random.Random(1776).shuffle(plan)
    for n,(repeat,scenario) in enumerate(plan):
        names=("atuin","fang") if n%2==0 else ("fang","atuin")
        for framework in names:
            result=measure(args,framework,server_cpus,client_cpus,scenario,repeat,backlog,out)
            report["samples"].append({k:v for k,v in result.items() if k!="raw"})
            (out/"summary.json").write_text(json.dumps(report,indent=2))
    if not all(s["complete"] for s in report["samples"]):
        raise SystemExit("one or more protocol/connection samples failed; inspect raw results")

if __name__=="__main__": main()
