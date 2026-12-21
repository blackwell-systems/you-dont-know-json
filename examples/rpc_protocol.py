"""A bounded JSON-RPC 2.0 teaching profile, not a public service."""
import inspect
import json
import math
import threading

# tag::limits[]
MAX_BYTES = 16_384
MAX_BATCH = 32
MAX_DEPTH = 64
SAFE_INTEGER = 2**53 - 1
ABSENT = object()


class ProfileViolation(ValueError):
    pass
# end::limits[]


def unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProfileViolation("duplicate member")
        result[key] = value
    return result


# tag::hooks[]
def finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ProfileViolation("number out of range")
    return value


def bounded_int(text):
    if len(text.lstrip("-")) > 309:
        raise ProfileViolation("integer too long")
    return int(text)
# end::hooks[]


# tag::depth[]
def check_depth(value):
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > MAX_DEPTH:
            raise ProfileViolation("nesting too deep")
        if isinstance(item, dict):
            pending.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            pending.extend((v, depth + 1) for v in item)
# end::depth[]


def invalid_constant(text):
    raise ValueError("not a JSON number")


# tag::decode[]
def decode(body):
    value = json.loads(
        body.decode("utf-8"),
        object_pairs_hook=unique_members,
        parse_float=finite_float,
        parse_int=bounded_int,
        parse_constant=invalid_constant,
    )
    check_depth(value)
    return value


def encode(value):
    return json.dumps(
        value, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
# end::decode[]


# tag::error[]
class RPCError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def error(code, message, request_id=None):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}
# end::error[]


# tag::envelope[]
def permitted_id(value):
    return (value is None or isinstance(value, str)
            or (type(value) is int
                and abs(value) <= SAFE_INTEGER))


def valid_request(obj):
    return (
        isinstance(obj, dict)
        and obj.get("jsonrpc") == "2.0"
        and isinstance(obj.get("method"), str)
        and ("id" not in obj or permitted_id(obj["id"]))
        and ("params" not in obj
             or isinstance(obj["params"], (list, dict)))
    )
# end::envelope[]


# tag::table[]
class Dispatcher:
    def __init__(self, methods):
        if any(name.startswith("rpc.") for name in methods):
            raise ValueError("reserved method prefix")
        self.methods = dict(methods)
    # end::table[]

    # tag::invoke[]
    def invoke(self, request):
        method = self.methods.get(request["method"])
        if method is None:
            raise RPCError(-32601, "Method not found")

        params = request.get("params", [])
        args, kwargs = (params, {}) if isinstance(
            params, list) else ([], params)
        try:
            bound = inspect.signature(method).bind(
                *args, **kwargs)
        except TypeError:
            raise RPCError(-32602, "Invalid params") from None
        return method(*bound.args, **bound.kwargs)
    # end::invoke[]

    # tag::dispatch[]
    def dispatch(self, request):
        if not valid_request(request):
            return error(-32600, "Invalid Request")
        request_id = request.get("id", ABSENT)
        try:
            result = self.invoke(request)
            encode(result)  # Check result is encodable.
            response = {"jsonrpc": "2.0", "result": result}
        except RPCError as exc:
            response = error(exc.code, exc.message)
        except Exception:
            response = error(-32603, "Internal error")

        if request_id is ABSENT:
            return None  # No response, even after a failure.
        response["id"] = request_id
        return response
    # end::dispatch[]

    # tag::batch[]
    def evaluate(self, message):
        if not isinstance(message, list):
            return self.dispatch(message)
        if not message or len(message) > MAX_BATCH:
            return error(-32600, "Invalid Request")
        replies = []
        for request in message:
            reply = self.dispatch(request)
            if reply is not None:
                replies.append(reply)
        return replies if replies else None
    # end::batch[]

    # tag::body[]
    def handle(self, body):
        if len(body) > MAX_BYTES:
            return encode(error(-32600, "Input exceeds profile"))
        try:
            message = decode(body)
        except ProfileViolation:
            return encode(error(-32600, "Input violates profile"))
        except RecursionError:
            return encode(error(-32600, "Input exceeds profile"))
        except (ValueError, UnicodeError):
            return encode(error(-32700, "Parse error"))
        reply = self.evaluate(message)
        return None if reply is None else encode(reply)
    # end::body[]


# tag::state[]
class SocialDev:
    """In-memory state; actor is a trusted fixture, not a credential."""
    def __init__(self):
        self.bio = None
        self.revision = 0
        self.views = 0
        self.operations = {}
        self.lock = threading.RLock()
    # end::state[]

    # tag::methods[]
    def dispatcher(self, actor):
        return Dispatcher({
            "profile.get": self.get,
            "profile.getBio": self.get_bio,
            "profile.recordView": self.record_view,
            "profile.updateBio": lambda user_id, bio,
                expected_revision, operation_key: self.update(
                    actor, user_id, bio, expected_revision,
                    operation_key),
        })
    # end::methods[]

    # tag::get[]
    def check_id(self, user_id):
        if user_id != "user-a":
            raise RPCError(-32602, "Invalid profile identifier")

    def get(self, user_id):
        self.check_id(user_id)
        with self.lock:
            return {"id": user_id, "username": "alice",
                    "bio": self.bio, "revision": self.revision,
                    "views": self.views}
    # end::get[]

    def get_bio(self, user_id):
        return self.get(user_id)["bio"]

    def record_view(self, user_id):
        self.check_id(user_id)
        with self.lock:
            self.views += 1
            return self.views

    # tag::update-check[]
    def update(self, actor, user_id, bio,
               expected_revision, operation_key):
        self.check_id(user_id)
        if actor != user_id:
            raise RPCError(2001, "Forbidden")
        if bio is not None and (
                not isinstance(bio, str) or len(bio) > 160):
            raise RPCError(-32602, "Invalid bio")
        if (type(expected_revision) is not int
                or not 0 <= expected_revision <= SAFE_INTEGER
                or not isinstance(operation_key, str)
                or not 1 <= len(operation_key) <= 80):
            raise RPCError(-32602, "Invalid revision or key")
        scope = (actor, "profile.updateBio", operation_key)
        intent = (user_id, bio, expected_revision)
        return self.apply_update(scope, intent)
    # end::update-check[]

    # tag::update-commit[]
    def apply_update(self, scope, intent):
        user_id, bio, expected_revision = intent
        with self.lock:
            if scope in self.operations:
                old_intent, old_result = self.operations[scope]
                if old_intent != intent:
                    raise RPCError(2003, "Operation key conflict")
                return dict(old_result)
            if self.revision != expected_revision:
                raise RPCError(2002, "Revision conflict")
            self.bio = bio
            self.revision += 1
            result = {"id": user_id, "revision": self.revision}
            self.operations[scope] = (intent, dict(result))
            return result
    # end::update-commit[]
