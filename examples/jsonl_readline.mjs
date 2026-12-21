// The smallest useful JSON Lines reader in Node.js.
// tag::loop[]
import {createReadStream} from "node:fs";
import {createInterface} from "node:readline";

const input = createReadStream("profile_events.jsonl");
let failures = 0;
for await (const line of createInterface({input})) {
  if (JSON.parse(line).status >= 400) {
    failures += 1;
  }
}
console.log(failures);
// end::loop[]
