
// CI-only differential appended to an ephemeral copy of the exact existing
// reference test; never added to upstream, no tracked source or Cargo change.
fn run_native_case(case: &str) {
    let path = std::env::var_os("FANG_ATUIN_NATIVE_FIXTURE").expect("fixed hosted fixture path");
    assert!(Path::new(&path).is_absolute());
    let status = std::process::Command::new(path).arg(case).status().expect("native fixture starts");
    assert!(status.success(), "native fixture case failed: {case}");
}

#[tokio::test]
async fn native_first_differential() {
    let manifest: Manifest = serde_json::from_str(include_str!("fang_sqlx_oracle_ledger.json")).expect("pinned manifest");
    let witness: Witness = serde_json::from_str(include_str!("fang_sqlx_oracle_spans.json")).expect("pinned spans");
    let migrator = Migrator::new(source_path().as_path()).await.expect("resolve original PG migrations");

    let mut conn = connect(EMPTY).await;
    empty(&mut conn).await;
    hashes(&mut conn, &migrator, &manifest, &witness).await;
    conn.close().await.expect("fresh close");
    run_native_case("empty");
    let mut conn = connect(EMPTY).await;
    ledger(&mut conn, &manifest, 22).await;
    final_shape(&mut conn).await;
    check(&mut conn, "SELECT NOT EXISTS (SELECT 1 FROM public.users) AND NOT EXISTS (SELECT 1 FROM public.sessions) AND NOT EXISTS (SELECT 1 FROM public.history) AND NOT EXISTS (SELECT 1 FROM public.records) AND NOT EXISTS (SELECT 1 FROM public.store)").await;
    conn.close().await.expect("fresh final close");

    // Four genuine original prefix-three databases. The SQLx oracle, not
    // Fang or a shortened final ledger, creates each historical source.
    for (name, case) in [("fang_oracle_p03", "prefix"), (CONTROL,"cancel"),
                         (ROLLBACK,"unknown"), ("fang_oracle_p13","dirty")] {
        let mut conn = connect(name).await;
        empty(&mut conn).await;
        migrator.run_to(manifest.migrations[2].version, &mut conn).await.expect("actual prefix three");
        ledger(&mut conn, &manifest, 3).await;
        prefix_shape(&mut conn, 3).await;
        seed(&mut conn, 3).await;
        let before = snapshot(&mut conn, 3).await;
        let old_ledger = ledger_prefix_snapshot(&mut conn, manifest.migrations[2].version).await;
        conn.close().await.expect("historical close");
        run_native_case(case);
        let mut conn = connect(name).await;
        let observed = count(&mut conn, "SELECT count(*) FROM public._sqlx_migrations").await as usize;
        assert!(ledger_prefix_snapshot(&mut conn, manifest.migrations[2].version).await == old_ledger);
        match case {
            "dirty" => {
                assert_eq!(observed, 3);
                ledger(&mut conn, &manifest, 3).await;
                prefix_shape(&mut conn, 3).await;
                assert!(snapshot(&mut conn, 3).await == before);
            }
            "unknown" if observed == 4 => {
                ledger(&mut conn, &manifest, 4).await;
                check(&mut conn, "SELECT to_regclass('public.total_history_count_user') IS NOT NULL AND to_regprocedure('public.user_history_count()') IS NOT NULL").await;
                check(&mut conn, "SELECT execution_time=-1 FROM public._sqlx_migrations WHERE version=20220419082412").await;
                assert!(snapshot(&mut conn, 3).await == before);
            }
            _ => {
                assert_eq!(observed, 22);
                ledger(&mut conn, &manifest, 22).await;
                final_shape(&mut conn).await;
                preserved(&mut conn, 3, &before).await;
                generated_id_continuity(&mut conn).await;
            }
        }
        conn.close().await.expect("historical differential close");
        println!("Native differential case {case}: independently observed prefix {observed}");
    }

    let mut conn = connect("fang_oracle_p09").await;
    empty(&mut conn).await;
    conn.close().await.expect("timing ready");
    run_native_case("timing");
    let mut conn = connect("fang_oracle_p09").await;
    ledger(&mut conn, &manifest, 3).await;
    prefix_shape(&mut conn,3).await;
    check(&mut conn, "SELECT execution_time=-1 FROM public._sqlx_migrations WHERE version=20210425153800").await;
    conn.close().await.expect("timing independent close");

    let mut conn = connect("fang_oracle_p21").await;
    empty(&mut conn).await;
    conn.ensure_migrations_table("_sqlx_migrations").await.expect("actual SQLx empty canonical ledger");
    ledger(&mut conn, &manifest, 0).await;
    conn.close().await.expect("empty ledger ready");
    run_native_case("empty-ledger");
    let mut conn = connect("fang_oracle_p21").await;
    ledger(&mut conn, &manifest, 3).await;
    prefix_shape(&mut conn,3).await;
    conn.close().await.expect("empty ledger independent close");

    let mut conn = connect(LOCK).await;
    empty(&mut conn).await;
    conn.close().await.expect("lock ready");
    run_native_case("lock");
    let mut conn = connect(LOCK).await;
    empty(&mut conn).await;
    conn.close().await.expect("lock independent close");
}
