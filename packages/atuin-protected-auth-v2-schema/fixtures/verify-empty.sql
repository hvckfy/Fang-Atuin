-- CI owner-only post-DDL, before admitting any synthetic rows. All fields
-- count data-free relations or exact marker shape; no raw output.
SELECT
 (SELECT pg_catalog.count(*) FROM fang_session_store_a3.store_meta)=1
   AND EXISTS(SELECT 1 FROM fang_session_store_a3.store_meta
      WHERE singleton=1 AND schema_version=3 AND installation_id=71 AND tenant_id=13
        AND total_retained=0 AND max_total_retained=32 AND max_account_retained=8
        AND max_lifetime_seconds=600 AND active_profile=2 AND active_key_id=7 AND config_generation=11)
   AS store_marker_ok,
 (SELECT pg_catalog.count(*) FROM fang_atuin_protected_auth_v2.schema_version)=1
   AND EXISTS(SELECT 1 FROM fang_atuin_protected_auth_v2.schema_version
      WHERE singleton=1 AND version=2 AND pg_catalog.octet_length(source_sha256)=32
        AND pg_catalog.octet_length(stock_ledger_sha256)=32) AS app_marker_shape_ok,
 NOT EXISTS(SELECT 1 FROM fang_session_store_a3.account_scope) AS accounts_empty,
 NOT EXISTS(SELECT 1 FROM fang_session_store_a3.session_digest) AS typed_sessions_empty,
 NOT EXISTS(SELECT 1 FROM fang_atuin_protected_auth_v2.user_binding) AS bindings_empty,
 NOT EXISTS(SELECT 1 FROM public.users) AND NOT EXISTS(SELECT 1 FROM public.sessions)
   AND NOT EXISTS(SELECT 1 FROM public.history) AND NOT EXISTS(SELECT 1 FROM public.store)
   AND NOT EXISTS(SELECT 1 FROM public.records) AS stock_data_empty;
