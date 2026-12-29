// Ordinary disposable reference source for pinned Atuin v18.29.0 / SQLx 0.9.1.
// This is not a stock server, auth/authority test or migration runner.
// Exact selected SQL bytes retain upstream MIT attribution; see the inventory.
// Build wiring is intentionally separate, not a new Cargo dependency here.

use sqlx::sqlite::{SqliteConnectOptions, SqliteConnection, SqliteJournalMode, SqliteRow};
use sqlx::{Connection, Row, Sqlite, Transaction};
use std::fs::OpenOptions;
use uuid::Uuid;

const STORE: &str = include_str!("migrations/20231203124112_create-store.sql");
const CACHE: &str = include_str!("migrations/20240702094825_create-store-idx-cache.sql");
const DROP: &str = include_str!("migrations/20260827000000_drop-store-idx-cache.sql");
const FIXTURE_ID: i64 = 7;

const ADD_RECORDS: &'static str = "INSERT INTO store (id, client_id, host, idx, timestamp, \
                                   version, tag, data, cek, user_id)
    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10) ON CONFLICT DO NOTHING";
const NEXT_RECORDS: &'static str = "SELECT client_id, host, idx, timestamp, version, tag, \
                                    data, cek FROM store
    WHERE user_id = $1 AND tag = $2 AND host = $3 AND idx >= $4 ORDER BY idx ASC LIMIT $5";
const STATUS: &'static str =
    "SELECT host, tag, MAX(idx) AS idx FROM store WHERE user_id = $1 GROUP BY host, tag";
const SNAPSHOT: &str = "SELECT id, client_id, host, idx, timestamp, version, tag, data, cek, user_id, CAST(created_at AS TEXT), typeof(id), length(id), typeof(client_id), length(client_id), typeof(host), length(host) FROM store ORDER BY host, tag, idx";
const CATALOG: &str = "SELECT COUNT(*) FROM sqlite_master WHERE type = ? AND name = ?";

struct Sample {
    server: u8,
    client: u8,
    host: u8,
    idx: i64,
    timestamp: i64,
    tag: &'static str,
    data: &'static str,
    cek: &'static str,
}
fn sample(server: u8, client: u8, host: u8, idx: i64,
    tag: &'static str, data: &'static str, cek: &'static str) -> Sample {
    Sample { server, client, host, idx, timestamp: 9007199254740993 + idx,
        tag, data, cek }
}
fn uuid(marker: u8) -> Uuid {
    let mut bytes=[0u8;16];
    bytes[6]=0x70;
    bytes[8]=0x80;
    bytes[15]=marker;
    Uuid::from_bytes(bytes)
}

#[derive(Debug, PartialEq, Eq)]
struct Record {
    client: Uuid,
    host: Uuid,
    idx: i64,
    timestamp: i64,
    version: String,
    tag: String,
    data: String,
    cek: String,
}
fn expected(s: &Sample) -> Record {
    Record { client: uuid(s.client), host: uuid(s.host), idx: s.idx,
        timestamp: s.timestamp, version: "v1".to_owned(), tag: s.tag.to_owned(),
        data: s.data.to_owned(), cek: s.cek.to_owned() }
}
fn record(row: &SqliteRow, offset: usize) -> Record {
    Record { client: row.try_get(offset).unwrap(), host: row.try_get(offset+1).unwrap(),
        idx: row.try_get(offset+2).unwrap(), timestamp: row.try_get(offset+3).unwrap(),
        version: row.try_get(offset+4).unwrap(), tag: row.try_get(offset+5).unwrap(),
        data: row.try_get(offset+6).unwrap(), cek: row.try_get(offset+7).unwrap() }
}
#[derive(Debug, PartialEq, Eq)]
struct Snapshot {
    server: Uuid,
    record: Record,
    created: String,
}

async fn insert(tx: &mut Transaction<'_,Sqlite>, s: &Sample) {
    // The pinned stock ordinary query binds Uuid values, not strings.
    sqlx::query(ADD_RECORDS)
        .bind(uuid(s.server))
        .bind(uuid(s.client))
        .bind(uuid(s.host))
        .bind(s.idx)
        .bind(s.timestamp)
        .bind("v1")
        .bind(s.tag)
        .bind(s.data)
        .bind(s.cek)
        .bind(FIXTURE_ID)
        .execute(&mut **tx).await.unwrap();
}
async fn apply(db: &mut SqliteConnection, statements: &[&'static str]) {
    let mut tx=db.begin().await.unwrap();
    for &sql in statements { sqlx::query(sql).execute(&mut *tx).await.unwrap(); }
    tx.commit().await.unwrap();
}
async fn catalogue_count(db: &mut SqliteConnection, kind: &str, name: &str) -> i64 {
    sqlx::query_scalar::<_,i64>(CATALOG).bind(kind).bind(name)
        .fetch_one(&mut *db).await.unwrap()
}
async fn snapshot(db: &mut SqliteConnection, samples: &[Sample]) -> Vec<Snapshot> {
    let rows=sqlx::query(SNAPSHOT).fetch_all(&mut *db).await.unwrap();
    assert_eq!(rows.len(),samples.len());
    let mut result=Vec::new();
    for (row,s) in rows.iter().zip(samples) {
        let server: Uuid=row.try_get(0).unwrap();
        assert_eq!(server,uuid(s.server));
        let record=record(row,1);
        assert_eq!(record,expected(s));
        assert_eq!(row.try_get::<i64,_>(9).unwrap(),FIXTURE_ID);
        let created: String=row.try_get(10).unwrap();
        assert!(!created.is_empty());
        for i in [11usize,13,15] {
            assert_eq!(row.try_get::<String,_>(i).unwrap(),"blob");
            assert_eq!(row.try_get::<i64,_>(i+1).unwrap(),16);
        }
        result.push(Snapshot { server, record, created });
    }
    result
}
async fn page(db: &mut SqliteConnection, samples: &[Sample], label: &str,
    host: u8, tag: &str, start: i64, limit: i64, indices: &[usize]) {
    let rows=sqlx::query(NEXT_RECORDS).bind(FIXTURE_ID).bind(tag).bind(uuid(host))
        .bind(start).bind(limit).fetch_all(&mut *db).await.unwrap();
    assert_eq!(rows.len(),indices.len());
    println!("PAGE {} {}",label,rows.len());
    for (row,i) in rows.iter().zip(indices) {
        let r=record(row,0);
        assert_eq!(r,expected(&samples[*i]));
        println!("ROW {} {} {} {} {} {} {} {} {}",label,r.client.as_bytes()[15],
            r.host.as_bytes()[15],r.idx,r.timestamp,r.version,r.tag,r.data,r.cek);
    }
}
async fn status(db: &mut SqliteConnection) {
    let rows=sqlx::query(STATUS).bind(FIXTURE_ID).fetch_all(&mut *db).await.unwrap();
    assert_eq!(rows.len(),3);
    println!("STATUS {}",rows.len());
    for (host,tag,maximum) in [(21u8,"alpha",4i64),(21,"beta",1),(22,"alpha",3)] {
        let mut found=false;
        for row in &rows {
            let actual_host: Uuid=row.try_get(0).unwrap();
            let actual_tag: String=row.try_get(1).unwrap();
            let actual_max: i64=row.try_get(2).unwrap();
            if actual_host==uuid(host) && actual_tag==tag && actual_max==maximum {
                assert!(!found);
                found=true;
                println!("SERIES {} {} {}",actual_host.as_bytes()[15],actual_tag,actual_max);
            }
        }
        assert!(found);
    }
}
async fn connect(path: &str) -> SqliteConnection {
    // Actual stock SQLite open options; one sequential connection in this
    // fixture does not establish parity with the stock server's pool.
    let opts=SqliteConnectOptions::new().filename(path)
        .journal_mode(SqliteJournalMode::Wal).create_if_missing(true);
    SqliteConnection::connect_with(&opts).await.unwrap()
}

#[tokio::main(flavor = "current_thread")]
async fn main() {
    // Future hosted runner owns the disposable directory. This source refuses
    // any existing file and never opens a supplied application database.
    let mut args=std::env::args();
    let _program=args.next().unwrap();
    let path=args.next().unwrap();
    assert!(args.next().is_none());
    drop(OpenOptions::new().write(true).create_new(true).open(&path).unwrap());
    assert_eq!((STORE.len(),CACHE.len(),DROP.len()),(969,213,38));
    let samples=[
        sample(101,11,21,0,"alpha","d0","k0"),
        sample(102,12,21,2,"alpha","d2","k2"),
        sample(103,13,21,4,"alpha","d4","k4"),
        sample(104,14,21,1,"beta","b1","kb1"),
        sample(105,15,22,3,"alpha","c3","kc3"),
    ];
    let mut db=connect(&path).await;
    // Read the actual engine through this fixture's own connection.
    let engine=sqlx::query("SELECT sqlite_version(), sqlite_source_id()")
        .fetch_one(&mut db).await.unwrap();
    let version: String=engine.try_get(0).unwrap();
    let source_id: String=engine.try_get(1).unwrap();
    println!("SQLITE_ENGINE {}|{}",version,source_id);
    println!("ORDINARY_SQLITE_V1");
    apply(&mut db,&[&STORE[0..899],&STORE[901..967]]).await;
    let store=catalogue_count(&mut db,"table","store").await;
    let index=catalogue_count(&mut db,"index","record_uniq").await;
    assert_eq!((store,index),(1,1));
    println!("SCHEMA initial {} {}",store,index);
    {
        let mut tx=db.begin().await.unwrap();
        for s in &samples { insert(&mut tx,s).await; }
        tx.commit().await.unwrap();
    }
    let before=snapshot(&mut db,&samples).await;
    {
        let mut tx=db.begin().await.unwrap();
        insert(&mut tx,&sample(106,16,21,2,"alpha","other","other")).await;
        insert(&mut tx,&sample(101,17,22,8,"beta","other","other")).await;
        tx.commit().await.unwrap();
    }
    assert_eq!(snapshot(&mut db,&samples).await,before);
    {
        let mut tx=db.begin().await.unwrap();
        insert(&mut tx,&sample(107,18,21,9,"beta","rollback","rollback")).await;
        tx.rollback().await.unwrap();
    }
    assert_eq!(snapshot(&mut db,&samples).await,before);
    apply(&mut db,&[&CACHE[0..130],&CACHE[132..212]]).await;
    let cache=catalogue_count(&mut db,"table","store_idx_cache").await;
    let cache_index=catalogue_count(&mut db,"index","store_idx_cache_uniq").await;
    assert_eq!((cache,cache_index),(1,1));
    println!("SCHEMA cache {} {}",cache,cache_index);
    assert_eq!(snapshot(&mut db,&samples).await,before);
    apply(&mut db,&[&DROP[0..37]]).await;
    let removed=catalogue_count(&mut db,"table","store_idx_cache").await;
    let removed_index=catalogue_count(&mut db,"index","store_idx_cache_uniq").await;
    assert_eq!((removed,removed_index),(0,0));
    println!("SCHEMA dropped {} {}",removed,removed_index);
    assert_eq!(snapshot(&mut db,&samples).await,before);

    db.close().await.unwrap();
    let mut reopened=connect(&path).await;
    let after=snapshot(&mut reopened,&samples).await;
    assert_eq!(after,before);
    assert_eq!(catalogue_count(&mut reopened,"table","store").await,1);
    assert_eq!(catalogue_count(&mut reopened,"index","record_uniq").await,1);
    assert_eq!(catalogue_count(&mut reopened,"table","store_idx_cache").await,0);
    println!("STORAGE {} {}",after.len(),after.len()*3);
    page(&mut reopened,&samples,"inclusive",21,"alpha",2,2,&[1,2]).await;
    page(&mut reopened,&samples,"limit",21,"alpha",0,1,&[0]).await;
    page(&mut reopened,&samples,"beta",21,"beta",0,2,&[3]).await;
    page(&mut reopened,&samples,"other",22,"alpha",0,2,&[4]).await;
    page(&mut reopened,&samples,"empty",21,"alpha",5,2,&[]).await;
    status(&mut reopened).await;
    println!("REOPEN {} 1",after.len());
    reopened.close().await.unwrap();
    println!("ORDINARY_SQLITE_COMPLETE");
}
