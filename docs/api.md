# API

The loopback HTTP API is experimental and disabled by default. It is intended for
local automation on the same machine, not as a public service.

## Current status

| Surface | Status | Behavior |
| --- | --- | --- |
| `GET /v1/health` | Implemented | Returns server readiness and package version. |
| `POST /v1/ask` with `stream: true` | Placeholder | Returns `data: {"delta":"ok"}` and `[DONE]`; it does not call Ollama. |
| `POST /v1/ask` with `stream: false` | Unavailable | Returns 501 and `CML-API-501`. |
| `GET /v1/models` | Placeholder | Returns an empty list, not installed models. |
| `GET /v1/tasks*` | Placeholder | Returns an empty list, not stored tasks. |

Do not use the API for model answers, model discovery, or task automation yet.

## Enable the server

Two flags are required: the `api` experiment and `[api] enabled`. Edit the file
printed by `cml config path`:

```toml
[experiments]
api = true

[api]
enabled = true
host = "127.0.0.1"
port = 8787
```

Start the server:

```sh
cml serve
cml serve --port 8790
cml serve --socket /tmp/cml-api.sock
```

The host must be `127.0.0.1`, `::1`, or a UNIX socket path. Other TCP hosts are
rejected with `CML-CFG-003`. The server prints the generated bearer token on
startup. Keep that token private; it grants access to every implemented route.
Press Ctrl+C to stop the server.

## Authentication and framing

Every request requires this header:

```http
Authorization: Bearer <token>
```

The token is stored in `$XDG_CONFIG_HOME/cml/api.token` (or
`~/.config/cml/api.token`) with mode `0600`; its parent directory is `0700`.
Existing token files with group or world permissions are corrected on startup.
The comparison uses `hmac.compare_digest`.

The server accepts one HTTP/1.1 request per connection and closes it after the
response. Requests are limited as follows:

- Headers: 16 KiB total before `\r\n\r\n`.
- Body: 512 KiB, checked from `Content-Length` before reading.
- Header/body read timeout: 5 seconds.
- Oversized, malformed, or timed-out requests return `400 Bad Request`.

Unknown methods and paths return `404` with `CML-API-404`; unauthenticated
requests return `401` with `CML-API-401`.

## Routes

### `GET /v1/health`

```sh
curl -H "Authorization: Bearer $CML_API_TOKEN" \
  http://127.0.0.1:8787/v1/health
```

```json
{"ok":true,"version":"0.3.0"}
```

### `GET /v1/models`

```sh
curl -H "Authorization: Bearer $CML_API_TOKEN" \
  http://127.0.0.1:8787/v1/models
```

```json
{"ok":true,"models":[]}
```

This is a placeholder response.

### `POST /v1/ask`

The request body must be JSON with a string `prompt`. `stream` defaults to
`true`; invalid JSON and missing or non-string prompts return `400`.

```sh
curl -N -H "Authorization: Bearer $CML_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"hello","stream":true}' \
  http://127.0.0.1:8787/v1/ask
```

The current streaming response is:

```text
data: {"delta":"ok"}

data: [DONE]

```

The response is buffered, not emitted incrementally, and its content is a
placeholder. Non-streaming requests return:

```json
{"ok":false,"error":{"code":"CML-API-501"}}
```

### `GET /v1/tasks`

`GET /v1/tasks` and paths starting with `/v1/tasks` return
`{"ok":true,"tasks":[]}`. No task data is loaded.

## UNIX socket

Use `--socket PATH` to avoid a TCP listener. The socket is created with the
process umask; place it in a private directory when used:

```sh
curl --unix-socket /tmp/cml-api.sock \
  -H "Authorization: Bearer $CML_API_TOKEN" \
  http://localhost/v1/health
```

## Security considerations

- Keep the server on loopback or a private UNIX socket.
- Do not log or paste the bearer token.
- The API does not implement rate limiting or per-route authorization.
- Hostname-level access control is not implemented.
- Trait of trust: clients able to read the token can use every implemented route.
- Experimental placeholder responses must not be treated as model or task data.

## Known limitations

- No non-streaming `ask` implementation.
- No real model or task integration.
- No CORS, request IDs, retries, version negotiation, or incremental SSE.
- `target.startswith("/v1/tasks")` also accepts unrelated suffixes such as
  `/v1/tasks-extra`; this behavior is preserved until the API is redesigned.

See [Troubleshooting](troubleshooting.md) for the experiment flags and
[Configuration](config.md) for environment and TOML precedence.
