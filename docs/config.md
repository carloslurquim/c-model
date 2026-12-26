# Configuration

C-Model reads defaults, then a TOML file, then `CML_*` environment variables,
then `CMODEL_*` environment variables, and finally CLI flags. `cml config path`
prints the active file, `cml config show` prints the defaults, and
`cml config edit` opens the active file in `$EDITOR`. The `path` and `show`
actions do not create files; `edit` changes persistent configuration.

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

Use uppercase section and key names for environment variables, such as
`CMODEL_OLLAMA_HOST` and `CMODEL_CORE_NUM_PREDICT`. For the same setting,
`CMODEL_*` takes precedence over `CML_*`, which takes precedence over TOML.
Invalid keys and values are reported as `CML-CFG-*` errors with a suggestion
when a close key exists.

The explicit `cml sandbox` command resolves strictness in this order: CLI flag,
environment, TOML, then default. Python scripts run by `cml run` and the
scheduler always require active Landlock enforcement.

The `agent_loop`, `python_plugins`, `remote_tools`, `browser`, `jobs`, and `api`
experiment flags are off by default. Use `cml config edit` to change persistent
settings, or edit the file printed by `cml config path`.
