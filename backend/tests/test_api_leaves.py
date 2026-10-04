"""Architecture plan §5 rule 1 (B2 review conformance-01): every module of ``phiuto/api/`` is a leaf — none imports
``phiuto.server``, which re-imports them under their old names. It held by care alone; the server split (WP23) adds
five modules to the package, so it is now a test. Read from the source's syntax tree, so an import inside a function
counts as much as one at the top."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

API = Path(__file__).resolve().parents[1] / "phiuto" / "api"


def server_imports(source: str) -> list[str]:
    """Every import in ``source`` that reaches ``phiuto.server``, as written."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names if alias.name == "phiuto.server" or
                      alias.name.startswith("phiuto.server.")]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0:
                names = [f"{module}.{alias.name}" for alias in node.names] if module == "phiuto" else [module]
            elif node.level == 1:
                continue                                    # a sibling inside api/
            else:                                           # "..": the phiuto package itself
                names = [f"phiuto.{module}"] if module else [f"phiuto.{alias.name}" for alias in node.names]
            found += [name for name in names if name == "phiuto.server" or name.startswith("phiuto.server.")]
    return found


@pytest.mark.parametrize("module", sorted(p.name for p in API.glob("*.py")))
def test_no_module_of_the_api_package_imports_the_server(module):
    assert server_imports((API / module).read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("line", ["from .. import server", "from ..server import Guards", "import phiuto.server",
                                  "from phiuto import server", "from phiuto.server import create_app",
                                  "def f():\n    from ..server import health\n"])
def test_the_check_sees_every_way_to_write_that_import(line):
    assert server_imports(line)


def test_the_check_is_not_fooled_by_a_sibling_or_a_lookalike():
    assert server_imports("from . import streams\nfrom ..servers import x\nfrom ..store import Store\n"
                          "import phiuto.serverless\n") == []


# Rule 4 (K1 review M-2): no handler of the public surface reads ``request.app.state`` — what a handler needs of the app
# (the plane, the site's origin, the Calendly client, a switch) is a ``deps`` provider, the one seam a later plane or
# transport changes. Every module of the package is held to it but ``deps`` (the seam itself) and the five modules of the
# legacy account and local routes (WP23; moved verbatim from ``server.py``, dormant in public mode, ledger Ruling 51),
# whose ~100 reads of the state were left as they were — a typed accessor for each was rejected in the plan (§3, API-5).
# ``middleware`` reads ``scope["app"].state``, the one layer that runs before a route exists.
LEGACY_ROUTE_MODULES = ("session.py", "accounts.py", "workspace.py", "documents.py", "runs.py")
STATE_SEAM = "deps.py"
PUBLIC_SURFACE_MODULES = sorted(p.name for p in API.glob("*.py") if p.name != STATE_SEAM and p.name not in LEGACY_ROUTE_MODULES)


def app_state_reads(source: str) -> list[int]:
    """The line of every ``<anything>.app.state`` in ``source``."""
    return [node.lineno for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Attribute)
            and node.attr == "state" and isinstance(node.value, ast.Attribute) and node.value.attr == "app"]


@pytest.mark.parametrize("module", PUBLIC_SURFACE_MODULES)
def test_no_module_of_the_public_surface_reads_the_apps_state_deps_does(module):
    assert app_state_reads((API / module).read_text(encoding="utf-8")) == []


def test_the_exemption_names_exactly_the_modules_that_read_the_state():
    """The list of legacy modules cannot rot into an allow-list of modules that no longer need it, nor leave one that
    does out: each one named reads the state, and so does no module the public surface's check covers."""
    assert {"public.py", "booking.py", "middleware.py"} <= set(PUBLIC_SURFACE_MODULES)
    for module in LEGACY_ROUTE_MODULES:
        assert (API / module).is_file() and app_state_reads((API / module).read_text(encoding="utf-8")), module


def test_the_state_check_sees_the_reads_it_is_for():
    assert app_state_reads("def f(request):\n    return request.app.state.hosting.client_origin\n") == [2]
    assert app_state_reads("state = request.app.state\n") == [1]
    assert app_state_reads("request.state.x\nself.app\nscope['app'].state\n") == []
    assert app_state_reads((API / "deps.py").read_text(encoding="utf-8")), "deps is where the app's state is read"
