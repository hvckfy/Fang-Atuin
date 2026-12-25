"""Read-only configured original stock schema face; exact same local tracked files."""
import hashlib
from pathlib import Path
import re
import stat
import subprocess
import sys

PREFIX="packages/atuin-postgres-schema/"
TREE="e2ea9c40e80ce254b71b3da53f4ee0ebfbea390a"

def require(condition,reason):
    if not condition:raise SystemExit(reason)

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.PIPE,timeout=60)

def blob(data):
    return hashlib.sha1(("blob "+str(len(data))+"\0").encode("ascii")+data).hexdigest()

def main(workspace,external,evidence):
    require(git(workspace,"rev-parse","HEAD:"+PREFIX.rstrip("/")).decode("ascii").strip()==TREE,
            "Original stock schema source tree differs")
    raw=git(workspace,"ls-tree","-r","HEAD","--",PREFIX.rstrip("/"))
    rows={}
    for line in raw.splitlines():
        match=re.fullmatch(rb"100644 blob ([0-9a-f]{40})\tpackages/atuin-postgres-schema/([A-Za-z0-9._/-]+)",line)
        require(match is not None,"Wrong original stock source shape")
        sha,rel=(x.decode("ascii") for x in match.groups())
        require(rel not in rows and all(part not in ("",".","..") for part in rel.split("/")),"Wrong stock source path")
        rows[rel]=sha
    require(len(rows)==17,"Wrong exact stock source roster")
    original=workspace/PREFIX.rstrip("/")
    require(original.resolve(strict=True)==original and original.is_dir()
            and external.name=="atuin_postgres_schema+" and external.is_absolute(),"Wrong local module roots")
    for rel,sha in rows.items():
        path=original/rel
        require(path.resolve(strict=True)==path and stat.S_ISREG(path.lstat().st_mode)
                and path.lstat().st_mode&0o111==0 and blob(path.read_bytes())==sha,"Wrong original stock source bytes/mode")
        configured=external/rel
        require(configured.resolve(strict=True)==path and configured.samefile(path),"Detached configured stock source")
    for directory in ("src","proofs","tests","fixtures"):
        root=original/directory
        actual={p.relative_to(original).as_posix() for p in root.rglob("*") if not p.is_dir()}
        require(actual=={p for p in rows if p.startswith(directory+"/")},"Competing untracked stock source")
    evidence.write_bytes(raw)
    print("Exact original stock schema local source face: 17 pinned regular Git blobs",flush=True)

if __name__=="__main__":
    require(len(sys.argv)==4,"Expected workspace, configured module and evidence path")
    main(*(Path(x) for x in sys.argv[1:]))
