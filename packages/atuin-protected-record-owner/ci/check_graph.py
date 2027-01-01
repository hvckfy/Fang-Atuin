"""Exact Stage A conditional role graph; hosted CI only.

The reviewed #541 and generic lifecycle graph implementations are loaded
only from hash-pinned sibling sources. Their role constants are specialized
in this private process to the exact A3 package. No selected proof/FFI,
compiler, logic, image or publication predicate is disabled. A3 additionally
binds the configured TestRunner and materialized runfiles.
"""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
PACKAGES=Path(os.environ['FANG_SOURCE_ROOT']).resolve(strict=True)/'packages'
ROOT="atuin_protected_record_owner"
NATIVE=("protected_record_owner_test_harness","protected_record_owner_test_io_harness")
CONSUMER=("status_owner_fixture",)
ALL=NATIVE+CONSUMER
LAUNCHER="protected_record_owner_test.sh"
RUNNER="external/rattle+/bazel/run_tests.sh"
LIST=ROOT+".tests.test-list"
WRAPPER='#!/bin/sh\nexec ../rattle+/bazel/run_tests.sh protected_record_owner_test_harness protected_record_owner_test_io_harness atuin_protected_record_owner.tests.test-list "$@"\n'
TEST_NAMES=tuple(ROOT+"::tests::"+name for name in (
    "positive_identity_and_scope_edges",
    "stored_issuance_limit_floor_and_signed_edges",
    "explicit_operator_count_and_order_bounds",
    "exact_pid_and_xid_shape",
    "exact_identity_role_database_tls_and_settings_values",
    "all_ten_catalogue_booleans_and_shape",
    "marker_rejects_each_wrong_or_missing_field",
    "strict_positive_locked_stamp_and_actual_stock_binding",
    "exact_decoded_row_limit_and_epoch_not_substituted",
    "exact_status_shape_scope_order_count_and_output_limit",
    "actual_constructor_rejects_wider_pool_without_checkout",
))
IGNORED="atuin_protected_record_owner::run::hosted::actual_advanced_private_status_owner"
NEGATIVE="negative_forge"
NEGATIVE_SOURCE="tests/negative_forge.rt"
AXIOMS=tuple("fang_tls_openssl::ffi::"+name for name in (
    "fang_crypto_hmac_sha256","fang_crypto_random_fill","fang_crypto_constant_time_eq","fang_crypto_cleanse",
    "fang_tls_open","fang_tls_read","fang_tls_write","fang_tls_close","fang_crypto_sha256","fang_crypto_pbkdf2_sha256"))
PINS={
    "fang-session-store/ci/check_graph.py":"6ae6efb5ff84cc8c00498f4901b1663ff1f39c394f47c35cb88fe4f083da09ed",
    "fang-session-store/ci/check_logs.py":"9ef209855b4e6d308a55e6ded89bc6d10fa5d5b0915ab1b3b454bb958ef5913b",
    "fang-session-store/ci/materialize.py":"f10ff45acec4518174ccfad6e8e51fd36b98e8e4808941c20c3c42f924d36207",
    "fang-session/ci/check_graph.py":"5c554180d4810b3bd971cc6b5093ebb1bbc3dd0cc90651fa6244283d7a375fe2",
    "fang-session/ci/pins.py":"b6af4fc495078ec86182aa0f172c0f8ef4f151e10c73c27e9905c5796733a679",
    "fang-session/ci/materialize.py":"2d6b4714139d9f6c0968c1a1f12bd63b134cc72bdc3cf30886879c799761bc49",
    "fang-api-auth/ci/check_verdict.py":"3c4665d0cd96f6e2a10e7e7742f27607fd3fa56921f4b6666cac6419a2475cd8",
    "fang-openssl-backend/ci/check_graph.py":"e45c477e5c38a1489c26742c1f20bd5d25069c815bdf55adb58985e2e137ee7b",
}


def require(ok,reason):
    if not ok:
        raise AssertionError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exact_module(name,path,wanted):
    require(path.is_file() and not path.is_symlink() and sha(path.read_bytes())==wanted,
            "changed reviewed helper dependency")
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_helpers():
    for path,wanted in PINS.items():
        leaf=PACKAGES/path
        require(leaf.is_file() and not leaf.is_symlink() and sha(leaf.read_bytes())==wanted,
                "changed pinned helper source")
    return exact_module("authority_store_graph",PACKAGES/"fang-session-store/ci/check_graph.py",
                        PINS["fang-session-store/ci/check_graph.py"])


store=load_helpers()
require(store.AXIOMS==AXIOMS and store.ROOT=="fang_session_store"
        and store.NATIVE==("session_store_test_harness","session_store_test_io_harness")
        and store.CONSUMER==("session_store_fixture",),"wrong reviewed specialization source")
# Constants used only by exact selected-role orchestration and diagnostic
# labels; the previously reviewed compiler/action/logic/ledger/FFI/image
# predicate methods remain byte-identical.
store.ROOT=ROOT
store.NATIVE=NATIVE
store.CONSUMER=CONSUMER
store.TARGETS={"native":ALL,"consumer":CONSUMER,"authority-pairs":ALL}
store.TEST_NAMES=TEST_NAMES
store.PREREQUISITE_TARGET_ROLES={NATIVE[0]:"native-plain",NATIVE[1]:"native-io",CONSUMER[0]:"consumer"}
store.STORE_DEPS=("core","fang_api_auth","fang_postgres","fang_postgres_secure","fang_session_store","fang_tls_openssl","atuin_record_codec","std")
store.CONSUMER_DEPS=("core",ROOT,"fang_api_auth","fang_postgres","fang_postgres_secure","fang_session_store","atuin_record_codec","std","fang_tls_openssl")
# Preserve the exact reviewed #541 dependency role definitions and add
# A1 secure driver plus the now-external #541 typed store itself.
store.DEPENDENCIES={
    **store.DEPENDENCIES,
    "fang_postgres_secure":(("core","fang_postgres","fang_tls_openssl","std"),("lib","readiness","scram"),(),(),False),
    "fang_session_store":(("core","fang_session","fang_api_auth","fang_postgres","fang_tls_openssl","std"),
                          ("lib","policy","postgres","tests"),(),("Lib",),False),
    "fang":(
        ("core","std"),
        (
            "app","body_budget","body_reader","buffered_body","buffered_transport_tests","chunk_size",
            "content_length","context","context/slots","context/tests","cors","cors/allow_origin",
            "cors/field_list","cors/lists","cors/origins","hpack","hpack_context","hpack_integer",
            "hpack_table","html","html/escaping","http2_credit","http2_fields","http2_fields/bounds",
            "http2_frame","http2_frame/bounds","http2_server","http2_server/accounting","http2_server/closing",
            "http2_server/slot_identity","http2_server/transport","http2_session","http2_session/transitions",
            "http2_session/transport_cursor","http2_state",
            "http2_state/admission","input_error","input_error/list","input_error/report","json","json_bounds",
            "json_record","json_record/summary","json_scan","json_tree","lib","mime","mime/lookup","pool",
            "pool/completion","pool/extra_budget","pool/extra_budget/extra_policy","pool/extra_tests","pool/identity",
            "pool/ready","pool/ready/binary","pool/ready/binary/preflight_tests","protocol",
            "protocol/binary_headers","protocol/chunk_data","protocol/framing","protocol/head_lines",
            "protocol/header_tests","protocol/multipart","protocol/multipart/stream",
            "protocol/multipart/stream_tests","protocol/ranges","protocol/unsigned","protocol/validators",
            "protocol/whitespace","readiness","referrer_policy","request_log","routing","server","sse",
            "sse/tests","stream","stream_tests","suspend","text_input","text_input/values",
            "trusted_proxies","trusted_proxies/policy","websocket","worker_policy",
        ),
        (
            "ContextSlots","Cors","Framing","HeadLines","Html","InputErrors","JsonStrings","Lib","Mime",
            "RecordErrors","TextInput","TrustedProxies","Whitespace",
        ),
        (
            "ContextSlots","Cors","Framing","HeadLines","Html","Http2State","InputErrors","Invariants",
            "JsonStrings","Lib","Mime","TextInput","TrustedProxies","Whitespace",
        ),
        False,
    ),
    "fang_uuid":(("core","std"),("codec","lib","tests","v7"),("Lib",),("Lib",),False),
    "atuin_record_codec":(("core","fang","fang_uuid","std"),("lib","policy","status_query","status_query_policy","status_query_tests","tests"),(),("Lib",),False),
}
Graph, RATTLE=store.Graph,store.RATTLE
MALLOC=store.MALLOC
base,SIBLING=store.base,store.SIBLING
# The existing materializer's conditional-pair verifier expects this
# reviewed package location and these helper functions.
exact_material_module=store.exact_module
TARGETS=store.TARGETS
ALIAS=store.HERE
# Export the original helper's base path for conditional materialization.
MATERIAL_GRAPH=store


class Checker(store.Checker):
    def register_roles(self):
        for role in store.STD:
            folder=RATTLE+"/library/"+role
            self.add(role,"@@rattle+//library/"+role+":"+role,folder,
                     base.pins.STD_DIRECT[role],(),shared=True,standard=True)
        for role,(direct,sources,specs,proofs,const_eval) in store.DEPENDENCIES.items():
            folder="external/"+role+"+"
            for tested in (False,True):
                name=role+(".tests" if tested else "")
                self.add(name,"@@"+role+"+//:"+name,folder,direct,sources,specs,proofs,const_eval,
                         tested=tested,shared=not tested)
        for tested in (False,True):
            role=ROOT+(".tests" if tested else "")
            self.add(role,"//:"+role,"",store.STORE_DEPS,("catalog","decode","lib","policy","run","run/hosted","tests"),
                     proofs=("Lib",),tested=tested,shared=not tested)
        for target in TARGETS[self.mode]:
            io,target_native=target==NATIVE[1],target in NATIVE
            direct=("core",ROOT+".tests","std") if target_native else store.CONSUMER_DEPS
            root=RATTLE+"/bazel/harness/"+("with_io.rt" if io else "plain.rt") if target_native else "tests/backend.rt"
            sources=(root,RATTLE+"/bazel/harness/protocol.rt") if target_native else (root,)
            proofs=(RATTLE+"/bazel/harness/proofs/Lib.antt",) if io else ()
            for tested in (False,True):
                role=target+(".tests" if tested else ".crate")
                self.register(role,"//:"+role,"",root,direct,sources,proofs,
                              tested=tested,shared=not tested,io=io)
                self.roles[role].update(specs=(),const_eval=False)

    def bind_native_runner(self):
        g=self.graph
        d=self.directory
        launcher=d+"/"+LAUNCHER
        action,i=g.product(launcher,"//:protected_record_owner_test","FileWrite",[launcher])
        require(not g.inputs(action) and not g.args(action) and action.get("isExecutable") is True
                and action.get("fileContents")==WRAPPER,"wrong exact configured A3 launcher")
        self.role_record(action,i)
        tree=launcher+".runfiles"
        runfiles,tree_i=g.product(tree,"//:protected_record_owner_test","RunfilesTree",[tree])
        required={g.source(RUNNER),g.id(launcher),g.id(d+"/"+LIST),
                  *(g.id(d+"/"+name) for name in NATIVE)}
        require(required<=g.inputs(runfiles),"detached exact configured A3 runfiles")
        self.role_record(runfiles,tree_i)
        log=d.removesuffix("/bin")+"/testlogs/protected_record_owner_test/test.log"
        cache=log.removesuffix("test.log")+"test.cache_status"
        test_i=g.id(log)
        makers=g.makers[test_i]
        require(len(makers)==1 and g.owner(makers[0])=="//:protected_record_owner_test"
                and makers[0]["mnemonic"]=="TestRunner","wrong exact configured A3 TestRunner")
        test=makers[0]
        words=g.args(test)
        require(len(words)==2 and re.fullmatch(r"external/bazel_tools(?:\+)?/tools/test/test-setup[.]sh",words[0])
                and words[1]=="./protected_record_owner_test.sh","wrong exact A3 TestRunner argv")
        require({tree_i,g.id(words[0])}<=g.inputs(test) and
                sum(a["mnemonic"]=="TestRunner" for a in g.actions)==1,
                "detached or competing native A3 test action")
        outputs=[int(x) for x in test["outputIds"]]
        require(len(outputs)==len(set(outputs)) and test_i in outputs and g.id(cache) in outputs
                and all(g.paths[x].startswith(d.removesuffix("/bin")+"/testlogs/protected_record_owner_test/")
                        and g.makers[x]==[test] for x in outputs),
                "wrong selected TestRunner output family")
        self.role_record(test,test_i)
        # Native positives use explicit same untrimmed profile on build,
        # test and aquery. No arbitrary differing configuration is accepted.
        configs={int(x["id"]):x for x in self.graph_value["configuration"]}
        require(len(configs)==len(self.graph_value["configuration"]),"duplicate configuration IDs")
        selected=[action,runfiles,test]+[g.makers[g.id(d+"/"+x)][0]
            for x in (LIST,ROOT+".tests.rtb",ROOT+".tests.linked-theorem",
                NATIVE[0],NATIVE[0]+".verdict",NATIVE[1],NATIVE[1]+".verdict",CONSUMER[0],CONSUMER[0]+".verdict")]
        config_ids={int(a["configurationId"]) for a in selected}
        require(len(config_ids)==1 and next(iter(config_ids)) in configs
                and not configs[next(iter(config_ids))].get("isTool",False),
                "wrong exact A3 same native configuration")
        return {"test_log":log,"runner_config_id":next(iter(config_ids)),
                "config_sha256":sha(json.dumps(configs[next(iter(config_ids))],sort_keys=True,separators=(",",":")).encode())}

    def run(self):
        require(self.mode=="native","wrong authority positive graph mode")
        self.bind_tools()
        self.register_roles()
        self.complete_roles()
        for target in ALL:
            self.verdict_for(target)
        native=self.bind_native_runner()
        g=self.graph
        owners={r["owner"] for r in self.roles.values() if not r["standard"]}
        for action in g.actions:
            if g.owner(action) in owners and action["mnemonic"] in (
                    "RattleInterface","RattleBodies","RattleTestList","RattleContracts","RattleTheorem","RattleTyping"):
                require(all(g.paths[int(i)] in self.checked for i in action["outputIds"]),
                        "unbound selected authority proof/compiler action")
        expected=sorted(self.directory+"/"+name+".verdict" for name in ALL)
        observed=sorted(g.paths[int(i)] for a in g.actions if a["mnemonic"]=="RattleVerdict"
                        for i in a["outputIds"] if g.paths[int(i)].endswith(".verdict"))
        require(observed==expected,"wrong complete A3 conditional verdict inventory")
        return {"mode":"native","directory":self.directory,"records":self.records,
                "verdicts":expected,"images":self.images,"axioms":list(AXIOMS),
                "native_names":list(TEST_NAMES),"separate_ignored_name":IGNORED,**native}


def checked(value):
    return Checker(value,"native").run()


def negative_body(value):
    checker=Checker(value,"consumer")
    checker.bind_tools()
    checker.register_roles()
    checker.complete_roles()
    role=NEGATIVE+".crate"
    checker.register(role,"//:"+role,"",NEGATIVE_SOURCE,("core",ROOT,"std"),(NEGATIVE_SOURCE,),shared=True)
    checker.roles[role].update(specs=(),const_eval=False)
    checker.compile_role(role,"bodies")
    g=checker.graph
    body=checker.out(role,".rtb")
    artifact=g.id(body)
    action=g.makers[artifact][0]
    rtis,rtcs=checker.role_interfaces(role,True)
    return {"body":g.record(action,artifact),"words":g.args(action),
            "inputs":[checker.compiler,NEGATIVE_SOURCE,*rtis,*rtcs],
            "outputs":[body,checker.out(role,".rtg")]}


def controls(value,report):
    # Controls corrupt the actual selected closure, not a stand-in. Each
    # returns to the exact original graph before another is attempted.
    g=Graph(value)
    d=report["directory"]
    lib=d+"/"+ROOT
    results=[]
    def maker(path):
        return g.makers[g.id(path)][0]
    def mutate(name,row,key,replacement,reason,checker=checked):
        had=key in row
        old=row.get(key)
        require(old!=replacement,"unchanged graph control")
        try:
            row[key]=replacement
            try:
                checker(value)
            except AssertionError as error:
                require(str(error)==reason,"wrong exact graph corruption refusal category")
                results.append(name)
            else:
                raise AssertionError("corrupt actual A3 graph accepted")
        finally:
            if had:
                row[key]=old
            else:
                del row[key]
    def input_remove(name,path,source,reason="wrong complete action input closure"):
        a=maker(path)
        got=g.inputs(a)
        identifier=g.id(source)
        require(identifier in got,"wrong authority input control anchor")
        num=max(g.deps)+1
        value["depSetOfFiles"].append({"id":str(num),"directArtifactIds":[str(x) for x in sorted(got-{identifier})]})
        try:
            mutate(name,a,"inputDepSetIds",[str(num)],reason)
        finally:
            value["depSetOfFiles"].pop()
    for suffix in (".rti",".rtb",".contracts",".theorem"):
        for leaf in ("src/lib.rt","src/catalog.rt","src/decode.rt","src/policy.rt","src/run.rt","src/run/hosted.rt","src/tests.rt"):
            input_remove("source-"+suffix+"-"+leaf,lib+suffix,leaf)
    for suffix in (".theorem",".tests.theorem",".tests.linked-theorem"):
        input_remove("root-tactic-"+suffix,lib+suffix,"proofs/Lib.antt")
    # The private ignored native child directly imports the same existing
    # TLS cleansing helper. Bind actual direct interfaces/codegen/contract
    # at each selected root action, not merely its transitive verdict role.
    tls=d+"/external/fang_tls_openssl+/fang_tls_openssl"
    for suffix,side in ((".rti",".rti"),(".rtb",".rtc"),(".contracts",".contracts"),
            (".theorem",".rti"),(".tests.theorem",".contracts"),
            (".tests.linked-theorem",".contracts"),(".tests.test-list",".rti")):
        input_remove("root-direct-tls-"+suffix+"-"+side,lib+suffix,tls+side)
    input_remove("native-list-source",lib+".tests.test-list","src/tests.rt")
    input_remove("linked-contract-records",lib+".tests.linked-theorem",lib+".tests.contracts.records")
    for target in ALL:
        verdict=d+"/"+target+".verdict"
        publication=d+"/"+target
        remove=lib+".tests.linked-theorem" if target in NATIVE else lib+".typing"
        input_remove("verdict-root-proof-"+target,verdict,remove)
        input_remove("verdict-secure-driver-"+target,verdict,d+"/external/fang_postgres_secure+/fang_postgres_secure.typing")
        input_remove("verdict-secure-bodies-"+target,verdict,d+"/external/fang_postgres_secure+/fang_postgres_secure.rtb")
        for dependency in ("fang_session_store","fang_api_auth","atuin_record_codec","fang","fang_uuid"):
            for suffix in (".typing",".rtb"):
                input_remove("verdict-"+dependency+suffix+"-"+target,verdict,d+"/external/"+dependency+"+/"+dependency+suffix)
        input_remove("publisher-"+target,publication,verdict)
        a=maker(verdict)
        words=g.args(a)
        require(words.count("--no-fallback")==1,"wrong no-fallback control anchor")
        # Replace expanded arguments AND clear any parameter file rows.
        old_params=a.get("paramFiles")
        old_arguments=a.get("arguments")
        try:
            a["paramFiles"]=[]
            mutate("no-fallback-"+target,a,"arguments",[x for x in words if x!="--no-fallback"],"wrong exact ordered action command")
        finally:
            if old_params is None: a.pop("paramFiles",None)
            else: a["paramFiles"]=old_params
            if old_arguments is None: a.pop("arguments",None)
            else: a["arguments"]=old_arguments
        mutate("verdict-kind-"+target,a,"mnemonic","RattleBodies","wrong exact producer owner/kind")
    launcher=d+"/"+LAUNCHER
    mutate("launcher-script",maker(launcher),"fileContents",WRAPPER.replace(LIST,"detached-list"),"wrong exact configured A3 launcher")
    mutate("launcher-mode",maker(launcher),"isExecutable",False,"wrong exact configured A3 launcher")
    for path in (launcher,RUNNER,d+"/"+LIST,*(d+"/"+x for x in NATIVE)):
        input_remove("runfiles-"+path.rsplit("/",1)[-1],launcher+".runfiles",path,"detached exact configured A3 runfiles")
    input_remove("test-runfiles",report["test_log"],launcher+".runfiles","detached or competing native A3 test action")
    mutate("test-argv",maker(report["test_log"]),"arguments",["external/bazel_tools/tools/test/test-setup.sh","./wrong.sh"],"wrong exact A3 TestRunner argv")
    current=report["runner_config_id"]
    cfg=next(x for x in value["configuration"] if int(x["id"])==current)
    duplicate=dict(cfg,id=str(max(int(x["id"]) for x in value["configuration"])+1))
    value["configuration"].append(duplicate)
    try:
        for path in (launcher,d+"/"+NATIVE[0]+".verdict",report["test_log"]):
            mutate("configuration-"+path.rsplit("/",1)[-1],maker(path),"configurationId",duplicate["id"],"wrong exact A3 same native configuration")
    finally:
        value["configuration"].pop()
    require(len(results)==len(set(results))==100,"wrong finite A3 graph control inventory")
    require(checked(value)==report,"A3 graph changed after controls")
    return results
