// A merge that lets input change every object in the program.
// tag::unsafe[]
export function unsafeMerge(target, source) {
  for (const name of Object.keys(source)) {
    if (source[name] !== null && typeof source[name] === "object") {
      target[name] ??= {};
      unsafeMerge(target[name], source[name]);
    } else {
      target[name] = source[name];
    }
  }
  return target;
}
// end::unsafe[]

// tag::safe[]
export function applySettings(defaults, input) {
  const result = {...defaults};
  for (const name of Object.keys(defaults)) {
    if (Object.hasOwn(input, name)
        && typeof input[name] === typeof defaults[name]) {
      result[name] = input[name];
    }
  }
  return result;
}
// end::safe[]
