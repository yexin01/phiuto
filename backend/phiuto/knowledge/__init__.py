"""What "Ask Phiuto" knows, and how it cites it: a leaf package.

Nothing is imported here, on purpose: ``phiuto.hosting`` and the agent plane import single modules of this package
(``limits``, ``sources``) and must not pull the whole of it in with them. Import what you need from the module that
holds it, for example ``from phiuto.knowledge.limits import STEP_LABELS``.

A leaf means: this package imports ``htmltext``, ``untrusted``, ``claimcheck`` and (in later phases) ``urls``, ``shown``,
``namesafe``, ``contact``, ``redact`` and ``apiclient``, never ``agent``, ``agentplane``, ``api`` or ``server``. The
K0a modules (``limits``, ``hygiene``, ``sources``, ``claims``, ``prompt``) and ``retrieval`` are pure and I/O-free: no
file, no network, no clock. The K0 front door reads its two reviewed data files only in named loaders
(``handbook.load``, ``closed.load``) that ``static.Knowledge`` calls when it is built, never at import. Tests
(``tests/test_knowledge_sources.py``, ``tests/test_agent_standards.py``) hold these rules.
"""

# Extension notes (DOC-03). The re-export below is the only way ``Knowledge`` and ``StaticAnswer`` leave the package.
#   add a handbook entry: a row in data/platform_handbook.json (draft first), one must-serve paraphrase in
#     tests/test_knowledge_retrieval.py, the id in nothing else; the founder's approval is a ledger edit (Task 12).
#   add a closed intent: a row in data/closed_answers.json, PROBES in tests/test_knowledge_closed.py and negatives in
#     tests/fixtures/knowledge/negatives.json.
#   add a locale: ``Entry`` and both parsers (a text_xx field), ``static_answer`` (the language rule), ``to_wire``, the
#     28 rows and the four test files.
#   add a knowledge layer (craft pack, K1): a new module that reuses ``retrieval.Index``, one branch in ``static_answer``.
__all__ = ["Knowledge", "StaticAnswer"]


def __getattr__(name: str) -> object:
    """``from phiuto.knowledge import Knowledge`` without importing ``auth`` and ``hosting`` at package import: the
    backend imports the cheap submodules (``hygiene``, ``limits``) from places that must stay light."""
    if name in __all__:
        from . import static
        return getattr(static, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
