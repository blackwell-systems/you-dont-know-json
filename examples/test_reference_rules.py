import unittest

from reference_rules import DOCUMENT, merge_patch, resolve_pointer


class Pointer(unittest.TestCase):
    def test_whole_document(self):
        self.assertIs(resolve_pointer(DOCUMENT, ""), DOCUMENT)

    def test_escape_order(self):
        self.assertEqual(resolve_pointer({"~1": "x"}, "/~01"), "x")

    def test_rejected(self):
        for pointer in ("list", "/list/-", "/list/00", "/list/2", "/missing", "/list/0/x"):
            with self.subTest(pointer), self.assertRaises((ValueError, LookupError)):
                resolve_pointer(DOCUMENT, pointer)


class MergePatch(unittest.TestCase):
    def test_nested_change_leaves_the_target_alone(self):
        target = {"username": "alice", "links": {"site": "a", "feed": "b"},
                  "skills": ["Go", "SQL"], "verified": True}
        patch = {"username": "alicia", "bio": "Hi",
                 "links": {"feed": None}, "skills": ["Go"]}
        self.assertEqual(merge_patch(target, patch), {
            "username": "alicia", "links": {"site": "a"}, "skills": ["Go"],
            "verified": True, "bio": "Hi"})
        self.assertEqual(target["links"], {"site": "a", "feed": "b"})

    def test_nested_null_in_new_member(self):
        self.assertEqual(merge_patch({}, {"a": {"bb": {"ccc": None}}}), {"a": {"bb": {}}})
