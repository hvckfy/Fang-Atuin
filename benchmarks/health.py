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

def measure(args,framework,server_cpus,client_cpus,scenario,repeat,backlog,out):
    clients,batch,rate=scenario
    per_client=4096//clients if rate==0 else 250
    expected=clients*per_client
    name=f"{repeat}-{framework}-{clients}-{batch}-{rate}"
    with tempfile.TemporaryDirectory(prefix="fang-atuin-") as temp, (out/f"{name}.log").open("w") as log:
        proc=start(framework,args,server_cpus,Path(temp),log,backlog)
        try:
            await_health(proc)
            observed=queue()
            if observed!=backlog: raise RuntimeError(f"unequal effective backlog: {observed} != {backlog}")
            env=dict(os.environ,GOMAXPROCS=str(len(client_cpus)))
            def load(requests,rate):
                cmd=pin(client_cpus,[args.client,"-port","8888","-workload","atuin-health",
                    "-clients",clients,"-requests",requests,"-batch",batch,"-rate",rate])
                p=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=120)
                if not p.stdout: raise RuntimeError(f"load generator emitted no result: {p.stderr}")
                return p.returncode,json.loads(p.stdout)
            # Same small closed-loop warm-up; exclude it from CPU/latency measurement.
            code,warm=load(8,0)
            if code!=0 or warm["errors"] or len(warm["latency_ns"])!=clients*8:
                raise RuntimeError(f"warmup protocol check failed: {warm['errors']}")
            before=proc_metrics(proc.pid)
            code,raw=load(per_client,rate)
            after=proc_metrics(proc.pid)
            observed_after=queue()
            times=sorted(raw["latency_ns"])
            # This conservative CPU signal is not proof of no client limitation.
            cpu_ns=raw.get("cpu_ns",0); elapsed=raw["elapsed_ns"]
            client_fraction=cpu_ns/(elapsed*len(client_cpus)) if elapsed>0 else None
            expected_conns = clients*math.ceil(per_client/batch) if rate==0 else sum(
                1 + math.ceil(max(0,per_client-(batch-i*batch//clients))/batch)
                for i in range(clients))
            late_values = sorted(raw.get("late_ns",[]))
            late_p99_ns = late_values[math.ceil(.99*len(late_values))-1] if late_values else None
            complete=(code==0 and not raw["errors"] and len(times)==expected
                and elapsed>0 and observed_after==backlog
                and raw["connections"]==expected_conns and (not rate or len(late_values)==expected))
            client_limited=bool(not cpu_ns or client_fraction is None or client_fraction>=.90
                or (rate and (late_p99_ns is None or late_p99_ns > 1e9/rate)))
            valid=complete and not client_limited
            p99=times[math.ceil(.99*len(times))-1]/1e6 if times else None
            summary=dict(framework=framework,repeat=repeat,clients=clients,batch=batch,offered_rate=rate,
                expected_requests=expected,validated_requests=len(times),error_count=len(raw["errors"]),
                complete=complete,client_limited=client_limited,valid_for_comparison=valid,
                client_cpu_fraction=client_fraction,client_late_p99_ns=late_p99_ns,backlog=observed,backlog_after=observed_after,
                rps=len(times)*1e9/elapsed if valid else None,p99_ms=p99 if valid else None,
                server_cpu_us_per_request=(after["cpu_ticks"]-before["cpu_ticks"])*1e6/TICKS/len(times) if valid else None,
                server_rss_before_kib=before["rss_kib"],server_rss_after_kib=after["rss_kib"],
                server_peak_since_start_kib=after["hwm_kib"],before=before,after=after,raw=raw)
            (out/f"{name}.json").write_text(json.dumps(summary,indent=2))
            return summary
        finally:
            stop(proc)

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
    # Measure upstream's effective accept queue before selecting Fang's explicit queue.
    with tempfile.TemporaryDirectory(prefix="atuin-queue-") as temp, (out/"upstream-queue.log").open("w") as log:
        proc=start("atuin",args,server_cpus,Path(temp),log,0)
        try:
            await_health(proc); backlog=queue()
            if not 1<=backlog<=4096: raise RuntimeError("unsupported effective backlog")
        finally: stop(proc)
    report=dict(scope="health calibration only; upstream SQLite initialized, Fang has no DB; no DB operation",
        reference=REFERENCE,fang_commit=os.environ.get("EXPECTED_HEAD"),runner=dict(zip(("sysname","nodename","release","version","machine"),os.uname())),
        server_cpus=server_cpus,client_cpus=client_cpus,effective_backlog=backlog,
        cpu_info=Path("/proc/cpuinfo").read_text(),clock_ticks=TICKS,samples=[])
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
