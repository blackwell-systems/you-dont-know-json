"""JSON Pointer lookup and JSON Merge Patch, for reference."""
import json

DOCUMENT = json.loads(
    # The empty name is a real member.
    '{"a/b": 1, "m~n": 2, "": 3, "list": [4, 5]}'
)


def resolve_pointer(document, pointer):
    """Return the value that an RFC 6901 pointer selects."""
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        raise ValueError("a pointer starts with a slash")
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(document, list):
            digits = token.isascii() and token.isdigit()
            if not digits or token != str(int(token)):
                raise LookupError("not an array index: " + token)
            document = document[int(token)]
        elif isinstance(document, dict):
            document = document[token]
        else:
            raise LookupError("a scalar has no members")
    return document


def merge_patch(target, patch):
    """Return a new value, following the algorithm in RFC 7396."""
    if not isinstance(patch, dict):
        return patch
    result = dict(target) if isinstance(target, dict) else {}
    for name, value in patch.items():
        if value is None:
            result.pop(name, None)
        else:
            result[name] = merge_patch(result.get(name), value)
    return result
