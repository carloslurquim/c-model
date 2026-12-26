# Python scripting

`cmodel` is the importable Python 3 library. `cml` remains the CLI and runs
Python scripts in a sandboxed child. CM is archived in
`.internal/experimental/cm/` in the development workspace and is not part of
the default package or public clone.

## Library mode

```python
from cmodel import cap, fs, llm, sys

print(sys.cpu_percent())
fs.write_text("out/report.txt", "ok")

@cap(fs_read=["out"], llm=True)
def summarize() -> str:
    return llm.ask(f"Summarize: {fs.read_text('out/report.txt')}")
```

Library calls are unguarded without an active `@cap`. A declaration opts into
checks for its dynamic call scope; nested declarations narrow permissions and
restore the outer scope on exit. Async functions are supported.

## Runner mode

```sh
cml run examples/system_report.py
```

Scripts execute top-to-bottom with `__name__ == "__main__"`. Only stdlib and
`cmodel` imports are allowed. Every guarded library call must be inside a
`@cap` scope; missing declarations fail with CM-E706. The child has a
restricted environment, resource limits, audit records, and the configured
Landlock/seccomp enforcement.

Declarations must be static literals so the parent can build a kernel policy
before execution. Nested scopes can only narrow parent permissions. Runner
execution fails with CM-E702 when active Landlock enforcement is unavailable;
stdlib and private `cmodel` imports are not claimed to be safe on their own.
Use library mode for trusted application code that needs unrestricted Python.

```python
from cmodel import cap, fs

@cap(fs_write=["out"])
def main() -> None:
    fs.write_text("out/report.txt", "ok")

if __name__ == "__main__":
    main()
```

## Public API

```text
fs.read_text(path: str | Path) -> str
fs.write_text(path: str | Path, text: str) -> None
fs.exists(path: str | Path) -> bool
fs.mkdir_p(path: str | Path) -> Path
llm.ask(prompt: str, *, model=None, think=None, keep_alive=None, num_predict=None, num_ctx=None, temperature=None) -> str
llm.chat(messages: list[dict[str, str]], *, model=None) -> Chat
llm.stream(prompt: str, *, model=None) -> Iterator[str]
llm.models() -> list[str]
llm.pull(model: str) -> None
llm.show(model: str) -> dict[str, object]
net.get(url: str, *, headers=None, timeout_s=None) -> str
net.post_json(url: str, payload: dict[str, object], *, headers=None, timeout_s=None) -> dict[str, object]
sys.cpu_percent(interval_s: float | None = None) -> float | None
sys.memory_percent() -> float | None
sys.exec(argv: list[str], *, timeout_s=None) -> int
store.get(key: str) -> object | None
store.set(key: str, value: object) -> None
store.delete(key: str) -> bool
jobs.spawn(path: str | Path, *, args=None, timeout_s=None) -> str
jobs.wait(run_id: str) -> dict[str, object]
time.now_iso() -> str
time.sleep_ms(ms: int) -> None
notify.send(title: str, message: str) -> None
config.get(key: str, default=None) -> object | None
config.set(key: str, value: object) -> None
config.path() -> Path
sandbox.available() -> bool
sandbox.run(argv: list[str], *, caps=None, timeout_s=None) -> dict[str, object]
cap(**capabilities: object)
Chat(messages=None, *, model=None)
Chat.send(prompt: str) -> str
Chat.stream(prompt: str) -> Iterator[str]
```

Ollama defaults are `qwen3:1.7b`, `think=False`, `keep_alive="30m"`,
`num_predict=250`, `num_ctx=4096`, and `temperature=0.3`. Arguments,
configuration, and `CMODEL_*` variables override them. Jobs are sequential
and experimental; no parallel execution is implied. It checks `exec`, requires
`[experiments] jobs = true`, runs through the supervised runner path, and is
blocked in runner mode.

Telemetry calls return `None` when host counters are unreadable, such as
`/proc` under active Landlock restrictions.

## Errors

CM-E401 filesystem, CM-E402 network, CM-E403 LLM, CM-E404 exec, CM-E405
environment, CM-E406 notify, and CM-E407 store denote capability denial.
CM-E706 means missing `@cap`; CM-E707 denies an import; CM-E708 identifies
legacy CM or an unsupported suffix. See [Security](security.md) for exits and
sandbox states and [Configuration](config.md) for model defaults and overrides.
