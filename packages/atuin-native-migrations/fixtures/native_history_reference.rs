// CI-only late-history differential. Appended to the ephemeral pinned
// SQLx reference test; does not change original tracked SQL/Cargo/oracle.
const LATE_DATABASES: [(usize,&str,&str);4] = [
    (9,"fang_native_p09","late-p09"),
    (13,"fang_native_p13","late-p13"),
    (19,"fang_native_p19","late-p19"),
    (21,"fang_native_p21","late-p21"),
];
const LATE_ROLLBACK: &str = "fang_native_rollback";

async fn connect_late(database: &str) -> PgConnection {
    assert!(matches!(std::env::var("FANG_ATUIN_DISPOSABLE_SQLX_ORACLE").as_deref(), Ok("yes")));
    assert!(PG_ENV.iter().all(|key| std::env::var_os(key).is_none()),
        "ambient PostgreSQL connection configuration is forbidden");
    assert!(database==LATE_ROLLBACK || LATE_DATABASES.iter().any(|(_,name,_)| *name==database));
    // Same exact fixed CI-only transport as the unchanged standalone oracle.
    let options = PgConnectOptions::new_without_pgpass()
        .host("127.0.0.1").hostaddr(Ipv4Addr::LOCALHOST)
        .port(15434).username("fang_oracle").database(database)
        .ssl_mode(PgSslMode::Disable);
    let mut conn = PgConnection::connect_with(&options).await.expect("late disposable PG connect");
    let actual: (String,String,String,String,String,String) = sqlx::query_as(
        "SELECT current_database()::text, current_user::text, current_schema()::text, \
         current_setting('server_version_num'), current_setting('server_encoding'), \
         current_setting('client_encoding')")
        .fetch_one(&mut conn).await.expect("late fixture identity");
    assert_eq!(actual,(database.into(),"fang_oracle".into(),"public".into(),
        "170006".into(),"UTF8".into(),"UTF8".into()));
    conn.execute("SET statement_timeout = '15s'").await.expect("fixture statement bound");
    conn.execute("SET lock_timeout = '10s'").await.expect("fixture lock bound");
    conn
}

#[tokio::test]
async fn native_history_differential() {
    let manifest: Manifest = serde_json::from_str(include_str!("fang_sqlx_oracle_ledger.json")).expect("pinned manifest");
    let witness: Witness = serde_json::from_str(include_str!("fang_sqlx_oracle_spans.json")).expect("pinned spans");
    let migrator = Migrator::new(source_path().as_path()).await.expect("resolve original PG migrations");

    for (n,name,case) in LATE_DATABASES {
        let mut conn = connect_late(name).await;
        empty(&mut conn).await;
        hashes(&mut conn,&migrator,&manifest,&witness).await;
        migrator.run_to(manifest.migrations[n-1].version,&mut conn).await.expect("genuine original historical prefix");
        ledger(&mut conn,&manifest,n).await;
        prefix_shape(&mut conn,n).await;
        seed(&mut conn,n).await;
        let old_ledger=ledger_prefix_snapshot(&mut conn,manifest.migrations[n-1].version).await;
        let before=snapshot(&mut conn,n).await;
        conn.close().await.expect("late historical close");
        run_native_case(case);
        let mut conn=connect_late(name).await;
        ledger(&mut conn,&manifest,22).await;
        assert!(ledger_prefix_snapshot(&mut conn,manifest.migrations[n-1].version).await==old_ledger);
        final_shape(&mut conn).await;
        preserved(&mut conn,n,&before).await;
        generated_id_continuity(&mut conn).await;
        conn.close().await.expect("late final close");
        println!("Native differential genuine original {n} to 22; retained rows and old ledger checked");
    }

    let mut conn=connect_late(LATE_ROLLBACK).await;
    empty(&mut conn).await;
    migrator.run_to(manifest.migrations[18].version,&mut conn).await.expect("genuine rollback prefix 19");
    ledger(&mut conn,&manifest,19).await;
    prefix_shape(&mut conn,19).await;
    seed(&mut conn,19).await;
    let before=snapshot(&mut conn,19).await;
    let old_ledger=ledger_prefix_snapshot(&mut conn,manifest.migrations[18].version).await;
    let retired_before=text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.user_verification_token t").await;
    let cache_before=text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.store_idx_cache t").await;
    let counter_before=text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.total_history_count_user t").await;
    // The production witness requires the exact public historical catalog.
    // A view in a separate synthetic schema leaves that profile intact,
    // yet PostgreSQL still enforces the real cross-schema dependency.
    execute(&mut conn,"CREATE SCHEMA fixture_dependency").await;
    execute(&mut conn,"CREATE VIEW fixture_dependency.verified AS SELECT verified_at FROM public.users").await;
    conn.close().await.expect("dependency ready");
    run_native_case("late-rollback");
    let mut conn=connect_late(LATE_ROLLBACK).await;
    ledger(&mut conn,&manifest,19).await;
    assert!(ledger_prefix_snapshot(&mut conn,manifest.migrations[18].version).await==old_ledger);
    prefix_shape(&mut conn,19).await;
    assert!(snapshot(&mut conn,19).await==before);
    assert!(text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.user_verification_token t").await==retired_before);
    assert!(text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.store_idx_cache t").await==cache_before);
    assert!(text(&mut conn,"SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.total_history_count_user t").await==counter_before);
    check(&mut conn,"SELECT count(*)=2 AND bool_and(verified_at='2024-01-02 03:04:05+00') FROM public.users").await;
    assert_eq!(count(&mut conn,"SELECT count(*) FROM fixture_dependency.verified").await,2);
    // Explicit independent fixture repair, not a production retry policy.
    execute(&mut conn,"DROP VIEW fixture_dependency.verified").await;
    execute(&mut conn,"DROP SCHEMA fixture_dependency").await;
    conn.close().await.expect("repair close");
    run_native_case("late-rollback-retry");
    let mut conn=connect_late(LATE_ROLLBACK).await;
    ledger(&mut conn,&manifest,22).await;
    assert!(ledger_prefix_snapshot(&mut conn,manifest.migrations[18].version).await==old_ledger);
    final_shape(&mut conn).await;
    preserved(&mut conn,19,&before).await;
    generated_id_continuity(&mut conn).await;
    conn.close().await.expect("retry final close");
    println!("Native original migration 20 attempted both immutable statements, rolled back and preserved token/cache/counter/data/ledger; separately repaired and retried");
}
