"""Static capability manifests for kernel preflight before Python execution."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from ..errors import CmError, CmlError
from .policy import CapabilitySet


def manifest(source: str, path: Path) -> CapabilitySet:
    """Collect literal @cap declarations without executing Python."""
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        raise CmError("CM-E501", f"invalid Python: {exc.msg}") from exc
    policy = CapabilitySet()
    names = {"cap"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "cmodel":
            for alias in node.names:
                if alias.name == "cap":
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "cmodel" and alias.asname:
                    names.add(alias.asname)
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            name = decorator.func
            if not (isinstance(name, ast.Name) and name.id in names) and not (
                isinstance(name, ast.Attribute)
                and name.attr == "cap"
                and isinstance(name.value, ast.Name)
                and name.value.id in names
            ):
                continue
            if decorator.args:
                raise CmError("CML-CFG-002", "@cap accepts keyword arguments only")
            values: dict[str, Any] = {}
            for keyword in decorator.keywords:
                if keyword.arg is None:
                    raise CmError("CML-CFG-002", "dynamic @cap declarations are unsupported")
                try:
                    values[keyword.arg] = ast.literal_eval(keyword.value)
                except ValueError as exc:
                    raise CmError("CML-CFG-002", "@cap values must be static literals") from exc
                if keyword.arg == "net":
                    hostnames = values["net"]
                    if isinstance(hostnames, str) and hostnames:
                        raise CmlError(
                            "CML-CFG-003",
                            "hostname network allowlists unsupported in runner mode",
                        )
                    if isinstance(hostnames, (list, tuple)) and any(
                        isinstance(item, str) for item in hostnames
                    ):
                        raise CmlError(
                            "CML-CFG-003",
                            "hostname network allowlists unsupported in runner mode",
                        )
            policy = policy.union(CapabilitySet.from_mapping(values))
    return policy
