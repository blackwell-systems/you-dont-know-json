"""Immutable input identity; SQLite terminal outcomes, inbox, effect, outbox.

One local database with a selected closed event contract. Not a broker driver.
The source must remain immutable throughout the read and on recovery.
"""
from contextlib import contextmanager
import sqlite3

from jsonl_checkpoint import export_identity
from jsonl_records import records
from pipeline_event import normalize, Rejected, effect_bytes


TABLES = """
-- tag::tables[]
CREATE TABLE IF NOT EXISTS sources (
  name TEXT PRIMARY KEY NOT NULL,
  digest TEXT NOT NULL, size INTEGER NOT NULL,
  next_byte INTEGER NOT NULL DEFAULT 0,
  handled INTEGER NOT NULL DEFAULT 0,
  complete INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS inbox (
  producer TEXT NOT NULL, event_id TEXT NOT NULL,
  effect BLOB NOT NULL, PRIMARY KEY (producer, event_id));
CREATE TABLE IF NOT EXISTS windows (
  profile TEXT NOT NULL, start INTEGER NOT NULL,
  views INTEGER NOT NULL
    CHECK (typeof(views) = 'integer' AND views >= 0),
  PRIMARY KEY (profile, start));
CREATE TABLE IF NOT EXISTS outcomes (
  name TEXT NOT NULL REFERENCES sources(name),
  ordinal INTEGER NOT NULL,
  start_byte INTEGER NOT NULL, end_byte INTEGER NOT NULL,
  status TEXT NOT NULL
    CHECK (status IN ('applied', 'duplicate', 'quarantined')),
  reason TEXT, PRIMARY KEY (name, ordinal));
CREATE TABLE IF NOT EXISTS outbox (
  producer TEXT NOT NULL, event_id TEXT NOT NULL,
  effect BLOB NOT NULL, sent INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (producer, event_id),
  FOREIGN KEY (producer, event_id)
    REFERENCES inbox(producer, event_id));
-- end::tables[]
"""


# tag::connect[]
def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=EXTRA")
    db.execute("PRAGMA journal_mode=DELETE")
    db.executescript(TABLES)
    return db
# end::connect[]


# tag::transaction[]
@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
# end::transaction[]


# tag::register[]
def register(db, name, digest, size):
    with transaction(db):
        db.execute("""INSERT INTO sources(name, digest, size)
                      VALUES (?, ?, ?) ON CONFLICT(name) DO NOTHING
                      """, (name, digest, size))
        row = db.execute("""
            SELECT digest, size, next_byte, handled, complete
            FROM sources WHERE name=?""", (name,)).fetchone()
        if row[:2] != (digest, size):
            raise ValueError("immutable source identity changed")
    return row[2:]
# end::register[]


# tag::effect[]
def apply_effect(db, event):
    key = event["source"], event["event_id"]
    body = effect_bytes(event)
    prior = db.execute("SELECT effect FROM inbox "
                       "WHERE producer=? AND event_id=?", key)
    prior = prior.fetchone()
    if prior is not None:
        if prior[0] != body:
            return "quarantined", "event-id-conflict"
        return "duplicate", None
    db.execute("INSERT INTO inbox VALUES (?,?,?)", (*key, body))
    start = (event["occurred_at"] // 60) * 60
    db.execute("""INSERT INTO windows VALUES(?,?,?)
                 ON CONFLICT(profile,start) DO UPDATE
                 SET views=views+excluded.views""",
               (event["profile_id"], start, event["delta"]))
    db.execute("INSERT INTO outbox(producer,event_id,effect) "
               "VALUES(?,?,?)", (*key, body))
    return "applied", None
# end::effect[]


# tag::classify[]
def classify(record):
    if not record.terminated:
        raise ValueError("source ended outside a complete frame")
    if record.issue:
        return None, record.issue
    try:
        return normalize(record.value), None
    except Rejected as exc:
        return None, str(exc)
# end::classify[]


# tag::commit-outcome[]
def commit_record(db, name, record, fault=lambda _: None):
    event, reason = classify(record)
    with transaction(db):
        if reason is not None:
            status = "quarantined"
        else:
            status, reason = apply_effect(db, event)
        fault("after-effect")
        db.execute("INSERT INTO outcomes VALUES(?,?,?,?,?,?)",
                   (name, record.number, record.start, record.end,
                    status, reason))
        changed = db.execute("""
          UPDATE sources SET next_byte=?, handled=?
          WHERE name=? AND next_byte=? AND handled=? AND complete=0
          """, (record.end, record.number, name,
                record.start, record.number - 1))
        if changed.rowcount != 1:
            raise ValueError("source position moved")
        fault("before-commit")
    fault("after-commit")
    return status
# end::commit-outcome[]


# tag::ingest[]
def ingest(db, name, source, limit=None, fault=lambda _: None):
    if limit is not None and limit < 1:
        raise ValueError("positive record budget required")
    digest, size = export_identity(source)
    offset, number, complete = register(db, name, digest, size)
    if complete:
        return 0
    if offset:
        source.seek(offset-1)
        if source.read(1) != b"\n":
            raise ValueError("invalid source position")
    source.seek(offset)
    count = 0
    for record in records(source, require_lf=True,
                          start=offset, number=number):
        commit_record(db, name, record, fault)
        count += 1
        if limit is not None and count == limit:
            return count
    with transaction(db):
        changed = db.execute("""UPDATE sources SET complete=1
            WHERE name=? AND next_byte=size""", (name,))
        if changed.rowcount != 1:
            raise ValueError("incomplete source")
    return count
# end::ingest[]


# tag::report[]
def report(db, name):
    progress = db.execute("""SELECT size,next_byte,handled,complete
                            FROM sources WHERE name=?
                          """, (name,)).fetchone()
    if progress is None:
        raise ValueError("unknown source")
    counts = dict(db.execute("""SELECT status,count(*) FROM outcomes
                              WHERE name=? GROUP BY status""", (name,)))
    size, end, handled, complete = progress
    return {"bytes": size, "committed_bytes": end, "handled": handled,
            "complete": bool(complete),
            **{label: counts.get(label, 0) for label in
               ("applied", "duplicate", "quarantined")}}
# end::report[]


# tag::relay[]
def relay_one(db, send, fault=lambda _: None):
    pending = db.execute("SELECT producer,event_id,effect FROM outbox "
                         "WHERE sent=0 ORDER BY rowid LIMIT 1")
    pending = pending.fetchone()
    if pending is None:
        return False
    producer, event_id, body = pending
    send((producer, event_id), body)
    fault("after-send")
    with transaction(db):
        db.execute("UPDATE outbox SET sent=1 "
                   "WHERE producer=? AND event_id=?",
                   (producer, event_id))
    return True
# end::relay[]


def import_path(path, db_path, name, fault=lambda _: None):
    db = connect(db_path)
    try:
        with open(path, "rb") as source:
            return ingest(db, name, source, fault=fault)
    finally:
        db.close()
