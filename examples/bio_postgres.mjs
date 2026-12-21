// Change one member of a stored profile from Node.js.
// Uses the PGHOST, PGPORT, PGUSER and PGPASSWORD variables.
// tag::connect[]
import pg from "pg";

const client = new pg.Client();
await client.connect();
// end::connect[]

// tag::update[]
export async function updateBio(client, id, revision, bio) {
  const {rowCount} = await client.query(
    `UPDATE accounts
     SET profile = jsonb_set(profile, '{bio}', $3::jsonb),
         revision = revision + 1
     WHERE id = $1 AND revision = $2`,
    [id, revision, JSON.stringify(bio)]);
  return rowCount === 1;
}
// end::update[]

// tag::prepare[]
await client.query(`
  CREATE TEMP TABLE accounts (
    id text PRIMARY KEY, revision bigint NOT NULL DEFAULT 0,
    profile jsonb NOT NULL)`);
await client.query(`INSERT INTO accounts(id, profile)
  VALUES ('user-a', '{"bio":"Hi","followers":9007199254740993}')`);
// end::prepare[]

// tag::demo[]
console.log("first:", await updateBio(client, "user-a", 0, null));
console.log("stale:", await updateBio(client, "user-a", 0, "Late"));

const {rows: [row]} = await client.query(
  "SELECT revision, profile FROM accounts WHERE id = 'user-a'");
console.log("read:", row);

const wrong = `UPDATE accounts
  SET profile = jsonb_set(profile, $1, $2::jsonb)`;
for (const [path, value] of [["{bio}", null], ["{skills}", ["Go"]]]) {
  try {
    await client.query(wrong, [path, value]);
  } catch (error) {
    console.log(`without stringify: ${error.message}`);
  }
}
// end::demo[]
await client.end();
