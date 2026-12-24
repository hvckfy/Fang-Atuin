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


# Independent synthetic larger-page rows, deliberately separated from every
# prior reader/write/reset fixture user and from their expected series.
sql <<'SQL'
INSERT INTO public.users(id,username,email,password)
VALUES (110,'fixture110','fixture110@example.invalid','synthetic-110'),
       (111,'fixture111','fixture111@example.invalid','synthetic-111');
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
SELECT ('30000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       ('40000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       '00000000-0000-0000-0000-000000000009'::uuid, i, 9007199254740993,
       'Legacy','page',repeat('x',1024)||chr(10)||chr(34)||chr(1)||'é','{"opaque":"x"}',110
FROM generate_series(0,104) AS i;
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
VALUES ('30000001-0000-0000-0000-000000000001','40000001-0000-0000-0000-000000000001',
        '00000000-0000-0000-0000-000000000009',0,0,'Legacy','page','other-page-tenant','',111);
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
SELECT ('31000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       ('41000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       '00000000-0000-0000-0000-000000000009'::uuid, i, 0,
       'Legacy','raw-over',repeat('p',12000),'',110
FROM generate_series(0,99) AS i;
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
SELECT ('32000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       ('42000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       '00000000-0000-0000-0000-000000000009'::uuid, i, 0,
       'Legacy','escaped-over',repeat(chr(1),2048),'',110
FROM generate_series(0,99) AS i;
SQL
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=110 AND tag='page'")" = 105
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=111 AND tag='page'")" = 1
test "$(sql -Atc "SELECT sum(octet_length(data)) FROM public.store WHERE user_id=110 AND tag='raw-over'")" = 1200000
test "$(sql -Atc "SELECT sum(octet_length(data)) FROM public.store WHERE user_id=110 AND tag='escaped-over'")" = 204800
snapshot="SELECT pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(s) ORDER BY s.id)::text,'UTF8')),'hex') FROM public.store s WHERE user_id IN (110,111)"
before="$(sql -Atc "$snapshot")"
[[ "$before" =~ ^[0-9a-f]{64}$ ]]
"$fixture" profile
test "$(sql -Atc "$snapshot")" = "$before"
echo "Independent complete expanded-page synthetic rows remained unchanged"
