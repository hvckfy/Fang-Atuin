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
# Extra invalid columns may not disappear due to namespace filtering.
sql <<'SQL'
CREATE DOMAIN public.text AS pg_catalog.text;
ALTER TABLE public.store ADD COLUMN extra_domain public.text;
SQL
"$fixture" catalog
sql <<'SQL'
ALTER TABLE public.store DROP COLUMN extra_domain;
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
