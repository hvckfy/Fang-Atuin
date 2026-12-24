#!/usr/bin/env bash
# Sourced only by the approved disposable PostgreSQL schema fixture after
# reversible store/account controls and before the last dropped-store-slot case.
# Do not run these synthetic DDLs on any application database.
test "${FANG_ATUIN_DISPOSABLE_SCHEMA_FIXTURE:-}" = yes
test -n "$fixture"

drift 'ALTER TABLE public._sqlx_migrations DROP CONSTRAINT _sqlx_migrations_pkey' 'ALTER TABLE public._sqlx_migrations ADD CONSTRAINT _sqlx_migrations_pkey PRIMARY KEY(version)'
drift 'ALTER TABLE public.history DROP CONSTRAINT history_pkey' 'ALTER TABLE public.history ADD CONSTRAINT history_pkey PRIMARY KEY(id)'
drift 'ALTER TABLE public.history DROP CONSTRAINT history_client_id_key' 'ALTER TABLE public.history ADD CONSTRAINT history_client_id_key UNIQUE(client_id)'
drift 'ALTER TABLE public.history DROP CONSTRAINT history_client_id_key; ALTER TABLE public.history ADD CONSTRAINT history_client_id_key UNIQUE(client_id) DEFERRABLE INITIALLY DEFERRED' 'ALTER TABLE public.history DROP CONSTRAINT history_client_id_key; ALTER TABLE public.history ADD CONSTRAINT history_client_id_key UNIQUE(client_id)'
drift 'DROP INDEX public.history_deleted_index' 'CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)'
drift 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(user_id,client_id,deleted_at)' 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)'
drift 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at DESC)' 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)'
drift 'DROP INDEX public.history_deleted_index; CREATE UNIQUE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)' 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)'
drift 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id text_pattern_ops,user_id,deleted_at)' 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)'
drift 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id COLLATE pg_catalog."C",user_id,deleted_at)' 'DROP INDEX public.history_deleted_index; CREATE INDEX history_deleted_index ON public.history(client_id,user_id,deleted_at)'
drift 'CREATE INDEX extra_history_idx ON public.history(created_at)' 'DROP INDEX public.extra_history_idx'
drift 'ALTER TABLE public.history ADD CONSTRAINT fixture_history_check CHECK (user_id > 0)' 'ALTER TABLE public.history DROP CONSTRAINT fixture_history_check'
drift 'ALTER TABLE public.history ADD CONSTRAINT fixture_history_fk FOREIGN KEY(user_id) REFERENCES public.users(id)' 'ALTER TABLE public.history DROP CONSTRAINT fixture_history_fk'
drift 'CREATE TABLE public.history_reference(target bigint REFERENCES public.history(id) ON DELETE CASCADE)' 'DROP TABLE public.history_reference'
drift 'ALTER TABLE public.history ENABLE ROW LEVEL SECURITY' 'ALTER TABLE public.history DISABLE ROW LEVEL SECURITY'
drift 'CREATE POLICY fixture_ledger_policy ON public._sqlx_migrations USING (false)' 'DROP POLICY fixture_ledger_policy ON public._sqlx_migrations'
drift 'CREATE RULE fixture_history_rule AS ON DELETE TO public.history DO INSTEAD NOTHING' 'DROP RULE fixture_history_rule ON public.history'
sql <<'SQL'
CREATE FUNCTION public.fixture_history_trigger() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN OLD; END; $$;
CREATE TRIGGER fixture_history_delete BEFORE DELETE ON public.history FOR EACH ROW EXECUTE FUNCTION public.fixture_history_trigger();
ALTER TABLE public.history DISABLE TRIGGER fixture_history_delete;
SQL
"$fixture" catalog
sql <<'SQL'
DROP TRIGGER fixture_history_delete ON public.history;
DROP FUNCTION public.fixture_history_trigger();
SQL
"$fixture" exact
drift 'ALTER TABLE public._sqlx_migrations ALTER COLUMN installed_on SET DEFAULT CURRENT_TIMESTAMP' 'ALTER TABLE public._sqlx_migrations ALTER COLUMN installed_on SET DEFAULT now()'
drift 'ALTER TABLE public.history ALTER COLUMN created_at DROP DEFAULT' 'ALTER TABLE public.history ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP'
drift 'ALTER TABLE public.history ALTER COLUMN id DROP DEFAULT' "ALTER TABLE public.history ALTER COLUMN id SET DEFAULT nextval('public.history_id_seq'::regclass)"
drift "ALTER TABLE public.history ALTER COLUMN user_id SET DEFAULT nextval('public.history_user_id_seq'::regclass)" 'ALTER TABLE public.history ALTER COLUMN user_id DROP DEFAULT'
drift 'ALTER TABLE public.history ALTER COLUMN deleted_at SET DEFAULT now()' 'ALTER TABLE public.history ALTER COLUMN deleted_at DROP DEFAULT'
drift 'ALTER SEQUENCE public.history_id_seq INCREMENT BY 2' 'ALTER SEQUENCE public.history_id_seq INCREMENT BY 1'
drift 'ALTER SEQUENCE public.history_user_id_seq CACHE 2' 'ALTER SEQUENCE public.history_user_id_seq CACHE 1'
drift 'ALTER SEQUENCE public.history_user_id_seq OWNED BY NONE' 'ALTER SEQUENCE public.history_user_id_seq OWNED BY public.history.user_id'
drift 'CREATE SEQUENCE public.extra_ledger_seq OWNED BY public._sqlx_migrations.version' 'DROP SEQUENCE public.extra_ledger_seq'
drift 'CREATE TABLE public.history_child() INHERITS (public.history)' 'DROP TABLE public.history_child'
drift 'ALTER TABLE public.history ALTER COLUMN client_id TYPE text COLLATE pg_catalog."C"' 'ALTER TABLE public.history ALTER COLUMN client_id TYPE text COLLATE pg_catalog."default"'
drift 'CREATE TABLE public.total_history_count_user(id bigint)' 'DROP TABLE public.total_history_count_user'
sql <<'SQL'
CREATE FUNCTION public.user_history_count() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NEW; END; $$;
SQL
"$fixture" catalog
sql <<'SQL'
DROP FUNCTION public.user_history_count();
SQL
"$fixture" exact
# Never read or mutate actual legacy records/event_type or sequence state.
