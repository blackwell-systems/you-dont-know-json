"""Isolated SQLite observations; not a PostgreSQL or MongoDB emulator."""
import json
import sqlite3

PROFILES = [
    ("user-a", "alice", None, {"bio": None, "skills": ["Go"]}),
    ("user-b", "bob", None, {"skills": ["Python"]}),
    ("user-c", "carol", "secret@example.org",
     {"bio": "Hi", "skills": ["Go", "Python"]}),
]


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    # tag::table[]
    db.executescript("""
        CREATE TABLE accounts (
            id TEXT PRIMARY KEY NOT NULL,
            username TEXT NOT NULL UNIQUE,
            email TEXT,
            revision INTEGER NOT NULL DEFAULT 0,
            profile TEXT NOT NULL CHECK (
                json_valid(profile) AND
                json_type(profile) = 'object' AND
                coalesce(json_type(profile, '$.bio'),
                         'null') IN ('null', 'text')
            )
        );
    """)
    # end::table[]
    db.executemany(
        "INSERT INTO accounts(id, username, email, profile)"
        " VALUES (?, ?, ?, ?)",
        [(i, u, e, json.dumps(p)) for i, u, e, p in PROFILES],
    )
    db.commit()
    return db


# tag::presence[]
def presence(db):
    return db.execute("""
        SELECT id, json_type(profile, '$.bio'),
                   json_extract(profile, '$.bio')
        FROM accounts ORDER BY id
    """).fetchall()
# end::presence[]


# tag::projection[]
def public_profile(db, account_id):
    row = db.execute("""
        SELECT id, username, profile FROM accounts WHERE id = ?
    """, (account_id,)).fetchone()
    if row is None:
        raise LookupError(account_id)
    account_id, username, raw = row
    profile = json.loads(raw)
    result = {"id": account_id, "username": username}
    for key in ("bio", "skills"):
        if key in profile:
            result[key] = profile[key]
    return result
# end::projection[]


# tag::revision[]
def update_bio(db, account_id, expected_revision, bio):
    result = db.execute("""
        UPDATE accounts
        SET profile = json_set(profile, '$.bio', json(?)),
            revision = revision + 1
        WHERE id = ? AND revision = ?
    """, (json.dumps(bio), account_id, expected_revision))
    return result.rowcount == 1
# end::revision[]


# tag::expression-index[]
def index_observations(db):
    query = """
        SELECT id FROM accounts
        WHERE json_extract(profile, '$.bio') = ?
    """
    def plan():
        return db.execute(
            "EXPLAIN QUERY PLAN " + query, ("Hi",)
        ).fetchall()

    before = plan()
    db.execute("""
        CREATE INDEX account_bio
        ON accounts(json_extract(profile, '$.bio'))
    """)
    after = plan()
    rows = db.execute(query, ("Hi",)).fetchall()
    return before, after, rows
# end::expression-index[]


# tag::sqlite-jsonb[]
def sqlite_jsonb(db):
    return db.execute("""
        SELECT typeof(jsonb(?)), length(jsonb(?)),
               length(?), json(jsonb(?))
    """, ('{"n":7}',) * 4).fetchone()
# end::sqlite-jsonb[]


def main():
    with connect() as db:
        print("SQLite:", sqlite3.sqlite_version)
        print("presence:", presence(db))
        print("public:", public_profile(db, "user-c"))
        print("first:", update_bio(db, "user-a", 0, "New"))
        print("stale:", update_bio(db, "user-a", 0, "Stale"))
        before, after, rows = index_observations(db)
        print("before:", before[0][-1])
        print("after:", after[0][-1])
        print("matches:", rows)
        print("SQLite JSONB:", sqlite_jsonb(db))


if __name__ == "__main__":
    main()
