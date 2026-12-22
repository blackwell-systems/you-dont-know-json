// Follow the links of a paged collection.
// tag::pages[]
export async function* allProfiles(first, budget = 100) {
  let url = new URL(first);
  while (url !== null) {
    if (budget-- === 0) {
      throw new Error("too many pages");
    }
    const response = await fetch(url, {redirect: "error"});
    if (!response.ok) {
      throw new Error(`unexpected status ${response.status}`);
    }
    const {items, next} = await response.json();
    yield* items;
    const following = next === null ? null : new URL(next, url);
    if (following !== null && following.origin !== url.origin) {
      throw new Error("the next page is on another server");
    }
    url = following;
  }
}
// end::pages[]
