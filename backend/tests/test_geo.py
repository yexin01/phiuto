"""phiuto.geo — where a goal's geography points. One home for what context, discover, seed and strategy each held."""

import time

import pytest

from phiuto import context, discover, geo


@pytest.mark.parametrize("geographies, code", [
    (["Sweden"], "SE"), ([" sverige "], "SE"), (["Atlantis", "Norway"], "NO"), (["Nordics"], "SE"), ([], ""),
    (["Atlantis"], ""), (["DACH"], "DE"), (["United Kingdom"], "GB"),
])
def test_a_search_engine_is_told_one_country(geographies, code):
    assert geo.country_code(geographies) == code


def test_a_register_lookup_gets_every_country_of_a_region():
    assert geo.target_countries(["Nordics"]) == ["SE", "NO", "DK", "FI", "IS"]
    assert geo.target_countries(["Norway", "norge", "DACH"]) == ["NO", "DE", "AT", "CH"]
    assert geo.target_countries(["Baltics", "estonia"]) == ["EE", "LV", "LT"]
    assert geo.target_countries(["Atlantis"]) == [] and geo.target_countries([]) == []


def test_every_region_is_made_of_countries_the_iso_table_knows():
    known = set(geo.ISO.values())
    for region, codes in geo.REGIONS.items():
        assert codes and set(codes) <= known | {"IS"}, region
    assert set(geo.COUNTRY_TLD) <= known


def test_the_old_locations_still_name_the_same_objects():
    """Moved 2026-09-29; queued briefs cite the old places, so they stay until 2026-10-13."""
    assert context.country_code is geo.country_code and context._ISO is geo.ISO
    assert discover.target_countries is geo.target_countries
    assert discover._COUNTRY_TLD is geo.COUNTRY_TLD and discover._REGIONS is geo.REGIONS


def test_discover_reads_its_own_module_level_suffix_table(monkeypatch):
    """tests/test_sweden.py replaces it there so the fixture web (.example) is reachable."""
    monkeypatch.setattr("phiuto.discover._COUNTRY_TLD", {"SE": "example"})
    assert discover.domain_guesses("Hallsta Verkstad AB", "SE")[0] == "hallstaverkstad.example"
    assert geo.COUNTRY_TLD["SE"] == "se"


def test_the_module_imports_nothing_from_the_package():
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(geo))
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level]


@pytest.mark.parametrize("written, countries", [
    ("the Nordics", "SE NO DK FI IS"), ("Norden", "SE NO DK FI IS"), ("Nordic countries", "SE NO DK FI IS"),
    ("Skandinavien", "SE NO DK"), ("Tyskland", "DE"), ("Holland", "NL"), ("The Netherlands", "NL"),
    ("Sweden and Norway", "SE NO"), ("Sweden & Norway", "SE NO"), ("Sweden/Norway", "SE NO"), ("DACH region", "DE AT CH"),
    ("Sverige, Norge och Danmark", "SE NO DK"),
])
def test_a_country_or_region_in_any_of_its_spellings_opens_its_registers_and_is_proved_by_them(written, countries):
    want = countries.split()
    assert geo.target_countries([written]) == want == geo.whole_countries([written])
    assert geo.country_code([written]) == want[0] and geo.swedish_areas([written]) == []


@pytest.mark.parametrize("written, countries", [
    ("Oslo, Norway", "NO"), ("Stockholm, Sweden", "SE"), ("Southern Sweden", "SE"), ("Sweden (primarily)", "SE"),
    ("Mid-sized firms in the US", "US"), ("Northern Ireland", "GB"), ("Sweden, not Stockholm", "SE"),
])
def test_a_place_inside_a_country_opens_the_country_and_says_nothing_about_all_of_it(written, countries):
    assert geo.target_countries([written]) == countries.split() and geo.whole_countries([written]) == []


@pytest.mark.parametrize("written", ["Northern Europe", "Outside Sweden", "Atlantis", "Global", "Rhode Island",
                                     "it companies", "Western Europe", ""])
def test_a_geography_that_names_no_country_is_guessed_at_by_nobody(written):
    assert geo.target_countries([written]) == [] == geo.whole_countries([written])
    assert geo.country_code([written]) == "" and geo.swedish_areas([written]) == []


def test_the_towns_of_a_city_and_its_country_narrow_swedens_register():
    assert geo.swedish_areas(["Borås, Sweden"]) == ["Borås"] == geo.swedish_areas(["Borås or Oslo"])
    assert geo.swedish_areas(["Alta, Norway"]) == []          # Alta is not Älta
    assert geo.swedish_areas(["Sweden outside Stockholm, Malmö"]) == []


@pytest.mark.parametrize("filler", [" region", " market", " ", ", Norway", " and Europe", " x"])
def test_a_text_of_any_length_is_read_in_no_time(filler):
    """It is read on the server's event loop, dozens of times a run, and a client may send a megabyte of it."""
    text = "Sweden" + filler * 100_000 + " end"
    begun = time.perf_counter()
    assert geo.target_countries([text])[0] == "SE" and geo.country_code([text]) == "SE"
    geo.swedish_areas([text])
    geo.whole_countries([text])
    assert time.perf_counter() - begun < 0.5


@pytest.mark.parametrize("country", ["US", "CA", "AU", "GB"])
def test_an_english_speaking_country_is_searched_in_english(country):
    assert geo.LANGUAGE[country] == "en"
