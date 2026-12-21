"""The seven records of chapter 12, imported once and then again."""
# tag::demo[]
import io

from pipeline_event import event
from pipeline_store import connect, ingest, report
from jsonl_records import encode_record

LINES = [
    encode_record(event("a", seconds=5, views=2)),
    encode_record(event("b", seconds=65, views=3)),
    b'{"source":"socialdev",\n',
    encode_record(event("a", seconds=5, views=2, v=2)),
    encode_record(event("a", seconds=5, views=9)),
    encode_record(event("c", seconds=59, views=4, v=2)),
    encode_record({**event("d"), "v": 7}),
]

if __name__ == "__main__":
    db = connect(":memory:")
    for attempt in (1, 2):
        read = ingest(db, "views.jsonl", io.BytesIO(b"".join(LINES)))
        print(f"import {attempt}: {read} records read")
    outcomes = "SELECT ordinal, status, reason FROM outcomes"
    for row in db.execute(outcomes):
        print(*row)
    print(report(db, "views.jsonl"))
    for row in db.execute("SELECT profile, start, views FROM windows"):
        print(*row)
# end::demo[]
