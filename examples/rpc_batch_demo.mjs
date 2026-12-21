// Run a batch against a JSON-RPC server: node rpc_batch_demo.mjs [URL]
// tag::demo[]
import {callAll} from "./rpc_batch.mjs";

const url = process.argv[2] ?? "http://127.0.0.1:8765/rpc";
const params = {user_id: "user-a"};
const outcomes = await callAll(url, [
  {method: "profile.recordView", params, notify: true},
  {method: "profile.get", params},
  {method: "profile.erase", params}
]);
for (const outcome of outcomes) {
  console.log(JSON.stringify(outcome));
}
// end::demo[]
