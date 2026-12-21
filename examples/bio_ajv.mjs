// The biography schema of chapter 3, evaluated in JavaScript.
// tag::validate[]
import {readFile} from "node:fs/promises";
import Ajv2020 from "ajv/dist/2020.js";

const file = new URL("bio-update.schema.json", import.meta.url);
const schema = JSON.parse(await readFile(file, "utf8"));
const validate = new Ajv2020({allErrors: true}).compile(schema);

for (const text of ['{"bio":"Hello"}', '{"bio":null}', '{"bio":""}',
                    '{}', '{"bio":3}', '{"bio":"x","verified":true}']) {
  console.log(`${text}: ${validate(JSON.parse(text))}`);
}
// end::validate[]

// tag::errors[]
export function describe(errors) {
  return errors.slice(0, 5).map(({instancePath, keyword, params}) => {
    const name = params.missingProperty ?? params.additionalProperty;
    return name === undefined
      ? {at: instancePath, rule: keyword}
      : {at: instancePath, rule: keyword, name: name.slice(0, 40)};
  });
}

for (const value of [{}, {bio: 3, verified: true}]) {
  validate(value);
  console.log(JSON.stringify(describe(validate.errors)));
}
// end::errors[]

// tag::differences[]
const uuid = {type: "string", format: "uuid"};
try {
  new Ajv2020().compile(uuid);
} catch (error) {
  console.log(error.message);
}

const input = JSON.parse('{"bio":3}');
const coercing = new Ajv2020({coerceTypes: true}).compile(schema);
console.log(coercing(input), JSON.stringify(input));

const repeated = '{"bio":null,"bio":"Hello"}';
console.log(validate(JSON.parse(repeated)));
// end::differences[]

// tag::formats[]
import addFormats from "ajv-formats";

const checking = addFormats(new Ajv2020());
console.log(checking.compile(uuid)("not-a-uuid"));
// end::formats[]
