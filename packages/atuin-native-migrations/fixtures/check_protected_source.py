"""Exact protected owner profile source relation; hosted CI only.

The SQL selectors are fixed trusted source, not a generic SQL validator.
No executable source, provider, or caller-supplied SQL is run by this gate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
PACKAGE = ROOT / "packages/atuin-native-migrations"
SIDECAR = ROOT / "packages/atuin-protected-auth-schema"

ORIGINAL_FINAL = "b05c30ef8d57c8207e9aef0095310e2a6f4ca66c"
ORIGINAL_GATE = "09569dc4c650fcbc2fc005424ac4174d3066932cb113e4677b4e99aa2df96c1f"
PROTECTED_GATE = "57c7a789f59743910ab3bfffadcf08209d6e52d8270e92673fd0a1bd529cc2a0"
ORIGINAL_SIDECAR = "573acb66ca13d96e91349beb6b620f50a35e86f4"
DDL_SHA = "1d0b9e4891d3ec8b8de41194fc55d935d40381cedcd35d2eb936a5c378dbfb1c"
GUARD_SHA = "5bf97a9d4a1b600513fb2920033d6cb8044da3200672d6316c8c007b64be8521"
FIXED = {
    "PUBLIC_EFFECTS": "4da711097fedeace57f1a2b2caddc211fa9347c5a9ed995fb11c226ba3e3718f",
    "STOCK_OWNER_ONLY": "83117d382e1c1e5b132c024830010630bc1c9750a53b545bc299768069a89066",
    "MARKER_AND_SCOPE": "3df338794635fec5ad4b863abbe67b922eaf53bb995bda313ee6c762b42c024f",
}
FACTS = ("owner_ok", "relations_ok", "plain_storage_ok", "columns_ok", "indexes_ok",
         "constraints_ok", "triggers_ok", "acl_ok", "namespace_ok")
PROTECTED_LIST = (
    "pub(super) fn protected_checks() -> [&'static str; 10] {\n"
    "    [SHARED, ENUM_TYPE, RELATIONS, COLUMNS, INDEXES, DEFAULTS,\n"
    "        super::protected_catalog::PUBLIC_EFFECTS, super::protected_catalog::SIDECAR,\n"
    "        super::protected_catalog::STOCK_OWNER_ONLY, super::protected_catalog::MARKER_AND_SCOPE]\n"
    "}\n"
)
BOUNDARY = "\n\n// A separately selected protected owner profile"

def require(condition, reason):
    if not condition:
        raise AssertionError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()

def literal(source, name, byte=False):
    pattern = (rb"^" + (rb"const " if byte else rb"pub\(super\) const ")
        + name.encode("ascii") + (rb":&\[u8\]=b" if byte else rb": &str = ")
        + rb'("(?:[^"\\]|\\.)*");$')
    matches = re.findall(pattern, source, re.MULTILINE)
    require(len(matches) == 1, "wrong exact source literal: " + name)
    value = json.loads(matches[0])
    require(type(value) is str and "\0" not in value, "wrong fixed literal shape")
    return value

def check(final, root, sidecar, protected, native, ddl, guard):
    before, separator, after = final.partition(BOUNDARY.encode())
    require(separator and blob(before) == ORIGINAL_FINAL and final.count(separator) == 1,
            "original stock catalog changed")
    require(after.endswith(PROTECTED_LIST.encode()) and final.count(b"fn protected_checks()")==1,
            "wrong exact protected profile check roster")
    stock = re.findall(rb"^pub fn verify_final_pinned<T: Transport>\([\s\S]*?^\}\n", root, re.MULTILINE)
    require(len(stock) == 1 and sha(stock[0]) == ORIGINAL_GATE, "original stock readiness function changed")
    require(blob(sidecar) == ORIGINAL_SIDECAR, "original protected sidecar predicate source changed")
    selected = literal(sidecar, "CATALOG_SQL")
    expected = ("SELECT COALESCE(" + " AND ".join("p." + name for name in FACTS)
                + ",false) AS admitted FROM (\n" + selected + ") AS p")
    require(literal(protected, "SIDECAR") == expected, "protected selector differs from complete exact nine facts")
    require(sha(ddl) == DDL_SHA and sha(guard) == GUARD_SHA, "protected installation sources changed")
    for name,digest in FIXED.items():
        value = literal(protected, name)
        require(sha(value.encode()) == digest, "wrong reviewed protected selector: " + name)
    marker = literal(protected, "MARKER_AND_SCOPE")
    require(marker.count(DDL_SHA)==1 and literal(native, "MARKER_QUERY", byte=True)==marker,
            "marker digest or diagnostic read-only exception differs")
    owner_gate = re.findall(rb"^pub fn verify_final_protected_pinned<T: Transport>\([\s\S]*?^\}\n", root, re.MULTILINE)
    require(len(owner_gate)==1 and sha(owner_gate[0])==PROTECTED_GATE,
            "wrong explicit protected owner entry")
    return {"original_stock_gate_sha256": ORIGINAL_GATE, "protected_owner_gate_sha256": PROTECTED_GATE,
            "original_stock_catalog_git_blob": ORIGINAL_FINAL,
            "original_sidecar_git_blob": ORIGINAL_SIDECAR,
            "full_sidecar_sql_sha256": sha(selected.encode()),
            "wrapped_sidecar_sql_sha256": sha(expected.encode()),
            "protected_selector_sha256": FIXED,"ddl_sha256": DDL_SHA,"guard_sha256": GUARD_SHA}

def inputs():
    paths=(PACKAGE/"src/final_catalog.rt", PACKAGE/"src/lib.rt", SIDECAR/"src/catalog.rt",
           PACKAGE/"src/protected_catalog.rt", PACKAGE/"tests/protected_owner.rt",
           SIDECAR/"migrations/001-protected-auth.sql", SIDECAR/"fixtures/fresh-guard.sql")
    require(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=65536 for p in paths),
            "missing or linked fixed source")
    return [p.read_bytes() for p in paths]

def controls(positive):
    check(*positive)
    def replace_one(data, old, new):
        require(data.count(old)==1 and old!=new, "fixture mutation anchor differs")
        return data.replace(old,new,1)
    cases=(
        (0,b"NOT EXISTS (SELECT 1 FROM pg_catalog.pg_trigger tr JOIN target t ON t.oid=tr.tgrelid)",
           b"EXISTS (SELECT 1 FROM pg_catalog.pg_trigger tr JOIN target t ON t.oid=tr.tgrelid)"),
        (0,b"super::protected_catalog::SIDECAR,",b"super::protected_catalog::PUBLIC_EFFECTS,"),
        (1,b"LedgerStart::Existing, final_catalog::CHECKS",b"LedgerStart::Existing, &final_catalog::protected_checks()"),
        (1,b"LedgerStart::Existing, &checks",b"LedgerStart::InitializeEmpty, &checks"),
        (2,b"AS owner_ok,",b"AS unused_owner,"),
        (3,b"COALESCE(p.owner_ok AND p.relations_ok",b"COALESCE(p.relations_ok"),
        (3,b"AND c.conrelid=(SELECT oid FROM epoch)",b"AND true"),
        (3,b"tr.tgconstraint NOT IN (SELECT oid FROM allowed_fk)",b"false"),
        (3,b"WHERE t.relkind='r' AND a.attacl IS NOT NULL",b"WHERE false"),
        (3,b"AND NOT EXISTS(SELECT 1 FROM public.sessions)",b"AND true"),
        (3,b"ON e.user_id=u.id WHERE e.user_id IS NULL",b"ON e.user_id=u.id WHERE false"),
        (4,b"const MARKER_QUERY:&[u8]=b",b"const WRONG_MARKER:&[u8]=b"),
        (5,b"session_digest_width",b"modified_digest_width"),
        (6,b"public.store, public.records",b"public.store"),
    )
    for index,old,new in cases:
        bad=list(positive);bad[index]=replace_one(bad[index],old,new)
        try:check(*bad)
        except AssertionError:continue
        raise AssertionError("corrupt original or protected source relation accepted")
    # Simultaneously changing the old sidecar and wrapper is still a new
    # audited source/profile, not permission to change both silently.
    bad=list(positive)
    bad[2]=replace_one(bad[2],b"AS owner_ok,",b"AS unused_owner,")
    bad[3]=replace_one(bad[3],b"AS owner_ok,",b"AS unused_owner,")
    try:check(*bad)
    except AssertionError:pass
    else:raise AssertionError("co-mutated sidecar accepted")
    return len(cases)+1

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    material=inputs()
    report=check(*material)
    report["source_controls_rejected"]=controls(material)
    if args.out is not None:
        args.out.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="ascii")
    print("Exact original and protected selector source identities; %d corruptions rejected"%report["source_controls_rejected"],flush=True)
