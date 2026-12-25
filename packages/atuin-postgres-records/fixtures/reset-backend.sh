#!/usr/bin/env bash
# Synthetic destructive controls only on the existing disposable CI database.
set -euo pipefail
test "${FANG_ATUIN_DISPOSABLE_RECORD_FIXTURE:-}" = yes
fixture=./bazel-bin/reset_fixture
sql() {
  docker exec -i fang-atuin-record-pg psql -X -v ON_ERROR_STOP=1 -U fang -d fang "$@"
}
check_untouched() {
  test "$(sql -Atc "SELECT count(*) FROM public.users WHERE id IN (88,99)")" = 2
  test "$(sql -Atc "SELECT count(*) FROM public.sessions WHERE user_id IN (88,99)")" = 2
  test "$(sql -Atc "SELECT count(*) FROM public.history WHERE user_id IN (88,99)")" = 2
  test "$(sql -Atc "SELECT data FROM public.store WHERE user_id=99")" = 'other tenant untouched'
}
check_before() {
  test "$(sql -Atc 'SELECT count(*) FROM public.store WHERE user_id=88')" = 3
  check_untouched
}

sql <<'SQL'
INSERT INTO public.users(id,username,email,password)
VALUES (88,'fixture88','fixture88@example.invalid','synthetic-88'),
       (99,'fixture99','fixture99@example.invalid','synthetic-99');
INSERT INTO public.sessions(id,user_id,token)
VALUES (88,88,'synthetic-reset-session-88'),(99,99,'synthetic-reset-session-99');
INSERT INTO public.history(id,client_id,user_id,hostname,timestamp,data)
VALUES (88,'synthetic-reset-history-88',88,'fixture-host',TIMESTAMP '2024-01-01 00:00:00','legacy history one'),
       (99,'synthetic-reset-history-99',99,'fixture-host',TIMESTAMP '2024-01-01 00:00:00','legacy history two');
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
VALUES
('90000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000009',0,0,'v1','history','reset fixture first','',88),
('90000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000009',7,0,'v1','history','reset fixture second','',88),
('90000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000008',2,0,'v1','kv','reset fixture third','',88),
('90000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000009',0,0,'v1','history','other tenant untouched','',99);
SQL
check_before
"$fixture" cancel
check_before
"${fixture}" scoped-cancel
check_before

sql <<'SQL'
CREATE FUNCTION public.reset_fixture_failure() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.user_id=88 AND OLD.idx=7 THEN
   RAISE EXCEPTION 'synthetic reset fixture failure';
 END IF;
 RETURN OLD;
END;
$$;
CREATE TRIGGER reset_fixture_failure AFTER DELETE ON public.store
FOR EACH ROW EXECUTE FUNCTION public.reset_fixture_failure();
SQL
"$fixture" fault
check_before
"${fixture}" scoped-fault
check_before
sql <<'SQL'
DROP TRIGGER reset_fixture_failure ON public.store;
DROP FUNCTION public.reset_fixture_failure();
SQL

sql <<'SQL'
CREATE ROLE reset_operator;
GRANT USAGE ON SCHEMA public TO reset_operator;
GRANT SELECT, DELETE ON public.store TO reset_operator;
ALTER TABLE public.store ENABLE ROW LEVEL SECURITY;
CREATE POLICY hide_reset ON public.store FOR ALL TO reset_operator USING (false) WITH CHECK (false);
SQL
"$fixture" rls
check_before
"${fixture}" scoped-rls
check_before
sql <<'SQL'
DROP POLICY hide_reset ON public.store;
ALTER TABLE public.store DISABLE ROW LEVEL SECURITY;
DROP OWNED BY reset_operator;
DROP ROLE reset_operator;
SQL
"$fixture" exact
test "$(sql -Atc 'SELECT count(*) FROM public.store WHERE user_id=88')" = 0
test "$(sql -Atc 'SELECT count(*) FROM public.store WHERE user_id=99')" = 1
check_untouched

# Recreate only the same three disposable store rows after independently
# witnessing the original reset. Do not touch the retained other tenant,
# account, session or history rows.
sql <<'SQL'
INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id)
VALUES
('90000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000009',0,0,'v1','history','reset fixture first','',88),
('90000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000009',7,0,'v1','history','reset fixture second','',88),
('90000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000008',2,0,'v1','kv','reset fixture third','',88);
SQL
check_before
"$fixture" scoped-exact
test "$(sql -Atc 'SELECT count(*) FROM public.store WHERE user_id=88')" = 0
test "$(sql -Atc 'SELECT count(*) FROM public.store WHERE user_id=99')" = 1
check_untouched
