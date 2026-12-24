"""Prepare an upstream SQLx ledger in a disposable CI backend only."""
import hashlib
import json
from pathlib import Path
import sys

reference = Path(sys.argv[1]) / "crates/atuin-server/src/db/postgres/migrations"
manifest = json.loads(Path("fixtures/upstream-ledger.json").read_text())
migrations = manifest["migrations"]
actual = sorted(reference.glob("*.sql"))
if [p.name for p in actual] != [m["filename"] for m in migrations]:
    raise SystemExit("upstream migration list differs from pinned manifest")
print("CREATE TABLE public._sqlx_migrations (version BIGINT PRIMARY KEY, description TEXT NOT NULL, installed_on TIMESTAMPTZ NOT NULL DEFAULT now(), success BOOLEAN NOT NULL, checksum BYTEA NOT NULL, execution_time BIGINT NOT NULL);")
for p,m in zip(actual,migrations):
    data=p.read_bytes()
    blob=hashlib.sha1((f"blob {len(data)}\0").encode()+data).hexdigest()
    digest=hashlib.sha384(data).hexdigest()
    if blob!=m["blob"] or digest!=m["sha384"]:
        raise SystemExit(f"pinned upstream migration bytes changed: {p.name}")
    print("BEGIN;")
    print(data.decode("utf-8"),end="\n")
    version=int(m["version"])
    description=m["description"].replace("'","''")
    print(f"INSERT INTO public._sqlx_migrations(version,description,success,checksum,execution_time) VALUES ({version},'{description}',true,pg_catalog.decode('{digest}','hex'),0);")
    print("COMMIT;")
