"""The profile service of chapter 13, made slow on purpose: 50 ms a reply."""
import sys
import time
from http.server import HTTPServer

from contract_provider import Provider
from contract_verify import add_alice


class Slow(Provider):
    def do_GET(self):
        time.sleep(0.05)
        super().do_GET()


if __name__ == "__main__":
    add_alice()
    port, *address = sys.argv[1:]
    # Another address is only for a load generator in a container.
    HTTPServer((address[0] if address else "127.0.0.1", int(port)),
               Slow).serve_forever()
