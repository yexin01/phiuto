"""evalkit — how Phiuto proves its quality and its cost instead of asserting them
(docs/superpowers/specs/2026-09-24-phiuto-tech-sellers-sweden-design.md §7).

Operator-only, never on a request path. ``stats`` is the arithmetic of a claim (intervals, kappa,
prediction-powered inference, McNemar); ``snapshot`` freezes a run's web and replays it offline;
``versions`` stamps what produced a result; ``economics`` states cost per qualified lead with its
denominator and n. ``scorecard`` turns stored runs and the seller's marks into numbers two versions can be
compared on, ``ratchet`` is the gate a changed behaviour passes before it becomes a default (docs/adr/0028),
and ``criteria`` and ``jevreport`` say which criteria and which Jev answers do the work.
Usage: ``uv run python -m phiuto.evalkit --help``."""
