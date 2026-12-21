// Ask for MessagePack, accept JSON, and read whichever arrives.
// tag::client[]
import {decode, encode} from "@msgpack/msgpack";

export async function getProfile(url) {
  const response = await fetch(url, {
    headers: {Accept: "application/vnd.msgpack, "
                      + "application/json;q=0.8"}
  });
  if (!response.ok) {
    throw new Error(`unexpected status ${response.status}`);
  }
  const field = response.headers.get("Content-Type") ?? "";
  const type = field.split(";")[0].trim().toLowerCase();
  if (type === "application/vnd.msgpack") {
    return decode(await response.arrayBuffer());
  }
  if (type === "application/json") {
    return response.json();
  }
  throw new Error(`unexpected type ${type}`);
}
// end::client[]

console.log(await getProfile(process.argv[2]));

// tag::values[]
const big = Uint8Array.of(0xcf, 0, 0x20, 0, 0, 0, 0, 0, 1);
console.log(decode(big), decode(big, {useBigInt64: true}));

const value = {bio: undefined};
console.log(JSON.stringify(value), decode(encode(value)),
            decode(encode(value, {ignoreUndefined: true})));

console.log(encode(1.0).length, encode(1.5).length);
// end::values[]
