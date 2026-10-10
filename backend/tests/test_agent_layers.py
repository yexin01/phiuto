"""Layering of the chat packages, read from the source's syntax tree (an import inside a function counts as much as one at the
top), the way ``test_api_leaves.py`` reads ``phiuto/api``; and the pin of ``profiles.py``'s literal reserves against the price
table, so keeping that leaf import-free cannot let them drift.

The rules (backend spec section 1): ``phiuto.agent.*`` imports, of the rest of phiuto, only the pure nets of ``AGENT_MAY_IMPORT`` (by direct edge, below), and neither ``phiuto.server`` nor ``phiuto.api`` and MAY import the
leaf package ``phiuto.knowledge``; ``phiuto.knowledge.*`` imports neither ``phiuto.agent``, ``phiuto.agentplane``,
``phiuto.api`` nor ``phiuto.server``; ``agent/__init__.py`` imports nothing; ``profiles.py`` imports no ``phiuto`` module;
``hosting`` imports ``phiuto.agent`` at module level only as ``from .agent.profiles import CHAT_MAX_TURNS_DEFAULT, P1, P2,
chat_reader_pool`` (any other edge closes a cycle through ``control`` and ``tenancy``), and ``control``, ``tenancy`` and
``publicplane`` not at all.

Mutations seen red 2026-10-08:
* the checker stops resolving a two-dot relative import  -> test_the_check_sees_every_way_to_write_an_import
* ``P1.reserve_eur`` 0.06 -> 0.05 (below Meter cap + largest hold)  -> test_the_literal_reserves_are_the_price_table_arithmetic_rounded_up
* ``CHAT_READER_SLOTS_PER_TURN`` 3 -> 2  -> test_the_reader_pool_is_three_slots_per_live_turn
* M2.4: the micro-euro reserve is off by one  -> test_euros_are_summed_in_integer_micro_euros_so_a_pot_sized_for_k_reserves_admits_k
* M11.1: ``PROFILES`` a plain dict again  -> test_the_tables_are_read_only_and_a_refusal_is_not_a_value_error (seen red 2026-10-08, scratch copy)
* M11.2: ``actions.load_table`` returns ``dict(...)`` instead of ``MappingProxyType(...)``  -> the same test (seen red 2026-10-08, scratch copy)
``from .. import booking`` in ``actions.py`` -> the allow-list test: run as M6.9 and recorded in ``test_agent_actions.py``'s docstring.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from phiuto.agent import profiles
from phiuto.config import PRICES_USD, USD_PER_WEB_SEARCH_CALL, USD_TO_EUR

PHIUTO = Path(__file__).resolve().parents[1] / "phiuto"
AGENT = PHIUTO / "agent"
KNOWLEDGE = PHIUTO / "knowledge"
HOSTING_LINE = ("phiuto.agent.profiles", {"CHAT_MAX_TURNS_DEFAULT", "P1", "P2", "chat_reader_pool"})


def imports(source: str, package: str = "phiuto.agent", *, module_level: bool = False) -> list[tuple[str, set[str]]]:
    """Every import in ``source`` as ``(absolute module, imported names)``. ``package`` is the package the module sits in, so a
    relative import resolves the way Python resolves it. ``module_level``: skip what sits inside a function."""
    found: list[tuple[str, set[str]]] = []

    def walk(nodes) -> None:
        for node in nodes:
            if module_level and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.Import):
                found.extend((alias.name, set()) for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)]) if node.level else ""
                module = ".".join(p for p in (base, node.module or "") if p)
                names = {alias.name for alias in node.names}
                found.append((module, names))
                found.extend((f"{module}.{n}", set()) for n in names)    # "from .. import server" reaches phiuto.server
            else:
                walk(ast.iter_child_nodes(node))

    walk(ast.parse(source).body)
    return found


def reaches(found: list[tuple[str, set[str]]], *prefixes: str) -> list[str]:
    return [m for m, _ in found if any(m == p or m.startswith(p + ".") for p in prefixes)]


AGENT_MODULES = sorted(p.name for p in AGENT.glob("*.py"))
KNOWLEDGE_MODULES = sorted(p.name for p in KNOWLEDGE.glob("*.py"))


@pytest.mark.parametrize("module", AGENT_MODULES)
def test_no_agent_module_imports_the_server_or_the_api(module):
    assert reaches(imports((AGENT / module).read_text(encoding="utf-8")), "phiuto.server", "phiuto.api") == []


@pytest.mark.parametrize("module", KNOWLEDGE_MODULES)
def test_no_knowledge_module_imports_the_agent_the_plane_the_api_or_the_server(module):
    found = imports((KNOWLEDGE / module).read_text(encoding="utf-8"), "phiuto.knowledge")
    assert reaches(found, "phiuto.agent", "phiuto.agentplane", "phiuto.api", "phiuto.server") == []


def test_the_agent_package_init_imports_nothing():
    tree = ast.parse((AGENT / "__init__.py").read_text(encoding="utf-8"))
    assert [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))] == []


def test_profiles_is_a_leaf_with_no_phiuto_import():
    found = imports((AGENT / "profiles.py").read_text(encoding="utf-8"))
    assert [m for m, _ in found if m.split(".")[0] == "phiuto"] == []


@pytest.mark.parametrize("module", ["control.py", "tenancy.py", "publicplane.py", "hosting.py"])
def test_the_money_modules_touch_the_agent_package_only_as_hostings_one_line(module):
    """Module-level only: a function-level import cannot close an import-time cycle."""
    found = imports((PHIUTO / module).read_text(encoding="utf-8"), "phiuto", module_level=True)
    edges = set(reaches(found, "phiuto.agent", "phiuto.agentplane"))
    allowed = {HOSTING_LINE[0], *(f"{HOSTING_LINE[0]}.{n}" for n in HOSTING_LINE[1])} if module == "hosting.py" else set()
    assert edges <= allowed, sorted(edges - allowed)


@pytest.mark.parametrize("line", [
    "from .. import server", "from ..server import Guards", "import phiuto.server", "from phiuto import server",
    "from phiuto.server import create_app", "def f():\n    from ..server import health\n", "from ..api import deps",
    "import phiuto.api.deps", "from phiuto import api"])
def test_the_check_sees_every_way_to_write_an_import(line):
    """Every way to write an import STATEMENT (absolute, relative, inside a function). Not seen, by design of a syntax-tree
    check: ``importlib.import_module("phiuto.server")`` and ``__import__(...)`` with a string. S0's PY-09 list and a
    reviewer cover those (no W1 module calls either)."""
    assert reaches(imports(line), "phiuto.server", "phiuto.api")


def test_the_check_is_not_fooled_by_a_sibling_or_a_lookalike():
    source = "from . import vocab\nfrom .vocab import CHAT_VOCAB\nfrom ..servers import x\nimport phiuto.serverless\nimport json\n"
    assert reaches(imports(source), "phiuto.server", "phiuto.api") == []


def test_the_module_level_walk_skips_functions_and_sees_try_and_if_blocks():
    assert imports("def f():\n    from .agent import x\n", "phiuto", module_level=True) == []
    assert reaches(imports("try:\n    from .agent import x\nexcept ImportError:\n    pass\n", "phiuto", module_level=True),
                   "phiuto.agent")


def _hold_eur(input_tokens: int, out_cap: int, model: str, *, searches: int = 0, search_tokens: int = 0) -> float:
    """The largest single request's hold, from the repo's own price table: input and output tokens at the row's price, and for
    every hosted search its call price plus its content tokens billed as input."""
    p_in, _cached, p_out = PRICES_USD[model]
    usd = input_tokens * p_in / 1e6 + out_cap * p_out / 1e6 + searches * (USD_PER_WEB_SEARCH_CALL + search_tokens * p_in / 1e6)
    return usd * USD_TO_EUR


def test_the_literal_reserves_are_the_price_table_arithmetic_rounded_up():
    """reserve = Meter cap + the largest single-request hold, rounded up (backend spec section 5): the dearest fast row
    (gpt-5.4-mini) for P0 and P1, the default strong row (gpt-6.1-sol) with two hosted searches for P2."""
    holds = {
        "P0": _hold_eur(8_000, profiles.P0.out_cap, "gpt-5.4-mini"),
        "P1": _hold_eur(16_000, profiles.P1.out_cap, "gpt-5.4-mini"),
        "P2": _hold_eur(16_000, profiles.P2.out_cap, "gpt-6.1-sol", searches=2, search_tokens=10_000),
    }
    for name, hold in zip(("P0", "P1", "P2"), (0.0138, 0.0235, 0.1214)):
        assert holds[name] == pytest.approx(hold, abs=1e-4), name           # the figures the spec prints
    for name, profile in profiles.PROFILES.items():
        computed = profile.meter_cap_eur + holds[name]
        assert computed <= profile.reserve_eur < computed + 0.01, (name, computed, profile.reserve_eur)


def test_the_profiles_carry_the_specs_caps():
    assert [(p.name, p.tier, p.rounds, p.out_cap, p.max_calls, p.wall_s, p.meter_cap_eur) for p in profiles.PROFILES.values()] == [
        ("P0", "fast", 1, 2_000, 4, 25, 0.01), ("P1", "fast", 3, 3_000, 6, 45, 0.03), ("P2", "strong", 3, 4_000, 8, 75, 0.25)]
    assert {p.history_chars for p in profiles.PROFILES.values()} == {12_000}
    assert profiles.GATE_OUT_CAP == 1_000 and profiles.CHAT_MAX_TURNS_DEFAULT == 8


def test_the_knowledge_leaf_the_agent_consumes_exists_and_was_walked():
    """The BE0 exit gate: K0a has landed, so the knowledge walk above ran on its real files."""
    needed = {"hygiene.py", "sources.py", "claims.py", "prompt.py", "limits.py"}
    assert needed <= set(KNOWLEDGE_MODULES), sorted(needed - set(KNOWLEDGE_MODULES))


def test_the_tables_are_read_only_and_a_refusal_is_not_a_value_error():
    from phiuto.agent import actions, vocab

    for table in (profiles.PROFILES, actions.TABLE, vocab.CHAT_VOCAB):
        with pytest.raises(TypeError):
            table["x"] = 1
    assert not issubclass(vocab.ChatRefused, ValueError)


def test_the_reader_pool_is_three_slots_per_live_turn():
    assert profiles.chat_reader_pool(8) == 24 and profiles.chat_reader_pool(1) == 3 and profiles.chat_reader_pool(16) == 48
    # two readers per live turn can never fill it at any setting: the spare third covers a re-send and a stale connection
    assert all(profiles.CHAT_READERS_PER_TURN * t < profiles.chat_reader_pool(t) for t in (1, 8, 16, 32))


# By DIRECT edge, because ``publicview`` already reaches ``booking`` (a closure ban cannot hold): everything the agent package may take from the
# rest of phiuto. All of it is a pure net, a table or a URL-shape check.
AGENT_MAY_IMPORT = frozenset({"phiuto.claimcheck", "phiuto.contact", "phiuto.gateway", "phiuto.namesafe", "phiuto.publicview",
                              "phiuto.redact", "phiuto.untrusted"})


def outside_the_allow_list(source: str) -> list[str]:
    allowed = ("phiuto.agent", "phiuto.knowledge", *AGENT_MAY_IMPORT)
    return sorted({m for m, _ in imports(source) if m.split(".")[0] == "phiuto" and m != "phiuto"
                   and not any(m == a or m.startswith(a + ".") for a in allowed)})


@pytest.mark.parametrize("module", AGENT_MODULES)
def test_an_agent_module_imports_only_the_pure_nets_and_its_own_packages(module):
    assert outside_the_allow_list((AGENT / module).read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("line", [
    "from ..publicplane import LocalPublicPlane", "from ..tenancy import Runs", "from .. import booking", "from ..control import ControlPlane",
    "import phiuto.publicplane as pp", "def f():\n    from .. import store\n", "from ..engine import Engine"])
def test_the_allow_list_check_sees_every_way_to_reach_the_plane_or_a_booking(line):
    assert outside_the_allow_list(line)


def test_euros_are_summed_in_integer_micro_euros_so_a_pot_sized_for_k_reserves_admits_k():
    for profile in profiles.PROFILES.values():
        for k in range(1, 41):
            total, admitted = 0, 0
            for _ in range(k + 2):
                if total + profile.reserve_micro <= profile.reserve_micro * k:
                    total += profile.reserve_micro
                    admitted += 1
            assert admitted == k, (profile.name, k)
        assert profile.reserve_micro == round(profile.reserve_eur * 1_000_000) and profile.meter_cap_micro == round(profile.meter_cap_eur * 1_000_000)
