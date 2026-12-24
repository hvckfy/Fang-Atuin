#!/usr/bin/env bash
# Synthetic setup only on the dedicated disposable CI backend.
set -euo pipefail
test "${FANG_ATUIN_DISPOSABLE_RECORD_FIXTURE:-}" = yes
test "$#" = 1
fixture=./bazel-bin/read_fixture
sql() {
  docker exec -i fang-atuin-record-pg psql -X -v ON_ERROR_STOP=1 -U fang -d fang "$@"
}
(cd ../atuin-postgres-schema && python3 -I fixtures/seed.py "$1") | sql
sql <<'SQL'
INSERT INTO public.users(id,username,email,password)
VALUES (11,'fixture11','fixture11@example.invalid','synthetic-11'),
       (22,'fixture22','fixture22@example.invalid','synthetic-22'),
       (33,'fixture33','fixture33@example.invalid','synthetic-33'),
       (44,'fixture44','fixture44@example.invalid','synthetic-44'),
       (55,'fixture55','fixture55@example.invalid','synthetic-55');
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
VALUES
('80000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000009',0,9007199254740993,'Legacy-v99','history',E'opaque\n"token','{"kid":"x"}',11),
('80000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000009',7,8,'v1','history','second','',11),
('80000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000009',9223372036854775807,9223372036854775807,'v1','history','third','',11),
('80000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000009',5,9,'v1','history','other tenant','',22),
('80000000-0000-0000-0000-000000000005','00000000-0000-0000-0000-000000000005','00000000-0000-0000-0000-000000000008',4,9,'v1','history','','',11),
('80000000-0000-0000-0000-000000000006','00000000-0000-0000-0000-000000000006','00000000-0000-0000-0000-000000000009',3,9,'legacy','kv','','',11),
('80000000-0000-0000-0000-000000000007','00000000-0000-0000-0000-000000000007','00000000-0000-0000-0000-000000000009',99,9,'legacy','History','','',11),
('80000000-0000-0000-0000-000000000008','00000000-0000-0000-0000-000000000008','00000000-0000-0000-0000-000000000009',0,9,repeat('x',1025),'legacy','oversized version','',44),
('80000000-0000-0000-0000-000000000009','00000000-0000-0000-0000-000000000009','00000000-0000-0000-0000-000000000009',-1,9,'legacy','negative','negative idx','',55);
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
SELECT ('10000000-0000-0000-0000-'||lpad(i::text,12,'0'))::uuid,
       ('20000000-0000-0000-0000-'||lpad(i::text,12,'0'))::uuid,
       '00000000-0000-0000-0000-000000000009'::uuid, i, 0, 'v1', 'series-'||i, '', '', 33
FROM generate_series(1,129) AS i;
SQL
"$fixture" exact
"$fixture" overflow
"$fixture" legacy
sql <<'SQL'
CREATE ROLE records_reader;
GRANT USAGE ON SCHEMA public TO records_reader;
GRANT SELECT ON public.store TO records_reader;
ALTER TABLE public.store ENABLE ROW LEVEL SECURITY;
CREATE POLICY hide_store ON public.store FOR SELECT TO records_reader USING (false);
SQL
"$fixture" rls
sql <<'SQL'
DROP POLICY hide_store ON public.store;
ALTER TABLE public.store DISABLE ROW LEVEL SECURITY;
DROP OWNED BY records_reader;
DROP ROLE records_reader;
SQL
"$fixture" exact
