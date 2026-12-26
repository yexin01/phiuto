"""The treg adapter (docs/adr/0013): the request it sends, what it makes of the providers' rows, what it books.

treg's contract was read from its published catalog (``GET /catalog/endpoints/treg.people.search``) on 2026-10-04. No
live call has been made — there is no token in this repository — so the rows below are SYNTHETIC, in the spellings the
providers behind treg are known to use. They prove the mapping's rules (a name and a title or nothing; an address only
where the row says it was verified; another company's row dropped), not any one provider's real answers.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from phiuto.apiclient import ApiClient, ApiUnavailable
from phiuto import config
from phiuto.config import Settings
from phiuto.peoplesearch import RunPeople
from phiuto.sources import make_sources
from phiuto.store import Store
from phiuto.treg import SEARCH_URL, TREG_HOST, Treg, hits_from_rows

DOMAIN = "hallsta-verkstad.example"
TOKEN = "treg_live_SECRET_do_not_leak"  # a fake, to prove it never leaks  guard:allow-secret


def _treg(handler, **kw) -> Treg:
    api = ApiClient({TREG_HOST}, user_agent="phiuto-test", min_interval_s=0.0, transport=httpx.MockTransport(handler))
    return Treg(api, TOKEN, **kw)


def _answer(people, *, charged_micro=None, headers=None) -> httpx.Response:
    body = {"output": {"people": people, "count": len(people)}, "raw": {},
            "_treg": {"served_by": "quickenrich.people.search", "tried": 1, "charged_micro": charged_micro}}
    return httpx.Response(200, json=body, headers=headers or {})


# ── the rows ─────────────────────────────────────────────────────────────────

def test_rows_are_read_under_the_spellings_providers_use():
    rows = [
        {"full_name": "Anna Testsson", "title": "Hållbarhetschef", "linkedin_url": "https://www.linkedin.com/in/anna/"},
        {"firstName": "Bo", "lastName": "Exempelsson", "headline": "VD", "profileUrl": "https://www.linkedin.com/in/bo/"},
        {"name": "Cia Fiktiv", "job_title": "CFO"},
    ]
    hits = hits_from_rows(rows, DOMAIN, 10)
    assert [(h.name, h.title) for h in hits] == [("Anna Testsson", "Hållbarhetschef"), ("Bo Exempelsson", "VD"),
                                                  ("Cia Fiktiv", "CFO")]
    assert hits[0].profile_url.endswith("/in/anna/") and hits[2].profile_url == ""


def test_a_row_without_a_name_and_a_title_is_dropped_and_one_bad_row_costs_nothing_else():
    rows = ["not a row", None, {"name": "Only Name"}, {"title": "Only Title"}, {"name": "Dee Komplett", "title": "COO"}]
    assert [h.name for h in hits_from_rows(rows, DOMAIN, 10)] == ["Dee Komplett"]
    assert hits_from_rows({"people": "wrong shape"}, DOMAIN, 10) == [] and hits_from_rows(None, DOMAIN, 10) == []


def test_an_address_is_kept_only_where_the_row_itself_says_it_was_verified():
    base = {"name": "Eva Mejl", "title": "CTO", "email": f"eva.mejl@{DOMAIN}"}
    kept = [hits_from_rows([{**base, **extra}], DOMAIN, 1)[0] for extra in
            ({"email_verified": True}, {"email_status": "valid"}, {"emailStatus": "Deliverable"}, {"verified": True},
             {"is_verified": True, "email_status": ""})]
    assert all(h.email == base["email"] and h.email_verified for h in kept)
    for extra in ({}, {"email_verified": False}, {"email_status": "catch-all"}, {"verified": "yes"},
                  # a record that is verified around an address that is not
                  {"verified": True, "email_status": "invalid"}, {"email_verified": False, "verified": True},
                  {"email_status": "catch_all", "is_verified": True}, {"email_verified": True, "email_status": "invalid"}):
        dropped = hits_from_rows([{**base, **extra}], DOMAIN, 1)[0]
        assert dropped.email == "" and dropped.email_verified is False       # an unconfirmed address is not a lead's address


def test_a_row_that_states_another_company_is_dropped_and_a_linkedin_company_page_is_not_another_company():
    rows = [{"name": "Fil Annan", "title": "VD", "company_domain": "other-company.example"},
            {"name": "Gun Samma", "title": "VD", "company_domain": DOMAIN},
            {"name": "Hal Länk", "title": "VD", "company_website": "https://www.linkedin.com/company/hallsta-verkstad/"},
            {"name": "Ida Utan", "title": "VD"}]
    assert [h.name for h in hits_from_rows(rows, DOMAIN, 10)] == ["Gun Samma", "Hal Länk", "Ida Utan"]


def test_the_limit_is_honoured():
    rows = [{"name": f"Person Nummer{i}", "title": "VD"} for i in range(9)]
    assert len(hits_from_rows(rows, DOMAIN, 3)) == 3


# ── the request ──────────────────────────────────────────────────────────────

def test_the_request_is_one_routed_search_with_a_cost_ceiling_and_the_token_in_a_header_only():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return _answer([{"name": "Anna Testsson", "title": "VD"}])

    treg = _treg(handler, max_cost_usd=0.05)
    found = asyncio.run(treg.find("Hallsta Verkstad AB", DOMAIN, ["Hållbarhetschef", "Head of Sustainability"], country="se", limit=5))
    request = seen[0]
    assert (request.method, str(request.url)) == ("POST", SEARCH_URL)
    assert request.headers["x-treg-token"] == TOKEN and request.headers["x-treg-route-max-cost"] == "0.0500"
    assert request.headers["x-treg-route-exclude"] == "wiza,lusha"      # the providers that answer about ANY company
    assert json.loads(request.content) == {"company_domain": DOMAIN, "limit": 5, "title": "Hållbarhetschef", "country": "SE"}
    assert TOKEN not in str(request.url) and TOKEN not in request.content.decode()
    assert [h.name for h in found.hits] == ["Anna Testsson"]


def test_with_no_title_and_no_country_none_is_sent():
    seen: list[dict] = []
    treg = _treg(lambda r: (seen.append(json.loads(r.content)), _answer([]))[1])
    asyncio.run(treg.find("Co", DOMAIN, [], country="", limit=5))
    assert seen[0] == {"company_domain": DOMAIN, "limit": 5}


# ── what it books ────────────────────────────────────────────────────────────

def test_the_charge_is_what_treg_states_the_header_first_and_never_an_estimate():
    header = asyncio.run(_treg(lambda r: _answer([], charged_micro=1, headers={"X-Treg-Cost-Micro": "8900"}))
                         .find("Co", DOMAIN, [], limit=5))
    assert header.charged_eur == pytest.approx(8900 / 1_000_000 * 0.92)
    body = asyncio.run(_treg(lambda r: _answer([], charged_micro=26000)).find("Co", DOMAIN, [], limit=5))
    assert body.charged_eur == pytest.approx(26000 / 1_000_000 * 0.92)
    unstated = asyncio.run(_treg(lambda r: _answer([])).find("Co", DOMAIN, [], limit=5))
    assert unstated.charged_eur is None
    free = asyncio.run(_treg(lambda r: _answer([], charged_micro=0)).find("Co", DOMAIN, [], limit=5))
    assert free.charged_eur == 0.0                    # a miss is free, and booked as free — not as the estimate


@pytest.mark.parametrize("nonsense", ["nan", "inf", "-inf", "-5000", "99999999999"])
def test_a_charge_that_is_not_a_price_books_the_operators_estimate_instead(nonsense):
    """int-04: NaN booked as zero and infinity broke the meter; a negative refunded the run. Believed only as a price."""
    found = asyncio.run(_treg(lambda r: _answer([], headers={"X-Treg-Cost-Micro": nonsense})).find("Co", DOMAIN, [], limit=5))
    assert found.charged_eur is None
    run = RunPeople(_treg(lambda r: _answer([{"name": "Anna Testsson", "title": "VD"}],
                                            headers={"X-Treg-Cost-Micro": nonsense})), eur_per_hit=0.0083)
    assert asyncio.run(run.find("Co", DOMAIN, [])).billed_eur == pytest.approx(0.0083)


def test_the_run_books_treg_s_own_figure_over_the_operator_s_price():
    run = RunPeople(_treg(lambda r: _answer([{"name": "Anna Testsson", "title": "VD"}], charged_micro=26000)),
                    eur_per_hit=9.99)
    answer = asyncio.run(run.find("Co", DOMAIN, []))
    assert answer.billed_eur == pytest.approx(26000 / 1_000_000 * 0.92) and answer.billed_eur < 1
    unstated = RunPeople(_treg(lambda r: _answer([{"name": "Anna Testsson", "title": "VD"}])), eur_per_hit=0.0083)
    assert asyncio.run(unstated.find("Co", DOMAIN, [])).billed_eur == pytest.approx(0.0083)


@pytest.mark.parametrize("header, stated, booked", [
    ("26,000", None, 0.0083), ("$0.08", None, 0.0083), ("26000 micro-USD", None, 0.0083),
    ("26,000", 26000, 26000 / 1_000_000 * 0.92),             # the header is no number; the body's own figure is
    (None, {"usd": 26000}, 0.0083), (None, [26000], 0.0083),
    (None, 10**400, 0.0083),                                 # a JSON integer no float can hold (OverflowError)
], ids=["comma", "currency", "unit", "body-stands-in", "object", "list", "past-a-float"])
def test_a_charge_that_does_not_read_as_a_number_never_costs_the_people_treg_billed_for(header, stated, booked):
    """treg answered 200, so it served and billed — but a figure that did not parse made the whole lookup unavailable:
    the run booked nothing and dropped the people it had paid for. int-04: a figure that is no price books the estimate."""
    run = RunPeople(_treg(lambda r: _answer([{"name": "Anna Testsson", "title": "VD"}], charged_micro=stated,
                                            headers={"X-Treg-Cost-Micro": header} if header else None)), eur_per_hit=0.0083)
    answer = asyncio.run(run.find("Co", DOMAIN, []))
    assert answer.answered and [h.name for h in answer.hits] == ["Anna Testsson"] and run.failures == 0
    assert answer.billed_eur == pytest.approx(booked)


_BODY_FIGURE = 26000 / 1_000_000 * 0.92


@pytest.mark.parametrize("header, stated, booked", [
    ("8900", 26000, 8900 / 1_000_000 * 0.92),               # a price in the header: the header's
    ("0", 26000, 0.0),                                       # a free miss is a price too
    ("nan", 26000, _BODY_FIGURE), ("inf", 26000, _BODY_FIGURE), ("-inf", 26000, _BODY_FIGURE),
    ("-5000", 26000, _BODY_FIGURE), ("garbage", 26000, _BODY_FIGURE), (None, 26000, _BODY_FIGURE),
    ("nan", None, None), ("nan", "nan", None), ("garbage", -1, None), (None, "inf", None), ("-1", "-inf", None),
    ("99999999999", 26000, None),                           # a number, so the header's — and no price: the estimate
], ids=["header", "header-zero", "nan-header", "inf-header", "minus-inf-header", "negative-header", "garbage-header",
        "no-header", "nan-alone", "nan-both", "negative-body", "inf-body", "negative-both", "absurd-header"])
def test_the_header_s_figure_counts_only_as_a_finite_non_negative_number_then_the_body_s_then_none(header, stated, booked):
    """One rule (review r2b): a header of "nan" stood in the way of the body's figure while "garbage" let it through."""
    found = asyncio.run(_treg(lambda r: _answer([], charged_micro=stated,
                                                headers={"X-Treg-Cost-Micro": header} if header else None))
                        .find("Co", DOMAIN, [], limit=5))
    assert found.charged_eur == (pytest.approx(booked) if booked is not None else None)


# ── failure ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status", [402, 422, 500, 503, 202])
def test_a_refusal_or_an_outage_is_unavailable_and_says_neither_the_token_nor_the_body(status):
    treg = _treg(lambda r: httpx.Response(status, json={"detail": f"balance low for {TOKEN} Anna Testsson"}))
    with pytest.raises(ApiUnavailable) as caught:
        asyncio.run(treg.find("Co", DOMAIN, ["VD"], limit=5))
    assert str(status) in str(caught.value) and TOKEN not in str(caught.value) and "Anna" not in str(caught.value)


def test_an_answer_in_the_wrong_shape_is_unavailable_or_nobody_never_a_crash():
    for body in ([], "text", 7):                      # not an object at all: unavailable
        treg = _treg(lambda r, b=body: httpx.Response(200, json=b))
        with pytest.raises(ApiUnavailable):
            asyncio.run(treg.find("Co", DOMAIN, [], limit=5))
    for body in ({"output": []}, {"output": {"people": 7}}, {"output": {"people": None}}, {}):    # an object, no people
        treg = _treg(lambda r, b=body: httpx.Response(200, json=b))
        assert asyncio.run(treg.find("Co", DOMAIN, [], limit=5)).hits == []


# ── the wrong company: providers that were not asked about one ───────────────

ROWS = [{"name": "Ida Utan", "title": "VD"}, {"name": "Gun Samma", "title": "VD", "company_domain": DOMAIN}]


@pytest.mark.parametrize("served_by", ["wiza.people.search", "lusha.people.search", "exa.people.search"])
def test_a_row_a_provider_without_a_company_filter_served_must_state_the_company_itself(served_by):
    found = asyncio.run(_treg(lambda r: _answer(ROWS, headers={"X-Treg-Served-By": served_by})).find("Co", DOMAIN, ["VD"]))
    assert [h.name for h in found.hits] == ["Gun Samma"]       # a title-only provider's row about "no company" is no one of ours


def test_a_company_scoped_provider_s_row_without_a_stated_company_is_kept():
    found = asyncio.run(_treg(lambda r: _answer(ROWS, headers={"X-Treg-Served-By": "quickenrich.people.search"}))
                        .find("Co", DOMAIN, ["VD"]))
    assert [h.name for h in found.hits] == ["Ida Utan", "Gun Samma"]


def test_who_served_is_read_from_the_body_when_the_header_is_absent():
    def handler(request):
        body = {"output": {"people": ROWS}, "_treg": {"served_by": "wiza.people.search", "charged_micro": 0}}
        return httpx.Response(200, json=body)
    assert [h.name for h in asyncio.run(_treg(handler).find("Co", DOMAIN, ["VD"])).hits] == ["Gun Samma"]


def test_failures_open_the_runs_circuit_and_the_message_kept_is_the_type_only():
    run = RunPeople(_treg(lambda r: httpx.Response(500)), eur_per_hit=0.0083)
    for n in range(3):
        assert asyncio.run(run.find(f"C{n}", f"c{n}.example", [])).answered is False
    assert run.available is False and run.last_error == "ApiUnavailable" and TOKEN not in run.last_error


def _lost(error):
    def handler(request):
        raise error("no answer", request=request)
    return handler


def _charged(**kw):
    return httpx.Response(200, headers={"X-Treg-Cost-Micro": "90000"}, **kw)


@pytest.mark.parametrize(("handler", "billed"), [
    (lambda r: _charged(json=[]), 90000 / 1_000_000 * 0.92),                     # not an object
    (lambda r: _charged(json={"output": ["x"]}), 90000 / 1_000_000 * 0.92),      # the wrong shape inside
    (lambda r: _charged(content=b"<html>"), 90000 / 1_000_000 * 0.92),           # not JSON
    (lambda r: httpx.Response(200, content=b"<html>"), None),                    # served, and no figure anywhere
    (_lost(httpx.ReadTimeout), None),                                            # sent, never answered
    (_lost(httpx.ReadError), None),
    (_lost(httpx.ConnectError), 0.0),                                            # never sent
    (lambda r: httpx.Response(500), None),                                       # a 5xx refuses nothing
    (lambda r: httpx.Response(502, text="bad gateway"), None),
    (lambda r: httpx.Response(504, headers={"X-Treg-Cost-Micro": "90000"}), 90000 / 1_000_000 * 0.92),
    (lambda r: httpx.Response(429), 0.0),                                        # refused: nothing was bought
    (lambda r: httpx.Response(402, headers={"X-Treg-Cost-Micro": "90000"}), 90000 / 1_000_000 * 0.92),
], ids=["list", "shape", "not-json", "no-figure", "read-timeout", "read-error", "never-sent", "500", "502",
        "504-stated", "429", "402-stated"])
def test_a_lookup_that_failed_after_treg_may_have_billed_it_is_still_booked(handler, billed):
    """What treg states is booked, on an error answer too. None: it may have charged and said nothing, so the caller
    books what it held for the lookup (``people.find_via_broker``)."""
    run = RunPeople(_treg(handler), eur_per_hit=0.0083)
    answer = asyncio.run(run.find("Co", DOMAIN, ["VD"]))
    assert answer.answered is False and answer.hits == []
    assert answer.billed_eur is None if billed is None else answer.billed_eur == pytest.approx(billed, abs=1e-5)


def test_a_token_is_required():
    with pytest.raises(ValueError):
        Treg(ApiClient({TREG_HOST}, user_agent="x"), "")


# ── configuration: off unless every condition holds ──────────────────────────

def _sources(tmp_path: Path, **kw):
    s = Settings(data_dir=tmp_path, registers=False, **kw)
    return make_sources(s, Store(tmp_path / "t.db"))


@pytest.mark.parametrize("kw", [
    {},                                                                            # nothing configured
    {"people_provider": "treg"},                                                   # named, no token
    {"treg_token": TOKEN},                                                         # a token, no provider named
    {"people_provider": "acme", "treg_token": TOKEN},                              # not a provider this build has
    {"people_provider": "treg", "treg_token": TOKEN, "people": False},             # a run that collects no names
    {"people_provider": "treg", "treg_token": TOKEN, "visitor": True},             # a public scout
    {"people_provider": "treg", "treg_token": TOKEN, "offline": True},             # the offline fixtures
])
def test_no_provider_is_wired_unless_named_held_and_the_run_collects_names(tmp_path, kw):
    assert _sources(tmp_path, **kw).people is None


def test_named_and_held_wires_one_with_the_operator_s_cap_and_price(tmp_path):
    sources = _sources(tmp_path, people_provider="treg", treg_token=TOKEN, people_lookup_cap=7, people_eur_per_hit=0.01)
    assert sources.people is not None and sources.people.cap == 7 and sources.people.eur_per_hit == 0.01
    assert sources.people.backend.name == "treg" and sources.people.backend.host == TREG_HOST
    asyncio.run(sources.aclose())


def test_the_environment_names_the_provider_the_token_and_the_ceilings(tmp_path, monkeypatch):
    def settings(**env):
        monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path), **env})
        return config.get_settings()

    s = settings(PHIUTO_PEOPLE_PROVIDER=" Treg ", TREG_TOKEN=TOKEN, PHIUTO_TREG_MAX_COST_USD="0.2",
                 PHIUTO_PEOPLE_LOOKUP_CAP="9")
    assert (s.people_provider, s.treg_token, s.treg_max_cost_usd, s.people_lookup_cap) == ("treg", TOKEN, 0.2, 9)
    assert TOKEN not in repr(s)                                                    # the token never reaches a log line
    assert settings().people_provider == ""


@pytest.mark.parametrize("note", ["routed by x", ["served_by"], 7], ids=["string", "list", "number"])
def test_a_routing_note_that_is_no_object_does_not_cost_the_people_treg_served(note):
    """``_treg`` is treg's side note on the route. One that is not an object used to raise inside the parsing boundary and
    make the lookup unavailable: the people treg had served and billed were dropped (review 2026-10-07)."""
    body = {"output": {"people": [{"name": "Anna Testsson", "title": "VD"}]}, "_treg": note}
    found = asyncio.run(_treg(lambda r: httpx.Response(200, json=body)).find("Co", DOMAIN, ["VD"]))
    assert [h.name for h in found.hits] == ["Anna Testsson"] and found.charged_eur is None
