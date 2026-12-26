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

-- The CI fixture computes SHA-256 of exactly the ordered schema-source
-- files defined in README. Supply it as a safely quoted psql variable.
-- Explicit synthetic IDs/limits are NOT production defaults.
INSERT INTO fang_session_store_a3.store_meta(singleton,schema_version,installation_id,tenant_id,total_retained,
    max_total_retained,max_account_retained,max_lifetime_seconds,active_profile,active_key_id,config_generation)
VALUES(1,3,71,13,0,32,8,600,2,7,11);
INSERT INTO fang_atuin_protected_auth_v2.schema_version(singleton,version,source_sha256,stock_ledger_sha256)
SELECT 1,2,pg_catalog.decode(:'a3_source_sha256','hex'),
    pg_catalog.decode('c5817097c29de923873574322234ece98bc1d0d1fdb3431751d43027943aab97','hex')
WHERE :'a3_source_sha256' ~ '^[0-9a-f]{64}$';
-- Hosted owner requires both actual INSERT 0 1; complete exact catalogue,
-- marker row, source digest, and unchanged stock ledger before COMMIT.
