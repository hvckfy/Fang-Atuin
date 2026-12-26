-- CI ONLY. Start the owner transaction before including this file; it
-- remains open. Trusted fixture must check exact SQLx ledger and stock
-- catalogue on this actual connection after locks, before schema.sql.
SET LOCAL search_path TO pg_catalog;
SET LOCAL row_security TO off;
SET LOCAL lock_timeout TO '5s';
SET LOCAL statement_timeout TO '20s';
DO $guard$
BEGIN
    IF pg_catalog.current_database() <> 'fang_atuin_v2_ci'
        OR current_user <> 'fang_at_v2_owner'
        OR session_user <> current_user
        OR pg_catalog.current_setting('server_version_num') <> '170006'
        OR pg_catalog.current_setting('server_encoding') <> 'UTF8'
        OR pg_catalog.current_setting('client_encoding') <> 'UTF8'
        OR pg_catalog.current_setting('transaction_isolation') <> 'read committed'
        OR pg_catalog.current_setting('transaction_read_only') <> 'off'
        OR pg_catalog.pg_is_in_recovery()
        OR pg_catalog.pg_my_temp_schema() <> 0
        OR EXISTS (SELECT 1 FROM pg_catalog.pg_locks WHERE pid=pg_catalog.pg_backend_pid() AND locktype='advisory')
        OR NOT EXISTS (SELECT 1 FROM pg_catalog.pg_stat_ssl WHERE pid=pg_catalog.pg_backend_pid()
                        AND ssl AND version IN ('TLSv1.2','TLSv1.3'))
        OR NOT pg_catalog.pg_try_advisory_xact_lock(5062413524388757809::pg_catalog.int8)
    THEN RAISE EXCEPTION 'protected v2 fixture identity or maintenance guard refused'; END IF;
END;
$guard$;
LOCK TABLE public._sqlx_migrations, public.users, public.sessions, public.history, public.store, public.records
    IN ACCESS EXCLUSIVE MODE;
DO $guard$
DECLARE
    selected_roles pg_catalog.text[] := ARRAY[
        'fang_at_v2_owner','fang_at_v2_credential','fang_at_v2_preview','fang_at_v2_issue',
        'fang_at_v2_record_read','fang_at_v2_record_write','fang_at_v2_record_reset',
        'fang_at_v2_password_change','fang_at_v2_self_revoke'];
BEGIN
    IF (SELECT pg_catalog.count(*) FROM pg_catalog.pg_roles r WHERE r.rolname::pg_catalog.text=ANY(selected_roles)
        AND r.rolcanlogin AND NOT r.rolinherit AND NOT r.rolsuper AND NOT r.rolcreaterole
        AND NOT r.rolcreatedb AND NOT r.rolreplication AND NOT r.rolbypassrls AND r.rolconfig IS NULL) <> 9
        OR NOT EXISTS(SELECT 1 FROM pg_catalog.pg_database d JOIN pg_catalog.pg_roles r ON r.oid=d.datdba
            WHERE d.datname=pg_catalog.current_database() AND d.datallowconn AND NOT d.datistemplate AND r.rolname=current_user)
        OR EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members m
            WHERE m.member IN (SELECT oid FROM pg_catalog.pg_roles WHERE rolname::pg_catalog.text=ANY(selected_roles))
                OR m.roleid IN (SELECT oid FROM pg_catalog.pg_roles WHERE rolname::pg_catalog.text=ANY(selected_roles))
                OR m.grantor IN (SELECT oid FROM pg_catalog.pg_roles WHERE rolname::pg_catalog.text=ANY(selected_roles)))
        OR EXISTS(SELECT 1 FROM pg_catalog.pg_db_role_setting d
            WHERE d.setdatabase=(SELECT oid FROM pg_catalog.pg_database WHERE datname=pg_catalog.current_database())
               OR d.setrole IN (SELECT oid FROM pg_catalog.pg_roles WHERE rolname::pg_catalog.text=ANY(selected_roles)))
        OR EXISTS(SELECT 1 FROM pg_catalog.pg_default_acl d
            WHERE d.defaclrole IN (SELECT oid FROM pg_catalog.pg_roles WHERE rolname::pg_catalog.text=ANY(selected_roles))
               OR d.defaclnamespace=(SELECT oid FROM pg_catalog.pg_namespace WHERE nspname='public'))
        OR (SELECT pg_catalog.count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_catalog.pg_roles r ON r.oid=c.relowner
            WHERE n.nspname='public' AND c.relkind='r' AND r.rolname=current_user
              AND c.relname IN ('_sqlx_migrations','users','sessions','history','store','records')) <> 6
        OR EXISTS(SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname IN
            ('fang_session_store_a1','fang_session_store_a2','fang_session_store_a3',
             'fang_atuin_protected_auth','fang_atuin_protected_auth_v2'))
    THEN RAISE EXCEPTION 'protected v2 fixture exclusive roles or schema guard refused'; END IF;
    IF (SELECT pg_catalog.count(*) FROM public._sqlx_migrations) <> 22
        OR EXISTS(SELECT 1 FROM public.users) OR EXISTS(SELECT 1 FROM public.sessions)
        OR EXISTS(SELECT 1 FROM public.history) OR EXISTS(SELECT 1 FROM public.store)
        OR EXISTS(SELECT 1 FROM public.records)
    THEN RAISE EXCEPTION 'protected v2 fixture is not empty'; END IF;
END;
$guard$;
