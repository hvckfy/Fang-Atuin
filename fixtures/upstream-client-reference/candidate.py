"""Client-side Stage 3 assertions. Call only with a fresh disposable PG fixture.

The launcher owns the process and supplies a pinned official client archive,
the loopback candidate process/port and the exact stock fixture container.
Never emit request or response contents, keys, credentials or command output.
"""
import contextlib
import http.client
import secrets
import threading
import uuid
from urllib.parse import urlencode

import oracle as ref
from oracle import need


def exchange(port, method, target, headers, body=None):
    with contextlib.closing(http.client.HTTPConnection(ref.HOST, port, timeout=15)) as conn:
        conn.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
        for key, value in headers:
            conn.putheader(key, value)
        conn.putheader("Connection", "close")
        conn.endheaders(body)
        reply = conn.getresponse()
        payload = reply.read(ref.LIMIT + 1)
        need(reply.status == 200 and len(payload) <= ref.LIMIT, "control request failed")
        return payload


def exercise(binary, root, port, cid, recorder):
    a, b, c = [ref.private_profile(root, actor, port) for actor in "abc"]
    password = secrets.token_hex(24).encode()
    recorder.move("register-a")
    ref.client(binary, a, "register", "--username", "fangci-a", "--email",
               "a@example.invalid", "--password", "-", password=password)
    recorder.move("a-key")
    key = ref.client(binary, a, "key", "--base64").strip().decode("ascii")
    recorder.move("login-b")
    ref.client(binary, b, "login", "--username", "fangci-a", "--password", "-",
               password=password, key=key)
    recorder.move("register-c")
    ref.client(binary, c, "register", "--username", "fangci-c", "--email",
               "c@example.invalid", "--password", "-", password=secrets.token_hex(24).encode())
    need(set(recorder.issued) == set("abc") and len(set(recorder.issued.values())) == 3,
         "candidate must issue fresh sessions")
    for profile in (a, b, c):
        need(not ref.local_records(profile) and not ref.local_history(profile), "dirty client")
    recorder.move("seed")
    for command in ref.SYNTHETIC_COMMANDS:
        identity = ref.client(binary, a, "history", "start", "--", command).decode("ascii").strip()
        need(uuid.UUID(identity).int > 0, "missing local identity")
        ref.client(binary, a, "history", "end", identity, "--exit", "0", "--duration", "1000000")
    recorder.move("seed-complete")
    rows = ref.local_records(a)
    need(len(rows) == ref.COUNT == 201 and [row[2] for row in rows] == list(range(201)),
         "wrong source indices")
    recorder.series = (rows[0][1], rows[0][5])
    recorder.records = rows
    recorder.move("a-sync")
    ref.client(binary, a, "sync")
    recorder.move("b-sync")
    original = ref.pg_state(cid)
    users = ref.pg_users(cid)
    need(len(original) == 201 and len({row[0] for row in original}) == 201
         and {row[9] for row in original} == {users["fangci-a"]}
         and users["fangci-a"] != users["fangci-c"]
         and [ref.compact_pg_record(row[1:9]) for row in original] == rows,
         "persisted encrypted record mismatch")
    for phase, profile in (("b-sync", b), ("c-sync", c), ("a-repeat", a), ("b-repeat", b)):
        if phase != "b-sync":
            recorder.move(phase)
        ref.client(binary, profile, "sync")
    recorder.move("c-isolation")
    need(recorder.tenant_headers is not None, "missing separate account control")
    query = urlencode(dict(host=recorder.series[0], tag=recorder.series[1], start=0, count=100))
    empty = exchange(port, "GET", "/api/v0/record/next?" + query, recorder.tenant_headers)
    need(ref.decode(empty) == [], "cross-account records returned")
    recorder.move("replay")
    need(recorder.replay is not None and ref.pg_state(cid) == original, "unstable repeated sync")
    body, headers = recorder.replay
    for _ in range(2):
        exchange(port, "POST", "/api/v0/record", headers, body)
        need(ref.pg_state(cid) == original, "duplicate upload altered persisted records")
    recorder.move("complete")
    need(not recorder.failed and len({ref.device_id(p) for p in (a, b, c)}) == 3,
         "observer or device failure")
    for profile in (a, b):
        need(ref.local_records(profile) == rows and ref.local_history(profile) == ref.SYNTHETIC_COMMANDS,
             "decrypted history differs")
    need(not ref.local_records(c) and not ref.local_history(c), "account isolation failed")
    pages = [(0, 100), (100, 100), (200, 1)]
    for phase in ("login-b", "a-sync", "b-sync", "c-sync", "a-repeat", "b-repeat", "c-isolation", "replay"):
        posts = {"a-sync": pages, "replay": pages[:1] * 2}.get(phase, [])
        gets = {"b-sync": [(0, 100, 100), (100, 100, 100), (200, 1, 1)],
                "c-isolation": [(0, 100, 0)]}.get(phase, [])
        ref.check_pages(recorder.events, phase, posts, gets)


def check_candidate(archive, root, server, port, cid, capture=None):
    ref.pg_identity(cid)
    ref.listener_owned(server, port)
    need(not any(ref.pg_counts(cid).values()), "nonempty fixture")
    binary, metadata = ref.executable(archive, "atuin", root)
    recorder = ref.Recorder()
    recorder.candidate_trace = True
    with ref.Proxy(port, recorder) as proxy:
        thread = threading.Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        try:
            try:
                exercise(binary, root, proxy.server_port, cid, recorder)
            except Exception:
                print("Failed phase", recorder.phase, "observed statuses",
                      [e["status"] for e in recorder.events[-8:]], "server exit", server.poll(), flush=True)
                raise
        finally:
            proxy.shutdown()
            thread.join(timeout=5)
        need(not thread.is_alive() and not recorder.failed, "observer cleanup failure")
    ref.listener_owned(server, port)
    if capture is not None:
        capture.extend(ref.decode(recorder.replay[0]))
    return {"client": metadata, "pages": [100, 100, 1], "replays": 2, "profiles": 3}
