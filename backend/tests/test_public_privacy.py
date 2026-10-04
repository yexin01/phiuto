"""What an anonymous visitor's projection lets through about a PERSON, field by field (B2 review, 2026-09-29).

The founder's rule is companies and roles only: no name, no address, no number, no profile. ``test_publicview`` pins
examples; this walks EVERY string field of the projection, because the review found the nets were pinned in about half
of them (``privacy-08``: 21 of 51 single-net removals survived the suite) and that one datum could have a screened door
and an unscreened one (``privacy-04``). A new text field a model fills is now a failing test until someone screens it or
says, here, in a reviewable list, why it cannot carry a person.

The walk's row also holds what the extras store (X1a; ``phiuto.extras``): a lead's ``extra_facts`` (hiring, the site's own
facts, DNS, the newsroom, the site's timeline, the corporate group) and the result's market card and moderation record,
so every string ``extras.public_lead`` / ``public_group`` / ``public_market`` lets out is probed like any other field.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

from phiuto import publicview
from phiuto.api.exports import run_export
from tests.test_publicview import TOKEN, hosted_row, strings

# What a lead and a result store of the extras, as the facade made them for a synthetic company (fixture's ``_note``).
EXTRAS: dict[str, Any] = json.loads((Path(__file__).parent / "fixtures" / "public" / "extras.json").read_text("utf-8"))


def extras_row(**over: Any) -> dict[str, Any]:
    """``hosted_row`` with the extras stored on its lead and its result."""
    row = hosted_row(**over)
    row["result"]["leads"][0]["extra_facts"] = copy.deepcopy(EXTRAS["extra_facts"])
    row["result"]["market"] = copy.deepcopy(EXTRAS["market"])
    row["result"]["moderation"] = copy.deepcopy(EXTRAS["moderation"])
    return row

# The strings of a run a model or a page wrote that the projection must screen — the fields the probes replace.
CONTACT_PROBES = {"an address": "kontakta lars@fiktivia.example", "a phone number": "ring direkt 070-123 45 67",
                  "a handle": "@larsinkop", "a profile": "linkedin.com/in/lsvensson-7788"}
NAME_PROBE = "Grundare Anna Svensson"
# What VOUCHES for words (the name net's ``allow``): replacing these with a probe would vouch for the probe itself, and
# what they may vouch for is tested on its own (``test_a_string_a_model_wrote_about_the_market_vouches_for_no_name``).
VOUCHING_SOURCES = re.compile(
    r"^(model\.(seller_name|offer\.value|category\.value|competitors\[\]\.name|icp\.(sectors|geographies|company_types)\[\])"
    r"|goal\.(competitors|geographies|persona\[\]\.(function|titles\[\]))"
    r"|strategy\.segments\[\]\.(alternatives\[\]\.name|sectors\[\])"
    r"|result\.leads\[\]\.company\.(name|city|country)|result\.rejected\[\]\.company_name)")
# Fields that pass a NAME probe, and why each can: not text at all (an id, an enumeration the engine chose, a timestamp, a
# domain or URL the URL rules judge) or a sentence the ENGINE composed from counts and its own vocabulary and holds to
# STRICT. Nothing a model wrote about a company or the seller belongs here — that is what this test is for.
STRUCTURED = re.compile(
    r"(^|\.)(id|criterion_id|segment_id|kind|status|stage|mode|origin|relation|language|verdict|route|reason_code|"
    r"source_type|archetype|signal_type|type|strength_label|termination|limited_by|confidence|created_at|updated_at|"
    r"fetched_at|independence_group|source_kind|domain|website|seller_country|seller_domain)$")
ENGINE = re.compile(
    r"^(plan\.(sentence|rungs\[\]\.(title|sources\[\])|stop_conditions\[\]|wont_attempt\[\])"
    r"|result\.gap_report\.(funnel\[\]\.label|next_steps\[\]|source_yield\[\]\.label)"
    r"|result\.leads\[\]\.(gaps\[\]|routing\.reason|confidence\.basis\[\]|competitor_view\[\]\.competitor)"
    r"|result\.rejected\[\]\.reason_code)")


def _leaves(value: Any, path: tuple = ()):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _leaves(item, path + (key,))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from _leaves(item, path + (i,))


def _generic(path: tuple) -> str:
    return ".".join("[]" if isinstance(p, int) else str(p) for p in path).replace(".[]", "[]")


def _chosen(base: dict[str, Any], skip: re.Pattern[str] | None = None) -> list[tuple[tuple, str]]:
    """The strings of the stored run the view shows verbatim — the ones a probe can be planted in."""
    shown = set(strings(publicview.public_view(base, token=TOKEN)))
    return [(p, v) for p, v in _leaves(base) if v and v in shown and not (skip and skip.match(_generic(p)))]


def _walk(probe: str, *, skip: re.Pattern[str] | None = None) -> tuple[set[str], int]:
    """Replace every string of the stored run that the view shows verbatim with ``probe`` + its own mark, project once, and
    say which field patterns the mark came out of."""
    base = extras_row()
    chosen = _chosen(base, skip)
    row, marks = copy.deepcopy(base), {}
    for i, (path, _v) in enumerate(chosen):
        mark = f"ZQ{i}X"
        marks[mark] = _generic(path)
        target = row
        for p in path[:-1]:
            target = target[p]
        target[path[-1]] = f"{probe} {mark}"
    out = json.dumps(publicview.public_view(row, token=TOKEN), ensure_ascii=False)
    return {pattern for mark, pattern in marks.items() if mark in out}, len(chosen)


@pytest.mark.parametrize("what, probe", CONTACT_PROBES.items())
def test_a_contact_detail_comes_out_of_no_field_of_the_projection(what, probe):
    """privacy-01: 186 of the 256 text fields let an e-mail through, 209 a phone or a profile. There is no allow-list
    here: not one string field, whatever wrote it, may carry the probe."""
    leaked, tried = _walk(probe)
    assert tried > 150, "the fixture no longer exercises the projection"
    assert leaked == set(), f"{what} passes through: {sorted(leaked)}"


def test_a_name_passes_only_through_fields_no_model_or_page_wrote():
    leaked, tried = _walk(NAME_PROBE, skip=VOUCHING_SOURCES)
    assert tried > 150
    text_fields = {f for f in leaked if not STRUCTURED.search(f) and not ENGINE.match(f)}
    assert text_fields == set(), f"a name passes through model or page text: {sorted(text_fields)}"


def test_the_walk_can_see_a_leak(monkeypatch):
    """The walk proves nothing if it cannot fail: with the quote screen AND the last net taken off, it must name quotes."""
    monkeypatch.setattr(publicview._Screen, "quote", lambda self, value: value if isinstance(value, str) else "")
    monkeypatch.setattr(publicview, "_contactless", lambda text: text)
    leaked, _ = _walk(CONTACT_PROBES["a handle"])
    assert any(f.endswith("quote") for f in leaked), leaked


# Every family of what the extras store, by the stored path the walk plants a probe in: a field of each must be shown
# verbatim (else the walk never reaches it and proves nothing about it)
EXTRAS_FAMILIES = ("result.leads[].extra_facts.ats.", "result.leads[].extra_facts.sitefacts.",
                   "result.leads[].extra_facts.dnsfacts.", "result.leads[].extra_facts.newsroom.",
                   "result.leads[].extra_facts.timeline[].", "result.leads[].extra_facts.group.",
                   "result.market.market_size[].", "result.market.market_context[].", "result.market.market_scout")


def test_the_walk_plants_its_probes_in_every_family_of_the_extras():
    planted = {_generic(path) for path, _value in _chosen(extras_row())}
    for family in EXTRAS_FAMILIES:
        assert any(path.startswith(family) for path in planted), family
    assert len([p for p in planted if "extra_facts" in p or p.startswith("result.market")]) > 60


def test_the_walk_sees_a_leak_in_the_extras_when_their_nets_are_taken_off(monkeypatch):
    """With the facade's projections replaced by raw copies (no screen, no whitelist), the walk names extras fields."""
    from phiuto import extras
    monkeypatch.setattr(extras, "public_lead", lambda facts, *a, **k: {"hiring": (facts or {}).get("ats")})
    monkeypatch.setattr(publicview, "_contactless", lambda text: text)
    leaked, _ = _walk(CONTACT_PROBES["an address"])
    assert any(f.startswith("result.leads[].extra_facts.ats.") for f in leaked), leaked


# ── a person in what each extra stores never reaches a visitor (X1a) ─────────

PERSON, MAILBOX, SLUG = "Anna Exempel", "person@example.com", "anna-exempel"


def _named_extras_row() -> dict[str, Any]:
    """The extras with a person planted where each module could carry one: an ATS job title and a department, a
    recruiter object the wire types do not declare, a sitefacts founder ``Person`` and a declared name, a GLEIF legal
    name and a parent named after its owner, the newsroom's address and its headline (a signal), a timeline label, a
    DNS hint, a market sentence — and an e-mail address beside each."""
    row = extras_row()
    lead = row["result"]["leads"][0]
    facts = lead["extra_facts"]
    ats = facts["ats"]
    ats["matching"][0]["title"] = f"Talent Partner {PERSON}"
    ats["by_department"][0]["department"] = f"{PERSON} — People team"
    ats["locations"].append(f"Skriv till {MAILBOX}")
    ats["recruiter"] = {"name": PERSON, "email": MAILBOX}
    org = facts["sitefacts"]["org"]
    org["founder"] = {"@type": "Person", "name": PERSON, "email": MAILBOX}
    org["name"] = f"Grundare {PERSON}"
    facts["sitefacts"]["motion_evidence"][0]["phrase"] = f"mejla {MAILBOX}"
    facts["group"]["legal_name"] = PERSON
    facts["group"]["parent"]["name"] = f"{PERSON} Holding AB"
    facts["newsroom"]["url"] = f"https://fiktivia.example/nyheter/{SLUG}"
    facts["newsroom"]["basis"] = f"Read from {PERSON}'s newsroom feed"
    facts["timeline"][0]["label"] = f"{PERSON} pricing page"
    facts["dnsfacts"]["vendors"][0]["record_hint"] = MAILBOX
    lead["signals"].append({"type": "news_mention", "summary": f"{PERSON} tar över som vd, announced by the company on "
                            "2026-09-10 (press release)", "date": "2026-09-10", "age_days": 21, "strength": 0.3,
                            "strength_label": "moderate", "verified": True, "evidence": [{
                                "url": f"https://fiktivia.example/nyheter/{SLUG}-tar-over", "quote": f"{PERSON} tar över",
                                "grounded": True, "source_kind": "press"}]})
    row["result"]["market"]["market_context"][0]["text"] = f"{PERSON} says 21.9% of enterprises use BI software."
    row["result"]["market"]["market_scout"] = f"{PERSON} examined 60 companies; write to {MAILBOX}."
    return row


def _no_person(text: str, where: str) -> None:
    for word in ("Exempel", "exempel", MAILBOX, "person@"):
        assert word not in text, (where, word)


def test_a_person_in_any_extra_reaches_no_public_answer_json_csv_or_html():
    row = _named_extras_row()
    assert PERSON in json.dumps(row, ensure_ascii=False) and MAILBOX in json.dumps(row)
    view = publicview.public_view(row, token=TOKEN)
    _no_person(json.dumps(view, ensure_ascii=False), "json")
    for fmt in ("csv", "html"):
        answer = run_export(view, fmt, stem="scout", public=True)
        _no_person(answer.body.decode("utf-8"), fmt)
    lead = view["result"]["leads"][0]
    # each module's company-level facts still leave: the projection withholds the person, not the extra
    hiring = lead["hiring"]
    assert hiring["board_url"] == "https://job-boards.greenhouse.io/fiktivia" and "recruiter" not in hiring
    assert hiring["matching"] == [] and hiring["by_department"][0]["department"] == ""
    assert "founder" not in lead["site"]["org"] and lead["site"]["org"]["legal_name"] == "Fiktivia Mjukvara AB"
    assert lead["newsroom"]["url"] == "https://fiktivia.example/" and lead["newsroom"]["format"] == "rss"
    assert "site_timeline" not in lead                      # its one event's label named someone: dropped, not blanked
    # a registered name that is a person's takes its LEI, record link and group key with it (gleif.lead_name)
    group = lead["company"]["group"]
    assert (group["legal_name"], group["lei"], group["record_url"], group["group_key"]) == ("", "", "", "")
    assert (group["parent"]["name"], group["parent"]["lei"], group["parent"]["country"]) == ("", "", "LU")
    assert view["result"]["market_size"] and view["result"]["market_context"] == []
    assert view["result"]["market_scout"] == ""


def _source(lane: str, engine: str, **text: str) -> dict[str, Any]:
    return {"seq": 1, "ts": "t", "kind": "hit", "lane": lane, "engine": engine, "tier": "free", "query": "",
            "url": "https://fiktivia.example/", "title": "", "snippet": "", "outcome": "ok", "bytes": 0, "meta": {},
            **text}


# A person in each lane an extra files rows under (INTEGRATION-extras §4): the row's words as the module would have
# written them had a source named someone
NAMED_EXTRAS_ROWS = [
    _source("job_ads", "ats", title=f"Talent Partner {PERSON}", url=f"https://job-boards.greenhouse.io/x/{SLUG}"),
    _source("news", "newsroom", title=f"{PERSON} tar över som vd", snippet=f"{PERSON} {MAILBOX}",
            url=f"https://fiktivia.example/nyheter/{SLUG}-tar-over"),
    _source("registers", "gleif", title=PERSON, query=f"{PERSON} {MAILBOX}"),
    _source("tech", "dns_over_https", title=f"TXT {MAILBOX}", snippet=f"contact {MAILBOX}"),
    _source("website", "sitemap", title=f"Om {PERSON}", url=f"https://fiktivia.example/om/{SLUG}"),
    _source("statistics", "scb", query=f"{PERSON} {MAILBOX}", snippet=PERSON,
            url=f"https://statistikdatabasen.scb.se/{SLUG}"),
    _source("archive", "wayback_cdx", title=f"Grundare {PERSON}", snippet=PERSON,
            url=f"https://web.archive.org/web/2026/https://fiktivia.example/{SLUG}"),
]


@pytest.mark.parametrize("row", NAMED_EXTRAS_ROWS, ids=[r["lane"] for r in NAMED_EXTRAS_ROWS])
def test_a_person_in_an_extras_provenance_row_reaches_no_visitor_whatever_its_lane(row):
    shown = publicview.public_source(row)
    assert shown["lane"] == row["lane"]
    _no_person(json.dumps(shown, ensure_ascii=False), row["lane"])


# ── the four families, end to end ────────────────────────────────────────────


def _view(mutate) -> dict[str, Any]:
    row = hosted_row()
    mutate(row)
    return publicview.public_view(row, token=TOKEN)


def _text(view: Any) -> str:
    return json.dumps(view, ensure_ascii=False)


def _quote_of_first_lead(row: dict[str, Any], quote: str) -> None:
    row["result"]["leads"][0]["criteria"][0]["evidence"][0]["quote"] = quote


def test_a_generic_company_mailbox_stays_the_answer_and_a_quote_carrying_it_does_not():
    view = _view(lambda row: _quote_of_first_lead(row, "Skriv till info@acme.example för offert"))
    lead = view["result"]["leads"][0]
    assert lead["company_route"]["value"] == "info@acme.example" and lead["company_route"]["scope"] == "generic"
    assert "info@acme.example" not in _text(lead["criteria"]) and lead["criteria"][0]["evidence"][0]["quote"] == ""


@pytest.mark.parametrize("quote", [
    "Lars\nEkdahl\nHallbarhetschef", "Anna\nSvensson", "CEO\nSatya\nNadella", "Kontakta Anna\r\nSvensson", "Erik Berg CFO",
])
def test_a_name_split_over_lines_or_cells_is_withheld_privacy_02(quote):
    view = _view(lambda row: _quote_of_first_lead(row, quote))
    assert view["result"]["leads"][0]["criteria"][0]["evidence"][0]["quote"] == ""


def test_a_string_a_model_wrote_about_the_market_vouches_for_no_name_privacy_03():
    """One sector — or one geography, kind of company, persona title — of given names and surnames used to vouch for every
    word of it, so "Grundare Anna Svensson leder bolaget" and a /om-oss/anna-svensson slug passed on EVERY lead."""
    def poison(row: dict[str, Any]) -> None:
        _quote_of_first_lead(row, "Grundare Anna Svensson leder bolaget")
        row["result"]["leads"][0]["signals"][2]["evidence"][0]["url"] = "https://acme.example/om-oss/anna-svensson"
        row["model"]["icp"]["sectors"] = ["Anna Erik Per Lina Svensson Berg Ekstrom Holm", "Manufacturing"]
        row["model"]["icp"]["company_types"] = ["Anna Svensson"]
        row["goal"]["geographies"] = ["Anna Svensson"]
        row["goal"]["persona"][0]["titles"] = ["Anna Svensson, CEO", "Hållbarhetschef"]
        row["strategy"]["segments"][0]["sectors"] = ["Erik Berg"]
    view = _view(poison)
    lead = view["result"]["leads"][0]
    assert lead["criteria"][0]["evidence"][0]["quote"] == ""
    hiring = next(sig for sig in lead["signals"] if sig["type"] == "hiring_relevant_role")
    assert hiring["evidence"][0]["url"] == "https://acme.example/"
    assert view["model"]["icp"]["sectors"] == ["Manufacturing"] and view["model"]["icp"]["company_types"] == []
    assert view["strategy"]["segments"][0]["sectors"] == []


def test_a_seller_or_competitor_name_of_many_words_vouches_for_none_of_them_privacy_03():
    def poison(row: dict[str, Any]) -> None:
        _quote_of_first_lead(row, "Grundare Anna Svensson leder bolaget")
        row["model"]["competitors"] = [{"name": "Anna Erik Per Lina Svensson Berg Ekstrom Holm", "angle": "", "status": "stated"}]
        row["goal"]["competitors"] = ["Anna Erik Svensson Berg Lina Per Holm Ekstrom"]
    assert _view(poison)["result"]["leads"][0]["criteria"][0]["evidence"][0]["quote"] == ""
    # the playbook vouches for its own alternatives' names the same way (and only up to a few words)
    def playbook(row: dict[str, Any]) -> None:
        segment = row["strategy"]["segments"][0]
        segment["alternatives"][0]["name"] = "Anna Erik Per Lina Svensson Berg Ekstrom Holm"
        segment["rationale"] = "Grundare Anna Svensson leder bolaget"
    assert _view(playbook)["strategy"]["segments"][0]["rationale"] == ""
    # …and a family firm of two or three words still vouches for itself
    def family(row: dict[str, Any]) -> None:
        _quote_of_first_lead(row, "Martin Servera levererar till restauranger")
        row["model"]["competitors"] = [{"name": "Martin Servera", "angle": "", "status": "stated"}]
    assert _view(family)["result"]["leads"][0]["criteria"][0]["evidence"][0]["quote"] == "Martin Servera levererar till restauranger"


def test_model_text_carried_by_engine_lines_is_screened_for_names_privacy_04():
    def poison(row: dict[str, Any]) -> None:
        row["model"]["gaps_flagged"] = ["The site names Anna Svensson as founder but says nothing about who owns sustainability",
                                        "Nothing states the number of employees"]
        row["strategy"]["flags"] = ["Anna Svensson left the company", "A page Phiuto read (https://nordlys.example/) was thin"]
        row["goal"]["assumptions"] = ["Anna Svensson approves the budget", "The market is Sweden"]
        row["goal"]["statement"] = "Find 3 companies where Anna Svensson signs"
        row["goal"]["exclusions"] = ["Olle Provsson Konsult", "Hallsta Verkstad AB"]
        row["goal"]["signal_focus"] = ["Erik Berg appointed", "expansion"]
    view = _view(poison)
    assert view["model"]["gaps_flagged"] == ["Nothing states the number of employees"]
    assert view["strategy"]["flags"] == ["A page Phiuto read (https://nordlys.example/) was thin"]
    assert view["goal"]["assumptions"] == ["The market is Sweden"] and view["goal"]["statement"] == ""
    assert view["goal"]["exclusions"] == ["Hallsta Verkstad AB"] and view["goal"]["signal_focus"] == ["expansion"]


def test_the_money_and_provider_net_is_not_lost_on_mixed_lines_privacy_04():
    """``mixed`` is STRICT plus the name net, not the name net alone: an engine sentence around a model's words keeps the
    engine's rules."""
    view = _view(lambda row: row["model"].update(gaps_flagged=["Confirm the budget of €4 with the team", "Plain gap"]))
    assert view["model"]["gaps_flagged"] == ["Plain gap"]


def test_a_persona_title_is_a_role_not_a_person_or_an_address_privacy_04():
    def poison(row: dict[str, Any]) -> None:
        row["goal"]["persona"][0]["function"] = "Sustainability"
        row["goal"]["persona"][0]["titles"] = ["Anna Svensson, CEO", "CEO Satya Nadella", "Hållbarhetschef Karin Lindqvist",
                                               "chef@acme.example", "https://x.example/anna", "Head of Sustainability",
                                               "Hållbarhetschef", "VD", "Kvalitets- och miljöansvarig",
                                               "Direktör Ptolemaios Kaczmarek"]     # neither word is on the given-name list
    titles = _view(poison)["goal"]["persona"][0]["titles"]
    assert titles == ["Head of Sustainability", "Hållbarhetschef", "VD", "Kvalitets- och miljöansvarig"]


def test_a_company_that_is_a_persons_own_reading_of_a_sector_is_screened_too():
    assert _view(lambda row: row["result"]["leads"][0]["company"].update(sector="Grundare Anna Svensson"))["result"]["leads"][0]["company"]["sector"] == ""
    assert _view(lambda row: row["result"]["leads"][0]["company"].update(sector="Steel"))["result"]["leads"][0]["company"]["sector"] == "Steel"


def test_a_profile_url_and_an_address_in_a_url_lose_their_path():
    def poison(row: dict[str, Any]) -> None:
        evidence = row["result"]["leads"][0]["criteria"][0]["evidence"]
        evidence[0]["url"] = "https://www.linkedin.com/in/lsvensson-7788"
        row["result"]["leads"][0]["company"]["evidence"][0]["url"] = "https://acme.example/staff/lars@acme.example"
        row["result"]["leads"][0]["company"]["evidence"][1]["url"] = "https://acme.example/kontakt?tel=070-123-45-67"
    lead = _view(poison)["result"]["leads"][0]
    assert lead["criteria"][0]["evidence"][0]["url"] == "https://www.linkedin.com/"
    assert [e["url"] for e in lead["company"]["evidence"][:2]] == ["https://acme.example/", "https://acme.example/"]


def test_what_they_run_leaves_as_phiutos_words_about_a_page_and_nothing_a_page_wrote_c2():
    """C2: a stack item is a vendor and a basis from Phiuto's own rules about a company page — a stored one that says
    more (a name, a mailbox, a named page's path, a date that is no date) leaves screened, or not at all; the walk
    above probes each of its fields, this pins the four families on it end to end."""
    def poison(row: dict[str, Any]) -> None:
        lead, good = row["result"]["leads"][0], row["result"]["leads"][0]["stack"][0]
        mailbox_page = "https://acme.example/in/lars@x.se"
        lead["stack"] = [{**good, "vendor": NAME_PROBE}, {**good, "basis": CONTACT_PROBES["an address"]},
                         {**good, "category": CONTACT_PROBES["a phone number"], "url": mailbox_page},
                         {**good, "seen_at": CONTACT_PROBES["a handle"]}, {**good, "url": CONTACT_PROBES["a profile"]}]
        row["result"]["stack_summary"] = [
            {"vendor": NAME_PROBE, "category": "crm", "n_companies": 1},
            {"vendor": "HubSpot", "category": CONTACT_PROBES["a handle"], "n_companies": 1}]
    view = _view(poison)
    text = _text({"stack": view["result"]["leads"][0]["stack"], "summary": view["result"]["stack_summary"]})
    assert "Anna" not in text and "lars" not in text and "070" not in text and "@larsinkop" not in text
    assert "lsvensson" not in text
    stack = view["result"]["leads"][0]["stack"]
    assert [(i["basis"], i["category"], i["url"], i["seen_at"]) for i in stack] == [
        ("", "crm-marketing", "https://acme.example/", "2026-09-29T10:01:00+00:00"),
        ("script from hs-scripts.com", "", "https://acme.example/", "2026-09-29T10:01:00+00:00"),
        ("script from hs-scripts.com", "crm-marketing", "https://acme.example/", ""),
        ("script from hs-scripts.com", "crm-marketing", "", "2026-09-29T10:01:00+00:00")]
    assert view["result"]["stack_summary"] == [{"vendor": "HubSpot", "category": "", "n_companies": 1}]


def test_a_site_named_on_its_own_is_kept_and_the_engines_own_sentences_are_not_taken_for_a_handle():
    """Found by diffing a full offline scout before and after the contact net: an evidence's ``independence_group`` is a
    site ("linkedin.com"), and a routing reason is the engine's ("a fresh signal: work this account this week")."""
    def mutate(row: dict[str, Any]) -> None:
        lead = row["result"]["leads"][0]
        lead["company"]["evidence"][0]["independence_group"] = "linkedin.com"
        lead["routing"]["reason"] = "Strong fit and a fresh signal: work this account this week."
    lead = _view(mutate)["result"]["leads"][0]
    assert lead["company"]["evidence"][0]["independence_group"] == "linkedin.com"
    assert lead["routing"]["reason"] == "Strong fit and a fresh signal: work this account this week."


@pytest.mark.parametrize("lead_id", ["460123456789", "358123456789", "000011112222", "123456789012", "a1b2c3d4e5f6"])
def test_an_engine_id_of_twelve_digits_is_no_phone_number_in_an_id_field(lead_id):
    """K1 review (v1): ~0.4% of engine ids are twelve digits, which the phone rule reads as a number with a calling code;
    ``_contactless`` blanked the lead's id and the page that keyed on it."""
    shown = publicview._scrubbed({"id": lead_id, "lead_id": lead_id, "company": {"id": lead_id}, "ids": [lead_id],
                                  "segments": [{"segment_id": lead_id}]})
    assert shown["id"] == shown["lead_id"] == shown["company"]["id"] == shown["segments"][0]["segment_id"] == lead_id
    data = publicview._event_data({"lead_id": lead_id})
    assert data == {"lead_id": lead_id}


def test_the_id_exemption_is_for_id_fields_and_that_shape_only():
    shown = publicview._scrubbed({"id": "+46701234567", "lead_id": "070-123 45 67", "phone": "460123456789",
                                  "note": "460123456789", "label": "000011112222", "ids": ["460123456789"]})
    assert shown["id"] == "" and shown["lead_id"] == "" and shown["phone"] == "" and shown["note"] == ""
    assert shown["label"] == "" and shown["ids"] == [""]         # not id keys: the phone rule reads them, as before
