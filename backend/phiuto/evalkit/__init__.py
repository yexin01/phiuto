"""evalkit — how Phiuto proves its quality and its cost instead of asserting them
(docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md §7).

Operator-only, never on a request path. ``stats`` is the arithmetic of a claim (intervals, kappa,
prediction-powered inference, McNemar); ``snapshot`` freezes a run's web and replays it offline;
``versions`` stamps what produced a result; ``economics`` states cost per qualified lead with its
denominator and n. Usage: ``uv run python -m phiuto.evalkit --help``."""
