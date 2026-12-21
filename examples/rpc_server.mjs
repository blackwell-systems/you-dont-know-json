// A small JSON-RPC 2.0 server. It takes named parameters only.
import {createServer} from "node:http";
import {pathToFileURL} from "node:url";

// tag::dispatch[]
export class RpcError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

const failure = (id, code, message) =>
  ({jsonrpc: "2.0", id, error: {code, message}});

async function dispatch(methods, request) {
  if (!valid(request)) {
    return failure(null, -32600, "Invalid Request");
  }
  let reply;
  try {
    const method = methods.get(request.method);
    if (!method) throw new RpcError(-32601, "Method not found");
    if (Array.isArray(request.params)) {
      throw new RpcError(-32602, "Named parameters only");
    }
    const result = await method(request.params ?? {});
    reply = {jsonrpc: "2.0", id: request.id, result: result ?? null};
  } catch (error) {
    reply = error instanceof RpcError
      ? failure(request.id, error.code, error.message)
      : failure(request.id, -32603, "Internal error");
  }
  return Object.hasOwn(request, "id") ? reply : undefined;
}
// end::dispatch[]

// tag::valid[]
const isObject = value => value !== null
  && typeof value === "object" && !Array.isArray(value);

function valid(request) {
  return isObject(request)
    && request.jsonrpc === "2.0"
    && typeof request.method === "string"
    && (!Object.hasOwn(request, "id") || request.id === null
        || typeof request.id === "string"
        || Number.isSafeInteger(request.id))
    && (!Object.hasOwn(request, "params")
        || isObject(request.params) || Array.isArray(request.params));
}
// end::valid[]

// tag::evaluate[]
export async function evaluate(methods, message) {
  if (!Array.isArray(message)) {
    return dispatch(methods, message);
  }
  if (message.length === 0 || message.length > 32) {
    return failure(null, -32600, "Invalid Request");
  }
  const replies = await Promise.all(
    message.map(request => dispatch(methods, request)));
  const wanted = replies.filter(reply => reply !== undefined);
  return wanted.length > 0 ? wanted : undefined;
}
// end::evaluate[]

// tag::body[]
export async function readBody(request, limit) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size <= limit) {
      chunks.push(chunk);  // Beyond the limit, read but do not keep.
    }
  }
  return size <= limit ? Buffer.concat(chunks) : undefined;
}
// end::body[]

// tag::http[]
async function answer(methods, request, response) {
  const finish = status => response.writeHead(status).end();
  if (request.method !== "POST" || request.url !== "/rpc") {
    return finish(404);
  }
  if (request.headers["content-type"] !== "application/json") {
    return finish(415);
  }
  const body = await readBody(request, 16384);
  if (body === undefined) {
    return finish(413);
  }
  let reply;
  try {
    reply = await evaluate(methods, JSON.parse(body));
  } catch {
    reply = failure(null, -32700, "Parse error");
  }
  if (reply === undefined) {
    return finish(204);
  }
  response.writeHead(200, {"Content-Type": "application/json"});
  response.end(JSON.stringify(reply));
}
// end::http[]

// tag::server[]
export const rpcServer = methods =>
  createServer((request, response) => {
    answer(methods, request, response)
      .catch(() => response.destroy());
  });
// end::server[]

// tag::methods[]
const users = new Map([["user-a", {username: "alice", views: 0}]]);

function find(id) {
  const user = users.get(id);
  if (!user) throw new RpcError(-32602, "Unknown user_id");
  return user;
}

export const methods = new Map([
  ["profile.get", ({user_id}) => ({id: user_id, ...find(user_id)})],
  ["profile.recordView", ({user_id}) => { find(user_id).views += 1; }]
]);
// end::methods[]

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  // tag::start[]
  rpcServer(methods).listen(8765, "127.0.0.1");
  // end::start[]
}
