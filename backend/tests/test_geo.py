"""phiuto.geo — where a goal's geography points. One home for what context, discover, seed and strategy each held."""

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
