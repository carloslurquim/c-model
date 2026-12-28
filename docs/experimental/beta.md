# Beta diagnostics

`cml beta inspect` reports version, platform, sandbox status, experiment names,
and the active configuration path. It never reports token values.

The command is Beta and gated. Enable it explicitly:

```sh
cml experiments enable beta
cml beta inspect
cml --json beta inspect
```

The JSON envelope keeps the stable `ok`, `command`, `data`, `error`, and
`metrics` fields. Everything inside `data` is Beta and may change in a later
release. Do not build automation that depends on those inner keys yet.

Library users can call `cmodel.beta.inspect_environment()` directly, but the
same stability warning applies. The function is side-effect free and uses only
the standard library plus existing C-Model modules.
