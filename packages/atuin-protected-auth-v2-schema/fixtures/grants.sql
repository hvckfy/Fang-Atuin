DO $fixture_guard$
BEGIN
    IF pg_catalog.current_database()<>'fang_atuin_v2_ci' OR current_user<>'fang_at_v2_owner'
       OR session_user<>current_user OR pg_catalog.current_setting('server_version_num')<>'170006'
       OR pg_catalog.current_setting('transaction_read_only')<>'off'
       OR pg_catalog.current_setting('search_path')<>'pg_catalog'
       OR pg_catalog.current_setting('row_security')<>'off'
       OR NOT EXISTS(SELECT 1 FROM pg_catalog.pg_locks l
          WHERE l.pid=pg_catalog.pg_backend_pid() AND l.locktype='advisory'
            AND l.database=(SELECT oid FROM pg_catalog.pg_database WHERE datname=pg_catalog.current_database())
            AND l.classid=1178684999::pg_catalog.oid AND l.objid=1397965105::pg_catalog.oid
            AND l.objsubid=1 AND l.mode='ExclusiveLock' AND l.granted)
       OR (SELECT pg_catalog.count(DISTINCT l.relation) FROM pg_catalog.pg_locks l
           JOIN pg_catalog.pg_class c ON c.oid=l.relation JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
           WHERE l.pid=pg_catalog.pg_backend_pid() AND l.locktype='relation' AND l.mode='AccessExclusiveLock'
             AND l.granted AND n.nspname='public' AND c.relname IN
             ('_sqlx_migrations','users','sessions','history','store','records'))<>6
    THEN RAISE EXCEPTION 'protected v2 fixture transaction guard refused'; END IF;
END;
$fixture_guard$;

-- Only disposable owner; role credentials and database are provisioned
-- by the independent hosted fixture. No CREATE ROLE or password here.
REVOKE ALL ON DATABASE fang_atuin_v2_ci FROM PUBLIC;
GRANT CONNECT ON DATABASE fang_atuin_v2_ci TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA fang_session_store_a3, fang_atuin_protected_auth_v2, public TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(singleton,schema_version,installation_id,tenant_id,max_total_retained,max_account_retained,max_lifetime_seconds,active_profile,active_key_id,config_generation) ON fang_session_store_a3.store_meta TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(total_retained) ON fang_session_store_a3.store_meta TO fang_at_v2_issue;
GRANT UPDATE(total_retained) ON fang_session_store_a3.store_meta TO fang_at_v2_issue;
GRANT SELECT(tenant_id,account_id,credential_epoch,verifier_revision,clock_floor_seconds) ON fang_session_store_a3.account_scope TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(retained_count) ON fang_session_store_a3.account_scope TO fang_at_v2_issue,fang_at_v2_password_change;
GRANT UPDATE(clock_floor_seconds) ON fang_session_store_a3.account_scope TO fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT UPDATE(retained_count) ON fang_session_store_a3.account_scope TO fang_at_v2_issue;
GRANT UPDATE(credential_epoch,verifier_revision) ON fang_session_store_a3.account_scope TO fang_at_v2_password_change;
GRANT SELECT(session_profile,key_id,token_digest,tenant_id,account_id,issued_at_seconds,expires_at_seconds,issued_limit_seconds,credential_epoch,revoked) ON fang_session_store_a3.session_digest TO fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT INSERT(session_profile,key_id,token_digest,tenant_id,account_id,issued_at_seconds,expires_at_seconds,issued_limit_seconds,credential_epoch,revoked) ON fang_session_store_a3.session_digest TO fang_at_v2_issue;
GRANT UPDATE(revoked) ON fang_session_store_a3.session_digest TO fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(singleton,version,source_sha256,stock_ledger_sha256) ON fang_atuin_protected_auth_v2.schema_version TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(tenant_id,account_id,stock_user_id) ON fang_atuin_protected_auth_v2.user_binding TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(id) ON public.users TO fang_at_v2_credential,fang_at_v2_preview,fang_at_v2_issue,fang_at_v2_record_read,fang_at_v2_record_write,fang_at_v2_record_reset,fang_at_v2_password_change,fang_at_v2_self_revoke;
GRANT SELECT(username,password) ON public.users TO fang_at_v2_credential,fang_at_v2_issue,fang_at_v2_password_change;
GRANT UPDATE(password) ON public.users TO fang_at_v2_password_change;
GRANT SELECT(user_id,client_id,host,idx,timestamp,version,tag,data,cek) ON public.store TO fang_at_v2_record_read;
GRANT SELECT(id,user_id,host,tag,idx) ON public.store TO fang_at_v2_record_write;
GRANT INSERT(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id) ON public.store TO fang_at_v2_record_write;
GRANT SELECT(user_id) ON public.store TO fang_at_v2_record_reset;
GRANT DELETE ON public.store TO fang_at_v2_record_reset;
-- No service grant to public.sessions, history, records, migrations ledger,
-- sequences, physical session/account DELETE or any registration/owner action.
