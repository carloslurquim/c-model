# Python scripting pivot design
## 1. Summary
`cmodel` becomes the importable library; `cml` stays the binary command.
Python 3 replaces CM as the primary scripting language. Library mode runs plain Python with opt-in `@cap`; runner mode executes sandboxed `.py` scripts.
CM moves to an internal archive in 0.2.

## 2. Current pipeline map
| Concern | Current module |
| --- | --- |
| Lexer | `src/cml/dsl/lexer.py` |
| Parser | `src/cml/dsl/parser.py` |
| Typecheck | `src/cml/dsl/typesys.py` |
| AST | `src/cml/dsl/ast.py` |
| Interpreter | `src/cml/dsl/interpreter.py` |
| Capability check | `src/cml/sandbox/policy.py` and `src/cml/dsl/builtins/__init__.py` |
| Spawn | `src/cml/runtime/supervisor.py` and `src/cml/runtime/executor.py` |
| Audit | `src/cml/logging.py` and `src/cml/runtime/protocol.py` |
| Store | `src/cml/runtime/store.py` |
| Scheduler | `src/cml/runtime/scheduler.py` |
| TUI | `src/cml/tui/app.py` |
| CLI | `src/cml/cli/parser.py` and `src/cml/cli/dispatch.py` |

## 3. Two-mode execution model
| Dimension | Library mode | Runner mode |
| --- | --- | --- |
| Entry | `import cmodel` | `cml run script.py` |
| Sandbox | None | Child process with rlimits and audit log |
| Caps | Opt-in; unguarded when absent | Required on called function or enclosing frame |
| Env | Process environment unchanged | Restricted child environment |
| Imports | Any Python import available to the host | Stdlib and `cmodel` only |
| Audit | None by default | Hash, caps, enforcement, exit |

## 4. Public API signature sheet
```text
fs.read_text(path: str | Path) -> str
fs.write_text(path: str | Path, text: str) -> None
fs.exists(path: str | Path) -> bool
fs.mkdir_p(path: str | Path) -> Path
llm.ask(prompt: str, *, model: str | None = None, think: bool | None = None, keep_alive: str | None = None, num_predict: int | None = None, num_ctx: int | None = None, temperature: float | None = None) -> str
llm.chat(messages: list[dict[str, str]], *, model: str | None = None) -> Chat
llm.stream(prompt: str, *, model: str | None = None) -> Iterator[str]
llm.models() -> list[str]
llm.pull(model: str) -> None
llm.show(model: str) -> dict[str, object]
net.get(url: str, *, headers: dict[str, str] | None = None, timeout_s: float | None = None) -> str
net.post_json(url: str, payload: dict[str, object], *, headers: dict[str, str] | None = None, timeout_s: float | None = None) -> dict[str, object]
sys.cpu_percent(interval_s: float | None = None) -> float
sys.memory_percent() -> float
sys.exec(argv: list[str], *, timeout_s: float | None = None) -> int
store.get(key: str) -> object | None
store.set(key: str, value: object) -> None
store.delete(key: str) -> bool
jobs.spawn(path: str | Path, *, args: list[str] | None = None, timeout_s: float | None = None) -> str
jobs.wait(run_id: str) -> dict[str, object]
time.now_iso() -> str
time.sleep_ms(ms: int) -> None
notify.send(title: str, message: str) -> None
config.get(key: str, default: object | None = None) -> object | None
config.set(key: str, value: object) -> None
config.path() -> Path
sandbox.available() -> bool
sandbox.run(argv: list[str], *, caps: dict[str, object] | None = None, timeout_s: float | None = None) -> dict[str, object]
cap(**capabilities: object) -> Callable[[Callable[P, R]], Callable[P, R]]
Chat(messages: list[dict[str, str]] | None = None, *, model: str | None = None)
Chat.send(prompt: str) -> str
Chat.stream(prompt: str) -> Iterator[str]
```
`llm` uses the internal `LLMProvider` protocol. 0.2 ships only `OllamaProvider`; these signatures stay fixed if another provider is added later.
Defaults: `qwen3:1.7b`, `think=False`, `keep_alive="30m"`, `num_predict=250`, `num_ctx=4096`, `temperature=0.3`. Overrides come from arguments, `cmodel.config`, or `CMODEL_*` environment variables.

## 5. `@cap` semantics
`cap` stores declared capabilities in a contextvar for its call scope, including functions called from that scope. Nested declarations narrow the active set. Builtins check the contextvar on each call.
No active declaration is unguarded in library mode. In runner mode it fails closed with `CM-E706`.
```text
context _CAPS: CapabilitySet | None = None
context _RUNNER: bool = False

def read_text(path):
    caps = _CAPS.get()
    if caps is None:
        if _RUNNER.get():
            raise CModelError("CM-E706", "missing @cap")
        return native_read_text(path)
    root = resolve(path)
    if not caps.allows_fs_read(root):
        raise CModelError("CM-E401", "fs read denied")
    return native_read_text(root)

@cap(fs_read=["./data"])
def load():
    return read_text("./data/input.txt")
```

## 6. Error taxonomy
| Class | Carry over | New | Dropped |
| --- | --- | --- | --- |
| Capability | CM-E401 fs, CM-E402 net, CM-E403 llm, CM-E404 exec | CM-E405 env, CM-E406 notify, CM-E407 store | CM-E4xx browser |
| Runtime | CM-E501 to CM-E505 | CM-E506 provider | none |
| Limits | CM-E601 wall, CM-E602 kill, CM-E603 output, CM-E604 memory | CM-E605 child limit | CM-E605 step count |
| Sandbox | CM-E701 to CM-E703 | CM-E706 missing `@cap`, CM-E707 import denied, CM-E708 unsupported suffix | none |
| Language | none | none | CM-E101 to CM-E399 |
CM-E706 is the clear runner error when no declaration reaches a guarded call. CM-E708 points to `.internal/experimental/cm/`.

## 7. Runner changes
Parent, in order:
1. Reject non-`.py` paths with CM-E708 and the archive location.
2. Hash the script and emit `run_start` to the existing audit log.
3. Build a `ScriptRequest` with limits, config, state DB, and runner flag.
4. Submit it through `runtime.supervisor.Supervisor`.
5. Emit `run_end` with error code and metrics; return the mapped exit code.

Child, in order:
1. Apply existing rlimits, `no_new_privs`, Landlock, and seccomp fallback.
2. Install the stdlib and `cmodel` import gate; deny others with CM-E707.
3. Set the runner context flag.
4. Execute with `runpy.run_path(script, run_name="__main__")`; no forced entrypoint.
5. Stream existing `Hello`, `Caps`, `Call`, `Result`, `Log`, `Progress`, `Cancel`, `Done`, and `Error` messages over newline-delimited IPC.
6. Decorators set the capability contextvar during their call scope.

## 8. Archive plan for `.cm`
| Current path | Action |
| --- | --- |
| `src/cml/dsl/ast.py`, `diagnostics.py`, `interpreter.py`, `lexer.py`, `parser.py`, `runtime_values.py`, `tokens.py`, `typesys.py`, `builtins/*.py`, `__init__.py` | Move to `.internal/experimental/cm/dsl/` |
| `src/cml/cli/commands/repl.py` | Move to `.internal/experimental/cm/commands/` |
| `src/cml/dsl/builtins/browser_mod.py` | Move to `.internal/experimental/cm/dsl/builtins/` |
| `docs/CM_LANGUAGE.md` | Move to `.internal/experimental/cm/docs/` |
| `tests/test_dsl_parser.py`, `tests/test_dsl_runtime.py` | Move to `.internal/experimental/cm/tests/` |
| `examples/system_report.cm` | Replace with `examples/system_report.py` |
| `examples/ai_summarize.cm`, `examples/scheduled_backup.cm` | Replace with matching `.py` files |
| `examples/browser_screenshot.cm` | Archive; no 0.2 replacement |
Remove CM imports from `src/cml/cli/commands/run.py` and every `.cm` reference under `src/cml/`. The wheel, dist, and CI exclude the archive.

## 9. Module-by-module change estimate
| Directory | Estimate |
| --- | --- |
| `src/cml` | Large change |
| `tests` | Small change |
| `docs` | Small change |
| `examples` | Small change |
| `scripts` | Small change |
| `.github` | Unchanged |
| `.internal` | Large change |
| `qa` | Unchanged |

## 10. Test plan
| Test file | Action |
| --- | --- |
| `test_cli.py` | Trim `.cm` run cases; add `.py` run errors |
| `test_config.py` | Keep; add `CMODEL_*` override |
| `test_llm_client.py` | Keep; add `llm.ask` default check |
| `test_sandbox.py` | Keep; add missing `@cap` and import denial |
| `test_scheduler_store.py` | Keep |
| `test_tui_smoke.py` | Keep |
| `test_dsl_parser.py` | Archive |
| `test_dsl_runtime.py` | Archive |
| `test_python_scripts.py` | Add: library/runner modes, `@cap`, top-to-bottom execution, `.cm` rejection, import gate, audit |

## 11. Non-goals for 0.2
- No CM compatibility layer in the package.
- No provider beyond Ollama.
- No plugin system, remote tools, or agent loop.
- No `--allow-deps`.
- No binary name, license, or author change.
- No sandbox removal.
- No typechecker or parser for Python.
- No forced script entrypoint.

## 12. Migration example
CM:
```text
@cap(fs_write=["./out"], llm=true, store=true)
type Report = { cpu: float, ram: float, verdict: str }
flow morning_check {
  let cpu: float = sys.cpu_percent(0.3)
  let ram: float = sys.memory_percent()
  let verdict: str = if cpu > 85.0 { "hot" } else { "ok" }
  if verdict == "hot" { notify.send("CPU", verdict) }
  fs.write_text("./out/report.txt", verdict)
  store.set("last_cpu", verdict)
}
```
Python:
```python
from cmodel import cap, fs, notify, store, sys

@cap(fs_write=["./out"], store=True)
def morning_check() -> None:
    cpu = sys.cpu_percent(0.3)
    ram = sys.memory_percent()
    verdict = "hot" if cpu > 85.0 else "ok"
    if verdict == "hot":
        notify.send("CPU", verdict)
    fs.write_text("./out/report.txt", f"{cpu:.1f},{ram:.1f},{verdict}")
    store.set("last_cpu", f"{cpu:.1f}")

if __name__ == "__main__":
    morning_check()
```
