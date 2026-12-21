// Project a trusted SocialDev export from stdin to stdout.
import {projectStream} from "./jsonl_stream.mjs";

try {
  await projectStream(process.stdin, process.stdout);
} catch {
  process.stderr.write("projection failed; output may be partial\n");
  process.exitCode = 1;
}
