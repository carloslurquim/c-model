"""CM lexer, parser, typechecker, diagnostics, and fuzz coverage."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from cml.dsl.diagnostics import format_diagnostic
from cml.dsl.parser import parse
from cml.dsl.registry import REGISTRY
from cml.dsl.typesys import check
from cml.errors import CmError
from cml.sandbox.policy import CapabilitySet

BASE = r"""@cap(fs_read=["./data"], fs_write=["./out"], net=false)
flow main {
  let a: int = 1 + 2 * 3
  let s: str = f"value={a}"
  fs.write_text("./out/value.txt", s)
}
"""


def policy_for(source: str) -> CapabilitySet:
    """Extract the capability policy from a source file."""
    program = parse(source)
    return CapabilitySet.from_mapping(program.pragmas[0].args if program.pragmas else {})


def test_reference_examples_parse_and_typecheck() -> None:
    for path in Path("examples").glob("*.cm"):
        source = path.read_text(encoding="utf-8")
        program = parse(source, str(path))
        check(program, policy_for(source))
        assert program.items


def test_registry_drives_every_stage() -> None:
    policy = CapabilitySet.from_mapping(
        {
            "fs_read": ["."],
            "fs_write": ["."],
            "net": True,
            "exec": True,
            "llm": True,
            "store": True,
            "env_read": ["HOME"],
            "browser": True,
            "allow_js": True,
        }
    )
    for spec in REGISTRY:
        arguments = ", ".join(["1"] * spec.min_args)
        call = (
            spec.full_name
            if spec.namespace == "global"
            else f"{spec.full_name}({arguments})"
        )
        if spec.namespace == "global":
            call = f"{spec.name}({arguments})"
        program = parse(f'flow main {{\n  let value: any = {call}\n}}\n', "<test>")
        check(program, policy)
        assert any(name in str(program.items) for name in (spec.namespace, spec.name))


def test_lexer_errors_report_location() -> None:
    source = "flow main {\n  let x: int = 1 $\n}\n"
    with pytest.raises(CmError) as invalid:
        parse(source)
    assert invalid.value.code == "CM-E101"
    assert "^" in format_diagnostic(invalid.value, source)
    assert "CM-E101" in format_diagnostic(invalid.value, source)

    with pytest.raises(CmError) as unterminated:
        parse('flow main {\n  let x: str = "abc\n}\n')
    assert unterminated.value.code == "CM-E102"


def test_type_errors_report_unknown_names_fields_and_arity() -> None:
    cases = (
        ("flow main {\n  let x: int = missing\n}\n", "CM-E301"),
        ("type R = { a: int, b: str }\nflow main {\n  let r: R = R { a: 1 }\n}\n", "CM-E303"),
        ("task t(a: int) -> int { return a }\nflow main {\n  let x: int = t()\n}\n", "CM-E304"),
    )
    for source, code in cases:
        with pytest.raises(CmError) as raised:
            check(parse(source), CapabilitySet())
        assert raised.value.code == code


def test_undeclared_capability_is_rejected_before_execution() -> None:
    source = 'flow main {\n  fs.write_text("./out/x", "x")\n}\n'
    with pytest.raises(CmError) as raised:
        check(parse(source), CapabilitySet())
    assert raised.value.code == "CM-E401"


def test_fuzzed_programs_do_not_crash_parser() -> None:
    seed = BASE.encode("utf-8")
    rng = random.Random(1234)
    for _ in range(200):
        data = bytearray(seed)
        for _ in range(4):
            if not data:
                break
            data[rng.randrange(len(data))] = rng.randrange(32, 127)
        try:
            program = parse(data.decode("utf-8", errors="replace"))
            check(program, CapabilitySet())
        except CmError:
            pass
