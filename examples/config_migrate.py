"""Translate one JSON file, and look for values that changed."""
from config_formats import ConfigError, parse_config
from config_lifecycle import DEFAULTS, resolve
from value_diff import differences

# tag::files[]
SOURCES = {
    "json": b'{"server": {"timeout_ms": 10000}, "log": {"note": null}}',
    "yaml": b"server:\n  timeout_ms: 010000\nlog:\n  note: null\n",
    "toml": b"[server]\ntimeout_ms = 10_000\n",
}
# end::files[]


# tag::compare[]
def compare(kind, body):
    before = parse_config("json", SOURCES["json"])
    after = parse_config(kind, body)
    effective = [resolve([("defaults", DEFAULTS), ("file", value)])[0]
                 for value in (before, after)]
    return (list(differences(before, after)),
            list(differences(*effective)))
# end::compare[]


if __name__ == "__main__":
    # tag::run[]
    for kind in ("yaml", "toml"):
        parsed, effective = compare(kind, SOURCES[kind])
        print(kind, "parsed:", parsed)
        print(kind, "effective:", effective)
    try:
        compare("yaml", b"log:\n  note: 1.20\n")
    except ConfigError as error:
        print("a note without quotes:", error)
    # end::run[]
