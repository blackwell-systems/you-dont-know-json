import { pathToFileURL } from "node:url";

// tag::numeric-boundary[]
export function identifiers() {
    const numeric = JSON.parse('{"id":9007199254740993}');
    const textual = JSON.parse('{"id":"9007199254740993"}');
    return [numeric.id, textual.id];
}
// end::numeric-boundary[]

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    const [numeric, textual] = identifiers();
    console.log("JavaScript number:", numeric);
    console.log("JavaScript string:", textual);
}
