from copy import deepcopy
import json
from http.client import HTTPConnection
from pathlib import Path
import unittest

from contract_provider import PROFILES, Provider, running
from contract_verify import STATES, Renamed, add_alice, ask, verify

CONTRACT = json.loads(
    Path(__file__).with_name("profile-contract.json").read_text())


# tag::refused-edit[]
def put(port, path, value):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("PUT", path, json.dumps(value))
        return connection.getresponse().status
    finally:
        connection.close()


class RefusedEdit(unittest.TestCase):
    def test_extra_member_changes_nothing(self):
        add_alice()
        with running() as port:
            before = deepcopy(PROFILES)
            path = "/v1/users/user-a/bio"
            edit = {"bio": "Hello", "username": "root"}

            self.assertEqual(put(port, path, edit), 422)
            self.assertEqual(PROFILES, before)

            self.assertEqual(put(port, path, {"bio": "Hello"}), 200)
            self.assertEqual(PROFILES["user-a"]["bio"], "Hello")
# end::refused-edit[]


class Contract(unittest.TestCase):
    def failures(self, handler):
        with running(handler) as port:
            return list(verify(CONTRACT, port, STATES))

    def test_provider_keeps_it(self):
        self.assertEqual(self.failures(Provider), [])

    def test_renamed_member_is_reported(self):
        self.assertEqual(self.failures(Renamed),
                         ["a profile that exists: username is missing"])

    def test_wrong_type_and_value_are_reported(self):
        class Odd(Provider):
            def public(self, profile):
                return {"id": "user-b", "username": None}
        self.assertEqual(self.failures(Odd), [
            "a profile that exists: id has another value",
            "a profile that exists: username has another type"])

    def test_private_member_is_not_published(self):
        add_alice()
        with running() as port:
            status, body = ask(port, "GET", "/v1/users/user-a")
        self.assertEqual((status, set(body)), (200, {"id", "username", "bio"}))


if __name__ == "__main__":
    unittest.main()
