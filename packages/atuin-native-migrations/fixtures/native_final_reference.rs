// CI-only final-readiness differential, appended to the ephemeral pinned
// SQLx reference test. Existing first/late and standalone oracle unchanged.
const FINAL_DATABASE: &str = "fang_native_final";
const FINAL_P04: &str = "fang_native_final_p04";
const FINAL_P21: &str = "fang_native_final_p21";
const FINAL_EMPTY: &str = "fang_native_final_empty";

async fn connect_final(database: &str) -> PgConnection {
    assert!(matches!(std::env::var("FANG_ATUIN_DISPOSABLE_SQLX_ORACLE").as_deref(), Ok("yes")));
    assert!(PG_ENV.iter().all(|key| std::env::var_os(key).is_none()),
        "ambient PostgreSQL connection configuration is forbidden");
    assert!([FINAL_DATABASE,FINAL_P04,FINAL_P21,FINAL_EMPTY].contains(&database));
    let options = PgConnectOptions::new_without_pgpass()
        .host("127.0.0.1").hostaddr(Ipv4Addr::LOCALHOST)
        .port(15434).username("fang_oracle").database(database)
        .ssl_mode(PgSslMode::Disable);
    let mut conn = PgConnection::connect_with(&options).await.expect("final disposable PG connect");
    let actual: (String,String,String,String,String,String) = sqlx::query_as(
        "SELECT current_database()::text, current_user::text, current_schema()::text, \
         current_setting('server_version_num'), current_setting('server_encoding'), \
         current_setting('client_encoding')")
        .fetch_one(&mut conn).await.expect("final fixture identity");
    assert_eq!(actual,(database.into(),"fang_oracle".into(),"public".into(),
        "170006".into(),"UTF8".into(),"UTF8".into()));
    conn.execute("SET statement_timeout = '15s'").await.expect("fixture statement bound");
    conn.execute("SET lock_timeout = '10s'").await.expect("fixture lock bound");
    conn
}

// Independent fixture-only exact synthetic row/sequence observation. The
// native readiness function has no application-data query and does not
// produce data contents or sequence state; this check is never used on
// real credentials, history or deployment databases.
async fn final_data_snapshot(conn:&mut PgConnection)->String {
    text(conn,"SELECT jsonb_build_object(\
        'users',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.users t), \
        'sessions',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.sessions t), \
        'history',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.history t), \
        'records',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.records t), \
        'store',(SELECT jsonb_agg(to_jsonb(t) ORDER BY id) FROM public.store t), \
        'sequence_states',jsonb_build_array(\
            (SELECT jsonb_build_array(last_value,is_called) FROM public.users_id_seq), \
            (SELECT jsonb_build_array(last_value,is_called) FROM public.sessions_id_seq), \
            (SELECT jsonb_build_array(last_value,is_called) FROM public.sessions_user_id_seq), \
            (SELECT jsonb_build_array(last_value,is_called) FROM public.history_id_seq), \
            (SELECT jsonb_build_array(last_value,is_called) FROM public.history_user_id_seq)))::text").await
}
async fn complete_ledger_snapshot(conn:&mut PgConnection)->String {
    ledger_prefix_snapshot(conn,i64::MAX).await
}

#[tokio::test]
async fn native_final_readiness_differential() {
    let manifest: Manifest = serde_json::from_str(include_str!("fang_sqlx_oracle_ledger.json")).expect("pinned manifest");
    let witness: Witness = serde_json::from_str(include_str!("fang_sqlx_oracle_spans.json")).expect("pinned spans");
    let migrator = Migrator::new(source_path().as_path()).await.expect("resolve original PG migrations");

    let mut conn=connect_final(FINAL_DATABASE).await;
    empty(&mut conn).await;
    hashes(&mut conn,&migrator,&manifest,&witness).await;
    migrator.run_to(manifest.migrations[18].version,&mut conn).await.expect("genuine original prefix 19");
    seed(&mut conn,19).await;
    let retained=snapshot(&mut conn,19).await;
    migrator.run(&mut conn).await.expect("actual original full migration");
    ledger(&mut conn,&manifest,22).await;
    final_shape(&mut conn).await;
    preserved(&mut conn,19,&retained).await;
    let before=final_data_snapshot(&mut conn).await;
    let old_ledger=complete_ledger_snapshot(&mut conn).await;
    conn.close().await.expect("native readiness initial fixture");
    run_native_case("final-catalog");
    let mut conn=connect_final(FINAL_DATABASE).await;
    ledger(&mut conn,&manifest,22).await;
    final_shape(&mut conn).await;
    assert!(final_data_snapshot(&mut conn).await==before);
    assert!(complete_ledger_snapshot(&mut conn).await==old_ledger);
    println!("Native final readiness accepted exact profile, rejected nine reversible catalog drifts, wrong identity, pre-cancellation and cancellation at cleanup, held lock; all restores re-admitted");

    let original:(String,Vec<u8>,i64,bool)=sqlx::query_as(
        "SELECT description,checksum,execution_time,success FROM public._sqlx_migrations WHERE version=20210425153745")
        .fetch_one(&mut conn).await.expect("independent original ledger record");
    for (case,change) in [
        ("final-dirty","UPDATE public._sqlx_migrations SET success=false WHERE version=20210425153745"),
        ("final-checksum","UPDATE public._sqlx_migrations SET checksum=decode(repeat('00',48),'hex') WHERE version=20210425153745"),
        ("final-description","UPDATE public._sqlx_migrations SET description='synthetic drift' WHERE version=20210425153745"),
        ("final-timing","UPDATE public._sqlx_migrations SET execution_time=-2 WHERE version=20210425153745"),
        ("final-future","INSERT INTO public._sqlx_migrations(version,description,success,checksum,execution_time) VALUES (99999999999999,'synthetic future',true,decode(repeat('00',48),'hex'),0)"),
    ] {
        execute(&mut conn,change).await;
        let drifted=complete_ledger_snapshot(&mut conn).await;
        assert!(drifted!=old_ledger);
        run_native_case(case);
        assert!(complete_ledger_snapshot(&mut conn).await==drifted);
        assert!(final_data_snapshot(&mut conn).await==before);
        // Repair only the deliberately planted synthetic metadata and
        // preserve all original values, including execution_time.
        if case=="final-future" {
            let removed=sqlx::query("DELETE FROM public._sqlx_migrations WHERE version=$1")
                .bind(FUTURE).execute(&mut conn).await.expect("remove synthetic future row");
            assert_eq!(removed.rows_affected(),1);
        } else {
            let restored=sqlx::query("UPDATE public._sqlx_migrations SET description=$1,checksum=$2,execution_time=$3,success=$4 WHERE version=20210425153745")
                .bind(&original.0).bind(original.1.as_slice()).bind(original.2).bind(original.3)
                .execute(&mut conn).await.expect("restore exact original ledger record");
            assert_eq!(restored.rows_affected(),1);
        }
        ledger(&mut conn,&manifest,22).await;
        assert!(complete_ledger_snapshot(&mut conn).await==old_ledger);
        run_native_case("final-ok");
        assert!(complete_ledger_snapshot(&mut conn).await==old_ledger);
        assert!(final_data_snapshot(&mut conn).await==before);
    }
    conn.close().await.expect("final ledger controls close");
    run_native_case("final-tombstone");
    let mut conn=connect_final(FINAL_DATABASE).await;
    ledger(&mut conn,&manifest,22).await;
    assert!(complete_ledger_snapshot(&mut conn).await==old_ledger);
    assert!(final_data_snapshot(&mut conn).await==before);
    check(&mut conn,"SELECT count(*)=1 FROM pg_catalog.pg_attribute WHERE attrelid='public.store'::pg_catalog.regclass AND attnum=12 AND attisdropped AND atttypid=0").await;
    conn.close().await.expect("final disposable tombstone close");
    println!("Native final readiness refused all five ledger drifts and extra live/dropped slot; exact ledger/rows/five sequences unchanged");

    // Neither an admissible migration start nor an unsupported interrupted
    // history is final readiness. The real original migrator creates both.
    for (n,database,case) in [(4,FINAL_P04,"final-prefix4"),(21,FINAL_P21,"final-prefix21")] {
        let mut conn=connect_final(database).await;
        empty(&mut conn).await;
        migrator.run_to(manifest.migrations[n-1].version,&mut conn).await.expect("genuine incomplete source");
        ledger(&mut conn,&manifest,n).await;
        if n==21 {prefix_shape(&mut conn,21).await;} else {
            check(&mut conn,"SELECT to_regclass('public.total_history_count_user') IS NOT NULL AND to_regclass('public.events') IS NULL").await;
        }
        let seed_profile=if n==4 {3} else {21};
        seed(&mut conn,seed_profile).await;
        let rows_before=snapshot(&mut conn,seed_profile).await;
        let counter_before=text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.total_history_count_user t").await;
        let prefix_before=complete_ledger_snapshot(&mut conn).await;
        conn.close().await.expect("incomplete ready for refusal");
        run_native_case(case);
        let mut conn=connect_final(database).await;
        ledger(&mut conn,&manifest,n).await;
        assert!(complete_ledger_snapshot(&mut conn).await==prefix_before);
        assert!(snapshot(&mut conn,seed_profile).await==rows_before);
        assert!(text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.total_history_count_user t").await==counter_before);
        conn.close().await.expect("incomplete refusal close");
    }
    let mut conn=connect_final(FINAL_EMPTY).await;
    empty(&mut conn).await;
    conn.close().await.expect("missing ledger ready for refusal");
    run_native_case("final-empty");
    let mut conn=connect_final(FINAL_EMPTY).await;
    empty(&mut conn).await;
    conn.close().await.expect("missing ledger refusal close");
    println!("Native final readiness refused genuine incomplete prefixes 4 and 21 and absent ledger, without migration or data changes");
}
