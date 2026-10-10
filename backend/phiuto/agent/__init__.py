"""Ask Phiuto's agent core: the pure modules of the chat (wire contract, input hygiene, action table, answer resolution, output
net, prompts, profiles, closed vocabulary).

This file imports NOTHING, on purpose: ``phiuto.hosting`` imports ``phiuto.agent.profiles`` at module level, and ``hosting`` is
imported by ``control`` and ``tenancy``, so importing the package must stay free of every other ``phiuto`` module or an import
cycle closes. ``tests/test_agent_layers.py`` pins that, and the rest of the layering (``phiuto.agent`` never imports
``phiuto.server`` or ``phiuto.api``; the leaf package ``phiuto.knowledge`` never imports ``phiuto.agent``).

Extension notes (DOC-03):
  add an action: a row in ``data/agent_actions.json`` (id, tier, args spec), its tests in ``tests/test_agent_actions.py``; the
    frontend registry (``agent/registry.ts``, later waves) and ``tools/checks/check-agent-registry.mjs`` read the same ids.
  add a refusal or status sentence: ``vocab.CHAT_VOCAB`` (founder copy approval first) and ``tests/test_agent_vocab.py``.
  add a frame field: ``wire.py`` (the allow-list in ``project_frame``), the golden ``tests/fixtures/agent/wire_golden.json``
    and the parser ``frontend/src/app/scout/agent/chatWire.ts`` in the same sitting (compatibility rule in ``wire``).
  add a hygiene mask: ``hygiene.py``, a row in ``tests/fixtures/agent/hostile_corpus.json`` (code-point arrays), and the
    pattern in ``tests/test_agent_redos.py`` if it sees untrusted text.
  add a profile: ``profiles.py`` (literals only: ``hosting`` imports it) and ``tests/test_agent_layers.py``."""
