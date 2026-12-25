"""Exact configured source faces for the three already pinned Fang modules.

Bazel 9.3.1 strip_prefix creates a .tmp_git_root checkout and exact
top-level aliases, optionally replanting them before storing a local
repository cache. Bind regular original bytes, canonical alias/checkout
identity, and the independent Git source manifest; never follow an
unverified link or arbitrary path. Hosted CI only.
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

FANG="40b3dc234e6b1da6b24fc6a1c27a42d4406fa8f7"
ROOT_TREE="a8b186d3c99d0a3793769f4119cf51c17eb6a4d8"
FACES=(
    ("fang-postgres","fang_postgres+","768cf753507538ceae7fa1343c9be913b973a904",23),
    ("fang-sqlx-profile","fang_sqlx_profile+","3357f7edac75f0b3c122efd3a26196998e1c75fc",13),
    ("fang-sqlx-postgres","fang_sqlx_postgres+","f8365f51e560e15673ec03f3ffcf496c9f704564",16),
)
def require(value,reason):
    if not value:raise AssertionError(reason)
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def resolve(path):
    try:return path.resolve(strict=True)
    except (OSError,RuntimeError):raise AssertionError("detached checked source face") from None
def git(reference,*args):
    return subprocess.check_output(["git","-C",str(reference),*args],stderr=subprocess.PIPE,timeout=60)

def manifest(raw,prefix,count):
    require(raw.endswith(b"\n"),"noncanonical manifest terminator")
    rows={}
    pattern=rb"100644 blob ([0-9a-f]{40})\t"+re.escape(prefix.encode())+rb"/([A-Za-z0-9._/-]+)"
    for line in raw.splitlines():
        m=re.fullmatch(pattern,line)
        require(m is not None,"wrong manifest row")
        path=m[2].decode("ascii")
        require(path not in rows and all(c not in ("",".","..") for c in path.split("/")),"unsafe manifest path")
        rows[path]=m[1].decode("ascii")
    require(len(rows)==count,"wrong manifest leaf count")
    return rows

def face(logical,pkg,module,rows):
    require(logical.is_absolute() and logical.name==module,"wrong canonical module name")
    root=resolve(logical);require(root.is_dir(),"wrong canonical module root")
    tree=root
    for name in (".tmp_git_root","packages",pkg):
        tree=tree/name
        require(not tree.is_symlink() and tree.is_dir(),"linked original checkout component")
    require(resolve(tree)==tree,"detached original checkout")
    logical_tree=logical/".tmp_git_root"/"packages"/pkg
    actual=set()
    def walking_failed(_):raise AssertionError("unable to enumerate original tree")
    for directory,subdirs,files in os.walk(tree,followlinks=False,onerror=walking_failed):
        for name in subdirs:
            require(stat.S_ISDIR((Path(directory)/name).lstat().st_mode),"linked original dir")
        for name in files:
            leaf=Path(directory)/name;mode=leaf.lstat().st_mode
            require(stat.S_ISREG(mode) and mode&0o111==0,"linked or unexpected executable original leaf")
            actual.add(leaf.relative_to(tree).as_posix())
    require(actual==set(rows),"missing/extra original leaves")
    for top in sorted({path.split("/",1)[0] for path in rows}):
        alias=root/top;original=tree/top
        require(alias.is_symlink(),"missing exact strip alias")
        target=os.readlink(alias)
        require(target in (str(logical_tree/top),str(original),original.relative_to(root).as_posix()),
                "wrong strip alias target")
        require(resolve(alias)==original,"detached strip alias")
    for path,sha in rows.items():
        leaf=tree/path
        require(resolve(root/path)==leaf and stat.S_ISREG(leaf.lstat().st_mode)
                and blob(leaf.read_bytes())==sha,"detached or changed configured source")
    return len(rows)

def fixtures():
    n=0
    data={".bazelversion":b"9.3.1\n","src/lib.rt":b"synthetic source\n"}
    rows={path:blob(value) for path,value in data.items()}
    for pkg,module,_,_ in FACES:
        def make(parent,relative=False):
            root=parent/module;tree=root/".tmp_git_root"/"packages"/pkg
            (tree/"src").mkdir(parents=True)
            for path,value in data.items():(tree/path).write_bytes(value)
            for top in (".bazelversion","src"):
                (root/top).symlink_to((tree/top).relative_to(root) if relative else tree/top)
            return root,tree
        with tempfile.TemporaryDirectory() as d:
            root,_=make(Path(d))
            require(face(root,pkg,module,rows)==2,"absolute alias fixture")
        with tempfile.TemporaryDirectory() as d:
            root,_=make(Path(d),relative=True)
            require(face(root,pkg,module,rows)==2,"replanted alias fixture")
            cached=root.parent/"cached";root.rename(cached);root.symlink_to(cached,target_is_directory=True)
            require(face(root,pkg,module,rows)==2,"cached replanted alias fixture")
        def wrong_alias(root,tree):
            (root/"src").unlink();(root/"src").symlink_to("../src")
        def chained_alias(root,tree):
            (root/"src").unlink();(root/"other").symlink_to(tree/"src");(root/"src").symlink_to("other")
        def linked_leaf(root,tree):
            (tree/"src/lib.rt").unlink();(tree/"src/lib.rt").symlink_to(tree/".bazelversion")
        def extra(root,tree):(tree/"src/extra.rt").write_bytes(b"extra")
        def missing(root,tree):(tree/"src/lib.rt").unlink()
        def changed(root,tree):(tree/"src/lib.rt").write_bytes(b"changed")
        def wrong_mode(root,tree):(tree/"src/lib.rt").chmod(0o755)
        def linked_checkout(root,tree):
            (root/".tmp_git_root").rename(root.parent/"actual");(root/".tmp_git_root").symlink_to(root.parent/"actual")
        for change in (wrong_alias,chained_alias,linked_leaf,extra,missing,changed,wrong_mode,linked_checkout):
            with tempfile.TemporaryDirectory() as d:
                root,tree=make(Path(d));change(root,tree)
                try:face(root,pkg,module,rows)
                except AssertionError:n+=1;continue
                raise AssertionError("bad source fixture accepted")
        prefix="packages/"+pkg
        raw=b"".join(("100644 blob "+sha+"\t"+prefix+"/"+path+"\n").encode() for path,sha in rows.items())
        require(manifest(raw,prefix,2)==rows,"exact manifest fixture")
        for bad in (raw.replace(b"100644",b"100755",1),raw.replace(b"src/lib.rt",b"../lib.rt",1),
                    raw.replace(b"src/lib.rt",b".bazelversion",1),raw+raw.splitlines(keepends=True)[0]):
            try:manifest(bad,prefix,2)
            except AssertionError:n+=1;continue
            raise AssertionError("bad manifest fixture accepted")
    return n

def actual(reference,output_base,report):
    require(git(reference,"rev-parse","HEAD").decode().strip()==FANG
            and git(reference,"rev-parse","HEAD^{tree}").decode().strip()==ROOT_TREE,"wrong independent Fang pin")
    facts={}
    for pkg,module,tree,count in FACES:
        prefix="packages/"+pkg
        require(git(reference,"rev-parse","HEAD:"+prefix).decode().strip()==tree,"wrong pinned module tree")
        raw=git(reference,"ls-tree","-r","HEAD","--",prefix)
        rows=manifest(raw,prefix,count)
        require(face(output_base/"external"/module,pkg,module,rows)==count,"wrong configured module face")
        facts[pkg]={"commit":FANG,"tree":tree,"leaves":rows,"manifest_sha256":hashlib.sha256(raw).hexdigest()}
    require(sum(len(x["leaves"]) for x in facts.values())==52,"wrong complete selected face inventory")
    report.write_text(json.dumps(facts,indent=2,sort_keys=True)+"\n",encoding="ascii")
    print("Exact three configured Fang source faces: 52 pinned regular blobs",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--reference",type=Path);parser.add_argument("--output-base",type=Path)
    parser.add_argument("--out",type=Path)
    a=parser.parse_args()
    if a.self_test:
        require(all(v is None for v in (a.reference,a.output_base,a.out)),"separate fixture mode")
        n=fixtures();require(n==36,"wrong finite source fixture count")
        print("Exact 9 source-face positives and 36 negatives",flush=True)
    else:
        require(all(v is not None for v in (a.reference,a.output_base,a.out)),"missing exact source face args")
        actual(a.reference,a.output_base,a.out)
