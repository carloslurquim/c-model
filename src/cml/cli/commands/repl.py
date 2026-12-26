"""CM read-eval-print loop with a capability prompt."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any

from ...app import RuntimeContext
from ...dsl import builtins
from ...dsl.interpreter import run_program
from ...dsl.parser import parse
from ...dsl.typesys import check
from ...errors import CmError, CmlError
from ...sandbox.policy import CapabilitySet
from .. import style


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run a line-oriented CM REPL in the main process with explicit caps."""
    policy = CapabilitySet()
    lines: list[str] = []
    while True:
        try:
            line = input("cm> ")
        except EOFError:
            print()
            return 0
        if line.strip() in {"/exit", "/quit"}:
            return 0
        if line.startswith("@cap"):
            policy = CapabilitySet.from_mapping(dict(_pragma_values(line)))
            style.print_ok("capabilities updated")
            continue
        lines.append(line)
        source = "flow __repl {\n" + "\n".join(lines) + "\n}\n"
        try:
            program = parse(source, "<repl>")
            check(program, policy)
            cm_context = builtins.BuiltinContext(
                policy=policy,
                limits=context.config.limits,
                script_dir=Path.cwd(),
                cwd=Path.cwd(),
                state_db=context.paths.state_db,
                script_hash=hashlib.sha256(source.encode("utf-8")).hexdigest(),
                config={"max_llm_calls": context.config.limits.max_llm_calls},
                env={},
                clock=__import__("time").monotonic,
            )
            run_program(program, cm_context)
            style.print_ok("ok")
        except CmError as exc:
            style.print_error(exc.code, exc.message)
    return 0


def _pragma_values(line: str) -> list[tuple[str, Any]]:
    """Parse the small @cap subset used by the REPL."""
    import ast
    import re

    match = re.match(r"@cap\((.*)\)", line)
    if match is None:
        raise CmlError("CML-CFG-002", "invalid capability pragma")
    source = match.group(1)
    tree = ast.parse(f"dict({source})", mode="eval")
    values = ast.literal_eval(tree.body)
    if not isinstance(values, dict):
        raise CmlError("CML-CFG-002", "invalid capability pragma")
    return [(str(key), value) for key, value in values.items()]
