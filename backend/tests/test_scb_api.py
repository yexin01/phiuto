"""SCB's business-register API as a source of the employee-size class (``scb_api``; ``discover.size_class_verdicts``;
``qualify._with_size_class``). The service is invented here from SCB's published OpenAPI document (the key that opens the real
one was not available): a flat ``anstKl`` on a legal entity, a code table of ``{kod, klartext}``, 401 for a refused key, 404
for a number it does not know."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from phiuto.apiclient import ApiClient
from phiuto.config import Settings
from phiuto.context import Ctx
from phiuto.discover import size_class_verdicts
from phiuto.hosting import HostingConfigError, load_hosting
from phiuto.models import Company, Criterion, GoalSpec, Icp, ModelField, ProductModel
from phiuto.qualify import _with_size_class
from phiuto.redact import scrub
from phiuto.scb_api import SCB_HOST, ScbRegister, SizeClass, class_bounds, entity_url
from phiuto.sources import make_sources
from tests.test_hosting import GOOD
from tests.test_public_mode import ENV as PUBLIC

KEY = "scb-" + "k" * 30
ACME = "4020125797"
CLASSES = [{"kod": 0, "klartext": "Okänt"}, {"kod": 1, "klartext": "0 anställda"}, {"kod": 2, "klartext": "1-4 anställda"},
           {"kod": 3, "klartext": "5-9 anställda"}, {"kod": 4, "klartext": "10-19 anställda"},
           {"kod": 5, "klartext": "20-49 anställda"}, {"kod": 6, "klartext": "50-99 anställda"},
           {"kod": 7, "klartext": "1 000 - 1 999 anställda"}, {"kod": 8, "klartext": "500+ anställda"},
           {"kod": 9, "klartext": "Ett helt annat sätt att säga det"}]


class Scb:
    """The fake service: ``entities`` is {12-digit number: record}. Everything it is asked is kept."""

    def __init__(self, entities: dict[str, dict], *, classes=CLASSES, status: int | None = None, table_status: int = 200,
                 delay: float = 0.0) -> None:
        self.entities, self.classes, self.status, self.table_status = entities, classes, status, table_status
        self.delay = delay
        self.seen: list[tuple[str, str]] = []

    def register(self, **kw) -> ScbRegister:
        async def handler(request: httpx.Request) -> httpx.Response:
            if self.delay:
                await asyncio.sleep(self.delay)             # a real service answers after a suspension
            path = request.url.path
            self.seen.append((path, request.headers.get("x-api-key", "")))
            if request.headers.get("x-api-key") != KEY:
                return httpx.Response(401, json={"title": "Unauthorized"})
            if path.endswith("/kodtabeller/anstklkoder"):
                return httpx.Response(self.table_status, json=self.classes)
            if self.status:
                return httpx.Response(self.status, json={})
            record = self.entities.get(path.rsplit("/", 1)[1])
            return httpx.Response(200, json=record) if record is not None else httpx.Response(404, json={"title": "Not Found"})
        api = ApiClient({SCB_HOST}, user_agent="PhiutoTest/0", min_interval_s=0.0, transport=httpx.MockTransport(handler))
        return ScbRegister(api, kw.pop("key", KEY), **kw)

    def lookups(self) -> list[str]:
        return [p for p, _k in self.seen if "/juridiskaenheter/" in p]


def record(cls: str = "5", number: str = ACME, **extra) -> dict:
    return {"peOrgNr": "16" + number, "orgNr": number, "namn": "Acme AB", "anstKl": cls, "ftgStat": "1", "jurform": "49",
            "postAdress": {"gatuAdress": "Storgatan 1", "postOrt": "LUND"}, "reklamSparrTyp": 3, **extra}


def ask(scb: ScbRegister, *numbers: str):
    async def go():
        return [await scb.size_class(n) for n in numbers]
    return asyncio.run(go())


# ── the class labels ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("label,expected", [
    ("0 anställda", (0, 0)), ("1-4 anställda", (1, 4)), ("20 - 49 anställda", (20, 49)), ("20–49", (20, 49)),
    ("50 till 99 anställda", (50, 99)), ("1 000-1 999 anställda", (1000, 1999)), ("1 000-1 999", (1000, 1999)),
    ("500+ anställda", (500, None)), ("500 eller fler anställda", (500, None)), ("fler än 5 000 anställda", (5000, None)),
    ("Okänt", None), ("", None), ("Ej angivet", None), ("49-20", None), ("7 anställda", None), ("1-2-3", None),
])
def test_a_class_label_is_read_as_a_range_or_not_at_all(label, expected):
    assert class_bounds(label) == expected


# ── the lookup ───────────────────────────────────────────────────────────────


def test_a_company_is_looked_up_by_scbs_number_with_the_key_and_only_the_class_is_kept():
    scb = Scb({"16" + ACME: record("5")})
    reg = scb.register()
    got = ask(reg, "402012-5797")[0]
    assert got == SizeClass(code="5", label="20-49 anställda", low=20, high=49)
    assert scb.seen == [("/v1/kodtabeller/anstklkoder", KEY), (f"/v1/juridiskaenheter/16{ACME}", KEY)]
    shown = repr(got)
    assert "Acme" not in shown and "Storgatan" not in shown and "LUND" not in shown       # nothing else of the record is held
    assert KEY not in repr(got) and entity_url(ACME).endswith(f"/16{ACME}")
    asyncio.run(reg.aclose())


def test_companies_assessed_together_all_wait_for_the_one_class_table_and_are_all_answered():
    numbers = [ACME, "4020125789", "4020125771"]
    scb = Scb({"16" + n: record("5", n) for n in numbers}, delay=0.02)
    reg = scb.register()

    async def together():
        return await asyncio.gather(*(reg.size_class(n) for n in numbers))
    got = asyncio.run(together())
    assert [g.label if g else None for g in got] == ["20-49 anställda"] * 3                 # none lost to the table still loading
    assert [p for p, _k in scb.seen].count("/v1/kodtabeller/anstklkoder") == 1 and len(scb.lookups()) == 3
    asyncio.run(reg.aclose())


def test_the_class_table_is_read_once_a_run_and_a_company_asked_twice_costs_one_request():
    scb = Scb({"16" + ACME: record("5"), "164020125789": record("1", "4020125789")})
    reg = scb.register()
    first = ask(reg, ACME, "4020125789", ACME)
    assert first[0] == first[2] and first[1].low == 0 and first[1].high == 0
    assert [p for p, _k in scb.seen].count("/v1/kodtabeller/anstklkoder") == 1 and len(scb.lookups()) == 2
    asyncio.run(reg.aclose())


@pytest.mark.parametrize("given", ["", "abc", "4020125798", "1234567890", "9001011234", "55600001"])
def test_a_value_that_is_not_an_organisation_number_is_never_sent(given):
    scb = Scb({})
    reg = scb.register()
    assert ask(reg, given) == [None] and scb.seen == []
    asyncio.run(reg.aclose())


def test_a_number_scb_does_not_know_is_an_answer_not_a_failure():
    scb = Scb({})
    reg = scb.register()
    assert ask(reg, ACME, "4020125789", "4020125771") == [None, None, None]
    assert reg.available and len(scb.lookups()) == 3
    asyncio.run(reg.aclose())


def test_a_record_without_a_class_is_an_answer_not_a_failure():
    numbers = [ACME, "4020125789", "4020125771", "4020125763"]
    scb = Scb({"16" + n: {**record("5", n), "anstKl": None if i < 2 else ""} for i, n in enumerate(numbers)})
    reg = scb.register()
    assert ask(reg, *numbers) == [None] * 4 and reg.available and len(scb.lookups()) == 4
    assert ask(reg, ACME) == [None] and len(scb.lookups()) == 4          # remembered: not asked again
    asyncio.run(reg.aclose())


def test_a_refused_key_ends_the_lookups_after_the_first_refusal():
    scb = Scb({"16" + ACME: record()})
    reg = scb.register(key="the-wrong-key")
    assert ask(reg, ACME, "4020125789") == [None, None] and not reg.available
    assert len(scb.seen) == 1                                    # the table, refused; nothing else was asked
    asyncio.run(reg.aclose())


def test_three_failures_in_a_row_end_the_runs_lookups():
    scb = Scb({}, status=503)
    reg = scb.register()
    assert ask(reg, ACME, "4020125789", "4020125771", "4020125763") == [None] * 4
    assert not reg.available and len(scb.lookups()) == 3
    asyncio.run(reg.aclose())


def test_a_run_asks_about_at_most_its_cap_of_companies():
    scb = Scb({"16" + ACME: record(), "164020125789": record("2", "4020125789")})
    reg = scb.register(cap=1)
    got = ask(reg, ACME, "4020125789")
    assert got[0] is not None and got[1] is None and len(scb.lookups()) == 1
    asyncio.run(reg.aclose())


def test_the_record_must_be_the_companys_own():
    scb = Scb({"16" + ACME: record("5", "4020125789")})                # the path says ACME, the record says another number
    reg = scb.register()
    assert ask(reg, ACME) == [None]
    asyncio.run(reg.aclose())


@pytest.mark.parametrize("entity", [
    {k: v for k, v in record().items() if k != "anstKl"},                                  # no class at all
    record("x"), record("99"), record("9"), record("0"), {**record(), "anstKl": None}, ["not", "an", "object"]],
    ids=["missing", "not a number", "not in the table", "label not understood", "unknown (Okänt)", "null", "a list"])
def test_a_class_that_cannot_be_read_decides_nothing_and_does_not_crash(entity):
    scb = Scb({"16" + ACME: entity})
    reg = scb.register()
    assert ask(reg, ACME) == [None]
    asyncio.run(reg.aclose())


def test_without_the_class_table_nothing_is_looked_up():
    scb = Scb({"16" + ACME: record()}, table_status=500)
    reg = scb.register()
    assert ask(reg, ACME) == [None] and scb.lookups() == []
    scb = Scb({"16" + ACME: record()}, classes={"not": "a list"})
    reg = scb.register()
    assert ask(reg, ACME) == [None] and scb.lookups() == []
    asyncio.run(reg.aclose())


# ── the verdict ──────────────────────────────────────────────────────────────


def _goal(*ids: str) -> GoalSpec:
    return GoalSpec(statement="Find companies", criteria=[Criterion(id=i, text=f"criterion {i}") for i in ids])


def _model(lo: int | None, hi: int | None) -> ProductModel:
    return ProductModel(seller_name="Nordlys", seller_domain="nordlys.example", offer=ModelField(value="Software"),
                        category=ModelField(value="Software"), icp=Icp(size_min=lo, size_max=hi))


URL = entity_url(ACME)


@pytest.mark.parametrize("low,high,lo,hi,verdict", [
    (20, 49, 10, 50, "pass"), (20, 49, 20, 49, "pass"), (20, 49, 50, 200, "fail"), (5, 9, 10, 50, "fail"),
    (10, 19, 20, 50, "fail"), (20, 49, 10, 30, None), (20, 49, 30, 100, None), (50, 99, 10, 50, None),   # straddles an edge: undecided
    (500, None, 10, 50, "fail"), (500, None, 100, None, "pass"), (500, None, 10, 1000, None), (0, 0, None, 50, "fail"),
    (1, 4, None, 5, "pass"),
])
def test_a_class_decides_only_when_the_whole_range_is_on_one_side(low, high, lo, hi, verdict):
    size = SizeClass(code="x", label=f"{low}-{high}", low=low, high=high)
    got = size_class_verdicts(_goal("C-size"), _model(lo, hi), size, URL)
    assert (got["C-size"].verdict if got else None) == verdict
    if got:
        evidence = got["C-size"].evidence[0]
        assert evidence.grounded and evidence.source_kind == "register" and evidence.url == URL and "size class" in evidence.quote


def test_no_size_criterion_or_no_class_decides_nothing():
    size = SizeClass(code="5", label="20-49", low=20, high=49)
    assert size_class_verdicts(_goal("C-geo"), _model(10, 50), size, URL) == {}
    assert size_class_verdicts(_goal("C-size"), _model(10, 50), None, URL) == {}


# ── the call in the assessment ───────────────────────────────────────────────


class Register:
    def __init__(self, size: SizeClass | None) -> None:
        self.size, self.asked = size, []

    async def size_class(self, orgnr: str):
        self.asked.append(orgnr)
        return self.size


def _ctx(tmp_path: Path, scb) -> tuple[Ctx, list]:
    rows: list = []
    store = SimpleNamespace(add_source=lambda run_id, kind, **row: rows.append((kind, row)) or len(rows))
    ctx = Ctx(run_id="r", s=Settings(offline=True, data_dir=tmp_path), store=store, gw=None, llm=None)   # type: ignore[arg-type]
    ctx.sources = SimpleNamespace(scb=scb) if scb is not None else None                                  # type: ignore[assignment]
    return ctx, rows


def _company(orgnr: str = ACME) -> Company:
    return Company(id="c1", name="Acme AB", domain="acme.example", website="https://acme.example/", orgnr=orgnr,
                   register_name="Bolagsverket", register_url="https://register.example/acme", register_country="SE")


def _call(ctx, goal, company, on_file=None):
    return asyncio.run(_with_size_class(ctx, goal, _model(10, 50), company, on_file or {}))


def test_a_company_nothing_else_could_size_is_sized_from_its_class(tmp_path: Path):
    reg = Register(SizeClass("5", "20-49 anställda", 20, 49))
    ctx, rows = _ctx(tmp_path, reg)
    got = _call(ctx, _goal("C-size"), _company())
    assert got["C-size"].verdict == "pass" and reg.asked == [ACME]
    assert rows[0][1]["engine"] == "scb_api" and rows[0][1]["lane"] == "registers" and rows[0][1]["meta"] == {"class": "5"}


def test_a_class_that_straddles_the_range_records_the_look_up_and_decides_nothing(tmp_path: Path):
    ctx, rows = _ctx(tmp_path, Register(SizeClass("6", "50-99 anställda", 50, 99)))
    assert _call(ctx, _goal("C-size"), _company()) == {} and len(rows) == 1


def test_a_number_a_page_printed_is_not_the_registers_and_sizes_nothing(tmp_path: Path):
    """A lead found by search carries whatever labelled number its page printed first — a group's, an accountant's. The class of
    that entity must not decide (or fail) this company."""
    reg = Register(SizeClass("5", "20-49 anställda", 20, 49))
    ctx, rows = _ctx(tmp_path, reg)
    found_by_search = Company(id="c1", name="Acme AB", domain="acme.example", website="https://acme.example/", orgnr=ACME)
    before = {"C-geo": object()}
    assert _call(ctx, _goal("C-size"), found_by_search, dict(before)) == before and reg.asked == [] and rows == []


def test_a_size_already_decided_is_not_asked_again(tmp_path: Path):
    reg = Register(SizeClass("5", "20-49", 20, 49))
    ctx, rows = _ctx(tmp_path, reg)
    decided = {"C-size": object()}
    assert _call(ctx, _goal("C-size"), _company(), decided) is decided and reg.asked == [] and rows == []


@pytest.mark.parametrize("why,reg,orgnr,goal", [
    ("no key, no source", None, ACME, _goal("C-size")),
    ("not an organisation number", Register(SizeClass("5", "20-49", 20, 49)), "ABC-1", _goal("C-size")),
    ("no size criterion", Register(SizeClass("5", "20-49", 20, 49)), ACME, _goal("C-geo")),
    ("SCB has nothing", Register(None), ACME, _goal("C-size")),
])
def test_without_a_class_to_read_the_verdicts_are_left_as_they_were(tmp_path: Path, why, reg, orgnr, goal):
    ctx, rows = _ctx(tmp_path, reg)
    before = {"C-geo": object()}
    assert _call(ctx, goal, _company(orgnr), dict(before)) == before, why
    assert rows == []


# ── the switches ─────────────────────────────────────────────────────────────


def _settings(tmp_path: Path, **kw) -> Settings:
    return Settings(**{"data_dir": tmp_path, "registers": True, **kw})


def test_the_source_is_built_only_for_an_operator_who_holds_a_key(tmp_path: Path):
    from phiuto.store import Store
    s = _settings(tmp_path)
    assert make_sources(s, Store(s.db_path)).scb is None
    keyed = _settings(tmp_path, scb_api_key=KEY)
    built = make_sources(keyed, Store(s.db_path)).scb
    assert isinstance(built, ScbRegister) and built.cap == keyed.scb_lookup_cap and KEY not in repr(keyed)
    assert make_sources(_settings(tmp_path, scb_api_key=KEY, scb_lookup_cap=0), Store(s.db_path)).scb is None
    assert make_sources(Settings(data_dir=tmp_path, offline=True, scb_api_key=KEY), Store(s.db_path)).scb is None
    assert make_sources(_settings(tmp_path, scb_api_key=KEY, registers=False), Store(s.db_path)).scb is None


def test_the_key_and_the_cap_come_from_the_environment(monkeypatch, tmp_path: Path):
    import phiuto.config as config
    monkeypatch.setattr(config, "load_env", lambda: {"PHIUTO_DATA_DIR": str(tmp_path), "SCB_API_KEY": f" {KEY} ",
                                                      "PHIUTO_SCB_LOOKUP_CAP": "9999"})
    s = config.get_settings()
    assert s.scb_api_key == KEY and s.scb_lookup_cap == 500                    # bounded: a typo cannot lift the cap off a run


@pytest.mark.parametrize("base,mode", [(GOOD, "hosted"), (PUBLIC, "public")])
def test_a_hosted_or_public_server_refuses_the_operators_key(base, mode):
    assert load_hosting(base).mode == mode                                       # the base is bootable without the key
    with pytest.raises(HostingConfigError) as refused:
        load_hosting({**base, "SCB_API_KEY": KEY})
    assert f"SCB_API_KEY must NOT be set in {mode} mode" in str(refused.value) and KEY not in str(refused.value)


def test_the_key_is_scrubbed_from_a_log_line():
    out = scrub(f"request failed: SCB_API_KEY={KEY} and x-api-key: {KEY}")
    assert KEY not in out and "request failed" in out


def test_the_doctor_says_when_the_key_is_in_use_and_never_prints_it(tmp_path: Path):
    from phiuto import doctor
    shown = " ".join(f"{c.name} {c.detail}" for c in doctor._optional(_settings(tmp_path, scb_api_key=KEY)))
    assert "SCB business register" in shown and "ON" in shown and KEY not in shown
    assert "SCB" not in " ".join(f"{c.name} {c.detail}" for c in doctor._optional(_settings(tmp_path)))
