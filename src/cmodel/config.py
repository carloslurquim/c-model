"""TOML and environment configuration loading with strict validation."""

from __future__ import annotations

import json
import os
import tomllib
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from .errors import ConfigError
from .paths import Paths, resolve_paths


@dataclass(frozen=True, slots=True)
class CoreConfig:
    """Fast-path model and terminal settings."""

    model: str = "qwen3:1.7b"
    think: bool = False
    keep_alive: str = "30m"
    num_predict: int = 250
    num_ctx: int = 4096
    temperature: float = 0.3
    system: str = "You are a precise Linux terminal assistant. Be concise."
    timeout_s: int = 120
    ascii: bool = False
    reduced_motion: bool = False
    typing_effect: bool = False


@dataclass(frozen=True, slots=True)
class OllamaConfig:
    """Ollama server settings."""

    host: str = "http://127.0.0.1:11434"


@dataclass(frozen=True, slots=True)
class PathConfig:
    """Configurable paths, kept as strings until resolved."""

    scripts: str = "~/.local/share/cml/scripts"
    plugins: str = "~/.local/share/cml/plugins"
    state: str = "~/.local/share/cml/state.db"
    log: str = "~/.local/share/cml/cml.log"


@dataclass(frozen=True, slots=True)
class LimitsConfig:
    """Execution limits applied to script runs."""

    max_steps: int = 2_000_000
    max_wall_ms: int = 60_000
    max_memory_mb: int = 256
    max_output_bytes: int = 1_048_576
    max_llm_calls: int = 8
    max_spawned_jobs: int = 4


@dataclass(frozen=True, slots=True)
class SandboxConfig:
    """Sandbox enforcement settings."""

    strict: bool = False
    landlock: str = "auto"
    env_passthrough: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ApiConfig:
    """Loopback API settings; the API is disabled by default."""

    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 8787


@dataclass(frozen=True, slots=True)
class ExperimentsConfig:
    """Explicitly gated experimental features."""

    agent_loop: bool = False
    python_plugins: bool = False
    remote_tools: bool = False
    browser: bool = False
    jobs: bool = False
    api: bool = False
    beta: bool = False


@dataclass(frozen=True, slots=True)
class Config:
    """Complete validated configuration."""

    core: CoreConfig
    ollama: OllamaConfig
    paths: PathConfig
    limits: LimitsConfig
    sandbox: SandboxConfig
    api: ApiConfig
    experiments: ExperimentsConfig
    config_path: Path | None = None


_DEFAULTS: dict[str, Any] = {
    "core": CoreConfig(),
    "ollama": OllamaConfig(),
    "paths": PathConfig(),
    "limits": LimitsConfig(),
    "sandbox": SandboxConfig(),
    "api": ApiConfig(),
    "experiments": ExperimentsConfig(),
}

_RANGES: dict[tuple[str, str], tuple[float, float | None]] = {
    ("core", "num_predict"): (1, None),
    ("core", "num_ctx"): (1, None),
    ("core", "temperature"): (0, 2),
    ("core", "timeout_s"): (1, None),
    ("limits", "max_steps"): (1, None),
    ("limits", "max_wall_ms"): (1000, None),
    ("limits", "max_memory_mb"): (1, None),
    ("limits", "max_output_bytes"): (1, None),
    ("limits", "max_llm_calls"): (1, None),
    ("limits", "max_spawned_jobs"): (1, None),
    ("api", "port"): (1, 65535),
}

_CHOICES: dict[tuple[str, str], tuple[str, ...]] = {
    ("sandbox", "landlock"): ("auto", "required", "off"),
    ("api", "host"): ("127.0.0.1", "::1"),
}


def _accepted(section: str, key: str, expected: type) -> str:
    """Describe accepted values for validation errors."""
    if (section, key) in _CHOICES:
        return ", ".join(_CHOICES[(section, key)])
    if (section, key) in _RANGES:
        low, high = _RANGES[(section, key)]
        bound = f"{low:g}" if high is None else f"{low:g}..{high:g}"
        return f"{expected.__name__} in {bound}"
    return expected.__name__


def _unknown(section: str, key: str) -> ConfigError:
    """Build an unknown-key error with a close-match suggestion."""
    full_key = f"{section}.{key}"
    names = [field.name for field in fields(_DEFAULTS[section])]
    matches = get_close_matches(key, names, n=1, cutoff=0.5)
    accepted = f"near match: {matches[0]}" if matches else ", ".join(names)
    return ConfigError(
        "CML-CFG-001",
        f"unknown config key {full_key}",
        key=full_key,
        accepted=accepted,
    )


def _validate(section: str, key: str, value: Any, expected: type) -> Any:
    """Validate one configuration value and return its final form."""
    if expected is bool:
        valid = isinstance(value, bool)
    elif expected is int:
        valid = isinstance(value, int) and not isinstance(value, bool)
    elif expected is float:
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif expected is str:
        valid = isinstance(value, str)
    elif expected is tuple:
        valid = isinstance(value, (list, tuple)) and all(
            isinstance(item, str) for item in value
        )
    else:
        valid = False
    if not valid:
        raise ConfigError(
            "CML-CFG-002",
            f"invalid value for {section}.{key}",
            key=f"{section}.{key}",
            accepted=_accepted(section, key, expected),
        )
    if expected is tuple:
        return tuple(value)
    value = float(value) if expected is float else value
    if (section, key) in _RANGES:
        low, high = _RANGES[(section, key)]
        if value < low or (high is not None and value > high):
            raise ConfigError(
                "CML-CFG-003",
                f"value out of range for {section}.{key}",
                key=f"{section}.{key}",
                accepted=_accepted(section, key, expected),
            )
    if (section, key) in _CHOICES and value not in _CHOICES[(section, key)]:
        raise ConfigError(
            "CML-CFG-003",
            f"invalid selection for {section}.{key}",
            key=f"{section}.{key}",
            accepted=_accepted(section, key, expected),
        )
    return value


def _coerce_env(raw: str, expected: type, full_key: str) -> Any:
    """Convert an environment string to the type of its default value."""
    if expected is bool:
        lowered = raw.lower()
        if lowered in {"1", "true", "yes"}:
            return True
        if lowered in {"0", "false", "no"}:
            return False
        raise ConfigError(
            "CML-CFG-002",
            f"invalid boolean for {full_key}",
            key=full_key,
            accepted="1/0/true/false/yes/no",
        )
    try:
        if expected is int:
            return int(raw)
        if expected is float:
            return float(raw)
        if expected is tuple:
            return tuple(item.strip() for item in raw.split(",") if item.strip())
    except ValueError as exc:
        raise ConfigError(
            "CML-CFG-002",
            f"invalid number for {full_key}",
            key=full_key,
            accepted=expected.__name__,
        ) from exc
    return raw


def _toml_value(value: Any) -> str:
    """Render a scalar as TOML."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, tuple):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return repr(value)


def default_toml() -> str:
    """Return the full default configuration as TOML text."""
    lines: list[str] = []
    for section, values in _DEFAULTS.items():
        lines.append(f"[{section}]")
        for key, value in asdict(values).items():
            lines.append(f"{key} = {_toml_value(value)}")
        lines.append("")
    return "\n".join(lines)


def _read_toml(path: Path, create: bool) -> dict[str, Any]:
    """Read a TOML file, writing defaults on first run when requested."""
    if not path.exists():
        if not create:
            return {}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(default_toml(), encoding="utf-8")
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(
            "CML-CFG-004", f"cannot read config {path}: {exc}", key=str(path)
        ) from exc


def load_config(
    path: Path | None = None,
    env: Mapping[str, str] | None = None,
    *,
    create: bool = True,
) -> Config:
    """Load defaults, TOML, CML_*, then CMODEL_* environment overrides."""
    environment = os.environ if env is None else env
    config_path = path if path is not None else resolve_paths(environment).config_file
    raw = _read_toml(config_path, create)
    sections = {name: asdict(values) for name, values in _DEFAULTS.items()}
    for section, values in raw.items():
        if section not in sections:
            raise ConfigError(
                "CML-CFG-001",
                f"unknown config section {section}",
                key=section,
                accepted=", ".join(sections),
            )
        for key, value in values.items():
            if key not in sections[section]:
                raise _unknown(section, key)
            expected = type(getattr(_DEFAULTS[section], key))
            sections[section][key] = _validate(section, key, value, expected)
    for section, values in sections.items():
        for key, current in values.items():
            suffix = f"{section.upper()}_{key.upper()}"
            env_key = f"CMODEL_{suffix}" if f"CMODEL_{suffix}" in environment else f"CML_{suffix}"
            if env_key not in environment:
                continue
            coerced = _coerce_env(environment[env_key], type(current), f"{section}.{key}")
            sections[section][key] = _validate(
                section, key, coerced, type(getattr(_DEFAULTS[section], key))
            )
    return Config(
        core=CoreConfig(**sections["core"]),
        ollama=OllamaConfig(**sections["ollama"]),
        paths=PathConfig(**sections["paths"]),
        limits=LimitsConfig(**sections["limits"]),
        sandbox=SandboxConfig(**sections["sandbox"]),
        api=ApiConfig(**sections["api"]),
        experiments=ExperimentsConfig(**sections["experiments"]),
        config_path=config_path,
    )


def resolve_config_paths(config: Config, env: Mapping[str, str]) -> Paths:
    """Resolve configured paths against the supplied environment."""
    return resolve_paths(env, asdict(config.paths))


def strict_sandbox(args: object, config: Config, env: Mapping[str, str] | None = None) -> bool:
    """Resolve strict sandbox mode with CLI, environment, TOML, default precedence."""
    environment = os.environ if env is None else env
    flag = getattr(args, "strict_sandbox", None)
    if flag is not None:
        return bool(flag)
    key = "CML_SANDBOX_STRICT"
    if key in environment:
        return bool(_coerce_env(environment[key], bool, "sandbox.strict"))
    return config.sandbox.strict


def path() -> Path:
    return resolve_paths(os.environ).config_file


def get(key: str, default: object | None = None) -> object | None:
    environment = dict(os.environ)
    for name, value in os.environ.items():
        if name.startswith("CMODEL_"):
            environment["CML_" + name.removeprefix("CMODEL_")] = value
    config = load_config(env=environment, create=False)
    section, _, name = key.partition(".")
    if not name or not hasattr(config, section):
        return default
    return getattr(getattr(config, section), name, default)


def set(key: str, value: object) -> None:
    section, separator, name = key.partition(".")
    if not separator or not section or not name:
        raise ValueError("config key must be section.name")
    if section not in _DEFAULTS:
        raise _unknown("core", key)
    if name not in asdict(_DEFAULTS[section]):
        raise _unknown(section, name)
    expected = type(getattr(_DEFAULTS[section], name))
    value = _validate(section, name, value, expected)
    target = path()
    lines = target.read_text(encoding="utf-8").splitlines() if target.exists() else []
    header = f"[{section}]"
    if header not in lines:
        lines.extend([header, f"{name} = {_toml_value(value)}"])
    else:
        start = lines.index(header) + 1
        end = next(
            (index for index in range(start, len(lines)) if lines[index].startswith("[")),
            len(lines),
        )
        entry = f"{name} = {_toml_value(value)}"
        for index in range(start, end):
            if lines[index].strip().startswith(f"{name} ="):
                lines[index] = entry
                break
        else:
            lines.insert(start, entry)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(target.parent, 0o700)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
