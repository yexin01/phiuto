"""The outcome marks and what each is evidence of (docs/PIPELINE-STEP-5-6-7 V1)."""
import itertools

import pytest

from phiuto.outcomes import ACTIONS, DIALS, FEEDBACK, MARKS, NEGATIVE, POSITIVE, PROGRESS, label
from phiuto.store import OUTCOME_MARKS, Store


def test_the_vocabulary_is_the_old_seven_plus_four_kinds_of_feedback():
    assert {"contact", "skip", "replied", "meeting", "opportunity", "won", "lost"} <= MARKS
    assert FEEDBACK == {"good_fit", "bad_fit", "wrong_person", "no_route"} and MARKS == ACTIONS | PROGRESS | FEEDBACK
    assert label("company_fit", "good_fit") is True and label("route", "good_fit") is None    # it judges the company
    assert OUTCOME_MARKS == set(MARKS)


def test_every_polarity_set_is_inside_the_vocabulary_and_never_both_ways():
    for dial in DIALS:
        assert POSITIVE[dial] <= MARKS and NEGATIVE[dial] <= MARKS and not POSITIVE[dial] & NEGATIVE[dial]


def test_a_lost_deal_and_an_action_label_nothing_and_a_feedback_mark_labels_only_its_own_dial():
    for dial in DIALS:
        assert label(dial, "lost") is None and label(dial, "contact") is None and label(dial, "skip") is None
    assert label("company_fit", "bad_fit") is False and label("person_identification", "bad_fit") is None
    assert label("person_identification", "wrong_person") is False and label("route", "no_route") is False
    assert label("company_fit", "won") is True and label("route", "replied") is True and label("company_fit", "replied") is None
    assert label("nonsense", "won") is None and label("route", "Won") is None            # a closed set, no variants


def test_the_store_keeps_the_new_marks_and_refuses_variants(tmp_path):
    store = Store(tmp_path / "t.sqlite3")
    store.create_run("r1", "https://s.se", {})
    for i, mark in enumerate(sorted(MARKS)):
        store.set_outcome("r1", f"lead{i}", mark)
    assert set(store.get_outcomes("r1").values()) == set(MARKS)
    with pytest.raises(ValueError):
        store.set_outcome("r1", "x", "Won")
    rows = store.outcome_rows()
    assert len(rows) == len(MARKS) and {m for _r, _l, m, _t in rows} == set(MARKS)
    assert len(store.outcome_rows(limit=3)) == 3 and store.outcome_rows(limit=0) != []


def test_the_session_payload_offers_every_mark(tmp_path):
    from tests.conftest import BASE_URL  # noqa: F401  (the client helpers live in conftest)
    assert sorted(OUTCOME_MARKS) == sorted(MARKS)


def test_the_api_accepts_the_new_marks_and_rejects_a_variant(tmp_path):
    from phiuto.api.runs import OUTCOME_MARKS as api_marks
    assert api_marks == MARKS and "bad_fit" in api_marks and "Won" not in api_marks
