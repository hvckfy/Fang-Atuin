-- CI-ONLY disposable empty A3 + Atuin protected-v2 schema face.
-- Not a migration, installer, production script, role creation, or runtime
-- integration. The independent stock/ledger oracle and fresh-guard.sql
-- MUST run under the same admitted owner transaction before these statements.
-- This file neither begins nor commits that transaction.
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

CREATE SCHEMA fang_session_store_a3 AUTHORIZATION fang_at_v2_owner;
CREATE SCHEMA fang_atuin_protected_auth_v2 AUTHORIZATION fang_at_v2_owner;
REVOKE ALL ON SCHEMA fang_session_store_a3, fang_atuin_protected_auth_v2 FROM PUBLIC;

CREATE TABLE fang_session_store_a3.store_meta (
    singleton pg_catalog.int4 NOT NULL,
    schema_version pg_catalog.int4 NOT NULL,
    installation_id pg_catalog.int8 NOT NULL,
    tenant_id pg_catalog.int8 NOT NULL,
    total_retained pg_catalog.int8 NOT NULL,
    max_total_retained pg_catalog.int8 NOT NULL,
    max_account_retained pg_catalog.int8 NOT NULL,
    max_lifetime_seconds pg_catalog.int8 NOT NULL,
    active_profile pg_catalog.int4 NOT NULL,
    active_key_id pg_catalog.int8 NOT NULL,
    config_generation pg_catalog.int8 NOT NULL,
    CONSTRAINT store_meta_pkey PRIMARY KEY(singleton),
    CONSTRAINT store_meta_tenant_key UNIQUE(tenant_id),
    CONSTRAINT store_meta_singleton CHECK(singleton=1),
    CONSTRAINT store_meta_version CHECK(schema_version=3),
    CONSTRAINT store_meta_installation CHECK(installation_id>0),
    CONSTRAINT store_meta_tenant CHECK(tenant_id>0),
    CONSTRAINT store_meta_retained CHECK(total_retained>=0),
    CONSTRAINT store_meta_total_limit_positive CHECK(max_total_retained>0),
    CONSTRAINT store_meta_account_limit_positive CHECK(max_account_retained>0),
    CONSTRAINT store_meta_limit_order CHECK(max_account_retained<=max_total_retained),
    CONSTRAINT store_meta_charge_bounded CHECK(total_retained<=max_total_retained),
    CONSTRAINT store_meta_lifetime_positive CHECK(max_lifetime_seconds>0),
    CONSTRAINT store_meta_cli_profile CHECK(active_profile=2),
    CONSTRAINT store_meta_key CHECK(active_key_id>0),
    CONSTRAINT store_meta_generation CHECK(config_generation>0)
);

CREATE TABLE fang_session_store_a3.account_scope (
    tenant_id pg_catalog.int8 NOT NULL,
    account_id pg_catalog.int8 NOT NULL,
    credential_epoch pg_catalog.int8 NOT NULL,
    verifier_revision pg_catalog.int8 NOT NULL,
    clock_floor_seconds pg_catalog.int8 NOT NULL,
    retained_count pg_catalog.int8 NOT NULL,
    CONSTRAINT account_scope_pkey PRIMARY KEY(tenant_id,account_id),
    CONSTRAINT account_scope_tenant CHECK(tenant_id>0),
    CONSTRAINT account_scope_account CHECK(account_id>0),
    CONSTRAINT account_scope_epoch CHECK(credential_epoch>0),
    CONSTRAINT account_scope_revision CHECK(verifier_revision>0),
    CONSTRAINT account_scope_floor CHECK(clock_floor_seconds>=0),
    CONSTRAINT account_scope_retained CHECK(retained_count>=0),
    CONSTRAINT account_scope_store_tenant FOREIGN KEY(tenant_id)
        REFERENCES fang_session_store_a3.store_meta(tenant_id) ON UPDATE RESTRICT ON DELETE RESTRICT
);

CREATE TABLE fang_session_store_a3.session_digest (
    session_profile pg_catalog.int4 NOT NULL,
    key_id pg_catalog.int8 NOT NULL,
    token_digest pg_catalog.bytea NOT NULL,
    tenant_id pg_catalog.int8 NOT NULL,
    account_id pg_catalog.int8 NOT NULL,
    issued_at_seconds pg_catalog.int8 NOT NULL,
    expires_at_seconds pg_catalog.int8 NOT NULL,
    issued_limit_seconds pg_catalog.int8 NOT NULL,
    credential_epoch pg_catalog.int8 NOT NULL,
    revoked pg_catalog.bool NOT NULL,
    CONSTRAINT session_digest_pkey PRIMARY KEY(session_profile,key_id,token_digest),
    CONSTRAINT session_digest_cli_profile CHECK(session_profile=2),
    CONSTRAINT session_digest_key CHECK(key_id>0),
    CONSTRAINT session_digest_width CHECK(pg_catalog.octet_length(token_digest)=32),
    CONSTRAINT session_digest_tenant CHECK(tenant_id>0),
    CONSTRAINT session_digest_account CHECK(account_id>0),
    CONSTRAINT session_digest_issued CHECK(issued_at_seconds>=0),
    CONSTRAINT session_digest_expiry CHECK(expires_at_seconds>issued_at_seconds),
    CONSTRAINT session_digest_limit CHECK(issued_limit_seconds>0),
    CONSTRAINT session_digest_window CHECK(expires_at_seconds::pg_catalog.numeric-issued_at_seconds::pg_catalog.numeric<=issued_limit_seconds::pg_catalog.numeric),
    CONSTRAINT session_digest_epoch CHECK(credential_epoch>0),
    CONSTRAINT session_digest_scope FOREIGN KEY(tenant_id,account_id)
        REFERENCES fang_session_store_a3.account_scope(tenant_id,account_id) ON UPDATE RESTRICT ON DELETE RESTRICT
);
-- One bounded account-prefix/expiry index; no unproven extra index for
-- the currently finite account-wide revoke scan.
CREATE INDEX session_digest_cleanup ON fang_session_store_a3.session_digest
    USING btree(tenant_id,account_id,expires_at_seconds,session_profile,key_id,token_digest);

CREATE TABLE fang_atuin_protected_auth_v2.schema_version (
    singleton pg_catalog.int4 NOT NULL,
    version pg_catalog.int4 NOT NULL,
    source_sha256 pg_catalog.bytea NOT NULL,
    stock_ledger_sha256 pg_catalog.bytea NOT NULL,
    CONSTRAINT schema_version_pkey PRIMARY KEY(singleton),
    CONSTRAINT schema_version_singleton CHECK(singleton=1),
    CONSTRAINT schema_version_v2 CHECK(version=2),
    CONSTRAINT schema_version_source_width CHECK(pg_catalog.octet_length(source_sha256)=32),
    CONSTRAINT schema_version_ledger_width CHECK(pg_catalog.octet_length(stock_ledger_sha256)=32),
    CONSTRAINT schema_version_store FOREIGN KEY(singleton)
        REFERENCES fang_session_store_a3.store_meta(singleton) ON UPDATE RESTRICT ON DELETE RESTRICT
);

CREATE TABLE fang_atuin_protected_auth_v2.user_binding (
    tenant_id pg_catalog.int8 NOT NULL,
    account_id pg_catalog.int8 NOT NULL,
    stock_user_id pg_catalog.int8 NOT NULL,
    CONSTRAINT user_binding_pkey PRIMARY KEY(tenant_id,account_id),
    CONSTRAINT user_binding_stock_key UNIQUE(stock_user_id),
    CONSTRAINT user_binding_tenant CHECK(tenant_id>0),
    CONSTRAINT user_binding_account CHECK(account_id>0),
    CONSTRAINT user_binding_stock_positive CHECK(stock_user_id>0),
    CONSTRAINT user_binding_exact_id CHECK(account_id=stock_user_id),
    CONSTRAINT user_binding_scope FOREIGN KEY(tenant_id,account_id)
        REFERENCES fang_session_store_a3.account_scope(tenant_id,account_id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT user_binding_stock FOREIGN KEY(stock_user_id)
        REFERENCES public.users(id) ON UPDATE RESTRICT ON DELETE RESTRICT
);

REVOKE ALL ON ALL TABLES IN SCHEMA fang_session_store_a3, fang_atuin_protected_auth_v2 FROM PUBLIC;
-- Marker rows and exact grants are separate fixture statements. This
-- creates no user, binding, session, raw credential, or stock data.
