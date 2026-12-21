import unittest

from profile_adapter import (
    ID, V1, V2_ACCOUNT, V2_BIOS, public_profile_v1, public_profile_v2,
)


class AdapterTest(unittest.TestCase):
    def test_equal_public_views(self):
        self.assertEqual(public_profile_v1(V1),
                         public_profile_v2(V2_ACCOUNT, V2_BIOS))

    def test_public_allowlist(self):
        for view in (public_profile_v1({**V1, "api_key": "dummy"}),
                     public_profile_v2({**V2_ACCOUNT, "api_key": "dummy"},
                                       V2_BIOS)):
            self.assertEqual(set(view), {"id", "username", "bio"})

    def test_null_preserved(self):
        self.assertEqual(public_profile_v2(V2_ACCOUNT, {ID: None}),
                         public_profile_v1({**V1, "bio": None}))

    def test_missing_biography_cannot_be_inferred(self):
        with self.assertRaises(KeyError):
            public_profile_v2(V2_ACCOUNT, {})
