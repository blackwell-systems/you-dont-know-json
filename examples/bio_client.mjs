// Read and change one biography without losing another person's edit.
// tag::pause[]
const pause = ms => new Promise(done => setTimeout(done, ms));
// end::pause[]

// tag::read[]
export async function readBio(url, token) {
  const response = await fetch(url, {
    headers: {Authorization: `Bearer ${token}`}
  });
  if (!response.ok) {
    throw new Error(`unexpected status ${response.status}`);
  }
  const tag = response.headers.get("ETag");
  if (!tag) {
    throw new Error("no ETag that this code may read");
  }
  const {bio} = await response.json();
  return {bio, tag};
}
// end::read[]

// tag::save[]
export async function saveBio(url, token, bio, tag, wait = pause) {
  const request = {
    method: "PUT",
    headers: {Authorization: `Bearer ${token}`,
              "Content-Type": "application/json", "If-Match": tag},
    body: JSON.stringify({bio})
  };
  for (let attempt = 1; ; attempt += 1) {
    const response = await fetch(url, request);
    if (response.status === 204) {
      return {saved: true};
    }
    if (response.status === 401) {
      return {saved: false, reason: "sign-in"};
    }
    if (response.status === 412) {
      return {saved: false, reason: "changed"};
    }
    if (response.status === 422) {
      return {saved: false, reason: "invalid",
              errors: await fieldErrors(response)};
    }
    const seconds = Number(response.headers.get("Retry-After"));
    if (response.status !== 429 || attempt === 3
        || !(seconds > 0 && seconds <= 30)) {
      throw new Error(`unexpected status ${response.status}`);
    }
    await wait(seconds * 1000);
  }
}
// end::save[]

// tag::problem[]
async function fieldErrors(response) {
  const type = response.headers.get("Content-Type") ?? "";
  if (!type.startsWith("application/problem+json")) {
    return [];
  }
  const problem = await response.json().catch(() => null);
  return Array.isArray(problem?.errors) ? problem.errors : [];
}
// end::problem[]
