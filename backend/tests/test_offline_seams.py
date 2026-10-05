"""Every model seam the package calls has an offline answer (architecture plan WP15; task R4).

Fixture mode (``PHIUTO_OFFLINE=1``, ``phiuto.offline.OfflineLLM``) is what the golden runs, the smoke legs and every
test stand on. A seam added without an answer there — a new study's themes, a new check's questions — does not fail
where it was written: it fails the first offline run that reaches it, as "offline mode has no fixture for seam …". So
the seams are read off the source, where the model is called (``<…>llm.structured/search/agent/deep_search``), and
each is asked of the offline model.

A seam's name reaches the call as a literal, as a module constant, or through a parameter of the function that makes
the call (``research.paid_study_search``, ``strategy._structured``): then from what that function's callers pass. A
call whose seam is none of those must be declared in :data:`_DECLARED`, with where its names come from."""

from __future__ import annotations

import ast
import asyncio
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

import phiuto
from phiuto import strategy
from phiuto.config import Settings
from phiuto.llm import ToolSpec
from phiuto.offline import OfflineLLM
from phiuto.sources import make_sources
from phiuto.store import Store

PACKAGE = Path(phiuto.__file__).resolve().parent
_METHODS = frozenset({"structured", "search", "agent", "deep_search"})
# Seams that reach the call through an object rather than a name: (module, the calling function's qualified name) →
# the names it can carry. A specialist's seam is its allowance's (``strategy._Allowance.seam``), one per specialist.
_DECLARED: dict[tuple[str, str], frozenset[str]] = {
    ("strategy.py", "_specialist.run"): frozenset(strategy.SPECIALISTS),
}
# The free tiers' own seams: a discovery plan for the registers and the free search (``Discovery.prepare``), the
# follow-up queries a wave's fits suggest (``Discovery.adapt``, docs/adr/0019: it returns at once without a free search)
# and the reading of the pages a free search found (``research`` free signal research). Offline mode builds no free tier
# (``sources.make_sources``: see the last test), so no offline run reaches them; the tests that configure a free tier
# answer them with their own model (tests/test_discover.py ``LadderLLM``, tests/test_adaptive.py ``_LLM``).
_FREE_TIER_ONLY = frozenset({"plan.discovery", "plan.followup", "signals.extract"})


# ── reading the seams off the source ─────────────────────────────────────────


class _Unresolved(Exception):
    pass


def _strings(node: ast.expr) -> tuple[str, ...] | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return (node.value,)
    if isinstance(node, (ast.Tuple, ast.List)) and all(
            isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
        return tuple(e.value for e in node.elts)       # type: ignore[attr-defined]
    return None


def _constants(tree: ast.Module) -> dict[str, tuple[str, ...]]:
    """A module's top-level names bound to a string or a tuple of strings — ``_SEAM = "…"``, ``A, B = "…", "…"``."""
    out: dict[str, tuple[str, ...]] = {}
    for stmt in tree.body:
        targets, value = (stmt.targets, stmt.value) if isinstance(stmt, ast.Assign) else \
            ([stmt.target], stmt.value) if isinstance(stmt, ast.AnnAssign) and stmt.value is not None else ([], None)
        for target in targets:
            if isinstance(target, ast.Name) and value is not None and (found := _strings(value)) is not None:
                out[target.id] = found
            elif isinstance(target, ast.Tuple) and isinstance(value, ast.Tuple) and len(target.elts) == len(value.elts):
                for name, part in zip(target.elts, value.elts):
                    if isinstance(name, ast.Name) and (found := _strings(part)) is not None:
                        out[name.id] = found
    return out


class _Site:
    """One call in the package: where it is, the function it is made from, and the argument that names the seam."""

    def __init__(self, module: str, qualname: str, function: ast.AST | None, method: str, call: ast.Call) -> None:
        self.module, self.qualname, self.function, self.method, self.call = module, qualname, function, method, call


def _walk(module: str, tree: ast.Module) -> Iterator[_Site]:
    def visit(node: ast.AST, stack: list[ast.AST]) -> Iterator[_Site]:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield from visit(child, [*stack, child])
                continue
            if isinstance(child, ast.Call):
                qualname = ".".join(f.name for f in stack if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)))
                method = child.func.attr if isinstance(child.func, ast.Attribute) else \
                    child.func.id if isinstance(child.func, ast.Name) else ""
                yield _Site(module, qualname, stack[-1] if stack else None, method, child)
            yield from visit(child, stack)
    yield from visit(tree, [])


def _parameters(function: ast.AST | None) -> list[str]:
    if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return []
    a = function.args
    return [p.arg for p in (*a.posonlyargs, *a.args, *a.kwonlyargs)]


def _argument(call: ast.Call, index: int, name: str) -> ast.expr | None:
    if index < len(call.args) and not any(isinstance(a, ast.Starred) for a in call.args[:index + 1]):
        return call.args[index]
    return next((k.value for k in call.keywords if k.arg == name), None)


class _Seams:
    def __init__(self) -> None:
        trees = {str(p.relative_to(PACKAGE)): ast.parse(p.read_text(encoding="utf-8")) for p in PACKAGE.rglob("*.py")}
        self.constants = {module: _constants(tree) for module, tree in trees.items()}
        self.sites = [site for module, tree in trees.items() for site in _walk(module, tree)]

    def model_calls(self) -> list[_Site]:
        """Every call of the model's four methods — on something named ``…llm`` (``ctx.llm``, ``self.ctx.llm``, a
        parameter ``llm``), never the provider class calling itself (``self.structured`` inside ``llm.py``)."""
        return [s for s in self.sites if s.method in _METHODS and isinstance(s.call.func, ast.Attribute)
                and ast.unparse(s.call.func.value).endswith("llm")]

    def resolve(self, node: ast.expr | None, site: _Site, seen: frozenset[str] = frozenset()) -> set[str]:
        if node is None:
            raise _Unresolved(f"{site.module}:{site.call.lineno}: no seam argument")
        if (found := _strings(node)) is not None:
            return set(found)
        if isinstance(node, ast.Name):
            if node.id in self.constants[site.module]:
                return set(self.constants[site.module][node.id])
            params = _parameters(site.function)
            if node.id in params and isinstance(site.function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return self._from_callers(site.function.name, params.index(node.id), node.id, site, seen)
        raise _Unresolved(f"{site.module}:{site.call.lineno}: {ast.unparse(node)}")

    def _from_callers(self, function: str, index: int, name: str, site: _Site, seen: frozenset[str]) -> set[str]:
        if function in seen:
            raise _Unresolved(f"{site.module}:{site.call.lineno}: {function} passes its seam around in a loop")
        callers = [s for s in self.sites if s.method == function and s.call is not site.call]
        if not callers:
            raise _Unresolved(f"{site.module}:{site.call.lineno}: nothing calls {function}")
        return {seam for caller in callers
                for seam in self.resolve(_argument(caller.call, index, name), caller, seen | {function})}


def _seams() -> dict[str, set[str]]:
    """``{method: the seams called with it}`` over the whole package."""
    found = _Seams()
    by_method: dict[str, set[str]] = {}
    for site in found.model_calls():
        declared = _DECLARED.get((site.module, site.qualname))
        named = set(declared) if declared is not None else found.resolve(_argument(site.call, 0, "seam"), site)
        by_method.setdefault(site.method, set()).update(named)
    return by_method


# ── asking the offline model ─────────────────────────────────────────────────


class _Anything(BaseModel):
    model_config = ConfigDict(extra="allow")


async def _page(_args: dict[str, Any]) -> str:
    return ""


_PAGE_TOOL = ToolSpec(name="fetch_page", description="", parameters={}, handler=_page)
# what the offline model says when a seam reaches none of its answers (``offline.OfflineLLM``)
_NO_ANSWER = ("offline mode has no fixture for seam {}", "offline mode has no fixture for search seam {}",
              "no strategy fixture for seam {}")


def _answers(tmp_path: Path, method: str, seam: str) -> bool:
    """Whether ``OfflineLLM`` has an answer for ``seam``. The probe's prompt is empty, so a seam answered per company
    or per page may still find no entry for it ("no assess fixture for ?"): that is an answer this prompt missed, not
    a seam the offline model does not know."""
    llm = OfflineLLM(Settings(offline=True, data_dir=tmp_path), 100.0)
    call = {"structured": lambda: llm.structured(seam, "", "", _Anything),
            "search": lambda: llm.search(seam, "", "", _Anything),
            "agent": lambda: llm.agent(seam, "", "", _Anything, tools=[_PAGE_TOOL]),
            "deep_search": lambda: llm.deep_search(seam, "", "", _Anything)}[method]
    try:
        asyncio.run(call())
    except ValueError as exc:
        return str(exc) not in {sentence.format(seam) for sentence in _NO_ANSWER}
    except Exception:           # noqa: BLE001 — past the seam's dispatch: its answer met the empty prompt
        return True
    return True


# ── the tests ────────────────────────────────────────────────────────────────


def test_the_seams_are_read_off_every_call_of_the_model_in_the_package():
    """The reader finds the seams it must — through a literal, a constant, a parameter, a declaration — so an empty or
    shrunken set cannot pass the coverage test below by finding nothing."""
    seams = _seams()
    assert {"product.model", "company.assess", "approach.draft", "doc.transcribe", "reddit.themes",   # literal,
            "hackernews.themes", "strategy.segments", "strategy.lite"} <= seams["structured"]  # constant, parameter
    assert {"seed.search", "signals.research", "reddit.search", "linkedin.company"} <= seams["search"]
    assert {"people.explore", *strategy.SPECIALISTS} <= seams["agent"] and seams["deep_search"] == {"seed.deep"}


def test_a_declared_call_is_still_one_the_reader_cannot_name_by_itself():
    """A declaration must not outlive its reason: the call it covers exists, and names its seam through an object."""
    found = _Seams()
    for (module, qualname), _names in _DECLARED.items():
        (site,) = [s for s in found.model_calls() if (s.module, s.qualname) == (module, qualname)]
        with pytest.raises(_Unresolved):
            found.resolve(_argument(site.call, 0, "seam"), site)


def test_the_probe_tells_a_seam_the_offline_model_does_not_know(tmp_path):
    assert not _answers(tmp_path, "structured", "no_such.seam") and not _answers(tmp_path, "search", "no_such.seam")
    assert _answers(tmp_path, "structured", "company.assess") and _answers(tmp_path, "search", "seed.search")


def test_every_seam_the_package_calls_has_an_offline_answer(tmp_path):
    unanswered = {seam for method, seams in _seams().items() for seam in seams if not _answers(tmp_path, method, seam)}
    assert unanswered == _FREE_TIER_ONLY, (
        f"no offline answer: {sorted(unanswered - _FREE_TIER_ONLY)} — add one to phiuto/offline.py and its fixture "
        f"under tests/fixtures/llm; answered now, so no longer exempt: {sorted(_FREE_TIER_ONLY - unanswered)}")


def test_offline_mode_builds_no_free_tier_so_no_offline_run_reaches_the_free_tiers_seams(tmp_path):
    """``Discovery.has_free_tiers`` (a register or the free search) gates the discovery plan, and the free search
    gates the free signal research: with the operator's settings for both, offline mode still builds neither."""
    settings = Settings(offline=True, data_dir=tmp_path, registers=True, searxng_url="https://searx.example")
    sources = make_sources(settings, Store(settings.db_path))
    assert (sources.registers, sources.web, sources.jobs, sources.free_search) == ([], None, None, None)
