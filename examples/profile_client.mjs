// The mobile app's side of the agreement.
// tag::client[]
export async function fetchUsername(base, id) {
  const response = await fetch(`${base}/v1/users/${id}`, {
    headers: {Accept: "application/json"}
  });
  if (response.status === 404) {
    return undefined;
  }
  if (!response.ok) {
    throw new Error(`unexpected status ${response.status}`);
  }
  const profile = await response.json();
  if (profile.id !== id || typeof profile.username !== "string") {
    throw new Error("the profile lacks what this app needs");
  }
  return profile.username;
}
// end::client[]
