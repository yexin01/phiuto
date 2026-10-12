"""A list exported from a map tool is a target list like any other (``documents``): its websites become targets, and the people
and phone numbers in it are never kept. Phiuto does not scrape Google Maps; an operator who already holds such a list — from a
tool they run themselves, a CRM, a trade-fair file — brings it as a CSV. The columns below are the ones the open-source
google-maps-scraper writes."""

from __future__ import annotations

import pytest

from phiuto import documents

HEADER = ("input_id,link,title,category,address,open_hours,website,phone,review_count,review_rating,latitude,longitude,status,"
          "owner,emails")
ROWS = [
    'q1,https://www.google.com/maps/place/x,Nordlys Verkstad AB,Mechanical workshop,"Storgatan 1, 222 22 Lund",,'
    'https://www.nordlys.example/kontakt,+46 46 123456,12,4.5,55.7,13.2,OPERATIONAL,"Anna Svensson","anna@nordlys.example"',
    'q1,https://www.google.com/maps/place/y,Fjord Elektro,Electrician,"Hamngatan 2, Malmö",,fjord-elektro.example,,3,4.0,55.6,13.0,'
    'OPERATIONAL,,',
    'q1,https://www.google.com/maps/place/z,Ingen Webb Bygg,Builder,"Vägen 3, Lund",,,070-1234567,1,3.0,55.7,13.1,OPERATIONAL,'
    '"Erik Berg",',
    'q1,https://www.google.com/maps/place/w,Dubblett AB,Workshop,"Annan gata 4",,https://nordlys.example/,,2,4.2,55.7,13.2,'
    'OPERATIONAL,,',
]


def stored(kind: str, filename: str = "leads.csv", rows: list[str] = ROWS) -> list[str]:
    data = "\n".join([HEADER, *rows]).encode()
    return documents.storable_text(kind, documents.extract(filename, data)).split("\n")


@pytest.mark.parametrize("kind", ["targets", "customers", "exclusions"])
def test_a_map_export_becomes_a_list_of_websites_without_its_people(kind):
    got = stored(kind)
    assert got == ["nordlys.example", "fjord-elektro.example"]           # one per site; the row with no website is not a target
    blob = " ".join(got)
    for private in ("Anna", "Svensson", "Erik", "Berg", "+46", "070-", "@", "google.com", "Storgatan"):
        assert private not in blob

