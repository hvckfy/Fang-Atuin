"""Hosted exact conditional proof graph for the private synthetic auth executable.

Use only pinned original source inventories and actual configured action IDs.
No historical summaries, complete argv, environment or credentials are
published. The conditional ledger is an explicit trust boundary.
"""
import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

ROOT=Path(__file__).resolve().parent
PROGRAM="legacy_auth_fixture"
APP=PROGRAM+".crate"
STD_ORDER=("core","os","access","global","alloc","heap","std")
STD_DIRECT={"core":(),"os":("core",),"access":("core","os"),"global":("core",),
            "alloc":("core","global"),"heap":("core","access","os"),
            "std":("core","access","alloc","global","heap","os")}
PACKAGE_DIRECT={
    "fang":("core","std"),
    "atuin_auth_codec":("core","fang","std"),
    "fang_postgres":("core","std"),
    "fang_tls_openssl":("core","std"),
    "fang_postgres_secure":("core","fang_postgres","fang_tls_openssl","std"),
    "fang_password":("core","fang_tls_openssl","std"),
    "fang_crypto":("core","fang_tls_openssl","std"),
    "fang_api_auth":("core","fang_crypto","fang_tls_openssl","std"),
    APP:("core","atuin_auth_codec","fang_postgres","fang_postgres_secure","fang_password",
         "fang_api_auth","fang_tls_openssl","std"),
}
DIRECT=STD_DIRECT|PACKAGE_DIRECT
STD_UNPROVED={"core":("any-outline-unproved","mem-unproved","object-unproved","slice-disjoint-unproved"),
    "alloc":("alloc-unproved","object-unproved","vec-unproved"),
    "std":("error-unproved","object-unproved","rc-object-counts-unproved","string-unproved","sync-arc-object-counts-unproved")}
DEPTH={"core":2,"os":1,"access":0,"alloc":6,"heap":4,"std":9}
CONST={"alloc","heap","std","fang_postgres",APP}
AXIOM_SCOPES=["fang_tls_openssl::ffi::*","fang_password::ffi::*"]
AXIOMS=range(11)
MALLOC={"GLIBC_TUNABLES":"glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000"}
GENRULE={"PATH":"/bin:/usr/bin:/usr/local/bin"}
SIDE=(".below",".layouts",".records",".cache")
ROLES={"rti":"RattleInterface","rtb":"RattleBodies","contracts":"RattleContracts",
       "theorem":"RattleTheorem","typing":"RattleTyping"}
SOURCE_SPEC={
    "fang_postgres":"fang-postgres","fang_postgres_secure":"fang-postgres-secure",
    "fang_tls_openssl":"fang-tls-openssl","fang_password":"fang-password",
    "fang_crypto":"fang-crypto","fang_api_auth":"fang-api-auth",
}

def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def index(items):
    result = {}
    for item in items:
        number = int(item["id"])
        require(number > 0 and number not in result, "duplicate graph identifier")
        result[number] = item
    return result


def leaf(path):
    return PurePosixPath(path).name


def scoped_external(owner, module):
    """Canonical Bzlmod labels and their corresponding external path component."""
    repo, sep, label = owner.lstrip("@").partition("//")
    require(bool(sep) and re.fullmatch(re.escape(module) + r"(?:[+~][A-Za-z0-9._+~-]*)?", repo),
            "unexpected external repository")
    return repo, "//" + label


class Graph:
    def __init__(self, value):
        self.actions = value["actions"]
        self.targets = index(value["targets"])
        self.fragments = index(value["pathFragments"])
        self.artifacts = index(value["artifacts"])
        self.depsets = index(value["depSetOfFiles"])
        self.paths, self.inputs = {}, {}
        self.action_input_cache, self.action_path_cache = {}, {}
        self.path_ids = None
        self.producers, self.claims = {}, {}
        for action in self.actions:
            for number in action.get("outputIds", []):
                number = int(number)
                path = self.path(number)
                self.claims.setdefault(path, []).append((number, action))
                self.producers.setdefault(number, []).append(action)

    def path(self, number):
        number = int(number)
        if number in self.paths:
            return self.paths[number]
        parts, seen = [], set()
        fragment = int(self.artifacts[number]["pathFragmentId"])
        while fragment:
            require(fragment not in seen, "cyclic artifact path")
            seen.add(fragment)
            item = self.fragments[fragment]
            part = item["label"]
            require(part not in ("", ".", "..") and "/" not in part,
                    "invalid artifact path fragment")
            parts.append(part)
            fragment = int(item.get("parentId", 0))
        result = "/".join(reversed(parts))
        self.paths[number] = result
        return result

    def dep_ids(self, number, ancestors):
        number = int(number)
        require(number not in ancestors, "cyclic analysis input depset")
        if number not in self.inputs:
            entry = self.depsets[number]
            direct = [int(item) for item in entry.get("directArtifactIds", [])]
            require(len(direct)==len(set(direct)), "repeated directly declared artifact")
            ids = set(direct)
            for child in entry.get("transitiveDepSetIds", []):
                ids.update(self.dep_ids(child, ancestors | {number}))
            self.inputs[number] = ids
        return self.inputs[number]

    def action_inputs(self, action):
        key = id(action)
        if key not in self.action_input_cache:
            result = set()
            for number in action.get("inputDepSetIds", []):
                result.update(self.dep_ids(number, set()))
            self.action_input_cache[key] = result
        return self.action_input_cache[key]

    def inputs_named(self, action, path):
        key = id(action)
        if key not in self.action_path_cache:
            indexed_paths = {}
            for number in self.action_inputs(action):
                indexed_paths.setdefault(self.path(number), set()).add(number)
            self.action_path_cache[key] = indexed_paths
        return self.action_path_cache[key].get(path, set())

    def declared(self, action, path):
        ids = self.inputs_named(action, path)
        require(len(ids) == 1, "missing or competing exact declared input")
        return next(iter(ids))

    def producer(self, number):
        claims = self.claims.get(self.path(number), [])
        require(len(claims) == 1 and claims[0][0] == number
                and len(self.producers.get(number, [])) == 1,
                "missing or competing exact producer ID")
        return claims[0][1]

    def source(self, action, path):
        number = self.declared(action, path)
        if self.path_ids is None:
            self.path_ids = {}
            for i in self.artifacts:
                self.path_ids.setdefault(self.path(i), set()).add(i)
        require(self.path_ids.get(path) == {number} and not self.claims.get(path),
                "source input unexpectedly generated or detached")
        return number

    def owner(self, action):
        return self.targets[int(action["targetId"])]["label"]


def expanded_args(action):
    params = {}
    for item in action.get("paramFiles", []):
        name = item["execPath"]
        require(name not in params, "duplicate parameter file")
        params[name] = item["arguments"]
    used = set()

    def expand(arguments, seen):
        for arg in arguments:
            if arg.startswith("@"):
                name = arg[1:]
                require(name in params and name not in seen and name not in used,
                        "unresolved, cyclic or repeated parameter file")
                used.add(name)
                yield from expand(params[name], seen | {name})
            else:
                yield arg

    arguments = list(expand(action["arguments"], set()))
    require(used == set(params), "unexpanded action parameter file")
    return arguments


def values(arguments, flag):
    require(not any(arg.startswith(flag + "=") for arg in arguments),
            "unexpected flag syntax")
    result = []
    for i, arg in enumerate(arguments):
        if arg == flag:
            require(i + 1 < len(arguments) and not arguments[i + 1].startswith("--"),
                    "missing flag value")
            result.append(arguments[i + 1])
    require(len(result) == len(set(result)), "repeated flag value")
    return result


def one(arguments, flag):
    result = values(arguments, flag)
    require(len(result) == 1, "missing or repeated required flag")
    return result[0]


def paths_of(graph, ids, suffix):
    return {i for i in ids if graph.path(i).endswith(suffix)}


def bind_arg(graph, action, arguments, number):
    path = graph.path(number)
    require(graph.declared(action, path) == number and arguments.count(path) == 1,
            "detached or repeated exact producer input")



def digest(value):
    return hashlib.sha256(json.dumps(value,separators=(",",":"),sort_keys=True).encode()).hexdigest()


def exact_environment(action,wanted):
    values=action.get("environmentVariables",[])
    require(len(values)==len(wanted) and all(set(x)=={"key","value"} for x in values)
            and {x["key"]:x["value"] for x in values}==wanted,"wrong exact action environment")


def closure(crates):
    ordered=[]
    def visit(crate):
        for dependency in DIRECT[crate]: visit(dependency)
        if crate not in ordered: ordered.append(crate)
    for crate in crates: visit(crate)
    return ordered


def unique(words):
    return list(dict.fromkeys(words))


def pins():
    source=json.loads((ROOT/"source-pins.json").read_text(encoding="utf-8"))
    proof=json.loads((ROOT/"proof-inputs.json").read_text(encoding="utf-8"))
    require(source["version"]==1 and proof["version"]==1
            and proof["rattle"]=="3237c1496bb7566637d2bacf51c67d8c984d4e56",
            "wrong exact proof pins")
    rows={}
    for name in STD_ORDER:
        rows[name]=[x[0] for x in proof["standard"][name]["files"]]
    for name,folder in SOURCE_SPEC.items():
        prefix="packages/"+folder+"/"
        rows[name]=[x["path"][len(prefix):] for x in source["provider"]["files"] if x["path"].startswith(prefix)]
    rows["fang"]=[x["path"] for x in source["codec_root"]["files"]]
    prefix="packages/atuin-auth-codec/"
    rows["atuin_auth_codec"]=[x["path"][len(prefix):] for x in source["codec_local"]]
    rows[APP]=["src/main.rt","src/policy.rt","src/coordinator.rt","proofs/Lib.antt"]
    require(set(rows)==set(DIRECT),"wrong exact crate source roles")
    for value in rows.values(): require(len(value)==len(set(value)),"competing crate source path")
    logic=proof["logic"]
    require(len(logic)==42 and sum(len(x["files"]) for x in logic)==1759
            and [logic[i]["name"] for i in (15,16,36,37,40,41)]==
            ["RattleRoutines","RattleCallTable","RattleSwapping","text","RattleReordering","RattleLinuxHost"]
            and logic[16]["place"] is None and len({x["name"] for x in logic})==42,
            "wrong pinned logic inventory")
    return rows,logic


def scan(args, allowed, booleans):
    """No unknown, equal-sign, duplicated selectors or positional decoys."""
    flags={};bits=[];pos=[]
    i=2
    while i<len(args):
        word=args[i]
        if word in booleans:
            require(word not in bits,"repeated exact proof switch")
            bits.append(word);i+=1
        elif word in allowed:
            require(i+1<len(args) and not args[i+1].startswith("--"),"missing exact proof flag value")
            flags.setdefault(word,[]).append(args[i+1]);i+=2
        else:
            require(not word.startswith("-"),"unexpected exact proof flag")
            pos.append(word);i+=1
    require(all(len(v)==len(set(v)) for v in flags.values()),"repeated proof flag value")
    return flags,set(bits),pos


def check(value,ledger_text):
    if ledger_text is not None: verify_ledger(ledger_text)
    source_rows,logic_spec=pins()
    graph=Graph(value)
    graph.path_ids={}
    for number in graph.artifacts: graph.path_ids.setdefault(graph.path(number),set()).add(number)
    picked={};used_action_ids=set();records={}
    def role(path,owner,mnemonic=None):
        ids=graph.path_ids.get(path,set())
        require(len(ids)==1,"missing or competing exact output")
        number=next(iter(ids));action=graph.producer(number)
        tree=leaf(path) in ("checked_logic","checked_linux_logic")
        require(graph.artifacts[number].get("isTreeArtifact",False) is tree,"wrong exact output artifact kind")
        require(graph.owner(action).lstrip("@")==owner.lstrip("@")
                and (mnemonic is None or action["mnemonic"]==mnemonic),"wrong exact producer owner or mnemonic")
        used_action_ids.add(id(action))
        return number,action
    def output(action,path):
        ids=graph.path_ids.get(path,set())
        require(len(ids)==1,"missing or competing exact side output")
        i=next(iter(ids))
        tree=path.endswith(".cache") or leaf(path) in ("checked_logic","checked_linux_logic")
        require(graph.artifacts[i].get("isTreeArtifact",False) is tree,"wrong exact output artifact kind")
        require(i in {int(x) for x in action["outputIds"]} and graph.producer(i) is action,
                "detached exact side producer")
        return i
    def outputs(action,paths):
        result={path:output(action,path) for path in paths}
        require(set(result.values())==set(map(int,action["outputIds"]))
                and len(action["outputIds"])==len(result),"wrong complete output closure")
        return result
    def complete(action,ids):
        require(graph.action_inputs(action)==set(ids),"wrong complete declared input closure")
        require(not set(ids).intersection(map(int,action["outputIds"])),"producer consumes own output")
    def bound(action,path,expected):
        n=graph.declared(action,path)
        require(n==expected and graph.path_ids.get(path)=={n},"detached exact input identity")
        return n
    def collect(action,paths):
        result={graph.source(action,path) for path in paths}
        require(all(graph.artifacts[x].get("isTreeArtifact",False) is False for x in result),"wrong original source artifact kind")
        return result
    def record(name,number,action,ids):
        records[name]={"output_id":number,"input_count":len(ids),"input_ids_sha256":digest(sorted(ids)),
                       "argument_sha256":digest(expanded_args(action))}
    candidates=[(path,entries) for path,entries in graph.claims.items() if leaf(path)==PROGRAM+".verdict"]
    require(len(candidates)==1,"missing or competing conditional verdict path")
    directory=str(PurePosixPath(candidates[0][0]).parent)
    dp=PurePosixPath(directory)
    require(len(dp.parts)==3 and dp.parts[0]=="bazel-out" and dp.parts[-1]=="bin"
            and re.fullmatch(r"[A-Za-z0-9._+~-]+",dp.parts[1]),"wrong exact configured output dir")
    repo="rattle+"
    ext=directory+"/external/"
    compiler_path=ext+repo+"/rattle"
    compiler,caction=role(compiler_path,"@@"+repo+"//:bootstrapped","Genrule")
    csource="external/"+repo+"/build/rattle";setup="external/bazel_tools/tools/genrule/genrule-setup.sh"
    cids=collect(caction,[csource,setup])
    complete(caction,cids);outputs(caction,[compiler_path])
    require(expanded_args(caction)==["/bin/bash","-c","source "+setup+"; cp "+csource+" "+compiler_path],
            "wrong exact bootstrapped compiler shell")
    exact_environment(caction,GENRULE);record("compiler",compiler,caction,cids)

    # Exact four hash stages and two checked-logic actions, with original
    # source inventory from the immutable pinned Rattle source roots.
    root_paths={x["name"]:("external/"+repo+"+call_table+call_table/src" if x["place"] is None
                 else "external/"+repo+"/"+x["place"]) for x in logic_spec}
    script="external/"+repo+"/bazel/hash_library.sh"
    logicdir=ext+repo+"/bazel/"
    hash_ids={};logic_ids={};source_sets={};root_words={}
    inherited=set();prior=None
    for stage,start,end,added,total in (("compiler_logic",0,16,494,494),("stated_logic",16,37,1017,1511),
                                        ("logic",37,41,238,1749),("linux_logic",41,42,10,1759)):
        path=logicdir+stage+".hashes"
        number,action=role(path,"@@"+repo+"//bazel:"+stage,"Action")
        current=set();commands=[]
        script_id=graph.source(action,script)
        if prior is not None: commands.append("cat "+graph.path(prior))
        for item in logic_spec[start:end]:
            name=item["name"];place=root_paths[name];rel=item["files"]
            require(len(rel)==len(set(rel)) and all(re.fullmatch(r"[A-Za-z0-9_/]+\.antt",x) for x in rel),
                    "wrong exact logical source spelling")
            ids=collect(action,[place+"/"+x for x in rel])
            require(not current.intersection(ids),"competing logical source")
            current |= ids
            commands.append("bash "+script+" "+name+" '"+place+"' "+" ".join(rel))
        shell="set -e\nexec > "+path+"\n"+"\n".join(commands)
        require(expanded_args(action)==["/bin/bash","-c",shell],"wrong exact logical hash shell")
        inputs=current|{script_id}|({prior} if prior is not None else set())
        complete(action,inputs);outputs(action,[path]);exact_environment(action,{})
        require(not inherited.intersection(current) and len(current)==added,"wrong logical stage sources")
        inherited |= current
        require(len(inherited)==total,"wrong exact cumulative logical sources")
        hash_ids[stage]=number
        record(stage+"-hash",number,action,inputs)
        if stage in ("logic","linux_logic"):
            linux=stage=="linux_logic"
            source_sets[linux]=set(inherited)
            root_words[linux]=[x["name"]+"="+root_paths[x["name"]] for x in logic_spec[:end]]
        prior=number

    for linux in (False,True):
        name="checked_linux_logic" if linux else "checked_logic"
        path=logicdir+name
        number,action=role(path,"@@"+repo+"//bazel:"+name,"RattleLogic")
        h=hash_ids["linux_logic" if linux else "logic"]
        shell=["set -e"]
        if linux:
            base=graph.path(logic_ids[False])
            shell += ["cp -RL "+base+"/. "+path,"chmod -R u+w "+path]
        shell+=['exec '+compiler_path+' "$@"']
        expected=["/bin/bash","-c","\n".join(shell),"","logic","--crate-name",name,
                  "--output",path,"--threads","12","--logic-hashes",graph.path(h)]
        for word in root_words[linux]: expected += ["--logic",word]
        require(expanded_args(action)==expected,"wrong exact checked logic shell")
        inputs=source_sets[linux]|{compiler,h}|({logic_ids[False]} if linux else set())
        complete(action,inputs);outputs(action,[path]);exact_environment(action,MALLOC)
        logic_ids[linux]=number;record(name,number,action,inputs)

    def crate_directory(crate):
        if crate==APP: return directory
        if crate in STD_ORDER: return ext+repo+"/library/"+crate
        return ext+crate+"+"
    def prefix(crate):
        return crate_directory(crate)+"/"+crate
    def crate_owner(crate):
        if crate==APP:return "//:"+crate
        if crate in STD_ORDER:return "@@"+repo+"//library/"+crate+":"+crate
        return "@@"+crate+"+//:"+crate
    def source_prefix(crate):
        if crate==APP:return ""
        if crate in STD_ORDER:return "external/"+repo+"/library/"+crate+"/"
        return "external/"+crate+"+/"
    def source_shape(crate):
        root=source_prefix(crate)+("src/main.rt" if crate==APP else "src/lib.rt")
        rel=source_rows[crate];base=source_prefix(crate)
        src=[base+x for x in rel if x.startswith("src/")]
        require(root in src,"missing exact crate root source")
        specs=[x for x in rel if x.startswith(("specs/","lemmas/")) and x.endswith(".antt")]
        proofs=[x for x in rel if x.startswith("proofs/") and x.endswith(".antt")]
        specs += [x for x in proofs if x=="proofs/Impls.antt" or x.startswith("proofs/Impls/")]
        return root,src,specs,proofs
    def antt_words(crate,paths,kind):
        named=[]
        for rel in paths:
            if kind=="proofs": name=rel.removeprefix("proofs/")
            elif rel.startswith("lemmas/"): name="Lemmas/"+rel.removeprefix("lemmas/")
            elif rel.startswith("proofs/"): name="../"+rel
            else: name=rel.removeprefix("specs/")
            named.append(name+"="+source_prefix(crate)+rel)
        return named
    # Every active crate source, contract, theorem, typing, body and interface
    # must have exactly this configured producer and not a selected basename.
    order=closure([APP])
    require(set(order)==set(DIRECT),"wrong dependency closure")
    for crate in order:
        for extn,mnemonic in ROLES.items():
            n,a=role(prefix(crate)+"."+extn,crate_owner(crate),mnemonic)
            picked[(crate,extn)]=(n,a)
    require(len({x[0] for x in picked.values()})==len(picked),"competing crate role IDs")

    def primary(crate,extension):
        return picked[(crate,extension)][0]
    def side(crate,extension,ending):
        n,a=picked[(crate,extension)]
        if extension in ("rti","rtb"):
            path=str(PurePosixPath(graph.path(n)).with_suffix(ending))
        else:path=graph.path(n)+ending
        return output(a,path)
    def use(action,crate,extension):
        n=primary(crate,extension);return bound(action,graph.path(n),n)
    def use_side(action,crate,extension,ending):
        n=side(crate,extension,ending);return bound(action,graph.path(n),n)
    def expected_std_below(crate):
        return [x for x in closure(DIRECT[crate]) if x in STD_ORDER]
    def check_options(args,action,flags,bits,pos):
        observed,switches,words=scan(args,set(flags),set(bits))
        require(set(observed)==set(flags) and switches==set(bits) and words==pos,
                "wrong complete exact proof option inventory")
        # Order of list-valued input flags is significant except AnTT and
        # contract selectors, whose pinned set and adjacent words suffice.
        for option,expected in flags.items():
            got=observed[option]
            if option in ("--contracts","--antt"):
                require(set(got)==set(expected) and len(got)==len(expected),"wrong exact proof selector set")
            elif option=="--library-crates":
                require(len(got)==1 and set(got[0].split(","))==set(expected[0].split(","))
                        and len(got[0].split(","))==len(expected[0].split(",")),"wrong standard library selection")
            else: require(got==expected,"wrong exact ordered proof selector")
        exact_environment(action,MALLOC)

    for crate in order:
        root,src,specs,proofs=source_shape(crate)
        deps=DIRECT[crate]
        below=closure(deps)
        std=expected_std_below(crate)
        direct=unique(std+list(deps))
        crate_name=crate.split(".")[0]
        for extension,step in (("rti","interface"),("rtb","bodies"),("contracts","contracts"),
                               ("theorem","theorem"),("typing","typing")):
            n,action=picked[(crate,extension)]
            path=graph.path(n);args=expanded_args(action)
            require(args[:2]==[compiler_path,step],"wrong exact scoped compiler or step")
            inputs={bound(action,compiler_path,compiler)}
            flags={"--crate-name":[crate_name],"--output":[path],
                   "--threads":["1" if step in ("interface","bodies") else "12"]}
            bits=[];position=[]
            libs=(std if step=="contracts" else [])+([crate] if crate in STD_ORDER else [])
            if libs:flags["--library-crates"]=[",".join(libs)]
            if step in ("interface","bodies","contracts","theorem"):
                inputs |= collect(action,src)
                if deps:
                    flags["--interface"]=[graph.path(primary(x,"rti")) for x in deps]
                    inputs |= {use(action,x,"rti") for x in deps}
                    if crate in CONST or step in ("interface","bodies"):
                        flags["--codegen-interface"]=[graph.path(side(x,"rti",".rtc")) for x in deps]
                        inputs |= {use_side(action,x,"rti",".rtc") for x in deps}
            if step in ("interface","bodies"):
                sidepath=str(PurePosixPath(path).with_suffix(".rtc" if step=="interface" else ".rtg"))
                outflag="--codegen-output" if step=="interface" else "--export-output"
                flags[outflag]=[sidepath];position=[root]
                outputs(action,[path,sidepath])
            else:
                h=hash_ids["logic"];logic=logic_ids[False]
                flags.update({"--logic-hashes":[graph.path(h)],"--checked-logic":[graph.path(logic)],
                              "--logic":root_words[False]})
                inputs|=source_sets[False]|{bound(action,graph.path(h),h),bound(action,graph.path(logic),logic)}
                if step in ("contracts","theorem"):
                    flags["--untracked"]=[root]
                    require(args[-2:]==["--untracked",root] and args.count(root)==1,
                            "detached exact final original root")
                    if crate in DEPTH:flags["--max-type-depth"]=[str(DEPTH[crate])]
                    selected=direct+([crate] if step=="theorem" else [])
                    if selected:
                        flags["--contracts"]=[graph.path(primary(x,"contracts")) for x in selected]
                        for x in selected:
                            inputs|={use(action,x,"contracts"),use_side(action,x,"contracts",".below")}
                            if x==crate:inputs.add(use_side(action,x,"contracts",".records"))
                    ant=specs if step=="contracts" else proofs
                    if ant:
                        flags["--antt"]=antt_words(crate,ant,"specs" if step=="contracts" else "proofs")
                        inputs|=collect(action,[source_prefix(crate)+x for x in ant])
                    if step=="theorem" and crate in STD_ORDER:
                        bits.append("--sliced")
                        if crate in STD_UNPROVED:flags["--unproved-module"]=list(STD_UNPROVED[crate])
                    suffixes=SIDE if step=="contracts" else (".cache",)
                    outputs(action,[path]+[path+x for x in suffixes])
                else:
                    if below:
                        flags["--contracts"]=[graph.path(primary(x,"contracts")) for x in below]
                        for x in below:inputs|={use(action,x,"contracts"),use_side(action,x,"contracts",".layouts")}
                    theorem=primary(crate,"theorem")
                    inputs.add(use(action,crate,"theorem"));position=[graph.path(theorem)]
                    if crate in STD_ORDER:bits.append("--sliced")
                    outputs(action,[path,path+".cache"])
            check_options(args,action,flags,bits,position)
            complete(action,inputs);record(crate+"."+extension,n,action,inputs)

    # This fixture is an expressly conditional binary, using the exact
    # already approved provider image and the exact transitive proof/body
    # closure. No extra axiom or fallback, unproved, debug or profile flag.
    verdict_path=directory+"/"+PROGRAM+".verdict"
    verdict,action=role(verdict_path,"//:"+PROGRAM,"RattleVerdict")
    args=expanded_args(action);require(args[:2]==[compiler_path,"verdict"],"wrong actual verdict compiler")
    h=hash_ids["linux_logic"];logic=logic_ids[True]
    image_path=directory+"/"+PROGRAM+"_image"
    image,image_action=role(image_path,"//:"+PROGRAM+"_image","Rustc")
    require(image in graph.action_inputs(action) and graph.declared(action,image_path)==image,
            "detached exact conditional image")
    expected_flags={"--crate-name":[PROGRAM],"--output":[verdict_path],"--threads":["12"],
        "--logic-hashes":[graph.path(h)],"--checked-logic":[graph.path(logic)],"--logic":root_words[True],
        "--axiom":AXIOM_SCOPES,"--image":[image_path],"--foreign-stack":["524288"],
        "--bodies":[graph.path(primary(x,"rtb")) for x in order]}
    expected_proofs=[graph.path(primary(x,"theorem" if x in STD_ORDER else "typing")) for x in order]
    check_options(args,action,expected_flags,["--no-fallback"],expected_proofs)
    inputs=source_sets[True]|{compiler,h,logic,image}
    for x in order:
        inputs|={use(action,x,"rtb"),use(action,x,"theorem" if x in STD_ORDER else "typing")}
    complete(action,inputs)
    ledger_id=outputs(action,[verdict_path,verdict_path+".cache",verdict_path+".axioms"])[verdict_path+".axioms"]
    record("verdict",verdict,action,inputs)

    publication_path=directory+"/"+PROGRAM
    published,paction=role(publication_path,"//:"+PROGRAM,"RattlePublish")
    require(expanded_args(paction)==["/bin/bash","-c",'cp "$1" "$2"',"",verdict_path,publication_path],
            "wrong exact conditional publication command")
    complete(paction,{verdict});outputs(paction,[publication_path]);exact_environment(paction,{})
    record("published",published,paction,{verdict})
    require(len(used_action_ids)==len(graph.actions),"unexpected selected graph producer")
    return {"role_count":len(records),"roles":records,"approved_foreign_contracts":11,
        "explicit_no_fallback":True,"configuration":dp.parts[1],"rattle_repo":repo,
        "selected_paths":{"compiler":compiler_path,"compiler_source":csource,
                          "image":image_path,"verdict":verdict_path,"ledger":verdict_path+".axioms",
                          "publication":publication_path},
        "selected_ids":{"compiler":compiler,"image":image,"verdict":verdict,
                        "ledger":ledger_id,"publication":published},
        "body_and_proof_order":order,"source_role_count":len(order),
        "actual_image_producer_sha256":digest(expanded_args(image_action))}
LEDGER_HEADER = "this verdict is conditional: the program's MIR keeps `main`'s contract if these axioms hold"
LEDGER_FOOTER = ["Each also says that what it gives is valid at its type, and that it doesn't exit unless it is unconfined.","No theorem covers the executable. It also trusts the backend, the link, libc and all other code in the image."]
LEDGER_BLOCKS = [
    [
        "axiom fang_tls_openssl::ffi::fang_tls_open, of the symbol `fang_tls_open`",
        "    // Its type is `fn(i32, core::slice::RefSlice<'0, u8>, core::slice::RefSlice<'1, u8>, u64, &'2 mut i32) -> u64`.",
        "    pub safe fn fang_tls_open(fd: i32, identity: &[u8], ca_file: &[u8], timeout_ms: u64, error: &mut i32) -> u64;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_tls_read, of the symbol `fang_tls_read`",
        "    // Its type is `fn(u64, core::slice::MutSlice<'0, u8>, u64) -> i32`.",
        "    pub safe fn fang_tls_read(handle: u64, data: &mut [u8], timeout_ms: u64) -> i32;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_tls_write, of the symbol `fang_tls_write`",
        "    // Its type is `fn(u64, core::slice::RefSlice<'0, u8>, u64) -> i32`.",
        "    pub safe fn fang_tls_write(handle: u64, data: &[u8], timeout_ms: u64) -> i32;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_tls_close, of the symbol `fang_tls_close`",
        "    // Its type is `fn(u64) -> ()`.",
        "    pub safe fn fang_tls_close(handle: u64);"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_crypto_sha256, of the symbol `fang_crypto_sha256`",
        "    // Its type is `fn(core::slice::RefSlice<'0, u8>, core::slice::MutSlice<'1, u8>) -> bool`.",
        "    pub safe fn fang_crypto_sha256(data: &[u8], output: &mut [u8]) -> bool;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_crypto_hmac_sha256, of the symbol `fang_crypto_hmac_sha256`",
        "    // Its type is `fn(core::slice::RefSlice<'0, u8>, core::slice::RefSlice<'1, u8>, core::slice::MutSlice<'2, u8>) -> bool`.",
        "    pub safe fn fang_crypto_hmac_sha256(key: &[u8], data: &[u8], output: &mut [u8]) -> bool;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_crypto_pbkdf2_sha256, of the symbol `fang_crypto_pbkdf2_sha256`",
        "    // Its type is `fn(core::slice::RefSlice<'0, u8>, core::slice::RefSlice<'1, u8>, u32, core::slice::MutSlice<'2, u8>) -> bool`.",
        "    pub safe fn fang_crypto_pbkdf2_sha256(password: &[u8], salt: &[u8], iterations: u32, output: &mut [u8]) -> bool;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_crypto_random_fill, of the symbol `fang_crypto_random_fill`",
        "    // Its type is `fn(core::slice::MutSlice<'0, u8>) -> bool`.",
        "    pub safe fn fang_crypto_random_fill(output: &mut [u8]) -> bool;"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_crypto_cleanse, of the symbol `fang_crypto_cleanse`",
        "    // Its type is `fn(core::slice::MutSlice<'0, u8>) -> ()`.",
        "    pub safe fn fang_crypto_cleanse(data: &mut [u8]);"
    ],
    [
        "axiom fang_tls_openssl::ffi::fang_crypto_constant_time_eq, of the symbol `fang_crypto_constant_time_eq`",
        "    // Its type is `fn(core::slice::RefSlice<'0, u8>, core::slice::RefSlice<'1, u8>) -> bool`.",
        "    pub safe fn fang_crypto_constant_time_eq(a: &[u8], b: &[u8]) -> bool;"
    ],
    [
        "axiom fang_password::ffi::fang_password_argon2id_atuin, of the symbol `fang_password_argon2id_atuin`",
        "    // Its type is `fn(core::slice::RefSlice<'0, u8>, core::slice::RefSlice<'1, u8>, core::slice::MutSlice<'2, u8>) -> u32`.",
        "    pub safe fn fang_password_argon2id_atuin(password: &[u8], salt: &[u8], output: &mut [u8]) -> u32;"
    ]
]

def verify_ledger(text):
    lines = [line for line in text.splitlines() if line.strip()]
    require(len(lines) == 1 + 3 * len(AXIOMS) + len(LEDGER_FOOTER)
            and lines[0] == LEDGER_HEADER and lines[-2:] == LEDGER_FOOTER,
            "conditional ledger header, footer or line count mismatch")
    blocks = [lines[i:i+3] for i in range(1, len(lines)-2, 3)]
    require(sorted(blocks) == sorted(LEDGER_BLOCKS), "conditional ledger declaration or type mismatch")

def ledger_controls():
    lines = [LEDGER_HEADER] + [line for block in LEDGER_BLOCKS for line in block] + LEDGER_FOOTER
    verify_ledger("\n".join(lines))
    variants = [lines[1:], lines[:-1], lines + ["unexpected"],
                lines[:1] + lines[1:4] + lines[1:],
                lines[:2] + ["    // Its type is changed."] + lines[3:]]
    for bad in variants:
        try:
            verify_ledger("\n".join(bad))
        except AssertionError:
            continue
        raise AssertionError("malformed conditional axiom ledger accepted")
    return len(variants)



def exact_json(raw):
    def pairs(items):
        result={}
        for key,value in items:
            require(key not in result,"competing graph JSON key")
            result[key]=value
        return result
    def constant(_): raise AssertionError("nonfinite graph JSON number")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)


# This independently enumerated receipt roster includes every actual graph
# mutation, not just a count that could silently accept repeated or foreign IDs.
GRAPH_CONTROL_NAMES=(
    "detached-original-0","detached-original-1","detached-original-2",
    "detached-original-3","detached-original-4","detached-original-5",
    "detached-original-6","detached-original-7","detached-original-8",
    "wrong-fixture-compiler-output","wrong-threads","wrong-typing-final",
    "detached-codec-typing","detached-codec-body","detached-codec-interface",
    "extra-verdict-side","unknown-flag","missing-no-fallback","missing-axiom",
    "wrong-axiom","wrong-foreign-stack","wrong-lib-producer","wrong-proof-environment",
    "wrong-compiler_logic-hash-producer","wrong-stated_logic-hash-producer",
    "wrong-logic-hash-producer","wrong-linux_logic-hash-producer",
    "detached-compiler-logic-original","wrong-checked-hash-shell",
    "wrong-checked-logic-shell","wrong-compiler-shell","detached-conditional-image",
    "wrong-publish-command","wrong-checked-logic-artifact-kind",
)


def verify_graph_receipts(names):
    require(len(GRAPH_CONTROL_NAMES)==34 and len(set(GRAPH_CONTROL_NAMES))==34
            and type(names) is list and len(names)==34
            and all(type(name) is str for name in names) and len(set(names))==34
            and tuple(names)==GRAPH_CONTROL_NAMES,"wrong exact graph control roster")


def receipt_controls():
    good=list(GRAPH_CONTROL_NAMES)
    verify_graph_receipts(good)
    bad=(good[:30],good[:-1],good+[good[-1]],
         good[:-1]+[good[0]],[good[1],good[0],*good[2:]],
         good[:-1]+["foreign-graph-control"],good[:-1]+[True])
    for names in bad:
        try:verify_graph_receipts(names)
        except AssertionError as failure:
            require(str(failure)=="wrong exact graph control roster",
                    "wrong graph receipt control refusal")
            continue
        raise AssertionError("corrupt graph control receipt accepted")
    return len(bad)


def controls(value,report,ledger):
    g=Graph(value)
    cfg="bazel-out/"+report["configuration"]+"/bin/"
    ext=cfg+"external/";names=[]
    def action_at(path):
        n,a=g.claims[path][0]
        return n,a,value["actions"].index(a)
    def args_change(path,operation):
        _,a,i=action_at(path)
        updated=copy.deepcopy(a)
        updated["arguments"]=operation(expanded_args(a))
        updated.pop("paramFiles",None)
        actions=list(value["actions"]);actions[i]=updated
        return dict(value,actions=actions)
    def set_change(path,operation):
        _,a,i=action_at(path)
        updated=copy.deepcopy(a);items=operation(set(g.action_inputs(a)))
        ds=max(map(int,g.depsets))+1
        updated["inputDepSetIds"]=[ds]
        actions=list(value["actions"]);actions[i]=updated
        sets=list(value["depSetOfFiles"])+[{"id":ds,"directArtifactIds":sorted(items)}]
        return dict(value,actions=actions,depSetOfFiles=sets)
    def drop_at(path,word):
        def replace(args):
            index=args.index(word)
            return args[:index]+args[index+1:]
        return args_change(path,replace)
    def remove_flag(path,flag):
        def replace(args):
            index=args.index(flag)
            return args[:index]+args[index+2:]
        return args_change(path,replace)
    def flag_value_change(path,flag,new):
        def change(args):args[args.index(flag)+1]=new;return args
        return args_change(path,change)
    def detached(path,source):
        _,a,_=action_at(path)
        old=g.declared(a,source)
        return set_change(path,lambda items:items-{old})
    def add_input(path,source):
        number=g.claims[source][0][0]
        return set_change(path,lambda items:items|{number})
    def mutate(path,change):
        _,a,i=action_at(path)
        altered=copy.deepcopy(a);change(altered)
        actions=list(value["actions"]);actions[i]=altered
        return dict(value,actions=actions)
    def reject(name,changed,reason):
        try:check(changed,ledger)
        except AssertionError as error:
            require(str(error)==reason,"wrong graph control refusal category")
            names.append(name);return
        raise AssertionError("graph control accepted")
    app=cfg+APP
    codec=ext+"atuin_auth_codec+/atuin_auth_codec"
    fj=ext+"fang+/fang"
    verdict=cfg+PROGRAM+".verdict"
    pub=cfg+PROGRAM
    # Compare complete equivalent expanded argv before corruptions; no
    # synthetic graph standing in for the actual selected action closure.
    expanded=[]
    for action in value["actions"]:
        changed=copy.deepcopy(action);changed["arguments"]=expanded_args(action);changed.pop("paramFiles",None)
        expanded.append(changed)
    require(check(dict(value,actions=expanded),ledger)==report,"expanded equivalent graph differs")
    # A no-op is accepted by the verifier and therefore must fail the
    # negative runner, never appear as an extra successful rejection receipt.
    try:
        reject("accepted-noop-sentinel",value,"wrong exact producer owner or mnemonic")
    except AssertionError as failure:
        require(str(failure)=="graph control accepted" and not names,
                "accepted graph no-op was miscounted")
    else:
        raise AssertionError("accepted graph no-op was silently counted")

    for name,role,source in (
        ("detached-original-0",app+".theorem","src/coordinator.rt"),
        ("detached-original-1",app+".contracts","src/main.rt"),
        ("detached-original-2",app+".rtb","src/policy.rt"),
        ("detached-original-3",codec+".theorem","external/atuin_auth_codec+/src/flow.rt"),
        ("detached-original-4",codec+".contracts","external/atuin_auth_codec+/src/lib.rt"),
        ("detached-original-5",codec+".rti","external/atuin_auth_codec+/src/policy.rt"),
        ("detached-original-6",fj+".theorem","external/fang+/src/lib.rt"),
        ("detached-original-7",ext+"fang_postgres+/fang_postgres.theorem","external/fang_postgres+/src/dml.rt"),
        ("detached-original-8",ext+"fang_password+/fang_password.theorem","external/fang_password+/src/workers.rt")):
        reject(name,detached(role,source),"missing or competing exact declared input")
    reject("wrong-fixture-compiler-output",flag_value_change(app+".theorem","--output",app+".typing"),
           "wrong exact ordered proof selector")
    reject("wrong-threads",flag_value_change(codec+".theorem","--threads","1"),"wrong exact ordered proof selector")
    reject("wrong-typing-final",args_change(codec+".typing",lambda a:a[:-1]+[fj+".theorem"]),
           "wrong complete exact proof option inventory")
    reject("detached-codec-typing",detached(verdict,codec+".typing"),"missing or competing exact declared input")
    reject("detached-codec-body",detached(verdict,codec+".rtb"),"missing or competing exact declared input")
    reject("detached-codec-interface",detached(app+".contracts",codec+".rti"),"missing or competing exact declared input")
    reject("extra-verdict-side",add_input(verdict,codec+".theorem"),"wrong complete declared input closure")
    reject("unknown-flag",args_change(verdict,lambda a:a+["--fallback","decoy"]),"unexpected exact proof flag")
    reject("missing-no-fallback",drop_at(verdict,"--no-fallback"),"wrong complete exact proof option inventory")
    reject("missing-axiom",remove_flag(verdict,"--axiom"),"wrong exact ordered proof selector")
    reject("wrong-axiom",flag_value_change(verdict,"--axiom","decoy::ffi::*"),"wrong exact ordered proof selector")
    reject("wrong-foreign-stack",flag_value_change(verdict,"--foreign-stack","1"),"wrong exact ordered proof selector")
    reject("wrong-lib-producer",mutate(codec+".theorem",lambda a:a.update(mnemonic="RattleTyping")),
           "wrong exact producer owner or mnemonic")
    reject("wrong-proof-environment",mutate(app+".theorem",lambda a:a.update(environmentVariables=[])),
           "wrong exact action environment")
    for stage in ("compiler_logic","stated_logic","logic","linux_logic"):
        reject("wrong-"+stage+"-hash-producer",
               mutate(ext+"rattle+/bazel/"+stage+".hashes",lambda a:a.update(mnemonic="RattleLogic")),
               "wrong exact producer owner or mnemonic")
    # The pinned compiler-logic root std starts with this exact original
    # AnTT input. Removing its declared artifact without changing the shell
    # proves the actual source input, not a matching command text, is required.
    reject("detached-compiler-logic-original",
           detached(ext+"rattle+/bazel/compiler_logic.hashes","external/rattle+/antt/lib/src/Algebra.antt"),
           "missing or competing exact declared input")
    reject("wrong-checked-hash-shell",args_change(ext+"rattle+/bazel/logic.hashes",lambda a:a[:2]+[a[2]+"\n:"]),
           "wrong exact logical hash shell")
    reject("wrong-checked-logic-shell",args_change(ext+"rattle+/bazel/checked_logic",lambda a:a[:2]+[a[2]+"\n:"]+a[3:]),
           "wrong exact checked logic shell")
    reject("wrong-compiler-shell",args_change(ext+"rattle+/rattle",lambda a:a[:2]+[a[2]+"; :"]),
           "wrong exact bootstrapped compiler shell")
    reject("detached-conditional-image",detached(verdict,cfg+PROGRAM+"_image"),"detached exact conditional image")
    reject("wrong-publish-command",args_change(pub,lambda a:a[:-2]+[codec+".typing",a[-1]]),
           "wrong exact conditional publication command")
    tree_id=g.claims[ext+"rattle+/bazel/checked_logic"][0][0]
    bad_artifacts=[dict(item,isTreeArtifact=False) if int(item["id"])==tree_id else item for item in value["artifacts"]]
    reject("wrong-checked-logic-artifact-kind",dict(value,artifacts=bad_artifacts),"wrong exact output artifact kind")
    verify_graph_receipts(names)
    return names


def main():
    if len(sys.argv)!=8 or sys.argv[1] not in ("plan","verify"):
        raise SystemExit("usage: check-verdict.py plan|verify GRAPH LEDGER REPORT HEAD BASE MODE")
    phase,raw_path,ledger_path,report_path,head,base,mode=sys.argv[1:]
    try:
        require(re.fullmatch(r"[0-9a-f]{40}",head) is not None and (base=="-" or re.fullmatch(r"[0-9a-f]{40}",base)) and mode in ("isolated","system"),
                "wrong graph evidence identity")
        raw=Path(raw_path).read_bytes()
        require(0<len(raw)<=128*1024*1024,"wrong graph input size")
        graph=exact_json(raw)
        ledger=None
        if phase=="verify":
            path=Path(ledger_path)
            require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=16384,
                    "wrong exact conditional ledger file")
            ledger=path.read_text(encoding="ascii")
        result=check(graph,ledger)
        if phase=="verify":
            result["graph_controls"]=controls(graph,result,ledger)
            result["graph_control_noop_refused"]=True
            result["graph_receipt_controls"]=receipt_controls()
            result["ledger_controls"]=ledger_controls()
            result["ledger_sha256"]=hashlib.sha256(Path(ledger_path).read_bytes()).hexdigest()
        result.update(phase=phase,head_sha=head,base_sha=None if base=="-" else base,provider=mode,
                      raw_graph_sha256=hashlib.sha256(raw).hexdigest(),
                      rattle_commit="3237c1496bb7566637d2bacf51c67d8c984d4e56",
                      provider_commit="7581a2dce5c1f11293f734afa012fd4e1dd25a6d",
                      root_codec_commit="ce02a2768a4b208c9d12cc2560d5de4d9c35401e")
        Path(report_path).write_text(json.dumps(result,sort_keys=True,indent=2)+"\n",encoding="ascii")
        print("Exact conditional proof graph "+phase+" verified; scoped roles "+str(result["role_count"]),flush=True)
    except AssertionError as exc:
        # All assertion messages above are fixed safe categories. Suppress
        # any unexpected exception text/path/argv instead of exposing it.
        message=str(exc)
        if not re.fullmatch(r"[a-zA-Z0-9 _./-]{1,120}",message):
            message="graph assertion refused"
        raise SystemExit("Synthetic auth graph: "+message) from None
    except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError,UnicodeError):
        raise SystemExit("Synthetic auth graph: exact graph operation refused") from None


if __name__=="__main__":
    main()
