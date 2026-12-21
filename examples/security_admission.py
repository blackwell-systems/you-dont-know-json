"""Small local biography-update boundary, not a production HTTP parser."""
import html
import json
import sqlite3

from rpc_protocol import unique_members

MAX_BODY = 2048


def reject_constant(_):
    raise ValueError("Invalid number")


# tag::admit-bio[]
def admit_bio(body):
    if type(body) is not bytes or len(body) > MAX_BODY:
        raise ValueError("Invalid body")
    value = json.loads(body.decode("utf-8"),
                       object_pairs_hook=unique_members,
                       parse_constant=reject_constant)
    if type(value) is not dict or set(value) != {"bio"}:
        raise ValueError("Invalid fields")
    bio = value["bio"]
    if bio is not None:
        if type(bio) is not str or len(bio) > 160:
            raise ValueError("Invalid biography")
        bio.encode("utf-8", errors="strict")
    return bio
# end::admit-bio[]


# tag::destination-boundaries[]
def store_bio(connection, authorized_user, bio):
    with connection:
        connection.execute(
            "UPDATE profiles SET bio = ? WHERE id = ?",
            (bio, authorized_user))


def display_bio(bio):
    # HTML text context only, never script, style or URL context.
    return "<p>" + html.escape(bio or "", quote=True) + "</p>"
# end::destination-boundaries[]


def new_database():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE profiles (id TEXT PRIMARY KEY, bio TEXT)")
    db.executemany("INSERT INTO profiles VALUES (?, NULL)",
                   [("user-a",), ("user-b",)])
    db.commit()
    return db
