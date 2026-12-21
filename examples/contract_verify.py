"""Replay a consumer's contract against a running provider."""
import json
from pathlib import Path

from contract_provider import PROFILES, Provider, running

# tag::verify[]
from http.client import HTTPConnection


def ask(port, method, path):
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path)
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def verify(contract, port, states):
    for item in contract["interactions"]:
        states[item["given"]]()
        want = item["response"]
        request = item["request"]
        status, body = ask(port, request["method"], request["path"])
        if status != want["status"]:
            yield f"{item['name']}: status {status}"
            continue
        for name, rule in item["compare"].items():
            example = want["body"][name]
            if name not in body:
                yield f"{item['name']}: {name} is missing"
            elif type(body[name]) is not type(example):
                yield f"{item['name']}: {name} has another type"
            elif rule == "value" and body[name] != example:
                yield f"{item['name']}: {name} has another value"
# end::verify[]


# tag::verify-run[]
def add_alice():
    PROFILES["user-a"] = {"id": "user-a", "username": "alicia",
                          "bio": None, "email": "a@example.org"}


STATES = {"user-a exists": add_alice,
          "user-z does not exist": PROFILES.clear}


class Renamed(Provider):
    def public(self, profile):
        return {"id": profile["id"],
                "account": {"name": profile["username"]}}


def main():
    path = Path(__file__).with_name("profile-contract.json")
    contract = json.loads(path.read_text())
    for handler in (Provider, Renamed):
        with running(handler) as port:
            failures = list(verify(contract, port, STATES))
        print(handler.__name__, failures or "keeps the contract")
# end::verify-run[]


if __name__ == "__main__":
    main()
