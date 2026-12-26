-- Actual typed marker read. No retainedcount, bearer, PHC or stock rows.
-- Every role can read this nonsecret marker, but a historical result is
-- never an authorization. A bounded native owner must require exactly one
-- row, exact metadata/types and current configured identity under the same
-- real shared maintenance lock/transaction.
SELECT a.singleton AS app_singleton,a.version AS app_version,
       a.source_sha256,a.stock_ledger_sha256,
       m.singleton AS store_singleton,m.schema_version AS store_version,
       m.installation_id,m.tenant_id,m.max_total_retained,m.max_account_retained,
       m.max_lifetime_seconds,m.active_profile,m.active_key_id,m.config_generation
FROM fang_atuin_protected_auth_v2.schema_version a
JOIN fang_session_store_a3.store_meta m ON m.singleton=a.singleton
ORDER BY a.singleton,m.singleton LIMIT 2;
