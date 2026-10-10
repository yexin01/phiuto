# Standards Fitness Checks (S0) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Read the [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) and the [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) first. Steps use checkbox (`- [ ]`) syntax for tracking. This plan has NO commit steps: git is read-only, and each task ends with a Checkpoint.

**Goal:** Make the engineering standards real by checking them mechanically: one Python test file that reads every module of `backend/phiuto/agent/` and `backend/phiuto/knowledge/`, and one node test file that reads every file of `frontend/src/app/scout/agent/` and `frontend/src/app/scout/layout.tsx`. Every later task of the program runs both (protocol 12.1: "the S0 fitness checks ... that exist by then are green").

**Architecture:** Two self-contained test files, standard library and Node built-ins only. Each holds a pure checker (`check_source(rel_path, source)` in Python, `checkSource(file, src)` in TypeScript: source text in, violations out, no I/O), a negative control for every rule (TEST-06: a tiny synthetic source the rule must flag and a compliant twin it must accept), and a repository test that reads only the files that exist when it runs, so it is green on an empty or partial tree. Neither file imports the code it checks: Python parses with `ast` and `tokenize`; TypeScript runs a small tested lexer that blanks comments and literal text, then matches patterns. A rule is waived only by a named `WAIVERS` entry with a reason and a date. Violations found in the plans' own code are listed in `PLAN_FINDINGS`: while a finding is open it is a strict `xfail` (Python) or a `todo` test (node), so the suite stays green and the defect stays visible; once the plan's owner has fixed it, it stays as a plain test that keeps it fixed. On 2026-10-07 every finding was either fixed in its plan or ruled a waiver by the controller, so no `xfail` and no `todo` is open.

**Tech Stack:** Python 3.13 (`ast`, `tokenize`, `re`, `pathlib`) with pytest (already pinned); Node 24 or 25 (`node:test`, `node:assert`, `node:fs`, TypeScript by type stripping). No new dependency.

**Spec:** [engineering standards](2026-10-06-phiuto-superagent-engineering-standards.md) sections 2 (PY-01 to PY-10, PY-17), 3 (TS-01, TS-04, TS-06, TS-10), 7 (SEC-03), 9 (DOC-02) and 11 (the enforcement map rows "S0-py" and "S0-ts"); [execution protocol](2026-10-06-phiuto-superagent-execution-protocol.md) section 12.1; the [implementation index](2026-10-06-phiuto-superagent-implementation-index.md), order of the plans (S0 Task 1 after K0a Task 1, S0 Task 2 after FE0a Task 4).

**Depends on / feeds:** Depends on nothing at run time: the checks read whatever files exist. Plan versions checked: K0a, BE0, K0, FE0a and FE0b as they stood in `docs/superpowers/plans/` on 2026-10-07 after their owners fixed the S0 findings (sha256 prefixes: K0a `28cab552`, BE0 `df952bc4`, K0 `00903c9d`, FE0a `f85e4b3e`, FE0b `7ece2da7`). Feeds every later task of K0a, BE0, K0, FE0a, FE0b, X1, X2 and X3 (they run the two commands of Task 3), and the controller's task Definition of Done.

## Global Constraints

The index's "Global Constraints" bind every task here; read them there (`$WS/constraints.md`), they are not copied. The ones that bite in this plan:

- **Two new files, nothing else.** `backend/tests/test_agent_standards.py` and `tools/checks/agent/standards.test.ts`. No existing file is edited, and no plan's code is "fixed" here: a violation in a plan's code is a finding for that plan's owner (see `PLAN_FINDINGS`), never a waiver and never an edit.
- **Git is read-only** (`status`, `diff`, `log`, `show`, `ls-files`, `rev-parse`). No `add`, `commit`, `stash`, `checkout`, `restore`, `reset`, branch or worktree. Nothing is deleted: a half-built file is quarantined with `mv x x.wip`.
- **Every command** runs with `PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1` set (no stale bytecode can hide a mutant, nothing to delete). No `uv add`, `pip`, `uv run --with`, `npm install` or `npx`. Begin each command with `cd "$(git rev-parse --show-toplevel)"` (the shell's working directory drifts).
- **Never leave a red file in the shared tree.** Between Step 1 and Step 4 of each task the new file is red; keep that window inside the task, and if you cannot reach GREEN, `mv` the file to `.wip` and report BLOCKED.
- **Mutation procedure.** Apply the mutant with an exact-string `Edit` to the file this task created, run ONLY the named test, see it RED, restore with the inverse `Edit`, run it again and see it GREEN. The docstring (Python) or header comment (node) of each file already lists every row with `seen red 2026-10-07`: replace that date with yours when your run is red; if a row stays green, stop and report.
- **Invisible characters** are written as eight-digit escapes (`\U0000feff`); no raw invisible character and no key-shaped string appears in either file.

## Review Focus

Six ways a standards check fails silently or wastes everyone's time, most likely first. Each is pinned to a test.

1. **The checker is blind.** A rule that flags nothing makes every later "S0 green" meaningless. Every rule has a synthetic violation it must report: `test_each_rule_flags_its_violation[<rule case>]` (36 cases) and the node tests `negative control: <rule case>` (18 cases), plus eleven and ten mutation rows on the checkers themselves.
2. **The checker is too eager.** A false positive stops every task of three lanes. Each rule has a compliant twin that must give no violation at all: `re.compile` is not `compile`, `Path(__file__).resolve()` is not a file read, a method's `self` needs no annotation, `fetched`/`company`/`anyway` are not `fetch`/`any`, and the `=>` of an arrow inside a JSX attribute is not JSX text (`test_each_rule_accepts_its_compliant_twin[...]`, `negative control, compliant twin: ...`). The real plan code of all five plans was scanned (Task 1 Step 5, Task 2 Step 5): the only hits are the four waived ones (`Source` not frozen; the shells' clock reads; the reconnect jitter).
3. **A partial tree.** The checks run from K0a Task 1 on, when most files do not exist and some are stubs. The scan reads only what exists (`test_the_scan_of_an_absent_package_is_empty_not_an_error`), an empty tree skips with a printed reason (`none`), the node file skips only while `frontend/src/app/scout/agent` is absent, and a plan finding's test is skipped while its file is absent, a stub (`raise NotImplementedError`), or does not hold the code the finding is about yet (`test_the_plan_code_meets_the_rule_a_finding_reports`).
4. **An exception that outlives its reason.** A waiver whose code was fixed must go: `test_every_waiver_of_the_module_still_matches_a_violation` and `every waiver still matches a violation in a file that exists`. An open plan finding that gets fixed turns its strict xfail red (XPASS), so it is marked fixed the same day; a fixed one that comes back turns its plain test red (`test_the_plan_code_meets_the_rule_a_finding_reports[S0-0n-...]`). The waived `Math.random` is pinned to the jitter alone, and the turn id to `crypto.getRandomValues` (`SEC-03: the turn id is drawn from crypto.getRandomValues, and Math.random only feeds the jitter`).
5. **A word in a comment or a string is read as code** (TypeScript has no `ast` here). Pinned by the four `lexer:` tests: comments, strings and template text blanked while `${...}` stays code, a regex literal holding `//` and a quote, a slash after a value read as division, an apostrophe in JSX text (`can't`) not opening a string, nested templates.
6. **A hostile or broken module crashes the checker** instead of failing the test that names it. `test_a_module_that_does_not_parse_is_one_violation_and_never_an_exception` feeds a syntax error, a NUL, a BOM, an empty file, a lone surrogate and a 20,000-term expression (deeper than the parser's recursion limit): each is at most one `PY-00` violation, never an exception.

## File map

| File | Responsibility |
|---|---|
| `backend/tests/test_agent_standards.py` (about 700 lines) | S0-py: the pure checker (`check_source`, `decision_points`, `apply_waivers`, `module_files`), `WAIVERS` (one entry), `PLAN_FINDINGS` (eleven fixed entries), 58 rule tests, two tests per existing module, and one test per plan finding (a strict xfail while open, plain once fixed). Rules PY-01, 02, 03, 04/05, 06, 07, 08, 09, 10 (float comparisons in `limits.py` and `profiles.py`), 17 and DOC-02. |
| `tools/checks/agent/standards.test.ts` (about 385 lines) | S0-ts: the lexer (`lex`), the checker (`checkSource`, `scoutFiles`), `WAIVERS` (three entries), `PLAN_FINDINGS` (empty), 32 rule and lexer tests, one test over the whole scan, a stale-waiver test, the SEC-03 turn-id test and one `todo` test per open plan finding (none). Rules TS-01 (with the non-null `!`), TS-04, TS-06, TS-10 (a documented heuristic), SEC-03 and "no `console.`". |

Both files are run by name in Task 3's two commands and are also collected by the program's globs (`tests/test_agent_*.py`, `"tools/checks/agent/*.test.ts"`).

---

### Task 1: The Python fitness test (`test_agent_standards.py`)

**Files:** Create `backend/tests/test_agent_standards.py`.
**Interfaces:** Consumes no `phiuto` module (the checks parse source text; they never import the code they check). Produces, in `backend/tests/test_agent_standards.py`: `check_source(rel_path: str, source: str) -> list[Violation]` (pure, never raises; sorted by line); `decision_points(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int`; `apply_waivers(found: list[Violation], waivers: Mapping[tuple[str, str, str], object]) -> list[Violation]`; `module_files(backend: Path) -> list[str]`; `Violation(rule, path, line, name, detail)` (frozen; `.key == (path, name, rule)`); `PlanFinding(finding, witness, reason, is_open)` (frozen); `WAIVERS: Mapping[tuple[str, str, str], str]` (`(path relative to backend/, qualname or "<module>", rule) -> "reason [YYYY-MM-DD]"`; one entry: `knowledge/sources.py` `Source` PY-03, finding S0-04, ruled by the controller); `PLAN_FINDINGS: Mapping[tuple[str, str, str], PlanFinding]` (11 entries for the fixed findings S0-01, S0-02, S0-03, S0-05, S0-06, all `is_open=False`); `OPEN_FINDINGS: frozenset` (empty).

The rules as implemented (the docstring repeats them):

| Rule | What is flagged | Notes |
|---|---|---|
| PY-01 | a module without a docstring | |
| PY-02 | no `from __future__ import annotations` in a module (other than an `__init__.py`) that defines a function, a class or an annotated name; any parameter (positional-only, `*args`, keyword-only, `**kwargs`) or return without an annotation, private and nested functions included | `self`/`cls` as a method's first parameter is exempt; an `__init__.py` needs no future import (PY-17 leaves it at most a lazy `__getattr__`, and K0a's layering test forbids any module-level import there), but its functions are still fully annotated |
| PY-03 | `@dataclass` or `@dataclasses.dataclass` without `frozen=True` | |
| PY-04/05 | a call that runs at import time (module level, class bodies, decorators, default values) and is not allow-listed; `open`, `os.getenv`, `os.environ`, `time.*`, `datetime.now`/`utcnow`, `date.today`, `random.*`, `socket.*` there are reported as I/O, clock or random | allowed: `re.compile`, `re.escape`, `frozenset`, `MappingProxyType`, `dataclass`, `field`, pydantic `Field`, `object`, `type`, `set`, `dict`, `list`, `tuple`, `sorted`, `Path`, `Path(...).resolve` (locates the module's own data file; reads no content), a method of a literal (`"|".join`), `.items`/`.keys`/`.values` of a name, and the constructor of the module's own frozen dataclass (`P1 = Profile(...)`); a function body is never import time |
| PY-06 | a bare `except:`; a handler whose body is only `pass`, `...` or `continue`; `except Exception`/`BaseException` (alone or in a tuple) | the boundary that may catch `Exception` is named in `WAIVERS` |
| PY-07 | a module over 400 lines; a function over 60 lines (from its `def` line) or over 20 decision points | McCabe as the standards define it; a nested def or class is scored on its own, a lambda counts toward its function |
| PY-08 | a mutable default (`[]`, `{}`, a set, a comprehension, `list()`, `dict()`, `set()`, `bytearray()`, `defaultdict`, `deque`, `OrderedDict`, `Counter`); `global` | |
| PY-09 | a call to `print`, `breakpoint`, `eval`, `exec`, `compile`; `os.system`; an import of `pickle`, `marshal`, `subprocess`, `socket`, `urllib`, `http`, `ctypes` (any submodule, any position in the statement) | `re.compile` is not `compile` |
| PY-10 | a float literal in a comparison, in `limits.py` and `profiles.py` | the standards' "S0" half of PY-10 |
| PY-17 | a function in `__init__.py` other than a module-level `__getattr__`; a star import anywhere; `from x import _private` | |
| DOC-02 | a top-level numeric constant (numeric literals and names joined by arithmetic) in `limits.py` or `profiles.py` without `[A]`, `[S]` or `[M]` in a comment on its own lines or in the comment block directly above it | a constant directly below another constant needs its own tag |
| PY-00 | a module that does not parse | one violation, never an exception |

- [ ] **Step 0: Preflight (read-only).** `cd "$(git rev-parse --show-toplevel)" && ls backend/phiuto/knowledge/__init__.py backend/phiuto/knowledge/limits.py && ls backend/tests/test_agent_standards.py`. Expected: the first two paths are listed (K0a Task 1 has landed) and the third is `No such file or directory`. If the knowledge files are missing, K0a Task 1 has not landed: stop (BLOCKED). If the test file exists, a previous run left it: stop and ask the controller.

- [ ] **Step 1: Create the test file with a stub checker.** The tests are final; the checker section is a stub (its functions raise or return a wrong value), so Step 2 is RED on assertions and `NotImplementedError`, never on a collection or import error. Create `backend/tests/test_agent_standards.py` with exactly:

```python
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

Mutations seen red 2026-10-07 (plan S0, Task 1 Steps 6 to 16):
* ``DECISIONS_MAX = 20`` -> ``200``  -> test_each_rule_flags_its_violation[PY-07-decisions]
* the frozen check dropped  -> test_each_rule_flags_its_violation[PY-03-not-frozen]
* private functions skipped by the annotation check  -> test_each_rule_flags_its_violation[PY-02-private-unannotated]
* the bare-except check dropped  -> test_each_rule_flags_its_violation[PY-06-bare-except]
* the silent-handler check dropped  -> test_each_rule_flags_its_violation[PY-06-silent-handler]
* the import-time allow-list not consulted  -> test_each_rule_flags_its_violation[PY-04-unlisted-call]
* function bodies treated as import time  -> test_each_rule_accepts_its_compliant_twin[PY-04-call-inside-a-function]
* ``and``/``or`` operands not counted  -> test_the_decision_points_follow_the_standards_definition
* the comment block above a constant ignored  -> test_each_rule_accepts_its_compliant_twin[DOC-02-tag-in-the-block-above]
* the scan stops at the package's top directory  -> test_the_scan_finds_modules_in_subpackages_and_nothing_else
* a waiver keyed without its rule  -> test_a_waiver_hides_only_its_own_rule_for_its_own_name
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


# ---- the checker: STUB (Task 1 Step 1). Step 3 replaces this section, from this line to its end line ---------------


def decision_points(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    raise NotImplementedError


def check_source(rel_path: str, source: str) -> list[Violation]:
    raise NotImplementedError


def apply_waivers(found: list[Violation], waivers: Mapping[tuple[str, str, str], object]) -> list[Violation]:
    raise NotImplementedError


def module_files(backend: Path) -> list[str]:
    return []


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
```

- [ ] **Step 2: Run it, expect RED on the stub.** `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1 uv run pytest tests/test_agent_standards.py -o addopts="" -p no:warnings -q`. Expected, when K0a Task 1 or all of K0a has landed: `63 failed, 2 passed, 6 skipped`; with K0a and BE0: `66 failed, 2 passed, 3 skipped`; with K0a, BE0 and K0: `67 failed, 2 passed, 2 skipped`; with nothing landed: `56 failed, 2 passed, 13 skipped`. The failures are `NotImplementedError` from the stub or an assertion on its empty file list; there is no `ERROR collecting` and no `ModuleNotFoundError`. Any other count: stop and report the output.

- [ ] **Step 3: Replace the stub with the checker.** One exact-string `Edit` of `backend/tests/test_agent_standards.py`: replace this block (the whole stub section, its first and last lines included)

```python
# ---- the checker: STUB (Task 1 Step 1). Step 3 replaces this section, from this line to its end line ---------------


def decision_points(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    raise NotImplementedError


def check_source(rel_path: str, source: str) -> list[Violation]:
    raise NotImplementedError


def apply_waivers(found: list[Violation], waivers: Mapping[tuple[str, str, str], object]) -> list[Violation]:
    raise NotImplementedError


def module_files(backend: Path) -> list[str]:
    return []


# ---- end of the checker -------------------------------------------------------------------------------------
```

with this block:

```python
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
```

- [ ] **Step 4: Run it, expect GREEN.** The same command as Step 2. Expected, by what has landed so far (each module adds two passing tests; a fixed plan finding's test passes once its code exists and is `skipped` before):

| Landed | Modules scanned | Expected summary |
|---|---|---|
| nothing under `phiuto/agent` or `phiuto/knowledge` | 0 | `58 passed, 13 skipped` |
| K0a Task 1 | 3 | `71 passed, 4 skipped` |
| all of K0a | 6 | `77 passed, 4 skipped` |
| K0a and BE0 | 15 | `98 passed, 1 skipped` |
| K0a, BE0 and K0 | 19 | `107 passed` |

A stub module that a task in progress has created is checked too (a stub must already obey the rules); a run in the middle of another task can therefore differ, a run at a Checkpoint cannot. The file must also run in well under 2 seconds: the summary line says `in 0.16s` to `in 0.17s` on the plan author's machine (about 0.65 s wall with the interpreter's start; the checker itself takes about 50 ms of CPU for 19 modules).

- [ ] **Step 5: Run the checker against the real tree and read every finding.** `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1 uv run pytest tests/test_agent_standards.py -o addopts="" -p no:warnings -rxXs -q`. Expected: the same summary as Step 4, no `XFAIL` and no `XPASS` line; the `SKIPPED` lines (if any) name only plan findings whose code has not landed yet ("the code S0-0n is about is not written yet") or the empty tree. The eleven `test_the_plan_code_meets_the_rule_a_finding_reports[S0-0n-...]` cases pass once their code exists: they keep the fixed findings fixed (S0-01 and S0-02 in `actions.py`, S0-03 in `chatnet.py`, the seven S0-05 constants of `limits.py`, S0-06 in `knowledge/__init__.py`). `Source` in `sources.py` is reported and waived (S0-04): `test_every_waiver_of_the_module_still_matches_a_violation[phiuto/knowledge/sources.py]` passes because the waiver still has a violation to cover. Any `FAILED` line names a violation that is not waived: a new defect in the code a task just wrote (fix it in that task), or in a plan (stop and report it with the line the test printed). A failing finding case means a fixed finding came back.

- [ ] **Step 6: Mutation M1.1 (the complexity limit raised)** `backend/tests/test_agent_standards.py`: replace `DECISIONS_MAX = 20  #` with `DECISIONS_MAX = 200  #`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_flags_its_violation[PY-07-decisions]" -o addopts="" -p no:warnings -q`; expect RED (`PY-07 f` is not reported for a function of 21 decision points); restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 7: Mutation M1.2 (the frozen check dropped)** `backend/tests/test_agent_standards.py`: replace `if _is_dataclass(dec) and not _is_frozen(dec):` with `if _is_dataclass(dec) and False:`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_flags_its_violation[PY-03-not-frozen]" -o addopts="" -p no:warnings -q`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 8: Mutation M1.3 (private functions escape the annotation check)** `backend/tests/test_agent_standards.py`: replace `bare = [a.arg for a in args if a.annotation is None]` with `bare = [a.arg for a in args if a.annotation is None and not name.startswith("_")]`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_flags_its_violation[PY-02-private-unannotated]" -o addopts="" -p no:warnings -q`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 9: Mutation M1.4 (the bare-except check dropped)** `backend/tests/test_agent_standards.py`: replace `        if h.type is None:` with `        if False:`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_flags_its_violation[PY-06-bare-except]" -o addopts="" -p no:warnings -q`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 10: Mutation M1.5 (the silent-handler check dropped)** `backend/tests/test_agent_standards.py`: replace `        if _is_silent(h.body):` with `        if False:`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_flags_its_violation[PY-06-silent-handler]" -o addopts="" -p no:warnings -q`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 11: Mutation M1.6 (the import-time allow-list not consulted)** `backend/tests/test_agent_standards.py`: replace `elif not _allowed_at_import(name, own_values):` with `elif False:`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_flags_its_violation[PY-04-unlisted-call]" -o addopts="" -p no:warnings -q`; expect RED (`logging.getLogger` at import is no longer reported); restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 12: Mutation M1.7 (function bodies treated as import time)** `backend/tests/test_agent_standards.py`: replace `*(Scoped(b, inner, False) for b in body)]` with `*(Scoped(b, inner, at_import) for b in body)]`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_accepts_its_compliant_twin[PY-04-call-inside-a-function]" -o addopts="" -p no:warnings -q`; expect RED (`time.time()` inside a function is reported); restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 13: Mutation M1.8 (`and`/`or` operands not counted)** `backend/tests/test_agent_standards.py`: replace `total += len(node.values) - 1` with `total += 0`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/test_agent_standards.py::test_the_decision_points_follow_the_standards_definition -o addopts="" -p no:warnings -q`; expect RED (`12 == 14`); restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 14: Mutation M1.9 (the comment block above a constant ignored)** `backend/tests/test_agent_standards.py`: replace `while above >= 1 and lines[above - 1].lstrip().startswith("#"):` with `while False:`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest "tests/test_agent_standards.py::test_each_rule_accepts_its_compliant_twin[DOC-02-tag-in-the-block-above]" -o addopts="" -p no:warnings -q`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 15: Mutation M1.10 (the scan stops at the package's top directory)** `backend/tests/test_agent_standards.py`: replace `(backend / pkg).rglob("*.py")` with `(backend / pkg).glob("*.py")`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/test_agent_standards.py::test_the_scan_finds_modules_in_subpackages_and_nothing_else -o addopts="" -p no:warnings -q`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 16: Mutation M1.11 (a waiver keyed without its rule)** `backend/tests/test_agent_standards.py`: replace `return [v for v in found if v.key not in waivers]` with `return [v for v in found if v.key[:2] not in {k[:2] for k in waivers}]`; run `cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/test_agent_standards.py::test_a_waiver_hides_only_its_own_rule_for_its_own_name -o addopts="" -p no:warnings -q`; expect RED (the `PY-02 f` violation is hidden too); restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 17: Determinism.** Run the Step 2 command twice more, once prefixed `PYTHONHASHSEED=0` and once `PYTHONHASHSEED=4242`. Expected: the Step 4 summary both times (the checker sorts its output and iterates nothing hash-ordered).
- [ ] **Step 18: Checkpoint.** Report: the Step 4 summary and which row of its table applied; that Step 5 showed no `XFAIL`/`XPASS` and which finding cases passed or were skipped; the eleven mutation rows (RED then GREEN each); that the file's docstring dates are yours. Git stays read-only.

---

### Task 2: The TypeScript fitness test (`standards.test.ts`)

**Files:** Create `tools/checks/agent/standards.test.ts`.
**Interfaces:** Consumes no frontend module (it reads source text). Produces, exported from the test file (node's type stripping allows it): `lex(src: string): Lexed` (`{ code, comments }`: `code` has the length and line breaks of `src`, with comments blanked and string, template and regex literal text blanked between kept delimiters, `${...}` kept as code); `checkSource(file: string, src: string): Violation[]` (`file` relative to `frontend/src/app/scout`; pure); `scoutFiles(scout: string): string[]`; `keyOf(v: Violation): string` (`"<file>|<rule>|<token>"`); `turnIdIsCryptographic(code: string): boolean` and `randomOnlyFeedsJitter(code: string): boolean` (SEC-03, over lexed code); `WAIVERS: ReadonlyMap<string, string>` (three entries: the clock reads of the shells `AgentDock.tsx` and `StepCard.tsx`, confirmed by the controller, and `chatClient.ts`'s `Math.random`, finding S0-07, ruled by the controller); `PLAN_FINDINGS: ReadonlyMap<string, string>` (empty).

The decisions this task makes (Spec questions SQ6 to SQ8): `turnStream.ts` stays on the PURE list with no waiver (it takes its timers, clock and random source as parameters; after lexing it names none of the banned globals); the shells may read the clock only where `WAIVERS` says so; `Math.random` is waived only in `chatClient.ts`, and only for the reconnect jitter (non-security; the controller's ruling on finding S0-07): a separate test proves that every `Math.random` there feeds `random: () => Math.random()` and nothing else, and that `chatWire.ts`'s `newTurnId` draws from `crypto.getRandomValues`, because SEC-03 still bans `Math.random` for ids and tokens.

- [ ] **Step 0: Preflight (read-only).** `cd "$(git rev-parse --show-toplevel)" && ls frontend/src/app/scout/agent/flags.ts tools/checks/agent/ && ls tools/checks/agent/standards.test.ts`. Expected: `flags.ts` and the `tools/checks/agent/` listing are printed (FE0a Task 4 has landed) and the last path is `No such file or directory`. Otherwise stop (BLOCKED, or ask the controller if the file exists).

- [ ] **Step 1: Create the test file with a stub checker.** The tests are final; the checker section is a stub (the lexer returns its input, `checkSource` throws, the walk finds nothing), so Step 2 is RED on assertions and never on a load error. Create `tools/checks/agent/standards.test.ts` with exactly:

```ts
// S0-ts: the engineering standards TS-01, TS-04, TS-06, TS-10, SEC-03 and "no console" over every .ts and .tsx file
// under frontend/src/app/scout/agent/ and over frontend/src/app/scout/layout.tsx, read AFTER a small lexer has blanked
// comments, string, template and regex literal text (so a word in a string or a comment is never a hit, and a
// `${...}` expression inside a template is still code). Rules (docs/superpowers/plans/2026-10-06-phiuto-superagent-
// engineering-standards.md):
//   TS-01  no `any` type, no `@ts-ignore`, no `@ts-expect-error`, no `as unknown as`, no non-null `x!.` / `x!)`.
//   TS-04  a PURE module names no `window`, `document`, `navigator`, `localStorage`, `sessionStorage`, `Math.random`,
//          `Date.now`, `setTimeout`, `setInterval`, `fetch`, `EventSource`; no other file uses `Math.random` (SEC-03)
//          or `Date.now` unless WAIVERS names it.
//   TS-06  a file is at most 400 lines.
//   TS-10  HEURISTIC: in a .tsx file, a run of JSX text (after a `>`, up to the next `<`, `{` or `}`, with no `;`, `=`,
//          `&&` or `||` in it) longer than 40 characters is prose that belongs in copy.ts or labels.ts. Known blind
//          spots: text split by `{...}` into pieces of 40 or less, and a quote that opens after a space inside JSX
//          text (it is lexed as a string and blanked to the end of the line). A reviewer still holds TS-10.
//   console  no `console.` anywhere.
// The whole check is skipped, with a printed reason, ONLY while frontend/src/app/scout/agent does not exist.
// A rule is waived only by a WAIVERS entry "<file>|<rule>|<token>" -> "reason [YYYY-MM-DD]" plus a ledger line.
// PLAN_FINDINGS lists open violations reported to a plan's owner (plan S0, "Plan findings"); each has a `todo` test
// that passes once the plan's code is fixed (then delete the entry). It is empty: S0-07 was ruled a waiver.
// SEC-03 itself: the waived Math.random may only feed the reconnect jitter, and the turn id must come from
// crypto.getRandomValues (the "SEC-03:" tests below).
// Mutation record (plan S0, Task 2 Steps 6 to 13):
//   seen red 2026-10-07: TS-06 limit 400 -> 4000                  -> "negative control: TS-06 a 401-line file"
//   seen red 2026-10-07: the `any` pattern narrowed to `: any`     -> "negative control: TS-01 as any"
//   seen red 2026-10-07: comments no longer blanked                 -> "lexer: comments, strings and template text are blanked, ${} code is kept"
//   seen red 2026-10-07: an apostrophe after a letter opens a string -> "lexer: a slash after a value is a division, and an apostrophe in JSX text opens no string"
//   seen red 2026-10-07: "fetch" removed from PURE_BANNED           -> "negative control: TS-04 fetch in a pure module"
//   seen red 2026-10-07: Math.random allowed outside pure modules   -> "negative control: SEC-03 Math.random in a shell"
//   seen red 2026-10-07: TS-10 limit 40 -> 400                      -> "negative control: TS-10 a long JSX sentence"
//   seen red 2026-10-07: the `=>` of an arrow read as a tag's end   -> "negative control, compliant twin: an arrow function in a JSX attribute is not text"
//   seen red 2026-10-07: the walk skips subdirectories              -> "the file walk reaches agent/answer/ and layout.tsx, and nothing else"
//   seen red 2026-10-07: a turn id accepted without crypto          -> "negative control: SEC-03 a turn id drawn from Math.random"
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

export interface Comment { readonly line: number; readonly text: string }
export interface Lexed { readonly code: string; readonly comments: readonly Comment[] }
export interface Violation { readonly file: string; readonly line: number; readonly rule: string; readonly token: string }

const FILE_LINES_MAX = 400; // TS-06
const JSX_TEXT_MAX = 40; // TS-10 heuristic
const PURE = new Set(["marks.ts", "labels.ts", "normalize.ts", "inline.ts", "chatWire.ts", "turnStream.ts", "machine.ts",
  "flags.ts", "types.ts", "copy.ts"]);
const PURE_BANNED = ["window", "document", "navigator", "localStorage", "sessionStorage", "Math.random", "Date.now",
  "setTimeout", "setInterval", "fetch", "EventSource"];
const EVERYWHERE_BANNED: readonly (readonly [string, string])[] = [["SEC-03", "Math.random"], ["TS-04", "Date.now"]];
const TS01: readonly (readonly [string, RegExp])[] = [
  ["any", /(?<![\w$.])any(?![\w$])/],
  ["as unknown as", /\bas\s+unknown\s+as\b/],
  ["non-null !", /[\w$)\]]!(?=[.)\];,[:])/],
];
const DATED = /\S.{9,}\[\d{4}-\d{2}-\d{2}\]$/;

// "<file relative to frontend/src/app/scout>|<rule>|<token>" -> "reason [YYYY-MM-DD]".
export const WAIVERS: ReadonlyMap<string, string> = new Map([
  ["agent/AgentDock.tsx|TS-04|Date.now", "a shell: the visible countdown and the retry window read the clock [2026-10-07]"],
  ["agent/StepCard.tsx|TS-04|Date.now", "a shell: the step announcer's throttle reads the clock [2026-10-07]"],
  ["agent/chatClient.ts|SEC-03|Math.random", "finding S0-07, ruled by the controller: the shell's reconnect jitter, not an " +
    "id or a token; turn ids still come from crypto.getRandomValues (tested below) [2026-10-07]"],
]);

// Open violations in the plans' code (plan S0, "Plan findings"): key -> finding id. None is open.
export const PLAN_FINDINGS: ReadonlyMap<string, string> = new Map<string, string>([]);

// ---- the checker: STUB (Task 2 Step 1). Step 3 replaces this section, from this line to its end line ---------------

export function lex(src: string): Lexed {
  return { code: src, comments: [] };
}

export function checkSource(file: string, src: string): Violation[] {
  throw new Error(`not implemented yet: ${file} (${src.length} characters)`);
}

export function turnIdIsCryptographic(_code: string): boolean {
  return false;
}

export function randomOnlyFeedsJitter(_code: string): boolean {
  return false;
}

export const keyOf = (v: Violation): string => `${v.file}|${v.rule}|${v.token}`;

export function scoutFiles(_scout: string): string[] {
  return [];
}

// ---- end of the checker -------------------------------------------------------------------------------------------

// ---- the lexer ------------------------------------------------------------------------------------------------------

test("lexer: comments, strings and template text are blanked, ${} code is kept", () => {
  const src = 'const a = "any"; // any here\n/* window */ const b = `x ${window.y} any`;\n';
  const { code, comments } = lex(src);
  assert.equal(code.length, src.length);
  assert.doesNotMatch(code, /\bany\b/);
  assert.match(code, /\$\{window\.y\}/);
  assert.deepEqual(comments.map((c) => c.line), [1, 2]);
});

test("lexer: a regex literal holding // or a quote is not a comment or a string", () => {
  const { code } = lex("const r = /https?:\\/\\/[^']+/g; const t = window;\n");
  assert.match(code, /const t = window;/);
});

test("lexer: a slash after a value is a division, and an apostrophe in JSX text opens no string", () => {
  assert.match(lex("const x = a / b; const y = c / d; window;\n").code, /window;/);
  assert.match(lex("<p>We can't go; window</p>\n").code, /window/);
});

test("lexer: nested templates return to code at the right brace", () => {
  const { code } = lex("const s = `a ${f({ k: `b ${any} c` })} d`; window;\n");
  assert.match(code, /\$\{any\}/);
  assert.match(code, /window;/);
});

// ---- negative controls (TEST-06) ----------------------------------------------------------------------------------

const BAD: readonly (readonly [string, string, string, string])[] = [ // [name, file, source, expected key]
  ["TS-01 : any", "agent/x.ts", "export const f = (a: any): number => 1;\n", "agent/x.ts|TS-01|any"],
  ["TS-01 as any", "agent/x.ts", "export const f = (a: unknown) => a as any;\n", "agent/x.ts|TS-01|any"],
  ["TS-01 any[]", "agent/x.ts", "export const xs: any[] = [];\n", "agent/x.ts|TS-01|any"],
  ["TS-01 <any>", "agent/x.ts", "export const m = new Map<string, any>();\n", "agent/x.ts|TS-01|any"],
  ["TS-01 @ts-ignore", "agent/x.ts", "// @ts-ignore\nexport const x = 1;\n", "agent/x.ts|TS-01|@ts-ignore"],
  ["TS-01 @ts-expect-error", "agent/x.ts", "/* @ts-expect-error */ export const x = 1;\n",
    "agent/x.ts|TS-01|@ts-expect-error"],
  ["TS-01 as unknown as", "agent/x.ts", "export const n = (s: string) => s as unknown as number;\n",
    "agent/x.ts|TS-01|as unknown as"],
  ["TS-01 non-null", "agent/x.ts", "export const n = (m: Map<string, string>) => m.get('a')!.length;\n",
    "agent/x.ts|TS-01|non-null !"],
  ["TS-04 fetch in a pure module", "agent/chatWire.ts", "export const go = () => fetch('/x');\n",
    "agent/chatWire.ts|TS-04|fetch"],
  ["TS-04 window in a pure module", "agent/answer/inline.ts", "export const w = () => window.innerWidth;\n",
    "agent/answer/inline.ts|TS-04|window"],
  ["TS-04 a timer in a pure module", "agent/turnStream.ts", "export const t = () => setTimeout(() => 1, 5);\n",
    "agent/turnStream.ts|TS-04|setTimeout"],
  ["SEC-03 Math.random in a shell", "agent/Dock.tsx", "export const r = () => Math.random();\n",
    "agent/Dock.tsx|SEC-03|Math.random"],
  ["TS-04 Date.now in a shell", "agent/Dock.tsx", "export const r = () => Date.now();\n", "agent/Dock.tsx|TS-04|Date.now"],
  ["console", "layout.tsx", "export const f = () => console.log('x');\n", "layout.tsx|console|console."],
  ["TS-06 a 401-line file", "agent/x.ts", "export const x = 1;\n".repeat(401), "agent/x.ts|TS-06|401 lines"],
  ["TS-10 a long JSX sentence", "agent/X.tsx",
    "export const X = () => <p>This sentence is written straight into the component.</p>;\n",
    "agent/X.tsx|TS-10|This sentence is written straight into the component."],
];

for (const [name, file, src, expected] of BAD) {
  test(`negative control: ${name}`, () => {
    const keys = checkSource(file, src).map(keyOf);
    assert.ok(keys.includes(expected), `${expected} not in ${JSON.stringify(keys)}`);
  });
}

const GOOD: readonly (readonly [string, string, string])[] = [ // [name, file, source with no violation]
  ["words in strings and comments", "agent/chatWire.ts",
    "// window, fetch and any in a comment\nexport const s = \"any window fetch Date.now()\";\n"],
  ["identifiers that only contain a banned word", "agent/flags.ts",
    "export const fetched = 1; export const company = 2; export const anyway = 3; const o = { many: 1 }; o.many;\n"],
  ["a timer handed in as a parameter", "agent/turnStream.ts",
    "export interface Timers { readonly setTimer: (fn: () => void, ms: number) => number }\n"],
  ["a cryptographic random source in a shell", "agent/chatClient.ts",
    "export const r = () => crypto.getRandomValues(new Uint32Array(1))[0];\n"],
  ["copy through COPY, short JSX text, code with > and <", "agent/X.tsx",
    "export const X = () => <p title=\"a long attribute that is not text at all here\">{COPY.x} Ok</p>;\n" +
    "export const y = (a: number, b: number) => a > b && someLongFunctionName(a, b) < 10 && anotherOne(b) > 3;\n"],
  ["an arrow function in a JSX attribute is not text", "agent/answer/X.tsx",
    "export const X = () => <button onClick={() => document.getElementById(rowId(n))?.focus()}>[{n}]</button>;\n"],
  ["!== and a logical not", "agent/x.ts", "export const f = (a: number, b: boolean) => a!==1 && !b && (!b);\n"],
  ["exactly 400 lines", "agent/x.ts", "export const x = 1;\n".repeat(400)],
];

for (const [name, file, src] of GOOD) {
  test(`negative control, compliant twin: ${name}`, () => {
    assert.deepEqual(checkSource(file, src).map(keyOf), []);
  });
}

test("negative control: SEC-03 a turn id drawn from Math.random", () => {
  assert.equal(turnIdIsCryptographic(lex("export function newTurnId(): string { return String(Math.random()); }\n").code), false);
  assert.equal(turnIdIsCryptographic(lex(
    "export function newTurnId(bytes: Uint8Array = crypto.getRandomValues(new Uint8Array(16))): string { return ''; }\n").code), true);
});

test("negative control: SEC-03 Math.random used for anything but the jitter", () => {
  assert.equal(randomOnlyFeedsJitter(lex("const id = Math.random().toString(36);\n").code), false);
  assert.equal(randomOnlyFeedsJitter(lex("      random: () => Math.random(),\n").code), true);
});

test("the file walk reaches agent/answer/ and layout.tsx, and nothing else", () => {
  const scout = mkdtempSync(join(tmpdir(), "s0ts-"));
  for (const rel of ["agent/a.ts", "agent/answer/B.tsx", "agent/notes.md", "layout.tsx", "page.tsx", "live.ts"]) {
    mkdirSync(join(scout, rel, ".."), { recursive: true });
    writeFileSync(join(scout, rel), "export {};\n");
  }
  assert.deepEqual(scoutFiles(scout), ["agent/a.ts", "agent/answer/B.tsx", "layout.tsx"]);
});

test("every waiver carries a reason and a date", () => {
  for (const [key, reason] of WAIVERS) {
    assert.equal(key.split("|").length, 3, key);
    assert.match(reason, DATED, key);
  }
});

// ---- the repository -----------------------------------------------------------------------------------------------

const SCOUT = fileURLToPath(new URL("../../../frontend/src/app/scout/", import.meta.url));
const ABSENT = existsSync(join(SCOUT, "agent")) ? false : "frontend/src/app/scout/agent does not exist yet (FE0a creates it)";
const FILES = ABSENT === false ? scoutFiles(SCOUT) : [];
const found = FILES.flatMap((f) => checkSource(f, readFileSync(join(SCOUT, f), "utf8")));

test("agent/** and layout.tsx obey TS-01, TS-04, TS-06, TS-10, SEC-03 and the console rule", { skip: ABSENT }, () => {
  assert.ok(FILES.length > 0, "the agent directory exists but holds no .ts or .tsx file");
  const open = found.filter((v) => !WAIVERS.has(keyOf(v)) && !PLAN_FINDINGS.has(keyOf(v)));
  assert.deepEqual(open.map((v) => `${v.file}:${v.line} ${v.rule} ${v.token}`), []);
});

test("every waiver still matches a violation in a file that exists", { skip: ABSENT }, () => {
  const keys = new Set(found.map(keyOf));
  const stale = [...WAIVERS.keys()].filter((k) => FILES.includes(k.split("|")[0] ?? "") && !keys.has(k));
  assert.deepEqual(stale, []);
});

const CHAT_WIRE = join(SCOUT, "agent", "chatWire.ts");
const CHAT_CLIENT = join(SCOUT, "agent", "chatClient.ts");
const NO_WIRE = existsSync(CHAT_WIRE) ? false : "agent/chatWire.ts does not exist yet (FE0a Task 8 creates it)";

test("SEC-03: the turn id is drawn from crypto.getRandomValues, and Math.random only feeds the jitter", { skip: NO_WIRE }, () => {
  assert.ok(turnIdIsCryptographic(lex(readFileSync(CHAT_WIRE, "utf8")).code), "newTurnId does not use crypto.getRandomValues");
  for (const f of FILES) {
    if (f !== "agent/chatClient.ts") continue;
    assert.ok(randomOnlyFeedsJitter(lex(readFileSync(CHAT_CLIENT, "utf8")).code), "Math.random reaches more than the jitter");
  }
});

for (const [key, id] of PLAN_FINDINGS) {
  test(`plan finding ${id} is fixed: ${key}`, { todo: id }, () => {
    assert.ok(!found.some((v) => keyOf(v) === key), `${key} is still in the plan's code`);
  });
}
```

- [ ] **Step 2: Run it, expect RED on the stub.** `cd "$(git rev-parse --show-toplevel)" && node --test tools/checks/agent/standards.test.ts`. Expected summary lines while `agent/chatWire.ts` does not exist (FE0a Task 4 to Task 7): `tests 35`, `pass 5`, `fail 29`, `skipped 1`, `todo 0`; once it exists: `tests 35`, `pass 5`, `fail 30`, `todo 0`. The failures are "not implemented yet" errors, assertions on the unblanked lexer output and "the agent directory exists but holds no .ts or .tsx file"; nothing fails to load. Any other count: stop and report.

- [ ] **Step 3: Replace the stub with the checker.** One exact-string `Edit` of `tools/checks/agent/standards.test.ts`: replace this block (the whole stub section, its first and last lines included)

```ts
// ---- the checker: STUB (Task 2 Step 1). Step 3 replaces this section, from this line to its end line ---------------

export function lex(src: string): Lexed {
  return { code: src, comments: [] };
}

export function checkSource(file: string, src: string): Violation[] {
  throw new Error(`not implemented yet: ${file} (${src.length} characters)`);
}

export function turnIdIsCryptographic(_code: string): boolean {
  return false;
}

export function randomOnlyFeedsJitter(_code: string): boolean {
  return false;
}

export const keyOf = (v: Violation): string => `${v.file}|${v.rule}|${v.token}`;

export function scoutFiles(_scout: string): string[] {
  return [];
}

// ---- end of the checker -------------------------------------------------------------------------------------------
```

with this block:

```ts
// ---- the checker --------------------------------------------------------------------------------------------------

const IDENT = /[\w$]/;
const REGEX_AFTER = new Set(["(", ",", "=", ":", "[", "!", "&", "|", "?", "{", ";", "+", "-", "*", "%", "~", "^"]);
const REGEX_AFTER_WORD = new Set(["return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
  "yield", "await"]);

const blank = (text: string): string => text.replace(/[^\n]/g, " ");

function quotedEnd(src: string, i: number): number {
  const quote = src[i];
  let j = i + 1;
  while (j < src.length && src[j] !== quote && src[j] !== "\n") j += src[j] === "\\" ? 2 : 1;
  return Math.min(src[j] === quote ? j + 1 : j, src.length);
}

function regexEnd(src: string, i: number): number {
  let j = i + 1;
  let inClass = false;
  while (j < src.length && src[j] !== "\n") {
    const c = src[j];
    if (c === "\\") { j += 2; continue; }
    if (c === "[") inClass = true;
    else if (c === "]") inClass = false;
    else if (c === "/" && !inClass) return j + 1;
    j += 1;
  }
  return j;
}

/** From just after a backtick or a template's closing `}`: [end, opensExpression]. */
function templateEnd(src: string, i: number): readonly [number, boolean] {
  let j = i;
  while (j < src.length) {
    if (src[j] === "\\") { j += 2; continue; }
    if (src[j] === "`") return [j + 1, false];
    if (src[j] === "$" && src[j + 1] === "{") return [j + 2, true];
    j += 1;
  }
  return [src.length, false];
}

function regexAllowed(code: string): boolean {
  const before = code.trimEnd();
  const last = before.slice(-1);
  if (last === "") return true;
  if (REGEX_AFTER.has(last)) return true;
  const word = /[\w$]+$/.exec(before);
  return word !== null && REGEX_AFTER_WORD.has(word[0]);
}

/** Comments blanked (and returned), string/template/regex literal text blanked with its delimiters kept, `${}` code
 * kept. Same length and line breaks as `src`, so a hit's line number is the source's. A quote right after an
 * identifier character (JSX text such as "can't") does not open a string. */
export function lex(src: string): Lexed {
  let code = "";
  const comments: Comment[] = [];
  const resume: number[] = [];
  let depth = 0;
  let i = 0;
  const literal = (end: number, open: number, close: number): void => {
    code += src.slice(i, i + open) + blank(src.slice(i + open, end - close)) + src.slice(end - close, end);
    i = end;
  };
  const template = (from: number): void => {
    const [end, opens] = templateEnd(src, from);
    code += blank(src.slice(from, opens ? end - 2 : end - 1)) + src.slice(opens ? end - 2 : end - 1, end);
    if (opens) resume.push(depth);
    i = end;
  };
  while (i < src.length) {
    const c = src[i] ?? "";
    const pair = src.slice(i, i + 2);
    if (pair === "//" || pair === "/*") {
      const n = pair === "//" ? src.indexOf("\n", i) : src.indexOf("*/", i + 2);
      const end = n === -1 ? src.length : pair === "//" ? n : n + 2;
      comments.push({ line: lineOf(src, i), text: src.slice(i, end) });
      code += blank(src.slice(i, end));
      i = end;
    } else if ((c === '"' || c === "'") && !IDENT.test(src[i - 1] ?? "")) literal(quotedEnd(src, i), 1, 1);
    else if (c === "`") { code += c; template(i + 1); }
    else if (c === "/" && regexAllowed(code)) literal(regexEnd(src, i), 1, 1);
    else if (c === "}" && resume.length > 0 && resume[resume.length - 1] === depth) { resume.pop(); code += c; template(i + 1); }
    else {
      depth += c === "{" ? 1 : c === "}" ? -1 : 0;
      code += c;
      i += 1;
    }
  }
  return { code, comments };
}

function lineOf(text: string, index: number): number {
  return text.slice(0, index).split("\n").length;
}

function jsxText(file: string, code: string): Violation[] {
  const out: Violation[] = [];
  // a `>` that closes a tag: after a name, a quote, an attribute's `}` or `/`; never the `>` of `=>` or of `a > b`
  for (const m of code.matchAll(/(?<=[\w"'}/])>([^<>{}]*)(?=[<{}])/g)) {
    const text = (m[1] ?? "").replace(/\s+/g, " ").trim();
    if (text.length > JSX_TEXT_MAX && /[A-Za-z]{2,}/.test(text) && !/;|=|&&|\|\|/.test(text)) {
      out.push({ file, line: lineOf(code, m.index ?? 0), rule: "TS-10", token: text });
    }
  }
  return out;
}

function hits(file: string, code: string, rule: string, token: string, pattern: RegExp): Violation[] {
  const out: Violation[] = [];
  code.split("\n").forEach((text, n) => {
    if (pattern.test(text)) out.push({ file, line: n + 1, rule, token });
  });
  return out;
}

const word = (name: string): RegExp => new RegExp(`(?<![\\w$.])${name.replace(".", "\\s*\\.\\s*")}(?![\\w$])`);

/** Every violation in one file's source. `file` is the path relative to frontend/src/app/scout. Pure. */
export function checkSource(file: string, src: string): Violation[] {
  const { code, comments } = lex(src);
  const name = file.split("/").pop() ?? file;
  const out: Violation[] = [];
  for (const [token, pattern] of TS01) out.push(...hits(file, code, "TS-01", token, pattern));
  for (const c of comments) {
    for (const token of ["@ts-ignore", "@ts-expect-error"]) {
      if (c.text.includes(token)) out.push({ file, line: c.line, rule: "TS-01", token });
    }
  }
  if (PURE.has(name)) for (const token of PURE_BANNED) out.push(...hits(file, code, "TS-04", token, word(token)));
  else for (const [rule, token] of EVERYWHERE_BANNED) out.push(...hits(file, code, rule, token, word(token)));
  out.push(...hits(file, code, "console", "console.", /(?<![\w$.])console\s*\./));
  const lines = src.split("\n").length - (src.endsWith("\n") ? 1 : 0);
  if (lines > FILE_LINES_MAX) out.push({ file, line: lines, rule: "TS-06", token: `${lines} lines` });
  if (file.endsWith(".tsx")) out.push(...jsxText(file, code));
  return out;
}

/** SEC-03: `newTurnId` draws its bytes from crypto.getRandomValues (lexed code of chatWire.ts). */
export function turnIdIsCryptographic(code: string): boolean {
  return /function newTurnId\([^)]*crypto\.getRandomValues\(/.test(code);
}

/** SEC-03: every Math.random of a file only feeds an injected jitter source (`random: () => Math.random()`). */
export function randomOnlyFeedsJitter(code: string): boolean {
  return code.split("\n").every((line) => !/Math\s*\.\s*random/.test(line) || /\brandom:\s*\(\)\s*=>\s*Math\.random\(\)/.test(line));
}

export const keyOf = (v: Violation): string => `${v.file}|${v.rule}|${v.token}`;

/** Every .ts/.tsx file under `scout`/agent (any depth) plus `scout`/layout.tsx when it exists, relative, sorted. */
export function scoutFiles(scout: string): string[] {
  const found: string[] = [];
  const walk = (dir: string): void => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      if (e.isDirectory()) walk(join(dir, e.name));
      else if (/\.tsx?$/.test(e.name)) found.push(relative(scout, join(dir, e.name)).split("\\").join("/"));
    }
  };
  if (existsSync(join(scout, "agent"))) walk(join(scout, "agent"));
  if (existsSync(join(scout, "layout.tsx"))) found.push("layout.tsx");
  return found.sort();
}

// ---- end of the checker -------------------------------------------------------------------------------------------
```

- [ ] **Step 4: Run it, expect GREEN.** The same command as Step 2. Expected: `tests 35`, `fail 0`, `todo 0`, exit code 0, and `pass 34`, `skipped 1` while `agent/chatWire.ts` does not exist (the SEC-03 turn-id test prints `agent/chatWire.ts does not exist yet (FE0a Task 8 creates it)`), `pass 35`, `skipped 0` once it does. It runs in well under 2 seconds (about 0.16 s wall, 25 ms of checker CPU for 21 files on the plan author's machine). If `frontend/src/app/scout/agent` does not exist the expected lines are `pass 32`, `skipped 3`, and the skipped tests print why.

- [ ] **Step 5: Read the real tree's hits.** `cd "$(git rev-parse --show-toplevel)" && node --test --test-reporter=tap tools/checks/agent/standards.test.ts | grep -E "^(not )?ok .*(TODO|SKIP)|^# (pass|fail|todo)"`. Expected: no `TODO` line, at most the one `SKIP` line of Step 4, and `# fail 0`. The waived hits (the shells' `Date.now`, `chatClient.ts`'s jitter) are not printed; `every waiver still matches a violation in a file that exists` proves they are still there. A failing whole-scan test names `file:line rule token`: a new violation in the code a task just wrote (fix it in that task) or in a plan (stop and report it). A failing `SEC-03:` test means a turn id stopped coming from `crypto.getRandomValues` or `Math.random` reached something other than the jitter: stop and report.

- [ ] **Step 6: Type-check the file under the tools' compiler options.** If `tools/checks/agent/tsconfig.json` exists (FE0a Task 14 Step 10 creates it; it includes `./*.ts`), run `cd "$(git rev-parse --show-toplevel)" && node frontend/node_modules/typescript/bin/tsc -p tools/checks/agent/tsconfig.json` and expect exit 0 and no output. If it does not exist yet, say so in the report: FE0a Task 14 Step 10 type-checks this file with the rest (the plan author checked it under exactly those options: exit 0).

- [ ] **Step 7: Mutation T2.1 (the file-size limit raised)** `tools/checks/agent/standards.test.ts`: replace `const FILE_LINES_MAX = 400;` with `const FILE_LINES_MAX = 4000;`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="TS-06 a 401-line file" tools/checks/agent/standards.test.ts`; expect RED (`fail 1`); restore with the inverse `Edit`, run it again and expect GREEN (`fail 0`).
- [ ] **Step 8: Mutation T2.2 (the `any` pattern narrowed)** `tools/checks/agent/standards.test.ts`: replace `["any", /(?<![\w$.])any(?![\w$])/],` with `["any", /:\s*any\b/],`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="TS-01 as any" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 9: Mutation T2.3 (comments no longer blanked)** `tools/checks/agent/standards.test.ts`: replace `      code += blank(src.slice(i, end));` with `      code += src.slice(i, end);`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="comments, strings and template text" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 10: Mutation T2.4 (an apostrophe after a letter opens a string)** `tools/checks/agent/standards.test.ts`: replace `!IDENT.test(src[i - 1] ?? "")` with `true`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="an apostrophe in JSX text" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 11: Mutation T2.5 (`fetch` dropped from the pure-module list)** `tools/checks/agent/standards.test.ts`: replace `"setTimeout", "setInterval", "fetch", "EventSource"];` with `"setTimeout", "setInterval", "EventSource"];`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="TS-04 fetch in a pure module" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 12: Mutation T2.6 (`Math.random` allowed outside the pure modules)** `tools/checks/agent/standards.test.ts`: replace `[["SEC-03", "Math.random"], ["TS-04", "Date.now"]]` with `[["TS-04", "Date.now"]]`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="SEC-03 Math.random in a shell" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 13: Mutation T2.7 (the JSX-text limit raised)** `tools/checks/agent/standards.test.ts`: replace `const JSX_TEXT_MAX = 40;` with `const JSX_TEXT_MAX = 400;`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="TS-10 a long JSX sentence" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 14: Mutation T2.8 (the `=>` of an arrow read as the end of a tag)** `tools/checks/agent/standards.test.ts`: replace `/(?<=[\w"'}/])>([^<>{}]*)(?=[<{}])/g` with `/>([^<>{}]*)(?=[<{}])/g`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="an arrow function in a JSX attribute" tools/checks/agent/standards.test.ts`; expect RED (the arrow's body is reported as TS-10 text); restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 15: Mutation T2.9 (the walk skips subdirectories)** `tools/checks/agent/standards.test.ts`: replace `      if (e.isDirectory()) walk(join(dir, e.name));` with `      if (e.isDirectory()) continue;`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="the file walk reaches" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 16: Mutation T2.10 (a turn id accepted without `crypto.getRandomValues`)** `tools/checks/agent/standards.test.ts`: replace `return /function newTurnId\([^)]*crypto\.getRandomValues\(/.test(code);` with `return /function newTurnId\(/.test(code);`; run `cd "$(git rev-parse --show-toplevel)" && node --test --test-name-pattern="a turn id drawn from Math.random" tools/checks/agent/standards.test.ts`; expect RED; restore with the inverse `Edit`, run it again and expect GREEN.
- [ ] **Step 17: Checkpoint.** Report: the Step 4 summary lines; the Step 5 lines; the Step 6 result or that the tsconfig does not exist yet; the ten mutation rows (RED then GREEN each); that the header's dates are yours. Git stays read-only.

---

### Task 3: Wiring: what every later task runs

**Files:** none (no repo edit). **Interfaces:** Consumes the two files of Tasks 1 and 2. Produces nothing.

Every task of K0a (from Task 2), BE0, K0, FE0a (from Task 5), FE0b, X1, X2 and X3 runs both checks at its Checkpoint, from the repo root, and copies the summary lines into its report (protocol 12.1 and section 8, "Standards"):

```bash
cd "$(git rev-parse --show-toplevel)/backend" && PYTHONDONTWRITEBYTECODE=1 UV_FROZEN=1 UV_OFFLINE=1 uv run pytest tests/test_agent_standards.py -o addopts="" -p no:warnings -v
cd "$(git rev-parse --show-toplevel)" && node --test tools/checks/agent/standards.test.ts
```

Green means: pytest's last line has `passed` and no `failed` or `error` (Task 1 Step 4's table gives the exact counts per stage; an `xfailed` line would be an open plan finding named `S0-0n`; none is open on 2026-10-07); node prints `fail 0` and `todo 0` and exits 0. If a task's own new code is reported, that task fixes it before its Checkpoint. If the report names a plan's code and the plan cannot be followed without the violation, the implementer stops (NEEDS_CONTEXT); the controller either rules that the plan's owner changes the code, or adds a `WAIVERS` entry (`(path, qualname, rule) -> "reason [date]"` in Python, `"<file>|<rule>|<token>" -> "reason [date]"` in node) by exact-string `Edit` with a ledger line; a waiver is never added by an implementer on its own.

Counts that change elsewhere because these files exist (the plan owners know; this plan edits none of them): BE0 Task 11 Step 4 runs `tests/test_agent_*.py`, which also collects this file (`+98 passed, 1 skipped` at that point, with K0a and BE0 landed); BE0 Task 11 Step 5 counts the "Mutations seen red" docstrings of its own ten files only: it greps `backend/tests/test_agent_[!s]*.py`, a glob that leaves out `test_agent_standards.py` (whose docstring does hold one `Mutations seen red` line, for this plan's rows); FE0a's and FE0b's `node --test "tools/checks/agent/*.test.ts"` counts grow by 35 tests (34 or 35 pass, at most 1 skipped) once Task 2 has landed; the index's W1 exit-gate command list should name `tests/test_agent_standards.py`. BE0 Task 2's `profiles.py` stub now tags its placeholders (finding S0-08, fixed), so no stub of the three Python plans that can exist while this file is in the tree breaks a rule (K0a Task 1's `limits.py` stub has untagged placeholders, but it is replaced inside K0a Task 1, before S0 Task 1 runs).

- [ ] **Step 1: Run both commands.** Expected: Task 1 Step 4's row for the current stage, and Task 2 Step 4's lines.
- [ ] **Step 2: Checkpoint.** Report the two summaries and confirm `git status --short backend/tests/test_agent_standards.py tools/checks/agent/standards.test.ts` lists exactly those two files as untracked (`??`). Git stays read-only.

---

## Plan findings

Violations of the standards in the five W1 plans' own code, found by these checks on 2026-10-07 and reported to the plan owners. The owners fixed six in their plans the same day; the controller ruled two to be waivers; one stays a reviewer duty. A fixed finding is kept as a plain test in `PLAN_FINDINGS` (it turns red if the violation comes back); a ruled one is a `WAIVERS` entry with its reason. No finding is open, and no function of the five plans breaks a PY-07 limit (the worst is `closed.ClosedSet.match`, 19 decision points; the longest is `chatnet.mask_phrases`, 27 lines).

| Id | Plan, task | Rule | What the checker reported | Status (2026-10-07) |
|---|---|---|---|---|
| S0-01 | BE0 Task 6 | PY-04/05 | `agent/actions.py <module>`: `TABLE_PATH.read_text()` and `json.loads()` at import time | fixed in BE0 (`load_table`, lazy); pinned by `test_the_plan_code_meets_the_rule_a_finding_reports[S0-01-...]` |
| S0-02 | BE0 Task 6 | PY-06 | `actions.validate_intent`: a handler whose body only continues (`except ValueError: continue`) | fixed in BE0 (`_parse_args`); pinned |
| S0-03 | BE0 Task 4 | PY-02 | `chatnet.public_chat_block`: unannotated `**rules` | fixed in BE0 (`**rules: Any`); pinned |
| S0-04 | K0a Task 3 | PY-03 | `knowledge/sources.py Source`: a dataclass that is not `frozen=True` | ruled a waiver: mutable on purpose for `cited` and `withheld` only, sealed by `__setattr__`, documented in its docstring (`WAIVERS`) |
| S0-05 | K0a Task 1 | DOC-02 | `limits.py`: seven numeric constants without `[A]`, `[S]` or `[M]` | fixed in K0a (tagged); pinned, one case per constant |
| S0-06 | K0 Task 4 | PY-02 | `knowledge/__init__.py`: a function without `from __future__ import annotations` | fixed: K0 keeps `__getattr__` fully annotated and adds no import (K0a's test forbids module-level imports in that file); this plan exempts `__init__.py` from the future-import half of PY-02 (SQ2); pinned |
| S0-07 | FE0a Task 10 | SEC-03 | `agent/chatClient.ts`: `Math.random` (`random: () => Math.random()`, the reconnect jitter) | ruled a waiver: non-security jitter in the shell; SEC-03 still holds for ids and tokens, pinned by the `SEC-03:` test (turn id from `crypto.getRandomValues`, `Math.random` only feeds the jitter) |
| S0-08 | BE0 Task 2 (stub step) | DOC-02 | the `profiles.py` stub's placeholders were untagged | fixed in BE0 (`# [S] placeholder`); verified: the 16 stubs of the three Python plans break no rule, except K0a Task 1's `limits.py` stub, which is gone before S0 lands |
| S0-09 | FE0b Tasks 4 to 6 | TS-10 (reviewer) | prose below the 40-character bar: "Opening the assistant." (`AgentMount.tsx`), "This step did not finish." (`StepCard.tsx`), "From " (`Answer.tsx`) | a reviewer duty: TS-10 says visitor-visible text lives in `copy.ts` or `labels.ts`; the heuristic cannot see strings this short |

## Spec questions

Where the standards or the assignment were ambiguous, this plan chose a reading. Each line: id, question, what the plan assumed.

- **SQ1.** PY-04/05's allow-list names a few pure calls; the plans need more at import time. Assumed (each is pure and reads no file content, environment, clock or random): `re.escape`, pydantic `Field`, `Path` and `Path(...).resolve` (a data file's location; `resolve` reads directory metadata, no content), a method of a literal, `.items`/`.keys`/`.values` of a name, and the constructor of the module's own frozen dataclass (`profiles.P1 = Profile(...)`). Everything else at import time is reported.
- **SQ2.** PY-02 says every module has `from __future__ import annotations`. Assumed: only a module that defines a function, a class or an annotated name needs it, and never an `__init__.py`: PY-17 leaves it at most a lazy `__getattr__`, and K0a's `test_the_package_init_imports_nothing` forbids any module-level import there, so the two rules would contradict each other. The functions of an `__init__.py` are still fully annotated (finding S0-06 was resolved this way).
- **SQ3.** PY-07's McCabe count does not say whether a nested function counts toward its parent. Assumed: a nested def or class is scored on its own, a lambda counts toward its function. The plans' worst function is `closed.ClosedSet.match` at 19 (K0), then `chatnet.mask_phrases` 16, `actions.validate_intent` and `claims._grade_one` 14; the longest is `validate_intent` at 33 lines. No function of the five plans exceeds a PY-07 limit.
- **SQ4.** DOC-02's "on its line or the line above" is read as "on its own lines, or in the comment block directly above it", so one tagged comment can cover a constant whose explanation spans lines; a constant directly below another constant needs its own tag.
- **SQ5.** The standards' enforcement map gives S0 three checks the assignment did not list; they are implemented: PY-10's float-literal comparisons in `limits.py`/`profiles.py`, PY-17's `_private` import, TS-01's non-null `!` (only `x!.`, `x!)`, `x!]`, `x!;`, `x!,`, `x![`, `x!:`, so JSX text such as `Done!` is not hit). Not implemented: TEST-04 ("S0: run each file alone") and TEST-08 ("S0: assertion-free"), because a test that delegates to an asserting helper cannot be told apart from an assertion-free one without running it; both stay reviewer duties.
- **SQ6.** `turnStream.ts` is on the PURE list and takes injected timers: checked, it names none of the banned globals once comments are stripped, so it needs no waiver.
- **SQ7.** `Date.now` outside the pure modules: the dock's countdown and retry window (`AgentDock.tsx`) and the step announcer's throttle (`StepCard.tsx`) are shells that legitimately read the clock: waived by name (confirmed by the controller on 2026-10-07). `Math.random` is waived only for `chatClient.ts`'s reconnect jitter (controller ruling on S0-07); TS-04's "the one place that draws randomness uses `crypto.getRandomValues`" is read as "the one place that draws an id or a token", and that is tested.
- **SQ8.** TS-10 cannot be checked exactly without a TSX parser (none is installed, and none may be added). The heuristic and its blind spots are in the file header; its negative control is `negative control: TS-10 a long JSX sentence`. The plans' components hold three short prose literals below the 40-character bar ("Opening the assistant." in `AgentMount.tsx`, "This step did not finish." in `StepCard.tsx`, "From " in `Answer.tsx`); TS-10's reviewer duty still applies to them (finding S0-09, Minor).
- **SQ9.** Order: S0 Task 1 needs only K0a Task 1 (its expected counts are given for every later stage) and S0 Task 2 only FE0a Task 4. If the controller runs them later, nothing changes but the stage row that applies.
- **SQ10.** An open finding in node is a `todo` test; a failing `todo` makes node print `✖ failing tests:` with a stack, which is not "pristine output" (TEST-09). None is open now, so the output is clean; a future open finding accepts that noise to stay visible.
- **SQ11.** The controller's rulings of 2026-10-07 are encoded as waivers with their reason and date: S0-04 (`Source`, PY-03), S0-07 (`chatClient.ts`'s jitter, SEC-03) and the two shell clock reads (TS-04). A further waiver needs the same: a ruling, a reason, a date and a ledger line.

## Exit gate checklist

| Item | Task | Command that proves it |
|---|---|---|
| Python checker green on the current tree; the fixed plan findings stay fixed | 1 | `cd backend && PYTHONDONTWRITEBYTECODE=1 uv run pytest tests/test_agent_standards.py -o addopts="" -p no:warnings -rxs -q` (Task 1 Step 4 table) |
| Every Python rule has a violation it flags and a compliant twin it accepts (TEST-06) | 1 | the same run: 36 `test_each_rule_flags_its_violation` and 16 `test_each_rule_accepts_its_compliant_twin` cases pass |
| Python checker mutation rows M1.1 to M1.11 red then green | 1 | Task 1 Steps 6 to 16 |
| Stable under hash seeds | 1 | Task 1 Step 17 |
| TypeScript checker green; turn ids cryptographic and the waived `Math.random` confined to the jitter | 2 | `node --test tools/checks/agent/standards.test.ts` (`fail 0`, `todo 0`) |
| Every TypeScript rule and the lexer have negative controls | 2 | the same run: 4 `lexer:` tests, 18 `negative control:` and 8 `compliant twin` tests pass |
| TypeScript checker mutation rows T2.1 to T2.10 red then green | 2 | Task 2 Steps 7 to 16 |
| The TypeScript file type-checks under the tools' strict options | 2 | Task 2 Step 6 |
| Both checks under 2 s | 1, 2 | the summary lines of Task 1 Step 4 and Task 2 Step 4 |
| Two new files, no other file touched | 3 | Task 3 Step 2 |

## How this plan was checked

Every code block of this plan was extracted from this file with a small extractor written for it (it reads the two `Create ... with exactly:` blocks and applies the two stub-replacing `Edit`s exactly as Steps 1 and 3 say) into fresh scratch trees outside the repository; nothing was run in the repository. The code of the five W1 plans was extracted from their current files (K0a's `Create`/`Edit`/`Append` steps replayed in order, BE0's `file`/`stub` blocks, K0's stub and replacement blocks and its `__init__.py` append; FE0a's `Create`/`Overwrite ... with exactly:` blocks and FE0b's path-tagged blocks in order) and laid over a copy of the real `backend/phiuto` package and `tests/conftest.py`. This was done twice: first on the plans as they stood at 01:05 on 2026-10-07, then again on the revised plans after their owners fixed the S0 findings (the hashes in the header); the numbers here are from the second run. Results: the stub runs (Step 2) gave exactly the counts above; the GREEN runs gave the Task 1 Step 4 table at all five stages (nothing, K0a Task 1, K0a, K0a and BE0, all three) and the Task 2 Step 4 lines at four stages (no agent directory, FE0a Task 4, FE0a, FE0a and FE0b); all 16 stub modules of the three Python plans were checked: only K0a Task 1's `limits.py` stub breaks a rule (DOC-02), and it is replaced before S0 lands; in the first run a fixed finding turned its strict xfail into a failing `XPASS(strict)`, which is the mechanism an open finding uses. Each of the 11 Python and 10 TypeScript mutation rows, applied by exact string replacement to a copy, turned exactly its named test RED and the inverse replacement turned it GREEN. The full Python file was run three times and under `PYTHONHASHSEED=0` and `4242` with identical results (107 passed each time; pytest reports 0.16 s to 0.17 s, about 0.65 s wall with interpreter start); the node file three times (35 tests, 35 pass each time; about 0.16 s wall). The TypeScript file type-checks with `tsc` 5.9.3 under FE0a's `tools/checks/agent/tsconfig.json` options (exit 0, no output). Machine: macOS, Python 3.13, Node 25.8.2; Node 24 was not available and was not run. The plan findings S0-01 to S0-09 are listed with their evidence in the section "Plan findings" above.
