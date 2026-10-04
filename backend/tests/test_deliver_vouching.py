"""The engine's own filter (``deliver._allow``, the FIRST net, at the source) vouches the way the projection's does (B2
review privacy-03): they must vouch for the same words, or the stored result already holds the names.

Staged apart from ``test_public_privacy.py`` because it needs the ``deliver.py`` hunk of the same change, which lands
after the run-cost layer's review (L1): join the two files when it does."""

from __future__ import annotations

from phiuto import publicview
from tests.test_publicview import hosted_row


def test_the_engines_own_filter_vouches_the_way_the_projection_does_privacy_03():
    """``deliver._allow`` is the first net (at the source, before a scout is stored) and ``publicview._allow`` the second,
    over the stored row: they must vouch for the same words, or the stored result already holds the names."""
    from phiuto.deliver import lead_allow, scrub_lead
    from phiuto.models import GoalSpec, ProductModel
    from tests.test_publicview import hosted_lead

    row = hosted_row()
    row["model"]["icp"]["sectors"] = ["Anna Erik Per Lina Svensson Berg Ekstrom Holm", "Manufacturing"]
    row["model"]["competitors"] = [{"name": "Anna Erik Svensson Berg Lina Per Holm Ekstrom", "angle": "", "status": "stated"}]
    model, goal = ProductModel.model_validate(row["model"]), GoalSpec.model_validate(row["goal"])
    lead = hosted_lead()
    lead.criteria[0].evidence[0].quote = "Grundare Anna Svensson leder bolaget"
    scrub_lead(lead, lead_allow(lead, model, goal), set())
    assert lead.criteria[0].evidence[0].quote == ""
    assert lead_allow(lead, model, goal) == publicview._allow(row["model"], row["goal"], lead.company.name,
                                                             lead.company.city, lead.company.country)
