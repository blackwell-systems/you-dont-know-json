"""Observe parsing decisions at a representation boundary."""

import json
from decimal import Decimal
import unicodedata

from duplicate_names import reject_duplicate_names


# tag::numbers[]
def number_observations():
    identifier = json.loads("9007199254740993")
    fraction = "0.12345678901234567890"
    binary = json.loads(fraction)
    decimal = json.loads(fraction, parse_float=Decimal)
    return identifier, binary, decimal
# end::numbers[]


# tag::strings[]
def string_observations():
    literal = json.loads('"é"')
    escaped = json.loads(r'"\u00e9"')
    decomposed = json.loads(r'"e\u0301"')
    return (
        literal == escaped,
        literal == decomposed,
        unicodedata.normalize("NFC", decomposed) == literal,
    )
# end::strings[]


if __name__ == "__main__":
    identifier, binary, decimal = number_observations()
    print("Python integer:", identifier)
    print("Python float:", binary)
    print("Python Decimal:", decimal)
    escaped, same, normalized = string_observations()
    print("Literal equals escape:", escaped)
    print("Composed equals decomposed:", same)
    print("After NFC normalization:", normalized)
    try:
        json.loads(r'{"id":1,"\u0069d":2}',
                   object_pairs_hook=reject_duplicate_names)
    except ValueError as error:
        print("Escaped duplicate:", error)
