#!/usr/bin/env bash
# Destructive setup/negative controls confined to the disposable test container.
set -euo pipefail
test "${FANG_ATUIN_DISPOSABLE_SCHEMA_FIXTURE:-}" = yes
test "$#" = 1
fixture=./bazel-bin/schema_fixture
sql() {
  docker exec -i fang-atuin-schema-pg psql -X -v ON_ERROR_STOP=1 -U fang -d fang "$@"
}
"$fixture" missing-ledger
python3 -I fixtures/seed.py "$1" | sql
"$fixture" exact
sql <<'SQL'
UPDATE public._sqlx_migrations SET success=false WHERE version=20210425153745;
SQL
"$fixture" dirty
sql -c 'UPDATE public._sqlx_migrations SET success=true WHERE version=20210425153745'
sql -c "UPDATE public._sqlx_migrations SET checksum=decode(repeat('00',48),'hex') WHERE version=20210425153745"
"$fixture" mismatch
sql -c "UPDATE public._sqlx_migrations SET checksum=decode('7d3e1f3e9368f759ef915806a1287c0821f9ded72cd502d63b05080663ced17f2d7e9e96992b02c82368c724fb466b96','hex') WHERE version=20210425153745"
sql -c "INSERT INTO public._sqlx_migrations(version,description,success,checksum,execution_time) VALUES (20270101000000,'fixture future',true,decode(repeat('00',48),'hex'),0)"
"$fixture" mismatch
sql -c 'DELETE FROM public._sqlx_migrations WHERE version=20270101000000'
sql -c 'DELETE FROM public._sqlx_migrations WHERE version=20260828000000'
"$fixture" prefix
sql -c "INSERT INTO public._sqlx_migrations(version,description,success,checksum,execution_time) VALUES (20260828000000,'drop-history-count-trigger',true,decode('ca6231ad23a6b873b81729bd8b68cc1e13602b0233dd5c0c2a21d950e36b73baa0feb1198da2f9b810632f2f27b07c3b','hex'),0)"
"$fixture" exact
sql -c 'DROP INDEX public.record_uniq'
"$fixture" catalog
sql -c 'CREATE UNIQUE INDEX record_uniq ON public.store(user_id, host, tag, idx)'
"$fixture" exact
sql -c 'ALTER TABLE public.store ALTER COLUMN version DROP NOT NULL'
"$fixture" catalog

sql -c 'ALTER TABLE public.store ALTER COLUMN version SET NOT NULL'
"$fixture" exact
# Same-name domain cannot masquerade as pg_catalog.text.
sql <<'SQL'
CREATE DOMAIN public.text AS pg_catalog.text;
ALTER TABLE public.store ALTER COLUMN version TYPE public.text USING version::public.text;
SQL
"$fixture" catalog
sql <<'SQL'
ALTER TABLE public.store ALTER COLUMN version TYPE pg_catalog.text USING version::pg_catalog.text;
DROP DOMAIN public.text;
SQL
"$fixture" exact
# With the low-privilege fixture role, row security would hide all ledger
# rows; verifying must refuse rather than report an empty historical prefix.
sql <<'SQL'
CREATE ROLE schema_reader;
GRANT USAGE ON SCHEMA public TO schema_reader;
GRANT SELECT ON public._sqlx_migrations TO schema_reader;
ALTER TABLE public._sqlx_migrations ENABLE ROW LEVEL SECURITY;
CREATE POLICY hide_ledger ON public._sqlx_migrations FOR SELECT TO schema_reader USING (false);
SQL
"$fixture" rls
sql <<'SQL'
DROP POLICY hide_ledger ON public._sqlx_migrations;
ALTER TABLE public._sqlx_migrations DISABLE ROW LEVEL SECURITY;
DROP OWNED BY schema_reader;
DROP ROLE schema_reader;
SQL
"$fixture" exact

# Exact store witness: every mutation only in this isolated disposable schema.
# Most of these leave the earlier column and named index tests unchanged.
drift() {
  sql -c "$1"
  "$fixture" catalog
  sql -c "$2"
  "$fixture" exact
}
drift 'ALTER TABLE public.store ALTER COLUMN created_at DROP DEFAULT' 'ALTER TABLE public.store ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP'
drift 'ALTER TABLE public.store ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP(3)' 'ALTER TABLE public.store ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP'
drift "ALTER TABLE public.store ALTER COLUMN version SET DEFAULT 'unexpected'" 'ALTER TABLE public.store ALTER COLUMN version DROP DEFAULT'
drift 'ALTER TABLE public.store DROP CONSTRAINT store_pkey' 'ALTER TABLE public.store ADD CONSTRAINT store_pkey PRIMARY KEY(id)'
drift 'ALTER TABLE public.store DROP CONSTRAINT store_pkey; ALTER TABLE public.store ADD CONSTRAINT store_pkey PRIMARY KEY(id) DEFERRABLE INITIALLY DEFERRED' 'ALTER TABLE public.store DROP CONSTRAINT store_pkey; ALTER TABLE public.store ADD CONSTRAINT store_pkey PRIMARY KEY(id)'
drift 'CREATE INDEX extra_store_idx ON public.store(idx)' 'DROP INDEX public.extra_store_idx'
drift 'ALTER TABLE public.store ADD CONSTRAINT fixture_check CHECK (idx >= 0)' 'ALTER TABLE public.store DROP CONSTRAINT fixture_check'
drift 'ALTER TABLE public.store ADD CONSTRAINT fixture_store_user_fk FOREIGN KEY(user_id) REFERENCES public.users(id)' 'ALTER TABLE public.store DROP CONSTRAINT fixture_store_user_fk'
drift 'CREATE TABLE public.store_reference(target uuid REFERENCES public.store(id) ON DELETE CASCADE)' 'DROP TABLE public.store_reference'
drift 'ALTER TABLE public.store ENABLE ROW LEVEL SECURITY' 'ALTER TABLE public.store DISABLE ROW LEVEL SECURITY'
drift 'CREATE POLICY fixture_store_scope ON public.store USING (false)' 'DROP POLICY fixture_store_scope ON public.store'
drift 'CREATE RULE fixture_store_rule AS ON DELETE TO public.store DO INSTEAD NOTHING' 'DROP RULE fixture_store_rule ON public.store'
sql <<'SQL'
CREATE FUNCTION public.fixture_store_trigger() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN OLD; END; $$;
CREATE TRIGGER fixture_store_delete BEFORE DELETE ON public.store FOR EACH ROW EXECUTE FUNCTION public.fixture_store_trigger();
ALTER TABLE public.store DISABLE TRIGGER fixture_store_delete;
SQL
"$fixture" catalog
sql <<'SQL'
DROP TRIGGER fixture_store_delete ON public.store;
DROP FUNCTION public.fixture_store_trigger();
SQL
"$fixture" exact
drift 'CREATE TABLE public.store_child() INHERITS (public.store)' 'DROP TABLE public.store_child'
drift 'DROP INDEX public.record_uniq; CREATE UNIQUE INDEX record_uniq ON public.store(user_id,host,tag,idx DESC)' 'DROP INDEX public.record_uniq; CREATE UNIQUE INDEX record_uniq ON public.store(user_id,host,tag,idx)'
drift 'DROP INDEX public.record_uniq; CREATE UNIQUE INDEX record_uniq ON public.store(user_id,host,tag text_pattern_ops,idx)' 'DROP INDEX public.record_uniq; CREATE UNIQUE INDEX record_uniq ON public.store(user_id,host,tag,idx)'
drift 'DROP INDEX public.record_uniq; CREATE UNIQUE INDEX record_uniq ON public.store(user_id,host,tag COLLATE pg_catalog."C",idx)' 'DROP INDEX public.record_uniq; CREATE UNIQUE INDEX record_uniq ON public.store(user_id,host,tag,idx)'
drift 'ALTER TABLE public.store ALTER COLUMN tag TYPE text COLLATE pg_catalog."C"' 'ALTER TABLE public.store ALTER COLUMN tag TYPE text COLLATE pg_catalog."default"'


# Account/session catalog drift. The pinned users migration deliberately
# leaves verified_at as the sixth dropped slot; sessions has no tombstone.
test "$(sql -Atc "SELECT pg_catalog.count(*) FROM pg_catalog.pg_attribute WHERE attrelid='public.users'::pg_catalog.regclass AND attnum=6 AND attisdropped AND atttypid=0")" = 1
test "$(sql -Atc "SELECT pg_catalog.count(*) FROM pg_catalog.pg_attribute WHERE attrelid='public.sessions'::pg_catalog.regclass AND attnum>0 AND attisdropped")" = 0
"$fixture" exact
drift 'ALTER TABLE public.users DROP CONSTRAINT users_pkey' 'ALTER TABLE public.users ADD CONSTRAINT users_pkey PRIMARY KEY(id)'
drift 'ALTER TABLE public.users DROP CONSTRAINT users_username_key' 'ALTER TABLE public.users ADD CONSTRAINT users_username_key UNIQUE(username)'
drift 'ALTER TABLE public.users DROP CONSTRAINT users_email_key' 'ALTER TABLE public.users ADD CONSTRAINT users_email_key UNIQUE(email)'
drift 'ALTER TABLE public.users DROP CONSTRAINT users_password_key' 'ALTER TABLE public.users ADD CONSTRAINT users_password_key UNIQUE(password)'
drift 'ALTER TABLE public.sessions DROP CONSTRAINT sessions_pkey' 'ALTER TABLE public.sessions ADD CONSTRAINT sessions_pkey PRIMARY KEY(id)'
drift 'ALTER TABLE public.sessions DROP CONSTRAINT sessions_token_key' 'ALTER TABLE public.sessions ADD CONSTRAINT sessions_token_key UNIQUE(token)'
drift 'ALTER TABLE public.users DROP CONSTRAINT users_username_key; ALTER TABLE public.users ADD CONSTRAINT users_username_key UNIQUE(username) DEFERRABLE INITIALLY DEFERRED' 'ALTER TABLE public.users DROP CONSTRAINT users_username_key; ALTER TABLE public.users ADD CONSTRAINT users_username_key UNIQUE(username)'
drift 'DROP INDEX public.username_unique_idx' 'CREATE UNIQUE INDEX username_unique_idx ON public.users(LOWER(username))'
drift 'DROP INDEX public.email_unique_idx; CREATE UNIQUE INDEX email_unique_idx ON public.users(UPPER(email))' 'DROP INDEX public.email_unique_idx; CREATE UNIQUE INDEX email_unique_idx ON public.users(LOWER(email))'
drift 'DROP INDEX public.username_unique_idx; CREATE UNIQUE INDEX username_unique_idx ON public.users(LOWER(email))' 'DROP INDEX public.username_unique_idx; CREATE UNIQUE INDEX username_unique_idx ON public.users(LOWER(username))'
drift 'DROP INDEX public.username_unique_idx; CREATE UNIQUE INDEX username_unique_idx ON public.users(LOWER(username) COLLATE pg_catalog."C")' 'DROP INDEX public.username_unique_idx; CREATE UNIQUE INDEX username_unique_idx ON public.users(LOWER(username))'
drift 'CREATE INDEX extra_users_idx ON public.users(created_at)' 'DROP INDEX public.extra_users_idx'
drift 'ALTER TABLE public.sessions ADD CONSTRAINT fixture_account_fk FOREIGN KEY(user_id) REFERENCES public.users(id)' 'ALTER TABLE public.sessions DROP CONSTRAINT fixture_account_fk'
drift 'CREATE TABLE public.session_reference(target bigint REFERENCES public.sessions(id) ON DELETE CASCADE)' 'DROP TABLE public.session_reference'
drift 'ALTER TABLE public.users ENABLE ROW LEVEL SECURITY' 'ALTER TABLE public.users DISABLE ROW LEVEL SECURITY'
drift 'CREATE POLICY fixture_session_policy ON public.sessions USING (false)' 'DROP POLICY fixture_session_policy ON public.sessions'
drift 'CREATE RULE fixture_account_rule AS ON DELETE TO public.users DO INSTEAD NOTHING' 'DROP RULE fixture_account_rule ON public.users'
sql <<'SQL'
CREATE FUNCTION public.fixture_session_trigger() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN OLD; END; $$;
CREATE TRIGGER fixture_session_delete BEFORE DELETE ON public.sessions FOR EACH ROW EXECUTE FUNCTION public.fixture_session_trigger();
ALTER TABLE public.sessions DISABLE TRIGGER fixture_session_delete;
SQL
"$fixture" catalog
sql <<'SQL'
DROP TRIGGER fixture_session_delete ON public.sessions;
DROP FUNCTION public.fixture_session_trigger();
SQL
"$fixture" exact
drift 'ALTER TABLE public.users ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP' 'ALTER TABLE public.users ALTER COLUMN created_at SET DEFAULT now()'
drift 'ALTER TABLE public.users ALTER COLUMN id DROP DEFAULT' "ALTER TABLE public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass)"
drift "ALTER TABLE public.sessions ALTER COLUMN user_id SET DEFAULT nextval('public.sessions_user_id_seq'::regclass)" 'ALTER TABLE public.sessions ALTER COLUMN user_id DROP DEFAULT'
drift 'ALTER SEQUENCE public.users_id_seq INCREMENT BY 2' 'ALTER SEQUENCE public.users_id_seq INCREMENT BY 1'
drift 'ALTER SEQUENCE public.sessions_id_seq CACHE 2' 'ALTER SEQUENCE public.sessions_id_seq CACHE 1'
drift 'ALTER SEQUENCE public.sessions_user_id_seq OWNED BY NONE' 'ALTER SEQUENCE public.sessions_user_id_seq OWNED BY public.sessions.user_id'
drift 'CREATE SEQUENCE public.extra_users_seq OWNED BY public.users.id' 'DROP SEQUENCE public.extra_users_seq'
drift 'CREATE TABLE public.users_child() INHERITS (public.users)' 'DROP TABLE public.users_child'
drift 'ALTER TABLE public.sessions ALTER COLUMN token TYPE varchar(128) COLLATE pg_catalog."C"' 'ALTER TABLE public.sessions ALTER COLUMN token TYPE varchar(128) COLLATE pg_catalog."default"'

# Additional legacy history/SQLx ledger catalog-only drift controls.
source fixtures/history-catalog.sh

# Run the additional-domain negative last: dropping the column leaves a
# physical pg_attribute tombstone. The intentionally strict exact-migration
# profile must reject both the extra live column and its dropped slot.
sql <<'SQL'
CREATE DOMAIN public.text AS pg_catalog.text;
ALTER TABLE public.store ADD COLUMN extra_domain public.text;
SQL
"$fixture" catalog
sql <<'SQL'
ALTER TABLE public.store DROP COLUMN extra_domain;
DROP DOMAIN public.text;
SQL
test "$(sql -Atc "SELECT pg_catalog.count(*) FROM pg_catalog.pg_attribute WHERE attrelid='public.store'::pg_catalog.regclass AND attnum>0 AND attisdropped")" = 1
"$fixture" catalog
# The disposable database is now deliberately outside the exact physical
# profile. The workflow removes it; recreating production tables is forbidden.
