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
sql <<'SQL'
DROP POLICY hide_writer ON public.store;
ALTER TABLE public.store DISABLE ROW LEVEL SECURITY;
DROP OWNED BY records_writer;
DROP ROLE records_writer;
SQL
"$fixture" after
test "$(sql -Atc "SELECT count(*) FROM public.store WHERE user_id IN (66,77)")" = 3
test "$(sql -Atc "SELECT encode(convert_to(data,'UTF8'),'hex') FROM public.store WHERE user_id=66 AND idx=2")" = '6f70617175650a226669727374'
