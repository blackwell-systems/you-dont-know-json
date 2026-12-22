"""Move an event archive from JSON Lines to Avro, and compare."""
from io import BytesIO

from fastavro import reader, writer

from future_evolution import AVRO_V1, AVRO_V2
from jsonl_records import decode_payload
from value_diff import differences

# tag::lines[]
LINES = [
    '{"id":"e1","views":2}',
    '{"id":"e2","views":1,"campaign":"spring"}',
    '{"id":"e3","views":2.7}',
    '{"id":"e4","views":true}',
]
# end::lines[]


# tag::write[]
def write_archive(events, **options):
    out = BytesIO()
    writer(out, AVRO_V1, events, **options)
    return out.getvalue()


def read_archive(data):
    archive = reader(BytesIO(data), reader_schema=AVRO_V2)
    return archive.writer_schema, list(archive)
# end::write[]


# tag::compare[]
def compare(events):
    schema, copies = read_archive(write_archive(events))
    added = {field["name"] for field in AVRO_V2["fields"]} - {
        field["name"] for field in schema["fields"]}
    for event, copy in zip(events, copies, strict=True):
        copy = {name: value for name, value in copy.items()
                if name not in added}
        for difference in differences(event, copy):
            yield event["id"], *difference
# end::compare[]


# tag::admit[]
def admit(event):
    if (type(event) is not dict or set(event) != {"id", "views"}
            or type(event["id"]) is not str
            or type(event["views"]) is not int
            or not 0 <= event["views"] < 2**31):
        raise ValueError("event outside the archive's contract")
    return event
# end::admit[]


# tag::mixed[]
def read_any(data):
    """Read an old file or a new one during the change."""
    if data.startswith(b"Obj\x01"):
        yield from read_archive(data)[1]
        return
    for line in data.splitlines():
        yield {**admit(decode_payload(line)), "source": "socialdev"}
# end::mixed[]


if __name__ == "__main__":
    # tag::run[]
    events = [decode_payload(line.encode()) for line in LINES]
    schema, copies = read_archive(write_archive(events[:1]))
    print("schema in the file:", [f["name"] for f in schema["fields"]])
    print("read as version 2:", copies)
    for difference in compare(events):
        print(*difference)
    # end::run[]
