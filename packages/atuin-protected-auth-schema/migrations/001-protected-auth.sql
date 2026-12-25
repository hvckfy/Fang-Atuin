-- Fang-Atuin protected authentication schema v1, explicit new-empty profile.
-- This is NOT a stock Atuin migration and is NOT automatically applied.
CREATE SCHEMA fang_atuin_protected_auth AUTHORIZATION CURRENT_USER;
REVOKE ALL ON SCHEMA fang_atuin_protected_auth FROM PUBLIC;

CREATE TABLE fang_atuin_protected_auth.schema_version (
    singleton pg_catalog.int4 NOT NULL,
    version pg_catalog.int4 NOT NULL,
    source_sha256 pg_catalog.bytea NOT NULL,
    CONSTRAINT schema_version_pkey PRIMARY KEY (singleton),
    CONSTRAINT schema_version_singleton CHECK (singleton = 1),
    CONSTRAINT schema_version_v1 CHECK (version = 1),
    CONSTRAINT schema_version_digest_width CHECK (pg_catalog.octet_length(source_sha256) = 32)
);

CREATE TABLE fang_atuin_protected_auth.account_epoch (
    user_id pg_catalog.int8 NOT NULL,
    credential_epoch pg_catalog.int8 NOT NULL,
    CONSTRAINT account_epoch_pkey PRIMARY KEY (user_id),
    CONSTRAINT account_epoch_pair UNIQUE (user_id, credential_epoch),
    CONSTRAINT account_epoch_user_positive CHECK (user_id > 0),
    CONSTRAINT account_epoch_value_positive CHECK (credential_epoch > 0),
    CONSTRAINT account_epoch_stock_user FOREIGN KEY (user_id)
        REFERENCES public.users(id) ON UPDATE NO ACTION ON DELETE CASCADE
);

CREATE TABLE fang_atuin_protected_auth.session_digest (
    key_id pg_catalog.int4 NOT NULL,
    digest pg_catalog.bytea NOT NULL,
    user_id pg_catalog.int8 NOT NULL,
    credential_epoch pg_catalog.int8 NOT NULL,
    issued_ms pg_catalog.int8 NOT NULL,
    expires_ms pg_catalog.int8 NOT NULL,
    CONSTRAINT session_digest_pkey PRIMARY KEY (key_id, digest),
    CONSTRAINT session_digest_key_positive CHECK (key_id > 0),
    CONSTRAINT session_digest_width CHECK (pg_catalog.octet_length(digest) = 32),
    CONSTRAINT session_digest_issue_nonnegative CHECK (issued_ms >= 0),
    CONSTRAINT session_digest_expiry_after_issue CHECK (expires_ms > issued_ms),
    CONSTRAINT session_digest_current_epoch FOREIGN KEY (user_id, credential_epoch)
        REFERENCES fang_atuin_protected_auth.account_epoch(user_id, credential_epoch)
        ON UPDATE NO ACTION ON DELETE CASCADE
);

CREATE INDEX session_digest_account ON fang_atuin_protected_auth.session_digest
    USING btree (user_id, credential_epoch);
CREATE INDEX session_digest_expiry ON fang_atuin_protected_auth.session_digest
    USING btree (expires_ms, key_id, digest);
REVOKE ALL ON ALL TABLES IN SCHEMA fang_atuin_protected_auth FROM PUBLIC;
