// Three ways to combine settings in JavaScript.
// tag::layers[]
export const defaults = {
  server: {port: 8080, timeout_ms: 1000},
  log: {level: "info", note: "local"}
};
export const file = {server: {port: 9090}, log: {note: null}};
// end::layers[]

// tag::overlay[]
const isObject = value => value !== null
  && typeof value === "object" && !Array.isArray(value);

export function overlay(target, patch) {
  const result = {...target};
  for (const name of Object.keys(patch)) {
    if (!Object.hasOwn(target, name)) {
      throw new Error(`unknown setting ${name.slice(0, 40)}`);
    }
    if (isObject(target[name]) && !isObject(patch[name])) {
      throw new Error(`${name} must be a group`);
    }
    result[name] = isObject(target[name])
      ? overlay(target[name], patch[name])
      : patch[name];
  }
  return result;
}
// end::overlay[]
