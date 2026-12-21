"""Client correlation for the book's string-ID profile."""
from rpc_protocol import decode


# tag::response[]
class InvalidResponse(ValueError):
    pass


def validate_response(reply):
    if (not isinstance(reply, dict)
            or reply.get("jsonrpc") != "2.0"
            or "id" not in reply
            or ("result" in reply) == ("error" in reply)):
        raise InvalidResponse("invalid envelope")
    if "error" in reply:
        err = reply["error"]
        if (not isinstance(err, dict)
                or type(err.get("code")) is not int
                or not isinstance(err.get("message"), str)):
            raise InvalidResponse("invalid error")
    return reply
# end::response[]


# tag::pending[]
class Pending:
    def __init__(self):
        self.requests = {}
    # end::pending[]

    # tag::send[]
    def call(self, request_id, method, params):
        if (not isinstance(request_id, str)
                or request_id in self.requests):
            raise ValueError("invalid or duplicate pending ID")
        self.requests[request_id] = method
        return {"jsonrpc": "2.0", "id": request_id,
                "method": method, "params": params}

    def expire(self, request_id):
        self.requests.pop(request_id, None)
    # end::send[]

    # tag::correlate[]
    def receive(self, body):
        message = decode(body)
        replies = message if isinstance(message, list) else [message]
        if not replies:
            raise InvalidResponse("empty response batch")
        resolved = {}
        for raw in replies:
            reply = validate_response(raw)
            key = reply["id"]
            if (not isinstance(key, str)
                    or key not in self.requests
                    or key in resolved):
                raise InvalidResponse("unmatched response ID")
            resolved[key] = reply
        for key in resolved:
            del self.requests[key]
        return resolved
    # end::correlate[]
