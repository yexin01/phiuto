"""An erasure holds against what is written after it: the company memory and the mark history are also written by a run
that was already going when the erasure was filed, and by a mark made later (docs/adr/0024). Every erasure here is the
store's own. The people and companies are invented."""

from __future__ import annotations

from pathlib import Path

import pytest

from phiuto import marks, memory
from phiuto.models import Lead, short_id
from phiuto.store import Store

KARIN, YLVA = "Karin Lindqvist", "Ylva Qvarnström"


def _lead(domain: str, name: str, person: str = "", group: tuple[str, ...] = ()) -> Lead:
    def who(said: str) -> dict:
        return {"id": short_id(said), "name": said, "title": "VD"}

    return Lead.model_validate({"id": short_id(domain), "status": "unreachable",
                                "company": {"id": short_id(domain), "name": name, "domain": domain,
                                            "website": f"https://{domain}/"},
                                "person": who(person) if person else None, "buying_group": [who(p) for p in group]})


def _end_run(store, settings, leads: list[Lead], run_id: str = "aaaaaaaaaaaa") -> dict:
    """What the engine does when a run ends: the final result, then the memory, from the leads it still holds — which
    no erasure has run over. Returns the stored result."""
    store.create_run(run_id, "https://nordlys.example", {})
    store.update_run(run_id, result_json={"leads": [lead.model_dump() for lead in leads], "rejected": []})
    memory.remember_delivery(store, settings, run_id, leads)
    store.update_run(run_id, status="done")
    return store.get_run(run_id)["result"]


def _remembered(store) -> dict[str, str]:
    return {row["company_key"]: row["name"] for row in memory.companies(store)}


def _exported(store) -> str:
    out = store.export_all()
    return str([out["company_memory"], out["mark_events"]]).lower()


# -- an erasure filed while a run is going --------------------------------------------------------------------------

def test_a_run_in_flight_does_not_remember_a_company_named_after_an_erased_person(store, settings):
    lead = _lead("klbygg.example", "Karin Lindqvist Bygg", person=KARIN)
    other = _lead("acme.example", "Acme AB", person="Nils Provsson")
    store.erase_person(KARIN, "klbygg.example")             # filed while the run is going

    result = _end_run(store, settings, [lead, other])

    assert {l["company"]["name"] for l in result["leads"]} == {"[erased on request] Bygg", "Acme AB"}
    assert _remembered(store) == {"acme.example": "Acme AB"}
    assert "karin" not in _exported(store)


@pytest.mark.parametrize("name, domain, lead", [
    (KARIN, "klbygg.example", {"name": "Karin Lindqvist Bygg"}),            # no person record on the lead at all
    (KARIN, "klbygg.example", {"name": "Karin  LINDQVISTS Byggfirma"}),     # the genitive, as the erasure reads it
    (KARIN, "klbygg.example", {"name": "Bygg (Karin Lindqvist)", "group": (KARIN,)}),
    (KARIN, "karin-lindqvist.example", {"name": "KL Bygg"}),
    (KARIN, "karin-lindqvist-bygg.example", {"name": "KL Bygg"}),
    (KARIN, "karinlindqvist.example", {"name": "KL Bygg"}),                 # run together
    (KARIN, "lindqvistkarin.example", {"name": "KL Bygg"}),                 # and surname first
    (KARIN, "karin-lindqvist.wixsite.com", {"name": "KL Bygg"}),
    (YLVA, "ylvaqvarnstrom.example", {"name": "YQ Bygg", "person": YLVA}),  # the accent is not in the address
    ("Anna Karin Provsson", "annakarinprovsson.example", {"name": "AKP", "person": "Anna Karin Provsson"}),
])
def test_a_run_in_flight_does_not_remember_what_an_erasure_would_forget(store, settings, name, domain, lead):
    store.erase_person(name, domain)

    _end_run(store, settings, [_lead(domain, **lead)])

    assert _remembered(store) == {}


def test_a_run_in_flight_still_remembers_the_employer_of_an_erased_person(store, settings):
    store.erase_person(KARIN, "hallsta-verkstad.example")

    _end_run(store, settings, [_lead("hallsta-verkstad.example", "Hallsta Verkstad AB", person=KARIN)])

    assert _remembered(store) == {"hallsta-verkstad.example": "Hallsta Verkstad AB"}


def test_an_erasure_filed_through_another_workspace_holds_for_the_memory_too(tmp_path: Path, settings):
    index: set[str] = set()
    first, second = (Store(tmp_path / f"{n}.sqlite3", pepper="shared", is_globally_erased=index.__contains__,
                           on_erase=index.add) for n in ("first", "second"))
    first.erase_person(KARIN, "karinlindqvist.example")

    _end_run(second, settings, [_lead("karinlindqvist.example", "Karin Lindqvist Konsult")])

    assert _remembered(second) == {}
    first.close()
    second.close()


# -- a mark made after an erasure ------------------------------------------------------------------------------------

@pytest.mark.parametrize("domain, name", [
    ("karinlindqvist.example", "Karin Lindqvist Redovisning"),      # the stored name is tombstoned, the domain is not
    ("klbygg.example", "Karin Lindqvist Bygg"),                     # no person record: the stored name stayed
])
def test_a_mark_does_not_bring_an_erased_sole_trader_back(store, settings, domain, name):
    lead = _lead(domain, name)
    store.erase_person(KARIN, domain)
    _end_run(store, settings, [lead])

    marks.record(store, settings, "aaaaaaaaaaaa", lead.id, "won")

    assert _remembered(store) == {}
    assert [(e.mark, e.company_key, e.facts) for e in marks.history(store)] == [("won", "", {})]
    assert store.get_outcomes("aaaaaaaaaaaa") == {lead.id: "won"}        # the seller's mark itself stands
    assert "karin" not in _exported(store)


def test_taking_back_an_old_mark_does_not_write_an_erased_sole_traders_domain(store, settings):
    lead = _lead("karinlindqvist.example", "Karin Lindqvist Redovisning")
    _end_run(store, settings, [lead])
    store.set_outcome("aaaaaaaaaaaa", lead.id, "meeting")           # marked before there was a history
    store.erase_person(KARIN, "karinlindqvist.example")

    assert marks.withdraw(store, settings, "aaaaaaaaaaaa", lead.id)

    assert [(e.company_key, e.facts) for e in marks.history(store)] == [("", {})]
    assert "karin" not in _exported(store)


# -- the history of a company that was restored before the erasure ---------------------------------------------------

def _marked_then_restored(store, settings, domain: str, name: str) -> None:
    lead = _lead(domain, name)
    _end_run(store, settings, [lead])
    marks.record(store, settings, "aaaaaaaaaaaa", lead.id, "meeting")
    memory.forget(store, domain)
    assert _remembered(store) == {}


@pytest.mark.parametrize("memory_on", [True, False])
@pytest.mark.parametrize("name, domain", [
    (KARIN, "karinlindqvist.example"),
    (KARIN, "karin-lindqvist.example"),
    (KARIN, "karin_lindqvist.example"),
    (KARIN, "lindqvistkarin.example"),
    (KARIN, "lindqvist-karin.example"),
    (YLVA, "ylvaqvarnstrom.example"),
    (YLVA, "ylva-qvarnstrom-bygg.example"),
    (YLVA, "ylvaqvarnström.example"),
    ("Anna Karin Provsson", "provssonannakarin.example"),
])
def test_an_erasure_takes_a_name_domain_out_of_the_history_of_a_restored_company(store, settings, memory_on, name, domain):
    settings.memory = memory_on
    _marked_then_restored(store, settings, domain, f"{name} Redovisning")

    store.erase_person(name, domain)

    assert [(e.company_key, e.facts) for e in marks.history(store)] == [("", {})]
    assert domain.split(".")[0] not in _exported(store)


@pytest.mark.parametrize("name, domain", [
    ("Bo Ek", "boekonomi.example"),                 # letters shared with a longer word are not the name
    (KARIN, "karinlindqvistbygg.example"),
    (KARIN, "johankarinlindqvistsson.example"),
    (KARIN, "karin.example"),                       # nor is a part of it
])
def test_a_domain_that_only_shares_letters_with_the_name_keeps_its_history(store, settings, name, domain):
    _marked_then_restored(store, settings, domain, "Invented AB")

    store.erase_person(name, domain)

    assert [e.company_key for e in marks.history(store)] == [domain]


def test_a_company_whose_whole_label_is_the_name_run_together_is_forgotten_whole(store, settings):
    lead = _lead("karinlindqvist.example", "KL Redovisning")
    _end_run(store, settings, [lead])
    marks.record(store, settings, "aaaaaaaaaaaa", lead.id, "won")

    store.erase_person(KARIN, "karinlindqvist.example")

    assert _remembered(store) == {} and [e.company_key for e in marks.history(store)] == [""]


def test_the_facts_of_a_mark_hold_no_company_name_for_an_erasure_to_go_by(store, settings):
    _marked_then_restored(store, settings, "klbygg.example", "Karin Lindqvist Bygg")
    assert "karin" not in str(marks.history(store)[0].facts).lower()
