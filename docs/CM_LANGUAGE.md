# CM language reference

CM scripts are UTF-8 `.cm` files with LF newlines and a 512 KiB size limit.
Capabilities are deny-all by default and declared with one `@cap(...)` pragma.

## Grammar

The authoritative grammar is in the v2.0 specification. Implemented forms:

```text
program        = { pragma | item } EOF
item           = type_decl | task_decl | flow_decl | schedule_decl | const_decl
stmt           = let_stmt | assign_stmt | if_stmt | while_stmt | for_stmt
               | return_stmt | break_stmt | continue_stmt | try_stmt | expr_stmt
expr           = or_expr
```

Types are `int`, `float`, `str`, `bool`, `void`, `any`, `list[T]`,
`map[str, T]`, `option[T]`, and declared records. Conditions require `bool`.

## Capabilities

| Capability | Grants | Error |
| --- | --- | --- |
| `fs_read` | `fs.read_text`, `exists`, `list_dir`, `stat` | CM-E401 |
| `fs_write` | `fs.write_text`, `append_text`, `mkdir_p` | CM-E401 |
| `net` | `net.get`, `net.post_json` | CM-E402 |
| `llm` | `llm.*` | CM-E403 |
| `exec` | `sys.exec` | CM-E404 |
| `env_read` | `env.get` for listed names | CM-E405 |
| `browser` | `browser.*` | CM-E406 |
| `store` | `store.get`, `set`, `delete` | CM-E401 |

## Builtins

- `sys`: `cpu_percent`, `memory_percent`, `disk_usage`, `loadavg`, `cpu_temp`,
  `processes`, `exec`.
- `fs`: `read_text`, `write_text`, `append_text`, `exists`, `list_dir`, `stat`, `mkdir_p`.
- `net`: `get`, `post_json`.
- `llm`: `ask`, `chat`, `models`, `pull`.
- `jobs`: `spawn`, `await`, `gather`.
- `time`: `now_unix`, `now_iso`, `sleep_ms`.
- `json`: `encode`, `decode`.
- `notify`: `send`.
- `store`: `get`, `set`, `delete`.
- `env`: `get`.
- `str`: `len`, `split`, `join`, `trim`, `lower`, `upper`, `replace`,
  `contains`, `starts_with`, `ends_with`, `format`.
- `math`: `min`, `max`, `abs`, `round`, `floor`, `ceil`, `clamp`.
- Globals: `or_else`, `len`, `str`, `int`, `float`, `bool`, `min`, `max`,
  `abs`, `round`, `floor`, `ceil`.

## Errors and limits

Error codes follow the ranges below. Defaults are 2,000,000 steps, 60,000 ms
wall time, 256 MB memory, 1 MiB output, 8 LLM calls, and 4 spawned jobs.

| Range | Meaning | Example |
| --- | --- | --- |
| CM-E1xx | lexical | unterminated string |
| CM-E2xx | parse | expected token |
| CM-E3xx | type | unknown name, wrong arity |
| CM-E4xx | capability | undeclared filesystem or network access |
| CM-E5xx | runtime | missing model, invalid value |
| CM-E6xx | limits | step or wall-time limit reached |
| CM-E7xx | sandbox | strict mode with degraded enforcement |

Diagnostics use `path:line:column: error[CM-E4xx]: message` with a caret line.
