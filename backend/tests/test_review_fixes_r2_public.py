"""The public scout's page: how many set-aside companies the view does not list, and a website address it shows only in
part.

The site's own words for both are checked in ``tools/checks/check-scout-feedback.mjs``. Every name here is invented;
offline fixture web, no network, no key."""

from __future__ import annotations

from typing import Any

import pytest

from phiuto import publicview
from tests.test_public_api import scout, started  # noqa: F401
from tests.test_public_feedback import _finished, _stored, _view
from tests.test_public_mode import held
from tests.test_publicview import TOKEN, hosted_row

# ── how many rows the view leaves out ────────────────────────────────────────


def _excluded(name: str, domain: str) -> dict[str, Any]:
    return {"company_name": name, "domain": domain, "reason_code": "excluded_by_seller", "stage": "seed",
            "reason": f"domain {domain} is on the exclusion list", "evidence": []}


def _with_rows(typed: list[str], *rows: dict[str, Any]) -> dict[str, Any]:
    row = hosted_row()
    row["options"]["exclusions"] = typed
    row["result"]["rejected"] = list(rows)
    return publicview.public_view(row, token=TOKEN)["result"]


def test_the_view_says_how_many_rows_it_left_out_and_nothing_else_about_them():
    result = _with_rows(["typed.example", "shown-before.example"], _excluded("Typed AB", "www.typed.example"),
                        _excluded("Kund AB", "kund.example"), _excluded("Before AB", "shown-before.example"))
    assert [r["domain"] for r in result["rejected"]] == ["kund.example"]
    assert result["hidden_rejected"] == 2
    said = str(result)
    assert not [word for word in ("Typed", "typed.example", "Before AB", "shown-before.example") if word in said]


def test_a_view_that_lists_every_row_says_nothing_about_left_out_ones():
    assert "hidden_rejected" not in _with_rows([], _excluded("Kund AB", "kund.example"))
    assert "hidden_rejected" not in _with_rows(["typed.example"], _excluded("Kund AB", "kund.example"))


def test_scouting_again_says_how_many_companies_its_page_does_not_list(scout):
    client = scout()
    first, key, leads = _finished(client)
    again, _key, _leads = _finished(client, based_on=first, headers={"X-Phiuto-Delete": key})
    stored = _stored(client, again)[1]["result"]["rejected"]
    listed = _view(client, again)["result"]["rejected"]
    assert len(leads) and len(stored) > len(listed)
    assert _view(client, again)["result"]["hidden_rejected"] == len(stored) - len(listed)
    for fmt in ("json", "csv", "html"):         # the writers take the view as it is, the new count included
        assert client.get(f"/api/public/runs/{again}/export/{fmt}").status_code == 200, fmt


# ── an address shown only in part is said to be ──────────────────────────────


@pytest.mark.parametrize("website", [
    "https://nordlys.example/anna-svensson", "https://linktr.example/?page=anna-svensson",
    "https://nordlys.example/karin.lindqvist@post.example",
])
def test_a_website_shown_without_its_path_is_flagged(website):
    view = publicview.public_view({**hosted_row(), "website": website}, token=TOKEN)
    assert view["website"] != website and "svensson" not in view["website"] and "karin" not in view["website"]
    assert view["website_cut"] is True


@pytest.mark.parametrize("website", [
    "https://nordlys.example", "https://nordlys.example/", "https://www.nordlys.example/om-oss",
])
def test_a_website_shown_whole_carries_no_flag(website):
    view = publicview.public_view({**hosted_row(), "website": website}, token=TOKEN)
    assert view["website"] == website and "website_cut" not in view


def test_a_scout_of_a_path_that_reads_as_a_name_says_so_on_its_page(scout):
    client = scout(engine_factory=held())
    view = _view(client, started(client, website="nordlys.example/anna-svensson")["id"])
    assert view["website"] == "https://nordlys.example/" and view["website_cut"] is True
