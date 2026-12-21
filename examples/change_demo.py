"""Four changes to one row, a tombstone, and a change that arrives late."""
# tag::demo[]
import json

from pipeline_quality import Projection

KEY = '{"id":"user-a"}'
CHANGES = [
    '{"op":"r","position":1,"before":null,"after":{"bio":"Engineer"}}',
    '{"op":"u","position":2,"before":null,"after":{"bio":null}}',
    '{"op":"d","position":3,"before":null,"after":null}',
    None,
    '{"op":"u","position":2,"before":null,"after":{"bio":null}}',
    '{"op":"c","position":4,"before":null,"after":{"bio":"Writer"}}',
]


def receive(table, key, value):
    if value is None:
        return "tombstone"
    change = json.loads(value)
    return table.apply(json.loads(key)["id"], change["position"],
                       change["op"], change["after"])


if __name__ == "__main__":
    profiles = Projection()
    for value in CHANGES:
        result = receive(profiles, KEY, value)
        print(f"{result:9}", profiles.rows)
# end::demo[]
