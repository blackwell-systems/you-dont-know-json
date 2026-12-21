"""Keep the verified profiles, and report every line that cannot be used."""
import io
import sys

from jsonl_records import records, write_record

EXPORT = (b'{"id":"user-a","verified":true}\n'
          b'{"id":"user-b","verified":\n'
          b'"user-c"\n'
          b'{"id":"user-d","verified":false}\n'
          b'{"id":"user-e","verified":true}\n')


# tag::filter[]
def keep_verified(source, destination, report):
    kept = rejected = 0
    for record in records(source):
        issue = record.issue
        if issue is None and type(record.value) is not dict:
            issue = "not-an-object"
        if issue:
            rejected += 1
            report(f"line {record.number}, "
                   f"byte {record.start}: {issue}")
        elif record.value.get("verified") is True:
            write_record(destination, record.value)
            kept += 1
    return kept, rejected
# end::filter[]


if __name__ == "__main__":
    kept, rejected = keep_verified(
        io.BytesIO(EXPORT), sys.stdout.buffer,
        lambda text: print(text, flush=True))
    sys.stdout.flush()
    print(f"kept {kept}, rejected {rejected}")
