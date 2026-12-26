# Configuration

C-Model reads defaults, then a TOML file, then `CMODEL_*`/`CML_*` environment variables,
then CLI flags. The config path is printed by `cml config path`. Defaults are
printed by `cml config show`. Read-only config commands do not create files.

Minimal example:

```toml
[core]
model = "qwen3:1.7b"
timeout_s = 120

[ollama]
host = "http://127.0.0.1:11434"

[limits]
max_wall_ms = 60000
```

Full example:

```toml
[core]
model = "qwen3:1.7b"
think = false
keep_alive = "30m"
num_predict = 250
num_ctx = 4096
temperature = 0.3
timeout_s = 120

[ollama]
host = "http://127.0.0.1:11434"

[limits]
max_steps = 2000000
max_wall_ms = 60000
max_memory_mb = 256
max_output_bytes = 1048576
max_llm_calls = 8
max_spawned_jobs = 4

[sandbox]
strict = false
landlock = "auto"

[api]
enabled = false
host = "127.0.0.1"
port = 8787

[experiments]
agent_loop = false
python_plugins = false
remote_tools = false
browser = false
jobs = false
api = false
```

Environment variables use uppercase section keys, such as `CMODEL_OLLAMA_HOST`
and `CMODEL_CORE_NUM_PREDICT`. `CMODEL_*` takes precedence over `CML_*`, then TOML.
Invalid keys and values are
reported as `CML-CFG-*` errors with a suggestion when a close key exists.

Strict sandbox mode uses one precedence order: `run --strict-sandbox`, then
`CML_SANDBOX_STRICT`, then `[sandbox] strict`, then `false`. The `browser`,
`jobs`, and `api` experiment flags are off by default.
