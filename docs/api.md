# API

The loopback API is optional. Set `[api] enabled = true` and run `cml serve`.

The server prints a bearer token and stores it with mode `0600`. Send
`Authorization: Bearer <token>` on every request. The API listens on
`127.0.0.1` by default.

Endpoints:

- `GET /v1/health` checks authentication and service health.
- `POST /v1/ask` accepts a prompt and returns JSON or an SSE stream.

This API is for local automation. Do not expose it through a public reverse
proxy without additional authentication.
