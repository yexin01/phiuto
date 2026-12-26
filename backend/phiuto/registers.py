"""``register.enumerate`` — the systematic seed of the universe (``identity/14`` §3.2, AR1).

A web search returns the companies that are good at being found. A register returns the
companies that **exist**: every active limited company in an industry class and a size band,
the same list on every run, with a total — which is what turns "here are some leads" into
"your criteria match 106 companies; here is how each was handled". It is also free, needs no
account, and is published for exactly this kind of reuse.

Only registers that can be reached with **no credential at all** are wired, because the
product's contract is that a client brings one API key and nothing else:

============  ==========================  =================  ==========  ===============
adapter       source                      filters            website     licence
============  ==========================  =================  ==========  ===============
``brreg``     Norway, Brønnøysund         industry, size     on file     NLOD 2.0
``prh``       Finland, PRH / YTJ          industry           on file     CC BY 4.0
``wikidata``  everywhere (fallback)       industry, country  on file     CC0
============  ==========================  =================  ==========  ===============

Shapes and parameters were verified against the live endpoints on 2026-09-21, which mattered:
both Nordic registers moved to the 2025 industry classification (NACE Rev. 2.1), so the class
everyone remembers for software, ``62.01``, now returns **nothing** in Norway and only
**dissolved** companies in Finland. Nothing here trusts a code from memory — a model's or a
person's: :meth:`Register.count` asks the register itself, for free, and a class that matches
no active company is dropped before it is used.

Personal data: a register row can be a person. Sole proprietorships are named after their
owner, so every adapter asks for limited companies only, and only company-level fields are
ever read — officers, contact e-mail and phone numbers on the record are ignored and the raw
response is never stored.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

from .apiclient import ApiBudgetSpent, ApiClient, ApiUnavailable, expected_shape
from .geo import LANGUAGE
from .namesafe import company_key
from .store import Store

log = logging.getLogger("phiuto.registers")

_CACHE_DAYS = 7          # a register changes slowly; a re-run inside a week costs no request.
                         # Coupled to store._REGISTER_CACHE_DAYS: the retention sweep keeps register
                         # answers that long regardless of the (shorter) page-cache retention. Raise both.
_BRREG = "https://data.brreg.no/enhetsregisteret/api/enheter"
_PRH = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
_WD_SPARQL = "https://query.wikidata.org/sparql"
_WD_API = "https://www.wikidata.org/w/api.php"
REGISTER_HOSTS = {"data.brreg.no", "avoindata.prh.fi", "query.wikidata.org", "www.wikidata.org"}
_WD_COUNTRY: dict[str, str] = {}     # ISO code → Wikidata item; never changes, so kept for the process
# The public query service answers in 2-4 s or not at all (2 of 3 attempts timed out while this was
# built). A fallback source must not stall the run it is a fallback for.
_WD_TIMEOUT_S = 12.0
# where a country's companies are named in more than the one language a search is put in (:data:`geo.LANGUAGE`)
_WD_LABELS = {"NO": ("nb", "nn", "no"), "FI": ("fi", "sv"), "BE": ("nl", "fr"), "CH": ("de", "fr", "it"),
              "LU": ("fr", "de")}


@dataclass(frozen=True)
class RegisterQuery:
    country: str                              # ISO 3166-1 alpha-2
    industry_codes: tuple[str, ...] = ()      # NACE classes, any punctuation: "62.10", "6210"
    industry_terms: tuple[str, ...] = ()      # plain English industry names (Wikidata)
    size_min: int | None = None
    size_max: int | None = None
    page: int = 0
    limit: int = 50
    areas: tuple[str, ...] = ()               # postal towns to narrow to, as the register writes them; () = the country


@dataclass
class RegisterHit:
    name: str
    orgnr: str
    website: str = ""            # as filed by the company; "" when the register holds none
    employees: int | None = None
    city: str = ""
    sector: str = ""
    country: str = ""            # ISO 3166-1 alpha-2
    register: str = ""           # human name of the source, shown to the seller
    licence: str = ""
    source_url: str = ""         # a public URL for this record — the claim's provenance
    note: str = ""               # what the source says of this row beside its facts; never the company's industry


@dataclass
class RegisterPage:
    hits: list[RegisterHit]
    total: int | None            # how many companies match in all; None when the source cannot say
    more: bool = False           # no row of THIS page survived the filters, yet the source had rows: not the end of the list


@dataclass(frozen=True)
class CompanyRecord:
    """One limited company a register holds under a name that was looked up (``lookup``, used to learn the target from
    the seller's own customers, ``registers_customers``). Company facts only."""

    name: str
    orgnr: str
    country: str
    code: str = ""                # its MAIN industry class (NACE, 4 digits); "" when the register states none
    label: str = ""               # what the register calls that class, in ``label_language``
    label_language: str = ""
    employees: int | None = None
    city: str = ""


_LOOKUP_ROWS = 100       # rows one name search reads; a name with more than this many answers cannot be settled from them


def nace_class(code: str) -> str:
    """``'62.10'``, ``'6210'``, ``'62.100'`` → ``'6210'``; anything that is not a 4-digit NACE
    class (after dropping a national fifth digit) → ``''``."""
    digits = re.sub(r"\D", "", code)
    return digits[:4] if len(digits) in (4, 5) else ""


_TYPED_SCHEME = re.compile(r"(?:https?(?::/*|//+))+", re.IGNORECASE)


def _site(raw: str) -> str:
    """A website as a company typed it into a form ("Http://www.acme.no", "http//acme.no", "https://https://acme.no") as an
    address; "" for what is none."""
    raw = (raw or "").strip().strip("/")
    typed = _TYPED_SCHEME.match(raw)
    rest = raw[typed.end():] if typed else raw
    if not rest or " " in rest or "." not in rest or "@" in rest:
        return ""
    return f"{'http' if typed and 'https' not in typed.group().lower() else 'https'}://{rest}"


def _head_count(stated: str) -> int | None:
    try:
        return int(float(stated))
    except (ValueError, OverflowError):      # nothing stated, or no finite number
        return None


def swap_refusal(built: sqlite3.Connection, db_path: Path, count_sql: str) -> str:
    """Why the local index just written on ``built`` must not take the place of the one at ``db_path``, as the sentence the
    operator is told; "" when it may. An empty or cut file, or one whose publisher respelled a value the filters test, is
    read without an error: swapped in, it would read as a market that emptied, and be dated today."""
    fresh = built.execute(count_sql).fetchone()[0]
    try:
        with closing(sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)) as old:
            held = old.execute(count_sql).fetchone()[0]
    except sqlite3.Error:                    # no index yet, or not one that can be read: there is nothing to lose
        held = 0
    if fresh and fresh * 2 >= held:
        return ""
    if not held:
        return "nothing passed the filters, so no index was written"
    return (f"the new index would hold {fresh:,} and the one in place holds {held:,}, so the old one was kept. If the drop "
            f"is real, delete {db_path} and run this again")


class Register(Protocol):
    code: str
    name: str
    licence: str
    countries: frozenset[str]          # empty = any country
    filters_size: bool

    async def count(self, q: RegisterQuery) -> int | None: ...

    async def enumerate(self, q: RegisterQuery) -> RegisterPage: ...


class _Cached:
    """What every adapter shares: the parsing boundary, and a cache of **reduced** results in the
    payload store — never the raw register response."""

    code = ""
    name = ""

    def __init__(self, api: ApiClient, store: Store | None) -> None:
        self.api = api
        self.store = store
        # name lookups of this run, by company key: kept in memory only, so a seller's customer list is written nowhere
        self._lookups: dict[str, tuple[list[CompanyRecord], bool]] = {}

    # The public surface. An adapter implements ``_count`` / ``_enumerate``; everything that reads a
    # response body runs inside ``expected_shape``, so a register that changes its JSON is
    # *unavailable* (the ladder moves on) and never an AttributeError that fails the run.
    async def count(self, q: RegisterQuery) -> int | None:
        with expected_shape(self.name):
            return await self._count(q)

    async def enumerate(self, q: RegisterQuery) -> RegisterPage:
        with expected_shape(self.name):
            return await self._enumerate(q)

    async def _count(self, q: RegisterQuery) -> int | None:
        raise NotImplementedError

    async def _enumerate(self, q: RegisterQuery) -> RegisterPage:
        raise NotImplementedError

    def _cache_get(self, key: str) -> RegisterPage | None:
        row = self.store.get_payload(key) if self.store else None
        if not row:
            return None
        try:
            fresh = datetime.now(timezone.utc) - datetime.fromisoformat(row["fetched_at"]) < timedelta(days=_CACHE_DAYS)
            data = json.loads(row["body"]) if fresh else None
        except (ValueError, TypeError):
            return None
        if not data:
            return None
        return RegisterPage(hits=[RegisterHit(**h) for h in data["hits"]], total=data["total"])

    def _cache_put(self, key: str, page: RegisterPage) -> None:
        if self.store:
            body = json.dumps({"hits": [asdict(h) for h in page.hits], "total": page.total}, ensure_ascii=False)
            self.store.put_payload(key, key, 200, "application/json", body)

    def _key(self, q: RegisterQuery, **extra: Any) -> str:
        parts = {"codes": ",".join(q.industry_codes), "terms": ",".join(q.industry_terms), "min": q.size_min,
                 "max": q.size_max, "page": q.page, "limit": q.limit, "country": q.country, **extra}
        return f"register://{self.code}?" + "&".join(f"{k}={v}" for k, v in sorted(parts.items()) if v not in (None, ""))


_BRREG_PAGING_CEILING = 10_000     # rows the search API will page through (page x size), per its documentation


class Brreg(_Cached):
    """Norway — Enhetsregisteret. Filters industry *and* headcount server-side, and most
    companies above a handful of employees have a website on file."""

    code, name = "brreg", "Brønnøysund Register Centre (Norway)"
    licence = "NLOD 2.0"
    countries = frozenset({"NO"})
    filters_size = True
    # limited companies and branches of foreign ones — never ENK, which is a person
    _FORMS = "AS,ASA,NUF"

    def _params(self, q: RegisterQuery, size: int) -> dict[str, Any]:
        codes = [f"{c[:2]}.{c[2:]}" for c in dict.fromkeys(nace_class(c) for c in q.industry_codes) if c]
        params: dict[str, Any] = {"naeringskode": ",".join(codes), "organisasjonsform": self._FORMS,
                                  "konkurs": "false", "underAvvikling": "false",
                                  "sort": "antallAnsatte,desc", "size": size, "page": q.page}
        if q.size_max and q.size_max <= 3:
            params["sort"] = "antallAnsatte,asc"      # the band was widened to 4: its 4-person firms must not queue ahead of the 1-3
        # Brreg refuses a band that narrows to 1-4 people for privacy (HTTP 400, "kan du ikke gjøre søk mellom en og fire
        # ansatte"; live 2026-10-06, its docs: from "must be 0, 1, or greater than 4", to "must be 0, 4, or over 4").
        # The bound is widened to the nearest allowed one and :meth:`_enumerate` re-applies the exact band to the rows.
        if q.size_min:
            params["fraAntallAnsatte"] = 1 if 2 <= q.size_min <= 4 else q.size_min
        if q.size_max:
            params["tilAntallAnsatte"] = 4 if q.size_max <= 3 else q.size_max
        return params

    async def lookup(self, name: str) -> tuple[list[CompanyRecord], bool]:
        """``(the limited companies registered under this name, whether that is every one of them)``. A name is the
        same when its words are, a legal form apart (``namesafe.company_key``)."""
        key = company_key(name)
        if key not in self._lookups:
            with expected_shape(self.name):
                data = await self.api.get_json(_BRREG, {"navn": name, "organisasjonsform": self._FORMS,
                                                        "size": _LOOKUP_ROWS, "page": 0})
                rows = (data.get("_embedded") or {}).get("enheter") or []
                found: list[CompanyRecord] = []
                for e in rows:
                    if (e.get("organisasjonsform") or {}).get("kode") == "ENK" or e.get("konkurs"):
                        continue
                    registered, orgnr = str(e.get("navn") or "").strip(), str(e.get("organisasjonsnummer") or "")
                    if not orgnr or company_key(registered) != key:
                        continue
                    trade = e.get("naeringskode1") or {}
                    found.append(CompanyRecord(
                        name=registered, orgnr=orgnr, country="NO", code=nace_class(str(trade.get("kode") or "")),
                        label=str(trade.get("beskrivelse") or ""), label_language="nb",
                        employees=e.get("antallAnsatte") if e.get("harRegistrertAntallAnsatte", True) else None,
                        city=str((e.get("forretningsadresse") or {}).get("poststed") or "").title()))
                complete = int((data.get("page") or {}).get("totalElements") or 0) <= len(rows)
            self._lookups[key] = (found, complete)
        return self._lookups[key]

    async def _count(self, q: RegisterQuery) -> int | None:
        if not any(nace_class(c) for c in q.industry_codes):
            return 0
        params = self._params(q, 1)
        data = await self.api.get_json(_BRREG, params)
        total = int((data.get("page") or {}).get("totalElements") or 0)
        # A bound _params widened counts companies outside the band, and this number is quoted AS the band's ("the whole
        # universe, not a sample"). Nobody in the wider band is still nobody in it; any other total is one Brreg cannot
        # give for this band: None, "the source cannot say".
        widened = (params.get("fraAntallAnsatte", q.size_min) != q.size_min
                   or params.get("tilAntallAnsatte", q.size_max) != q.size_max)
        return None if widened and total else total

    async def _enumerate(self, q: RegisterQuery) -> RegisterPage:
        if not any(nace_class(c) for c in q.industry_codes):
            return RegisterPage([], 0)
        key = self._key(q)
        cached = self._cache_get(key)
        if cached:
            return cached
        size = max(1, min(q.limit, 100))
        if (q.page + 1) * size > _BRREG_PAGING_CEILING:
            # Brreg answers HTTP 400 once page x size passes 10,000 rows (its docs; 62.10 alone lists 10,628), which would
            # read as an outage. Sorted by head-count, what lies past it is the smallest companies: this is the end of
            # what the search API can list, so the register is spent rather than "could not be reached".
            return RegisterPage([], None)
        data = await self.api.get_json(_BRREG, self._params(q, size))
        hits: list[RegisterHit] = []
        rows = (data.get("_embedded") or {}).get("enheter") or []
        for e in rows:
            if e.get("konkurs") or e.get("underAvvikling") or e.get("underTvangsavviklingEllerTvangsopplosning"):
                continue
            if (e.get("organisasjonsform") or {}).get("kode") == "ENK":
                continue
            orgnr = str(e.get("organisasjonsnummer") or "")
            employees = e.get("antallAnsatte") if e.get("harRegistrertAntallAnsatte", True) else None
            if employees is not None and ((q.size_min and employees < q.size_min) or (q.size_max and employees > q.size_max)):
                continue                      # the band was widened in _params; the exact one is applied here
            hits.append(RegisterHit(
                name=str(e.get("navn") or "").strip(), orgnr=orgnr, website=_site(e.get("hjemmeside") or ""),
                employees=employees,
                city=str((e.get("forretningsadresse") or {}).get("poststed") or "").title(),
                sector=str((e.get("naeringskode1") or {}).get("beskrivelse") or ""), country="NO",
                register=self.name, licence=self.licence,
                source_url=f"https://virksomhet.brreg.no/nb/oppslag/enheter/{orgnr}"))
        total = int((data.get("page") or {}).get("totalElements") or 0)
        page = RegisterPage([h for h in hits if h.name and h.orgnr], total)
        if rows and not page.hits:
            # Brreg sorts by head-count, so a widened bound (see _params), a bankrupt run or sole traders can empty a whole
            # page while later ones still match: say so, or the caller reads an empty page as the end of the register. Not
            # cached: the cache holds rows, and this page has none.
            return RegisterPage([], total, more=True)
        self._cache_put(key, page)
        return page


_PRH_PAGE_ROWS = 100     # what the PRH API serves a page, per class: it takes no page-size parameter


class Prh(_Cached):
    """Finland — the PRH / YTJ open data API. Filters industry but holds **no headcount**, so
    size is left to the company's own site; one industry class per request, 100 rows a page.

    The API's page is what sizes a page here: it takes no page-size parameter, so ``q.limit`` is
    not a page window for this adapter and every row of the page is returned — see
    :meth:`_enumerate`."""

    code, name = "prh", "Finnish Patent and Registration Office (PRH / YTJ)"
    licence = "CC BY 4.0"
    countries = frozenset({"FI"})
    filters_size = False
    counts_dissolved = True       # ``totalResults`` counts every company ever filed in the class: not all are active

    async def _page(self, code: str, page: int) -> dict[str, Any]:
        return await self.api.get_json(_PRH, {"mainBusinessLine": code, "companyForm": "OY", "page": page + 1})

    async def lookup(self, name: str) -> tuple[list[CompanyRecord], bool]:
        """As :meth:`Brreg.lookup`, for Finnish limited companies still on the trade register."""
        key = company_key(name)
        if key not in self._lookups:
            with expected_shape(self.name):
                data = await self.api.get_json(_PRH, {"name": name, "companyForm": "OY"})
                rows = data.get("companies") or []
                found: list[CompanyRecord] = []
                for c in rows:
                    if c.get("endDate") or str(c.get("tradeRegisterStatus")) != "1":
                        continue
                    if "16" not in {str(f.get("type")) for f in c.get("companyForms") or [] if not f.get("endDate")}:
                        continue
                    registered = next((n.get("name", "") for n in c.get("names") or []
                                       if str(n.get("type")) == "1" and not n.get("endDate")), "").strip()
                    orgnr = str((c.get("businessId") or {}).get("value") or "")
                    if not orgnr or company_key(registered) != key:
                        continue
                    trade = c.get("mainBusinessLine") or {}
                    offices = [p for a in (c.get("addresses") or [])[:1] for p in a.get("postOffices") or []]
                    found.append(CompanyRecord(
                        name=registered, orgnr=orgnr, country="FI", code=nace_class(str(trade.get("type") or "")),
                        label=next((d.get("description", "") for d in trade.get("descriptions") or []
                                    if str(d.get("languageCode")) == "1"), ""), label_language="fi",
                        city=next((p.get("city", "") for p in offices if str(p.get("languageCode")) == "1"), "").title()))
                complete = int(data.get("totalResults") or 0) <= len(rows)
            self._lookups[key] = (found, complete)
        return self._lookups[key]

    async def _count(self, q: RegisterQuery) -> int | None:
        total = 0
        for code in dict.fromkeys(nace_class(c) for c in q.industry_codes):
            if code:
                total += int((await self._page(code, 0)).get("totalResults") or 0)
        return total

    async def _enumerate(self, q: RegisterQuery) -> RegisterPage:
        key = self._key(q)
        cached = self._cache_get(key)
        if cached:
            return cached
        hits: list[RegisterHit] = []
        total = 0
        rows = further = False             # the API answered rows; a class has pages after this one
        for code in dict.fromkeys(nace_class(c) for c in q.industry_codes):
            if not code:
                continue
            data = await self._page(code, q.page)
            in_class = int(data.get("totalResults") or 0)
            total += in_class
            companies = data.get("companies") or []
            rows = rows or bool(companies)
            further = further or (q.page + 1) * _PRH_PAGE_ROWS < in_class
            for c in companies:
                if c.get("endDate") or str(c.get("tradeRegisterStatus")) != "1":
                    continue                                    # dissolved, or not on the trade register
                # the request asks for limited companies; check it here too, because a sole trader is a
                # person and this must not depend on a server-side filter staying as it is ("16" = Oy)
                if "16" not in {str(f.get("type")) for f in c.get("companyForms") or [] if not f.get("endDate")}:
                    continue
                name = next((n.get("name", "") for n in c.get("names") or []
                             if str(n.get("type")) == "1" and not n.get("endDate")), "")
                orgnr = str((c.get("businessId") or {}).get("value") or "")
                offices = [p for a in (c.get("addresses") or [])[:1] for p in a.get("postOffices") or []]
                city = next((p.get("city", "") for p in offices if str(p.get("languageCode")) == "1"), "")
                sector = next((d.get("description", "") for d in (c.get("mainBusinessLine") or {}).get("descriptions") or []
                               if str(d.get("languageCode")) == "3"), "")
                if name and orgnr:
                    hits.append(RegisterHit(
                        name=name.strip(), orgnr=orgnr, website=_site((c.get("website") or {}).get("url") or ""),
                        city=city.title(), sector=sector, country="FI", register=self.name, licence=self.licence,
                        source_url=f"https://tietopalvelu.ytj.fi/yritys/{orgnr}"))
        # without a size filter the class holds thousands: the ones that filed a website first
        hits.sort(key=lambda h: 0 if h.website else 1)
        # Every row of the page is served, not the first ``q.limit``. The request has no page-size
        # parameter, so a page is 100 rows per class whatever the caller asked for, and ``q.page``
        # steps past all of them: keeping a prefix dropped rows that were fetched and that no later
        # page would ever ask for — and, after the sort above, systematically the website-less ones
        # _resolve_website exists to recover. With two confirmed classes it dropped a whole class.
        # The caller buffers what a wave does not need (discover.Discovery._next_hit), so a page
        # longer than ``limit`` costs nothing but the rows it already paid for.
        if rows and not hits and further:
            # Brreg's rule: a page whose every row the filters above dropped (a run of dissolved companies) is not the end
            # of the register while a class has pages left — the last one still ends it. Not cached: it holds no rows.
            return RegisterPage([], total, more=True)
        page = RegisterPage(hits, total)
        self._cache_put(key, page)
        return page


class Wikidata(_Cached):
    """Everywhere else. Not a register — a public knowledge base — so it is biased toward
    notable companies and says so in the plan. It stands in only where no national register
    can be reached without a credential, and its rows carry an official website."""

    code, name = "wikidata", "Wikidata"
    licence = "CC0"
    countries: frozenset[str] = frozenset()
    filters_size = False
    official = False        # anyone can edit it, and nobody has to keep it current: it decides no criterion
    _told_to_wait = False       # it answered 429: nothing more is asked of it by this instance, which lasts one run

    async def enumerate(self, q: RegisterQuery) -> RegisterPage:
        try:
            return await super().enumerate(q)
        except ApiUnavailable as exc:
            # every country of the goal asks the same service, one after another: the next must not be asked either
            self._told_to_wait = self._told_to_wait or exc.status == 429
            raise

    def describe(self, uncovered: str) -> str:
        """This source's line in the plan. ``uncovered``: the goal's countries no national register reaches, as words."""
        return ("Wikidata — companies with an official website on record; free, but biased toward well-known companies"
                + (f" — the only source for {uncovered}, where no open register can be reached without a credential"
                   if uncovered else ""))

    async def _industry_ids(self, terms: tuple[str, ...]) -> list[str]:
        ids: list[str] = []
        for term in terms[:4]:
            data = await self.api.get_json(_WD_API, {"action": "wbsearchentities", "search": term, "language": "en",
                                                     "type": "item", "limit": 2, "format": "json"})
            ids += [str(x["id"]) for x in data.get("search") or [] if re.fullmatch(r"Q\d+", str(x.get("id", "")))]
        return list(dict.fromkeys(ids))

    async def _country_id(self, iso: str) -> str:
        if iso not in _WD_COUNTRY:
            data = await self.api.get_json(_WD_SPARQL, {"query": f'SELECT ?x WHERE {{ ?x wdt:P297 "{iso}" }} LIMIT 1',
                                                        "format": "json"}, timeout_s=_WD_TIMEOUT_S,
                                           headers={"Accept": "application/sparql-results+json"})
            rows = (data.get("results") or {}).get("bindings") or []
            qid = str(rows[0]["x"]["value"]).rsplit("/", 1)[-1] if rows else ""
            if not re.fullmatch(r"Q\d+", qid):
                return ""            # not kept: a degraded service answers with nothing too
            _WD_COUNTRY[iso] = qid
        return _WD_COUNTRY[iso]

    async def _count(self, q: RegisterQuery) -> int | None:
        return None      # a knowledge base has no meaningful total; the plan must not quote one

    async def _enumerate(self, q: RegisterQuery) -> RegisterPage:
        if not q.industry_terms or not re.fullmatch(r"[A-Z]{2}", q.country):
            return RegisterPage([], None)
        key = self._key(q)
        cached = self._cache_get(key)
        if cached:
            return cached
        if self._told_to_wait:
            raise ApiUnavailable("query.wikidata.org: asked us to slow down earlier in this run", status=429)
        ids = await self._industry_ids(q.industry_terms)
        country = await self._country_id(q.country)
        if not ids or not country:
            return RegisterPage([], None)
        window = min(q.limit * 4, 400)
        try:
            data = await self._ask(self._sparql(ids, country, q.country, window, q.page, subclasses=True))
        except ApiBudgetSpent:
            raise
        except ApiUnavailable as exc:
            if exc.status == 429:       # "too many requests" is not answered with another one
                raise
            # walking the subclasses is the dearer question, and this service answers in seconds or not at all: the
            # plain one still finds the companies filed under the class itself
            data = await self._ask(self._sparql(ids, country, q.country, window, q.page, subclasses=False))
        bindings = (data.get("results") or {}).get("bindings") or []
        # one row per combination of a company's values, so a company is read from all of its rows at once: it states a
        # head-count for every year it reported one, and nothing here says which of them is today's
        items: dict[str, list[dict[str, str]]] = {}
        for row in bindings:
            val = {k: str(v.get("value", "")) for k, v in row.items()}
            qid = val.get("c", "").rsplit("/", 1)[-1]
            if re.fullmatch(r"Q\d+", qid) and val.get("name"):
                items.setdefault(qid, []).append(val)
        hits: list[RegisterHit] = []
        for qid, rows in items.items():
            if any(val.get("end") for val in rows):                # dissolved: not a lead
                continue
            counts = {_head_count(val.get("emp", "")) for val in rows} - {None}
            employees = counts.pop() if len(counts) == 1 else None
            if employees is not None and ((q.size_min and employees < q.size_min) or (q.size_max and employees > q.size_max)):
                continue
            hits.append(RegisterHit(
                name=rows[0]["name"], orgnr=qid, website=_site(rows[0].get("site", "")), employees=employees,
                country=q.country, register=self.name, licence=self.licence,
                source_url=f"https://www.wikidata.org/wiki/{qid}"))
        if bindings and not hits and len(bindings) >= window:
            # Brreg's rule: a full page whose every row was dropped (dissolved, outside the band) is not the end of the
            # list; a short one is. Not cached: it holds no rows.
            return RegisterPage([], None, more=True)
        page = RegisterPage(hits, None)
        self._cache_put(key, page)
        return page

    async def _ask(self, sparql: str) -> dict[str, Any]:
        return await self.api.get_json(_WD_SPARQL, {"query": sparql, "format": "json"}, timeout_s=_WD_TIMEOUT_S,
                                       headers={"Accept": "application/sparql-results+json"})

    @staticmethod
    def _sparql(ids: list[str], country: str, iso: str, window: int, page: int, *, subclasses: bool) -> str:
        """The companies of ``country`` with a website, in any of the industries ``ids``.

        No label SERVICE and no ORDER BY: measured live, either one turns a 2-second query into a 40-second timeout.
        The name is the company's own language's label, else English, else the one label meant for every language: an
        English label alone left out most companies outside the English-speaking world."""
        local = _WD_LABELS.get(iso) or ((LANGUAGE[iso],) if iso in LANGUAGE else ())
        languages = list(dict.fromkeys([*local, "en", "mul"]))
        labels = "".join(f'OPTIONAL {{ ?c rdfs:label ?l{i} FILTER(LANG(?l{i}) = "{lang}") }} '
                         for i, lang in enumerate(languages))
        names = ", ".join(f"?l{i}" for i in range(len(languages)))
        industry = "?class wdt:P279* ?industry . ?c wdt:P452 ?class" if subclasses else "?c wdt:P452 ?industry"
        return ("SELECT DISTINCT ?c ?name ?site ?emp ?end WHERE { "
                f"VALUES ?industry {{ {' '.join('wd:' + i for i in ids)} }} "
                f"{industry} ; wdt:P17 wd:{country} ; wdt:P856 ?site . "
                f"{labels}BIND(COALESCE({names}) AS ?name) FILTER(BOUND(?name)) "
                "OPTIONAL { ?c wdt:P1128 ?emp } OPTIONAL { ?c wdt:P576 ?end } } "
                f"LIMIT {window} OFFSET {page * window}")


def registers_for(country: str, available: list[Register]) -> list[Register]:
    """National registers for this country first; the global fallback after them."""
    national = [r for r in available if country in r.countries]
    return national + [r for r in available if not r.countries]


def build_registers(api: ApiClient, store: Store | None) -> list[Register]:
    return [Brreg(api, store), Prh(api, store), Wikidata(api, store)]


__all__ = ["ApiUnavailable", "Brreg", "CompanyRecord", "Prh", "REGISTER_HOSTS", "Register", "RegisterHit", "RegisterPage",
           "RegisterQuery", "Wikidata", "build_registers", "nace_class", "registers_for", "swap_refusal"]
