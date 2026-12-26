# CM language

CM scripts are UTF-8 `.cm` files with LF newlines. Capabilities are deny-all
by default and declared with one `@cap(...)` pragma.

```text
@cap(fs_write=["./out"], llm=true, store=true)
flow main {
  fs.write_text("./out/report.txt", "ok")
}
```

Types are `int`, `float`, `str`, `bool`, `void`, `any`, `list[T]`,
`map[str, T]`, `option[T]`, and declared records. Conditions require `bool`.

Builtin modules: `sys`, `fs`, `net`, `llm`, `jobs`, `time`, `json`, `notify`,
`store`, `env`, `str`, and `math`.

Capabilities map to `CM-E401` filesystem/store, `CM-E402` network,
`CM-E403` LLM, `CM-E404` exec, `CM-E405` environment, and `CM-E406` browser.
Runtime errors are `CM-E5xx`, limits are `CM-E6xx`, and sandbox failures are
`CM-E7xx`.

Diagnostics use `path:line:column: error[CM-E4xx]: message` with a caret line.
See `docs/security.md` for enforcement behavior.
