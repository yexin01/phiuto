"""models.SIGNALS — one table for what a kind of signal is worth, how fast it ages and what a scout says of it."""

from typing import get_args

from phiuto import deliver, signals
from phiuto.models import SIGNALS, SignalType
from phiuto.schemas import SignalOut


def test_every_kind_of_signal_has_exactly_one_spec():
    assert set(SIGNALS) == set(get_args(SignalType))


def test_the_derived_tables_are_the_numbers_the_engine_always_used():
    assert signals._BASE == {"hiring_relevant_role": 0.9, "funding": 0.8, "leadership_change": 0.75,
                             "regulatory_obligation": 0.7, "expansion": 0.7, "product_launch": 0.6,
                             "competitor_footprint": 0.5, "news_mention": 0.45}
    assert signals._HALF_LIFE_DAYS == {"hiring_relevant_role": 45, "funding": 150, "leadership_change": 120,
                                       "regulatory_obligation": 365, "expansion": 120, "product_launch": 90,
                                       "competitor_footprint": 365, "news_mention": 60}


def test_a_leadership_change_has_no_fallback_wording_because_it_is_a_person():
    assert "leadership_change" not in deliver._SIGNAL_FALLBACK
    assert set(deliver._SIGNAL_FALLBACK) == set(SIGNALS) - {"leadership_change"}
    assert all(deliver._SIGNAL_FALLBACK.values())


def test_the_schema_a_model_answers_to_lists_the_kinds_in_the_same_order():
    assert SignalOut.model_json_schema()["properties"]["type"]["enum"] == list(get_args(SignalType))


def test_a_signal_is_worth_something_and_ages():
    for kind, spec in SIGNALS.items():
        assert 0 < spec.base <= 1 and spec.half_life_days > 0, kind
