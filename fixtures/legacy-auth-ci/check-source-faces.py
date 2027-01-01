"""Hosted-only exact selected source faces for the private synthetic auth fixture.

Git checkout reference and actual configured Bazel source must be the same
pinned Git bytes/mode. No source path, environment, compiler contents,
credentials or complete action argv are published.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
PROVIDER_COMMIT = "eb3c017963684453df0273cc1ec884357ebb72ba"
PROVIDER_TREE = "e1e1fdfbd4839f946da62ddcaec0e1b108489432"
CODEC_COMMIT = "eb3c017963684453df0273cc1ec884357ebb72ba"
CODEC_TREE = "e1e1fdfbd4839f946da62ddcaec0e1b108489432"
MODULES = {"fang-postgres":35,"fang-postgres-secure":10,"fang-tls-openssl":15,
           "fang-openssl-backend":40,"fang-password":33,"fang-crypto":30,"fang-api-auth":23}
STANDARDS = {"core":1371,"os":74,"access":10,"global":6,"alloc":149,"heap":182,"std":879}


class Refused(Exception):
    pass


def require(condition, category):
    if not condition:
        raise Refused(category)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def blob(value):
    return hashlib.sha1(b"blob " + str(len(value)).encode("ascii") + b"\0" + value).hexdigest()


def safe_path(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._+/-]+", value)
            and all(part not in ("", ".", "..") for part in value.split("/")),
            "unsafe source path")
    return value


def manifest(entries, count, allow_links=False):
    require(isinstance(entries, list) and len(entries)==count, "wrong source count")
    result={}
    for e in entries:
        require(set(e)=={"path","mode","git_blob","bytes"}, "wrong manifest fields")
        p=safe_path(e["path"])
        require(p not in result and e["mode"] in (("100644","100755","120000") if allow_links else ("100644","100755"))
                and re.fullmatch(r"[0-9a-f]{40}",e["git_blob"])
                and type(e["bytes"]) is int and 0<=e["bytes"]<=4*1024*1024,
                "wrong manifest entry")
        result[p]=(e["mode"],e["git_blob"],e["bytes"])
    return result


def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.PIPE,timeout=60)


def git_head(repo, commit, tree):
    require(git(repo,"rev-parse","HEAD").decode("ascii").strip()==commit and
            git(repo,"rev-parse","HEAD^{tree}").decode("ascii").strip()==tree,
            "wrong exact reference checkout")


def git_rows(repo, prefixes, allow_links=False):
    raw=git(repo,"ls-tree","-r","-z","HEAD","--",*prefixes)
    rows={}
    for word in raw.split(b"\0"):
        if not word: continue
        match=re.fullmatch(rb"(100644|100755|120000) blob ([0-9a-f]{40})\t([A-Za-z0-9._+/-]+)",word)
        require(match is not None and (allow_links or match[1]!=b"120000"), "invalid reference Git blob")
        path=safe_path(match[3].decode("ascii"))
        require(path not in rows,"duplicate reference Git path")
        rows[path]=(match[1].decode("ascii"),match[2].decode("ascii"))
    return rows


def original_file(root, relative):
    current=root
    for part in safe_path(relative).split("/")[:-1]:
        current=current/part
        require(current.is_dir() and not current.is_symlink(),"linked original source parent")
    path=root/relative
    meta=path.lstat()
    require(stat.S_ISREG(meta.st_mode) and not path.is_symlink(),"linked/nonregular original source")
    return path,meta


def read_original(root, relative, row):
    path,before=original_file(root,relative)
    mode,sha,length=row
    require(before.st_size==length and bool(before.st_mode&0o111)==(mode=="100755"),
            "source size/mode differs")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        opened=os.fstat(fd)
        require((opened.st_dev,opened.st_ino,opened.st_size,opened.st_mtime_ns)==
                (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns),
                "source changed before read")
        with os.fdopen(fd,"rb",closefd=False) as stream:
            value=stream.read(length+1)
        after=os.fstat(fd)
        require((opened.st_dev,opened.st_ino,opened.st_size,opened.st_mtime_ns)==
                (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)
                and len(value)==length and blob(value)==sha,"source bytes differ")
        return value
    finally:
        os.close(fd)


def tree_leaves(root, links=frozenset()):
    result=set()
    for folder,dirs,files in os.walk(root,followlinks=False):
        for name in dirs:
            require(stat.S_ISDIR((Path(folder)/name).lstat().st_mode),"linked original source directory")
        for name in files:
            path=Path(folder)/name
            value=safe_path(path.relative_to(root).as_posix())
            require(stat.S_ISLNK(path.lstat().st_mode) if value in links else stat.S_ISREG(path.lstat().st_mode),
                    "wrong original source leaf type")
            require(value not in result,"competing source leaf")
            result.add(value)
    return result


def selected_faces(root, rows, folders):
    expected={name for name in rows if any(name.startswith(f+"/") for f in folders)}
    observed=set()
    for folder in folders:
        path=root/folder
        if not path.exists():
            require(not path.is_symlink(),"dangling source face")
            continue
        require(path.is_dir() and not path.is_symlink(),"linked source face")
        links={name[len(folder)+1:] for name,row in rows.items() if name.startswith(folder+"/") and row[0]=="120000"}
        observed.update(folder+"/"+x for x in tree_leaves(path,links))
    require(observed==expected,"missing or extra selected source face")


def strip_prefix(external, package, rows):
    require(external.name==package.replace("-","_")+"+" and external.is_absolute(),
            "wrong canonical provider module")
    root=external.resolve(strict=True)
    require(root.is_dir(),"wrong canonical provider root")
    real=root
    for component in (".tmp_git_root","packages",package):
        real=real/component
        require(real.is_dir() and not real.is_symlink(),"linked provider checkout")
    require(real.resolve(strict=True)==real,"detached provider checkout")
    require(tree_leaves(real)==set(rows),"missing or extra provider leaves")
    logical=external/".tmp_git_root"/"packages"/package
    for top in {path.split("/",1)[0] for path in rows}:
        alias=root/top
        want=real/top
        require(alias.is_symlink(),"missing provider strip-prefix alias")
        target=os.readlink(alias)
        require(target in (want.relative_to(root).as_posix(),str(want),str(logical/top)),
                "wrong provider alias target")
        require(alias.resolve(strict=True)==want,"detached provider alias")
    for path,row in rows.items():
        read_original(real,path,row)
        require((root/path).resolve(strict=True)==real/path,"detached configured provider file")
    return len(rows)


def root_checkout(configured, rows):
    require(configured.name=="fang+" and configured.is_absolute(),"wrong root Fang module")
    root=configured.resolve(strict=True)
    require(root.is_dir(),"wrong root Fang source")
    selected_faces(root,rows,("src","specs","proofs","lemmas"))
    for rel,row in rows.items():
        read_original(root,rel,row)
    return len(rows)


def local_checkout(configured, original, rows):
    require(configured.name=="atuin_auth_codec+" and configured.is_absolute(),"wrong local codec module")
    root=original.resolve(strict=True)
    require(root==original and root.is_dir(),"wrong original local codec")
    selected_faces(root,rows,("src","specs","proofs","lemmas","tests","fixtures"))
    for rel,row in rows.items():
        read_original(root,rel,row)
        alias=configured/rel
        require(alias.resolve(strict=True)==root/rel and alias.samefile(root/rel),
                "detached local codec face")
    return len(rows)


def standard_link(rattle, name, relative, row):
    root=rattle/"library"/name
    path=root/relative
    current=root
    for part in safe_path(relative).split("/")[:-1]:
        current=current/part
        require(current.is_dir() and not current.is_symlink(),"linked standard source parent")
    require(path.is_symlink() and row[0]=="120000","wrong pinned standard symlink")
    raw=os.fsencode(os.readlink(path))
    require(len(raw)==row[2] and blob(raw)==row[1],"standard Git symlink bytes differ")
    target=Path(os.path.normpath(path.parent/os.fsdecode(raw)))
    require(not os.path.isabs(os.fsdecode(raw)) and target.is_relative_to(rattle),
            "unexpected pinned standard symlink target class")
    require(target.resolve(strict=True)==target,"linked standard pinned target")
    # The setup action checked out the exact real Git repository. The
    # symlink's pinned literal identifies this exact tracked relative target,
    # whose bytes/mode are checked independently against that same commit.
    git_rel=target.relative_to(rattle.parent).as_posix()
    tracked=git_rows(rattle.parent,[git_rel])
    require(set(tracked)=={git_rel},"standard symlink target not tracked in pinned source")
    mode,sha=tracked[git_rel]
    target_rel=target.relative_to(rattle).as_posix()
    _,meta=original_file(rattle,target_rel)
    read_original(rattle,target_rel,(mode,sha,meta.st_size))
    return target


def load_pins():
    source=json.loads((ROOT/"source-pins.json").read_text(encoding="utf-8"))
    proof=json.loads((ROOT/"proof-inputs.json").read_text(encoding="utf-8"))
    require(source.get("version")==1 and proof.get("version")==1 and
            set(source)=={"version","provider","codec_root","codec_local"} and
            set(proof)=={"version","rattle","logic","standard"},"wrong source manifest version")
    p=source["provider"];f=source["codec_root"]
    require((p["commit"],p["tree"],f["commit"],f["tree"])==
            (PROVIDER_COMMIT,PROVIDER_TREE,CODEC_COMMIT,CODEC_TREE),"wrong source manifest pin")
    require(proof["rattle"]=="3237c1496bb7566637d2bacf51c67d8c984d4e56"
            and set(proof["standard"])==set(STANDARDS),"wrong Rattle source pin")
    return source,proof


def actual(output_base, reference, codec_reference, workspace, rattle, head, evidence):
    require(re.fullmatch(r"[0-9a-f]{40}",head) is not None,"wrong expected head")
    require(git(workspace,"rev-parse","HEAD").decode("ascii").strip()==head,"wrong workspace head")
    source,proof=load_pins()
    providers=manifest(source["provider"]["files"],186)
    codec_root=manifest(source["codec_root"]["files"],116)
    codec_local=manifest(source["codec_local"],15)
    git_head(reference,PROVIDER_COMMIT,PROVIDER_TREE)
    git_head(codec_reference,CODEC_COMMIT,CODEC_TREE)
    require(git_rows(reference,["packages/"+x for x in MODULES])==
            {p:r[:2] for p,r in providers.items()},"provider Git inventory differs")
    require(git_rows(codec_reference,["src","specs","proofs","lemmas","MODULE.bazel","BUILD.bazel",".bazelversion"])==
            {p:r[:2] for p,r in codec_root.items()},"root Fang Git inventory differs")
    require(git_rows(workspace,["packages/atuin-auth-codec"])==
            {p:r[:2] for p,r in codec_local.items()},"local codec Git inventory differs")
    external=output_base/"external"
    require(external.is_dir(),"missing configured external modules")
    counts={}
    for name,count in MODULES.items():
        prefix="packages/"+name+"/"
        entries={p[len(prefix):]:r for p,r in providers.items() if p.startswith(prefix)}
        require(len(entries)==count,"wrong exact provider partition")
        for rel,row in entries.items(): read_original(reference,prefix+rel,row)
        counts[name]=strip_prefix(external/(name.replace("-","_")+"+"),name,entries)
    for rel,row in codec_root.items(): read_original(codec_reference,rel,row)
    counts["fang"]=root_checkout(external/"fang+",codec_root)
    prefix="packages/atuin-auth-codec/"
    local={p[len(prefix):]:r for p,r in codec_local.items()}
    for rel,row in local.items(): read_original(workspace,prefix+rel,row)
    counts["atuin_auth_codec"]=local_checkout(external/"atuin_auth_codec+",workspace/prefix,local)

    # The setup action gives an authorized exact Rattle source location;
    # ensure the configured override is that source, not a byte-lookalike.
    configured=external/"rattle+"
    require(configured.is_dir(),"missing configured Rattle workspace")
    rattle=rattle.resolve(strict=True)
    require(git(rattle.parent,"rev-parse","HEAD").decode("ascii").strip()==proof["rattle"],
            "wrong exact upstream Rattle checkout")
    std_counts={}
    for name,count in STANDARDS.items():
        block=proof["standard"][name]
        entries=[{"path":x[0],"git_blob":x[1],"mode":x[2],"bytes":x[3]} for x in block["files"]]
        rows=manifest(entries,count,allow_links=True)
        root=rattle/"library"/name
        prefix="rattle/library/"+name+"/"
        tracked=git_rows(rattle.parent,[prefix+"src",prefix+"specs",prefix+"proofs",prefix+"lemmas",prefix+"BUILD.bazel"],allow_links=True)
        require(tracked=={prefix+p:r[:2] for p,r in rows.items()},"standard Git source inventory differs")
        require(root.resolve(strict=True)==root and root.is_dir(),"linked standard source root")
        selected_faces(root,rows,("src","specs","proofs","lemmas"))
        for rel,row in rows.items():
            if row[0]=="120000": target=standard_link(rattle,name,rel,row)
            else:
                read_original(root,rel,row);target=root/rel
            alias=configured/"library"/name/rel
            require(alias.resolve(strict=True)==target and alias.samefile(target),"detached standard input source")
        std_counts[name]=len(rows)
    require(sum(std_counts.values())==2671,"wrong full standard source face count")
    local_fixture=git_rows(workspace,["fixtures/legacy-auth-ci/src","fixtures/legacy-auth-ci/proofs"])
    expected={"fixtures/legacy-auth-ci/src/main.rt","fixtures/legacy-auth-ci/src/policy.rt",
              "fixtures/legacy-auth-ci/src/coordinator.rt","fixtures/legacy-auth-ci/proofs/Lib.antt"}
    require(set(local_fixture)==expected,"wrong exact fixture source inventory")
    for rel,(mode,sha) in local_fixture.items():
        path,meta=original_file(workspace,rel)
        read_original(workspace,rel,(mode,sha,meta.st_size))
    evidence.write_text(json.dumps({"provider":PROVIDER_COMMIT,"codec_root":CODEC_COMMIT,
        "rattle":proof["rattle"],"counts":counts,"standard_counts":std_counts,
        "source_manifest_sha256":digest((ROOT/"source-pins.json").read_bytes()),
        "proof_manifest_sha256":digest((ROOT/"proof-inputs.json").read_bytes()),
        "fixture_source_count":len(expected)},sort_keys=True)+"\n",encoding="ascii")
    print("Exact provider, codec, Rattle and fixture configured source faces verified",flush=True)


def controls():
    value=b"synthetic public source fixture\n"
    rows={"src/lib.rt":("100644",blob(value),len(value))}
    def make(directory):
        root=directory/"fang_postgres+"
        real=root/".tmp_git_root"/"packages"/"fang-postgres"
        (real/"src").mkdir(parents=True)
        (real/"src/lib.rt").write_bytes(value)
        (root/"src").symlink_to(real/"src",target_is_directory=True)
        return root,real
    def changed(root,real): (real/"src/lib.rt").write_bytes(value+b"!")
    def extra(root,real): (real/"src/extra.rt").write_bytes(value)
    def missing(root,real): (real/"src/lib.rt").unlink()
    def mode(root,real): (real/"src/lib.rt").chmod(0o755)
    def alias(root,real):
        (root/"src").unlink()
        (root/"src").symlink_to(".tmp_git_root/packages/../packages/fang-postgres/src")
    def detached(root,real):
        (root/"src").unlink()
        other=root.parent/"other";other.mkdir()
        (other/"lib.rt").write_bytes(value);(root/"src").symlink_to(other)
    def leaf(root,real):
        other=root.parent/"other";other.write_bytes(value)
        (real/"src/lib.rt").unlink();(real/"src/lib.rt").symlink_to(other)
    def missing_alias(root,real): (root/"src").unlink()
    with tempfile.TemporaryDirectory() as d:
        root,real=make(Path(d))
        require(strip_prefix(root,"fang-postgres",rows)==1,"source positive")
        (root/"src").unlink()
        (root/"src").symlink_to(".tmp_git_root/packages/fang-postgres/src")
        require(strip_prefix(root,"fang-postgres",rows)==1,"source relative positive")
        cached=root.parent/"cache"
        root.rename(cached);root.symlink_to(cached,target_is_directory=True)
        require(strip_prefix(root,"fang-postgres",rows)==1,"source cached positive")
    for corrupt in (changed,extra,missing,mode,alias,detached,leaf,missing_alias):
        with tempfile.TemporaryDirectory() as d:
            root,real=make(Path(d));corrupt(root,real)
            try: strip_prefix(root,"fang-postgres",rows)
            except (Refused,OSError): continue
            raise Refused("source corruption accepted")
    print("Source face controls: three canonical positives, eight corruptions rejected",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    for argument in ("output-base","reference","codec-reference","workspace","rattle","evidence"):
        parser.add_argument("--"+argument,type=Path)
    parser.add_argument("--head")
    args=parser.parse_args()
    try:
        if args.self_test:
            require(all(value is None for key,value in vars(args).items() if key!="self_test"),
                    "source self-test takes no actual inputs")
            controls()
        else:
            require(all(getattr(args,x) is not None for x in ("output_base","reference","codec_reference","workspace","rattle","head","evidence")),
                    "source gate missing arguments")
            actual(args.output_base,args.reference,args.codec_reference,args.workspace,args.rattle,args.head,args.evidence)
    except Refused as exc:
        # Refused categories are all static literals, not external paths/data.
        raise SystemExit("Synthetic auth source gate: "+str(exc)) from None
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError):
        raise SystemExit("Synthetic auth source gate: source/provenance operation refused") from None


if __name__=="__main__":
    main()
