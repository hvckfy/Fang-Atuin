"""Scoped actual protected owner proof-source and native publication receipt.

This is not a full external compiler/proof or database correctness claim.
Hosted CI only: no arbitrary command, raw graph or environment is retained.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy

HERE=Path(__file__).resolve().parent
SHARED=runpy.run_path(str(HERE.parents[1]/"atuin-protected-auth-schema/fixtures/check-verdict.py"))
indexed,expand_args=SHARED["indexed"],SHARED["expand_args"]
LIB="atuin_native_migrations"
HARNESS="migration_test_harness"
FIXTURE="protected_owner_fixture"
SOURCES=("src/lib.rt","src/policy.rt","src/catalog.rt","src/final_catalog.rt",
         "src/historical.rt","src/sources.rt","src/protected_catalog.rt")
PROOF="proofs/Lib.antt"
ROLES={
    LIB+".theorem":(LIB,"RattleTheorem","theorem",LIB,False),
    LIB+".tests.theorem":(LIB+".tests","RattleTheorem","theorem",LIB,True),
    LIB+".tests.linked-theorem":(LIB+".tests","RattleTheorem","theorem",LIB,True),
    LIB+".tests.contracts":(LIB+".tests","RattleContracts","contracts",LIB,True),
    LIB+".typing":(LIB,"RattleTyping","typing",LIB,False),
    HARNESS+".theorem":(HARNESS,"RattleTheorem","theorem",HARNESS,False),
    HARNESS+".verdict":(HARNESS,"RattleVerdict","verdict",HARNESS,False),
    FIXTURE+".theorem":(FIXTURE,"RattleTheorem","theorem",FIXTURE,False),
    FIXTURE+".verdict":(FIXTURE,"RattleVerdict","verdict",FIXTURE,False),
}
SOURCE_ROLES=(LIB+".theorem",LIB+".tests.theorem",LIB+".tests.linked-theorem",LIB+".tests.contracts")
COMPILER_SHA="f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0"

def require(condition,reason):
    if not condition:raise AssertionError(reason)
def sha(data):
    return hashlib.sha256(data).hexdigest()

class Graph:
    def __init__(self,data):
        self.data=data
        self.targets=indexed(data["targets"])
        self.fragments=indexed(data["pathFragments"])
        self.artifacts=indexed(data["artifacts"])
        self.sets=indexed(data["depSetOfFiles"])
        self.actions=data["actions"]
        self.paths={}
        self.by_path={}
        for identifier,row in self.artifacts.items():
            fragment=int(row["pathFragmentId"]);parts=[];seen=set()
            while fragment:
                require(fragment not in seen,"cyclic graph path")
                seen.add(fragment);item=self.fragments[fragment];parts.append(item["label"])
                fragment=int(item.get("parentId",0))
            path="/".join(reversed(parts))
            self.paths[identifier]=path
            self.by_path.setdefault(path,[]).append(identifier)
        self.producers={}
        for index,action in enumerate(self.actions):
            for value in map(int,action.get("outputIds",[])):
                self.producers.setdefault(value,[]).append(index)
    def inputs(self,index):
        seen=set();pending=list(self.actions[index].get("inputDepSetIds",[]));out=set()
        while pending:
            identifier=int(pending.pop())
            if identifier in seen:continue
            seen.add(identifier);group=self.sets[identifier]
            out.update(map(int,group.get("directArtifactIds",[])))
            pending.extend(group.get("transitiveDepSetIds",[]))
        return out
    def artifact(self,path,tree=False):
        values=self.by_path.get(path,[])
        require(len(values)==1,"missing or competing exact artifact")
        identifier=values[0]
        flag=self.artifacts[identifier].get("isTreeArtifact",False)
        require(type(flag) is bool and flag is tree,"wrong exact artifact kind")
        return identifier
    def producer(self,path,tree=False):
        ident=self.artifact(path,tree)
        ids=self.producers.get(ident,[])
        require(len(ids)==1,"missing or competing producer")
        return ids[0],ident
    def owner(self,index):
        return self.targets[int(self.actions[index]["targetId"])]["label"]
    def argv(self,index):
        return expand_args(self.actions[index])
    def family(self,index,paths):
        identities=[self.artifact(path,tree) for path,tree in paths]
        outputs=list(map(int,self.actions[index].get("outputIds",[])))
        require(len(outputs)==len(identities) and set(outputs)==set(identities)
                and all(self.producers.get(i)==[index] for i in identities),"wrong exact output family")
        return identities
    def input(self,index,path,tree=False,source=False):
        ident=self.artifact(path,tree)
        require(ident in self.inputs(index),"detached exact input")
        if source:require(not self.producers.get(ident),"generated or rebound source input")
        return ident

def values(argv,flag):
    require(not any(a.startswith(flag+"=") for a in argv),"malformed selected flag")
    result=[]
    for i,a in enumerate(argv):
        if a==flag:
            require(i+1<len(argv) and not argv[i+1].startswith("--"),"missing selected flag value")
            result.append(argv[i+1])
    return result
def once(argv,flag):
    v=values(argv,flag);require(len(v)==1,"missing or repeated selected flag")
    return v[0]

def check(data):
    g=Graph(data)
    roots=[path for path in g.by_path if PurePosixPath(path).name==FIXTURE+".verdict"]
    require(len(roots)==1,"wrong selected verdict root")
    parent=PurePosixPath(roots[0]).parent
    require(len(parent.parts)==3 and parent.parts[0]=="bazel-out" and parent.parts[-1]=="bin"
            and re.fullmatch(r"[A-Za-z0-9._+~-]+",parent.parts[1]) and parent.parts[1] not in (".",".."),
            "wrong exact configured output")
    base=str(parent)+"/"
    compiler=base+"external/rattle+/rattle";compiler_id=g.artifact(compiler)
    compiler_source="external/rattle+/build/rattle";setup="external/bazel_tools/tools/genrule/genrule-setup.sh"
    maker,_=g.producer(compiler)
    require(g.owner(maker).lstrip("@")=="rattle+//:bootstrapped"
            and g.actions[maker]["mnemonic"]=="Genrule"
            and g.family(maker,((compiler,False),))==[compiler_id]
            and g.inputs(maker)=={g.input(maker,compiler_source,source=True),g.input(maker,setup,source=True)}
            and g.argv(maker)==["/bin/bash","-c","source "+setup+"; cp "+compiler_source+" "+compiler],
            "wrong pinned compiler maker")
    selected={};records={}
    for name,(owner,mnemonic,step,crate,tests) in ROLES.items():
        path=base+name;index,identifier=g.producer(path)
        require(g.owner(index).lstrip("@")=="//:"+owner and g.actions[index]["mnemonic"]==mnemonic,
                "wrong selected proof owner")
        family=((path,False),(path+".cache",True))
        if step=="contracts":
            # Pinned prove_crate declares these additional regular outputs
            # before _run_step appends the separate tree cache.
            family+=tuple((path+suffix,False) for suffix in (".below",".layouts",".records"))
        g.family(index,family)
        argv=g.argv(index)
        logic_name="checked_linux_logic" if step=="verdict" else "checked_logic"
        hash_name="linux_logic.hashes" if step=="verdict" else "logic.hashes"
        logic=base+"external/rattle+/bazel/"+logic_name
        hashes=base+"external/rattle+/bazel/"+hash_name
        logic_producer,logic_id=g.producer(logic,True);hash_producer,hash_id=g.producer(hashes)
        require(g.owner(logic_producer).lstrip("@")=="rattle+//bazel:"+logic_name
                and g.actions[logic_producer]["mnemonic"]=="RattleLogic"
                and g.owner(hash_producer).lstrip("@")=="rattle+//bazel:"+hash_name.removesuffix(".hashes")
                and g.actions[hash_producer]["mnemonic"]=="Action"
                and g.family(logic_producer,((logic,True),))==[logic_id]
                and g.family(hash_producer,((hashes,False),))==[hash_id]
                and {compiler_id,hash_id}<=g.inputs(logic_producer)
                and once(g.argv(logic_producer),"--logic-hashes")==hashes,
                "detached selected logic/hash maker")
        require(argv[:2]==[compiler,step] and once(argv,"--output")==path
                and once(argv,"--crate-name")==crate and once(argv,"--checked-logic")==logic
                and once(argv,"--logic-hashes")==hashes
                and {compiler_id,logic_id,hash_id}<=g.inputs(index)
                and argv.count("--tests")==int(tests) and argv.count("--no-fallback")==int(step=="verdict"),
                "weakened or detached selected proof")
        forbidden=("--fallback","--axiom","--unproved-module","--unproved","--if-io-tests","--sliced","--only","--trial","--no-callees")
        require(not any(a==flag or a.startswith(flag+"=") for a in argv for flag in forbidden)
                and not any(a.startswith("--tests=") or a.startswith("--no-fallback=") for a in argv),
                "forbidden selected proof flag")
        sources={}
        if name in SOURCE_ROLES:
            require(once(argv,"--untracked")=="src/lib.rt","wrong actual shared source selector")
            for src in SOURCES:sources[src]=g.input(index,src,source=True)
            if step=="theorem":
                require([v for v in values(argv,"--antt") if v.split("=",1)[0]=="Lib.antt"]==["Lib.antt="+PROOF],
                        "wrong exact library proof")
                sources[PROOF]=g.input(index,PROOF,source=True)
        elif step=="theorem":
            source="tests/protected_owner.rt" if crate==FIXTURE else "external/rattle+/bazel/harness/plain.rt"
            require(once(argv,"--untracked")==source,"wrong selected program root")
            sources[source]=g.input(index,source,source=True)
        selected[name]=(index,identifier,argv)
        records[name]={"owner":owner,"artifact":path,"id":identifier,"mnemonic":mnemonic,
            "source_ids":sources,"argv_sha256":sha(json.dumps(argv,separators=(",",":")).encode())}
        if step=="verdict":records[name].update(no_fallback=True,declared_axiom_ledger=False)

    def consumes(consumer,producer):
        index,_,argv=selected[consumer];_,identifier,_=selected[producer]
        require(g.input(index,base+producer)==identifier and argv.count(base+producer)==1,
                "detached selected theorem/typing input")
    for a,b in ((LIB+".typing",LIB+".theorem"),(LIB+".tests.linked-theorem",LIB+".tests.contracts"),
                (HARNESS+".verdict",LIB+".tests.linked-theorem"),(HARNESS+".verdict",HARNESS+".theorem"),
                (FIXTURE+".verdict",LIB+".typing"),(FIXTURE+".verdict",FIXTURE+".theorem")):
        consumes(a,b)
    unlinked=selected[LIB+".tests.theorem"]
    require(base+LIB+".tests.contracts" not in unlinked[2]
            and selected[LIB+".tests.contracts"][1] not in g.inputs(unlinked[0]),
            "unlinked theorem consumes own linked contracts")
    require(len({records[name]["source_ids"]["src/protected_catalog.rt"] for name in SOURCE_ROLES})==1,
            "protected selector source is not one shared original input")
    verdict_id=selected[FIXTURE+".verdict"][1];pub_index,pub_id=g.producer(base+FIXTURE)
    require(g.owner(pub_index).lstrip("@")=="//:"+FIXTURE and g.actions[pub_index]["mnemonic"]=="RattlePublish"
            and g.family(pub_index,((base+FIXTURE,False),))==[pub_id]
            and g.inputs(pub_index)=={verdict_id}
            and g.argv(pub_index)==["/bin/bash","-c",'cp "$1" "$2"',"",base+FIXTURE+".verdict",base+FIXTURE],
            "detached protected native publication")
    return g,selected,records,base,pub_index,pub_id

def actual_controls(data,checked):
    g,selected,records,base,pub_index,pub_id=checked
    count=0
    def reject(bad):
        nonlocal count
        try:check(bad)
        except (AssertionError,KeyError,IndexError,TypeError):count+=1;return
        raise AssertionError("corrupt actual protected graph accepted")
    def replace_inputs(bad,index,ids):
        dep=max(int(v["id"]) for v in bad["depSetOfFiles"])+1
        bad["depSetOfFiles"].append({"id":dep,"directArtifactIds":sorted(ids)})
        bad["actions"][index]["inputDepSetIds"]=[dep]
    for name in SOURCE_ROLES:
        index=selected[name][0];ident=records[name]["source_ids"]["src/protected_catalog.rt"]
        current=g.inputs(index)
        bad=copy.deepcopy(data);replace_inputs(bad,index,current-{ident});reject(bad)
        bad=copy.deepcopy(data);new=max(g.artifacts)+1
        rebound={**g.artifacts[ident],"id":new};bad["artifacts"].append(rebound)
        replace_inputs(bad,index,(current-{ident})|{new});reject(bad)
    for consumer,producer in ((HARNESS+".verdict",LIB+".tests.linked-theorem"),(FIXTURE+".verdict",LIB+".typing")):
        index=selected[consumer][0];ident=selected[producer][1]
        bad=copy.deepcopy(data);replace_inputs(bad,index,g.inputs(index)-{ident});reject(bad)
    for name in (HARNESS+".verdict",FIXTURE+".verdict"):
        index,_,argv=selected[name]
        for edit in (lambda a:a.remove("--no-fallback"),lambda a:a.append("--axiom=bad")):
            bad=copy.deepcopy(data);args=list(argv);edit(args)
            bad["actions"][index]["arguments"]=args;bad["actions"][index].pop("paramFiles",None)
            reject(bad)
        bad=copy.deepcopy(data);ident=g.artifact(base+name+".cache",True)
        next(v for v in bad["artifacts"] if int(v["id"])==ident)["isTreeArtifact"]=False;reject(bad)
    bad=copy.deepcopy(data);replace_inputs(bad,pub_index,set());reject(bad)
    require(count==17,"wrong exact actual detachment roster")
    return count

def material(path,limit):
    p=Path(path);require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=limit,"missing bounded selected materialization")
    return p.read_bytes()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph",type=Path,required=True);parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    raw=args.graph.read_bytes();data=json.loads(raw)
    checked=check(data);g,selected,records,base,pub_index,pub_id=checked
    controls=actual_controls(data,checked)
    compiler=material(base+"external/rattle+/rattle",160*1024*1024)
    require(sha(compiler)==COMPILER_SHA,"wrong materialized pinned compiler")
    theorem=material(base+LIB+".theorem",64*1024*1024)
    verdict=material(base+FIXTURE+".verdict",64*1024*1024)
    published=material(base+FIXTURE,64*1024*1024)
    require(verdict==published,"selected native verdict differs from publication")
    head=os.environ["PROTECTED_HEAD"];commit=os.environ["RATTLE_COMMIT"];parent=os.environ.get("PROTECTED_BASE","")
    require(re.fullmatch(r"[0-9a-f]{40}",head) is not None
            and (not parent or re.fullmatch(r"[0-9a-f]{40}",parent) is not None)
            and commit=="3237c1496bb7566637d2bacf51c67d8c984d4e56","wrong exact graph run association")
    report={"head":head,"base":parent or None,"rattle_commit":commit,"raw_graph_sha256":sha(raw),
            "roles":records,"actual_detached_controls":controls,"compiler_sha256":sha(compiler),
            "original_library_theorem_sha256":sha(theorem),"publication_id":pub_id,
            "verdict_sha256":sha(verdict),"publication_sha256":sha(published),"bytes":len(published),
            "scope":"selected actual protected owner proof-source and publication association"}
    args.out.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="ascii")
    print("Actual protected owner 9 native proof roles, publication identity, 17 graph corruptions rejected",flush=True)
