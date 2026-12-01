# API

How the pages talk to their servers: which API styles, which endpoints and operations, what the
requests and responses look like, and the conventions behind them. Every body, variable set,
input and message in the evidence is cut to its shape: keys and types, never values.

## The evidence

- `style`: each style present (REST, GraphQL, tRPC, gRPC-web, WebSocket, server-sent events),
  with its call count and hosts.
- `endpoint`: a REST endpoint, as method and path with ids, UUIDs, hashes and long tokens as
  `{id}`, `{uuid}`, `{hash}`, `{token}`; the host shows when it is not the page's. Its value is
  the response shape; flags give the calls, statuses, query parameter names, pagination style
  and request-body shape.
- `error-shape`: the body shape of each error status an endpoint returned, flagged when it is
  RFC 9457 problem details (`application/problem+json`).
- `convention`: versioning (path, header, query, media type), pagination (page number, offset,
  cursor, link header), path naming and field naming, from the site's own REST calls only.
- `graphql-operation`: each operation by name, with its type (query, mutation, subscription,
  or persisted when only a hash was sent), the variables' and data's shapes, the persisted-query
  hash's first 12 characters, and whether it came in a batch or returned errors.
- `trpc-procedure`: each procedure, query or mutation, batched or not, with input and output shapes.
- `grpc-web-method`: each service and method.
- `websocket`: each connection the page recorder saw (the HAR holds none), what speaks over it
  (GraphQL over WebSocket, Socket.IO, Phoenix, SignalR, Action Cable, Pusher, Ably), message
  counts each way and up to four message shapes.
- `event-stream`: each server-sent event stream, its event types with counts and data shapes.
- `telemetry`: analytics, error and speed beacons by host, kept apart from the API.
- `schema` (extra checks only): what one standard introspection request to each GraphQL endpoint
  returned: the schema in brief (types by kind, query, mutation and subscription fields), or
  `introspection off` with the server's reason. A refusal is a finding: say introspection is off
  and leave it there.
- `api-docs` (extra checks only): how many common API-doc addresses were tried and each document
  found (OpenAPI or Swagger, title, version, path count) or documentation page; link the ones
  found, as public addresses.
- `api-path`: addresses found in the served code (see "Code-level questions" in the skill),
  which include calls the run never triggered.

## The OpenAPI file

`analyze` runs har-to-openapi on a redacted copy of the REST, GraphQL and tRPC calls and writes
`openapi.yaml` beside the report, with sample counts and no examples. In the copy every query
value, body value and credential header is a stand-in of its type and format, so schemas and
formats survive and no value does. Link it from the report's appendix. It holds only what the
run triggered: endpoints behind other journeys are missing, and parameters seen once may be
marked required.

## Reading it

- **The style first:** REST with versioned paths, one GraphQL endpoint with named operations, a
  tRPC router, or a mix; say which serves the pages and which serves live data.
- **Where it runs:** the hosts say whether the API is the site's own (same site or an `api.`
  subdomain), a backend-as-a-service, or a third party's (search, payments, CMS).
- **Conventions:** naming, versioning, pagination and error shapes show how disciplined the API
  is; a mix of styles suggests several teams or a migration.
- **Live data:** WebSocket and event streams show what updates without a reload; name the
  protocol and what the messages carry by their shapes.
- A diagram helps when several services meet: a Mermaid flowchart of the page, its API hosts
  and the live connections.

## The verdict

One line naming the style, the host and what stands out, for example "REST under
api.shop.example/v1 with page-number pagination; GraphQL for the cart; live prices over a
GraphQL WebSocket".
