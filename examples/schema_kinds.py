"""A message with several kinds, and the errors of oneOf."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from schema_references import pointer

SCHEMA = json.loads(
    Path(__file__).with_name("notice.schema.json").read_text())
NOTICE = Draft202012Validator(SCHEMA)


# tag::explain[]
def explain(value):
    lines = []
    for error in NOTICE.iter_errors(value):
        lines.append((pointer(error.absolute_path), error.validator))
        for cause in error.context:
            branch = cause.schema_path[0]
            lines.append((f"branch {branch}",
                          pointer(cause.absolute_path),
                          cause.validator))
    return lines
# end::explain[]


# tag::choose[]
KINDS = {
    branch["properties"]["type"]["const"]: Draft202012Validator(branch)
    for branch in SCHEMA["oneOf"]
}


def explain_kind(value):
    kind = value.get("type") if type(value) is dict else None
    if type(kind) is not str or kind not in KINDS:
        return [("/type", "unknown kind")]
    return [(pointer(error.absolute_path), error.validator)
            for error in KINDS[kind].iter_errors(value)]
# end::choose[]


if __name__ == "__main__":
    good = {"type": "follow", "user": "user-b"}
    bad = {"type": "comment", "user": "user-b", "text": 7}
    print("good:", explain(good))
    for line in explain(bad):
        print(line)
    print("chosen first:", explain_kind(bad))
