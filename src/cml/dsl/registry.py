"""Single declaration of CM builtin names, capabilities, and signatures."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BuiltinSpec:
    """One builtin consumed by the parser, typechecker, and interpreter."""

    namespace: str
    name: str
    capability: str = ""
    min_args: int = 0
    max_args: int = 0
    returns: str = "any"

    @property
    def full_name(self) -> str:
        """Return the qualified builtin name."""
        return f"{self.namespace}.{self.name}"


REGISTRY: tuple[BuiltinSpec, ...] = (
    BuiltinSpec("sys", "cpu_percent", max_args=1, returns="float"),
    BuiltinSpec("sys", "memory_percent", returns="float"),
    BuiltinSpec("sys", "disk_usage", max_args=1),
    BuiltinSpec("sys", "loadavg", returns="list[float]"),
    BuiltinSpec("sys", "cpu_temp", returns="float"),
    BuiltinSpec("sys", "processes", max_args=1, returns="list[any]"),
    BuiltinSpec("sys", "exec", capability="exec", min_args=1, max_args=2),
    BuiltinSpec("fs", "read_text", capability="fs_read", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("fs", "exists", capability="fs_read", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec(
        "fs", "list_dir", capability="fs_read", min_args=1, max_args=1, returns="list[str]"
    ),
    BuiltinSpec("fs", "stat", capability="fs_read", min_args=1, max_args=1),
    BuiltinSpec("fs", "write_text", capability="fs_write", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("fs", "append_text", capability="fs_write", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("fs", "mkdir_p", capability="fs_write", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec("net", "get", capability="net", min_args=1, max_args=1),
    BuiltinSpec("net", "post_json", capability="net", min_args=2, max_args=2),
    BuiltinSpec("llm", "ask", capability="llm", min_args=1, max_args=3, returns="str"),
    BuiltinSpec("llm", "chat", capability="llm", min_args=1, max_args=3, returns="str"),
    BuiltinSpec("llm", "models", capability="llm", returns="list[str]"),
    BuiltinSpec("llm", "pull", capability="llm", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec("time", "now_unix", returns="int"),
    BuiltinSpec("time", "now_iso", returns="str"),
    BuiltinSpec("time", "sleep_ms", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec("json", "encode", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("json", "decode", min_args=1, max_args=1),
    BuiltinSpec("notify", "send", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("store", "get", capability="store", min_args=1, max_args=1),
    BuiltinSpec("store", "set", capability="store", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("store", "delete", capability="store", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec("env", "get", capability="env_read", min_args=1, max_args=1),
    BuiltinSpec("jobs", "spawn", min_args=1, max_args=2),
    BuiltinSpec("jobs", "await", min_args=1, max_args=1),
    BuiltinSpec("jobs", "gather", min_args=1, max_args=1, returns="list[any]"),
    BuiltinSpec("browser", "open", capability="browser", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("browser", "close", capability="browser", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec("browser", "goto", capability="browser", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("browser", "title", capability="browser", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("browser", "text", capability="browser", min_args=1, max_args=1, returns="str"),
    BuiltinSpec(
        "browser", "screenshot", capability="browser", min_args=2, max_args=2, returns="str"
    ),
    BuiltinSpec("browser", "click", capability="browser", min_args=2, max_args=2),
    BuiltinSpec("browser", "fill", capability="browser", min_args=3, max_args=3),
    BuiltinSpec("browser", "eval_js", capability="browser", min_args=2, max_args=2),
    BuiltinSpec("str", "len", min_args=1, max_args=1, returns="int"),
    BuiltinSpec("str", "split", min_args=1, max_args=2, returns="list[str]"),
    BuiltinSpec("str", "join", min_args=2, max_args=2, returns="str"),
    BuiltinSpec("str", "trim", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("str", "lower", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("str", "upper", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("str", "replace", min_args=3, max_args=3, returns="str"),
    BuiltinSpec("str", "contains", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("str", "starts_with", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("str", "ends_with", min_args=2, max_args=2, returns="bool"),
    BuiltinSpec("str", "format", min_args=1),
    BuiltinSpec("math", "min", min_args=1),
    BuiltinSpec("math", "max", min_args=1),
    BuiltinSpec("math", "abs", min_args=1, max_args=1),
    BuiltinSpec("math", "round", min_args=1, max_args=2, returns="int"),
    BuiltinSpec("math", "floor", min_args=1, max_args=1, returns="int"),
    BuiltinSpec("math", "ceil", min_args=1, max_args=1, returns="int"),
    BuiltinSpec("math", "clamp", min_args=3, max_args=3),
    BuiltinSpec("global", "or_else", min_args=1, max_args=2),
    BuiltinSpec("global", "len", min_args=1, max_args=1, returns="int"),
    BuiltinSpec("global", "str", min_args=1, max_args=1, returns="str"),
    BuiltinSpec("global", "int", min_args=1, max_args=1, returns="int"),
    BuiltinSpec("global", "float", min_args=1, max_args=1, returns="float"),
    BuiltinSpec("global", "bool", min_args=1, max_args=1, returns="bool"),
    BuiltinSpec("global", "min", min_args=1),
    BuiltinSpec("global", "max", min_args=1),
    BuiltinSpec("global", "abs", min_args=1, max_args=1),
    BuiltinSpec("global", "round", min_args=1, max_args=2, returns="int"),
    BuiltinSpec("global", "floor", min_args=1, max_args=1, returns="int"),
    BuiltinSpec("global", "ceil", min_args=1, max_args=1, returns="int"),
)

BY_NAME = {spec.full_name: spec for spec in REGISTRY}
NAMESPACES = frozenset(spec.namespace for spec in REGISTRY) - {"global"}
GLOBALS = frozenset(spec.name for spec in REGISTRY if spec.namespace == "global")
