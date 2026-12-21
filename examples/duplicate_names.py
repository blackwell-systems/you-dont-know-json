"""Show how a receiver can reject repeated object names."""

import json


# tag::duplicate-names[]
def reject_duplicate_names(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"duplicate name: {name}")
        result[name] = value
    return result


if __name__ == "__main__":
    document = '{"quantity": 1, "quantity": 2}'
    print("Default:", json.loads(document))
    try:
        json.loads(document, object_pairs_hook=reject_duplicate_names)
    except ValueError as error:
        print("Checked:", error)
# end::duplicate-names[]
