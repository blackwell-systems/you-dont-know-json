// Read one YAML file with js-yaml, for comparison with PyYAML.
// tag::load[]
import {readFile} from "node:fs/promises";
import {load} from "js-yaml";

const text = await readFile("two-ways.yaml", "utf8");
for (const [name, value] of Object.entries(load(text))) {
  console.log(name, JSON.stringify(value));
}
// end::load[]
