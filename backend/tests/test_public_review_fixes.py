"""Fixes from the third review round, at the public scout's door (each reproduced through the real app first):

* a site the scout never reads (LinkedIn and the other social networks, Reddit) is refused however its dots are written:
  the IDNA codec the resolver and the HTTP client use reads U+3002, U+FF0E and U+FF61 as ".", so a deny-list that compared
  the host as typed was one character from useless — at the form and in every redirect the gateway follows;
* text SQLite cannot bind (a lone surrogate) is a 422 before anything is charged, not a 500 after the start was charged
  and refunded (one address could make the server log a traceback 300 times a minute);
* the operator's privacy notice must be a link a client can open, not the string ``https://``."""

from __future__ import annotations

import json
import logging

import pytest

from phiuto.gateway import GatewayRefused, check_url_shape
from phiuto.hosting import HostingConfigError, load_hosting
from tests.test_public_api import CSRF, VISITOR, scout, start, tokens_left  # noqa: F401  (``scout`` is a fixture)
from tests.test_public_mode import ENV                                        # a public environment that boots

DOTS = ["。", "．", "｡"]                                # ideographic full stop, fullwidth full stop, halfwidth ideographic


# ── the deny-list reads a host as the resolver will ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("dot", DOTS)
@pytest.mark.parametrize("site", ["www.linkedin{dot}com/company/acme", "old.reddit{dot}com/r/sweden", "facebook{dot}com/acme",
                                  "x{dot}com/acme"])
def test_a_denied_site_is_refused_at_the_form_however_its_dots_are_written(scout, site, dot):
    client = scout()
    answer = start(client, "https://" + site.format(dot=dot))
    assert answer.status_code == 400 and answer.json()["code"] == "bad_website", answer.text


@pytest.mark.parametrize("dot", DOTS)
def test_the_gateways_shape_check_refuses_them_too_so_a_redirect_cannot_walk_in(dot):
    """``Gateway._check_url`` runs ``check_url_shape`` on every hop: a 302 to ``https://www.linkedin．com/in/x`` was ``ok``."""
    with pytest.raises(GatewayRefused):
        check_url_shape(f"https://www.linkedin{dot}com/in/someone")
    check_url_shape("https://www.acme-stal.se/")             # an ordinary host still passes
    check_url_shape("https://www.xn--bcher-kva.example/")    # and so does an internationalised one, in punycode


def test_a_host_the_codec_cannot_read_is_refused_rather_than_judged_as_typed():
    with pytest.raises(GatewayRefused):
        check_url_shape("https://" + "ä" * 70 + ".example/")   # a label too long for punycode


# ── text that cannot be stored is refused before anything is charged ──────────────────────────────────────────────


@pytest.mark.parametrize("body", [b'{"website": "nordlys.\\ud800example"}',
                                  b'{"website": "nordlys.example", "offer": "\\ud800"}',
                                  b'{"website": "nordlys.example", "personas": ["\\ud800"]}'])
def test_a_lone_surrogate_is_a_422_at_the_door_not_a_500_and_charges_nothing(scout, caplog, body):
    caplog.set_level(logging.ERROR)
    client = scout()
    before = tokens_left(client, "run_start.ip", VISITOR)
    answer = client.post("/api/public/runs", content=body, headers={**CSRF, "Content-Type": "application/json"})
    assert answer.status_code == 422, answer.text
    assert "ud800" not in answer.text and "\ud800" not in answer.text, "the value is never echoed"
    assert tokens_left(client, "run_start.ip", VISITOR) == before, "nothing was charged"
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR], "and nothing was logged as an error"


def test_the_brief_readback_refuses_it_too(scout):
    client = scout()
    answer = client.post("/api/public/brief", content=b'{"website": "nordlys.example", "offer": "\\ud800"}',
                         headers={**CSRF, "Content-Type": "application/json"})
    assert answer.status_code == 422


# ── the boot gate's links ─────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("value", ["https://", "https://#", "https://a b.example/", "https://user:pw@acme.example/",
                                   "http://acme.example/privacy", "https://acme.example/\x00", "privacy.html"])
def test_a_privacy_notice_that_cannot_be_opened_is_refused_at_boot(value):
    with pytest.raises(HostingConfigError, match="PHIUTO_PRIVACY_URL"):
        load_hosting({**ENV, "PHIUTO_PRIVACY_URL": value})


def test_an_ordinary_https_notice_still_boots():
    assert load_hosting({**ENV, "PHIUTO_PRIVACY_URL": "https://acme.example/privacy?lang=sv#data"}).privacy_url.startswith("https://")


def test_the_json_the_refusal_names_the_field_and_never_the_value(scout):
    client = scout()
    answer = client.post("/api/public/runs", content=b'{"website": "nordlys.\\ud800example"}',
                         headers={**CSRF, "Content-Type": "application/json"})
    body = answer.json()
    assert body["code"] == "validation" and json.dumps(body).count("nordlys") == 0


# ── a personnummer is masked at the store's one door, not at whichever call site remembered ───────────────────────────


@pytest.mark.parametrize("column", ["model_json", "goal_json", "plan_json", "strategy_json", "options_json"])
def test_a_personnummer_never_reaches_the_runs_model_goal_plan_playbook_or_options(tmp_path, column):
    """A sole trader's site prints the owner's personnummer as its org.nr and the model quotes the line (grounded). The
    engine masked the RESULT's snapshot only; the other columns were stored — and served to a visitor — with it."""
    from phiuto.store import Store

    store = Store(tmp_path / "phiuto.sqlite3")
    store.create_run("r1", "nordlys.example", {})
    store.update_run("r1", **{column: {"quote": "Org.nr 811218-9876, godkänd för F-skatt", "orgnr": "556123-4567",
                                       "nested": [{"line": "samordningsnummer 811278-9811"}]}})
    stored = store.get_run("r1")[column.removesuffix("_json")]
    text = json.dumps(stored, ensure_ascii=False)
    assert "811218-9876" not in text and "[personnummer]" in text
    assert "556123-4567" in text, "a company's organisationsnummer is not a person's"
