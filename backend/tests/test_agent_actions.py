"""The action table and ``validate_intent``: the server, not the model, decides what the page may be asked to do (backend spec
section 3, "Intent protocol"; threat rows T2/T3/T4 and T17).

Mutations, each run on a private scratch copy of ``phiuto/`` and the tests, never in the repository file (controller ruling):
* seen red 2026-10-08 (scratch copy): M6.1 ``allowed = set(action_ids())`` (accept an id the client did not send)
  -> test_a_step_the_client_did_not_offer_is_dropped
* seen red 2026-10-08 (scratch copy): M6.2 the ``not action_requested`` demotion removed
  -> test_act_without_the_visitors_own_request_becomes_guide_and_keeps_its_steps
* seen red 2026-10-08 (scratch copy): M6.3 the unknown-key test of ``check_args`` removed (a free ``selector`` arg)
  -> test_the_json_table_is_the_static_enum_and_every_arg_is_bounded
* seen red 2026-10-08 (scratch copy): M6.4 the visitor-host test replaced by ``True``  -> test_the_website_must_be_one_the_visitor_typed
* seen red 2026-10-08 (scratch copy): M6.5 the ``GUIDE_ONLY`` demotion removed
  -> test_a_guide_only_id_inside_an_act_intent_turns_the_whole_intent_into_guide
* seen red 2026-10-08 (scratch copy): M6.6 ``known=known`` dropped from the text check
  -> test_a_filter_may_search_for_a_company_the_scout_found_but_not_for_a_person
* seen red 2026-10-08 (scratch copy): M6.7 the args size cap raised to 5120
  -> test_args_json_is_cut_at_exactly_512_bytes_though_the_json_is_valid
* seen red 2026-10-08 (scratch copy): M6.8 the visitor hosts are read for every step
  -> test_the_visitor_hosts_are_read_once_for_a_hundred_steps
* seen red 2026-10-08 (scratch copy): M6.9 ``from .. import booking`` in ``actions.py``
  -> test_agent_layers.py::test_an_agent_module_imports_only_the_pure_nets_and_its_own_packages[actions.py]
* seen red 2026-10-08 (scratch copy): M6.10 ``TABLE`` rebuilt on every access  -> test_the_table_is_read_once_and_is_one_object
* seen red 2026-10-08 (scratch copy): M6.11 the JSON handler catches the wrong error  -> test_a_malformed_args_json_drops_only_its_own_step
Fix round 1 (all M6 mutants re-run red on the fixed code too):
* seen red 2026-10-08 (scratch copy): R1.1 ``or not _is_bare_site(value)`` removed from ``_is_url`` (7 of 7 cases red)
  -> test_a_website_with_a_path_a_query_a_fragment_or_white_space_is_refused
* seen red 2026-10-08 (scratch copy): R1.2 the path clause removed  -> same test [path-with-markup], [double-slash]
* seen red 2026-10-08 (scratch copy): R1.3 the query clause removed  -> same test [query]
* seen red 2026-10-08 (scratch copy): R1.4 the fragment clause removed  -> same test [fragment]
* seen red 2026-10-08 (scratch copy): R1.5 the white-space and control clause removed  -> same test [tab-in-the-scheme]
* seen red 2026-10-08 (scratch copy): R1.6 ``strip_text(value) != value`` dropped from ``_is_url``
  -> test_a_website_with_an_invisible_character_is_refused_though_the_visitor_typed_it[zero-width-space]
* seen red 2026-10-08 (scratch copy): R1.7 ``json.dumps(args)`` without ``sort_keys``  -> test_two_steps_that_differ_only_in_key_order_are_one_step
* seen red 2026-10-08 (scratch copy): R1.8 ``atLeastOne`` back to ``not args``  -> test_an_empty_list_is_not_the_one_key_a_plan_needs (4 of 4)
* seen red 2026-10-08 (scratch copy): R1.9 arrays kept as lists  -> test_the_table_is_frozen_to_its_leaves
* seen red 2026-10-08 (scratch copy): R1.10 nested objects kept as dicts  -> test_the_table_is_frozen_to_its_leaves
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from phiuto.agent import actions

IDS = {
    "scout.brief.fill", "scout.brief.review", "scout.brief.adjust", "run.inspect.set", "leads.pause.set", "leads.view.set",
    "leads.open", "lead.queue.step", "leads.filter.set", "leads.filter.reset", "dossier.tab.set", "sources.lane.set",
    "sources.filter.set", "export.csv.download", "export.brief.copy", "scout.start", "scout.link.copy", "scout.again",
    "scout.export.server", "scout.delete"}
GUIDE_ONLY = {"export.csv.download", "export.brief.copy", "scout.start", "scout.link.copy", "scout.again",
              "scout.export.server", "scout.delete"}


def out(mode: str, *steps: tuple[str, object]) -> SimpleNamespace:
    """A ``ChatAnswerOut``-shaped object: the intent mode and ``(action_id, args)`` steps, args as the JSON text a model writes."""
    return SimpleNamespace(intent_mode=mode, steps=[SimpleNamespace(action_id=i, args_json=json.dumps(a)) for i, a in steps])


def run(o, offered=IDS, *, requested=True, texts=()):
    return actions.validate_intent(o, offered, action_requested=requested, visitor_texts=texts)


def test_the_json_table_is_the_static_enum_and_every_arg_is_bounded():
    assert set(actions.TABLE) == IDS == set(actions.ACTION_IDS) and len(actions.TABLE) == 20
    assert set(actions.GUIDE_ONLY) == GUIDE_ONLY                                  # F19 default: the exports are guide-only too
    assert {a["tier"] for a in actions.TABLE.values()} <= {"T0", "T1", "T2", "T3"}
    assert [i for i, a in actions.TABLE.items() if a["tier"] == "T2" and not a["guideOnly"]] == []     # no runnable T2 in v1
    for action_id, action in actions.TABLE.items():
        assert not (action["guideOnly"] is False and action["gesture"]), action_id                 # no runnable gesture id
        for name, rule in action["args"].items():
            assert rule["type"] in {"bool", "enum", "lead_id", "text", "url", "list", "int"}, (action_id, name)
            assert rule["type"] != "text" or rule["max"] <= 500
            assert rule["type"] != "list" or (rule["max"] <= 5 and rule["item"]["type"] in {"text", "enum"})
            assert rule["type"] != "enum" or rule["values"]
        assert not {"selector", "x", "y", "href", "script", "code", "html"} & set(action["args"]), action_id
    # a key the spec does not list is refused, whatever the id
    assert actions.check_args("leads.view.set", {"view": "table"}) == {"view": "table"}
    for extra in ({"view": "table", "selector": "#a"}, {"view": "table", "x": 1}, {"selector": "#a"}, {}):
        assert actions.check_args("leads.view.set", extra) is None, extra


def test_a_bounded_int_spec_is_enforced():
    rule = {"type": "int", "min": 1, "max": 9}
    assert [actions._valid(v, rule, set(), ()) for v in (1, 9, 0, 10, True, "5", 2.5)] == [True, True, False, False, False, False, False]


def test_tiers_are_set_by_the_server_from_the_table():
    steps = run(out("guide", ("leads.view.set", {"view": "board"}), ("scout.delete", {})))["steps"]
    assert [(s["action_id"], s["tier"]) for s in steps] == [("leads.view.set", "T1"), ("scout.delete", "T3")]
    assert all(set(s) == {"action_id", "args", "tier"} for s in steps)           # no confirm field with F19 at its default


def test_act_without_the_visitors_own_request_becomes_guide_and_keeps_its_steps():
    o = out("act", ("leads.view.set", {"view": "board"}), ("leads.filter.set", {"fit80": True}))
    assert run(o, requested=True) == {"mode": "act", "steps": [
        {"action_id": "leads.view.set", "args": {"view": "board"}, "tier": "T1"},
        {"action_id": "leads.filter.set", "args": {"fit80": True}, "tier": "T1"}]}
    demoted = run(o, requested=False)
    assert demoted["mode"] == "guide" and len(demoted["steps"]) == 2
    assert run(out("guide", ("leads.view.set", {"view": "board"})), requested=True)["mode"] == "guide"


def test_a_guide_only_id_inside_an_act_intent_turns_the_whole_intent_into_guide():
    result = run(out("act", ("leads.view.set", {"view": "board"}), ("scout.start", {})), requested=True)
    assert result["mode"] == "guide" and [s["action_id"] for s in result["steps"]] == ["leads.view.set", "scout.start"]
    assert run(out("act", ("export.csv.download", {})), requested=True)["mode"] == "guide"


def test_a_step_the_client_did_not_offer_is_dropped():
    o = out("act", ("leads.view.set", {"view": "board"}), ("leads.pause.set", {"paused": True}))
    assert [s["action_id"] for s in run(o, offered={"leads.view.set"})["steps"]] == ["leads.view.set"]
    assert run(o, offered=set()) is None
    assert run(out("act", ("scout.format.disk", {})), offered=IDS | {"scout.format.disk"}) is None     # an unknown id never survives


def test_an_intent_with_nothing_left_or_none_at_all_is_no_frame():
    assert run(out("none")) is None and run(out("act")) is None and run(out("guide", ("leads.view.set", {"view": "x"}))) is None


@pytest.mark.parametrize("action_id, args", [
    ("leads.view.set", {"view": "kanban"}), ("leads.view.set", {"view": ["table"]}), ("leads.pause.set", {"paused": "yes"}),
    ("leads.pause.set", {"paused": 1}), ("leads.open", {"lead_id": "../etc/passwd"}), ("leads.open", {"lead_id": "x" * 41}),
    ("leads.open", {}), ("lead.queue.step", {"dir": "left"}), ("leads.filter.set", {}), ("leads.filter.set", {"search": "x" * 81}),
    ("leads.filter.set", {"search": "Anna Svensson"}), ("leads.filter.set", {"search": "anna@firma.example.invalid"}),
    ("leads.filter.set", {"search": "https://evil.example.invalid/x"}), ("leads.filter.set", {"search": "a\U0000202eb"}),
    ("scout.brief.fill", {"roles": ["a"] * 6}), ("scout.brief.fill", {"signals": ["not_a_signal"]}),
    ("scout.brief.fill", {"offer": "x" * 501}), ("sources.lane.set", {"lane": "intranet"}),
    ("sources.filter.set", {"kinds": ["query", "hit", "fetch", "query"]}), ("scout.brief.review", {"anything": 1})])
def test_a_bad_argument_drops_the_step(action_id, args):
    assert run(out("guide", (action_id, args))) is None


def step_of(args_json):
    return SimpleNamespace(intent_mode="guide", steps=[SimpleNamespace(action_id="leads.filter.set", args_json=args_json)])


def test_args_json_is_cut_at_exactly_512_bytes_though_the_json_is_valid():
    """The step is valid on its own: only its length differs, so a mutant that raises the cap is seen (``{}`` would be refused by a
    filter for lack of arguments whatever the cap)."""
    base = json.dumps({"search": "a"}, separators=(",", ":"))
    at_cap = base + " " * (actions.ARGS_JSON_MAX - len(base.encode()))
    assert len(at_cap.encode()) == actions.ARGS_JSON_MAX == 512
    assert run(step_of(at_cap)) is not None
    assert run(step_of(at_cap + " ")) is None


def test_args_json_that_is_not_a_small_object_drops_the_step():
    for bad in ("[1]", "not json", '"table"', "[" * 400 + "]" * 400, '{"search": "\U0000d800"}'):
        assert run(step_of(bad)) is None, bad[:20]


def test_a_malformed_args_json_drops_only_its_own_step():
    texts = ("not json", '{"view": "board"}', "{", "null")
    o = SimpleNamespace(intent_mode="guide", steps=[SimpleNamespace(action_id="leads.view.set", args_json=t) for t in texts])
    assert [s["args"] for s in run(o)["steps"]] == [{"view": "board"}]


def test_importing_the_module_reads_no_file(monkeypatch):
    """The table is read on first use, not at import: a packaged file read at import breaks every tool that only imports the module."""
    def refuse(self, *args, **kwargs):
        raise AssertionError("a file was read while importing the module")

    monkeypatch.setattr(Path, "read_text", refuse)
    importlib.reload(actions)
    monkeypatch.undo()
    assert len(actions.TABLE) == 20


def test_the_table_is_read_once_and_is_one_object(monkeypatch):
    actions.load_table.cache_clear()
    reads: list[int] = []
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (reads.append(1), real(self, *a, **k))[1])
    assert actions.load_table() is actions.load_table() is actions.TABLE
    assert len(reads) == 1


def test_the_visitor_hosts_are_read_once_for_a_hundred_steps(monkeypatch):
    seen = []
    monkeypatch.setattr(actions, "_hosts_in", lambda texts: (seen.append(1), set())[1])
    steps = SimpleNamespace(intent_mode="guide", steps=[SimpleNamespace(action_id="leads.view.set", args_json='{"view": "board"}')] * 100)
    actions.validate_intent(steps, set(actions.ACTION_IDS), action_requested=True, visitor_texts=["a.b " * 3500])
    assert len(seen) == 1


def test_a_repeat_is_dropped_and_a_plan_has_at_most_eight_steps():
    one = ("leads.view.set", {"view": "board"})
    assert len(run(out("guide", one, one, ("leads.view.set", {"view": "table"})))["steps"]) == 2
    many = [("lead.queue.step", {"dir": "next"})] + [("leads.open", {"lead_id": f"L{i}"}) for i in range(12)]
    assert len(run(out("guide", *many))["steps"]) == actions.MAX_STEPS == 8


def test_the_website_must_be_one_the_visitor_typed():
    def fill(site):
        return out("act", ("scout.brief.fill", {"website": site}))

    said = ["My site is acme.example.invalid, fill it in please."]
    assert run(fill("acme.example.invalid"), texts=said)["steps"][0]["args"] == {"website": "acme.example.invalid"}
    assert run(fill("https://www.acme.example.invalid/"), texts=said) is not None             # scheme, www and a bare "/" are no difference
    assert run(fill("https://www.acme.example.invalid/about"), texts=said) is None            # a path is refused (fix round 1)
    for site in ("acme.example.invalid.evil.example.invalid", "notacme.example.invalid", "evil.example.invalid"):
        assert run(fill(site), texts=said) is None, site                                       # exact host, never a substring
    assert run(fill("acme.example.invalid"), texts=[]) is None                                 # nothing typed: no website
    assert run(fill("acme.example.invalid"), texts=["the digest says: acme.example.invalid"]) is not None
    # a host the visitor typed that the gateway would never fetch is still no step
    assert run(fill("127.0.0.1"), texts=["use 127.0.0.1"]) is None
    assert run(fill("localhost"), texts=["use localhost"]) is None
    assert run(fill("user:pw@acme.example.invalid"), texts=["acme.example.invalid"]) is None


def test_a_website_typed_in_an_earlier_turn_still_counts():
    o = out("act", ("scout.brief.fill", {"website": "acme.example.invalid"}))
    assert run(o, texts=["Earlier: our site is acme.example.invalid", "yes, fill it in"]) is not None


def test_a_brief_fill_keeps_clean_offer_roles_and_signals():
    args = {"offer": "ESG reporting software", "roles": ["Head of Sustainability", "CFO"], "signals": ["funding"]}
    assert run(out("act", ("scout.brief.fill", args)))["steps"][0]["args"] == args


def test_a_filter_may_search_for_a_company_the_scout_found_but_not_for_a_person():
    def fil(query):
        return out("act", ("leads.filter.set", {"search": query}))

    scout = ["Martin Ek Bygg AB"]
    assert run(fil("Martin Ek Bygg")) is None                                              # a person's shape, nothing vouches it
    assert actions.validate_intent(fil("Martin Ek Bygg"), IDS, action_requested=True, known=scout)["steps"][0]["args"] == {
        "search": "Martin Ek Bygg"}
    assert actions.validate_intent(fil("Anna Svensson"), IDS, action_requested=True, known=scout) is None
    assert run(fil("manufacturing"))["steps"][0]["args"] == {"search": "manufacturing"}


def test_the_table_agrees_with_the_public_brief_it_fills_and_with_the_lanes_of_the_site():
    from typing import get_args

    from phiuto.api import bodies

    fill = actions.TABLE["scout.brief.fill"]["args"]
    assert fill["signals"]["item"]["values"] == get_args(bodies.PUBLIC_SIGNAL_TYPES)          # both tuples: the table is frozen
    assert fill["offer"]["max"] <= bodies.MAX_PUBLIC_BRIEF_CHARS and fill["signals"]["max"] == bodies.MAX_PUBLIC_SIGNALS
    assert fill["roles"]["max"] == bodies.MAX_PUBLIC_PERSONAS and fill["roles"]["item"]["max"] == bodies.MAX_PUBLIC_PERSONA_CHARS
    lanes = actions.TABLE["sources.lane.set"]["args"]["lane"]["values"]
    assert len(lanes) == 9 and lanes[0] == "website" and lanes[-1] == "filings"


def test_a_fill_with_an_offer_roles_and_signals_fits_the_args_envelope():
    args = {"offer": "x" * 380, "roles": ["Head of Sustainability", "CFO", "Head of Finance"], "signals": ["funding", "expansion"]}
    assert len(json.dumps(args, separators=(",", ":")).encode()) <= actions.ARGS_JSON_MAX
    assert actions.check_args("scout.brief.fill", args) == args


# Fix round 1 (BE0-T6 review): a website is a bare site, the dedup key ignores key order, an empty list sets nothing, the table
# is frozen to its leaves.
SAID = ["My site is acme.example.invalid, fill it in please."]


def fill_site(site: str) -> SimpleNamespace:
    return out("act", ("scout.brief.fill", {"website": site}))


@pytest.mark.parametrize("site", [
    "acme.example.invalid/Anna Svensson anna@firma.example.invalid +46701234567", "acme.example.invalid/<script>x",
    'acme.example.invalid?q="onerror=1', "acme.example.invalid#@evil.example.invalid", "acme.example.invalid/a\tb",
    "ht\ttps://acme.example.invalid", "acme.example.invalid//"],
    ids=["path-with-a-person", "path-with-markup", "query", "fragment", "tab-in-the-path", "tab-in-the-scheme", "double-slash"])
def test_a_website_with_a_path_a_query_a_fragment_or_white_space_is_refused(site):
    assert run(fill_site(site), texts=SAID) is None


@pytest.mark.parametrize("site", ["acme.example.invalid", "https://acme.example.invalid", "https://acme.example.invalid/"])
def test_a_bare_website_with_a_scheme_or_one_trailing_slash_is_kept(site):
    assert run(fill_site(site), texts=SAID)["steps"][0]["args"] == {"website": site}


@pytest.mark.parametrize("cp", [0x200B, 0x202E], ids=["zero-width-space", "bidi-override"])
def test_a_website_with_an_invisible_character_is_refused_though_the_visitor_typed_it(cp):
    site = "acme" + chr(cp) + ".example.invalid"
    assert run(fill_site(site), texts=[f"My site is {site}"]) is None


def test_two_steps_that_differ_only_in_key_order_are_one_step():
    texts = ('{"fit80": true, "timing": true}', '{"timing": true, "fit80": true}')
    o = SimpleNamespace(intent_mode="guide", steps=[SimpleNamespace(action_id="leads.filter.set", args_json=t) for t in texts])
    assert len(run(o)["steps"]) == 1


@pytest.mark.parametrize("action_id, args", [
    ("scout.brief.fill", {"roles": []}), ("scout.brief.fill", {"signals": []}), ("sources.filter.set", {"kinds": []}),
    ("scout.brief.fill", {"roles": [], "signals": []})])
def test_an_empty_list_is_not_the_one_key_a_plan_needs(action_id, args):
    assert actions.check_args(action_id, args) is None


def test_a_filter_set_to_false_still_counts_as_the_one_key():
    assert actions.check_args("leads.filter.set", {"fit80": False}) == {"fit80": False}


def test_the_table_is_frozen_to_its_leaves():
    view = actions.load_table()["leads.view.set"]
    try:
        with pytest.raises(AttributeError):
            view["args"]["view"]["values"].append("kanban")
        with pytest.raises(TypeError):
            view["args"]["view"]["type"] = "text"
        with pytest.raises(TypeError):
            view["tier"] = "T0"
    finally:
        actions.load_table.cache_clear()          # a regression must not hand a changed table to the next test
