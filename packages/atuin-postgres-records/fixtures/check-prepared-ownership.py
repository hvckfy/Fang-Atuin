# Adapted from Fang's Apache-2.0 external ownership checker; see
# packages/atuin-native-migrations/LICENSE-FANG-FIXTURE.
"""Hosted move-only public consumer controls. Never run a mutated binary."""
import os
from pathlib import Path
import re
import subprocess

SOURCE=Path("tests/prepared_consumer.rt")
MOVED="this value may have been moved"
CLONE="`prepared_consumer::OwnershipClone` has a bound of `core::clone::Clone`, which doesn't hold here"
TERMINAL="ERROR: Build did NOT complete successfully"
CASES=(
    ("double_consume","fn ownership_case(batch:PreparedRecordWrite) {consume(batch);consume(batch);}\n",MOVED),
    ("move_not_copy","fn ownership_case(batch:PreparedRecordWrite) {let other=batch;consume(batch);consume(other);}\n",MOVED),
    ("private_records","fn ownership_case(batch:PreparedRecordWrite) {let _raw=&batch.records;}\n",
     "`PreparedRecordWrite` has no visible field `records`"),
    ("private_scope","fn ownership_case(batch:PreparedRecordWrite) {let _raw=&batch.scope;}\n",
     "`PreparedRecordWrite` has no visible field `scope`"),
    ("private_ids","fn ownership_case(batch:PreparedRecordWrite) {let _raw=&batch.ids;}\n",
     "`PreparedRecordWrite` has no visible field `ids`"),
    ("clone_bound","struct OwnershipClone<T: Clone>(T);\nfn ownership_case(_batch:&OwnershipClone<PreparedRecordWrite>) {}\n",CLONE),
)
GOOD=("fn ownership_case(batch:PreparedRecordWrite) {let moved=batch;consume(moved);}\n"
      "struct OwnershipClone<T: Clone>(T);\nfn ownership_clone_positive(_value:&OwnershipClone<u8>) {}\n")
OWNER=re.compile(r"^ERROR: .*?(Running the (bodies|object|interface) step of|Checking the theorem of) //:prepared_consumer failed: "
                 r"\(Exit 1\): rattle failed: error executing (RattleBodies|RattleObject|RattleInterface|RattleTheorem) command"
                 r" \(from _binary rule target //:prepared_consumer\)(?: .*)?$")
MNEMONICS={"bodies":"RattleBodies","object":"RattleObject","interface":"RattleInterface",None:"RattleTheorem"}

def build():
    run=subprocess.run(["bazel","build","--color=no","--curses=no","--sandbox_default_allow_network=false",
        "--override_module=rattle="+os.environ["RATTLE_WORKSPACE"],"//:prepared_consumer"],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1200)
    print(run.stdout,flush=True)
    return run

def require(run, name, first_line, source, expected):
    def insist(ok):
        if not ok: raise AssertionError("not a scoped external ownership rejection: "+name)
    output=run.stdout
    insist(run.returncode==1)
    diag=re.compile(r"^error: "+re.escape(expected)+r"\n[ ]+--> tests/prepared_consumer\.rt:([1-9]\d*):([1-9]\d*)$",re.MULTILINE)
    errors=list(re.finditer(r"^error: .*",output,re.MULTILINE))
    matches=list(diag.finditer(output))
    insist(matches and [m.start() for m in matches]==[e.start() for e in errors]
        and all(first_line<=int(m.group(1))<first_line+len(source.splitlines()) for m in matches))
    actions=list(re.finditer(r"^ERROR: .*",output,re.MULTILINE))
    recognized={item.start() for item in [*errors,*actions]}
    insist(not any(item.start() not in recognized for item in re.finditer(r"^[ \t]*(?:\[\s*\d+\s*/\s*\d+\][ \t]*)*error:",output,re.MULTILINE|re.IGNORECASE))
        and not re.search(r"^[ \t]*(?:\[\s*\d+\s*/\s*\d+\][ \t]*)*(?:fatal(?:\s+error\b|:)|panic(?:ked)?\b|internal (?:compiler )?error\b"
             r"|segmentation fault\b|killed\b|traceback \(most recent call last\):|thread .+ panicked at\b|exception in thread\b)",
             output,re.MULTILINE|re.IGNORECASE))
    terminals=[entry for entry in actions if entry.group()==TERMINAL]
    insist(len(actions)>=2 and len(terminals)==1 and actions[-1] is terminals[0] and not output[terminals[0].end():].strip())
    steps=set(); attributed=[]; attributed_footers=[]
    footer_pattern=r"^found\b.*\berrors?$"
    for i,header in enumerate(actions[:-1]):
        owner=OWNER.fullmatch(header.group())
        insist(owner is not None and MNEMONICS[owner.group(2)]==owner.group(3) and owner.group(3) not in steps)
        steps.add(owner.group(3))
        block=output[header.end():actions[i+1].start()]
        found=list(diag.finditer(block))
        footers=list(re.finditer(footer_pattern,block,re.MULTILINE))
        insist(len(found)==1 and len(footers)==1 and footers[0].group()=="found 1 error"
               and footers[0].start()>=found[-1].end())
        attributed.extend(header.end()+item.start() for item in found)
        attributed_footers.append(header.end()+footers[0].start())
    insist(attributed==[m.start() for m in matches] and len(steps)==len(matches)
        and attributed_footers==[m.start() for m in re.finditer(footer_pattern,output,re.MULTILINE)]
        and attributed_footers==[m.start() for m in re.finditer(r"^[ \t]*(?:\[\s*\d+\s*/\s*\d+\][ \t]*)*found\b.*\berrors?\s*$",output,re.MULTILINE|re.IGNORECASE)])

def diagnostic_controls():
    source=CASES[0][1]
    diagnostic="error: "+MOVED+"\n  --> tests/prepared_consumer.rt:20:1\n"
    footer="found 1 error\n"
    def action(step,mnemonic,body=diagnostic,end=footer):
        label="Checking the theorem of" if step=="theorem" else "Running the "+step+" step of"
        return ("ERROR: BUILD.bazel:40:1: "+label+" //:prepared_consumer failed: (Exit 1): rattle failed: error executing "
            +mnemonic+" command (from _binary rule target //:prepared_consumer)\n"+body+end)
    a=action("bodies","RattleBodies");b=action("theorem","RattleTheorem");terminal=TERMINAL+"\n"
    def completed(out,code=1):return subprocess.CompletedProcess(args=[],returncode=code,stdout=out)
    good=a+terminal
    # A legitimate source excerpt can contain these words, but its leading
    # source marker makes it distinct from an unattributed diagnostic.
    excerpt=action("bodies","RattleBodies",diagnostic+"    | fatal: synthetic source excerpt\n",footer)+terminal
    for value in (good,a+b+terminal,b+a+terminal,excerpt):
        require(completed(value),"move",20,source,MOVED)
    defects=((good,0),(good,2),(good,137),(good.replace("(Exit 1)","(Exit 2)",1),1),
        (good.replace("//:prepared_consumer","//:other",1),1),
        (good.replace("RattleBodies","RattleObject",1),1),
        (good.replace(":20:1",":19:1",1),1),
        (good.replace(MOVED,"syntax error",1),1),(good.replace("error:","  error:",1),1),
        (good.replace(footer,"found 2 errors\n",1),1),
        (a+a+terminal,1),(diagnostic+good,1),(footer+good,1),(good+footer,1),
        (good+"INFO: trailing output\n",1),(a+terminal+terminal,1),
        (a+"FATAL: compiler signal\n"+terminal,1),(a+"thread compiler panicked at fixture\n"+terminal,1),
        (action("bodies","RattleBodies",diagnostic+"[8 / 9] fatal: unexpected failure\n",footer)+terminal,1),
        (action("bodies","RattleBodies",diagnostic+"[8 / 9] error: unrelated\n",footer)+terminal,1),
        (action("bodies","RattleBodies",diagnostic+"[8 / 9] found 2 errors\n",footer)+terminal,1),
        (action("bodies","RattleBodies",diagnostic+"[8 / 9] thread fixture panicked at failure\n",footer)+terminal,1),
        (action("bodies","RattleBodies",footer+diagnostic,"")+terminal,1),
        (action("bodies","RattleBodies",diagnostic+diagnostic,"found 2 errors\n")+terminal,1))
    for value,code in defects:
        try:require(completed(value,code),"move",20,source,MOVED)
        except AssertionError:continue
        raise AssertionError("malformed external ownership diagnostic accepted")
    print("Finite external consumer ownership rejection controls:",len(defects),flush=True)

def main():
    diagnostic_controls()
    pristine=SOURCE.read_bytes()
    prefix=pristine.rstrip(b"\n")+b"\n\n"
    first_line=prefix.count(b"\n")+1
    try:
        # Positive equivalent, six isolated actual compiler failures, restored.
        assert build().returncode==0
        intended=prefix+GOOD.encode()
        SOURCE.write_bytes(intended)
        assert SOURCE.read_bytes()==intended and build().returncode==0 and SOURCE.read_bytes()==intended
        for name,source,expected in CASES:
            intended=prefix+source.encode()
            SOURCE.write_bytes(intended)
            assert SOURCE.read_bytes()==intended
            require(build(),name,first_line,source,expected)
            assert SOURCE.read_bytes()==intended
            print("External ownership control rejected:",name,flush=True)
        SOURCE.write_bytes(pristine)
        assert SOURCE.read_bytes()==pristine and build().returncode==0 and SOURCE.read_bytes()==pristine
    finally:
        SOURCE.write_bytes(pristine)

if __name__=="__main__":main()
