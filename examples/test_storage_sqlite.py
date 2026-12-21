import json
import sqlite3
import unittest

from storage_sqlite import (
    connect, presence, public_profile, update_bio,
    index_observations, sqlite_jsonb,
)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)

    def test_null_and_missing(self):
        self.assertEqual(presence(self.db), [
            ("user-a", "null", None),
            ("user-b", None, None),
            ("user-c", "text", "Hi"),
        ])

    def test_projection_allowlist(self):
        self.db.execute(
            "UPDATE accounts SET profile=json_set(profile, '$.private', 1)"
            " WHERE id='user-c'"
        )
        self.assertEqual(public_profile(self.db, "user-c"),
                         {"id": "user-c", "username": "carol", "bio": "Hi",
                          "skills": ["Go", "Python"]})

    def test_projection_preserves_presence(self):
        self.assertIsNone(public_profile(self.db, "user-a")["bio"])
        self.assertNotIn("bio", public_profile(self.db, "user-b"))
        with self.assertRaises(LookupError):
            public_profile(self.db, "unknown")

    def test_constraint_rejects_wrong_shapes(self):
        for profile in ("[]", '{"bio":3}', "false", '{"bio":true}', "bad"):
            with self.subTest(profile=profile):
                with self.assertRaises(sqlite3.DatabaseError):
                    self.db.execute(
                        "INSERT INTO accounts(id, username, profile)"
                        " VALUES (?, ?, ?)", ("new", "new", profile)
                    )

    def test_unique_username(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO accounts(id, username, profile)"
                " VALUES ('other', 'alice', '{}')"
            )

    def test_guard_rejects_stale_revision(self):
        self.assertTrue(update_bio(self.db, "user-a", 0, "New"))
        self.assertFalse(update_bio(self.db, "user-a", 0, "Stale"))
        self.assertEqual(public_profile(self.db, "user-a")["bio"], "New")
        self.assertEqual(self.db.execute(
            "SELECT revision FROM accounts WHERE id='user-a'"
        ).fetchone(), (1,))

    def test_null_update_preserves_sibling(self):
        self.assertTrue(update_bio(self.db, "user-a", 0, None))
        profile = public_profile(self.db, "user-a")
        self.assertIsNone(profile["bio"])
        self.assertEqual(profile["skills"], ["Go"])

    def test_guard_is_not_validation(self):
        with self.assertRaises(sqlite3.IntegrityError):
            update_bio(self.db, "user-a", 0, 3)
        self.assertIsNone(public_profile(self.db, "user-a")["bio"])

    def test_rollback(self):
        self.assertTrue(update_bio(self.db, "user-a", 0, "New"))
        self.db.rollback()
        self.assertIsNone(public_profile(self.db, "user-a")["bio"])
        self.assertTrue(update_bio(self.db, "user-a", 0, "Other"))

    def test_expression_index(self):
        before, after, rows = index_observations(self.db)
        self.assertEqual(rows, [("user-c",)])
        self.assertNotIn("account_bio", before[0][-1])
        self.assertIn("account_bio", after[0][-1])

    def test_sqlite_binary_round_trip(self):
        kind, binary_len, text_len, text = sqlite_jsonb(self.db)
        self.assertEqual(kind, "blob")
        self.assertGreater(binary_len, 0)
        self.assertEqual(text_len, 7)
        self.assertEqual(json.loads(text), {"n": 7})


if __name__ == "__main__":
    unittest.main()
