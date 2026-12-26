"""A method or function defined twice in one scope is silently the later one: the first never runs and a reader trusts it
(``ControlPlane.public_workspace_ids`` was written twice in 2026-10, one returning a set and one a frozenset). The modules
that hold the privacy, admission and egress rules must not have one."""

import ast
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parent.parent / "phiuto"
MODULES = ["publicview", "namesafe", "contact", "redact", "moderation", "hosting", "gateway", "tenancy", "control", "urls",
           "scraping", "api/bodies", "api/public", "api/deps", "api/views", "api/streams"]


def _shadowed(body: list[ast.stmt], where: str) -> list[str]:
    seen: set[str] = set()
    found: list[str] = []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            # an overload or a property setter is meant to repeat a name: they carry a decorator
            if node.name in seen and not node.decorator_list:
                found.append(f"{where}{node.name}")
            seen.add(node.name)
            if isinstance(node, ast.ClassDef):
                found += _shadowed(node.body, f"{where}{node.name}.")
    return found


@pytest.mark.parametrize("module", MODULES)
def test_no_function_or_method_is_defined_twice_in_one_scope(module):
    tree = ast.parse((PKG / f"{module}.py").read_text(encoding="utf-8"))
    assert _shadowed(tree.body, "") == []


def test_no_module_binds_one_of_its_names_twice():
    """A constant assigned again further down, or over an imported one, is the later one everywhere: the trade words that
    ``newsroom`` imported were a set of link labels from 2026-12 on, and "Teknik" alone was taken for Teknik Lindqvist AB."""
    twice = []
    for path in sorted(PKG.rglob("*.py")):
        bound: set[str] = set()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            names = ([(a.asname or a.name).split(".")[0] for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom))
                     else [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign)
                     else [node.target.id] if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value
                     else [node.name] if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else [])
            twice += [f"{path.relative_to(PKG)}: {name}" for name in names if name in bound and name != "annotations"]
            bound.update(names)
    assert twice == []
