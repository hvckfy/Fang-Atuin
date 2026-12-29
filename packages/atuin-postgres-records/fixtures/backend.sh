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
# The same session table as docs/sync-role.sql. The digests are synthetic.
sessions="$(sed -n '/^CREATE SCHEMA/,/^);/{/^REVOKE/d;p;}' ../../docs/sync-role.sql)"
[[ "$sessions" == *"CREATE TABLE sync_private.sessions"* ]]
sql -c "$sessions"
sql -c "INSERT INTO sync_private.sessions(digest,user_id)
SELECT pg_catalog.decode(pg_catalog.repeat(pg_catalog.lpad(pg_catalog.to_hex(n),2,'0'),32),'hex'),n FROM unnest(ARRAY[11,22,44]) AS n"
"$fixture" exact
"$fixture" overflow
"$fixture" legacy
sql <<'SQL'
CREATE ROLE records_reader;
GRANT USAGE ON SCHEMA public,sync_private TO records_reader;
GRANT SELECT ON public.store,sync_private.sessions TO records_reader;
ALTER TABLE public.store ENABLE ROW LEVEL SECURITY;
CREATE POLICY hide_store ON public.store FOR SELECT TO records_reader USING (false);
SQL
"$fixture" rls
"$fixture" scoped-rls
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
sql <<'SQL'
INSERT INTO sync_private.sessions(digest,user_id)
SELECT pg_catalog.decode(pg_catalog.repeat(pg_catalog.lpad(pg_catalog.to_hex(n),2,'0'),32),'hex'),n FROM unnest(ARRAY[110,111]) AS n;
INSERT INTO sync_private.sessions(digest,user_id,issued_at,expires_at)
SELECT pg_catalog.decode(pg_catalog.repeat(pg_catalog.lpad(pg_catalog.to_hex(n),2,'0'),32),'hex'),110,
       CURRENT_TIMESTAMP + CASE n WHEN 201 THEN interval '-2 days' ELSE interval '1 day' END,
       CURRENT_TIMESTAMP + CASE n WHEN 201 THEN interval '-1 second' ELSE interval '2 days' END
FROM unnest(ARRAY[201,202]) AS n;
SQL
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=110 AND tag='page'")" = 105
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=111 AND tag='page'")" = 1
test "$(sql -Atc "SELECT sum(octet_length(data)) FROM public.store WHERE user_id=110 AND tag='raw-over'")" = 1200000
test "$(sql -Atc "SELECT sum(octet_length(data)) FROM public.store WHERE user_id=110 AND tag='escaped-over'")" = 204800
snapshot="SELECT pg_catalog.encode(pg_catalog.sha256(pg_catalog.convert_to(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(s) ORDER BY s.id)::text,'UTF8')),'hex') FROM public.store s WHERE user_id IN (110,111)"
before="$(sql -Atc "$snapshot")"
[[ "$before" =~ ^[0-9a-f]{64}$ ]]
"$fixture" profile
"$fixture" scoped
test "$(sql -Atc "$snapshot")" = "$before"
echo "Independent complete expanded-page synthetic rows remained unchanged"

# Separate real non-UTF8 server encoding, still in the exact disposable CI
# container. The driver requires UTF8 client bytes; the page profile must
# also reject a server whose underlying text lengths use a different encoding.
sql -c "CREATE DATABASE fang_records_latin1 WITH TEMPLATE template0 ENCODING 'LATIN1' LOCALE_PROVIDER libc LC_COLLATE 'C' LC_CTYPE 'C'"
latin1_sql() {
  docker exec -i -e PGCLIENTENCODING=UTF8 fang-atuin-record-pg psql -X -v ON_ERROR_STOP=1 -U fang -d fang_records_latin1 "$@"
}
(cd ../atuin-postgres-schema && python3 -I fixtures/seed.py "$1") | latin1_sql
latin1_sql <<'SQL'
INSERT INTO public.users(id,username,email,password)
VALUES (110,'encoding110','encoding110@example.invalid','synthetic-encoding110');
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
VALUES ('50000000-0000-0000-0000-000000000001','60000000-0000-0000-0000-000000000001',
        '00000000-0000-0000-0000-000000000009',0,0,'Legacy','page',pg_catalog.chr(233),'',110);
SQL
latin1_sql -c "$sessions"
latin1_sql -c "INSERT INTO sync_private.sessions(digest,user_id) VALUES (pg_catalog.decode(pg_catalog.repeat('6e',32),'hex'),110)"
test "$(latin1_sql -Atc "SHOW server_encoding")" = LATIN1
test "$(latin1_sql -Atc "SHOW client_encoding")" = UTF8
test "$(latin1_sql -Atc "SELECT pg_catalog.octet_length(data)::text || ':' || pg_catalog.octet_length(pg_catalog.convert_to(data,'UTF8'))::text FROM public.store")" = '1:2'
latin1_before="$(latin1_sql -Atc "$snapshot")"
[[ "$latin1_before" =~ ^[0-9a-f]{64}$ ]]
"$fixture" encoding-server
test "$(latin1_sql -Atc "$snapshot")" = "$latin1_before"
sql -c "DROP DATABASE fang_records_latin1"
echo "Independent LATIN1 server fixture and non-UTF8 client retirement passed with unchanged synthetic rows"

# Separate ordinary read-composition phase, after all original fixtures.
# Fixed synthetic rows only; no application write or stock upload claim.
sql <<'SQL'
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
SELECT ('33000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       ('43000000-0000-0000-0000-'||lpad(pg_catalog.to_hex(i+1),12,'0'))::uuid,
       '00000000-0000-0000-0000-000000000009'::uuid, i, 9007199254740993,
       'Legacy','common-page',repeat('x',1024)||chr(10)||chr(34)||chr(1)||'é','{"opaque":"x"}',110
FROM generate_series(0,200) AS i;
SQL
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=110 AND tag='common-page'")" = 201
common_before="$(sql -Atc "$snapshot")"
[[ "$common_before" =~ ^[0-9a-f]{64}$ ]]
"$fixture" common-pages
test "$(sql -Atc "$snapshot")" = "$common_before"
echo "Ordinary read-composition fixture preserved selected expanded-page rows"
