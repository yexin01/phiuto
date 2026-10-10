"""S0-py: the engineering standards, checked mechanically over every module of ``phiuto.agent`` and ``phiuto.knowledge``.

Rules (ids of docs/superpowers/plans/2026-10-06-phiuto-superagent-engineering-standards.md):
PY-01 a module docstring. PY-02 ``from __future__ import annotations`` in every module other than an ``__init__.py`` that
defines a function, a class or an annotated name, and every parameter and return annotated (``self``/``cls`` of a method excepted). PY-03 ``@dataclass``
is ``frozen=True``. PY-04/05 only allow-listed pure calls run at import time (module level, class bodies, decorators,
default values), and nothing there opens a file, reads the environment, the clock or a random source, or touches a
socket. PY-06 no bare ``except:``, no handler whose body only passes, ``...`` or continues, ``except Exception`` only in
a function waived as a boundary. PY-07 a module <= 400 lines, a function <= 60 lines and <= 20 decision points. PY-08 no
mutable default, no ``global``. PY-09 no ``print``, ``breakpoint``, ``eval``, ``exec``, ``compile``, ``os.system``, no
import of ``pickle``, ``marshal``, ``subprocess``, ``socket``, ``urllib``, ``http``, ``ctypes``. PY-10 no float literal
in a comparison in ``limits.py`` or ``profiles.py``. PY-17 an ``__init__.py`` defines no function but a lazy
``__getattr__``; no module star-imports or imports a ``_private`` name. DOC-02 every top-level numeric constant of
``limits.py`` and ``profiles.py`` carries ``[A]``, ``[S]`` or ``[M]`` in a comment on its own lines or in the comment
block right above it.

``check_source(rel_path, source)`` is pure (text in, violations out, never raises); only the repository tests read files.
A rule is waived only by a ``WAIVERS`` entry ``(path, qualname, rule) -> "reason [YYYY-MM-DD]"`` plus a ledger line.
``PLAN_FINDINGS`` holds violations reported to a plan's owner: an OPEN one is a strict xfail that turns red the day the
plan's code is fixed (then set ``is_open=False``); a FIXED one is a plain test that keeps it fixed. Every rule has a
negative control (TEST-06).

Mutations (plan S0, Task 1 Steps 6 to 16):
* seen red 2026-10-08: ``DECISIONS_MAX = 20`` -> ``200``  -> test_each_rule_flags_its_violation[PY-07-decisions]
* seen red 2026-10-08: the frozen check dropped  -> test_each_rule_flags_its_violation[PY-03-not-frozen]
* seen red 2026-10-08: private functions skipped by the annotation check  -> test_each_rule_flags_its_violation[PY-02-private-unannotated]
* seen red 2026-10-08: the bare-except check dropped  -> test_each_rule_flags_its_violation[PY-06-bare-except]
* seen red 2026-10-08: the silent-handler check dropped  -> test_each_rule_flags_its_violation[PY-06-silent-handler]
* seen red 2026-10-08: the import-time allow-list not consulted  -> test_each_rule_flags_its_violation[PY-04-unlisted-call]
* seen red 2026-10-08: function bodies treated as import time  -> test_each_rule_accepts_its_compliant_twin[PY-04-call-inside-a-function]
* seen red 2026-10-08: ``and``/``or`` operands not counted  -> test_the_decision_points_follow_the_standards_definition
* seen red 2026-10-08: the comment block above a constant ignored  -> test_each_rule_accepts_its_compliant_twin[DOC-02-tag-in-the-block-above]
* seen red 2026-10-08: the scan stops at the package's top directory  -> test_the_scan_finds_modules_in_subpackages_and_nothing_else
* seen red 2026-10-08: a waiver keyed without its rule  -> test_a_waiver_hides_only_its_own_rule_for_its_own_name
"""

from __future__ import annotations

import ast
import io
import re
import textwrap
import tokenize
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import pytest

BACKEND = Path(__file__).resolve().parent.parent
PACKAGES = ("phiuto/agent", "phiuto/knowledge")
MODULE = "<module>"

MODULE_LINES_MAX = 400  # PY-07
FUNCTION_LINES_MAX = 60  # PY-07
DECISIONS_MAX = 20  # PY-07: McCabe as the standards define it
PROVENANCE_FILES = frozenset({"limits.py", "profiles.py"})  # DOC-02 and PY-10 read these two names only
TAG = re.compile(r"\[[ASM]\]")
DATED = re.compile(r"\S.{9,}\[\d{4}-\d{2}-\d{2}\]\Z")
RULES = frozenset({"PY-00", "PY-01", "PY-02", "PY-03", "PY-04", "PY-06", "PY-07", "PY-08", "PY-09", "PY-10", "PY-17",
                   "DOC-02"})

# PY-04/05: the only calls that may run at import time. Each is pure: no file content, environment, clock or randomness.
# ``Path`` and ``Path().resolve`` locate the module's own data file (resolve reads no file content; the read itself is
# a load function's job); ``Field`` is pydantic's field declaration; ``.items``/``.keys``/``.values`` read a constant.
ALLOWED_AT_IMPORT = frozenset({
    "re.compile", "re.escape", "frozenset", "MappingProxyType", "types.MappingProxyType", "dataclass",
    "dataclasses.dataclass", "field", "dataclasses.field", "Field", "pydantic.Field", "object", "type", "set", "dict",
    "list", "tuple", "sorted", "Path", "Path().resolve",
})
READ_ONLY_METHODS = frozenset({"items", "keys", "values"})
DENIED_AT_IMPORT = re.compile(r"(open|os\.getenv|os\.environ(\..*)?|time\..*|(datetime\.)?(datetime\.(now|utcnow)|date\."
                              r"today)|random\..*|socket\..*)\Z")
BANNED_CALLS = frozenset({"print", "breakpoint", "eval", "exec", "compile"})  # PY-09
BANNED_MODULES = frozenset({"pickle", "marshal", "subprocess", "socket", "urllib", "http", "ctypes", "os.system"})
MUTABLE_FACTORIES = frozenset({"list", "dict", "set", "bytearray", "defaultdict", "collections.defaultdict", "deque",
                               "collections.deque", "OrderedDict", "collections.OrderedDict", "Counter",
                               "collections.Counter"})  # PY-08
BROAD = frozenset({"Exception", "BaseException", "builtins.Exception", "builtins.BaseException"})  # PY-06


@dataclass(frozen=True)
class PlanFinding:
    """A violation in a plan's own code, reported to its owner. ``witness`` is text the finished module holds whether or
    not the finding is fixed, so the xfail runs only once the code it is about has been written."""

    finding: str
    witness: str
    reason: str
    is_open: bool


# (path relative to backend/, qualname or "<module>", rule) -> "reason [YYYY-MM-DD]".
WAIVERS: Mapping[tuple[str, str, str], str] = MappingProxyType({
    ("phiuto/knowledge/sources.py", "Source", "PY-03"): "finding S0-04, ruled by the controller: mutable on purpose for "
    "cited and withheld only, every other field sealed by __setattr__, as its docstring says [2026-10-07]",
})

# Violations reported to the plans' owners on 2026-10-07 (plan S0, "Plan findings"); all fixed in the plans by then, so each
# is now a plain test that keeps it fixed. A new finding is added with is_open=True (a strict xfail) until its plan is fixed.
PLAN_FINDINGS: Mapping[tuple[str, str, str], PlanFinding] = MappingProxyType({
    ("phiuto/agent/actions.py", MODULE, "PY-04"): PlanFinding(
        "S0-01", "def validate_intent(", "BE0 Task 6 read data/agent_actions.json at import; now load_table [2026-10-07]",
        False),
    ("phiuto/agent/actions.py", "validate_intent", "PY-06"): PlanFinding(
        "S0-02", "def validate_intent(", "BE0 Task 6 had `except ValueError: continue`; now _parse_args [2026-10-07]", False),
    ("phiuto/agent/chatnet.py", "public_chat_block", "PY-02"): PlanFinding(
        "S0-03", "def public_chat_block(", "BE0 Task 4 left `**rules` unannotated; now `**rules: Any` [2026-10-07]", False),
    **{("phiuto/knowledge/limits.py", name, "DOC-02"): PlanFinding(
        "S0-05", f"{name} = ", f"K0a Task 1 left {name} without a provenance tag; now tagged [2026-10-07]", False)
       for name in ("TRUSTED_WEB_MARGIN_S", "QUOTE_TEXT_MAX", "QUOTE_MAX_WORDS", "FENCE_MAX_CHARS", "FENCE_INPUT_MAX",
                    "SNIPPET_MAX", "NORMALISE_SLICE")},
    ("phiuto/knowledge/__init__.py", MODULE, "PY-02"): PlanFinding(
        "S0-06", "def __getattr__(", "K0 Task 4: __getattr__ fully annotated; an __init__ needs no future import [2026-10-07]",
        False),
})
OPEN_FINDINGS = frozenset(k for k, f in PLAN_FINDINGS.items() if f.is_open)


@dataclass(frozen=True)
class Violation:
    """One broken rule: where (``path``, ``line``, ``name`` = the enclosing qualname or ``<module>``) and why."""

    rule: str
    path: str
    line: int
    name: str
    detail: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.path, self.name, self.rule)

    def __str__(self) -> str:
        return f"{self.path}:{self.line} {self.rule} {self.name}: {self.detail}"


# ---- the checker ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Scoped:
    """An AST node, the qualname of its innermost def or class, and whether it runs when the module is imported."""

    node: ast.AST
    scope: str
    at_import: bool


def _inner(scope: str, name: str) -> str:
    return name if scope == MODULE else f"{scope}.{name}"


def _children(item: Scoped) -> list[Scoped]:
    """The children of one node with their scope. Decorators, bases and default values run in the enclosing scope (at
    import time for a top-level def); a function or lambda body never runs at import; a class body does."""
    node, scope, at_import = item.node, item.scope, item.at_import
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        outer = [*getattr(node, "decorator_list", []), *node.args.defaults, *(d for d in node.args.kw_defaults if d)]
        body = [node.body] if isinstance(node, ast.Lambda) else node.body
        inner = scope if isinstance(node, ast.Lambda) else _inner(scope, node.name)
        return [*(Scoped(c, scope, at_import) for c in outer), *(Scoped(b, inner, False) for b in body)]
    if isinstance(node, ast.ClassDef):
        outer = [*node.decorator_list, *node.bases, *(k.value for k in node.keywords)]
        inner = _inner(scope, node.name)
        return [*(Scoped(c, scope, at_import) for c in outer), *(Scoped(b, inner, at_import) for b in node.body)]
    return [Scoped(c, scope, at_import) for c in ast.iter_child_nodes(node)]


def scoped_nodes(tree: ast.Module) -> list[Scoped]:
    """Every node of ``tree`` with its scope, in source order; iterative, so a deeply nested expression cannot exhaust
    the recursion limit."""
    out: list[Scoped] = []
    stack = [Scoped(stmt, MODULE, True) for stmt in reversed(tree.body)]
    while stack:
        item = stack.pop()
        out.append(item)
        stack.extend(reversed(_children(item)))
    return out


def dotted(node: ast.AST) -> str:
    """``a.b.c`` for a name or an attribute chain, ``f().m`` for a method of a call's result, ``<literal>.m`` for a method
    of a literal, ``""`` for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        base = dotted(node.func)
        return f"{base}()" if base else ""
    if isinstance(node, ast.Attribute):
        base = "<literal>" if isinstance(node.value, ast.Constant) else dotted(node.value)
        return f"{base}.{node.attr}" if base else ""
    return ""


def functions(nodes: list[Scoped]) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef, bool]]:
    """(qualname, node, is_method) of every def, nested ones included."""
    class_names = {_inner(s.scope, s.node.name) for s in nodes if isinstance(s.node, ast.ClassDef)}
    for s in nodes:
        if isinstance(s.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield _inner(s.scope, s.node.name), s.node, s.scope in class_names


def decision_points(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """McCabe as the standards count it: 1, plus each if/elif, for, while, except handler, conditional expression,
    comprehension ``for`` and ``if``, extra ``and``/``or`` operand and ``match`` case. A nested def or class is scored
    on its own and not here; a lambda is part of its function."""
    total = 1
    stack: list[ast.AST] = list(fn.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.match_case)):
            total += 1
        elif isinstance(node, ast.comprehension):
            total += 1 + len(node.ifs)
        elif isinstance(node, ast.BoolOp):
            total += len(node.values) - 1
        stack.extend(ast.iter_child_nodes(node))
    return total


def _docstring(path: str, tree: ast.Module) -> list[Violation]:
    if ast.get_docstring(tree):
        return []
    return [Violation("PY-01", path, 1, MODULE, "the module has no docstring stating its contract")]


def _future(path: str, tree: ast.Module, nodes: list[Scoped]) -> bool:
    """True when the module has the future import, has nothing that could carry an annotation, or is an ``__init__.py``
    (PY-17 leaves it at most a lazy ``__getattr__``, and K0a's layering test forbids any module-level import there)."""
    annotatable = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.AnnAssign)
    if path.endswith("__init__.py") or not any(isinstance(s.node, annotatable) for s in nodes):
        return True
    return any(isinstance(s, ast.ImportFrom) and s.module == "__future__" and any(a.name == "annotations" for a in
               s.names) for s in tree.body)


def _annotations(path: str, tree: ast.Module, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    if not _future(path, tree, nodes):
        found.append(Violation("PY-02", path, 1, MODULE, "no `from __future__ import annotations`"))
    for name, fn, is_method in functions(nodes):
        args = [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]
        args += [a for a in (fn.args.vararg, fn.args.kwarg) if a is not None]
        if is_method and args and args[0].arg in ("self", "cls"):
            args = args[1:]
        bare = [a.arg for a in args if a.annotation is None]
        if bare:
            found.append(Violation("PY-02", path, fn.lineno, name, f"unannotated parameter(s) {', '.join(bare)}"))
        if fn.returns is None:
            found.append(Violation("PY-02", path, fn.lineno, name, "no return annotation"))
    return found


def _is_dataclass(dec: ast.expr) -> bool:
    return dotted(dec.func if isinstance(dec, ast.Call) else dec) in ("dataclass", "dataclasses.dataclass")


def _is_frozen(dec: ast.expr) -> bool:
    return isinstance(dec, ast.Call) and any(k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is
                                             True for k in dec.keywords)


def _frozen_classes(nodes: list[Scoped]) -> frozenset[str]:
    """Qualnames of the classes of this module declared ``@dataclass(frozen=True)``."""
    return frozenset(_inner(s.scope, s.node.name) for s in nodes if isinstance(s.node, ast.ClassDef)
                     and any(_is_dataclass(d) and _is_frozen(d) for d in s.node.decorator_list))


def _frozen(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    for s in nodes:
        if isinstance(s.node, ast.ClassDef):
            for dec in s.node.decorator_list:
                if _is_dataclass(dec) and not _is_frozen(dec):
                    found.append(Violation("PY-03", path, s.node.lineno, _inner(s.scope, s.node.name),
                                           "a dataclass that is not frozen=True"))
    return found


def _allowed_at_import(name: str, own_values: frozenset[str]) -> bool:
    """A call that may run at import: allow-listed, a method of a literal, a read-only view of a constant, or the
    constructor of one of this module's own frozen dataclasses."""
    method = name.rsplit(".", 1)[-1]
    return (name in ALLOWED_AT_IMPORT or name.startswith("<literal>.") or name in own_values
            or ("." in name and "(" not in name and method in READ_ONLY_METHODS))


def _import_time(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    own_values = _frozen_classes(nodes)
    for s in nodes:
        if not s.at_import:
            continue
        if isinstance(s.node, ast.Attribute) and dotted(s.node) == "os.environ":
            found.append(Violation("PY-04", path, s.node.lineno, s.scope, "os.environ read at import time"))
        if not isinstance(s.node, ast.Call):
            continue
        name = dotted(s.node.func)
        if DENIED_AT_IMPORT.match(name):
            found.append(Violation("PY-04", path, s.node.lineno, s.scope, f"{name}() at import time: I/O, clock or random"))
        elif not _allowed_at_import(name, own_values):
            found.append(Violation("PY-04", path, s.node.lineno, s.scope,
                                   f"{name or 'an expression'}() at import time is not in ALLOWED_AT_IMPORT"))
    return found


def _is_silent(body: list[ast.stmt]) -> bool:
    return all(isinstance(b, (ast.Pass, ast.Continue)) or (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant)
                                                           and b.value.value is Ellipsis) for b in body)


def _caught(handler: ast.ExceptHandler) -> list[str]:
    kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return [dotted(k) for k in kinds if k is not None]


def _handlers(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    for s in nodes:
        h = s.node
        if not isinstance(h, ast.ExceptHandler):
            continue
        if h.type is None:
            found.append(Violation("PY-06", path, h.lineno, s.scope, "a bare `except:`"))
        if _is_silent(h.body):
            found.append(Violation("PY-06", path, h.lineno, s.scope, "a handler whose body only passes or continues"))
        broad = sorted(BROAD.intersection(_caught(h)))
        if broad:
            found.append(Violation("PY-06", path, h.lineno, s.scope, f"`except {broad[0]}` outside a waived boundary"))
    return found


def _size(path: str, source: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    lines = len(source.splitlines())
    if lines > MODULE_LINES_MAX:
        found.append(Violation("PY-07", path, 1, MODULE, f"{lines} lines > {MODULE_LINES_MAX}"))
    for name, fn, _ in functions(nodes):
        length = (fn.end_lineno or fn.lineno) - fn.lineno + 1
        if length > FUNCTION_LINES_MAX:
            found.append(Violation("PY-07", path, fn.lineno, name, f"{length} lines > {FUNCTION_LINES_MAX}"))
        points = decision_points(fn)
        if points > DECISIONS_MAX:
            found.append(Violation("PY-07", path, fn.lineno, name, f"{points} decision points > {DECISIONS_MAX}"))
    return found


def _is_mutable(default: ast.expr) -> bool:
    if isinstance(default, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    return isinstance(default, ast.Call) and dotted(default.func) in MUTABLE_FACTORIES


def _state(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    for s in nodes:
        if isinstance(s.node, ast.Global):
            found.append(Violation("PY-08", path, s.node.lineno, s.scope, f"`global {', '.join(s.node.names)}`"))
        if isinstance(s.node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            defaults = [*s.node.args.defaults, *(d for d in s.node.args.kw_defaults if d)]
            if any(_is_mutable(d) for d in defaults):
                name = s.scope if isinstance(s.node, ast.Lambda) else _inner(s.scope, s.node.name)
                found.append(Violation("PY-08", path, s.node.lineno, name, "a mutable default argument"))
    return found


def _imported(node: ast.AST) -> set[str]:
    """The banned modules an import statement loads (``os.system`` counts as one)."""
    if isinstance(node, ast.Import):
        loaded = {a.name.split(".")[0] for a in node.names}
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        loaded = {node.module.split(".")[0], *(f"{node.module}.{a.name}" for a in node.names)}
    else:
        return set()
    return loaded & BANNED_MODULES


def _banned(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    for s in nodes:
        n = s.node
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in BANNED_CALLS:
            found.append(Violation("PY-09", path, n.lineno, s.scope, f"a call to {n.func.id}()"))
        if isinstance(n, ast.Attribute) and dotted(n) == "os.system":
            found.append(Violation("PY-09", path, n.lineno, s.scope, "os.system"))
        bad = sorted(_imported(n))
        if bad:
            found.append(Violation("PY-09", path, getattr(n, "lineno", 1), s.scope, f"imports {', '.join(bad)}"))
    return found


def _float_compares(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    for s in nodes:
        if isinstance(s.node, ast.Compare):
            operands = [s.node.left, *s.node.comparators]
            if any(isinstance(o, ast.Constant) and isinstance(o.value, float) for o in operands):
                found.append(Violation("PY-10", path, s.node.lineno, s.scope, "a float literal in a comparison"))
    return found


def _package_api(path: str, nodes: list[Scoped]) -> list[Violation]:
    found: list[Violation] = []
    for s in nodes:
        n = s.node
        if isinstance(n, ast.ImportFrom):
            if any(a.name == "*" for a in n.names):
                found.append(Violation("PY-17", path, n.lineno, s.scope, "a star import"))
            private = [a.name for a in n.names if a.name.startswith("_") and not a.name.endswith("__")]
            if private:
                found.append(Violation("PY-17", path, n.lineno, s.scope, f"imports private {', '.join(private)}"))
        is_def = isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        if is_def and path.endswith("__init__.py") and _inner(s.scope, n.name) != "__getattr__":
            found.append(Violation("PY-17", path, n.lineno, _inner(s.scope, n.name), "a function body in __init__.py"))
    return found


def _comments(source: str) -> dict[int, str]:
    """Line number -> the comment on that line (tokenize, so a ``#`` inside a string is not a comment)."""
    out: dict[int, str] = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                out[tok.start[0]] = tok.string
    except (tokenize.TokenError, SyntaxError):
        return {}  # ast.parse accepted it, so this is unreachable in practice; no comment means "untagged", never a pass
    return out


def _numeric(node: ast.expr) -> bool:
    """A number: numeric literals and names combined by arithmetic, at least one literal (bools excluded)."""
    leaves = [n for n in ast.walk(node) if not isinstance(n, (ast.BinOp, ast.UnaryOp, ast.operator, ast.unaryop,
                                                                  ast.Load))]
    literal = [n for n in leaves if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, complex))
               and not isinstance(n.value, bool)]
    return bool(literal) and all(isinstance(n, ast.Name) or n in literal for n in leaves)


def _tagged(stmt: ast.stmt, lines: list[str], comments: dict[int, str]) -> bool:
    if any(TAG.search(comments.get(n, "")) for n in range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1)):
        return True
    above = stmt.lineno - 1
    while above >= 1 and lines[above - 1].lstrip().startswith("#"):
        if TAG.search(comments.get(above, "")):
            return True
        above -= 1
    return False


def _provenance(path: str, source: str, tree: ast.Module) -> list[Violation]:
    found: list[Violation] = []
    comments, lines = _comments(source), source.splitlines()
    for stmt in tree.body:
        value = stmt.value if isinstance(stmt, (ast.Assign, ast.AnnAssign)) else None
        if value is None or not _numeric(value) or _tagged(stmt, lines, comments):
            continue
        targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
        name = ", ".join(dotted(t) or "?" for t in targets)
        found.append(Violation("DOC-02", path, stmt.lineno, name, "a numeric constant without [A], [S] or [M]"))
    return found


def check_source(rel_path: str, source: str) -> list[Violation]:
    """Every violation of the rules above in one module's source text, sorted by line. Pure; never raises: a module
    that does not parse is one ``PY-00`` violation."""
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError, RecursionError) as exc:
        return [Violation("PY-00", rel_path, getattr(exc, "lineno", None) or 1, MODULE, "the module does not parse")]
    nodes = scoped_nodes(tree)
    found = [*_docstring(rel_path, tree), *_annotations(rel_path, tree, nodes), *_frozen(rel_path, nodes),
             *_import_time(rel_path, nodes), *_handlers(rel_path, nodes), *_size(rel_path, source, nodes),
             *_state(rel_path, nodes), *_banned(rel_path, nodes), *_package_api(rel_path, nodes)]
    if Path(rel_path).name in PROVENANCE_FILES:
        found += [*_float_compares(rel_path, nodes), *_provenance(rel_path, source, tree)]
    return sorted(found, key=lambda v: (v.line, v.rule, v.name, v.detail))


def apply_waivers(found: list[Violation], waivers: Mapping[tuple[str, str, str], object]) -> list[Violation]:
    """The violations no waiver names; a waiver hides exactly its own (path, qualname, rule)."""
    return [v for v in found if v.key not in waivers]


def module_files(backend: Path) -> list[str]:
    """Every ``*.py`` under the two packages that exists now, relative to ``backend``, sorted."""
    found = [p for pkg in PACKAGES for p in (backend / pkg).rglob("*.py") if "__pycache__" not in p.parts]
    return sorted(p.relative_to(backend).as_posix() for p in found)


# ---- end of the checker -------------------------------------------------------------------------------------


# ---- negative controls (TEST-06): each rule flags its synthetic violation and accepts its compliant twin ----------

HEAD = '"""Doc."""\n\nfrom __future__ import annotations\n\n'

BAD: Mapping[str, tuple[str, str, str]] = MappingProxyType({  # id -> (file name, source, "RULE qualname" reported)
    "PY-00-syntax-error": ("m.py", HEAD + "def f(:\n", "PY-00 <module>"),
    "PY-01-no-docstring": ("m.py", "from __future__ import annotations\n", "PY-01 <module>"),
    "PY-02-no-future-import": ("m.py", '"""Doc."""\n\n\ndef f() -> None:\n    pass\n', "PY-02 <module>"),
    "PY-02-public-unannotated": ("m.py", HEAD + "def f(x) -> int:\n    return x\n", "PY-02 f"),
    "PY-02-private-unannotated": ("m.py", HEAD + "def _f(x) -> int:\n    return x\n", "PY-02 _f"),
    "PY-02-method-unannotated": ("m.py", HEAD + "class C:\n    def m(self, x) -> None:\n        pass\n", "PY-02 C.m"),
    "PY-02-kwargs-unannotated": ("m.py", HEAD + "def f(**rules) -> None:\n    pass\n", "PY-02 f"),
    "PY-03-not-frozen": ("m.py", HEAD + "from dataclasses import dataclass\n\n\n@dataclass\nclass C:\n    x: int\n",
                         "PY-03 C"),
    "PY-03-frozen-false": ("m.py", HEAD + "import dataclasses\n\n\n@dataclasses.dataclass(frozen=False)\nclass C:\n"
                           "    x: int\n", "PY-03 C"),
    "PY-04-open-at-import": ("m.py", HEAD + "DATA = open('x').read()\n", "PY-04 <module>"),
    "PY-04-a-file-read-at-import": ("m.py", HEAD + "from pathlib import Path\n\nTEXT = Path(__file__).read_text()\n",
                                    "PY-04 <module>"),
    "PY-04-environ-at-import": ("m.py", HEAD + "import os\n\nFLAG = os.environ.get('X', '')\n", "PY-04 <module>"),
    "PY-04-clock-in-a-class-body": ("m.py", HEAD + "import time\n\n\nclass C:\n    T = time.time()\n", "PY-04 C"),
    "PY-04-random-in-a-default": ("m.py", HEAD + "import random\n\n\ndef f(x: float = random.random()) -> float:\n"
                                  "    return x\n", "PY-04 <module>"),
    "PY-04-unlisted-call": ("m.py", HEAD + "import logging\n\nLOG = logging.getLogger(__name__)\n", "PY-04 <module>"),
    "PY-06-bare-except": ("m.py", HEAD + "def f() -> int:\n    try:\n        return 1\n    except:\n        return 2\n",
                          "PY-06 f"),
    "PY-06-silent-handler": ("m.py", HEAD + "def f(xs: list[str]) -> None:\n    for x in xs:\n        try:\n"
                             "            int(x)\n        except ValueError:\n            continue\n", "PY-06 f"),
    "PY-06-broad-in-a-tuple": ("m.py", HEAD + "def f() -> int:\n    try:\n        return 1\n    except (KeyError, "
                               "Exception):\n        return 2\n", "PY-06 f"),
    "PY-07-module-too-long": ("m.py", HEAD + "X = 1\n" * 400, "PY-07 <module>"),
    "PY-07-function-too-long": ("m.py", HEAD + "def f() -> int:\n" + "    x = 1\n" * 59 + "    return x\n", "PY-07 f"),
    "PY-07-decisions": ("m.py", HEAD + "def f(x: int) -> int:\n" + "    if x:\n        x += 1\n" * 20 + "    return x\n",
                        "PY-07 f"),
    "PY-08-mutable-default": ("m.py", HEAD + "def f(x: list[int] = []) -> int:\n    return len(x)\n", "PY-08 f"),
    "PY-08-mutable-factory-default": ("m.py", HEAD + "def f(*, x: dict[str, int] = dict()) -> int:\n    return len(x)\n",
                                      "PY-08 f"),
    "PY-08-global": ("m.py", HEAD + "N = 0\n\n\ndef f() -> None:\n    global N\n    N = 1\n", "PY-08 f"),
    "PY-09-print": ("m.py", HEAD + "def f() -> None:\n    print('x')\n", "PY-09 f"),
    "PY-09-eval": ("m.py", HEAD + "def f(s: str) -> object:\n    return eval(s)\n", "PY-09 f"),
    "PY-09-urllib-submodule": ("m.py", HEAD + "import urllib.parse\n", "PY-09 <module>"),
    "PY-09-from-http": ("m.py", HEAD + "from http import client\n", "PY-09 <module>"),
    "PY-09-second-name-of-an-import": ("m.py", HEAD + "import re, socket\n", "PY-09 <module>"),
    "PY-09-os-system": ("m.py", HEAD + "import os\n\n\ndef f() -> None:\n    os.system('x')\n", "PY-09 f"),
    "PY-10-float-compare": ("profiles.py", HEAD + "def f(x: float) -> bool:\n    return x < 0.5\n", "PY-10 f"),
    "PY-17-function-in-init": ("pkg/__init__.py", HEAD + "def helper() -> None:\n    return None\n", "PY-17 helper"),
    "PY-17-star-import": ("m.py", HEAD + "from .x import *\n", "PY-17 <module>"),
    "PY-17-private-import": ("m.py", HEAD + "from .x import _hidden\n", "PY-17 <module>"),
    "DOC-02-untagged-constant": ("limits.py", HEAD + "# a cap\nCAP = 10\n", "DOC-02 CAP"),
    "DOC-02-tag-two-lines-up-behind-code": ("limits.py", HEAD + "A = 1  # [S]\nB = 2\n", "DOC-02 B"),
})

GOOD: Mapping[str, tuple[str, str]] = MappingProxyType({  # id -> (file name, source with no violation at all)
    "PY-02-docstring-only-package": ("pkg/__init__.py", '"""A package: nothing to annotate."""\n'),
    "PY-02-method-self-and-cls": ("m.py", HEAD + "class C:\n    def m(self) -> None:\n        pass\n\n"
                                  "    @classmethod\n    def k(cls) -> None:\n        pass\n"),
    "PY-02-every-kind-of-parameter": ("m.py", HEAD + "def f(a: int, /, b: int, *c: int, d: int, **e: int) -> None:\n"
                                      "    pass\n"),
    "PY-03-frozen": ("m.py", HEAD + "from dataclasses import dataclass, field\n\n\n@dataclass(frozen=True)\nclass C:\n"
                     "    x: tuple[int, ...] = field(default=())\n\n\nDEFAULT = C()\n"),
    "PY-04-allowed-constants": ("m.py", HEAD + "import re\nfrom pathlib import Path\nfrom types import MappingProxyType\n\n"
                                "PAT = re.compile('a+' + re.escape('.'))\nNAMES = frozenset({'a'})\n"
                                "TABLE = MappingProxyType({'a': 1})\nKEYS = frozenset(TABLE.keys())\n"
                                "ORDER = tuple(sorted(NAMES))\nJOINED = '|'.join(ORDER)\n"
                                "DATA = Path(__file__).resolve().parent / 'data' / 'x.json'\n"),
    "PY-04-call-inside-a-function": ("m.py", HEAD + "import time\n\n\ndef now() -> float:\n    return time.time()\n"),
    "PY-06-typed-handler": ("m.py", HEAD + "def f(s: str) -> int:\n    try:\n        return int(s)\n"
                            "    except ValueError:\n        return 0\n"),
    "PY-07-at-the-thresholds": ("m.py", HEAD + "def f(x: int) -> int:\n" + "    if x:\n        x += 1\n" * 19
                                + "    return x\n" + "\n" * (400 - 46)),
    "PY-08-immutable-defaults": ("m.py", HEAD + "def f(x: tuple[int, ...] = (), y: frozenset[str] = frozenset()) -> int:"
                                 "\n    return len(x) + len(y)\n"),
    "PY-09-re-compile-is-not-compile": ("m.py", HEAD + "import re\n\nPAT = re.compile('a')\n"),
    "PY-10-integer-compare": ("profiles.py", HEAD + "def f(x: int) -> bool:\n    return x < 5\n"),
    "PY-02-init-with-a-lazy-getattr-and-no-imports": ("pkg/__init__.py", '"""A package."""\n\n\ndef __getattr__(name: str) '
                                                      '-> object:\n    raise AttributeError(name)\n'),
    "PY-17-lazy-getattr-in-init": ("pkg/__init__.py", HEAD + "def __getattr__(name: str) -> object:\n"
                                   "    raise AttributeError(name)\n"),
    "DOC-02-tag-on-the-line": ("limits.py", HEAD + "CAP = 10  # [S]\nMICRO = 1_000 * CAP  # [A] micro-euros\n"),
    "DOC-02-tag-in-the-block-above": ("profiles.py", HEAD + "# [S] the starting value, to calibrate\n# from the first run\n"
                                      "CAP = 10\n"),
    "DOC-02-only-in-its-two-files": ("other.py", HEAD + "CAP = 10\n"),
})


def _reported(found: list[Violation]) -> set[str]:
    return {f"{v.rule} {v.name}" for v in found}


@pytest.mark.parametrize("case", sorted(BAD))
def test_each_rule_flags_its_violation(case: str) -> None:
    name, source, expected = BAD[case]
    found = check_source(name, source)
    assert expected in _reported(found), [str(v) for v in found]


@pytest.mark.parametrize("case", sorted(GOOD))
def test_each_rule_accepts_its_compliant_twin(case: str) -> None:
    name, source = GOOD[case]
    found = check_source(name, source)
    assert found == [], [str(v) for v in found]


def test_the_decision_points_follow_the_standards_definition() -> None:
    source = textwrap.dedent('''\
        def f(xs: list[int], a: bool, b: bool, c: bool) -> int:
            if a and b or c:
                return 1
            elif a:
                return 2
            for x in xs:
                while x:
                    x -= 1
            try:
                pass
            except ValueError:
                return 3
            y = [v for v in xs if v if v > 1]
            z = 1 if a else 2
            match y:
                case []:
                    return 4
                case _:
                    return z

            def inner(q: int) -> int:
                return q if q else 0
            return inner(0)
        ''')
    fn = ast.parse(source).body[0]
    assert isinstance(fn, ast.FunctionDef)
    # 1 + if + elif + for + while + except + comprehension (1 + 2 ifs) + ternary + 2 cases + 2 (and/or operands) = 14;
    # the nested def's ternary is its own function's
    assert decision_points(fn) == 14


def test_a_module_that_does_not_parse_is_one_violation_and_never_an_exception() -> None:
    deep = "X = " + " + ".join(["1"] * 20_000) + "\n"  # deeper than the parser's recursion limit
    for source in ("def f(:\n", "x = 1\U00000000\n", "\U0000feff", "", "\U0000d800 = 1\n", deep):
        found = check_source("limits.py", source)
        assert all(v.rule in RULES for v in found), [str(v) for v in found]


def test_the_scan_finds_modules_in_subpackages_and_nothing_else(tmp_path: Path) -> None:
    for rel in ("phiuto/agent/a.py", "phiuto/agent/sub/b.py", "phiuto/knowledge/__init__.py", "phiuto/other.py",
                "phiuto/agent/__pycache__/a.cpython-313.py", "phiuto/agent/notes.txt", "phiuto/agent/c.py.wip"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("")
    assert module_files(tmp_path) == ["phiuto/agent/a.py", "phiuto/agent/sub/b.py", "phiuto/knowledge/__init__.py"]


def test_the_scan_of_an_absent_package_is_empty_not_an_error(tmp_path: Path) -> None:
    assert module_files(tmp_path) == []


def test_a_waiver_hides_only_its_own_rule_for_its_own_name() -> None:
    found = check_source("m.py", HEAD + "def f(x) -> int:\n    print(x)\n    return x\n")
    kept = apply_waivers(found, {("m.py", "f", "PY-09"): "test [2026-10-07]"})
    assert _reported(kept) == {"PY-02 f"}
    assert apply_waivers(found, {("m.py", "g", "PY-09"): "test [2026-10-07]"}) == found


def test_every_waiver_and_plan_finding_names_a_rule_a_reason_and_a_date() -> None:
    reasons = {**WAIVERS, **{k: f.reason for k, f in PLAN_FINDINGS.items()}}
    for (path, name, rule), reason in reasons.items():
        assert path.startswith(PACKAGES) and name and rule in RULES, (path, name, rule)
        assert DATED.match(reason), reason


# ---- the repository: every module that exists now ---------------------------------------------------------------

FILES = module_files(BACKEND)
NONE_YET = pytest.param("", marks=pytest.mark.skip(reason="no module under phiuto/agent or phiuto/knowledge exists yet"))


@pytest.mark.parametrize("rel", FILES or [NONE_YET], ids=FILES or ["none"])
def test_the_module_obeys_the_standards(rel: str) -> None:
    found = apply_waivers(check_source(rel, (BACKEND / rel).read_text(encoding="utf-8")), WAIVERS)
    open_ones = [str(v) for v in found if v.key not in OPEN_FINDINGS]
    assert open_ones == [], "\n".join(open_ones)


@pytest.mark.parametrize("rel", FILES or [NONE_YET], ids=FILES or ["none"])
def test_every_waiver_of_the_module_still_matches_a_violation(rel: str) -> None:
    source = (BACKEND / rel).read_text(encoding="utf-8")
    if "raise NotImplementedError" in source:
        pytest.skip(f"{rel} is a stub: its task has not written the code a waiver is about yet")
    keys = {v.key for v in check_source(rel, source)}
    stale = [k for k in WAIVERS if k[0] == rel and k not in keys]
    assert stale == [], f"remove these waivers, the code no longer needs them: {stale}"


def _finding_params() -> list[object]:
    """One case per plan finding: a strict xfail while it is open, a plain test once it is fixed."""
    return [pytest.param(k, id=f"{f.finding}-{k[0].rsplit('/', 1)[-1]}-{k[1]}-{k[2]}",
                         marks=[pytest.mark.xfail(strict=True, reason=f"{f.finding}: {f.reason}")] if f.is_open else [])
            for k, f in PLAN_FINDINGS.items()]


@pytest.mark.parametrize("key", _finding_params() or [pytest.param(("", "", ""), marks=pytest.mark.skip(
    reason="no plan finding is recorded"))])
def test_the_plan_code_meets_the_rule_a_finding_reports(key: tuple[str, str, str]) -> None:
    path, finding = BACKEND / key[0], PLAN_FINDINGS[key]
    source = path.read_text(encoding="utf-8") if path.exists() else ""
    if "raise NotImplementedError" in source or finding.witness not in source:
        pytest.skip(f"{key[0]}: the code {finding.finding} is about is not written yet")
    assert key not in {v.key for v in check_source(key[0], source)}
