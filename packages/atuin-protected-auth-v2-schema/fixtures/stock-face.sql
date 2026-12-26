-- Owner-side normalized structural witness, same PG17.6 and actual
-- maintenance transaction. Compare the independent pinned stock oracle,
-- the pre-DDL stock face, and restored/post-install stock face. Do NOT
-- derive a new accepted stock schema from this fixture's own output.
-- This query reads only catalogues, not user/record/verifier/session rows.
-- Stock ACL is checked separately by the exact v2 catalogue. All stock
-- triggers are returned, including the two new FK parent triggers.
WITH public_rel AS (
 SELECT c.*,a.amname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
 LEFT JOIN pg_catalog.pg_am a ON a.oid=c.relam WHERE n.nspname='public'
),
public_tables AS (SELECT * FROM public_rel WHERE relkind='r'),
facts AS (
 SELECT 'relation'::pg_catalog.text AS kind,c.relname::pg_catalog.text AS object,
    pg_catalog.jsonb_build_object('kind',c.relkind,'persistence',c.relpersistence,'am',c.amname,
      'partition',c.relispartition,'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,
      'options',c.reloptions,'attributes',c.relnatts,'checks',c.relchecks) AS value
 FROM public_rel c
 UNION ALL
 SELECT 'column',t.relname::pg_catalog.text||':'||a.attnum::pg_catalog.text,
    pg_catalog.jsonb_build_object('name',a.attname,'type_oid',a.atttypid,'typmod',a.atttypmod,
      'not_null',a.attnotnull,'dropped',a.attisdropped,'has_default',a.atthasdef,
      'generated',a.attgenerated,'identity',a.attidentity,'local',a.attislocal,'inherited',a.attinhcount,
      'collation',COALESCE(n.nspname::pg_catalog.text||'.'||c.collname::pg_catalog.text,''),
      'default',pg_catalog.pg_get_expr(d.adbin,d.adrelid))
 FROM public_tables t JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum>0
 LEFT JOIN pg_catalog.pg_attrdef d ON d.adrelid=t.oid AND d.adnum=a.attnum
 LEFT JOIN pg_catalog.pg_collation c ON c.oid=a.attcollation
 LEFT JOIN pg_catalog.pg_namespace n ON n.oid=c.collnamespace
 UNION ALL
 SELECT 'constraint',t.relname::pg_catalog.text||':'||c.conname::pg_catalog.text,
    pg_catalog.jsonb_build_object('kind',c.contype,'definition',pg_catalog.pg_get_constraintdef(c.oid,false),
      'validated',c.convalidated,'deferrable',c.condeferrable,'initially_deferred',c.condeferred,
      'local',c.conislocal,'inherited',c.coninhcount,'no_inherit',c.connoinherit)
 FROM public_tables t JOIN pg_catalog.pg_constraint c ON c.conrelid=t.oid
 UNION ALL
 SELECT 'index',t.relname::pg_catalog.text||':'||idx.relname::pg_catalog.text,
    pg_catalog.jsonb_build_object('definition',pg_catalog.pg_get_indexdef(i.indexrelid,0,false),
      'valid',i.indisvalid,'ready',i.indisready,'live',i.indislive,'immediate',i.indimmediate,
      'primary',i.indisprimary,'unique',i.indisunique,'nulls_not_distinct',i.indnullsnotdistinct,
      'exclusion',i.indisexclusion,'clustered',i.indisclustered,'replica_identity',i.indisreplident,
      'natts',i.indnatts,'nkeyatts',i.indnkeyatts,'key',i.indkey::pg_catalog.text,
      'opclass',i.indclass::pg_catalog.text,'collations',i.indcollation::pg_catalog.text,
      'options',i.indoption::pg_catalog.text)
 FROM public_tables t JOIN pg_catalog.pg_index i ON i.indrelid=t.oid
 JOIN public_rel idx ON idx.oid=i.indexrelid
 UNION ALL
 SELECT 'sequence',r.relname::pg_catalog.text,pg_catalog.jsonb_build_object('type_oid',s.seqtypid,
      'start',s.seqstart,'step',s.seqincrement,'min',s.seqmin,'max',s.seqmax,'cache',s.seqcache,'cycle',s.seqcycle)
 FROM public_rel r JOIN pg_catalog.pg_sequence s ON s.seqrelid=r.oid
 UNION ALL
 SELECT 'sequence-owner',r.relname::pg_catalog.text,
    pg_catalog.jsonb_build_object('table',t.relname,'column',d.refobjsubid,'dependency',d.deptype)
 FROM public_rel r JOIN pg_catalog.pg_depend d ON d.classid='pg_catalog.pg_class'::pg_catalog.regclass
      AND d.objid=r.oid AND d.objsubid=0 AND d.refclassid='pg_catalog.pg_class'::pg_catalog.regclass
      AND d.refobjsubid>0 AND d.deptype IN('a','i')
 JOIN public_tables t ON t.oid=d.refobjid WHERE r.relkind='S'
 UNION ALL
 SELECT 'trigger',t.relname::pg_catalog.text||':'||tr.tgname::pg_catalog.text,
    pg_catalog.jsonb_build_object('function_schema',n.nspname,'function',p.proname,'type',tr.tgtype,
      'internal',tr.tgisinternal,'enabled',tr.tgenabled,'deferrable',tr.tgdeferrable,
      'deferred',tr.tginitdeferred,'nargs',tr.tgnargs,'columns',tr.tgattr::pg_catalog.text,
      'has_qualifier',tr.tgqual IS NOT NULL,'constraint',c.conname,
      'constraint_relation',COALESCE(cn.nspname::pg_catalog.text||'.'||cr.relname::pg_catalog.text,''))
 FROM public_tables t JOIN pg_catalog.pg_trigger tr ON tr.tgrelid=t.oid
 JOIN pg_catalog.pg_proc p ON p.oid=tr.tgfoid JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
 LEFT JOIN pg_catalog.pg_constraint c ON c.oid=tr.tgconstraint
 LEFT JOIN pg_catalog.pg_class cr ON cr.oid=tr.tgconstrrelid
 LEFT JOIN pg_catalog.pg_namespace cn ON cn.oid=cr.relnamespace
 UNION ALL
 SELECT 'type',t.typname::pg_catalog.text,
    pg_catalog.jsonb_build_object('kind',t.typtype,'category',t.typcategory,'rel',r.relname,
      'element',e.typname,'array',a.typname,
      'enum_labels',(SELECT pg_catalog.jsonb_agg(x.enumlabel::pg_catalog.text ORDER BY x.enumsortorder)
         FROM pg_catalog.pg_enum x WHERE x.enumtypid=t.oid))
 FROM pg_catalog.pg_type t JOIN pg_catalog.pg_namespace n ON n.oid=t.typnamespace
 LEFT JOIN public_rel r ON r.oid=t.typrelid LEFT JOIN pg_catalog.pg_type e ON e.oid=t.typelem
 LEFT JOIN pg_catalog.pg_type a ON a.oid=t.typarray WHERE n.nspname='public'
)
SELECT kind,object,value FROM facts
ORDER BY kind COLLATE pg_catalog."C",object COLLATE pg_catalog."C",value::pg_catalog.text COLLATE pg_catalog."C";
