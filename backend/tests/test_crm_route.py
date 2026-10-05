"""The CRM export is an owner's route and nobody else's (docs/PIPELINE-STEP-5-6-7 V3)."""
import csv
import io

import pytest

from phiuto.deliver import CRM_PRESETS, CRM_TRIAGE_HEADERS
from tests.test_api_local import client, finished   # noqa: F401  (the fixtures of the local API tests)


def _rows(text):
    return list(csv.reader(io.StringIO(text.lstrip("﻿"))))


@pytest.mark.parametrize("preset", sorted(CRM_PRESETS))
def test_each_preset_downloads_for_a_finished_run_with_the_triage_columns(client, finished, preset):
    res = client.get(f"/api/runs/{finished}/export/crm/{preset}")
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert res.headers["content-disposition"] == f'attachment; filename="phiuto-leads-{finished}-{preset}.csv"'
    header, *rows = _rows(res.text)
    assert header[-4:] == list(CRM_TRIAGE_HEADERS[preset]) and rows


def test_an_unknown_preset_is_a_404_and_the_ordinary_exports_are_unchanged(client, finished):
    assert client.get(f"/api/runs/{finished}/export/crm/salesforce").status_code == 404
    assert client.get(f"/api/runs/{finished}/export/crm/HubSpot").status_code == 404
    assert client.get(f"/api/runs/{finished}/export/csv").status_code == 200
    assert client.get("/api/runs/nope/export/crm/hubspot").status_code == 404


def test_the_flag_off_gives_the_presets_own_columns(serve, settings):
    settings.crm_triage_columns = False
    client = serve()
    from tests.conftest import CSRF, SITE, await_status
    run_id = client.post("/api/runs", json={"website": SITE, "options": {"n_leads": 2}}, headers=CSRF).json()["run_id"]
    await_status(client, run_id, "done")
    header = _rows(client.get(f"/api/runs/{run_id}/export/crm/hubspot").text)[0]
    assert header == list(CRM_PRESETS["hubspot"])
