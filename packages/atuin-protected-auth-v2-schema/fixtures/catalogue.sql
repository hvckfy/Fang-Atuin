-- Read-only catalogue-only witness for the exact disposable profile.
-- Does NOT authorize a request. Independent stock SQLx/schema witness,
-- actual connection/marker, bounded secure lease and same-account action
-- transaction remain separate gates. No row contents, owner credentials,
-- token/digest or verifier values are returned by this query.
WITH
expected_role(role_name,is_owner) AS (VALUES
    ('fang_at_v2_credential',false),
    ('fang_at_v2_preview',false),
    ('fang_at_v2_issue',false),
    ('fang_at_v2_record_read',false),
    ('fang_at_v2_record_write',false),
    ('fang_at_v2_record_reset',false),
    ('fang_at_v2_password_change',false),
    ('fang_at_v2_self_revoke',false),
    ('fang_at_v2_owner',true)
),
role_rows AS (
 SELECT r.oid,r.rolname::pg_catalog.text AS role_name,e.is_owner
 FROM expected_role e JOIN pg_catalog.pg_roles r ON r.rolname=e.role_name
 WHERE r.rolcanlogin AND NOT r.rolinherit AND NOT r.rolsuper AND NOT r.rolcreaterole
   AND NOT r.rolcreatedb AND NOT r.rolreplication AND NOT r.rolbypassrls AND r.rolconfig IS NULL
),
owner_role AS (SELECT oid FROM role_rows WHERE is_owner),
services AS (SELECT oid,role_name FROM role_rows WHERE NOT is_owner),
db AS (SELECT oid,datdba,datacl FROM pg_catalog.pg_database
       WHERE datname='fang_atuin_v2_ci' AND datname=pg_catalog.current_database() AND datallowconn AND NOT datistemplate),
ns AS (SELECT oid,nspname::pg_catalog.text AS schema_name,nspowner,nspacl FROM pg_catalog.pg_namespace
       WHERE nspname IN ('fang_session_store_a3','fang_atuin_protected_auth_v2','public')),
local_ns AS (SELECT * FROM ns WHERE schema_name<>'public'),
rels AS (SELECT c.*,n.schema_name FROM pg_catalog.pg_class c JOIN ns n ON n.oid=c.relnamespace),
local_rels AS (SELECT * FROM rels WHERE schema_name<>'public'),
tables AS (SELECT * FROM local_rels WHERE relkind='r'),
all_tables AS (SELECT * FROM rels WHERE relkind='r'),
expected_relation(schema_name,relname,kind) AS (VALUES
    ('fang_session_store_a3','store_meta','r'),
    ('fang_session_store_a3','account_scope','r'),
    ('fang_session_store_a3','session_digest','r'),
    ('fang_atuin_protected_auth_v2','schema_version','r'),
    ('fang_atuin_protected_auth_v2','user_binding','r'),
    ('fang_session_store_a3','store_meta_pkey','i'),
    ('fang_session_store_a3','store_meta_tenant_key','i'),
    ('fang_session_store_a3','account_scope_pkey','i'),
    ('fang_session_store_a3','session_digest_pkey','i'),
    ('fang_atuin_protected_auth_v2','schema_version_pkey','i'),
    ('fang_atuin_protected_auth_v2','user_binding_pkey','i'),
    ('fang_atuin_protected_auth_v2','user_binding_stock_key','i'),
    ('fang_session_store_a3','session_digest_cleanup','i'),
    ('public','_sqlx_migrations','r'),
    ('public','history','r'),
    ('public','users','r'),
    ('public','sessions','r'),
    ('public','records','r'),
    ('public','store','r'),
    ('public','history_id_seq','S'),
    ('public','history_user_id_seq','S'),
    ('public','users_id_seq','S'),
    ('public','sessions_id_seq','S'),
    ('public','sessions_user_id_seq','S'),
    ('public','_sqlx_migrations_pkey','i'),
    ('public','history_pkey','i'),
    ('public','history_client_id_key','i'),
    ('public','history_deleted_index','i'),
    ('public','users_pkey','i'),
    ('public','users_username_key','i'),
    ('public','users_email_key','i'),
    ('public','users_password_key','i'),
    ('public','email_unique_idx','i'),
    ('public','username_unique_idx','i'),
    ('public','sessions_pkey','i'),
    ('public','sessions_token_key','i'),
    ('public','records_pkey','i'),
    ('public','store_pkey','i'),
    ('public','record_uniq','i')
),
expected_attr(schema_name,relname,attnum,attname,typeoid) AS (VALUES
    ('fang_session_store_a3','store_meta',1,'singleton',23),
    ('fang_session_store_a3','store_meta',2,'schema_version',23),
    ('fang_session_store_a3','store_meta',3,'installation_id',20),
    ('fang_session_store_a3','store_meta',4,'tenant_id',20),
    ('fang_session_store_a3','store_meta',5,'total_retained',20),
    ('fang_session_store_a3','store_meta',6,'max_total_retained',20),
    ('fang_session_store_a3','store_meta',7,'max_account_retained',20),
    ('fang_session_store_a3','store_meta',8,'max_lifetime_seconds',20),
    ('fang_session_store_a3','store_meta',9,'active_profile',23),
    ('fang_session_store_a3','store_meta',10,'active_key_id',20),
    ('fang_session_store_a3','store_meta',11,'config_generation',20),
    ('fang_session_store_a3','account_scope',1,'tenant_id',20),
    ('fang_session_store_a3','account_scope',2,'account_id',20),
    ('fang_session_store_a3','account_scope',3,'credential_epoch',20),
    ('fang_session_store_a3','account_scope',4,'verifier_revision',20),
    ('fang_session_store_a3','account_scope',5,'clock_floor_seconds',20),
    ('fang_session_store_a3','account_scope',6,'retained_count',20),
    ('fang_session_store_a3','session_digest',1,'session_profile',23),
    ('fang_session_store_a3','session_digest',2,'key_id',20),
    ('fang_session_store_a3','session_digest',3,'token_digest',17),
    ('fang_session_store_a3','session_digest',4,'tenant_id',20),
    ('fang_session_store_a3','session_digest',5,'account_id',20),
    ('fang_session_store_a3','session_digest',6,'issued_at_seconds',20),
    ('fang_session_store_a3','session_digest',7,'expires_at_seconds',20),
    ('fang_session_store_a3','session_digest',8,'issued_limit_seconds',20),
    ('fang_session_store_a3','session_digest',9,'credential_epoch',20),
    ('fang_session_store_a3','session_digest',10,'revoked',16),
    ('fang_atuin_protected_auth_v2','schema_version',1,'singleton',23),
    ('fang_atuin_protected_auth_v2','schema_version',2,'version',23),
    ('fang_atuin_protected_auth_v2','schema_version',3,'source_sha256',17),
    ('fang_atuin_protected_auth_v2','schema_version',4,'stock_ledger_sha256',17),
    ('fang_atuin_protected_auth_v2','user_binding',1,'tenant_id',20),
    ('fang_atuin_protected_auth_v2','user_binding',2,'account_id',20),
    ('fang_atuin_protected_auth_v2','user_binding',3,'stock_user_id',20)
),
matched_attr AS (
 SELECT t.oid,a.attnum FROM expected_attr e JOIN tables t ON t.schema_name=e.schema_name AND t.relname=e.relname
 JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=e.attnum
 WHERE a.attname=e.attname AND a.atttypid=e.typeoid AND a.atttypmod=-1 AND a.attnotnull
   AND a.attcollation=0 AND NOT a.attisdropped AND NOT a.atthasdef
   AND a.attgenerated='' AND a.attidentity='' AND a.attinhcount=0 AND a.attislocal
),
expected_index(schema_name,relname,index_name,primary_key,unique_key,columns,classes,types) AS (VALUES
    ('fang_session_store_a3','store_meta','store_meta_pkey',true,true,'1',ARRAY['int4_ops']::pg_catalog.text[],ARRAY[23]::pg_catalog.oid[]),
    ('fang_session_store_a3','store_meta','store_meta_tenant_key',false,true,'4',ARRAY['int8_ops']::pg_catalog.text[],ARRAY[20]::pg_catalog.oid[]),
    ('fang_session_store_a3','account_scope','account_scope_pkey',true,true,'1 2',ARRAY['int8_ops','int8_ops']::pg_catalog.text[],ARRAY[20,20]::pg_catalog.oid[]),
    ('fang_session_store_a3','session_digest','session_digest_pkey',true,true,'1 2 3',ARRAY['int4_ops','int8_ops','bytea_ops']::pg_catalog.text[],ARRAY[23,20,17]::pg_catalog.oid[]),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_pkey',true,true,'1',ARRAY['int4_ops']::pg_catalog.text[],ARRAY[23]::pg_catalog.oid[]),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_pkey',true,true,'1 2',ARRAY['int8_ops','int8_ops']::pg_catalog.text[],ARRAY[20,20]::pg_catalog.oid[]),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_stock_key',false,true,'3',ARRAY['int8_ops']::pg_catalog.text[],ARRAY[20]::pg_catalog.oid[]),
    ('fang_session_store_a3','session_digest','session_digest_cleanup',false,false,'4 5 7 1 2 3',ARRAY['int8_ops','int8_ops','int8_ops','int4_ops','int8_ops','bytea_ops']::pg_catalog.text[],ARRAY[20,20,20,23,20,17]::pg_catalog.oid[])
),
matched_index AS (
 SELECT e.schema_name,e.relname,e.index_name,i.indexrelid FROM expected_index e
 JOIN tables t ON t.schema_name=e.schema_name AND t.relname=e.relname
 JOIN pg_catalog.pg_index i ON i.indrelid=t.oid
 JOIN local_rels idx ON idx.oid=i.indexrelid AND idx.schema_name=e.schema_name AND idx.relname=e.index_name
 JOIN pg_catalog.pg_am am ON am.oid=idx.relam AND am.amname='btree'
 WHERE idx.relkind='i' AND i.indisvalid AND i.indisready AND i.indislive AND i.indimmediate
   AND i.indisprimary=e.primary_key AND i.indisunique=e.unique_key AND NOT i.indisexclusion
   AND NOT i.indnullsnotdistinct AND NOT i.indisclustered AND NOT i.indisreplident
   AND i.indnatts=pg_catalog.cardinality(e.classes) AND i.indnkeyatts=i.indnatts
   AND i.indkey::pg_catalog.text=e.columns AND i.indpred IS NULL AND i.indexprs IS NULL
   AND NOT EXISTS(SELECT 1 FROM pg_catalog.generate_series(0,i.indnatts-1) k
       WHERE i.indoption[k]<>0 OR i.indcollation[k]<>0 OR NOT EXISTS(
           SELECT 1 FROM pg_catalog.pg_opclass op JOIN pg_catalog.pg_namespace n ON n.oid=op.opcnamespace
           WHERE op.oid=i.indclass[k] AND n.nspname='pg_catalog' AND op.opcmethod=am.oid
             AND op.opcdefault AND op.opcname=e.classes[k+1] AND op.opcintype=e.types[k+1]))
),
expected_key(schema_name,relname,constraint_name,kind,keys) AS (VALUES
    ('fang_session_store_a3','store_meta','store_meta_pkey','p',ARRAY[1]::pg_catalog.int2[]),
    ('fang_session_store_a3','store_meta','store_meta_tenant_key','u',ARRAY[4]::pg_catalog.int2[]),
    ('fang_session_store_a3','account_scope','account_scope_pkey','p',ARRAY[1,2]::pg_catalog.int2[]),
    ('fang_session_store_a3','session_digest','session_digest_pkey','p',ARRAY[1,2,3]::pg_catalog.int2[]),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_pkey','p',ARRAY[1]::pg_catalog.int2[]),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_pkey','p',ARRAY[1,2]::pg_catalog.int2[]),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_stock_key','u',ARRAY[3]::pg_catalog.int2[])
),
matched_key AS (
 SELECT c.oid FROM expected_key e JOIN tables t ON t.schema_name=e.schema_name AND t.relname=e.relname
 JOIN pg_catalog.pg_constraint c ON c.conrelid=t.oid
 JOIN matched_index i ON i.indexrelid=c.conindid AND i.schema_name=e.schema_name
   AND i.relname=e.relname AND i.index_name=e.constraint_name
 WHERE c.conname=e.constraint_name AND c.contype::pg_catalog.text=e.kind AND c.conkey=e.keys
   AND c.convalidated AND NOT c.condeferrable AND NOT c.condeferred AND c.conislocal AND c.coninhcount=0
),
expected_check(schema_name,relname,constraint_name,keys,expression) AS (VALUES
    ('fang_session_store_a3','store_meta','store_meta_singleton',ARRAY[1]::pg_catalog.int2[],'(singleton = 1)'),
    ('fang_session_store_a3','store_meta','store_meta_version',ARRAY[2]::pg_catalog.int2[],'(schema_version = 3)'),
    ('fang_session_store_a3','store_meta','store_meta_installation',ARRAY[3]::pg_catalog.int2[],'(installation_id > 0)'),
    ('fang_session_store_a3','store_meta','store_meta_tenant',ARRAY[4]::pg_catalog.int2[],'(tenant_id > 0)'),
    ('fang_session_store_a3','store_meta','store_meta_retained',ARRAY[5]::pg_catalog.int2[],'(total_retained >= 0)'),
    ('fang_session_store_a3','store_meta','store_meta_total_limit_positive',ARRAY[6]::pg_catalog.int2[],'(max_total_retained > 0)'),
    ('fang_session_store_a3','store_meta','store_meta_account_limit_positive',ARRAY[7]::pg_catalog.int2[],'(max_account_retained > 0)'),
    ('fang_session_store_a3','store_meta','store_meta_limit_order',ARRAY[7,6]::pg_catalog.int2[],'(max_account_retained <= max_total_retained)'),
    ('fang_session_store_a3','store_meta','store_meta_charge_bounded',ARRAY[5,6]::pg_catalog.int2[],'(total_retained <= max_total_retained)'),
    ('fang_session_store_a3','store_meta','store_meta_lifetime_positive',ARRAY[8]::pg_catalog.int2[],'(max_lifetime_seconds > 0)'),
    ('fang_session_store_a3','store_meta','store_meta_cli_profile',ARRAY[9]::pg_catalog.int2[],'(active_profile = 2)'),
    ('fang_session_store_a3','store_meta','store_meta_key',ARRAY[10]::pg_catalog.int2[],'(active_key_id > 0)'),
    ('fang_session_store_a3','store_meta','store_meta_generation',ARRAY[11]::pg_catalog.int2[],'(config_generation > 0)'),
    ('fang_session_store_a3','account_scope','account_scope_tenant',ARRAY[1]::pg_catalog.int2[],'(tenant_id > 0)'),
    ('fang_session_store_a3','account_scope','account_scope_account',ARRAY[2]::pg_catalog.int2[],'(account_id > 0)'),
    ('fang_session_store_a3','account_scope','account_scope_epoch',ARRAY[3]::pg_catalog.int2[],'(credential_epoch > 0)'),
    ('fang_session_store_a3','account_scope','account_scope_revision',ARRAY[4]::pg_catalog.int2[],'(verifier_revision > 0)'),
    ('fang_session_store_a3','account_scope','account_scope_floor',ARRAY[5]::pg_catalog.int2[],'(clock_floor_seconds >= 0)'),
    ('fang_session_store_a3','account_scope','account_scope_retained',ARRAY[6]::pg_catalog.int2[],'(retained_count >= 0)'),
    ('fang_session_store_a3','session_digest','session_digest_cli_profile',ARRAY[1]::pg_catalog.int2[],'(session_profile = 2)'),
    ('fang_session_store_a3','session_digest','session_digest_key',ARRAY[2]::pg_catalog.int2[],'(key_id > 0)'),
    ('fang_session_store_a3','session_digest','session_digest_width',ARRAY[3]::pg_catalog.int2[],'(octet_length(token_digest) = 32)'),
    ('fang_session_store_a3','session_digest','session_digest_tenant',ARRAY[4]::pg_catalog.int2[],'(tenant_id > 0)'),
    ('fang_session_store_a3','session_digest','session_digest_account',ARRAY[5]::pg_catalog.int2[],'(account_id > 0)'),
    ('fang_session_store_a3','session_digest','session_digest_issued',ARRAY[6]::pg_catalog.int2[],'(issued_at_seconds >= 0)'),
    ('fang_session_store_a3','session_digest','session_digest_expiry',ARRAY[7,6]::pg_catalog.int2[],'(expires_at_seconds > issued_at_seconds)'),
    ('fang_session_store_a3','session_digest','session_digest_limit',ARRAY[8]::pg_catalog.int2[],'(issued_limit_seconds > 0)'),
    ('fang_session_store_a3','session_digest','session_digest_window',ARRAY[7,6,8]::pg_catalog.int2[],'(((expires_at_seconds)::numeric - (issued_at_seconds)::numeric) <= (issued_limit_seconds)::numeric)'),
    ('fang_session_store_a3','session_digest','session_digest_epoch',ARRAY[9]::pg_catalog.int2[],'(credential_epoch > 0)'),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_singleton',ARRAY[1]::pg_catalog.int2[],'(singleton = 1)'),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_v2',ARRAY[2]::pg_catalog.int2[],'(version = 2)'),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_source_width',ARRAY[3]::pg_catalog.int2[],'(octet_length(source_sha256) = 32)'),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_ledger_width',ARRAY[4]::pg_catalog.int2[],'(octet_length(stock_ledger_sha256) = 32)'),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_tenant',ARRAY[1]::pg_catalog.int2[],'(tenant_id > 0)'),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_account',ARRAY[2]::pg_catalog.int2[],'(account_id > 0)'),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_stock_positive',ARRAY[3]::pg_catalog.int2[],'(stock_user_id > 0)'),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_exact_id',ARRAY[2,3]::pg_catalog.int2[],'(account_id = stock_user_id)')
),
matched_check AS (
 SELECT c.oid FROM expected_check e JOIN tables t ON t.schema_name=e.schema_name AND t.relname=e.relname
 JOIN pg_catalog.pg_constraint c ON c.conrelid=t.oid
 WHERE c.conname=e.constraint_name AND c.contype='c' AND c.convalidated
   AND NOT c.condeferrable AND NOT c.condeferred AND c.conislocal AND c.coninhcount=0 AND NOT c.connoinherit
   AND pg_catalog.cardinality(c.conkey)=pg_catalog.cardinality(e.keys) AND c.conkey @> e.keys AND c.conkey <@ e.keys
   AND pg_catalog.pg_get_expr(c.conbin,c.conrelid)=e.expression
),
default_collation AS (SELECT c.oid FROM pg_catalog.pg_collation c JOIN pg_catalog.pg_namespace n ON n.oid=c.collnamespace
    WHERE n.nspname='pg_catalog' AND c.collname='default' AND c.collisdeterministic),
stock_index_expected(relname,index_name,primary_key,keys,classes,types,collatable) AS (VALUES
    ('users','users_pkey',true,'1',ARRAY['int8_ops'],ARRAY[20]::pg_catalog.oid[],ARRAY[false]),
    ('store','store_pkey',true,'1',ARRAY['uuid_ops'],ARRAY[2950]::pg_catalog.oid[],ARRAY[false]),
    ('store','record_uniq',false,'10 3 7 4',ARRAY['int8_ops','uuid_ops','text_ops','int8_ops'],
       ARRAY[20,2950,25,20]::pg_catalog.oid[],ARRAY[false,false,true,false])
),
stock_index_match AS (
 SELECT e.relname,e.index_name,i.indexrelid FROM stock_index_expected e
 JOIN all_tables t ON t.schema_name='public' AND t.relname=e.relname
 JOIN pg_catalog.pg_index i ON i.indrelid=t.oid
 JOIN rels idx ON idx.oid=i.indexrelid AND idx.schema_name='public' AND idx.relname=e.index_name
 JOIN pg_catalog.pg_am am ON am.oid=idx.relam AND am.amname='btree'
 WHERE i.indisvalid AND i.indisready AND i.indislive AND i.indimmediate AND i.indisunique
   AND i.indisprimary=e.primary_key AND NOT i.indisexclusion AND NOT i.indnullsnotdistinct
   AND NOT i.indisclustered AND NOT i.indisreplident AND i.indnatts=pg_catalog.cardinality(e.classes)
   AND i.indnkeyatts=i.indnatts AND i.indkey::pg_catalog.text=e.keys AND i.indpred IS NULL AND i.indexprs IS NULL
   AND NOT EXISTS(SELECT 1 FROM pg_catalog.generate_series(0,i.indnatts-1) k
      WHERE i.indoption[k]<>0 OR i.indcollation[k] IS DISTINCT FROM
        (CASE WHEN e.collatable[k+1] THEN (SELECT oid FROM default_collation) ELSE 0::pg_catalog.oid END)
       OR NOT EXISTS(SELECT 1 FROM pg_catalog.pg_opclass op JOIN pg_catalog.pg_namespace n ON n.oid=op.opcnamespace
         WHERE op.oid=i.indclass[k] AND n.nspname='pg_catalog' AND op.opcmethod=am.oid
           AND op.opcdefault AND op.opcname=e.classes[k+1] AND op.opcintype=e.types[k+1]))
),
stock_users_key AS (
 SELECT c.conindid FROM pg_catalog.pg_constraint c JOIN all_tables t ON c.conrelid=t.oid
 JOIN stock_index_match i ON i.indexrelid=c.conindid AND i.relname='users' AND i.index_name='users_pkey'
 WHERE t.schema_name='public' AND t.relname='users' AND c.conname='users_pkey' AND c.contype='p'
   AND c.conkey=ARRAY[1]::pg_catalog.int2[] AND c.convalidated AND NOT c.condeferrable AND NOT c.condeferred
),
expected_fk(schema_name,relname,constraint_name,keys,ref_schema,ref_table,ref_keys,ref_index,equality_type) AS (VALUES
    ('fang_session_store_a3','account_scope','account_scope_store_tenant',ARRAY[1]::pg_catalog.int2[],'fang_session_store_a3','store_meta',ARRAY[4]::pg_catalog.int2[],'store_meta_tenant_key',20),
    ('fang_session_store_a3','session_digest','session_digest_scope',ARRAY[4,5]::pg_catalog.int2[],'fang_session_store_a3','account_scope',ARRAY[1,2]::pg_catalog.int2[],'account_scope_pkey',20),
    ('fang_atuin_protected_auth_v2','schema_version','schema_version_store',ARRAY[1]::pg_catalog.int2[],'fang_session_store_a3','store_meta',ARRAY[1]::pg_catalog.int2[],'store_meta_pkey',23),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_scope',ARRAY[1,2]::pg_catalog.int2[],'fang_session_store_a3','account_scope',ARRAY[1,2]::pg_catalog.int2[],'account_scope_pkey',20),
    ('fang_atuin_protected_auth_v2','user_binding','user_binding_stock',ARRAY[3]::pg_catalog.int2[],'public','users',ARRAY[1]::pg_catalog.int2[],'users_pkey',20)
),
matched_fk AS (
 SELECT c.oid,c.conrelid,c.confrelid,c.conindid FROM expected_fk e JOIN tables t
   ON t.schema_name=e.schema_name AND t.relname=e.relname
 JOIN all_tables ref ON ref.schema_name=e.ref_schema AND ref.relname=e.ref_table
 JOIN pg_catalog.pg_constraint c ON c.conrelid=t.oid AND c.confrelid=ref.oid
 WHERE c.conname=e.constraint_name AND c.contype='f' AND c.convalidated
   AND NOT c.condeferrable AND NOT c.condeferred AND c.conislocal AND c.coninhcount=0 AND c.conparentid=0
   AND c.conkey=e.keys AND c.confkey=e.ref_keys AND c.confupdtype='r' AND c.confdeltype='r'
   AND c.confmatchtype='s' AND c.confdelsetcols IS NULL
   AND c.conindid=(CASE WHEN e.ref_schema='public' THEN (SELECT conindid FROM stock_users_key)
       ELSE (SELECT indexrelid FROM matched_index WHERE schema_name=e.ref_schema AND relname=e.ref_table AND index_name=e.ref_index) END)
   AND c.conpfeqop=pg_catalog.array_fill((SELECT o.oid FROM pg_catalog.pg_operator o
       JOIN pg_catalog.pg_namespace n ON n.oid=o.oprnamespace WHERE n.nspname='pg_catalog'
         AND o.oprname='=' AND o.oprleft=e.equality_type AND o.oprright=e.equality_type),
       ARRAY[pg_catalog.cardinality(e.keys)])
   AND c.conppeqop=c.conpfeqop AND c.conffeqop=c.conpfeqop
),
expected_trigger(function_name,trigger_type,referencing_side,name_prefix) AS (VALUES
 ('RI_FKey_check_ins',5,true,'RI_ConstraintTrigger_c_'),('RI_FKey_check_upd',17,true,'RI_ConstraintTrigger_c_'),
 ('RI_FKey_restrict_del',9,false,'RI_ConstraintTrigger_a_'),('RI_FKey_restrict_upd',17,false,'RI_ConstraintTrigger_a_')
),
matched_trigger AS (
 SELECT tr.oid AS trigger_oid,f.oid AS constraint_oid,e.function_name,e.trigger_type,e.referencing_side
 FROM matched_fk f CROSS JOIN expected_trigger e
 JOIN pg_catalog.pg_trigger tr ON tr.tgconstraint=f.oid
 JOIN pg_catalog.pg_proc p ON p.oid=tr.tgfoid JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='pg_catalog' AND p.proname=e.function_name AND tr.tgtype=e.trigger_type
   AND tr.tgisinternal AND tr.tgenabled='O' AND NOT tr.tgdeferrable AND NOT tr.tginitdeferred
   AND tr.tgnargs=0 AND pg_catalog.octet_length(tr.tgargs)=0
   AND tr.tgparentid=0 AND tr.tgqual IS NULL AND tr.tgattr::pg_catalog.text=''
   AND tr.tgoldtable IS NULL AND tr.tgnewtable IS NULL
   AND tr.tgconstrindid=f.conindid
   AND tr.tgname::pg_catalog.text=e.name_prefix||tr.oid::pg_catalog.text
   AND tr.tgrelid=CASE WHEN e.referencing_side THEN f.conrelid ELSE f.confrelid END
   AND tr.tgconstrrelid=CASE WHEN e.referencing_side THEN f.confrelid ELSE f.conrelid END
),
db_acl AS (SELECT a.* FROM db d,LATERAL pg_catalog.aclexplode(COALESCE(d.datacl,pg_catalog.acldefault('d',d.datdba))) a),
ns_acl AS (SELECT a.*,n.schema_name,n.nspowner FROM ns n,LATERAL pg_catalog.aclexplode(COALESCE(n.nspacl,pg_catalog.acldefault('n',n.nspowner))) a),
table_acl AS (
 SELECT a.*,r.schema_name,r.relname,r.relkind,r.relowner FROM rels r,
 LATERAL pg_catalog.aclexplode(COALESCE(r.relacl,pg_catalog.acldefault(
   CASE WHEN r.relkind='S' THEN 's'::"char" ELSE 'r'::"char" END,r.relowner))) a
 WHERE r.relkind IN ('r','S')
),
column_acl AS (
 SELECT a.*,t.schema_name,t.relname,c.attname FROM all_tables t
 JOIN pg_catalog.pg_attribute c ON c.attrelid=t.oid,LATERAL pg_catalog.aclexplode(c.attacl) a
),
expected_column_grant(role_name,schema_name,relname,columns,privilege_type) AS (VALUES
    ('fang_at_v2_credential','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_credential','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_credential','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_credential','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_credential','public','users',ARRAY['id','username','password']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_issue','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_issue','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_issue','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds','retained_count']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_issue','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds','retained_count']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_issue','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'INSERT'),
    ('fang_at_v2_issue','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_issue','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation','total_retained']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_issue','fang_session_store_a3','store_meta',ARRAY['total_retained']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_issue','public','users',ARRAY['id','username','password']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds','retained_count']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds','credential_epoch','verifier_revision']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_password_change','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','fang_session_store_a3','session_digest',ARRAY['revoked']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_password_change','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','public','users',ARRAY['id','username','password']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_password_change','public','users',ARRAY['password']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_preview','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_preview','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_preview','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_preview','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_preview','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_preview','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_preview','public','users',ARRAY['id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_record_read','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','public','store',ARRAY['user_id','client_id','host','idx','timestamp','version','tag','data','cek']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_read','public','users',ARRAY['id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_record_reset','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','public','store',ARRAY['user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_reset','public','users',ARRAY['id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_record_write','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','public','store',ARRAY['id','client_id','host','idx','timestamp','version','tag','data','cek','user_id']::pg_catalog.text[],'INSERT'),
    ('fang_at_v2_record_write','public','store',ARRAY['id','user_id','host','tag','idx']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_record_write','public','users',ARRAY['id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_self_revoke','fang_atuin_protected_auth_v2','schema_version',ARRAY['singleton','version','source_sha256','stock_ledger_sha256']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_self_revoke','fang_atuin_protected_auth_v2','user_binding',ARRAY['tenant_id','account_id','stock_user_id']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_self_revoke','fang_session_store_a3','account_scope',ARRAY['tenant_id','account_id','credential_epoch','verifier_revision','clock_floor_seconds']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_self_revoke','fang_session_store_a3','account_scope',ARRAY['clock_floor_seconds']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_self_revoke','fang_session_store_a3','session_digest',ARRAY['session_profile','key_id','token_digest','tenant_id','account_id','issued_at_seconds','expires_at_seconds','issued_limit_seconds','credential_epoch','revoked']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_self_revoke','fang_session_store_a3','session_digest',ARRAY['revoked']::pg_catalog.text[],'UPDATE'),
    ('fang_at_v2_self_revoke','fang_session_store_a3','store_meta',ARRAY['singleton','schema_version','installation_id','tenant_id','max_total_retained','max_account_retained','max_lifetime_seconds','active_profile','active_key_id','config_generation']::pg_catalog.text[],'SELECT'),
    ('fang_at_v2_self_revoke','public','users',ARRAY['id']::pg_catalog.text[],'SELECT')
),
expected_column_acl AS (
 SELECT s.oid AS grantee,e.schema_name,e.relname,c.attname,e.privilege_type
 FROM expected_column_grant e JOIN services s ON s.role_name=e.role_name
 CROSS JOIN LATERAL pg_catalog.unnest(e.columns) AS c(attname)
),
roles_ok AS (SELECT
 (SELECT pg_catalog.count(*) FROM role_rows)=9 AND (SELECT pg_catalog.count(DISTINCT oid) FROM role_rows)=9
 AND (SELECT pg_catalog.count(*) FROM owner_role)=1 AND (SELECT pg_catalog.count(*) FROM services)=8
 AND (SELECT pg_catalog.count(*) FROM db)=1 AND (SELECT datdba FROM db)=(SELECT oid FROM owner_role)
 AND (SELECT pg_catalog.count(*) FROM ns)=3
 AND NOT EXISTS(SELECT 1 FROM local_ns WHERE nspowner<>(SELECT oid FROM owner_role))
 AND (SELECT nspowner FROM ns WHERE schema_name='public')=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='pg_database_owner')
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member IN(SELECT oid FROM role_rows)
       OR m.roleid IN(SELECT oid FROM role_rows) OR m.grantor IN(SELECT oid FROM role_rows))
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_db_role_setting d WHERE d.setdatabase=(SELECT oid FROM db)
       OR d.setrole IN(SELECT oid FROM role_rows))
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_default_acl d WHERE d.defaclnamespace IN(SELECT oid FROM ns)
       OR d.defaclrole IN(SELECT oid FROM role_rows))
 AND current_user=session_user AND current_user::pg_catalog.text IN(SELECT role_name FROM role_rows)
 AND pg_catalog.current_setting('server_version_num')='170006'
 AND pg_catalog.current_setting('client_encoding')='UTF8' AND pg_catalog.current_setting('server_encoding')='UTF8'
 AND pg_catalog.current_setting('transaction_isolation')='read committed'
 AND pg_catalog.current_setting('search_path')='pg_catalog' AND pg_catalog.current_setting('row_security')='off'
 AND NOT pg_catalog.pg_is_in_recovery() AND pg_catalog.pg_my_temp_schema()=0
 AND EXISTS(SELECT 1 FROM pg_catalog.pg_stat_ssl WHERE pid=pg_catalog.pg_backend_pid()
      AND ssl AND version IN ('TLSv1.2','TLSv1.3'))
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_locks WHERE pid=pg_catalog.pg_backend_pid() AND locktype='advisory')=1
 AND EXISTS(SELECT 1 FROM pg_catalog.pg_locks WHERE pid=pg_catalog.pg_backend_pid() AND locktype='advisory'
      AND database=(SELECT oid FROM db) AND classid=1178684999::pg_catalog.oid AND objid=1397965105::pg_catalog.oid
      AND objsubid=1 AND granted
      AND mode=CASE WHEN current_user='fang_at_v2_owner' THEN 'ExclusiveLock' ELSE 'ShareLock' END)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname IN
    ('fang_session_store_a1','fang_session_store_a2','fang_atuin_protected_auth')) AS ok),
acl_ok AS (SELECT
 (SELECT pg_catalog.count(*) FROM db_acl WHERE grantee<>(SELECT oid FROM owner_role))=8
 AND NOT EXISTS(SELECT 1 FROM services s WHERE (SELECT pg_catalog.count(*) FROM db_acl a WHERE
     a.grantee=s.oid AND a.grantor=(SELECT oid FROM owner_role) AND a.privilege_type='CONNECT' AND NOT a.is_grantable)<>1)
 AND NOT EXISTS(SELECT 1 FROM db_acl a WHERE a.grantor<>(SELECT oid FROM owner_role) OR
      (a.grantee<>(SELECT oid FROM owner_role) AND NOT(a.grantee IN(SELECT oid FROM services)
           AND a.privilege_type='CONNECT' AND NOT a.is_grantable)))
 AND NOT EXISTS(SELECT 1 FROM db d,LATERAL pg_catalog.aclexplode(pg_catalog.acldefault('d',d.datdba)) e
      WHERE e.grantee=d.datdba AND (SELECT pg_catalog.count(*) FROM db_acl a WHERE
           a.grantee=e.grantee AND a.grantor=e.grantor AND a.privilege_type=e.privilege_type
            AND a.is_grantable=e.is_grantable)<>1)
 AND NOT EXISTS(SELECT 1 FROM db_acl a CROSS JOIN db d WHERE a.grantee=d.datdba AND NOT EXISTS(
      SELECT 1 FROM pg_catalog.aclexplode(pg_catalog.acldefault('d',d.datdba)) e
      WHERE a.grantee=e.grantee AND a.grantor=e.grantor AND a.privilege_type=e.privilege_type AND a.is_grantable=e.is_grantable))
 AND (SELECT pg_catalog.count(*) FROM ns_acl WHERE grantee<>nspowner)=24
 AND NOT EXISTS(SELECT 1 FROM services s CROSS JOIN ns n WHERE (SELECT pg_catalog.count(*) FROM ns_acl a
     WHERE a.schema_name=n.schema_name AND a.grantee=s.oid AND a.grantor=n.nspowner
       AND a.privilege_type='USAGE' AND NOT a.is_grantable)<>1)
 AND NOT EXISTS(SELECT 1 FROM ns_acl a WHERE a.grantor<>a.nspowner OR
       (a.grantee<>a.nspowner AND NOT(a.grantee IN(SELECT oid FROM services)
         AND a.privilege_type='USAGE' AND NOT a.is_grantable)))
 AND NOT EXISTS(SELECT 1 FROM ns n,LATERAL pg_catalog.aclexplode(pg_catalog.acldefault('n',n.nspowner)) e
      WHERE e.grantee=n.nspowner AND (SELECT pg_catalog.count(*) FROM ns_acl a WHERE a.schema_name=n.schema_name
        AND a.grantee=e.grantee AND a.grantor=e.grantor AND a.privilege_type=e.privilege_type
        AND a.is_grantable=e.is_grantable)<>1)
 AND NOT EXISTS(SELECT 1 FROM ns_acl a WHERE a.grantee=a.nspowner AND NOT EXISTS(
      SELECT 1 FROM pg_catalog.aclexplode(pg_catalog.acldefault('n',a.nspowner)) e
      WHERE a.grantee=e.grantee AND a.grantor=e.grantor AND a.privilege_type=e.privilege_type AND a.is_grantable=e.is_grantable))
 AND (SELECT pg_catalog.count(*) FROM table_acl WHERE grantee<>relowner)=1
 AND NOT EXISTS(SELECT 1 FROM table_acl a WHERE a.grantor<>a.relowner OR
       (a.grantee<>a.relowner AND NOT(a.schema_name='public' AND a.relname='store' AND a.relkind='r'
          AND a.grantee=(SELECT oid FROM services WHERE role_name='fang_at_v2_record_reset')
          AND a.privilege_type='DELETE' AND NOT a.is_grantable)))
 AND (SELECT pg_catalog.count(*) FROM table_acl a WHERE a.schema_name='public' AND a.relname='store'
       AND a.grantee=(SELECT oid FROM services WHERE role_name='fang_at_v2_record_reset')
       AND a.grantor=(SELECT oid FROM owner_role) AND a.privilege_type='DELETE' AND NOT a.is_grantable)=1
 AND NOT EXISTS(SELECT 1 FROM rels r,LATERAL pg_catalog.aclexplode(pg_catalog.acldefault(
       CASE WHEN r.relkind='S' THEN 's'::"char" ELSE 'r'::"char" END,r.relowner)) e
     WHERE r.relkind IN('r','S') AND e.grantee=r.relowner AND (SELECT pg_catalog.count(*) FROM table_acl a
       WHERE a.schema_name=r.schema_name AND a.relname=r.relname AND a.grantee=e.grantee
         AND a.grantor=e.grantor AND a.privilege_type=e.privilege_type AND a.is_grantable=e.is_grantable)<>1)
 AND NOT EXISTS(SELECT 1 FROM table_acl a WHERE a.grantee=a.relowner AND NOT EXISTS(
       SELECT 1 FROM pg_catalog.aclexplode(pg_catalog.acldefault(
         CASE WHEN a.relkind='S' THEN 's'::"char" ELSE 'r'::"char" END,a.relowner)) e
       WHERE a.grantee=e.grantee AND a.grantor=e.grantor AND a.privilege_type=e.privilege_type AND a.is_grantable=e.is_grantable))
 AND (SELECT pg_catalog.count(*) FROM expected_column_acl)=312 AND (SELECT pg_catalog.count(*) FROM column_acl)=312
 AND NOT EXISTS(SELECT 1 FROM expected_column_acl e WHERE (SELECT pg_catalog.count(*) FROM column_acl a
      WHERE a.grantee=e.grantee AND a.schema_name=e.schema_name AND a.relname=e.relname
        AND a.attname=e.attname AND a.privilege_type=e.privilege_type
        AND a.grantor=(SELECT oid FROM owner_role) AND NOT a.is_grantable)<>1)
 AND NOT EXISTS(SELECT 1 FROM column_acl a WHERE NOT EXISTS(SELECT 1 FROM expected_column_acl e
      WHERE a.grantee=e.grantee AND a.schema_name=e.schema_name AND a.relname=e.relname
        AND a.attname=e.attname AND a.privilege_type=e.privilege_type
        AND a.grantor=(SELECT oid FROM owner_role) AND NOT a.is_grantable))
 AND NOT EXISTS(SELECT 1 FROM services s WHERE pg_catalog.has_database_privilege(s.oid,(SELECT oid FROM db),'CREATE')
       OR pg_catalog.has_database_privilege(s.oid,(SELECT oid FROM db),'TEMP'))
 AND NOT EXISTS(SELECT 1 FROM services s CROSS JOIN pg_catalog.pg_namespace n
       WHERE pg_catalog.has_schema_privilege(s.oid,n.oid,'CREATE')
          OR (n.oid NOT IN(SELECT oid FROM ns) AND n.nspname NOT IN('pg_catalog','information_schema','pg_toast')
              AND pg_catalog.has_schema_privilege(s.oid,n.oid,'USAGE'))) AS ok),
relations_ok AS (SELECT
 (SELECT pg_catalog.count(*) FROM local_rels)=13 AND (SELECT pg_catalog.count(*) FROM rels)=39
 AND (SELECT pg_catalog.count(*) FROM expected_relation e JOIN rels r
        ON r.schema_name=e.schema_name AND r.relname=e.relname AND r.relkind::pg_catalog.text=e.kind)=39
 AND NOT EXISTS(SELECT 1 FROM rels r WHERE r.relpersistence<>'p' OR r.relowner<>(SELECT oid FROM owner_role)
        OR r.relispartition OR r.reloptions IS NOT NULL) AS ok),
plain_ok AS (SELECT NOT EXISTS(SELECT 1 FROM all_tables t WHERE t.relrowsecurity OR t.relforcerowsecurity
      OR NOT EXISTS(SELECT 1 FROM pg_catalog.pg_am a WHERE a.oid=t.relam AND a.amname='heap')
      OR EXISTS(SELECT 1 FROM pg_catalog.pg_inherits h WHERE h.inhparent=t.oid OR h.inhrelid=t.oid)
      OR EXISTS(SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=t.oid)
      OR EXISTS(SELECT 1 FROM pg_catalog.pg_rewrite r WHERE r.ev_class=t.oid))
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_attrdef a JOIN tables t ON t.oid=a.adrelid) AS ok),
columns_ok AS (SELECT (SELECT pg_catalog.count(*) FROM matched_attr)=34
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_attribute a JOIN tables t ON t.oid=a.attrelid WHERE a.attnum>0)=34 AS ok),
indexes_ok AS (SELECT (SELECT pg_catalog.count(*) FROM matched_index)=8
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_index i JOIN tables t ON t.oid=i.indrelid)=8 AS ok),
constraints_ok AS (SELECT (SELECT pg_catalog.count(*) FROM matched_key)=7
 AND (SELECT pg_catalog.count(*) FROM matched_check)=37 AND (SELECT pg_catalog.count(*) FROM matched_fk)=5
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_constraint c JOIN tables t ON t.oid=c.conrelid)=49
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_constraint c WHERE c.contype='f'
      AND (c.conrelid IN(SELECT oid FROM all_tables) OR c.confrelid IN(SELECT oid FROM all_tables)))=5 AS ok),
triggers_ok AS (SELECT (SELECT pg_catalog.count(*) FROM matched_fk)=5
 AND (SELECT pg_catalog.count(*) FROM expected_trigger)=4
 AND (SELECT pg_catalog.count(*) FROM matched_trigger)=20
 AND (SELECT pg_catalog.count(DISTINCT trigger_oid) FROM matched_trigger)=20
 -- A global row count alone could hide a duplicate RI role and a missing
 -- different role. Each exact FK x function/type/side must occur once.
 AND NOT EXISTS(SELECT 1 FROM matched_fk f CROSS JOIN expected_trigger e
     WHERE (SELECT pg_catalog.count(*) FROM matched_trigger m
         WHERE m.constraint_oid=f.oid AND m.function_name=e.function_name
           AND m.trigger_type=e.trigger_type AND m.referencing_side=e.referencing_side)<>1)
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_trigger tr WHERE tr.tgrelid IN(SELECT oid FROM all_tables))=20 AS ok),
namespace_ok AS (SELECT
 NOT EXISTS(SELECT 1 FROM pg_catalog.pg_proc p JOIN ns n ON p.pronamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_operator p JOIN ns n ON p.oprnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_collation p JOIN ns n ON p.collnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_conversion p JOIN ns n ON p.connamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_extension p JOIN ns n ON p.extnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_opclass p JOIN ns n ON p.opcnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_opfamily p JOIN ns n ON p.opfnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_ts_config p JOIN ns n ON p.cfgnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_ts_dict p JOIN ns n ON p.dictnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_ts_parser p JOIN ns n ON p.prsnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_ts_template p JOIN ns n ON p.tmplnamespace=n.oid)
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_statistic_ext p JOIN ns n ON p.stxnamespace=n.oid)
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_type p JOIN local_ns n ON p.typnamespace=n.oid)=10
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_type p JOIN local_ns n ON p.typnamespace=n.oid WHERE NOT(
   (p.typtype='c' AND p.typrelid IN(SELECT oid FROM tables)) OR
   (p.typcategory='A' AND p.typrelid=0 AND p.typelem IN(SELECT c.oid FROM pg_catalog.pg_type c
        WHERE c.typtype='c' AND c.typrelid IN(SELECT oid FROM tables)))))
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_type p JOIN ns n ON p.typnamespace=n.oid WHERE n.schema_name='public')=14
 AND EXISTS(SELECT 1 FROM pg_catalog.pg_type p JOIN ns n ON p.typnamespace=n.oid
     WHERE n.schema_name='public' AND p.typname='event_type' AND p.typtype='e'
       AND (SELECT pg_catalog.array_agg(e.enumlabel::pg_catalog.text ORDER BY e.enumsortorder)
            FROM pg_catalog.pg_enum e WHERE e.enumtypid=p.oid)=ARRAY['create','delete'])
 AND NOT EXISTS(SELECT 1 FROM pg_catalog.pg_type p JOIN ns n ON p.typnamespace=n.oid
   WHERE n.schema_name='public' AND NOT(
     (p.typtype='c' AND p.typrelid IN(SELECT oid FROM all_tables WHERE schema_name='public'))
     OR (p.typtype='e' AND p.typname='event_type')
     OR (p.typcategory='A' AND p.typrelid=0 AND p.typelem IN(SELECT c.oid FROM pg_catalog.pg_type c
       WHERE c.typnamespace=n.oid AND ((c.typtype='c' AND c.typrelid IN(SELECT oid FROM all_tables WHERE schema_name='public'))
            OR (c.typtype='e' AND c.typname='event_type')))))) AS ok),
stock_route_face_ok AS (SELECT
 (SELECT pg_catalog.count(*) FROM stock_index_match)=3 AND (SELECT pg_catalog.count(*) FROM stock_users_key)=1
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_index i JOIN all_tables t ON t.oid=i.indrelid
        WHERE t.schema_name='public' AND t.relname='store')=2
 AND (SELECT pg_catalog.count(*) FROM pg_catalog.pg_attribute a JOIN all_tables t ON t.oid=a.attrelid
        WHERE t.schema_name='public' AND t.relname='users' AND a.attnum=1 AND a.attname='id'
          AND a.atttypid=20 AND a.attnotnull AND NOT a.attisdropped)=1 AS ok)
SELECT COALESCE((SELECT ok FROM roles_ok),false) AS role_context_ok,
       COALESCE((SELECT ok FROM relations_ok),false) AS relations_ok,
       COALESCE((SELECT ok FROM plain_ok),false) AS plain_storage_ok,
       COALESCE((SELECT ok FROM columns_ok),false) AS columns_ok,
       COALESCE((SELECT ok FROM indexes_ok),false) AS indexes_ok,
       COALESCE((SELECT ok FROM constraints_ok),false) AS constraints_ok,
       COALESCE((SELECT ok FROM triggers_ok),false) AS triggers_ok,
       COALESCE((SELECT ok FROM acl_ok),false) AS acl_ok,
       COALESCE((SELECT ok FROM namespace_ok),false) AS namespace_ok,
       COALESCE((SELECT ok FROM stock_route_face_ok),false) AS stock_route_anchor_ok;
