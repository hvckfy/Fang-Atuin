-- Run only inside the same explicit installation transaction, with exclusive
-- maintenance of a NEW stock-seeded database and an independent stock witness.
SET LOCAL search_path TO pg_catalog;
SET LOCAL row_security TO off;
SET LOCAL lock_timeout TO '5s';
SET LOCAL statement_timeout TO '10s';
LOCK TABLE public._sqlx_migrations, public.users, public.sessions, public.history, public.store, public.records
    IN ACCESS EXCLUSIVE MODE;

DO $guard$
BEGIN
    IF session_user <> current_user OR EXISTS (
        SELECT 1 FROM pg_catalog.pg_roles r
        WHERE r.rolname = current_user AND
            (NOT r.rolcanlogin OR r.rolinherit OR r.rolsuper OR r.rolcreaterole OR r.rolcreatedb
             OR r.rolreplication OR r.rolbypassrls)
    ) OR NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_database d JOIN pg_catalog.pg_roles r ON r.oid=d.datdba
        WHERE d.datname=pg_catalog.current_database() AND r.rolname=current_user
    ) OR EXISTS (
        SELECT 1 FROM pg_catalog.pg_auth_members m JOIN pg_catalog.pg_roles r ON r.oid=m.member
        WHERE r.rolname=current_user
    ) OR (SELECT pg_catalog.count(*) FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_catalog.pg_roles r ON r.oid=c.relowner
        WHERE n.nspname='public' AND c.relkind='r' AND r.rolname=current_user
            AND c.relname IN ('_sqlx_migrations','users','sessions','history','store','records')) <> 6
    THEN RAISE EXCEPTION 'protected auth owner guard refused'; END IF;

    IF EXISTS (SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname='fang_atuin_protected_auth')
        OR (SELECT pg_catalog.count(*) FROM public._sqlx_migrations) <> 22
        OR EXISTS (SELECT 1 FROM public.users)
        OR EXISTS (SELECT 1 FROM public.sessions)
        OR EXISTS (SELECT 1 FROM public.history)
        OR EXISTS (SELECT 1 FROM public.store)
        OR EXISTS (SELECT 1 FROM public.records)
    THEN RAISE EXCEPTION 'protected auth fresh profile guard refused'; END IF;
END;
$guard$;
