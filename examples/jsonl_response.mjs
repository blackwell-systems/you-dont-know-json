// Read JSON Lines from a fetch response while it is still arriving.
// tag::response[]
export async function* responseRecords(response, limit = 16384) {
  const decoder = new TextDecoder("utf-8", {fatal: true});
  const reader = response.body.getReader();
  let rest = "";
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      rest += decoder.decode(value, {stream: true});
      const lines = rest.split("\n");
      rest = lines.pop();
      for (const line of lines) {
        if (line.length > limit) {
          throw new Error("a record is too long");
        }
        yield JSON.parse(line);
      }
      if (rest.length > limit) {
        throw new Error("a record is too long");
      }
    }
  } finally {
    reader.cancel().catch(() => {});  // Stop an unfinished download.
  }
  if (rest + decoder.decode() !== "") {
    throw new Error("the response ended inside a record");
  }
}
// end::response[]
