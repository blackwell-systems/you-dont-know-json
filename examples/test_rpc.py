import http.client
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import threading
import unittest

from rpc_client import InvalidResponse, Pending
from rpc_protocol import (Dispatcher, MAX_BYTES, SAFE_INTEGER,
                          SocialDev, decode, encode)
from rpc_transports import http_handler, http_server, websocket_server


def call(method="profile.get", params=None, **members):
    return {"jsonrpc": "2.0", "method": method,
            "params": ["user-a"] if params is None else params,
            **members}


def update(key="op-1", bio="Hello", revision=0, **members):
    return call("profile.updateBio",
                {"user_id": "user-a", "bio": bio,
                 "expected_revision": revision,
                 "operation_key": key}, **members)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.service = SocialDev()
        self.rpc = self.service.dispatcher("user-a")

    def run_rpc(self, message):
        result = self.rpc.handle(encode(message))
        return None if result is None else decode(result)

    def assert_code(self, message, code):
        self.assertEqual(self.run_rpc(message)["error"]["code"], code)

    def test_positional(self):
        self.assertEqual(self.run_rpc(call(id=1))["result"]["id"],
                         "user-a")

    def test_named(self):
        result = self.run_rpc(call(params={"user_id": "user-a"}, id="a"))
        self.assertEqual(result["id"], "a")
        self.assertIsNone(result["result"]["bio"])

    def test_null_result(self):
        reply = self.run_rpc(call("profile.getBio", id="a"))
        self.assertIn("result", reply)
        self.assertIsNone(reply["result"])
        self.assertNotIn("error", reply)

    def test_omitted_params(self):
        rpc = Dispatcher({"ping": lambda: "pong"})
        self.assertEqual(decode(rpc.handle(
            b'{"jsonrpc":"2.0","method":"ping","id":1}'
        ))["result"], "pong")

    def test_invalid_envelope(self):
        for request in (None, 4, {}, {"method": "profile.get"},
                        {**call(), "jsonrpc": "1.0"},
                        {**call(), "params": None},
                        {**call(), "method": 5}):
            with self.subTest(request=request):
                self.assert_code(request, -32600)

    def test_valid_null_id(self):
        result = self.run_rpc(call(id=None))
        self.assertIn("result", result)
        self.assertIsNone(result["id"])

    def test_id_policy(self):
        for key in (True, 1.5, 1.0, SAFE_INTEGER + 1, []):
            with self.subTest(key=key):
                self.assert_code(call(id=key), -32600)
        self.assertEqual(self.run_rpc(call(id=SAFE_INTEGER))["id"],
                         SAFE_INTEGER)

    def test_invalid_arguments(self):
        for params in ([], {"userID": "user-a"}, ["user-a", 2],
                       ["user-b"]):
            with self.subTest(params=params):
                self.assert_code(call(params=params, id="a"), -32602)

    def test_unknown_method(self):
        self.assert_code(call("profile.absent", id="a"), -32601)

    def test_notification(self):
        self.assertIsNone(self.run_rpc(call("profile.recordView")))
        self.assertEqual(self.service.views, 1)

    def test_notification_errors_suppressed(self):
        self.assertIsNone(self.run_rpc(call("missing")))
        self.assertIsNone(self.run_rpc(call(params=[])))

    def test_invalid_without_id(self):
        self.assert_code({"jsonrpc": "2.0", "method": 4}, -32600)

    def test_parse_error(self):
        for wire in (b"{", b'{"id":NaN}', b"\xff", b'{}{}'):
            with self.subTest(wire=wire):
                result = decode(self.rpc.handle(wire))
                self.assertEqual(result["error"]["code"], -32700)
                self.assertIsNone(result["id"])

    def test_decode_policy(self):
        for wire in (b'{"id":1,"id":2}', b'{"value":1e400}',
                     b' ' * (MAX_BYTES + 1),
                     b'[' * 1500 + b']' * 1500):
            with self.subTest(size=len(wire)):
                self.assertEqual(decode(
                    self.rpc.handle(wire))["error"]["code"], -32600)

    def test_empty_batch(self):
        self.assert_code([], -32600)

    def test_batch_limit(self):
        self.assert_code([call(id=i) for i in range(33)], -32600)

    # tag::mixed-test[]
    def test_mixed_batch(self):
        response = self.run_rpc([
            call(id="a"),
            call("profile.recordView"),
            42,
            call("missing", id="b"),
        ])
        self.assertEqual([r["id"] for r in response],
                         ["a", None, "b"])
        self.assertEqual(response[1]["error"]["code"], -32600)
        self.assertEqual(response[2]["error"]["code"], -32601)
        self.assertEqual(self.service.views, 1)
    # end::mixed-test[]

    def test_notification_batch(self):
        self.assertIsNone(self.run_rpc([call("profile.recordView"),
                                        call("missing")]))
        self.assertEqual(self.service.views, 1)

    def test_reserved_method(self):
        with self.assertRaises(ValueError):
            Dispatcher({"rpc.private": lambda: 1})

    def test_internal_type_error(self):
        def broken():
            raise TypeError("private stack detail")
        rpc = Dispatcher({"broken": broken})
        reply = decode(rpc.handle(encode(call("broken", [], id=1))))
        self.assertEqual(reply["error"],
                         {"code": -32603, "message": "Internal error"})
        self.assertIsNone(rpc.handle(encode(call("broken", []))))

    def test_unserializable_result(self):
        rpc = Dispatcher({"broken": lambda: float("nan")})
        reply = decode(rpc.handle(encode(call("broken", [], id=1))))
        self.assertEqual(reply["error"]["code"], -32603)

    def test_auth(self):
        other = self.service.dispatcher("user-b")
        reply = decode(other.handle(encode(update(id="a"))))
        self.assertEqual(reply["error"]["code"], 2001)
        self.assertIsNone(self.service.bio)

    def test_revision(self):
        self.assert_code(update(revision=8, id="a"), 2002)
        self.assertIsNone(self.service.bio)

    def test_validation(self):
        self.assert_code(update(bio="x" * 161, id="a"), -32602)
        self.assert_code(update(revision=True, id="a"), -32602)
        self.assert_code(update(key="", id="a"), -32602)

    # tag::same-id[]
    def test_id_is_not_deduplication(self):
        request = call("profile.recordView", id="same")
        self.assertEqual(self.run_rpc(request)["result"], 1)
        self.assertEqual(self.run_rpc(request)["result"], 2)
    # end::same-id[]

    # tag::retry[]
    def test_lost_reply_and_retry(self):
        # Deliberately discard the first response.
        self.rpc.handle(encode(update(id="attempt-1")))
        retry = self.run_rpc(update(id="attempt-2"))
        self.assertEqual(retry["id"], "attempt-2")
        self.assertEqual(retry["result"]["revision"], 1)
        self.assertEqual(self.service.revision, 1)
    # end::retry[]

    def test_concurrent_retry_single_process(self):
        barrier = threading.Barrier(2)
        def attempt(request_id):
            barrier.wait(timeout=3)
            return self.run_rpc(update(id=request_id))
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(attempt, ["a", "b"]))
        self.assertEqual([r["result"]["revision"] for r in replies], [1, 1])
        self.assertEqual(self.service.revision, 1)

    def test_concurrent_revision_conflict_single_process(self):
        barrier = threading.Barrier(2)
        def attempt(key):
            barrier.wait(timeout=3)
            return self.run_rpc(update(key=key, id=key))
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(attempt, ["one", "two"]))
        self.assertEqual(sum("result" in r for r in replies), 1)
        self.assertEqual([r["error"]["code"] for r in replies
                          if "error" in r], [2002])
        self.assertEqual(self.service.revision, 1)

    def test_key_conflict(self):
        self.run_rpc(update(id="a"))
        self.assert_code(update(bio="Different", id="b"), 2003)
        self.assertEqual(self.service.bio, "Hello")

    def test_batch_not_transaction(self):
        replies = self.run_rpc([update(id="a"), update(
            key="other", revision=0, id="b")])
        self.assertIn("result", replies[0])
        self.assertEqual(replies[1]["error"]["code"], 2002)
        self.assertEqual(self.service.revision, 1)


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.pending = Pending()
        self.pending.call("a", "profile.get", ["user-a"])
        self.pending.call("b", "profile.getBio", ["user-a"])

    def reply(self, key, **values):
        return {"jsonrpc": "2.0", "id": key, **values}

    # tag::reverse[]
    def test_reverse_batch(self):
        resolved = self.pending.receive(encode([
            self.reply("b", result=None),
            self.reply("a", result={"id": "user-a"}),
        ]))
        self.assertEqual(resolved["a"]["result"]["id"], "user-a")
        self.assertIsNone(resolved["b"]["result"])
        self.assertFalse(self.pending.requests)
    # end::reverse[]

    def test_duplicate_pending(self):
        with self.assertRaises(ValueError):
            self.pending.call("a", "profile.get", [])

    def test_unknown(self):
        for key in ("unknown", None, True, []):
            with self.subTest(key=key), self.assertRaises(InvalidResponse):
                self.pending.receive(encode(self.reply(key, result=1)))

    def test_error(self):
        reply = self.reply("a", error={"code": -32601, "message": "No"})
        self.assertEqual(self.pending.receive(encode(reply))["a"], reply)

    def test_invalid_response(self):
        for reply in ([], {}, self.reply("a"),
                      self.reply("a", result=None, error={}),
                      self.reply("a", error={"code": True, "message": "x"}),
                      self.reply("a", error={"code": 1, "message": 2})):
            with self.subTest(reply=reply), self.assertRaises(InvalidResponse):
                self.pending.receive(encode(reply))

    def test_duplicate_in_batch_leaves_pending(self):
        replies = [self.reply("a", result=1), self.reply("a", result=2)]
        with self.assertRaises(InvalidResponse):
            self.pending.receive(encode(replies))
        self.assertEqual(set(self.pending.requests), {"a", "b"})

    def test_late_reply(self):
        self.pending.expire("a")
        with self.assertRaises(InvalidResponse):
            self.pending.receive(encode(self.reply("a", result=1)))

    def test_duplicate_after_resolution(self):
        reply = encode(self.reply("a", result=1))
        self.pending.receive(reply)
        with self.assertRaises(InvalidResponse):
            self.pending.receive(reply)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.rpc = SocialDev().dispatcher("user-a")

    def post(self, port, body, path="/rpc", content_type="application/json"):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            conn.request("POST", path, body=body,
                         headers={"Content-Type": content_type})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    # tag::http-test[]
    def test_http(self):
        with http_server(self.rpc) as port:
            status, body = self.post(port, encode(call(id="a")))
            self.assertEqual(status, 200)
            self.assertEqual(decode(body)["id"], "a")

            status, body = self.post(port, encode(call()))
            self.assertEqual((status, body), (204, b""))

            status, body = self.post(port, b"{")
            self.assertEqual(status, 200)
            self.assertEqual(decode(body)["error"]["code"], -32700)
    # end::http-test[]

    @unittest.skipUnless(shutil.which("node"), "Node required for probe")
    def test_node_http_client(self):
        probe = Path(__file__).with_name("rpc_http_client.mjs")
        with http_server(self.rpc) as port:
            subprocess.run(["node", str(probe), str(port)],
                           check=True, timeout=10)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_node_batch_client(self):
        with http_server(self.rpc) as port:
            done = subprocess.run(["node", "rpc_batch_demo.mjs", f"http://127.0.0.1:{port}/rpc"],
                                  cwd=Path(__file__).parent, check=True, capture_output=True, timeout=10)
        profile, unknown = done.stdout.splitlines()
        self.assertEqual(decode(profile)["result"]["views"], 1)
        self.assertEqual(decode(unknown)["error"]["code"], -32601)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_node_socket_client(self):
        script = """
import {SocketClient} from "./rpc_socket.mjs";
const socket = new WebSocket(process.argv[1]);
await new Promise(open => socket.addEventListener("open", open));
const client = new SocketClient(socket);
const names = await Promise.all([
  client.call("profile.get", ["user-a"]), client.call("profile.getBio", ["user-a"])]);
const refused = await client.call("missing").catch(error => error.message);
if (names[0].username !== "alice" || names[1] !== null || refused !== "Method not found") process.exit(1);
socket.close();
"""
        with websocket_server(self.rpc) as port:
            subprocess.run(["node", "--input-type=module", "-e", script, f"ws://127.0.0.1:{port}"],
                           cwd=Path(__file__).parent, check=True, timeout=10)

    def test_serve_script_is_importable(self):
        import rpc_serve
        self.assertEqual(rpc_serve.http_handler, http_handler)

    def test_http_rejections(self):
        with http_server(self.rpc) as port:
            self.assertEqual(self.post(port, b"{}", "/other")[0], 404)
            self.assertEqual(self.post(port, b"{}", content_type="text/plain")[0], 415)
            self.assertEqual(self.post(port, b"x" * (MAX_BYTES + 1))[0], 413)

    # tag::ws-test[]
    def test_websocket(self):
        from websockets.sync.client import connect
        with websocket_server(self.rpc) as port:
            with connect(f"ws://127.0.0.1:{port}",
                         proxy=None) as client:
                client.send(encode(call("profile.recordView")).decode())
                client.send(encode(call(id="a")).decode())
                reply = decode(client.recv(timeout=3).encode())
                self.assertEqual(reply["id"], "a")
                self.assertEqual(reply["result"]["views"], 1)
    # end::ws-test[]

    def test_websocket_binary_rejected(self):
        from websockets.sync.client import connect
        from websockets.exceptions import ConnectionClosedError
        with websocket_server(self.rpc) as port:
            with connect(f"ws://127.0.0.1:{port}", proxy=None) as client:
                client.send(b"{}")
                with self.assertRaises(ConnectionClosedError) as exc:
                    client.recv(timeout=3)
                self.assertEqual(exc.exception.rcvd.code, 1003)


if __name__ == "__main__":
    unittest.main()
