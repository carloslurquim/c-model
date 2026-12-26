"""Sandbox policy, Landlock probe, rlimits, and child isolation."""

from __future__ import annotations

from pathlib import Path

import pytest

from cml.config import LimitsConfig
from cml.errors import CmError
from cml.runtime.executor import execute
from cml.runtime.protocol import Message, ScriptRequest, message
from cml.runtime.supervisor import Supervisor
from cml.sandbox.landlock import apply as apply_landlock
from cml.sandbox.linux import landlock_abi
from cml.sandbox.policy import (
    CapabilitySet,
    authorize_fs_read,
    authorize_fs_write,
    authorize_net,
)

from .conftest import run_cml


def request(
    tmp_path: Path,
    operation: str,
    args: list[object],
    policy: CapabilitySet,
    *,
    limits: LimitsConfig | None = None,
    timeout: float = 5.0,
) -> ScriptRequest:
    """Build a supervisor request for the isolated temporary directory."""
    return ScriptRequest(
        id="test",
        operation=operation,
        args=args,
        policy=policy,
        limits=limits or LimitsConfig(max_wall_ms=1000, max_steps=1000),
        script_dir=str(tmp_path),
        cwd=str(tmp_path),
        timeout_s=timeout,
        landlock_mode="auto",
    )


def test_capabilities_deny_by_default() -> None:
    policy = CapabilitySet.from_mapping({})
    assert policy.fs_read == ()
    assert policy.net is False
    assert not policy.requires("exec")


def test_filesystem_access_stays_inside_declared_roots(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed.txt"
    allowed.write_text("ok", encoding="utf-8")
    read_policy = CapabilitySet.from_mapping({"fs_read": ["./allowed.txt"]})
    assert authorize_fs_read(read_policy, "allowed.txt", tmp_path) == allowed

    write_policy = CapabilitySet.from_mapping({"fs_write": ["./out"]})
    assert authorize_fs_write(write_policy, "out/report.json", tmp_path).parent == (
        tmp_path / "out"
    )
    with pytest.raises(CmError):
        authorize_fs_write(write_policy, "../escape", tmp_path)


def test_fs_read_is_denied_before_open(tmp_path: Path) -> None:
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("hidden", encoding="utf-8")
    policy = CapabilitySet.from_mapping({"fs_read": ["./data"]})
    with pytest.raises(CmError) as outside:
        authorize_fs_read(policy, "../secret.txt", tmp_path)
    assert outside.value.code == "CM-E401"
    result = execute(request(tmp_path, "fs.read_text", [str(secret)], policy))
    assert result.error is not None
    assert result.error["code"] == "CM-E401"


def test_network_access_requires_an_allowlisted_host(tmp_path: Path) -> None:
    policy = CapabilitySet.from_mapping({"net": ["api.example.com"]})
    assert authorize_net(policy, "https://api.example.com/v1") == "api.example.com"
    with pytest.raises(CmError) as raised:
        authorize_net(policy, "https://evil.example.com")
    assert raised.value.code == "CM-E402"
    denied = execute(
        request(tmp_path, "net.get", ["http://127.0.0.1:9/"], CapabilitySet.from_mapping({}))
    )
    assert denied.error is not None
    assert denied.error["code"] == "CM-E402"


def test_step_limit_ends_execution(tmp_path: Path) -> None:
    result = execute(
        request(
            tmp_path,
            "spin",
            [],
            CapabilitySet(),
            limits=LimitsConfig(max_wall_ms=2000, max_steps=100),
        )
    )
    assert result.error is not None
    assert result.error["code"] == "CM-E601"


def test_ipc_messages_roundtrip_and_reject_unknown_types() -> None:
    outgoing = message("Progress", percent=50)
    incoming = Message.from_json(outgoing.to_json())
    assert incoming.id == outgoing.id
    assert incoming.payload == {"percent": 50}
    with pytest.raises(ValueError):
        Message.from_json('{"id":"1","type":"Bogus","ts":"now"}')


def test_supervisor_returns_results_and_enforcement_state(tmp_path: Path) -> None:
    messages: list[Message] = []
    supervisor = Supervisor(on_message=messages.append)
    result = supervisor.submit(request(tmp_path, "echo", ["hello"], CapabilitySet()))
    assert result.ok is True
    assert result.value == "hello"
    assert {item.type for item in messages} >= {"Hello", "Caps", "Result", "Done"}
    if landlock_abi() is not None:
        assert result.metrics["landlock"].startswith("active") or bool(
            result.metrics.get("degraded")
        )


def test_supervisor_denies_capabilities_in_child(tmp_path: Path) -> None:
    result = Supervisor().submit(
        request(tmp_path, "net.get", ["http://127.0.0.1:9/"], CapabilitySet())
    )
    assert result.error is not None
    assert result.error["code"] == "CM-E402"


def test_supervisor_kills_overdue_child(tmp_path: Path) -> None:
    result = Supervisor().submit(
        request(
            tmp_path,
            "spin",
            [],
            CapabilitySet(),
            limits=LimitsConfig(max_wall_ms=100_000, max_steps=100_000_000),
            timeout=0.5,
        )
    )
    assert result.error is not None
    assert result.error["code"] == "CM-E602"


def test_sandbox_command_runs_argv(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "sandbox", "--", "/bin/echo", "ok")
    assert result.returncode == 0
    assert "ok" in result.stdout
    assert "Traceback" not in result.stderr


def test_landlock_ruleset_reports_active_or_degraded(tmp_path: Path) -> None:
    if landlock_abi() is None:
        pytest.skip("Landlock unavailable on this host")
    policy = CapabilitySet.from_mapping({"fs_write": ["./out"]})
    status = apply_landlock(policy, script_dir=tmp_path, cwd=tmp_path)
    assert status["landlock"].startswith("active") or status["degraded"]


def test_landlock_four_states_keep_capability_checks_authoritative(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import cml.sandbox.landlock as landlock

    policy = CapabilitySet.from_mapping({"fs_read": ["./data"]})
    secret = tmp_path.parent / "secret.txt"
    secret.write_text("hidden", encoding="utf-8")
    monkeypatch.setattr(landlock, "apply_seccomp", lambda: "active")

    monkeypatch.setattr(landlock, "landlock_abi", lambda: None)
    unavailable = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path)
    assert unavailable["landlock"] == "unavailable"
    assert unavailable["degraded"] is True
    with pytest.raises(CmError) as strict_unavailable:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, strict=True)
    assert strict_unavailable.value.code == "CM-E702"

    monkeypatch.setattr(landlock, "landlock_abi", lambda: 10)
    monkeypatch.setattr(
        landlock,
        "_syscall",
        lambda number, *args: -1 if number == landlock._CREATE else 0,
    )
    degraded = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path)
    assert degraded["landlock"] == "degraded"
    assert "errno 1" in degraded["reason"]
    with pytest.raises(CmError) as strict_degraded:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, strict=True)
    assert strict_degraded.value.code == "CM-E702"

    disabled = landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, mode="off")
    assert disabled["landlock"] == "disabled"
    assert disabled["degraded"] is False
    with pytest.raises(CmError) as strict_disabled:
        landlock.apply(policy, script_dir=tmp_path, cwd=tmp_path, mode="off", strict=True)
    assert strict_disabled.value.code == "CM-E701"

    with pytest.raises(CmError) as outside:
        authorize_fs_read(policy, "../secret.txt", tmp_path)
    assert outside.value.code == "CM-E401"
