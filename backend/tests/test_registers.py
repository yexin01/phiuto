"""The open-register adapters against a fake HTTP layer.

The response shapes below are the ones the live endpoints returned on 2026-09-21 (field names,
nesting, the status codes that mean "dissolved") — with every value replaced by invented data on
the reserved ``.example`` TLD. No network, and no real company or person in git.
"""

from __future__ import annotations

import asyncio
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from phiuto import registers
from phiuto.apiclient import ApiClient, ApiUnavailable
from phiuto.registers import REGISTER_HOSTS, Brreg, Prh, RegisterQuery, Wikidata, _site, nace_class, registers_for

UA = "PhiutoTest/0 (fixture)"


def _brreg_entity(orgnr: str, name: str, form: str = "AS", site: str | None = "www.fjordverk.example",
                  employees: int = 120, **flags: bool) -> dict:
    return {
        "organisasjonsnummer": orgnr, "navn": name, "hjemmeside": site, "antallAnsatte": employees,
        "harRegistrertAntallAnsatte": True, "organisasjonsform": {"kode": form, "beskrivelse": "x"},
        "naeringskode1": {"kode": "25.620", "beskrivelse": "Bearbeiding av metaller"},
        "forretningsadresse": {"poststed": "BERGEN", "kommune": "BERGEN", "landkode": "NO"},
        # contact fields the register publishes and this engine must never keep
        "epostadresse": "ola.nordmann@fjordverk.example", "telefon": "+47 000 00 000",
        "konkurs": flags.get("konkurs", False), "underAvvikling": flags.get("underAvvikling", False),
        "underTvangsavviklingEllerTvangsopplosning": False,
    }


def _client(handler) -> tuple[ApiClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return ApiClient(REGISTER_HOSTS, user_agent=UA, min_interval_s=0.0, transport=httpx.MockTransport(record)), seen


def test_nace_class_accepts_every_spelling_and_refuses_what_is_not_a_class():
    assert [nace_class(c) for c in ("62.10", "6210", "62.100", "62100")] == ["6210"] * 4
    assert [nace_class(c) for c in ("62", "C", "", "software", "620")] == [""] * 5


@pytest.mark.parametrize("typed,address", [
    ("www.fjordverk.example", "https://www.fjordverk.example"), ("fjordverk.example/no/", "https://fjordverk.example/no"),
    ("http://fjordverk.example", "http://fjordverk.example"), ("HTTPS://FJORDVERK.EXAMPLE", "https://FJORDVERK.EXAMPLE"),
    # typed by hand into a register's form: a phone's capital letter, a colon left out, the scheme pasted twice
    ("Http://www.fjordverk.example", "http://www.fjordverk.example"), ("http//fjordverk.example", "http://fjordverk.example"),
    ("http:fjordverk.example", "http://fjordverk.example"), ("http:/fjordverk.example", "http://fjordverk.example"),
    ("https://http://fjordverk.example", "https://fjordverk.example"), ("https.example", "https://https.example"),
    ("", ""), ("https://", ""), ("http://ingen", ""), ("post@fjordverk.example", ""), ("a.example, b.example", ""),
])
def test_a_website_is_read_as_the_company_typed_it(typed, address):
    assert _site(typed) == address


def test_brreg_asks_for_limited_companies_in_the_size_band_and_never_keeps_contact_fields(store):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "_embedded": {"enheter": [
                _brreg_entity("900000001", "Fjordverk AS"),
                _brreg_entity("900000002", "Ola Nordmann", form="ENK"),                 # a person — refused
                _brreg_entity("900000003", "Konkursbo AS", konkurs=True),
                _brreg_entity("900000004", "Uten Nettside AS", site=None),
            ]}, "page": {"totalElements": 106, "number": 0}})

    api, seen = _client(handler)
    reg = Brreg(api, store)
    q = RegisterQuery(country="NO", industry_codes=("25.62", "6210"), size_min=50, size_max=250, limit=20)
    page = asyncio.run(reg.enumerate(q))

    params = parse_qs(urlparse(str(seen[0].url)).query)
    assert params["naeringskode"] == ["25.62,62.10"] and params["organisasjonsform"] == ["AS,ASA,NUF"]
    assert params["fraAntallAnsatte"] == ["50"] and params["tilAntallAnsatte"] == ["250"] and params["konkurs"] == ["false"]
    assert seen[0].headers["user-agent"] == UA

    assert page.total == 106
    assert [h.name for h in page.hits] == ["Fjordverk AS", "Uten Nettside AS"]
    first = page.hits[0]
    assert (first.website, first.employees, first.city, first.country) == ("https://www.fjordverk.example", 120, "Bergen", "NO")
    assert first.source_url.endswith("/900000001") and first.licence == "NLOD 2.0"
    assert page.hits[1].website == ""

    # the cache holds the reduced rows only — and a second call costs no request
    cached = store.get_payload(reg._key(q))["body"]
    assert "ola.nordmann" not in cached and "+47" not in cached
    assert asyncio.run(reg.enumerate(q)).hits[0].name == "Fjordverk AS" and len(seen) == 1


def test_brreg_count_is_how_a_wrong_industry_code_is_caught(store):
    def handler(request: httpx.Request) -> httpx.Response:
        code = parse_qs(urlparse(str(request.url)).query)["naeringskode"][0]
        return httpx.Response(200, json={"page": {"totalElements": 0 if code == "62.01" else 106}})

    api, _seen = _client(handler)
    reg = Brreg(api, store)
    assert asyncio.run(reg.count(RegisterQuery(country="NO", industry_codes=("62.01",)))) == 0     # NACE Rev. 2: gone
    assert asyncio.run(reg.count(RegisterQuery(country="NO", industry_codes=("62.10",)))) == 106   # Rev. 2.1
    assert asyncio.run(reg.count(RegisterQuery(country="NO", industry_codes=("software",)))) == 0  # never sent


def _prh_company(business_id: str, name: str, *, site: str | None, dissolved: bool = False, form: str = "16") -> dict:
    return {
        "businessId": {"value": business_id}, "endDate": "2025-12-30" if dissolved else None,
        "companyForms": [{"type": "26", "endDate": "2001-01-01"}, {"type": form, "endDate": None}],   # "16" = Oy
        "tradeRegisterStatus": "4" if dissolved else "1", "status": "2",
        "names": [{"name": "Old Name Oy", "type": "1", "endDate": "2020-01-01"}, {"name": name, "type": "1", "endDate": None}],
        "website": {"url": site} if site else None,
        "mainBusinessLine": {"type": "62100", "typeCodeSet": "TOIMI4", "descriptions": [
            {"languageCode": "1", "description": "Ohjelmistojen suunnittelu"}, {"languageCode": "3", "description": "Computer programming"}]},
        "addresses": [{"postOffices": [{"city": "HELSINGFORS", "languageCode": "2"}, {"city": "HELSINKI", "languageCode": "1"}]}],
    }


def test_prh_drops_dissolved_companies_uses_the_current_name_and_puts_websites_first(store):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"totalResults": 3567, "companies": [
            _prh_company("1000001-1", "Ei Sivua Oy", site=None),
            _prh_company("1000002-2", "Lopetettu Oy", site="www.lopetettu.example", dissolved=True),
            _prh_company("1000003-3", "Koodipaja Oy", site="www.koodipaja.example"),
            # a sole trader is a person: refused here even though the request already asked for Oy only
            _prh_company("1000004-4", "Matti Meikäläinen", site="www.matti.example", form="26"),
        ]})

    api, seen = _client(handler)
    page = asyncio.run(Prh(api, store).enumerate(RegisterQuery(country="FI", industry_codes=("62.10",), limit=10)))
    params = parse_qs(urlparse(str(seen[0].url)).query)
    assert params == {"mainBusinessLine": ["6210"], "companyForm": ["OY"], "page": ["1"]}
    assert [h.name for h in page.hits] == ["Koodipaja Oy", "Ei Sivua Oy"]
    assert page.hits[0].city == "Helsinki" and page.hits[0].sector == "Computer programming" and page.hits[0].employees is None
    assert page.total == 3567 and Prh.filters_size is False


def _prh_pages(rows_per_page: int = 100, pages: int = 3):
    """A PRH that answers its real page size — 100 rows — whatever ``limit`` the caller asked for.
    Half the rows carry a website and half do not, which is what makes a truncation visible: the
    adapter sorts websites first, so anything it drops is drawn from the website-less half."""
    def handler(request: httpx.Request) -> httpx.Response:
        params = parse_qs(urlparse(str(request.url)).query)
        page, code = int(params["page"][0]), params["mainBusinessLine"][0]
        start = (page - 1) * rows_per_page
        if page > pages:
            return httpx.Response(200, json={"totalResults": rows_per_page * pages, "companies": []})
        return httpx.Response(200, json={"totalResults": rows_per_page * pages, "companies": [
            _prh_company(f"{code}-{i:04d}", f"Firma {code} {i} Oy",
                         site=None if i % 2 else f"www.f{code}{i}.example")
            for i in range(start, start + rows_per_page)]})

    return handler


def test_prh_serves_every_row_of_the_page_it_asked_for(store):
    """The page the adapter consumes must be the page it fetched. It used to keep the first
    ``q.limit`` rows of a 100-row API page and drop the rest — rows that were fetched, paid for and
    then never asked for again, because the next call moves on to the next API page. And since the
    sort puts websites first, the discarded half was systematically the website-less rows, which
    are exactly the ones ``Discovery._resolve_website`` exists to recover."""
    api, _seen = _client(_prh_pages())
    reg = Prh(api, store)
    seen: list[str] = []
    for page_no in range(3):
        q = RegisterQuery(country="FI", industry_codes=("62.10",), page=page_no, limit=50)
        seen += [h.orgnr for h in asyncio.run(reg.enumerate(q)).hits]

    assert len(seen) == len(set(seen)) == 300                       # nothing fetched is thrown away
    assert set(seen) == {f"6210-{i:04d}" for i in range(300)}       # …and no row is stepped over
    assert sum(1 for o in seen if int(o.split("-")[1]) % 2 == 0) == 150   # the website-less half survives


def test_prh_keeps_both_confirmed_industry_classes_on_one_page(store):
    """Two confirmed classes are two requests. Truncating their concatenation to ``q.limit`` after
    sorting websites first made the whole second class disappear."""
    api, _seen = _client(_prh_pages())
    page = asyncio.run(Prh(api, store).enumerate(
        RegisterQuery(country="FI", industry_codes=("62.10", "25.62"), page=0, limit=50)))
    classes = {h.orgnr.split("-")[0] for h in page.hits}
    assert classes == {"6210", "2562"} and len(page.hits) == 200


def test_wikidata_is_a_fallback_that_quotes_no_total_and_filters_size_itself(store):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.wikidata.org":
            return httpx.Response(200, json={"search": [{"id": "Q880371", "label": "software industry"}]})
        query = request.url.params["query"]
        if 'wdt:P297 "DE"' in query:
            return httpx.Response(200, json={"results": {"bindings": [{"x": {"value": "http://www.wikidata.org/entity/Q183"}}]}})
        # measured live: the label SERVICE and ORDER BY each turn this query into a timeout
        assert "wd:Q880371" in query and "wdt:P17 wd:Q183" in query and "SERVICE" not in query and "ORDER BY" not in query

        def row(qid: str, name: str, emp: int | None = None, end: str = "") -> dict:
            out = {"c": {"value": f"http://www.wikidata.org/entity/{qid}"}, "name": {"value": name},
                   "site": {"value": f"https://{name.lower()}.example/"}}
            if emp:
                out["emp"] = {"value": str(emp)}
            if end:
                out["end"] = {"value": end}
            return out

        return httpx.Response(200, json={"results": {"bindings": [
            row("Q1", "Mittelwerk", 150), row("Q2", "Konzern", 90000), row("Q3", "Aufgeloest", 200, end="2019-01-01T00:00:00Z"),
            row("Q4", "Unbekannt")]}})

    api, _seen = _client(handler)
    reg = Wikidata(api, store)
    q = RegisterQuery(country="DE", industry_terms=("software industry",), size_min=50, size_max=500)
    page = asyncio.run(reg.enumerate(q))
    assert [h.name for h in page.hits] == ["Mittelwerk", "Unbekannt"]      # too big, and dissolved, are dropped
    assert page.total is None and asyncio.run(reg.count(q)) is None
    assert page.hits[0].source_url == "https://www.wikidata.org/wiki/Q1"


def _wikidata(store, rows: list[dict], *, countries: list[list[dict]] | None = None) -> Wikidata:
    """The query service: ``countries`` is what it answers to each country lookup in turn, ``rows`` to the company query."""
    countries = countries or [[{"x": {"value": "http://www.wikidata.org/entity/Q183"}}]]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.wikidata.org":
            return httpx.Response(200, json={"search": [{"id": "Q880371", "label": "software industry"}]})
        if "wdt:P297" in request.url.params["query"]:
            return httpx.Response(200, json={"results": {"bindings": countries.pop(0)}})
        return httpx.Response(200, json={"results": {"bindings": rows}})

    api, _seen = _client(handler)
    return Wikidata(api, store)


def test_wikidata_reads_a_company_from_all_its_rows_and_decides_nothing(store, monkeypatch):
    """A head-count is stated once for each year a company reported one, and nothing says which of them is today's."""
    monkeypatch.setattr(registers, "_WD_COUNTRY", {})

    def row(n: int, emp: str) -> dict:
        return {"c": {"value": f"http://www.wikidata.org/entity/Q{n}"}, "name": {"value": f"Firma{n}"},
                "site": {"value": f"https://firma{n}.example/"}, "emp": {"value": emp}}

    reg = _wikidata(store, [row(1, "30"), row(1, "900"), row(2, "30"), row(2, "30.0"), row(3, "1e400"), row(4, "900")])
    page = asyncio.run(reg.enumerate(RegisterQuery(country="DE", industry_terms=("software industry",),
                                                   size_min=10, size_max=50)))
    assert [(h.name, h.employees) for h in page.hits] == [("Firma1", None), ("Firma2", 30), ("Firma3", None)]
    assert reg.official is False, "a lead list: no verdict, no registration number"


def test_wikidata_does_not_remember_a_country_it_could_not_name(store, monkeypatch):
    monkeypatch.setattr(registers, "_WD_COUNTRY", {})
    reg = _wikidata(store, [], countries=[[], [{"x": {"value": "http://www.wikidata.org/entity/Q183"}}]])

    async def twice() -> list[str]:
        return [await reg._country_id("DE"), await reg._country_id("DE"), await reg._country_id("DE")]
    assert asyncio.run(twice()) == ["", "Q183", "Q183"]


def test_national_registers_come_before_the_global_fallback(store):
    api, _seen = _client(lambda r: httpx.Response(500))
    regs = [Wikidata(api, store), Prh(api, store), Brreg(api, store)]
    assert [r.code for r in registers_for("NO", regs)] == ["brreg", "wikidata"]
    assert [r.code for r in registers_for("SE", regs)] == ["wikidata"]       # no credential-free Swedish register


def test_the_api_client_reaches_configured_hosts_only_and_never_follows_a_redirect():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})

    api, seen = _client(handler)
    with pytest.raises(ApiUnavailable, match="allow-list"):
        asyncio.run(api.get_json("http://169.254.169.254/latest/meta-data"))
    assert seen == []                                          # refused before any request was made
    with pytest.raises(ApiUnavailable, match="HTTP 302"):
        asyncio.run(api.get_json("https://data.brreg.no/enhetsregisteret/api/enheter"))
    assert len(seen) == 1                                      # the redirect was reported, not followed


def test_a_register_that_answers_garbage_is_unavailable_not_a_crash(store):
    api, _seen = _client(lambda r: httpx.Response(200, text="<html>maintenance</html>"))
    with pytest.raises(ApiUnavailable, match="not JSON"):
        asyncio.run(Brreg(api, store).count(RegisterQuery(country="NO", industry_codes=("62.10",))))


@pytest.mark.parametrize("adapter, query, body", [
    (Brreg, RegisterQuery(country="NO", industry_codes=("62.10",)), []),                                  # top level is a list
    (Brreg, RegisterQuery(country="NO", industry_codes=("62.10",)), {"_embedded": {"enheter": "renamed"}, "page": {}}),
    (Brreg, RegisterQuery(country="NO", industry_codes=("62.10",)), {"_embedded": {"enheter": [{"navn": "X", "forretningsadresse": "Oslo"}]}}),
    (Prh, RegisterQuery(country="FI", industry_codes=("62.10",)), {"totalResults": "many", "companies": []}),
    (Prh, RegisterQuery(country="FI", industry_codes=("62.10",)),
     {"companies": [{"tradeRegisterStatus": "1", "companyForms": [{"type": "16"}], "names": "Koodipaja Oy"}]}),
    (Wikidata, RegisterQuery(country="DE", industry_terms=("software industry",)), {"search": [{"id": "Q1"}], "results": {"bindings": [["not", "a", "row"]]}}),
])
def test_valid_json_in_a_shape_nobody_expected_is_unavailable_never_an_attribute_error(store, adapter, query, body):
    """The failure ADR-0010 names as its main operational risk: an open-data API that changes its
    JSON without notice. It must read as 'this tier yielded nothing' — an AttributeError from
    inside an adapter would sail past every `except ApiUnavailable` and fail the whole run."""
    api, _seen = _client(lambda r: httpx.Response(200, json=body))
    with pytest.raises(ApiUnavailable, match="expected shape"):
        asyncio.run(adapter(api, store).enumerate(query))


def test_a_count_over_a_reshaped_response_is_unavailable_too(store):
    api, _seen = _client(lambda r: httpx.Response(200, json=[]))
    with pytest.raises(ApiUnavailable, match="expected shape"):
        asyncio.run(Brreg(api, store).count(RegisterQuery(country="NO", industry_codes=("62.10",))))


@pytest.mark.parametrize("lo, hi, sent_lo, sent_hi", [
    (2, 20, "1", "20"), (4, None, "1", None), (5, 3, "5", "4"), (None, 1, None, "4"), (50, 250, "50", "250"), (1, 4, "1", "4")])
def test_brreg_is_never_asked_for_a_band_that_narrows_to_one_to_four_people(store, lo, hi, sent_lo, sent_hi):
    # live 2026-10-06: fraAntallAnsatte=2 answers HTTP 400 "kan du ikke gjøre søk mellom en og fire ansatte" — the
    # bound is widened to one Brreg accepts (from: 0, 1 or over 4; to: 0, 4 or over 4)
    api, seen = _client(lambda r: httpx.Response(200, json={"_embedded": {"enheter": []}, "page": {"totalElements": 0}}))
    asyncio.run(Brreg(api, store).count(RegisterQuery(country="NO", industry_codes=("62.10",), size_min=lo, size_max=hi)))
    params = parse_qs(urlparse(str(seen[0].url)).query)
    assert params.get("fraAntallAnsatte", [None])[0] == sent_lo and params.get("tilAntallAnsatte", [None])[0] == sent_hi


def test_brreg_rows_outside_the_exact_band_are_dropped_after_the_bound_was_widened(store):
    rows = [_brreg_entity("900000001", "Tre AS", employees=3), _brreg_entity("900000002", "Sju AS", employees=7),
            _brreg_entity("900000003", "Tjueto AS", employees=22), _brreg_entity("900000004", "Ukjent AS", employees=0)]
    rows[3]["harRegistrertAntallAnsatte"] = False                       # no registered head-count: unknown, kept
    api, _seen = _client(lambda r: httpx.Response(200, json={"_embedded": {"enheter": rows}, "page": {"totalElements": 4}}))
    q = RegisterQuery(country="NO", industry_codes=("62.10",), size_min=5, size_max=20, limit=20)
    assert [h.name for h in asyncio.run(Brreg(api, store).enumerate(q)).hits] == ["Sju AS", "Ukjent AS"]


def test_brreg_stops_at_its_paging_ceiling_instead_of_reading_the_400_as_an_outage(store):
    # Brreg refuses page x size over 10,000 rows (HTTP 400); 62.10 alone lists 10,628 companies
    api, seen = _client(lambda r: httpx.Response(400, json={"feilmelding": "page * size cannot exceed 10000"}))
    reg = Brreg(api, store)
    last_ok = RegisterQuery(country="NO", industry_codes=("62.10",), page=99, limit=100)       # rows 9,900-9,999
    past = RegisterQuery(country="NO", industry_codes=("62.10",), page=100, limit=100)         # rows 10,000-10,099
    assert asyncio.run(reg.enumerate(past)).hits == [] and not seen                            # no request, an empty page
    with pytest.raises(ApiUnavailable):
        asyncio.run(reg.enumerate(last_ok))                                                    # still asked: it is in range
    assert len(seen) == 1


def test_brreg_a_page_the_band_empties_is_not_the_end_of_the_register(store):
    # sorted by head-count descending, the widened bound (to=4 for a max of 3) puts the four-person firms FIRST: their
    # page is wholly outside the exact band yet later pages still match — an empty page must not read as "exhausted"
    rows = [_brreg_entity(f"90000000{i}", f"Fire{i} AS", employees=4) for i in range(3)]
    api, _ = _client(lambda r: httpx.Response(200, json={"_embedded": {"enheter": rows}, "page": {"totalElements": 9}}))
    page = asyncio.run(Brreg(api, store).enumerate(RegisterQuery(country="NO", industry_codes=("62.10",), size_max=3, limit=20)))
    assert page.hits == [] and page.more is True and page.total == 9


def test_brreg_a_page_with_no_rows_at_all_is_the_end_and_a_page_of_sole_traders_is_not(store):
    api, _ = _client(lambda r: httpx.Response(200, json={"_embedded": {"enheter": []}, "page": {"totalElements": 0}}))
    q = RegisterQuery(country="NO", industry_codes=("62.10",), limit=20)
    assert asyncio.run(Brreg(api, store).enumerate(q)).more is False
    persons = [_brreg_entity("900000001", "Ola Nordmann", form="ENK")]
    api, _ = _client(lambda r: httpx.Response(200, json={"_embedded": {"enheter": persons}, "page": {"totalElements": 5}}))
    assert asyncio.run(Brreg(api, store).enumerate(RegisterQuery(country="NO", industry_codes=("62.10",), limit=20, page=1))).more is True


def test_prh_a_page_of_dissolved_companies_is_not_the_end_while_the_class_has_pages_left(store):
    # 300 companies in the class, 100 a page: the first and the last page here are dissolved companies only
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        return httpx.Response(200, json={"totalResults": 300, "companies": [
            _prh_company(f"10{page}{i:04d}-1", f"Lopetettu {page} {i} Oy", site=None, dissolved=True) for i in range(100)]})

    api, seen = _client(handler)
    reg = Prh(api, store)
    first = asyncio.run(reg.enumerate(RegisterQuery(country="FI", industry_codes=("25.62",), page=0)))
    assert first.hits == [] and first.more is True and first.total == 300
    assert asyncio.run(reg.enumerate(RegisterQuery(country="FI", industry_codes=("25.62",), page=0))).more is True
    assert len(seen) == 2                           # not cached: the cache holds rows, and this page has none
    last = asyncio.run(reg.enumerate(RegisterQuery(country="FI", industry_codes=("25.62",), page=2)))
    assert last.hits == [] and last.more is False   # nothing after it: the end of the class still ends the register


def test_wikidata_a_full_page_of_dissolved_companies_is_not_the_end_and_a_short_one_is(store):
    import re

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.wikidata.org":
            return httpx.Response(200, json={"search": [{"id": "Q880371", "label": "software industry"}]})
        query = request.url.params["query"]
        if 'wdt:P297 "DE"' in query:
            return httpx.Response(200, json={"results": {"bindings": [{"x": {"value": "http://www.wikidata.org/entity/Q183"}}]}})
        limit, offset = (int(re.search(rf"{word} (\d+)", query).group(1)) for word in ("LIMIT", "OFFSET"))
        return httpx.Response(200, json={"results": {"bindings": [
            {"c": {"value": f"http://www.wikidata.org/entity/Q{offset + i + 1}"}, "name": {"value": f"Aufgeloest {i}"},
             "site": {"value": f"https://aufgeloest{i}.example/"}, "end": {"value": "2019-01-01T00:00:00Z"}}
            for i in range(limit if offset == 0 else 3)]}})

    api, _seen = _client(handler)
    reg = Wikidata(api, store)
    full = asyncio.run(reg.enumerate(RegisterQuery(country="DE", industry_terms=("software industry",), limit=10)))
    assert full.hits == [] and full.more is True
    short = asyncio.run(reg.enumerate(RegisterQuery(country="DE", industry_terms=("software industry",), limit=10, page=1)))
    assert short.hits == [] and short.more is False
