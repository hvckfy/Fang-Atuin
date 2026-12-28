#!/usr/bin/env python3
"""Actual stock-only synthetic authenticated client reference; never a Fang benchmark."""
import argparse
import base64
import binascii
import collections
import contextlib
import hashlib
import io
import http.client
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import sqlite3
import stat
import subprocess
import tarfile
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import uuid

VERSION="18.29.0"
UPSTREAM="d57805f70157da858c3d7fb6644315cc7720f1dc"
ARCHIVES={
    "atuin":"5cfb3fdd75cbc5ca17c3d709381d67fc2dcc83f34234c957264dad0a15d3cca6",
    "atuin-server":"ed0031df2c4b641b9b172c92fdcb46fa03a2abb330024d910b3f9805f4fe0b45",
}
PG_IMAGE="postgres:17.6-bookworm@sha256:f3bd19c606e442c3d7bdfa8002e03fe260a1023351e0ea4598032022b68dd6e3"
PG_NAME="fang-atuin-stock-client-pg"
ADMIN="fang_stock_fixture_admin"
PG_OWNER="fang_stock_fixture_owner"
DB="fang_atuin_stock_client_ci"
PG_PORT=15439
HOST="127.0.0.1"
LIMIT=1024*1024
COUNT=201
CAPS={"sh.atuin.server/capabilities":{"version":1},
      "sh.atuin.server/records.page_size":{"version":1,"page_size":100}}
SYNTHETIC_COMMANDS=[f"echo fang_fixture_{i:03d}" for i in range(COUNT)]


class Refused(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise Refused(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def unique(rows):
    result={}
    for k,v in rows:
        need(k not in result,"duplicate JSON key")
        result[k]=v
    return result


def decode(raw):
    return json.loads(raw.decode("utf-8",errors="strict"),object_pairs_hook=unique)


def regular(path,maximum):
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and not path.is_symlink() and 0<info.st_size<=maximum,
         "unexpected private file")
    return path.read_bytes()


def command(args,*,env=None,cwd=None,stdin=None,timeout=60,ok=True):
    # All arguments and input are fixed or generated synthetic. Never emit
    # subprocess diagnostics, argv, HTTP bytes, credentials or raw stderr.
    p=subprocess.run(args,env=env,cwd=cwd,input=stdin,stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE,timeout=timeout,check=False)
    need(type(p.returncode) is int and len(p.stdout)<=16*LIMIT and len(p.stderr)<=16*LIMIT,
         "bounded subprocess evidence refused")
    if ok:
        need(p.returncode==0,"stock/disposable subprocess refused")
    return p


def executable(archive,name,directory):
    raw=regular(archive,64*LIMIT)
    need(sha(raw)==ARCHIVES[name],"official stock archive digest mismatch")
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as packed:
        members=[m for m in packed.getmembers() if Path(m.name).name==name]
        need(len(members)==1 and members[0].isfile() and 0<members[0].size<=128*LIMIT
             and not Path(members[0].name).is_absolute() and ".." not in Path(members[0].name).parts,
             "unsafe stock binary archive member")
        with packed.extractfile(members[0]) as member:
            data=member.read(128*LIMIT+1)
        need(len(data)==members[0].size and data.startswith(b"\x7fELF\x02\x01"),"wrong stock ELF")
    binary=directory/name
    with binary.open("xb") as file:file.write(data)
    binary.chmod(0o700)
    env={"PATH":"/usr/bin:/bin","HOME":str(directory),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8"}
    version=command([str(binary),"-V"],env=env,cwd=directory,timeout=10)
    need(re.fullmatch(re.escape(name.encode())+rb" 18\.29\.0\s*",version.stdout) is not None,
         "stock short version differs")
    return binary,{"archive_sha256":sha(raw),"executable_sha256":sha(data),"bytes":len(data),"version":VERSION}


def pg_identity(cid):
    need(re.fullmatch(r"[a-f0-9]{64}",cid) is not None,"wrong disposable PG identifier")
    info=decode(command(["docker","inspect",cid]).stdout)
    need(type(info) is list and len(info)==1,"wrong disposable PG roster")
    item=info[0]
    need(item["Id"]==cid and item["Name"]=="/"+PG_NAME and item["Config"]["Image"]==PG_IMAGE
         and item["State"]["Running"] is True
         and item["NetworkSettings"]["Ports"]["5432/tcp"]==[{"HostIp":HOST,"HostPort":str(PG_PORT)}],
         "detached or non-loopback disposable PG")
    return item["Id"]


def pg(cid,sql,db=DB):
    # Only the exact disposable container and fixed local admin socket.
    return command(["docker","exec","-i",cid,"psql","-X","-qAt","-v","ON_ERROR_STOP=1",
                    "-U",ADMIN,"-d",db],stdin=sql.encode(),timeout=30).stdout


def prepare_pg(cid,password):
    pg_identity(cid)
    need(re.fullmatch(rb"[a-f0-9]{64}",password) is not None,"wrong synthetic DB password")
    need(pg(cid,"SHOW server_version_num;","postgres")==b"170006\n","wrong PG17.6")
    need(pg(cid,"SHOW password_encryption;","postgres")==b"scram-sha-256\n","wrong stock PG password encryption")
    need(pg(cid,"CREATE ROLE "+PG_OWNER+" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '"+password.decode("ascii")+"';","postgres")==b"",
         "disposable stock DB owner setup refused")
    need(pg(cid,"CREATE DATABASE "+DB+" OWNER "+PG_OWNER+";","postgres")==b"","disposable stock DB setup refused")
    # Only boolean observations, not the role verifier or HBA contents.
    need(pg(cid,"SELECT r.rolcanlogin AND NOT r.rolsuper AND NOT r.rolcreatedb AND NOT r.rolcreaterole "
                "AND NOT r.rolreplication AND NOT r.rolbypassrls AND r.rolpassword LIKE 'SCRAM-SHA-256$%' "
                "AND d.datdba=r.oid FROM pg_catalog.pg_authid r CROSS JOIN pg_catalog.pg_database d "
                "WHERE r.rolname='"+PG_OWNER+"' AND d.datname='"+DB+"';","postgres")==b"t\n",
         "wrong disposable stock DB owner or SCRAM verifier")
    need(pg(cid,"SELECT count(*)>0 AND bool_and(auth_method='scram-sha-256' AND error IS NULL) "
                "AND bool_or('all'=ANY(database) AND 'all'=ANY(user_name)) "
                "FROM pg_catalog.pg_hba_file_rules WHERE type LIKE 'host%';","postgres")==b"t\n",
         "wrong disposable stock PG TCP HBA")


def pg_counts(cid):
    raw=pg(cid,"SELECT (SELECT count(*) FROM public.users),(SELECT count(*) FROM public.sessions),"
               "(SELECT count(*) FROM public.history),(SELECT count(*) FROM public.store);")
    need(re.fullmatch(rb"[0-9]+\|[0-9]+\|[0-9]+\|[0-9]+\n",raw) is not None,"wrong stock count shape")
    return dict(zip(("users","sessions","history","store"),map(int,raw.strip().split(b"|"))))


def pg_users(cid):
    raw=pg(cid,"SELECT id||'|'||username FROM public.users ORDER BY username;")
    rows=[line.split(b"|") for line in raw.splitlines()]
    need(len(rows)==2 and all(len(r)==2 and re.fullmatch(rb"[1-9][0-9]*",r[0]) for r in rows)
         and [r[1] for r in rows]==[b"fangci-a",b"fangci-c"],"wrong actual stock synthetic account roster")
    return {r[1].decode("ascii"):int(r[0]) for r in rows}


def pg_session_binding(cid,users,issued):
    # Compare synthetic token hashes privately, never retain a token/hash in the receipt.
    raw=pg(cid,"SELECT user_id||'|'||pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(token,'UTF8')),'hex') "
               "FROM public.sessions ORDER BY user_id;")
    rows=[line.split(b"|") for line in raw.splitlines()]
    need(len(rows)==2 and all(len(r)==2 and re.fullmatch(rb"[1-9][0-9]*",r[0]) and
                              re.fullmatch(rb"[a-f0-9]{64}",r[1]) for r in rows),
         "wrong actual stock stored session shape")
    need({int(r[0]):r[1].decode("ascii") for r in rows}==
         {users["fangci-a"]:sha(issued["a"].encode("ascii")),users["fangci-c"]:sha(issued["c"].encode("ascii"))}
         and issued["a"]==issued["b"]!=issued["c"],"wrong actual stock stored session association")


def pg_state(cid):
    # Private actual row IDs + encrypted rows; retain only a digest/count.
    raw=pg(cid,"SELECT pg_catalog.json_build_array(id::text,client_id::text,host::text,idx,timestamp,version,tag,data,cek,user_id)::text "
               "FROM public.store ORDER BY user_id,host,tag,idx;")
    rows=[decode(x) for x in raw.splitlines()]
    need(len(rows)<=COUNT and all(type(x) is list and len(x)==10 for x in rows),"wrong stock DB record roster")
    return rows


def pg_tls(cid):
    raw=pg(cid,"SELECT count(*) FILTER(WHERE s.ssl IS TRUE),count(*) FILTER(WHERE s.ssl IS NOT TRUE) "
               "FROM pg_catalog.pg_stat_activity a JOIN pg_catalog.pg_stat_ssl s USING(pid) "
               "WHERE a.datname='"+DB+"' AND a.usename='"+PG_OWNER+"' AND a.client_addr IS NOT NULL;")
    need(re.fullmatch(rb"[1-9][0-9]*\|0\n",raw) is not None,"stock PG TLS observation absent")
    return int(raw.split(b"|")[0])


def blocked_headers():
    return {"connection","keep-alive","proxy-connection","transfer-encoding","te","trailer","upgrade",
            "proxy-authenticate","proxy-authorization"}


ROUTES={"GET":{"/api/v0/capabilities","/api/v0/me","/api/v0/record","/api/v0/record/next",
               "/user/fangci-a","/user/fangci-c"},
        "POST":{"/register","/login","/api/v0/record"}}
SYNC_PHASES={"a-sync","b-sync","c-sync","a-repeat","b-repeat"}
KEY_PHASES={"b-sync","a-repeat","b-repeat"}
ACTORS={"login-b":"b","a-sync":"a","b-sync":"b","c-sync":"c",
        "a-repeat":"a","b-repeat":"b","c-isolation":"c","replay":"a"}


def is_caps(event):
    return event["method"]=="GET" and event["route"]=="/api/v0/capabilities"


def capability_doc(payload,status,content_types,contents,available,etags):
    # The pinned stock endpoint emits this immutable public document
    # directly, not an ETag/conditional response or an inferred default.
    need(status==200 and content_types==["application/json"] and contents==[str(len(payload))]
         and not available and not etags,"wrong actual stock capabilities response metadata")
    obj=decode(payload)
    need(type(obj) is dict and set(obj)=={"version","capabilities"}
         and type(obj["version"]) is str and re.fullmatch(r"[a-f0-9]{16}",obj["version"])
         and type(obj["capabilities"]) is dict and set(obj["capabilities"])==set(CAPS),
         "wrong actual stock capability envelope")
    for name,expected in CAPS.items():
        value=obj["capabilities"][name]
        need(type(value) is dict and set(value)==set(expected)
             and all(type(value[k]) is int and value[k]==expected[k] for k in expected),
             "wrong actual stock capability version/page size")
    return obj["version"]


def is_index(event):
    return event["method"]=="GET" and event["route"]=="/api/v0/record"


def is_probe(event):
    return event["method"]=="GET" and event["route"]=="/api/v0/record/next" and (
        event["start"],event["requested"],event["count"])==(0,1,1)


def race_read(event):
    # Only a successfully validated complete upstream read. The pinned
    # eager future can be aborted when the foreground check overwrites it.
    return event["status"]==200 and ((event["phase"] in SYNC_PHASES and is_index(event))
                                    or (event["phase"] in KEY_PHASES and is_probe(event))
                                    or (event["phase"]=="login-b" and is_caps(event)
                                        and event["capability_validated"] is True))


def index_tail(payload,series,phase):
    obj=decode(payload)
    need(type(obj) is dict and set(obj)=={"hosts"} and type(obj["hosts"]) is dict,
         "wrong actual stock record index")
    hosts=obj["hosts"]
    if not hosts:return None
    need(series is not None and phase in {"a-sync",*KEY_PHASES} and len(hosts)==1,
         "unexpected stock index tenant or series")
    host,tags=next(iter(hosts.items()))
    need(str(uuid.UUID(host))==series[0] and type(tags) is dict and set(tags)=={series[1]}
         and type(tags[series[1]]) is int and tags[series[1]] in (99,199,200),
         "wrong actual stock index tail")
    tail=tags[series[1]]
    need(phase=="a-sync" or tail==COUNT-1,"wrong converged stock index tail")
    return tail


def page_plan(events):
    # Reject malformed observer records before deriving matched counts.
    for e in events:
        need(set(e)=={"phase","method","route","status","request_bytes","response_bytes","start","requested","count",
                     "delivery","index_tail","known_capability","capability_validated"}
             and type(e["known_capability"]) is bool and type(e["capability_validated"]) is bool
             and e["capability_validated"]==is_caps(e)
             and (not is_caps(e) or (e["status"]==200 and not e["known_capability"]))
             and type(e["status"]) is int and 100<=e["status"]<=599
             and all(type(e[k]) is int and 0<=e[k]<=LIMIT for k in ("request_bytes","response_bytes"))
             and e["delivery"] in ("forwarded","disconnected_after_validation")
             and (e["delivery"]=="forwarded" or race_read(e)),
             "wrong bounded observer event")
        if e["method"]=="POST" and e["route"]=="/api/v0/record":
            need(type(e["start"]) is int and 0<=e["start"]<COUNT and e["requested"] is None
                 and type(e["count"]) is int and 1<=e["count"]<=100
                 and e["start"]+e["count"]<=COUNT and e["index_tail"] is None
                 and e["known_capability"],"wrong POST observer page/current capability")
        elif e["method"]=="GET" and e["route"]=="/api/v0/record/next":
            need(type(e["start"]) is int and 0<=e["start"]<COUNT and type(e["requested"]) is int
                 and 1<=e["requested"]<=100 and type(e["count"]) is int and 0<=e["count"]<=e["requested"]
                 and e["index_tail"] is None
                 and (e["phase"]!="b-sync" or is_probe(e) or e["known_capability"]),
                 "wrong GET observer page/current capability")
        else:
            need(e["start"] is e["requested"] is e["count"] is None,"unexpected non-page counters")
            tail=e["index_tail"]
            need(tail is None or (is_index(e) and type(tail) is int and tail in (99,199,200)),
                 "unexpected index counter")
    posts=[(e["start"],e["count"]) for e in events if e["method"]=="POST" and e["route"]=="/api/v0/record"]
    gets=sorted((e["start"],e["requested"],e["count"]) for e in events
                if e["method"]=="GET" and e["route"]=="/api/v0/record/next" and not is_probe(e))
    need(all(e["status"]==200 for e in events if e["route"] in ("/api/v0/record","/api/v0/record/next")),
         "stock record HTTP operation refused")
    return posts,gets


def check_pages(events,phase,posts,gets):
    rows=[e for e in events if e["phase"]==phase]
    need(page_plan(rows)==(posts,sorted(gets)),"wrong actual stock record page plan")
    caps=[e for e in rows if is_caps(e)]
    caps_forwarded=sum(e["delivery"]=="forwarded" for e in caps)
    if phase in SYNC_PHASES:
        need(len(caps)==caps_forwarded==1,"missing/duplicate/undelivered active stock capability document")
    elif phase=="login-b":
        need(len(caps)<=1,"duplicate eager stock login capability request")
    else:
        need(not caps,"unexpected stock capability request")
    probes=[e for e in rows if is_probe(e)]
    forwarded=sum(e["delivery"]=="forwarded" for e in probes)
    need((1<=len(probes)<=2 and forwarded>=1) if phase in KEY_PHASES else not probes,
         "wrong actual stock key-check probe count/delivery")
    indices=[e for e in rows if is_index(e)]
    index_forwarded=sum(e["delivery"]=="forwarded" for e in indices)
    expected_tail=COUNT-1 if phase in KEY_PHASES else None
    if phase in SYNC_PHASES or phase=="login-b":
        need((1<=len(indices)<=2 if phase in SYNC_PHASES else len(indices)==1)
             and any(e["delivery"]=="forwarded" and e["index_tail"]==expected_tail for e in indices)
             and all(e["index_tail"]==expected_tail or phase=="a-sync" for e in indices),
             "wrong actual stock index count/delivery")
    else:
        need(not indices,"unexpected stock index request")
    return {"posts":posts,"next":[list(x) for x in sorted(gets)],
            "capability_reads":{"upstream_validated":len(caps),"forwarded":caps_forwarded},
            "current_token_data_pages":sum(e["known_capability"] for e in rows if
                  (e["method"]=="POST" and e["route"]=="/api/v0/record") or
                  (e["method"]=="GET" and e["route"]=="/api/v0/record/next" and not is_probe(e))),
            "key_probes":{"upstream_validated":len(probes),"forwarded":forwarded},
            "index_reads":{"upstream_validated":len(indices),"forwarded":index_forwarded},
            "http_requests":len(rows),"method_route_counts":dict(collections.Counter(e["method"]+" "+e["route"] for e in rows)),
            "record_request_bytes":sum(e["request_bytes"] for e in rows if e["route"]=="/api/v0/record"),
            "record_upstream_response_bytes":sum(e["response_bytes"] for e in rows if e["route"]=="/api/v0/record/next"),
            "record_forwarded_response_bytes":sum(e["response_bytes"] for e in rows if e["route"]=="/api/v0/record/next"
                                                  and e["delivery"]=="forwarded")}


class Recorder:
    def __init__(self):
        self.lock=threading.Lock()
        self.phase="initial"
        self.events=[]
        self.active={}
        self.listener=None
        self.failed=False
        self.replay=None
        self.tenant_headers=None
        self.issued={}
        self.series=None
        self.records=None
        self.capability_token=None
        self.capability_body=None
        self.capability_phases=set()

    def move(self,phase):
        # The child has exited; settle both accepted sockets and the
        # listener accept queue before crossing the phase boundary. This
        # is a correctness witness, not a timed benchmark.
        deadline=time.monotonic()+3
        quiet=None
        while time.monotonic()<deadline:
            with self.lock:
                need(not self.failed,"failed stock observer")
                pending=self.listener is not None and bool(select.select([self.listener],[],[],0)[0])
                if not self.active and not pending:
                    now=time.monotonic()
                    if quiet is not None and now-quiet>=.05:
                        self.phase=phase
                        return
                    if quiet is None:quiet=now
                else:
                    quiet=None
            time.sleep(.01)
        raise Refused("unfinished stock observer")

    def phase_for(self,request):
        with self.lock:
            need(request in self.active and not self.active[request][1],"untracked or duplicate stock socket")
            return self.active[request][0]

    def admit_auth_result(self,phase,route,token):
        actor={"register-a":"a","register-c":"c","login-b":"b"}.get(phase)
        need(actor is not None and route==("/login" if actor=="b" else "/register")
             and re.fullmatch(r"[A-Za-z0-9_-]{32}",token) is not None,"wrong stock issued token association")
        with self.lock:
            need(actor not in self.issued,"duplicate stock auth response")
            # Establish association before forwarding the validated auth
            # response; the very next stock request can arrive immediately.
            self.issued[actor]=token

    def authenticate(self,phase,method,route,auth):
        if route in ("/register","/login","/user/fangci-a","/user/fangci-c"):
            need(auth is None and ((phase=="login-b" and method=="POST" and route=="/login")
                 or (phase in ("register-a","register-c") and
                     ((method=="POST" and route=="/register") or (method=="GET" and route=="/user/fangci-"+phase[-1])))),
                 "wrong stock public auth phase")
            return
        actor=ACTORS.get(phase)
        with self.lock:
            need(actor is not None and actor in self.issued
                 and auth=="Token "+self.issued[actor]
                 and (method!="POST" or phase in ("a-sync","replay"))
                 and (route!="/api/v0/record/next" or phase in {*KEY_PHASES,"c-isolation"}),
                 "wrong stock issued token or operation on actual request")

    def admit_capability(self,phase,token,payload):
        need(phase in {*SYNC_PHASES,"login-b"},"wrong stock capability observation phase")
        with self.lock:
            need(phase not in self.capability_phases
                 and (self.capability_token is None or
                      (self.capability_token==token and self.capability_body==payload)),
                 "duplicate or changed immutable stock capability document")
            self.capability_token,self.capability_body=token,payload
            self.capability_phases.add(phase)

    def known_capability(self,phase,route,known,enforce,conditional):
        need(len(known)<=1 and not enforce and not conditional,"wrong stock capability request headers")
        if not known:return False
        with self.lock:
            need(route!="/api/v0/capabilities" and type(known[0]) is str
                 and re.fullmatch(r"[a-f0-9]{16}",known[0]) is not None
                 and known[0]==self.capability_token
                 and (phase in self.capability_phases or phase in ("replay","c-isolation")),
                 "wrong or not-yet-observed stock known capability token")
        return True

    def finish(self,request,event,auth,body,headers):
        with self.lock:
            need(request in self.active and not self.active[request][1],"wrong stock response socket lifetime")
            self.active[request][1]=True
            if event is None:
                self.failed=True
                return
            self.events.append(event)
            who=event["phase"]
            if event["route"]=="/api/v0/record" and event["method"]=="POST" and who=="a-sync" and event["count"]==100 and self.replay is None:
                need(event["start"]==0 and auth=="Token "+self.issued["a"],"missing synthetic first stock page")
                # Private memory only; never included in the receipt.
                self.replay=(body,headers)
            if who=="c-sync" and is_index(event) and event["delivery"]=="forwarded" and self.tenant_headers is None:
                need(auth=="Token "+self.issued["c"],"missing synthetic tenant control header")
                self.tenant_headers=headers

    def end(self,request):
        with self.lock:
            entry=self.active.pop(request,None)
            if entry is None or not entry[1]:self.failed=True


class Proxy(http.server.ThreadingHTTPServer):
    daemon_threads=False
    block_on_close=True
    allow_reuse_address=False

    def __init__(self,upstream,recorder):
        self.upstream=upstream
        self.recorder=recorder
        super().__init__((HOST,0),Handler)
        recorder.listener=self.socket

    def get_request(self):
        # Bind the phase in the actual accept operation, before any worker
        # parses HTTP. The phase transition holds the same lock.
        with self.recorder.lock:
            request,address=super().get_request()
            self.recorder.active[request]=[self.recorder.phase,False]
            return request,address

    def process_request(self,request,address):
        try:super().process_request(request,address)
        except BaseException:
            self.recorder.end(request)
            raise

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.recorder.end(request)

    def handle_error(self,request,address):
        # Do not let generic server logging print paths or credentials.
        with self.recorder.lock:self.recorder.failed=True


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*args):pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def forward(self):
        recorder=self.server.recorder
        phase=recorder.phase_for(self.request)
        event=auth=None
        body=b""
        headers=[]
        try:
            url=urlsplit(self.path)
            need(not url.scheme and not url.netloc and not url.fragment and url.path in ROUTES.get(self.command,set()),
                 "unexpected stock route")
            need(self.headers.get("Transfer-Encoding") is None,"unexpected stock request framing")
            lengths=self.headers.get_all("Content-Length",[])
            need(len(lengths)<=1 and (not lengths or re.fullmatch(r"[0-9]+",lengths[0])),
                 "unexpected stock request length")
            count=int(lengths[0]) if lengths else 0
            need(0<=count<=LIMIT and (self.command!="POST" or count>0),"outside common fixture request ceiling")
            body=self.rfile.read(count)
            need(len(body)==count,"incomplete stock request")
            headers=[(k,v) for k,v in self.headers.raw_items() if k.lower() not in blocked_headers()]
            need(len(self.headers.get_all("Authorization",[]))<=1,"ambiguous stock Authorization")
            auth=self.headers.get("Authorization")
            recorder.authenticate(phase,self.command,url.path,auth)
            known=recorder.known_capability(phase,url.path,self.headers.get_all("X-Atuin-Capabilities-Known",[]),
                 self.headers.get_all("X-Atuin-Capabilities-Enforce",[]),
                 self.headers.get_all("If-None-Match",[])+self.headers.get_all("If-Modified-Since",[]))
            upstream=http.client.HTTPConnection(HOST,self.server.upstream,timeout=15)
            try:
                upstream.putrequest(self.command,self.path,skip_host=True,skip_accept_encoding=True)
                for k,v in headers:upstream.putheader(k,v)
                upstream.putheader("Connection","close")
                upstream.endheaders(body)
                response=upstream.getresponse()
                status=response.status
                response_headers=response.getheaders()
                payload=response.read(LIMIT+1)
                need(len(payload)<=LIMIT,"outside common fixture response ceiling")
                values=lambda field:[v for k,v in response_headers if k.lower()==field]
                need(values("atuin-version")==[VERSION]
                     and values("x-clacks-overhead")==["GNU Terry Pratchett, Kris Nova"]
                     and not values("x-atuin-capabilities-available") and not values("etag"),
                     "wrong actual stock outer response metadata/current capability")
                if url.path=="/api/v0/capabilities":
                    token=capability_doc(payload,status,values("content-type"),values("content-length"),
                                         values("x-atuin-capabilities-available"),values("etag"))
                    recorder.admit_capability(phase,token,payload)
                if url.path in ("/register","/login") and self.command=="POST":
                    result=decode(payload)
                    need(status==200 and values("content-type")==["application/json"]
                         and type(result) is dict and re.fullmatch(r"[A-Za-z0-9_-]{32}",result.get("session",""))
                         and result.get("auth")=="cli" and result.get("user_id") is None,
                         "wrong actual stock synthetic auth response")
                    recorder.admit_auth_result(phase,url.path,result["session"])
                if url.path in ("/user/fangci-a","/user/fangci-c") and self.command=="GET":
                    need(status==404 and values("content-type")==["application/json"]
                         and decode(payload)=={"reason":"user not found"},"wrong stock username lookup response")
            finally:
                upstream.close()
            event={"phase":phase,"method":self.command,"route":url.path,"status":status,
                   "request_bytes":len(body),"response_bytes":len(payload),"start":None,"requested":None,"count":None,
                   "delivery":"forwarded","index_tail":None,"known_capability":known,
                   "capability_validated":url.path=="/api/v0/capabilities"}
            if self.command=="POST" and url.path=="/api/v0/record":
                rows=decode(body)
                need(status==200 and type(rows) is list and 0<len(rows)<=100 and recorder.records is not None
                     and known,
                     "wrong actual stock POST page")
                compact=[wire_record(r) for r in rows]
                start=compact[0][2]
                need(start+len(compact)<=COUNT and compact==recorder.records[start:start+len(compact)],
                     "wrong actual stock POST encrypted row/order")
                event.update(start=start,count=len(rows))
            if is_index(event):
                need(status==200 and values("content-type")==["application/json"],"wrong actual stock index response")
                event["index_tail"]=index_tail(payload,recorder.series,phase)
            if self.command=="GET" and url.path=="/api/v0/record/next":
                q=parse_qs(url.query,keep_blank_values=True,strict_parsing=True)
                need(set(q)=={"host","tag","start","count"} and all(len(v)==1 for v in q.values())
                     and re.fullmatch(r"[0-9]+",q["start"][0]) and re.fullmatch(r"[0-9]+",q["count"][0]),
                     "wrong actual stock next-page query")
                start,requested=int(q["start"][0]),int(q["count"][0])
                need(0<=start<=COUNT and 1<=requested<=100 and recorder.series is not None
                     and (str(uuid.UUID(q["host"][0])),q["tag"][0])==recorder.series,
                     "wrong bounded stock next-page selection")
                rows=decode(payload)
                need(status==200 and values("content-type")==["application/json"] and type(rows) is list
                     and len(rows)<=requested and recorder.records is not None,
                     "wrong actual stock next-page response")
                compact=[wire_record(r) for r in rows]
                expected=[] if phase=="c-isolation" else recorder.records[start:start+requested]
                need(compact==expected,"wrong actual stock next-page encrypted row/order")
                event.update(start=start,requested=requested,count=len(rows))
                need(phase!="b-sync" or is_probe(event) or known,
                     "stock full download page used no current capability token")
            try:
                self.send_response_only(status)
                for k,v in response_headers:
                    if k.lower() not in blocked_headers()|{"content-length"}:self.send_header(k,v)
                self.send_header("Content-Length",str(len(payload)))
                self.send_header("Connection","close")
                self.end_headers()
                self.wfile.write(payload)
            except (BrokenPipeError,ConnectionResetError):
                # The foreground check can supersede an eager read. Accept
                # only a disconnect AFTER the exact complete upstream read
                # and all payload/auth/metadata checks. Never allow canceled
                # POSTs, sync pages, explicit replay/tenant control or timeouts.
                # Login's separately eager capability read is also scoped:
                # only one completely validated immutable document, if any.
                need(race_read(event),"unexpected stock response disconnect")
                event["delivery"]="disconnected_after_validation"
            self.close_connection=True
        except Exception as error:
            # Only fixed phase/operation labels, status and source location.
            # Do not log request data, response payloads or exception text.
            if getattr(recorder, "candidate_trace", False):
                at = error.__traceback__
                print("Candidate observer", phase, self.command if self.command in ROUTES else "other",
                      locals().get("status", "no-response"), type(error).__name__, at.tb_lineno, flush=True)
            event=None
            self.close_connection=True
        finally:
            try:recorder.finish(self.request,event,auth,body,headers)
            except Exception:
                with recorder.lock:recorder.failed=True

    do_GET=forward
    do_POST=forward


def wire64(raw,prefix):
    return prefix+base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def compact64(value,prefix,minimum,maximum):
    need(type(value) is str and value.startswith(prefix) and len(value)<=32768,
         "wrong bounded encrypted wire prefix")
    encoded=value[len(prefix):]
    need(re.fullmatch(r"[A-Za-z0-9_-]+",encoded) is not None,"noncanonical encrypted base64url")
    try:
        raw=base64.b64decode(encoded+"="*((-len(encoded))%4),altchars=b"-_",validate=True)
    except (ValueError,binascii.Error):raise Refused("wrong encrypted base64url length") from None
    need(minimum<=len(raw)<=maximum and wire64(raw,prefix)==value,"wrong encrypted wire round trip")
    return raw


def compact_encrypted(data,cek):
    # Pinned stock EncryptedBytes has exact PASETO payload and 96+33 CEK
    # bytes; the serde JSON envelope itself must also round-trip exactly.
    raw=compact64(data,"v4.local.",65,32768)
    need(type(cek) is str and cek.isascii() and len(cek)<=8192,"wrong compact stock CEK text")
    value=decode(cek.encode("ascii"))
    need(type(value) is dict and list(value)==["wpk","kid"],"noncanonical stock CEK fields")
    wpk=compact64(value["wpk"],"k4.local-wrap.pie.",96,96)
    kid=compact64(value["kid"],"k4.lid.",33,33)
    canonical_cek=json.dumps({"wpk":wire64(wpk,"k4.local-wrap.pie."),
                              "kid":wire64(kid,"k4.lid.")},separators=(",",":"))
    need(cek==canonical_cek,"wrong stock CEK JSON round trip")
    return raw,wpk+kid


def record_fields(fields):
    need(type(fields) is list and len(fields)==8 and all(type(fields[i]) is str for i in (0,1,4,5))
         and type(fields[2]) is int and 0<=fields[2]<COUNT and type(fields[3]) is int and fields[3]>0
         and 0<len(fields[4].encode("utf-8"))<=1024 and fields[5]=="history",
         "wrong private stock encrypted record fields")
    return [str(uuid.UUID(fields[0])),str(uuid.UUID(fields[1])),*fields[2:]]


def wire_record(record):
    need(type(record) is dict and set(record)=={"id","idx","host","timestamp","version","tag","data"}
         and type(record["host"]) is dict and set(record["host"])=={"id","name"} and record["host"]["name"]==""
         and type(record["data"]) is dict and set(record["data"])=={"data","content_encryption_key"},
         "wrong actual stock record wire fields")
    raw,cek=compact_encrypted(record["data"]["data"],record["data"]["content_encryption_key"])
    return record_fields([record["id"],record["host"]["id"],record["idx"],record["timestamp"],
                          record["version"],record["tag"],raw,cek])


def compact_pg_record(row):
    need(type(row) is list and len(row)==8,"wrong stock PG row projection")
    raw,cek=compact_encrypted(row[6],row[7])
    return record_fields([*row[:6],raw,cek])


def compact_digest(rows):
    # Hex is only an internal canonical digest input, never a retained row.
    return sha(canonical([[*r[:6],r[6].hex(),r[7].hex()] for r in rows]))


def local_records(profile):
    path=profile["records"]
    need(path.is_file() and not path.is_symlink(),"missing private client record DB")
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3)) as db:
        db.execute("PRAGMA query_only=ON")
        rows=[record_fields(list(row)) for row in db.execute("SELECT id,host,idx,timestamp,version,tag,data,cek FROM store ORDER BY host,tag,idx")]
    # Fresh pinned stock history stores non-plaintext data and CEK as BLOB,
    # never as legacy UTF-8 TEXT. Compare actual bytes, not a surrogate.
    need(len(rows)<=COUNT and all(type(r[6]) is bytes and 65<=len(r[6])<=32768
                                  and type(r[7]) is bytes and len(r[7])==129 for r in rows),
         "outside bounded compact stock SQLite BLOB rows")
    return rows


def device_id(profile):
    path=profile["meta"]
    need(path.is_file() and not path.is_symlink(),"missing private client meta DB")
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3)) as db:
        db.execute("PRAGMA query_only=ON")
        rows=db.execute("SELECT value FROM meta WHERE key='host_id'").fetchall()
    need(len(rows)==1 and len(rows[0])==1,"wrong actual stock device identity")
    value=uuid.UUID(rows[0][0])
    need(value.int>0,"invalid stock device identity")
    return str(value)


def local_history(profile):
    path=profile["history"]
    need(path.is_file() and not path.is_symlink(),"missing private client history DB")
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3)) as db:
        db.execute("PRAGMA query_only=ON")
        return [r[0] for r in db.execute("SELECT command FROM history ORDER BY command")]


def private_profile(root,actor,port):
    directory=root/actor
    directory.mkdir(mode=0o700)
    home,config,data,atuin=(directory/x for x in ("home","config","data","atuin"))
    for d in (home,config,data,atuin):d.mkdir(mode=0o700)
    paths={name:data/file for name,file in (("history","history.db"),("records","records.db"),("key","key"),("meta","meta.db"))}
    env={"PATH":"/usr/bin:/bin","HOME":str(home),"ATUIN_HOME":str(atuin),"ATUIN_CONFIG_DIR":str(config),
         "XDG_CONFIG_HOME":str(config),"XDG_DATA_HOME":str(data),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
         "RUST_LOG":"off","ATUIN_SESSION":str(uuid.uuid4()),"TOKIO_WORKER_THREADS":"2"}
    config_bytes=("auto_sync = false\nupdate_check = false\nsync_protocol = \"legacy\"\n"
                  f"sync_address = \"http://{HOST}:{port}\"\n"
                  f"data_dir = {json.dumps(str(data))}\ndb_path = {json.dumps(str(paths['history']))}\n"
                  f"record_store_path = {json.dumps(str(paths['records']))}\nkey_path = {json.dumps(str(paths['key']))}\n"
                  f"[meta]\ndb_path = {json.dumps(str(paths['meta']))}\n[sync]\nmode = \"full\"\n"
                  f"[daemon]\nenabled = false\nautostart = false\nsystemd_socket = false\nsync_frequency = \"0\"\n"
                   f"socket_path = {json.dumps(str(directory/'daemon.sock'))}\n"
                   f"pidfile_path = {json.dumps(str(directory/'daemon.pid'))}\n")
    (config/"config.toml").write_text(config_bytes,encoding="utf-8")
    (config/"config.toml").chmod(0o600)
    return {**paths,"cwd":directory,"env":env,"socket":directory/"daemon.sock","pidfile":directory/"daemon.pid"}


def client(binary,profile,*words,password=None,key=None):
    env=dict(profile["env"])
    if key is not None:env["ATUIN_ENCRYPTION_KEY"]=key
    result=command([str(binary),*words],env=env,cwd=profile["cwd"],stdin=password if password is not None else b"",timeout=60)
    need(all(not profile[k].exists() and not profile[k].is_symlink() for k in ("socket","pidfile")),
         "unexpected stock daemon socket or pidfile")
    return result.stdout


def listener_rows(port):
    return command(["ss","-H","-ltnp",f"sport = :{port}"],timeout=5).stdout.decode("utf-8").splitlines()


def listener_owned(server,port,allow_absent=False):
    need(server.poll() is None,"stock server terminated")
    rows=listener_rows(port)
    if not rows and allow_absent:return False
    need(len(rows)==1 and rows[0].split()[0]=="LISTEN"
         and rows[0].split()[3]==f"{HOST}:{port}"
         and re.search(r"\bpid="+str(server.pid)+r",",rows[0]) is not None,
         "unexpected stock server listener owner or address")
    return True


def choose_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as server:
        server.bind((HOST,0))
        port=server.getsockname()[1]
    need(not listener_rows(port),"allocated stock listener port already occupied")
    return port


def wait_ready(server,port):
    until=time.monotonic()+60
    while time.monotonic()<until:
        if not listener_owned(server,port,allow_absent=True):
            time.sleep(.1);continue
        try:
            with contextlib.closing(http.client.HTTPConnection(HOST,port,timeout=1)) as c:
                c.request("GET","/healthz");reply=c.getresponse();reply.read(4096)
                if reply.status==200:return
        except (OSError,http.client.HTTPException):
            time.sleep(.1)
    raise Refused("stock server readiness timed out")


def stop_server(server):
    if server.poll() is None:
        server.terminate()
        try: rc=server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill();server.wait(timeout=5);raise Refused("stock server did not stop gracefully") from None
        need(rc==0,"stock server returned shutdown error")
    else:
        raise Refused("stock server exited before cleanup")


def stock_oracle(binary,server_binary,root,cid,password,ca):
    prepare_pg(cid,password)
    port=choose_port()
    config=root/"server-config";home=root/"server-home"
    config.mkdir(mode=0o700);home.mkdir(mode=0o700)
    # Pinned SQLx stock client: explicit verify-full (no fallback); assert
    # actual TLS sessions below. All contents remain synthetic/private.
    db_uri=(f"postgres://{PG_OWNER}@localhost:{PG_PORT}/{DB}?"
            +urlencode({"sslmode":"verify-full","sslrootcert":str(ca)}))
    (config/"server.toml").write_text(f'host = "{HOST}"\nport = {port}\npath = ""\nopen_registration = true\n'
                                     f'db_uri = {json.dumps(db_uri)}\ndb_password_file = {json.dumps(str(root/"service-password"))}\n'
                                      '[metrics]\nenable = false\n',encoding="utf-8")
    (config/"server.toml").chmod(0o600)
    env={"PATH":"/usr/bin:/bin","HOME":str(home),"ATUIN_HOME":str(home),"ATUIN_CONFIG_DIR":str(config),
         "XDG_CONFIG_HOME":str(config),"XDG_DATA_HOME":str(home),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8",
         "RUST_LOG":"off","TOKIO_WORKER_THREADS":"2"}
    recorder=Recorder()
    summary=None
    with (root/"stock-server.log").open("xb") as log:
        proc=subprocess.Popen([str(server_binary),"start","--host",HOST,"--port",str(port)],
                              cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            wait_ready(proc,port)
            need(pg_counts(cid)=={"users":0,"sessions":0,"history":0,"store":0},"stock database not empty")
            proxy=Proxy(port,recorder)
            thread=threading.Thread(target=proxy.serve_forever,daemon=True);thread.start()
            try:
                profiles={actor:private_profile(root,actor,proxy.server_port) for actor in ("a","b","c")}
                a,b,c=(profiles[x] for x in ("a","b","c"))
                pw_a=secrets.token_hex(24).encode();pw_c=secrets.token_hex(24).encode()
                recorder.move("register-a")
                client(binary,a,"register","--username","fangci-a","--email","a@example.invalid","--password","-",password=pw_a)
                recorder.move("a-key")
                key_raw=client(binary,a,"key","--base64").strip()
                need(re.fullmatch(rb"[A-Za-z0-9+/]+={0,2}",key_raw) is not None and len(key_raw)<=256,
                     "wrong private stock key encoding")
                recorder.move("login-b")
                client(binary,b,"login","--username","fangci-a","--password","-",password=pw_a,key=key_raw.decode("ascii"))
                recorder.move("register-c")
                client(binary,c,"register","--username","fangci-c","--email","c@example.invalid","--password","-",password=pw_c)
                for profile in profiles.values():
                    need(local_records(profile)==[] and local_history(profile)==[],"stock client did not start empty")
                for actor in ("a","c"):
                    calls=[(x["method"],x["route"],x["status"]) for x in recorder.events if x["phase"]=="register-"+actor]
                    need(calls==[("GET","/user/fangci-"+actor,404),("POST","/register",200)],
                         "wrong actual stock register HTTP sequence")
                login=[x for x in recorder.events if x["phase"]=="login-b" and x["route"]=="/login"]
                need(len(login)==1 and login[0]["method"]=="POST" and login[0]["status"]==200,
                     "wrong actual stock legacy login HTTP sequence")
                check_pages(recorder.events,"login-b",[],[])
                need(set(recorder.issued)=={"a","b","c"} and recorder.issued["a"]==recorder.issued["b"]!=recorder.issued["c"],
                     "wrong actual stock issued token relation")
                users=pg_users(cid)
                pg_session_binding(cid,users,recorder.issued)
                need(pg_counts(cid)=={"users":2,"sessions":2,"history":0,"store":0},"wrong initial synthetic stock auth state")
                recorder.move("seed")
                for command_text in SYNTHETIC_COMMANDS:
                    history_id=client(binary,a,"history","start","--",command_text).decode("ascii").strip()
                    need(uuid.UUID(history_id).int>0,"wrong actual stock history identity")
                    client(binary,a,"history","end",history_id,"--exit","0","--duration","1000000")
                recorder.move("seed-complete")
                need(not any(e["phase"] in ("initial","a-key","seed","seed-complete") for e in recorder.events),
                     "unexpected stock background network before sync")
                ar=local_records(a)
                need(len(ar)==COUNT and len({(x[1],x[5]) for x in ar})==1 and [x[2] for x in ar]==list(range(COUNT))
                     and local_history(a)==SYNTHETIC_COMMANDS and ar[0][1]==device_id(a),
                     "wrong actual encrypted stock seed roster")
                recorder.series=(ar[0][1],ar[0][5])
                recorder.records=ar
                recorder.move("a-sync")
                client(binary,a,"sync")
                recorder.move("b-sync")
                client(binary,b,"sync")
                recorder.move("c-sync")
                client(binary,c,"sync")
                recorder.move("a-repeat")
                before_repeats=pg_state(cid)
                client(binary,a,"sync")
                recorder.move("b-repeat")
                client(binary,b,"sync")
                recorder.move("c-isolation")
                before_tenant=pg_state(cid)
                need(before_tenant==before_repeats,"converged stock repeats changed exact PG state")
                need(recorder.tenant_headers is not None,"missing real C stock token/HTTP header witness")
                target="/api/v0/record/next?"+urlencode({"host":recorder.series[0],"tag":recorder.series[1],
                                                       "start":0,"count":100})
                with contextlib.closing(http.client.HTTPConnection(HOST,proxy.server_port,timeout=15)) as conn:
                    conn.putrequest("GET",target,skip_host=True,skip_accept_encoding=True)
                    for k,v in recorder.tenant_headers:conn.putheader(k,v)
                    conn.putheader("Connection","close");conn.endheaders()
                    reply=conn.getresponse();payload=reply.read(LIMIT+1)
                    need(reply.status==200 and len(payload)<=LIMIT and decode(payload)==[],
                         "explicit separate-tenant stock page exposed A data")
                recorder.move("replay")
                need(pg_state(cid)==before_tenant,"explicit separate-tenant stock page changed PG state")
                need(local_records(a)==ar and local_history(a)==SYNTHETIC_COMMANDS
                     and local_records(b)==ar and local_history(b)==SYNTHETIC_COMMANDS
                     and local_records(c)==[] and local_history(c)==[],"stock two-device sync or tenant mismatch")
                need(len({device_id(p) for p in profiles.values()})==3,"stock devices were not independently initialized")
                need(pg_users(cid)==users,"stock synthetic account identity changed")
                pg_session_binding(cid,users,recorder.issued)
                original=pg_state(cid)
                need(len(original)==COUNT and len({x[0] for x in original})==COUNT
                     and {x[9] for x in original}=={users["fangci-a"]} and users["fangci-a"]!=users["fangci-c"]
                     and [compact_pg_record(x[1:9]) for x in original]==ar,"wrong actual stock PG record/identity state")
                need(recorder.replay is not None,"missing private stock replay source")
                body,headers=recorder.replay
                for _ in range(2):
                    with contextlib.closing(http.client.HTTPConnection(HOST,proxy.server_port,timeout=15)) as conn:
                        conn.putrequest("POST","/api/v0/record",skip_host=True,skip_accept_encoding=True)
                        for k,v in headers:conn.putheader(k,v)
                        conn.putheader("Connection","close");conn.endheaders(body)
                        reply=conn.getresponse();reply.read(LIMIT+1)
                        need(reply.status==200,"explicit stock replay refused")
                    need(pg_state(cid)==original,"stock replay changed exact row or internal ID")
                recorder.move("complete")
                need(all(e["status"]==200 or (e["status"]==404 and e["route"] in ("/user/fangci-a","/user/fangci-c"))
                         for e in recorder.events),
                     "unexpected stock HTTP status outside known discovery cases")
                need(not recorder.failed and pg_counts(cid)=={"users":2,"sessions":2,"history":0,"store":COUNT},
                     "wrong final stock record state")
                pg_session_binding(cid,users,recorder.issued)
                pages={"login-b":check_pages(recorder.events,"login-b",[],[]),
                       "a-sync":check_pages(recorder.events,"a-sync",[(0,100),(100,100),(200,1)],[]),
                       "b-sync":check_pages(recorder.events,"b-sync",[],[(0,100,100),(100,100,100),(200,1,1)]),
                       "c-sync":check_pages(recorder.events,"c-sync",[],[]),
                       "a-repeat":check_pages(recorder.events,"a-repeat",[],[]),
                       "b-repeat":check_pages(recorder.events,"b-repeat",[],[]),
                       "c-isolation":check_pages(recorder.events,"c-isolation",[],[(0,100,0)]),
                       "replay":check_pages(recorder.events,"replay",[(0,100),(0,100)],[])}
                need(recorder.capability_phases==SYNC_PHASES or recorder.capability_phases==SYNC_PHASES|{"login-b"},
                     "wrong actual stock capability phase roster")
                need(recorder.capability_token is not None and recorder.capability_body is not None,
                     "missing actual stock capability document")
                summary={"scope":"stock original client/server PG synthetic only; no Fang parity or benchmark",
                         "public_capability_version":recorder.capability_token,
                         "public_capability_document_sha256":sha(recorder.capability_body),
                         "advertised_stock_capabilities":CAPS,
                         "record_count":COUNT,"pages":pages,"device_rows":[COUNT,COUNT,0],
                         "same_stock_token":True,"separate_tenant_token":True,"actual_stored_session_binding":True,
                         "explicit_cross_tenant_page_empty":True,"distinct_device_ids":3,
                         "actual_register_requests":4,"actual_login_posts":1,"outer_metadata_checked":True,
                         "phase_http_counts":dict(collections.Counter(e["phase"] for e in recorder.events)),
                         "exact_compact_encrypted_records_digest":compact_digest(ar),
                         "exact_pg_rows_with_internal_ids_digest":sha(canonical(original)),
                         "repeat_pg_state_unchanged":True,"replay_state_unchanged":True,"background_seed_requests":0,
                         "observed_stock_pg_tls_connections":pg_tls(cid),"stock_pg_scram_owner_and_hba":True,
                         "count_profile":100,"document_limit":LIMIT}
                recorder.issued.clear();recorder.replay=None;recorder.tenant_headers=None;recorder.records=None
            finally:
                proxy.shutdown();proxy.server_close();thread.join(timeout=10)
                need(not thread.is_alive(),"stock observer cleanup failed")
        finally:
            stop_server(proc)
            need(not listener_rows(port),"stock server listener survived shutdown")
    need(summary is not None,"stock reference incomplete")
    return summary


def controls():
    def e(method,start=None,requested=None,count=None,*,phase="b-sync",delivery="forwarded",
          index=False,tail=None,caps=False,known=False):
        route="/api/v0/capabilities" if caps else "/api/v0/record" if index or method=="POST" else "/api/v0/record/next"
        return {"phase":phase,"method":method,"route":route,
                "status":200,"request_bytes":1,"response_bytes":1,"start":start,"requested":requested,"count":count,
                "delivery":delivery,"index_tail":tail,"known_capability":known,"capability_validated":caps}
    def rejected(action):
        try:action()
        except ValueError:pass
        else:raise Refused("corrupt stock observer control accepted")
    index=e("GET",index=True,tail=200)
    probe=e("GET",0,1,1)
    caps=e("GET",caps=True)
    pages=[e("GET",0,100,100,known=True),e("GET",100,100,100,known=True),e("GET",200,1,1,known=True)]
    good=[caps,index,probe,*pages]
    exact_pages=[(0,100,100),(100,100,100),(200,1,1)]
    check=lambda rows:check_pages(rows,"b-sync",[],exact_pages)
    check(good)
    check([caps,index,index,probe,probe,*pages])
    cancelled=lambda row:{**row,"delivery":"disconnected_after_validation"}
    observed=check([caps,index,cancelled(index),probe,cancelled(probe),*pages])
    need(observed["key_probes"]=={"upstream_validated":2,"forwarded":1}
         and observed["index_reads"]=={"upstream_validated":2,"forwarded":1}
         and observed["capability_reads"]=={"upstream_validated":1,"forwarded":1}
         and observed["current_token_data_pages"]==3,
         "wrong duplicate eager read receipt")
    for bad in ([caps,index,*pages],[caps,probe,*pages],good+[probe,probe],good+[index,index],
                [caps,index,cancelled(probe),*pages],[caps,cancelled(index),probe,*pages],
                [caps,index,probe,cancelled(pages[0]),*pages[1:]],
                good+[e("POST",start=0,count=1,known=True)],
                good+[cancelled(e("POST",start=0,count=1,known=True))],
                [caps,index,{**probe,"count":True},*pages],[caps,index,{**probe,"requested":0},*pages],
                [caps,{**index,"index_tail":99},probe,*pages],good+[pages[-1]],good[:-1],
                [caps,index,{**probe,"status":500},*pages],good[1:],good+[caps],
                [cancelled(caps),*good[1:]],[{**caps,"status":304},*good[1:]],
                [{**caps,"capability_validated":False},*good[1:]],
                [caps,index,probe,{**pages[0],"known_capability":False},*pages[1:]]):
        rejected(lambda:check(bad))
    empty=e("GET",phase="a-sync",index=True)
    prefix=e("GET",phase="a-sync",index=True,tail=99)
    a_caps=e("GET",phase="a-sync",caps=True)
    check_pages([a_caps,empty,cancelled(prefix)],"a-sync",[],[])
    rejected(lambda:check_pages([a_caps,prefix],"a-sync",[],[]))
    rejected(lambda:check_pages([a_caps,cancelled(empty)],"a-sync",[],[]))
    post=e("POST",0,None,1,phase="a-sync",known=True)
    check_pages([a_caps,empty,post],"a-sync",[(0,1)],[])
    rejected(lambda:check_pages([a_caps,empty,{**post,"known_capability":False}],"a-sync",[(0,1)],[]))
    login_index=e("GET",phase="login-b",index=True)
    login_cap=e("GET",phase="login-b",caps=True)
    check_pages([login_index],"login-b",[],[])
    check_pages([login_index,login_cap],"login-b",[],[])
    check_pages([login_index,cancelled(login_cap)],"login-b",[],[])
    rejected(lambda:check_pages([login_index,login_cap,login_cap],"login-b",[],[]))
    rejected(lambda:check_pages([login_index,cancelled({**login_cap,"capability_validated":False})],"login-b",[],[]))
    rejected(lambda:check_pages([login_index,{**login_cap,"status":304}],"login-b",[],[]))
    isolated=e("GET",0,100,0,phase="c-isolation")
    check_pages([isolated],"c-isolation",[],[(0,100,0)])
    rejected(lambda:check_pages([cancelled(isolated)],"c-isolation",[],[(0,100,0)]))
    rejected(lambda:check_pages([{**isolated,"count":1}],"c-isolation",[],[(0,100,0)]))
    # Private synthetic bytes are not actual credentials. Canonical decode
    # requires the exact prefix, width, alphabet, trailing bits and CEK JSON.
    data=bytes(range(65));wpk=bytes(range(96));kid=bytes(range(33))
    raw=wire64(data,"v4.local.")
    obj={"wpk":wire64(wpk,"k4.local-wrap.pie."),"kid":wire64(kid,"k4.lid.")}
    cek=json.dumps(obj,separators=(",",":"))
    need(compact_encrypted(raw,cek)==(data,wpk+kid),"wrong synthetic compact round trip")
    noncanonical=wire64(bytes(65),"v4.local.")[:-1]+"B"
    for badraw,badcek in ((raw.replace("v4.local.","v3.local."),cek),(raw+"=",cek),
                         (noncanonical,cek),("v4.local.",cek),(raw,cek+" "),
                         (raw,json.dumps({"kid":obj["kid"],"wpk":obj["wpk"]},separators=(",",":"))),
                         (raw,json.dumps({**obj,"extra":0},separators=(",",":"))),
                         (raw,json.dumps({**obj,"wpk":wire64(wpk[:-1],"k4.local-wrap.pie.")},separators=(",",":"))),
                         (raw,json.dumps({**obj,"kid":wire64(kid+b"x","k4.lid.")},separators=(",",":")))):
        rejected(lambda:compact_encrypted(badraw,badcek))
    host="12345678-1234-4234-8234-123456789abc"
    record_id="87654321-4321-4321-8321-cba987654321"
    series=(host,"history")
    status=canonical({"hosts":{host:{"history":200}}})
    need(index_tail(status,series,"b-sync")==200 and index_tail(b'{"hosts":{}}',series,"c-sync") is None,
         "wrong synthetic index control")
    for body,phase in ((status,"c-sync"),(canonical({"hosts":{host:{"history":True}}}),"b-sync"),
                       (canonical({"hosts":{host:{"history":99}}}),"b-sync"),
                       (canonical({"hosts":{host:{"history":200,"kv":1}}}),"b-sync")):
        rejected(lambda:index_tail(body,series,phase))
    record={"id":record_id,"idx":0,"host":{"id":host,"name":""},"timestamp":1,"version":"0","tag":"history",
            "data":{"data":raw,"content_encryption_key":cek}}
    expected=[record_id,host,0,1,"0","history",data,wpk+kid]
    need(wire_record(record)==compact_pg_record([*expected[:6],raw,cek])==expected,
         "wrong synthetic compact PG/wire identity")
    rejected(lambda:wire_record({**record,"tag":"kv"}))
    # An unparsed/unfinished accepted socket refuses rather than being
    # reassigned to the next phase; no unidentified disconnect is accepted.
    sample=Recorder();request=object()
    sample.active[request]=["b-sync",False]
    need(sample.phase_for(request)=="b-sync","wrong accepted phase")
    sample.end(request)
    need(sample.failed and not sample.active,"unfinished stock socket accepted")
    sample=Recorder()
    sample.admit_auth_result("register-a","/register","a"*32)
    sample.admit_auth_result("register-c","/register","c"*32)
    sample.authenticate("a-sync","POST","/api/v0/record","Token "+"a"*32)
    sample.authenticate("c-sync","GET","/api/v0/record","Token "+"c"*32)
    rejected(lambda:sample.authenticate("c-sync","GET","/api/v0/record","Token "+"a"*32))
    rejected(lambda:sample.authenticate("c-sync","POST","/api/v0/record","Token "+"c"*32))
    rejected(lambda:sample.authenticate("a-sync","GET","/api/v0/record",None))
    sample.authenticate("a-sync","GET","/api/v0/capabilities","Token "+"a"*32)
    rejected(lambda:sample.authenticate("a-sync","GET","/api/v0/capabilities",None))
    rejected(lambda:sample.authenticate("a-sync","GET","/api/v0/capabilities","Token "+"c"*32))
    rejected(lambda:sample.admit_auth_result("register-a","/register","a"*32))
    public_token="0123456789abcdef"
    doc={"version":public_token,"capabilities":CAPS}
    payload=canonical(doc)
    parse=lambda raw,code=200,ct=None,cl=None,av=None,et=None:capability_doc(
        raw,code,["application/json"] if ct is None else ct,[str(len(raw))] if cl is None else cl,
        [] if av is None else av,[] if et is None else et)
    need(parse(payload)==public_token,"wrong synthetic exact stock capability document")
    for bad in ({**doc,"version":"0123456789abcdeF"},{**doc,"version":True},{**doc,"capabilities":{}},
                {**doc,"capabilities":{**CAPS,"extra":{"version":1}}},
                {**doc,"capabilities":{**CAPS,"sh.atuin.server/capabilities":{"version":True}}},
                {**doc,"capabilities":{**CAPS,"sh.atuin.server/records.page_size":{"version":1,"page_size":64}}},
                {**doc,"capabilities":{**CAPS,"sh.atuin.server/records.page_size":{"version":True,"page_size":100}}}):
        rejected(lambda:parse(canonical(bad)))
    rejected(lambda:parse(b'{"version":"0123456789abcdef","version":"0123456789abcdef","capabilities":{}}'))
    rejected(lambda:parse(payload,code=304))
    rejected(lambda:parse(payload,ct=[]))
    rejected(lambda:parse(payload,cl=["0"]))
    rejected(lambda:parse(payload,av=[public_token]))
    rejected(lambda:parse(payload,et=[public_token]))
    need(not sample.known_capability("a-sync","/api/v0/record",[],[],[]),"fresh stock known-token control")
    rejected(lambda:sample.known_capability("a-sync","/api/v0/record",[public_token],[],[]))
    sample.admit_capability("a-sync",public_token,payload)
    need(sample.known_capability("a-sync","/api/v0/record",[public_token],[],[]),"wrong current stock token control")
    need(sample.known_capability("replay","/api/v0/record",[public_token],[],[]),"wrong replay stock token control")
    rejected(lambda:sample.known_capability("b-sync","/api/v0/record",[public_token],[],[]))
    rejected(lambda:sample.known_capability("a-sync","/api/v0/record",["f"*16],[],[]))
    rejected(lambda:sample.known_capability("a-sync","/api/v0/record",[public_token,public_token],[],[]))
    rejected(lambda:sample.known_capability("a-sync","/api/v0/record",[public_token],["1"],[]))
    rejected(lambda:sample.known_capability("a-sync","/api/v0/record",[public_token],[],[public_token]))
    rejected(lambda:sample.known_capability("a-sync","/api/v0/capabilities",[public_token],[],[]))
    rejected(lambda:sample.admit_capability("a-sync",public_token,payload))
    rejected(lambda:sample.admit_capability("b-sync","f"*16,payload))
    rejected(lambda:sample.admit_capability("b-sync",public_token,payload+b" "))
    sample.admit_capability("b-sync",public_token,payload)
    need(sample.known_capability("b-sync","/api/v0/record",[public_token],[],[]),"wrong repeated exact stock capability")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-check",action="store_true")
    parser.add_argument("--stock-dir",type=Path)
    parser.add_argument("--client-archive",type=Path)
    parser.add_argument("--server-archive",type=Path)
    parser.add_argument("--head")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.self_check:
        controls();return
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted",
         "stock reference hosted CI only")
    need(all((args.stock_dir,args.client_archive,args.server_archive,args.head,args.output))
         and re.fullmatch(r"[a-f0-9]{40}",args.head) and os.environ.get("GITHUB_REPOSITORY")=="hvckfy/Fang-Atuin"
         and command(["git","rev-parse","HEAD"]).stdout.decode().strip()==args.head,
         "wrong exact stock reference association")
    root=args.stock_dir.resolve(strict=True)
    need(root.parent==Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
         and root.name=="fang-atuin-stock-client" and not args.stock_dir.is_symlink()
         and root.stat().st_uid==os.geteuid() and stat.S_IMODE(root.stat().st_mode)==0o700,"wrong disposable stock root")
    cid=regular(root/"pg.cid",128).decode("ascii").strip()
    password=regular(root/"service-password",128)
    need(stat.S_IMODE((root/"service-password").stat().st_mode)==0o600,"wrong private synthetic credential mode")
    ca=root/"ca.pem";regular(ca,8192)
    binary,client_identity=executable(args.client_archive,"atuin",root)
    server,server_identity=executable(args.server_archive,"atuin-server",root)
    controls()
    result=stock_oracle(binary,server,root,cid,password,ca)
    report={**result,"head":args.head,"upstream_commit":UPSTREAM,"client":client_identity,"server":server_identity,
            "postgres_image":PG_IMAGE}
    with args.output.open("x",encoding="utf-8") as file:json.dump(report,file,sort_keys=True,indent=2);file.write("\n")
    print("Stock-only synthetic PG reference complete: 201 encrypted records; no benchmark.",flush=True)


if __name__=="__main__":
    try:main()
    except Refused as failure:
        print("Stock reference refused: "+str(failure),flush=True);raise SystemExit(1) from None
    except Exception as failure:
        print("Stock reference infrastructure refusal: "+type(failure).__name__,flush=True);raise SystemExit(1) from None
