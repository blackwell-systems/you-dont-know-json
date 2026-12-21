# tag::versions[]
import unittest

from hypothesis import given, settings, strategies as st

from pipeline_event import event, normalize

IDENTIFIER = st.text(alphabet="abcdef0123456789_-",
                     min_size=1, max_size=12)


class EventVersions(unittest.TestCase):
    @settings(max_examples=100, derandomize=True, deadline=None)
    @given(event_id=IDENTIFIER, profile=IDENTIFIER,
           seconds=st.integers(0, 4102444800),
           views=st.integers(1, 1000))
    def test_same_effect(self, event_id, profile, seconds, views):
        first = event(event_id, seconds, views, profile, v=1)
        second = event(event_id, seconds, views, profile, v=2)
        self.assertEqual(normalize(first), normalize(second))


if __name__ == "__main__":
    unittest.main()
# end::versions[]
