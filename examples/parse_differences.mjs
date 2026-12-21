// tag::differences[]
const texts = [
  '{"id":9007199254740993}',
  '{"amount":10,"amount":1000}',
  '{"rate":1.0}',
  '{"id":1,}'
];
for (const text of texts) {
  try {
    console.log(text, "->", JSON.stringify(JSON.parse(text)));
  } catch {
    console.log(text, "->", "refused");
  }
}
// end::differences[]
