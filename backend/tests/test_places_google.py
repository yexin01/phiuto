"""The Google Maps check on one lead (``phiuto/places_google.py``, docs/adr/0022): a person presses a button, the company
is linked to a place ID, a few live facts are shown — and nothing of Google's is kept but the ID. Every request here goes
to a mock transport: no key, no network."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from phiuto import doctor, places_google, tables
from phiuto.apiclient import ApiUnavailable
from phiuto.config import Settings, get_settings
from phiuto.hosting import HostingConfigError, load_hosting
from phiuto.redact import PERSONNUMMER_MASK
from phiuto.store import Store
from tests.conftest import CSRF
from tests.test_public_mode import ENV as PUBLIC_ENV

KEY = "fake-" + "k" * 30                      # built at run time; shaped like no real key
RUN = "0123456789ab"
PLACE = "ChIJfake_place-0001"
# what Google "says": every value is one a search of the database, the logs and the exports would find
NAME, STATUS = "Zyxmarker Listing Name", "CLOSED_TEMPORARILY_ZYXMARKER"
MAPS_URI = "https://maps.google.example/zyxmarker?cid=424242424242"
PROVIDER, PROVIDER_URI = "Zyxmarker Provider", "https://provider.example/zyxmarker"
GOOGLE_SAID = (NAME, STATUS, "zyxmarker", "Zyxmarker", "424242424242")


@pytest.fixture(autouse=True)
def _not_stopped(monkeypatch):
    """A 403 or 429 stops the check for the whole process: every test starts, and leaves, it running."""
    monkeypatch.setattr(places_google, "_stopped", "")


@pytest.fixture
def on(tmp_path) -> Settings:
    """All three switches, not offline (offline mode switches the check off)."""
    return Settings(data_dir=tmp_path, per_domain_interval_s=0.0, google_maps_api_key=KEY, google_maps_check=True,
                    google_maps_ack=True)


@pytest.fixture
def db(on) -> Store:
    return Store(on.db_path)


def company(**over) -> dict:
    return {"id": "c1", "name": "Hallsta Verkstad AB", "domain": "hallsta-verkstad.example",
            "website": "https://hallsta-verkstad.example", "orgnr": "556000-0000", "country": "Sweden",
            "city": "Hallstahammar", "description": "DESCRIPTION-MARKER", "origin_note": "ORIGIN-MARKER", **over}


class Google:
    """The mock transport: every request it received, and what it answers."""

    def __init__(self, *, search: int = 200, details: int = 200, places: list | None = None, seen=None) -> None:
        self.requests: list[httpx.Request] = []
        self.search, self.details, self.seen = search, details, seen
        self.places = [{"id": PLACE}] if places is None else places
        self.transport = httpx.MockTransport(self)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.seen:
            self.seen(request)
        if request.method == "POST":
            return httpx.Response(self.search, json={"places": self.places} if self.places else {})
        return httpx.Response(self.details, json={
            "id": PLACE, "displayName": {"text": NAME, "languageCode": "sv"}, "businessStatus": STATUS,
            "googleMapsUri": MAPS_URI, "attributions": [{"provider": PROVIDER, "providerUri": PROVIDER_URI}]})

    @property
    def masks(self) -> list[str]:
        return [r.headers["x-goog-fieldmask"] for r in self.requests]


def check(store, settings, google, *, run_id: str = RUN, **over):
    return asyncio.run(places_google.check(store, settings, run_id=run_id, company=company(**over),
                                           transport=google.transport))


def counts(store) -> dict[str, int]:
    return {r["counter"]: r["count"] for r in store.rows("SELECT counter, count FROM place_usage")}


# ── the two requests, their masks and what leaves ────────────────────────────


def test_a_first_check_links_for_free_then_reads_five_fields_live(db, on):
    google = Google()
    listing = check(db, on, google)
    assert (listing.name, listing.business_status, listing.maps_uri) == (NAME, STATUS, MAPS_URI)
    assert listing.attributions == ((PROVIDER, PROVIDER_URI),)

    search, details = google.requests
    assert (search.method, str(search.url)) == ("POST", "https://places.googleapis.com/v1/places:searchText")
    assert (details.method, details.url.path) == ("GET", f"/v1/places/{PLACE}")
    assert dict(details.url.params) == {"languageCode": "sv", "regionCode": "SE"}
    assert google.masks == ["places.id", "id,displayName,businessStatus,googleMapsUri,attributions"]
    # the whole of what leaves about the lead: its name, its town, its country's code
    assert json.loads(search.content) == {"textQuery": "Hallsta Verkstad AB Hallstahammar", "regionCode": "SE",
                                          "languageCode": "sv", "includePureServiceAreaBusinesses": True, "pageSize": 1}
    assert b"MARKER" not in search.content and details.content == b""
    assert counts(db) == {"ids": 1, "pro": 1, f"run:{RUN}": 2}

    again = Google()
    check(db, on, again)
    assert again.masks == [places_google.DETAILS_MASK], "a linked company is not searched for a second time"
    assert counts(db) == {"ids": 1, "pro": 2, f"run:{RUN}": 3}


def test_the_key_travels_in_a_header_to_one_host_and_nowhere_else(db, on, caplog):
    caplog.set_level(logging.DEBUG)
    google = Google()
    check(db, on, google)
    for request in google.requests:
        assert request.url.scheme == "https" and request.url.host == "places.googleapis.com"
        assert request.headers["x-goog-api-key"] == KEY
        assert KEY not in str(request.url) and KEY.encode() not in request.content
    assert KEY not in caplog.text and KEY not in repr(on)


def test_the_client_refuses_any_other_host_and_follows_no_redirect(db, on):
    google = Google()
    places = places_google.Places(db, on, RUN, transport=google.transport)
    with pytest.raises(ApiUnavailable, match="allow-list"):
        asyncio.run(places.api.get_json("https://maps.example/v1/places/x"))
    assert google.requests == []

    sent: list[str] = []

    def moved(request: httpx.Request) -> httpx.Response:
        sent.append(request.url.host)
        return httpx.Response(302, headers={"Location": "https://elsewhere.example/"})

    with pytest.raises(places_google.Refused) as refused:
        asyncio.run(places_google.check(db, on, run_id=RUN, company=company(), transport=httpx.MockTransport(moved)))
    assert refused.value.code == "maps_unavailable" and sent == ["places.googleapis.com"]


def test_only_the_masks_in_the_table_can_be_asked_and_counted(db, on):
    assert {mask: sku.counter for mask, sku in places_google.MASKS.items()} == {
        "places.id": "ids", "id,displayName,businessStatus,googleMapsUri,attributions": "pro"}
    with pytest.raises(TypeError):
        places_google.MASKS["places.id,places.websiteUri"] = places_google.Sku("x", "ids")        # read-only
    for mask in ("places.id,places.websiteUri", "*", places_google.DETAILS_MASK + ",websiteUri", ""):
        with pytest.raises(places_google.Refused, match="Nothing was sent"):
            places_google.reserve(db, on, RUN, mask)
        google = Google()
        with pytest.raises(places_google.Refused):
            asyncio.run(places_google.Places(db, on, RUN, transport=google.transport)._ask(mask, place_id=PLACE))
        assert google.requests == []
    assert counts(db) == {}


def test_no_place_found_and_an_id_that_could_leave_the_path_are_nothing(db, on):
    google = Google(places=[])
    assert check(db, on, google) is None
    assert len(google.requests) == 1 and db.rows("SELECT * FROM place_links") == []
    for hostile in ("../v1/places:searchNearby", "a?fields=*", "a/b", "x" * 600):
        google = Google(places=[{"id": hostile}])
        assert check(db, on, google) is None, hostile
        assert len(google.requests) == 1 and db.rows("SELECT * FROM place_links") == []


@pytest.mark.parametrize("who", [
    {"name": "Karin Lindqvist Konsult"}, {"name": "Per Nilsson Transport AB"}, {"name": "A. Svensson Bygg"},
    {"name": "Hallsta Verkstad, info@hallsta-verkstad.example"}, {"name": "Verkstan 070-123 45 67"},
    {"name": "Verkstan 811218-9876"}, {"orgnr": "811218-9876"}, {"orgnr": PERSONNUMMER_MASK},
    {"name": ""}, {"domain": "", "website": ""},
])
def test_a_person_a_contact_or_an_identity_number_is_never_sent(db, on, who):
    google = Google()
    with pytest.raises(places_google.Refused) as refused:
        check(db, on, google, **who)
    assert refused.value.code == "maps_not_sent" and google.requests == [] and counts(db) == {}


def test_a_town_that_is_not_plainly_a_town_is_left_out_and_so_is_an_unknown_country():
    for town in ("Anna Svensson", "Storgatan 4", "vd@hallsta-verkstad.example", "x" * 200, ""):
        assert places_google.query_of(company(city=town))["textQuery"] == "Hallsta Verkstad AB", town
    for country, code in (("Sverige", "SE"), ("no", "NO"), ("UK", "GB"), ("Germany", "DE")):
        assert places_google.query_of(company(country=country))["regionCode"] == code
    for country in ("", "Nordics", "Atlantis", "ZZ"):
        body = places_google.query_of(company(country=country))
        assert "regionCode" not in body and "languageCode" not in body, country
    register = places_google.query_of(company(register_country="NO", country="Sweden"))
    assert (register["regionCode"], register["languageCode"]) == ("NO", "no")


# ── the caps ─────────────────────────────────────────────────────────────────


def test_a_request_is_counted_before_it_is_sent_and_stays_counted_when_it_fails(db, on):
    at_sending: list[dict[str, int]] = []
    other = Store(on.db_path)                       # a second connection: what is committed, not what is pending
    google = Google(details=500, seen=lambda request: at_sending.append(counts(other)))
    with pytest.raises(places_google.Refused) as refused:
        check(db, on, google)
    assert refused.value.code == "maps_unavailable"
    assert at_sending == [{"ids": 1, f"run:{RUN}": 1}, {"ids": 1, "pro": 1, f"run:{RUN}": 2}]
    assert len(google.requests) == 2, "no retry"
    assert counts(db) == {"ids": 1, "pro": 1, f"run:{RUN}": 2}
    assert places_google._stopped == "", "a server's own error does not stop the check"


def test_the_run_cap_holds_when_many_presses_arrive_at_once(db, on):
    on.google_maps_per_run = 5
    google = Google()

    async def presses():
        return await asyncio.gather(*(places_google.check(
            db, on, run_id=RUN, company=company(domain=f"firm{i}.example"), transport=google.transport)
            for i in range(12)), return_exceptions=True)

    answers = asyncio.run(presses())
    assert len(google.requests) == 5 and counts(db)[f"run:{RUN}"] == 5
    refused = [a for a in answers if isinstance(a, places_google.Refused)]
    assert refused and {a.code for a in refused} == {"maps_cap"}
    # another run has its own allowance
    assert check(db, on, Google(), run_id="ba9876543210", domain="another.example") is not None


@pytest.mark.parametrize("setting, room", [("google_maps_per_run", 1), ("google_maps_monthly_pro", 0)])
def test_no_name_is_sent_for_an_id_whose_details_could_not_follow(db, on, setting, room):
    setattr(on, setting, room)
    google = Google()
    with pytest.raises(places_google.Refused) as refused:
        check(db, on, google)
    assert refused.value.code == "maps_cap" and google.requests == [] and counts(db) == {}


def test_a_stored_id_needs_room_for_its_details_only(db, on):
    check(db, on, Google())
    on.google_maps_per_run = 3                              # two used: one is left
    google = Google()
    assert check(db, on, google) is not None and google.masks == [places_google.DETAILS_MASK]


def test_a_null_id_is_no_id_and_nothing_is_stored(db, on):
    google = Google(places=[{"id": None}])
    assert check(db, on, google) is None
    assert len(google.requests) == 1 and db.rows("SELECT * FROM place_links") == []


def test_the_months_cap_holds_across_runs_and_across_connections(on):
    Store(on.db_path).close()
    on.google_maps_monthly_pro = 7
    taken: list[int] = []

    def press(number: int) -> None:
        store = Store(on.db_path)
        try:
            places_google.reserve(store, on, f"{number:012d}", places_google.DETAILS_MASK)
            taken.append(number)
        except places_google.Refused:
            pass
        finally:
            store.close()

    threads = [threading.Thread(target=press, args=(n,)) for n in range(30)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    store = Store(on.db_path)
    assert len(taken) == 7 and counts(store)["pro"] == 7
    # the free ID search draws on no month's allowance, and last month's use is not this month's
    places_google.reserve(store, on, RUN, places_google.LINK_MASK)
    store.write("UPDATE place_usage SET month='2001-01' WHERE counter='pro'")
    places_google.reserve(store, on, RUN, places_google.DETAILS_MASK)


@pytest.mark.parametrize("setting", ["google_maps_per_run", "google_maps_monthly_pro"])
def test_a_cap_of_nothing_sends_no_billable_request(db, on, setting):
    setattr(on, setting, 0)
    google = Google()
    with pytest.raises(places_google.Refused) as refused:
        check(db, on, google)
    assert refused.value.code == "maps_cap" and places_google.DETAILS_MASK not in google.masks


@pytest.mark.parametrize("status, said", [(403, "403"), (429, "429")])
def test_a_refused_key_or_a_spent_quota_stops_the_check_for_the_process_and_says_why(db, on, status, said):
    google = Google(search=status)
    with pytest.raises(places_google.Refused) as first:
        check(db, on, google)
    with pytest.raises(places_google.Refused) as second:
        check(db, on, google, domain="another.example", run_id="ba9876543210")
    for refused in (first, second):
        assert refused.value.code == "maps_stopped" and said in refused.value.message and "restarted" in refused.value.message
    assert len(google.requests) == 1 and "ba9876543210" not in json.dumps(counts(db)), "nothing more was sent or counted"


# ── what is kept ─────────────────────────────────────────────────────────────


def test_nothing_google_said_is_kept_anywhere_only_the_id_dates_and_counts(db, on, caplog):
    caplog.set_level(logging.DEBUG)
    check(db, on, Google())
    assert check(db, on, Google()) is not None

    [link] = [dict(r) for r in db.rows("SELECT * FROM place_links")]
    assert set(link) == {"company", "place_id", "run_id", "linked_at", "checked_at"}
    assert (link["company"], link["place_id"], link["run_id"]) == ("hallsta-verkstad.example", PLACE, RUN)
    for stamp in (link["linked_at"], link["checked_at"]):
        assert datetime.fromisoformat(stamp).tzinfo is not None
    for row in (dict(r) for r in db.rows("SELECT * FROM place_usage")):
        assert set(row) == {"month", "counter", "count"} and re.fullmatch(r"\d{4}-\d{2}", row["month"])
        assert re.fullmatch(rf"ids|pro|run:{RUN}", row["counter"]) and isinstance(row["count"], int)

    everything = "".join(str(tuple(row)) for t in db.rows("SELECT name FROM sqlite_master WHERE type='table'")
                         for row in db.rows(f"SELECT * FROM {t['name']}"))
    files = b"".join(path.read_bytes() for path in on.data_dir.rglob("*") if path.is_file())
    for said in (*GOOGLE_SAID, KEY):
        assert said not in everything and said.encode() not in files, said
        assert said not in caplog.text, said


def test_the_owners_download_carries_the_counts_and_not_googles_id(db, on):
    check(db, on, Google())
    download = db.export_all()
    assert [r["counter"] for r in download["place_usage"]] and "place_links" not in download
    assert PLACE not in json.dumps(download)


def test_the_sweep_takes_a_year_old_link_and_keeps_the_counts(db, on):
    declared = {t.name: t for t in tables.registered()}
    assert (declared["place_links"].retention, declared["place_links"].keep_days) == ("days", places_google.LINK_DAYS)
    assert declared["place_usage"].retention == "standing"
    check(db, on, Google())
    check(db, on, Google(), domain="older.example")
    old = (datetime.now(timezone.utc) - timedelta(days=366)).isoformat(timespec="seconds")
    db.write("UPDATE place_links SET linked_at=? WHERE company='older.example'", (old,))
    before = counts(db)

    swept = db.sweep(payload_days=1, result_days=1)

    assert swept["place_links"] == 1 and "place_usage" not in swept and counts(db) == before
    assert [r["company"] for r in db.rows("SELECT company FROM place_links")] == ["hallsta-verkstad.example"]


def test_a_link_a_year_old_is_looked_up_afresh_where_nothing_sweeps(db, on):
    check(db, on, Google())
    old = (datetime.now(timezone.utc) - timedelta(days=366)).isoformat(timespec="seconds")
    db.write("UPDATE place_links SET linked_at=?", (old,))
    google = Google(places=[{"id": "ChIJfake_new"}])
    check(db, on, google)
    assert google.masks[0] == places_google.LINK_MASK
    [link] = db.rows("SELECT place_id, linked_at FROM place_links")
    assert link["place_id"] == "ChIJfake_new" and link["linked_at"] > old


def test_an_id_google_no_longer_knows_is_removed(db, on):
    check(db, on, Google())
    with pytest.raises(places_google.Gone):
        check(db, on, Google(details=404))
    assert db.rows("SELECT * FROM place_links") == []


def test_an_erasure_runs_over_the_tables_and_finds_nobody(db, on):
    check(db, on, Google())
    db.write("INSERT INTO place_links(company,place_id,run_id,linked_at) "
             "SELECT 'other.example', place_id, run_id, linked_at FROM place_links")
    db.erase_person("Karin Lindqvist-Testperson", "hallsta-verkstad.example")
    # the link of the erased person's company goes, and only that one
    assert [r["company"] for r in db.rows("SELECT company FROM place_links")] == ["other.example"]


def test_one_workspaces_link_and_counts_are_not_anothers(db, on, tmp_path):
    check(db, on, Google())
    other = Store(tmp_path / "other" / "phiuto.sqlite3")
    assert other.rows("SELECT * FROM place_links") == [] and counts(other) == {}
    google = Google()
    check(other, on, google)
    assert google.masks[0] == places_google.LINK_MASK, "another workspace links for itself"


# ── the switches ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize("missing", [
    {"google_maps_api_key": ""}, {"google_maps_api_key": "two words"}, {"google_maps_check": False},
    {"google_maps_ack": False}, {"offline": True},
])
def test_it_is_off_unless_all_three_switches_are_set(on, missing):
    assert places_google.enabled(on, internet_facing=False)
    assert not places_google.enabled(on, internet_facing=True)
    assert not places_google.enabled(Settings(**{**on.__dict__, **missing}), internet_facing=False)
    assert not places_google.enabled(Settings(), internet_facing=False)


def test_the_settings_are_read_from_the_environment_and_bounded(monkeypatch, tmp_path):
    for name in ("GOOGLE_MAPS_API_KEY", "PHIUTO_GOOGLE_MAPS_CHECK", "PHIUTO_GOOGLE_MAPS_TERMS_ACK"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PHIUTO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("phiuto.config.load_env", lambda: dict(os.environ))          # not the developer's backend/.env
    plain = get_settings()
    assert (plain.google_maps_api_key, plain.google_maps_check, plain.google_maps_ack) == ("", False, False)
    assert (plain.google_maps_per_run, plain.google_maps_monthly_pro) == (25, 4500)
    for name, value in (("GOOGLE_MAPS_API_KEY", f" {KEY} "), ("PHIUTO_GOOGLE_MAPS_CHECK", "1"),
                        ("PHIUTO_GOOGLE_MAPS_TERMS_ACK", "yes"), ("PHIUTO_GOOGLE_MAPS_PER_RUN", "100000"),
                        ("PHIUTO_GOOGLE_MAPS_MONTHLY_PRO", "-5")):
        monkeypatch.setenv(name, value)
    read = get_settings()
    assert (read.google_maps_api_key, read.google_maps_check, read.google_maps_ack) == (KEY, True, True)
    assert (read.google_maps_per_run, read.google_maps_monthly_pro) == (200, 0)


@pytest.mark.parametrize("change", [{"GOOGLE_MAPS_API_KEY": KEY}, {"PHIUTO_GOOGLE_MAPS_CHECK": "1"}])
def test_a_public_server_refuses_to_boot_with_the_key_or_the_switch(change):
    assert load_hosting(PUBLIC_ENV).public
    with pytest.raises(HostingConfigError, match="must NOT be set in public mode") as refused:
        load_hosting({**PUBLIC_ENV, **change})
    assert "GOOGLE_MAPS" in str(refused.value) and KEY not in str(refused.value)


def test_the_doctor_prints_the_notice_until_it_is_accepted(on):
    asked = Settings(**{**on.__dict__, "google_maps_ack": False})
    [check_] = [c for c in doctor._optional(asked) if c.name == "Google Maps check"]
    assert check_.level == doctor.WARN and check_.detail.startswith("OFF until you accept")
    assert places_google.OPERATOR_NOTICE in check_.detail and KEY not in check_.detail
    for said in ("name and town", "place ID", "EEA", "OUR reading", "Google has not confirmed", "TERMS_ACK=1"):
        assert said in places_google.OPERATOR_NOTICE, said
    [accepted] = [c for c in doctor._optional(on) if c.name == "Google Maps check"]
    assert accepted.detail.startswith("ON") and KEY not in accepted.detail
    assert not [c for c in doctor._optional(Settings()) if c.name == "Google Maps check"]


# ── the routes ───────────────────────────────────────────────────────────────

LEAD, OTHER_RUN = "a1b2c3d4e5f6", "ba9876543210"


def seeded(client, *, run_id: str = RUN) -> Store:
    store = client.app.state.workspaces.store_for("local")
    store.create_run(run_id, "https://nordlys.example", {})
    store.update_run(run_id, status="done",
                     result_json={"leads": [{"id": LEAD, "status": "lead", "company": company()}]})
    return store


def url(run_id: str = RUN, lead_id: str = LEAD) -> str:
    return f"/api/runs/{run_id}/leads/{lead_id}/maps-check"


def test_the_route_answers_live_and_uncached_and_leaves_the_lead_as_it_was(serve, on):
    google = Google()
    client = serve(settings_=on, maps_transport=google.transport)
    store = seeded(client)
    before = store.get_run(RUN)
    assert client.get("/api/session").json()["maps_check"] is True

    answer = client.post(url(), headers=CSRF)

    assert answer.status_code == 200, answer.text
    assert answer.headers["cache-control"] == "no-store"
    assert answer.json() == {"found": True, "google": {
        "name": NAME, "business_status": STATUS, "maps_uri": MAPS_URI, "attributions": [[PROVIDER, PROVIDER_URI]]}}
    assert store.get_run(RUN) == before and store.events_after(RUN, 0) == []
    for export in ("json", "csv", "html"):
        text = client.get(f"/api/runs/{RUN}/export/{export}").text
        assert not any(said in text for said in (*GOOGLE_SAID, PLACE)), export

    assert client.delete(url(), headers=CSRF).json() == {"removed": True}
    assert client.delete(url(), headers=CSRF).json() == {"removed": False}
    assert store.rows("SELECT * FROM place_links") == []


def test_a_press_needs_the_header_and_a_lead_of_this_run(serve, on):
    google = Google()
    client = serve(settings_=on, maps_transport=google.transport)
    store = seeded(client)
    seeded(client, run_id=OTHER_RUN)
    store.update_run(OTHER_RUN, result_json={"leads": [{"id": "ffffffffffff", "company": company()}]})
    assert client.post(url()).status_code == 403 and client.delete(url()).status_code == 403
    for wrong in (url(lead_id="ffffffffffff"), url(run_id="000000000000"), url(lead_id="x" * 80), url(run_id="not-a-run")):
        for method in ("post", "delete"):
            answer = getattr(client, method)(wrong, headers=CSRF)
            assert answer.status_code == 404 and answer.json()["code"] == "not_found", (method, wrong)
    assert google.requests == [] and counts(store) == {}


def test_switched_off_the_route_sends_nothing_and_the_ui_is_not_offered_it(serve, on):
    google = Google()
    client = serve(settings_=Settings(**{**on.__dict__, "google_maps_ack": False}), maps_transport=google.transport)
    store = seeded(client)
    assert "maps_check" not in client.get("/api/session").json()
    answer = client.post(url(), headers=CSRF)
    assert (answer.status_code, answer.json()["code"]) == (409, "maps_check_off")
    assert google.requests == [] and counts(store) == {}
    # what was stored while it was on can still be removed
    store.write("INSERT INTO place_links(company,place_id,run_id,linked_at) VALUES('hallsta-verkstad.example',?,?,?)",
                (PLACE, RUN, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    assert client.delete(url(), headers=CSRF).json() == {"removed": True}


def test_the_route_says_why_and_quotes_nothing_google_sent(serve, on):
    client = serve(settings_=on, maps_transport=Google(search=403).transport)
    seeded(client)
    answer = client.post(url(), headers=CSRF)
    assert (answer.status_code, answer.json()["code"]) == (503, "maps_stopped") and "403" in answer.json()["detail"]
    assert answer.headers["cache-control"] == "no-store" and KEY not in answer.text


def test_the_presses_are_rate_limited(serve, on):
    google = Google()
    client = serve(settings_=on, maps_transport=google.transport)
    seeded(client)
    on.google_maps_per_run = 200
    answers = [client.post(url(), headers=CSRF).status_code for _ in range(21)]
    assert answers == [200] * 20 + [429]
    assert len(google.requests) == 21            # one search, twenty reads: the refused press sent nothing
