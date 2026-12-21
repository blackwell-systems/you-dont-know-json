// Send several calls in one batch and match the replies.
// tag::batch[]
let last = 0;

export async function callAll(url, calls) {
  const batch = calls.map(({method, params, notify}) => {
    const request = {jsonrpc: "2.0", method, params};
    return notify ? request : {...request, id: `c${last += 1}`};
  });
  const response = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(batch),
    signal: AbortSignal.timeout(3000)
  });
  if (!response.ok) {
    throw new Error(`HTTP status ${response.status}`);
  }
  const replies = response.status === 204 ? [] : await response.json();
  if (!Array.isArray(replies)) {
    throw new Error(`batch refused: ${replies.error?.message}`);
  }
  const byId = new Map(replies.map(reply => [reply.id, reply]));
  return batch.filter(({id}) => id !== undefined)
    .map(({id}) => outcome(byId.get(id)));
}
// end::batch[]

// tag::outcome[]
function outcome(reply) {
  if (reply === undefined) {
    return {lost: true};
  }
  return Object.hasOwn(reply, "error")
    ? {error: reply.error}
    : {result: reply.result};
}
// end::outcome[]
