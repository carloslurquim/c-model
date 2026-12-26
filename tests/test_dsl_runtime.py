"""CM interpreter, capabilities, limits, and child execution."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cml.config import LimitsConfig
from cml.dsl import builtins
from cml.dsl.builtins import text_mod
from cml.dsl.interpreter import run_program
from cml.dsl.parser import parse
from cml.dsl.typesys import check
from cml.errors import CmError
from cml.sandbox.policy import CapabilitySet

from .conftest import run_cml

BASE = r"""@cap(fs_read=["./data"], fs_write=["./out"], net=false)
flow main {
  let a: int = 1 + 2 * 3
  let s: str = f"value={a}"
  fs.write_text("./out/value.txt", s)
}
"""


def context(
    policy: CapabilitySet, tmp_path: Path, limits: LimitsConfig | None = None
) -> builtins.BuiltinContext:
    """Build an isolated builtin context."""
    return builtins.BuiltinContext(
        policy=policy,
        limits=limits or LimitsConfig(max_wall_ms=1000, max_steps=10000),
        script_dir=tmp_path,
        cwd=tmp_path,
        state_db=tmp_path / "state.db",
        script_hash="test",
        config={},
        env={},
        clock=lambda: 1_000.0,
    )


def policy_for(source: str) -> CapabilitySet:
    """Extract the capability policy from a source file."""
    program = parse(source)
    return CapabilitySet.from_mapping(program.pragmas[0].args if program.pragmas else {})


def test_conditions_evaluate_side_effects_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def flag(name: str, args: list[object]) -> bool:
        calls.append(name)
        return True

    monkeypatch.setattr(text_mod, "call_global", flag)
    source = 'flow main {\n  if flag() {\n    let x: int = 1\n  }\n}\n'
    run_program(parse(source), context(CapabilitySet(), Path.cwd()))
    assert calls == ["flag"]


def test_and_or_and_if_expr_skip_untaken_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def flag(name: str, args: list[object]) -> bool:
        calls.append(name)
        return True

    monkeypatch.setattr(text_mod, "call_global", flag)
    source = (
        "flow main {\n"
        "  let a: bool = false and flag()\n"
        "  let b: bool = true or flag()\n"
        "}\n"
    )
    run_program(parse(source), context(CapabilitySet(), Path.cwd()))
    assert calls == []


def test_break_and_return_propagate_through_try() -> None:
    source = """flow main {
  try {
    while true {
      break
    }
  } catch e {
    let bad: int = 1 / 0
  }
}
"""
    assert run_program(parse(source), context(CapabilitySet(), Path.cwd())) == {"main": True}

    source = """task value() -> int {
  try {
    return 7
  } catch e {
    return 8
  }
}
flow main {
  let result: int = value()
}
"""
    assert run_program(parse(source), context(CapabilitySet(), Path.cwd())) == {"main": True}


def test_interpreter_runs_expressions_records_and_recovery(tmp_path: Path) -> None:
    result = run_program(parse(BASE), context(policy_for(BASE), tmp_path))
    assert result == {"main": True}
    assert (tmp_path / "out" / "value.txt").read_text(encoding="utf-8") == "value=7"

    source = """type R = { a: int }
task make(a: int) -> R { return R { a: a } }
flow main {
  let r: R = make(5)
  let total: int = r.a + 1
}
"""
    assert run_program(parse(source), context(CapabilitySet(), tmp_path)) == {"main": True}

    recovery = """flow main {
  try {
    let x: int = 1 / 0
  } catch e {
    let code: str = e.code
  }
}
"""
    assert run_program(parse(recovery), context(CapabilitySet(), tmp_path)) == {"main": True}


def test_interpreter_enforces_step_limit() -> None:
    source = "flow main {\n  while true {\n    let x: int = 1\n  }\n}\n"
    limits = LimitsConfig(max_wall_ms=5000, max_steps=100)
    with pytest.raises(CmError) as raised:
        run_program(parse(source), context(CapabilitySet(), Path.cwd(), limits))
    assert raised.value.code == "CM-E601"


def test_run_example_writes_report(env: dict[str, str], config_path: Path) -> None:
    result = run_cml(config_path, env, "run", "examples/system_report.cm", "--json", timeout=20)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    report = json.loads(Path("examples/out/report.json").read_text(encoding="utf-8"))
    assert report["__type__"] == "Report"
    assert report["verdict"] in {"hot", "ok"}


def test_fs_read_denied_outside_caps(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "deny.cm"
    script.write_text(
        '@cap(fs_read=["./data"])\nflow main {\n  let x: str = fs.read_text("./secret.txt")\n}\n',
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script), timeout=15)
    assert "CM-E401" in result.stderr


def test_net_denied_outside_caps(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "deny_net.cm"
    script.write_text(
        '@cap(net=false)\nflow main {\n  let r: any = net.get("http://127.0.0.1:9")\n}\n',
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script), timeout=15)
    assert "CM-E402" in result.stderr


def test_step_limit_denied_in_child(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "loop.cm"
    script.write_text(
        "flow main {\n  while true {\n    let x: int = 1\n  }\n}\n",
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script), "--timeout", "3", timeout=15)
    assert "CM-E601" in result.stderr or "CM-E602" in result.stderr


def test_run_records_capabilities_in_audit_log(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "audit.cm"
    script.write_text("@cap(store=true)\nflow main {\n  let x: int = 1\n}\n", encoding="utf-8")
    result = run_cml(config_path, env, "run", str(script), timeout=15)
    assert result.returncode == 0, result.stderr
    log = (tmp_path / ".local" / "share" / "cml" / "cml.log").read_text(encoding="utf-8")
    assert "run_start" in log
    assert "run_end" in log
    assert "script_hash" in log


def test_parser_and_typechecker_agree_on_declared_caps() -> None:
    program = parse(BASE)
    check(program, policy_for(BASE))
    assert program.items
