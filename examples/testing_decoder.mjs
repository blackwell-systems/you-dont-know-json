// One selected local Node observation; input must be one complete JSON text.
let input = '';
for await (const chunk of process.stdin) input += chunk;
try {
  process.stdout.write(JSON.stringify({ok: true, value: JSON.parse(input)}));
} catch {
  process.stdout.write(JSON.stringify({ok: false}));
}
