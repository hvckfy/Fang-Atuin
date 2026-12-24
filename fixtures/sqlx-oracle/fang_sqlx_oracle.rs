//! CI-only oracle in the exact pinned upstream Atuin workspace.
//! Not a Fang migration implementation or an application dependency.
use serde::Deserialize;
use sqlx::migrate::{Migrate, MigrateError, Migrator};
use sqlx::postgres::{PgConnectOptions, PgSslMode};
use sqlx::{Connection, Executor, PgConnection};
use std::net::Ipv4Addr;
use std::path::Path;
use std::time::Duration;
use tokio::time::{sleep, timeout};

const SOURCE: &str = "src/db/postgres/migrations";
const PREFIXES: [(usize, &str); 5] = [
    (3, "fang_oracle_p03"), (9, "fang_oracle_p09"),
    (13, "fang_oracle_p13"), (19, "fang_oracle_p19"),
    (21, "fang_oracle_p21"),
];
const LOCK_ID: i64 = 754453546011436266; // independently checked by zlib in CI
const FUTURE: i64 = 99999999999999;
const EMPTY: &str = "fang_oracle_empty";
const CONTROL: &str = "fang_oracle_control";
const ROLLBACK: &str = "fang_oracle_rollback";
const LOCK: &str = "fang_oracle_lock";
const PG_ENV: &[&str] = &["PGHOST", "PGHOSTADDR", "PGPORT", "PGUSER",
    "PGDATABASE", "PGPASSWORD", "PGSSLMODE", "PGSSLROOTCERT", "PGSSLCERT",
    "PGSSLKEY", "PGOPTIONS", "PGAPPNAME", "PGPASSFILE"];

#[derive(Deserialize)]
struct Entry {
    version: i64,
    description: String,
    filename: String,
    sha384: String,
}
#[derive(Deserialize)]
struct Manifest {
    migrations: Vec<Entry>,
}
#[derive(Deserialize)]
struct Span {
    start: usize,
    end: usize,
    sha384: String,
}
#[derive(Deserialize)]
struct Layout {
    version: i64,
    spans: Vec<Span>,
}
#[derive(Deserialize)]
struct Witness {
    files: Vec<Layout>,
}
fn source_path() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join(SOURCE)
}

async fn connect(database: &str) -> PgConnection {
    assert!(matches!(std::env::var("FANG_ATUIN_DISPOSABLE_SQLX_ORACLE").as_deref(), Ok("yes")));
    assert!(PG_ENV.iter().all(|key| std::env::var_os(key).is_none()),
        "ambient PostgreSQL connection configuration is forbidden");
    assert!(PREFIXES.iter().any(|(_, name)| *name == database)
        || [EMPTY, CONTROL, ROLLBACK, LOCK].contains(&database));
    // No configurable URL, DNS, production credential or TLS policy override.
    // The disabled TLS transport is only the isolated, loopback CI fixture.
    let options = PgConnectOptions::new_without_pgpass()
        .host("127.0.0.1").hostaddr(Ipv4Addr::LOCALHOST)
        .port(15434).username("fang_oracle").database(database)
        .ssl_mode(PgSslMode::Disable);
    let mut conn = PgConnection::connect_with(&options).await.expect("disposable PG connect");
    let actual: (String, String, String, String, String, String) = sqlx::query_as(
        "SELECT current_database()::text, current_user::text, current_schema()::text, \
         current_setting('server_version_num'), current_setting('server_encoding'), \
         current_setting('client_encoding')")
        .fetch_one(&mut conn).await.expect("fixture identity");
    assert_eq!(actual, (database.into(), "fang_oracle".into(), "public".into(),
        "170006".into(), "UTF8".into(), "UTF8".into()));
    conn.execute("SET statement_timeout = '15s'").await.expect("fixture statement bound");
    conn.execute("SET lock_timeout = '10s'").await.expect("fixture lock bound");
    conn
}

async fn check(conn: &mut PgConnection, sql: &'static str) {
    let ok: bool = sqlx::query_scalar(sql).fetch_one(conn).await.expect("fixture witness");
    assert!(ok, "fixture assertion: {sql}");
}
async fn count(conn: &mut PgConnection, sql: &'static str) -> i64 {
    sqlx::query_scalar(sql).fetch_one(conn).await.expect("fixture count")
}
async fn text(conn: &mut PgConnection, sql: &'static str) -> String {
    sqlx::query_scalar(sql).fetch_one(conn).await.expect("fixture snapshot")
}
async fn execute(conn: &mut PgConnection, sql: &'static str) {
    conn.execute(sql).await.expect("synthetic fixture statement");
}
async fn empty(conn: &mut PgConnection) {
    check(conn, "SELECT NOT EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n \
        ON n.oid=c.relnamespace WHERE n.nspname='public')").await;
}
async fn ledger(conn: &mut PgConnection, manifest: &Manifest, n: usize) {
    let rows: Vec<(i64, String, bool, String, i64, bool)> = sqlx::query_as(
        "SELECT version, description, success, encode(checksum,'hex'), execution_time, \
         installed_on BETWEEN now()-interval '10 minutes' AND now()+interval '1 second' \
         FROM public._sqlx_migrations ORDER BY version")
        .fetch_all(conn).await.expect("real SQLx ledger");
    assert_eq!(rows.len(), n);
    for ((version, description, success, checksum, elapsed, recent), entry)
        in rows.iter().zip(&manifest.migrations[..n]) {
        assert_eq!(*version, entry.version);
        assert_eq!(description, &entry.description);
        assert!(*success && *recent && *elapsed >= -1);
        assert_eq!(checksum, &entry.sha384);
    }
}

async fn ledger_prefix_snapshot(conn: &mut PgConnection, version: i64) -> String {
    sqlx::query_scalar("SELECT jsonb_agg(to_jsonb(m) ORDER BY version)::text \
        FROM public._sqlx_migrations m WHERE version <= $1")
        .bind(version).fetch_one(conn).await.expect("reference prefix witness")
}

async fn hashes(conn: &mut PgConnection, migrator: &Migrator, manifest: &Manifest, witness: &Witness) {
    assert_eq!(migrator.iter().count(), 22);
    assert_eq!(manifest.migrations.len(), 22);
    assert_eq!(witness.files.len(), 22);
    let mut checked = 0;
    for ((migration, entry), layout) in migrator.iter().zip(&manifest.migrations).zip(&witness.files) {
        assert_eq!(migration.version, entry.version);
        assert_eq!(migration.version, layout.version);
        assert_eq!(migration.description.as_ref(), entry.description);
        assert!(!migration.no_tx && !migration.migration_type.is_down_migration());
        let source = std::fs::read(source_path().join(&entry.filename)).expect("pinned SQL source");
        let digest: String = migration.checksum.iter().map(|b| format!("{b:02x}")).collect();
        assert_eq!(digest, entry.sha384);
        let actual: String = sqlx::query_scalar("SELECT encode(pg_catalog.sha384($1::bytea),'hex')")
            .bind(source.as_slice()).fetch_one(&mut *conn).await.expect("PG SHA384 whole source");
        assert_eq!(actual, entry.sha384);
        checked += 1;
        for span in &layout.spans {
            let actual: String = sqlx::query_scalar("SELECT encode(pg_catalog.sha384($1::bytea),'hex')")
                .bind(&source[span.start..span.end]).fetch_one(&mut *conn).await.expect("PG SHA384 span");
            assert_eq!(actual, span.sha384);
            checked += 1;
        }
    }
    assert_eq!(checked, 57);
    println!("Reference resolved 22 checksums; PostgreSQL SHA384 confirmed 22 whole files and 35 spans");
}

async fn prefix_shape(conn: &mut PgConnection, n: usize) {
    // All checks are of actual historical SQLx-created objects, not a final
    // schema with a manually shortened ledger.
    check(conn, "SELECT to_regclass('public.users') IS NOT NULL AND \
        to_regclass('public.sessions') IS NOT NULL AND to_regclass('public.history') IS NOT NULL").await;
    if n == 3 {
        check(conn, "SELECT atttypmod=8196 FROM pg_attribute WHERE attrelid='public.history'::regclass \
            AND attname='data' AND atttypid='varchar'::regtype").await;
        check(conn, "SELECT NOT EXISTS (SELECT 1 FROM pg_attribute WHERE \
            attrelid='public.users'::regclass AND attname='created_at') AND \
            to_regclass('public.total_history_count_user') IS NULL AND to_regtype('public.event_type') IS NULL").await;
    } else {
        check(conn, "SELECT atttypid='text'::regtype AND atttypmod=-1 FROM pg_attribute \
            WHERE attrelid='public.history'::regclass AND attname='data'").await;
        check(conn, "SELECT to_regclass('public.total_history_count_user') IS NOT NULL AND \
            to_regprocedure('public.user_history_count()') IS NOT NULL AND \
            to_regtype('public.event_type') IS NOT NULL").await;
    }
    if n == 9 {
        check(conn, "SELECT to_regclass('public.events') IS NOT NULL AND \
            to_regclass('public.records') IS NULL AND to_regclass('public.store') IS NULL").await;
    } else if n >= 13 {
        check(conn, "SELECT to_regclass('public.events') IS NULL AND to_regclass('public.records') IS NOT NULL").await;
    }
    if n <= 13 {
        check(conn, "SELECT to_regclass('public.store') IS NULL").await;
    } else {
        check(conn, "SELECT to_regclass('public.store') IS NOT NULL AND to_regclass('public.record_uniq') IS NOT NULL").await;
    }
    if n == 19 {
        check(conn, "SELECT to_regclass('public.user_verification_token') IS NOT NULL AND \
            to_regclass('public.store_idx_cache') IS NOT NULL AND EXISTS (SELECT 1 FROM pg_attribute \
            WHERE attrelid='public.users'::regclass AND attname='verified_at' AND NOT attisdropped)").await;
    } else if n == 21 {
        check(conn, "SELECT to_regclass('public.user_verification_token') IS NULL AND \
            to_regclass('public.store_idx_cache') IS NULL AND NOT EXISTS (SELECT 1 FROM pg_attribute \
            WHERE attrelid='public.users'::regclass AND attname='verified_at' AND NOT attisdropped)").await;
    }
}

async fn seed(conn: &mut PgConnection, n: usize) {
    execute(conn, "INSERT INTO public.users(username,email,password) VALUES \
        ('fixture-a','a@example.invalid','synthetic-a'),('fixture-b','b@example.invalid','synthetic-b')").await;
    if n >= 9 {
        execute(conn, "UPDATE public.users SET created_at='2024-01-02 03:04:05'").await;
    }
    execute(conn, "INSERT INTO public.sessions(user_id,token) VALUES (1,'session-a'),(2,'session-b')").await;
    execute(conn, "INSERT INTO public.history(client_id,user_id,hostname,timestamp,data,created_at) VALUES \
        ('history-a',1,'host-a','2024-01-02 03:04:05',repeat('x',8192),'2024-01-03 04:05:06'), \
        ('history-b',2,'host-b','2024-01-02 03:04:05','opaque-b','2024-01-03 04:05:06')").await;
    if n >= 9 {
        check(conn, "SELECT count(*)=2 AND sum(total)=2 FROM public.total_history_count_user").await;
    }
    if n == 9 {
        execute(conn, "INSERT INTO public.events(client_id,user_id,hostname,timestamp,event_type,data) \
            VALUES ('event-a',1,'host-a','2024-01-02','create','retired-event')").await;
        assert_eq!(count(conn, "SELECT count(*) FROM public.events").await, 1);
    }
    if n >= 13 {
        execute(conn, "INSERT INTO public.records(id,client_id,host,parent,timestamp,version,tag,data,cek,user_id,created_at) VALUES \
            ('00000000-0000-7000-8000-000000000001','00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000021',NULL,1700000000000000001,'v1','history','legacy-a','opaque-cek-a',1,'2024-01-03'), \
            ('00000000-0000-7000-8000-000000000002','00000000-0000-4000-8000-000000000012','00000000-0000-4000-8000-000000000021','00000000-0000-7000-8000-000000000001',1700000000000000002,'v1','history','legacy-child','opaque-cek-b',1,'2024-01-03'), \
            ('00000000-0000-7000-8000-000000000003','00000000-0000-4000-8000-000000000013','00000000-0000-4000-8000-000000000021',NULL,1700000000000000003,'v1','history','legacy-other-tenant','opaque-cek-c',2,'2024-01-03')").await;
    }
    if n >= 19 {
        execute(conn, "INSERT INTO public.store(id,client_id,host,idx,timestamp,version,tag,data,cek,user_id,created_at) VALUES \
            ('00000000-0000-7000-8000-000000000031','00000000-0000-4000-8000-000000000041','00000000-0000-4000-8000-000000000021',0,1700000000000000004,'v1','history','store-a','opaque-store-a',1,'2024-01-03'), \
            ('00000000-0000-7000-8000-000000000032','00000000-0000-4000-8000-000000000042','00000000-0000-4000-8000-000000000021',0,1700000000000000005,'v1','history','store-b','opaque-store-b',2,'2024-01-03')").await;
    }
    if n == 19 {
        execute(conn, "UPDATE public.users SET verified_at='2024-01-02 03:04:05+00'").await;
        execute(conn, "INSERT INTO public.user_verification_token(user_id,token,valid_until) \
            VALUES (1,'retired-token','2025-01-01 00:00:00+00')").await;
        execute(conn, "INSERT INTO public.store_idx_cache(user_id,host,tag,idx) \
            VALUES (1,'00000000-0000-4000-8000-000000000021','history',0)").await;
        assert_eq!(count(conn, "SELECT count(*) FROM public.user_verification_token").await, 1);
        assert_eq!(count(conn, "SELECT count(*) FROM public.store_idx_cache").await, 1);
    }
}

#[derive(PartialEq)]
struct Snapshot {
    users: String, sessions: String, history: String,
    records: String, store: String,
}
async fn snapshot(conn: &mut PgConnection, n: usize) -> Snapshot {
    Snapshot {
        // Only intentionally changed/created user columns are excluded.
        // created_at is checked independently below.
        users: text(conn, "SELECT coalesce(jsonb_agg(to_jsonb(u)-'created_at'-'verified_at' ORDER BY id),'[]')::text FROM public.users u").await,
        sessions: text(conn, "SELECT coalesce(jsonb_agg(to_jsonb(s) ORDER BY id),'[]')::text FROM public.sessions s").await,
        // deleted_at was introduced at migration 11; all preexisting rows
        // must have NULL there. Common payload/identity values remain exact.
        history: text(conn, "SELECT coalesce(jsonb_agg(to_jsonb(h)-'deleted_at' ORDER BY id),'[]')::text FROM public.history h").await,
        records: if n >= 13 { text(conn, "SELECT coalesce(jsonb_agg(to_jsonb(r) ORDER BY id),'[]')::text FROM public.records r").await } else { "[]".into() },
        store: if n >= 19 { text(conn, "SELECT coalesce(jsonb_agg(to_jsonb(s) ORDER BY id),'[]')::text FROM public.store s").await } else { "[]".into() },
    }
}

async fn final_shape(conn: &mut PgConnection) {
    check(conn, "SELECT to_regclass('public.records') IS NOT NULL AND to_regtype('public.event_type') IS NOT NULL \
        AND to_regclass('public.store') IS NOT NULL AND to_regclass('public.record_uniq') IS NOT NULL \
        AND to_regclass('public.events') IS NULL AND to_regclass('public.user_verification_token') IS NULL \
        AND to_regclass('public.store_idx_cache') IS NULL AND to_regclass('public.total_history_count_user') IS NULL \
        AND to_regprocedure('public.user_history_count()') IS NULL AND NOT EXISTS (SELECT 1 FROM pg_trigger \
        WHERE tgrelid='public.history'::regclass AND tgname='tg_user_history_count')").await;
    check(conn, "SELECT atttypid='text'::regtype AND atttypmod=-1 FROM pg_attribute \
        WHERE attrelid='public.history'::regclass AND attname='data'").await;
    check(conn, "SELECT count(*)=1 FROM pg_attribute WHERE attrelid='public.users'::regclass \
        AND attnum=6 AND attisdropped").await;
    check(conn, "SELECT NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid IN \
        ('public.history'::regclass,'public.sessions'::regclass) AND attname='user_id' AND atthasdef) \
        AND pg_get_serial_sequence('public.history','user_id') IS NOT NULL \
        AND pg_get_serial_sequence('public.sessions','user_id') IS NOT NULL").await;
}

async fn preserved(conn: &mut PgConnection, n: usize, before: &Snapshot) {
    assert!(snapshot(conn, 22).await == *before, "synthetic row values changed across migration");
    check(conn, "SELECT count(*)=2 AND bool_and(deleted_at IS NULL) FROM public.history").await;
    if n == 3 {
        check(conn, "SELECT count(*)=2 AND bool_and(created_at BETWEEN \
            now()::timestamp-interval '10 minutes' AND now()::timestamp+interval '1 second') FROM public.users").await;
    } else {
        check(conn, "SELECT count(*)=2 AND bool_and(created_at='2024-01-02 03:04:05') FROM public.users").await;
    }
    // Check prior generated-ID sequence values without advancing them.
    check(conn, "SELECT (SELECT last_value=2 AND is_called FROM public.users_id_seq) AND \
        (SELECT last_value=2 AND is_called FROM public.sessions_id_seq) AND \
        (SELECT last_value=2 AND is_called FROM public.history_id_seq)").await;
}

async fn generated_id_continuity(conn: &mut PgConnection) {
    // Only on a disposable complete fixture after all snapshots; demonstrate
    // that the retained serial ownership/default uses the next original ID.
    let user: i64 = sqlx::query_scalar("INSERT INTO public.users(username,email,password) VALUES \
        ('fixture-c','c@example.invalid','synthetic-c') RETURNING id")
        .fetch_one(&mut *conn).await.expect("next user ID");
    let session: i64 = sqlx::query_scalar("INSERT INTO public.sessions(user_id,token) VALUES \
        (3,'session-c') RETURNING id")
        .fetch_one(&mut *conn).await.expect("next session ID");
    let history: i64 = sqlx::query_scalar("INSERT INTO public.history(client_id,user_id,hostname,timestamp,data) \
        VALUES ('history-c',3,'host-c','2024-01-02','opaque-c') RETURNING id")
        .fetch_one(conn).await.expect("next history ID");
    assert_eq!((user, session, history), (3, 3, 3));
}

async fn lock_probe() {
    let mut owner = connect(LOCK).await;
    let mut observer = connect(LOCK).await;
    empty(&mut owner).await;
    Migrate::lock(&mut owner).await.expect("SQLx session lock");
    let acquired: bool = sqlx::query_scalar("SELECT pg_try_advisory_lock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("independent try-lock");
    assert!(!acquired);
    execute(&mut owner, "BEGIN").await;
    execute(&mut owner, "COMMIT").await;
    let acquired: bool = sqlx::query_scalar("SELECT pg_try_advisory_lock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("lock after transaction");
    assert!(!acquired);
    Migrate::unlock(&mut owner).await.expect("SQLx session unlock");
    let acquired: bool = sqlx::query_scalar("SELECT pg_try_advisory_lock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("raw lock acquire");
    assert!(acquired);
    let pid: i32 = sqlx::query_scalar("SELECT pg_backend_pid()")
        .fetch_one(&mut owner).await.expect("waiting backend identity");
    let pending = tokio::spawn(async move {
        Migrate::lock(&mut owner).await.expect("SQLx waits in same advisory namespace");
        owner
    });
    let wait = timeout(Duration::from_secs(5), async {
        loop {
            let waiting: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM pg_locks \
                WHERE pid=$1 AND locktype='advisory' AND NOT granted)")
                .bind(pid).fetch_one(&mut observer).await.expect("waiter observation");
            if waiting { break; }
            sleep(Duration::from_millis(25)).await;
        }
    }).await;
    assert!(wait.is_ok(), "SQLx did not wait for independently held key");
    let released: bool = sqlx::query_scalar("SELECT pg_advisory_unlock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("release raw lock");
    assert!(released);
    let mut owner = timeout(Duration::from_secs(5), pending).await.expect("SQLx acquire bound").expect("SQLx task");
    let acquired: bool = sqlx::query_scalar("SELECT pg_try_advisory_lock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("SQLx owns lock after wait");
    assert!(!acquired);
    Migrate::unlock(&mut owner).await.expect("SQLx unlock after wait");
    let acquired: bool = sqlx::query_scalar("SELECT pg_try_advisory_lock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("lock released");
    assert!(acquired);
    let released: bool = sqlx::query_scalar("SELECT pg_advisory_unlock($1)")
        .bind(LOCK_ID).fetch_one(&mut observer).await.expect("final release");
    assert!(released);
    owner.close().await.expect("owner close");
    observer.close().await.expect("observer close");
    println!("SQLx session advisory lock matched fixed independent CRC key in both directions and across COMMIT");
}

async fn controls(migrator: &Migrator, manifest: &Manifest) {
    let mut conn = connect(CONTROL).await;
    empty(&mut conn).await;
    let target = manifest.migrations[2].version;
    migrator.run_to(target, &mut conn).await.expect("real control prefix");
    execute(&mut conn, "UPDATE public._sqlx_migrations SET success=false WHERE version=20210425153745").await;
    conn.close().await.expect("control close");
    let mut conn = connect(CONTROL).await;
    assert!(matches!(migrator.run(&mut conn).await, Err(MigrateError::Dirty(20210425153745))));
    conn.close().await.expect("discard dirty attempt's session lock");
    let mut conn = connect(CONTROL).await;
    assert_eq!(count(&mut conn, "SELECT count(*) FROM public._sqlx_migrations").await, 3);
    execute(&mut conn, "UPDATE public._sqlx_migrations SET success=true, checksum=decode(repeat('00',48),'hex') WHERE version=20210425153745").await;
    conn.close().await.expect("control close");
    let mut conn = connect(CONTROL).await;
    assert!(matches!(migrator.run(&mut conn).await, Err(MigrateError::VersionMismatch(20210425153745))));
    conn.close().await.expect("discard mismatch attempt's session lock");
    let mut conn = connect(CONTROL).await;
    let entry = &manifest.migrations[0];
    sqlx::query("UPDATE public._sqlx_migrations SET checksum=decode($1,'hex') WHERE version=$2")
        .bind(&entry.sha384).bind(entry.version).execute(&mut conn).await.expect("restore checksum");
    ledger(&mut conn, manifest, 3).await;
    sqlx::query("INSERT INTO public._sqlx_migrations(version,description,success,checksum,execution_time) \
        VALUES ($1,'synthetic future',true,decode(repeat('00',48),'hex'),0)")
        .bind(FUTURE).execute(&mut conn).await.expect("future control");
    conn.close().await.expect("control close");
    let mut conn = connect(CONTROL).await;
    assert!(matches!(migrator.run(&mut conn).await, Err(MigrateError::VersionMissing(FUTURE))));
    conn.close().await.expect("discard missing-version attempt lock");
    let mut conn = connect(CONTROL).await;
    assert_eq!(count(&mut conn, "SELECT count(*) FROM public._sqlx_migrations").await, 4);
    sqlx::query("DELETE FROM public._sqlx_migrations WHERE version=$1").bind(FUTURE)
        .execute(&mut conn).await.expect("remove synthetic future control");
    ledger(&mut conn, manifest, 3).await;
    prefix_shape(&mut conn, 3).await;
    conn.close().await.expect("control close");
    println!("Reference dirty, checksum mismatch and unknown-version controls rejected without advancing history");
}

async fn rollback(migrator: &Migrator, manifest: &Manifest) {
    let mut conn = connect(ROLLBACK).await;
    empty(&mut conn).await;
    migrator.run_to(manifest.migrations[18].version, &mut conn).await.expect("real prefix 19");
    ledger(&mut conn, manifest, 19).await;
    let original_ledger = ledger_prefix_snapshot(&mut conn, manifest.migrations[18].version).await;
    seed(&mut conn, 19).await;
    let before = snapshot(&mut conn, 19).await;
    let retired_before = text(&mut conn, "SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.user_verification_token t").await;
    // Exact migration 20 first drops the token table, then drops verified_at.
    // A view dependency forces the SECOND statement to fail, so confirming
    // the token table and data survived witnesses rollback of the first.
    execute(&mut conn, "CREATE VIEW public.fixture_verified_dependency AS SELECT verified_at FROM public.users").await;
    conn.close().await.expect("prefix close");
    let mut conn = connect(ROLLBACK).await;
    match migrator.run(&mut conn).await {
        Err(MigrateError::ExecuteMigration(sqlx::Error::Database(error), 20260127000000)) => {
            assert_eq!(error.code().as_deref(), Some("2BP01"));
        }
        _ => panic!("expected migration 20 dependency violation"),
    }
    conn.close().await.expect("discard failed migration session");
    let mut conn = connect(ROLLBACK).await;
    ledger(&mut conn, manifest, 19).await;
    assert!(ledger_prefix_snapshot(&mut conn, manifest.migrations[18].version).await == original_ledger);
    prefix_shape(&mut conn, 19).await;
    assert!(snapshot(&mut conn, 19).await == before);
    assert!(text(&mut conn, "SELECT jsonb_agg(to_jsonb(t) ORDER BY id)::text FROM public.user_verification_token t").await == retired_before);
    check(&mut conn, "SELECT count(*)=2 AND bool_and(verified_at='2024-01-02 03:04:05+00') FROM public.users").await;
    assert_eq!(count(&mut conn, "SELECT count(*) FROM public.fixture_verified_dependency").await, 2);
    execute(&mut conn, "DROP VIEW public.fixture_verified_dependency").await;
    migrator.run(&mut conn).await.expect("explicit corrected reference retry");
    ledger(&mut conn, manifest, 22).await;
    assert!(ledger_prefix_snapshot(&mut conn, manifest.migrations[18].version).await == original_ledger);
    final_shape(&mut conn).await;
    preserved(&mut conn, 19, &before).await;
    generated_id_continuity(&mut conn).await;
    conn.close().await.expect("rollback fixture close");
    println!("Reference migration 20 second-statement dependency error rolled back DDL/data/ledger; explicit fixture repair and retry succeeded");
}

async fn run_oracle() {
    let manifest: Manifest = serde_json::from_str(include_str!("fang_sqlx_oracle_ledger.json")).expect("pinned manifest");
    let witness: Witness = serde_json::from_str(include_str!("fang_sqlx_oracle_spans.json")).expect("pinned spans");
    let migrator = Migrator::new(source_path().as_path()).await.expect("resolve original PG migrations");
    let mut conn = connect(EMPTY).await;
    empty(&mut conn).await;
    hashes(&mut conn, &migrator, &manifest, &witness).await;
    migrator.run(&mut conn).await.expect("reference from empty");
    ledger(&mut conn, &manifest, 22).await;
    final_shape(&mut conn).await;
    check(&mut conn, "SELECT NOT EXISTS (SELECT 1 FROM public.users) AND \
        NOT EXISTS (SELECT 1 FROM public.sessions) AND NOT EXISTS (SELECT 1 FROM public.history) \
        AND NOT EXISTS (SELECT 1 FROM public.records) AND NOT EXISTS (SELECT 1 FROM public.store)").await;
    let unchanged = text(&mut conn, "SELECT jsonb_agg(to_jsonb(m) ORDER BY version)::text FROM public._sqlx_migrations m").await;
    migrator.run(&mut conn).await.expect("reference repeat no-op");
    assert!(text(&mut conn, "SELECT jsonb_agg(to_jsonb(m) ORDER BY version)::text FROM public._sqlx_migrations m").await == unchanged);
    conn.close().await.expect("empty close");
    println!("Reference empty database migrated all 22 and repeated without changing the ledger");
    for (n, name) in PREFIXES {
        let mut conn = connect(name).await;
        empty(&mut conn).await;
        migrator.run_to(manifest.migrations[n-1].version, &mut conn).await.expect("actual historical run_to");
        ledger(&mut conn, &manifest, n).await;
        let original_ledger = ledger_prefix_snapshot(&mut conn, manifest.migrations[n-1].version).await;
        prefix_shape(&mut conn, n).await;
        seed(&mut conn, n).await;
        let before = snapshot(&mut conn, n).await;
        conn.close().await.expect("historical close");
        let mut conn = connect(name).await;
        migrator.run(&mut conn).await.expect("reference historical upgrade");
        ledger(&mut conn, &manifest, 22).await;
        assert!(ledger_prefix_snapshot(&mut conn, manifest.migrations[n-1].version).await == original_ledger);
        final_shape(&mut conn).await;
        preserved(&mut conn, n, &before).await;
        let unchanged = text(&mut conn, "SELECT jsonb_agg(to_jsonb(m) ORDER BY version)::text FROM public._sqlx_migrations m").await;
        migrator.run(&mut conn).await.expect("reference repeat no-op");
        assert!(text(&mut conn, "SELECT jsonb_agg(to_jsonb(m) ORDER BY version)::text FROM public._sqlx_migrations m").await == unchanged);
        preserved(&mut conn, n, &before).await;
        generated_id_continuity(&mut conn).await;
        conn.close().await.expect("historical upgrade close");
        println!("Reference genuine historical prefix {n} upgraded to 22; retained rows and sequence state checked");
    }
    lock_probe().await;
    controls(&migrator, &manifest).await;
    rollback(&migrator, &manifest).await;
}

#[tokio::test]
async fn official_postgres_migration_oracle() {
    timeout(Duration::from_secs(180), run_oracle()).await.expect("bounded reference oracle");
}
