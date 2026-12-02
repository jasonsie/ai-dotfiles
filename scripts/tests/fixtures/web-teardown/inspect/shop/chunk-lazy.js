// owner: jane@secret-inspect.example
const jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJTRUNSRVQifQ.SECRETSIGNATURE00";
const opaque = "Zk9xQ2pT4vBn7LsD1aHe3WmR8uYcF6gJ";
export default function load(jar) {
  jar.setItem("access_token", "SECRET-INSPECT-STORED");
  return fetch("/api/items?token=SECRET-INSPECT-QUERY&page=2");
}
