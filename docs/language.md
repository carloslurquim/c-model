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

Builtin names, capabilities, arity, and return types come from one registry in
`cml.dsl.registry`. The parser, typechecker, and interpreter use that registry.
Namespaces: `sys`, `fs`, `net`, `llm`, `jobs`, `time`, `json`, `notify`,
`store`, `env`, `browser`, `str`, and `math`.

The `jobs.spawn` builtin is experimental. Set `[experiments] jobs = true` and
treat spawned callbacks as sequential until a later release.

`browser` builtins are experimental. Set `[experiments] browser = true`.
`browser.eval_js` also requires `allow_js = true` in the `@cap` pragma.

## Error codes

| Code | Meaning |
| --- | --- |
| CM-E201 | Invalid schedule expression |
| CM-E301 | Unknown name, namespace, or builtin |
| CM-E302 | Type mismatch |
| CM-E303 | Missing or undeclared record field |
| CM-E304 | Wrong argument count |
| CM-E401 | Filesystem capability denied |
| CM-E402 | Network capability denied |
| CM-E403 | LLM capability denied |
| CM-E404 | Exec capability denied |
| CM-E405 | Environment capability denied |
| CM-E406 | Browser capability denied |
| CM-E501 | Runtime failure |
| CM-E502 | Invalid runtime value |
| CM-E504 | Builtin or external call failed |
| CM-E505 | Subprocess failure |
| CM-E601 | Step limit reached |
| CM-E602 | Wall or sleep limit reached |
| CM-E603 | Output limit reached |
| CM-E604 | Output or rate limit reached |
| CM-E605 | LLM call budget exceeded |
| CM-E701 | Sandbox environment error |
| CM-E702 | Sandbox policy rejection in strict mode |
| CM-E703 | Child IPC error |
| CM-E704 | `no_new_privs` could not be set |
| CM-E705 | Scheduled script changed after registration |
| CM-E706 | Runtime integrity failure |
| CML-E010 | Feature gated behind an experiment flag |

Diagnostics use `path:line:column: error[CM-E4xx]: message` with a caret line.
See `docs/security.md` for enforcement behavior.
