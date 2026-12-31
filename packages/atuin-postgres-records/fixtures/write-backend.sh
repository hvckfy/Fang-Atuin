#!/usr/bin/env bash
# Run only after the actual read fixture seeds this disposable CI backend.
set -euo pipefail
test "${FANG_ATUIN_DISPOSABLE_RECORD_FIXTURE:-}" = yes
fixture=./bazel-bin/write_fixture
sql() {
  docker exec -i fang-atuin-record-pg psql -X -v ON_ERROR_STOP=1 -U fang -d fang "$@"
}
sql <<'SQL'
INSERT INTO public.users(id,username,email,password)
VALUES (66,'fixture66','fixture66@example.invalid','synthetic-66'),
       (77,'fixture77','fixture77@example.invalid','synthetic-77');
SQL
"$fixture" exact
# Verify actual database internal IDs are distinct from client and reject
# hidden committed records independently of the typed reader.
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (66,77)")" = 3
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (66,77) AND id <> client_id AND substring(id::text from 15 for 1)='7' AND substring(id::text from 20 for 1)='8'")" = 3
sql -c 'ALTER TABLE public.store ADD CONSTRAINT fixture_write_check CHECK (user_id <> 66 OR idx <> 77)'
"$fixture" constraint
"$fixture" scoped-constraint
sql -c 'ALTER TABLE public.store DROP CONSTRAINT fixture_write_check'
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=66 AND idx>=6")" = 0
sql <<'SQL'
CREATE ROLE records_writer;
GRANT USAGE ON SCHEMA public TO records_writer;
GRANT SELECT, INSERT ON public.store TO records_writer;
ALTER TABLE public.store ENABLE ROW LEVEL SECURITY;
CREATE POLICY hide_writer ON public.store FOR ALL TO records_writer USING (false) WITH CHECK (false);
SQL
"$fixture" rls
"$fixture" scoped-rls
sql <<'SQL'
DROP POLICY hide_writer ON public.store;
ALTER TABLE public.store DISABLE ROW LEVEL SECURITY;
DROP OWNED BY records_writer;
DROP ROLE records_writer;
SQL
"$fixture" after
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (66,77)")" = 3
test "$(sql -Atc "SELECT encode(convert_to(data,'UTF8'),'hex') FROM public.store WHERE user_id=66 AND idx=2")" = '6f70617175650a226669727374'

# Separate synthetic users and exact independent DB observations for the
# scoped API; preserve the preceding legacy fixture unchanged.
sql <<'SQL'
INSERT INTO public.users(id,username,email,password)
VALUES (166,'fixture166','fixture166@example.invalid','synthetic-166'),
       (177,'fixture177','fixture177@example.invalid','synthetic-177');
SQL
"$fixture" scoped
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (166,177)")" = 3
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=166 AND idx>=12")" = 0
test "$(sql -Atc "SELECT data FROM public.store WHERE user_id=166 AND idx=2")" = 'scoped first'
test "$(sql -Atc "SELECT data FROM public.store WHERE user_id=166 AND idx=5")" = 'scoped second'
test "$(sql -Atc "SELECT data FROM public.store WHERE user_id=177 AND idx=2")" = 'scoped other'
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (166,177) AND id <> client_id AND substring(id::text from 15 for 1)='7' AND substring(id::text from 20 for 1)='8'")" = 3

# Both real transactions arrive at their same-series INSERT before either is
# sent. One committed count1, the other count0; check actual unique payload.
"$fixture" scoped-race
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=166 AND idx=8")" = 1
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=166 AND idx=8 AND data IN ('race a','race b')")" = 1
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (166,177)")" = 4
test "$(sql -Atc "SELECT data FROM public.store WHERE user_id=177 AND idx=2")" = 'scoped other'

# The session table comes from the read fixture. Give the service role only
# the grants and defaults that a scoped upload needs.
sql <<'SQL'
CREATE ROLE fang_sync LOGIN;
GRANT USAGE ON SCHEMA public,sync_private TO fang_sync;
GRANT SELECT ON sync_private.sessions TO fang_sync;
GRANT SELECT, INSERT ON public.store TO fang_sync;
ALTER ROLE fang_sync SET search_path = pg_catalog;
ALTER ROLE fang_sync SET row_security = off;
INSERT INTO sync_private.sessions(digest,user_id)
SELECT pg_catalog.decode(pg_catalog.repeat(pg_catalog.to_hex(n),32),'hex'),n FROM unnest(ARRAY[166,177]) AS n;
SQL
"$fixture" sessions
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=166 AND data='strict session'")" = 4
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id<>166 AND data='strict session'")" = 0
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=166 AND data='session'")" = 4
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id=177 AND data='session'")" = 0
sql <<'SQL'
DROP OWNED BY fang_sync;
DROP ROLE fang_sync;
SQL
