# tag::bad-events[]
import unittest

from jsonl_records import decode_payload
from pipeline_event import Rejected, normalize

GOOD = (b'{"source":"socialdev","event_id":"e-a","profile_id":"user-a",'
        b'"occurred_at":5,"v":1,"views":2}')


def admit(raw):
    """Say which layer refused the bytes, or "accepted"."""
    try:
        value = decode_payload(raw)
    except (ValueError, RecursionError):
        return "text"
    try:
        normalize(value)
    except Rejected as reason:
        return str(reason)
    return "accepted"
# end::bad-events[]


# tag::bad-table[]
CASES = [
    # what replaces b'"views":2}'       refused by
    (b'"views":2}', "accepted"),
    (b'"views":1}', "accepted"),        # the lower bound
    (b'"views":1000}', "accepted"),     # the upper bound
    (b'"views":2,}', "text"),           # a trailing comma
    (b"'views':2}", "text"),            # single quotes
    (b'"views":2', "text"),             # cut off
    (b'"views":2,"views":9}', "text"),  # a repeated name
    (b'"views":NaN}', "text"),
    (b'"views":2,"note":"\xff"}', "text"),  # not UTF-8
    (b'"view":2}', "shape"),            # a misspelled name
    (b'"views":"2"}', "shape"),
    (b'"views":true}', "shape"),
    (b'"views":0}', "shape"),
    (b'"views":1001}', "shape"),
    (b'"views":5.0}', "integer-profile"),
]


class BadEvents(unittest.TestCase):
    def test_each_case_is_refused_where_expected(self):
        for ending, layer in CASES:
            with self.subTest(ending=ending):
                raw = GOOD.replace(b'"views":2}', ending)
                self.assertEqual(admit(raw), layer)
# end::bad-table[]


if __name__ == "__main__":
    unittest.main()
