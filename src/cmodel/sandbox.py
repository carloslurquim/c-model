"""Explicit sandbox probe and command execution."""

from pathlib import Path


def available() -> bool:
    from ._sandbox.linux import landlock_abi

    return (landlock_abi() or 0) > 0


def run(
    argv: list[str], *, caps: dict[str, object] | None = None, timeout_s: float | None = None
) -> dict[str, object]:
    from ._sandbox.policy import CapabilitySet
    from .config import LimitsConfig
    from .runtime.protocol import ScriptRequest
    from .runtime.supervisor import Supervisor

    request = ScriptRequest(
        id="library",
        operation="exec.run",
        args=argv,
        policy=CapabilitySet.from_mapping(caps or {}),
        limits=LimitsConfig(),
        script_dir=str(Path.cwd()),
        cwd=str(Path.cwd()),
        timeout_s=timeout_s or 60,
    )
    result = Supervisor().submit(request)
    return {
        "ok": result.ok,
        "value": result.value,
        "error": result.error,
        "metrics": result.metrics,
    }
