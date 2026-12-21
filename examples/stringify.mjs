// What JSON.stringify leaves out, changes or refuses.
// tag::lost[]
const order = {
  id: "order-1042",
  placed: new Date("2026-12-21T09:30:00Z"),
  note: undefined,
  discount: NaN,
  tags: new Map([["gift", true]]),
  total() { return 25; }
};
const text = JSON.stringify(order);
console.log(text);
console.log(typeof JSON.parse(text).placed);
console.log(JSON.stringify([undefined, () => 1]));
// end::lost[]

// tag::refused[]
const loop = {};
loop.self = loop;
for (const value of [{id: 9007199254740993n}, loop]) {
  try {
    JSON.stringify(value);
  } catch (error) {
    console.log(error.message.split("\n")[0]);
  }
}
// end::refused[]

// tag::reviver[]
const exact = JSON.parse('{"id":9007199254740993}',
  (name, value, {source}) => name === "id" ? BigInt(source) : value);
console.log(exact.id);
// end::reviver[]
