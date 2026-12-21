"""One immutable export into one isolated SQLite destination."""
import hashlib
import sqlite3

from jsonl_records import records


# tag::identity[]
def export_identity(source):
    source.seek(0)
    digest = hashlib.sha256()
    while chunk := source.read(65_536):
        digest.update(chunk)
    size = source.tell()
    source.seek(0)
    return digest.hexdigest(), size
# end::identity[]


# tag::initialize[]
def initialize(db, identity):
    with db:
        db.execute("""
          CREATE TABLE IF NOT EXISTS progress (
            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
            digest TEXT NOT NULL, byte_offset INTEGER NOT NULL,
            record_number INTEGER NOT NULL)
        """)
        db.execute("""
          CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY NOT NULL, username TEXT NOT NULL,
            verified INTEGER NOT NULL CHECK (verified IN (0, 1)))
        """)
        db.execute("""
          INSERT INTO progress VALUES (1, ?, 0, 0)
          ON CONFLICT(singleton) DO NOTHING
        """, (identity,))
    digest, offset, number = db.execute(
        "SELECT digest, byte_offset, record_number FROM progress"
    ).fetchone()
    if digest != identity:
        raise ValueError("export identity changed")
    return offset, number
# end::initialize[]


# tag::validate[]
def validate_profile(value):
    if (not isinstance(value, dict)
            or not isinstance(value.get("id"), str)
            or not isinstance(value.get("username"), str)
            or type(value.get("verified")) is not bool):
        raise ValueError("invalid profile")
    return value["id"], value["username"], int(value["verified"])
# end::validate[]


# tag::commit[]
def commit_record(db, record, after_insert=lambda: None):
    if record.issue:
        raise ValueError(f"record {record.number}: {record.issue}")
    args = validate_profile(record.value)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO profiles VALUES (?, ?, ?)", args)
        after_insert()  # Test fault between effect and checkpoint.
        result = db.execute("""
          UPDATE progress SET byte_offset=?, record_number=?
          WHERE singleton=1 AND byte_offset=? AND record_number=?
        """, (record.end, record.number,
              record.start, record.number - 1))
        if result.rowcount != 1:
            raise ValueError("checkpoint moved")
# end::commit[]


# tag::resume[]
def import_export(source, db, max_records=None,
                  after_insert=lambda: None):
    if max_records is not None and max_records < 1:
        raise ValueError("positive max_records required")
    identity, size = export_identity(source)
    offset, number = initialize(db, identity)
    if not 0 <= offset <= size or number < 0:
        raise ValueError("invalid checkpoint")
    if offset:
        source.seek(offset - 1)
        if source.read(1) != b"\n":
            raise ValueError("checkpoint not at a boundary")
    source.seek(offset)
    completed = 0
    for record in records(source, require_lf=True,
                          start=offset, number=number):
        commit_record(db, record, after_insert)
        completed += 1
        if max_records is not None and completed >= max_records:
            break
    return completed
# end::resume[]


def import_path(path, database, max_records=None):
    # Source must be immutable for the entire read.
    with open(path, "rb") as source:
        db = sqlite3.connect(database)
        try:
            return import_export(source, db, max_records)
        finally:
            db.close()
