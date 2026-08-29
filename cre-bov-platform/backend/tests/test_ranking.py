import pytest

from app.services.ranking import (
    RankingWeights,
    haversine_miles,
    rank_comp,
    size_difference_percent,
)


def test_perfect_comp_scores_maximum():
    score = rank_comp(
        distance_miles=0,
        size_difference_percent=0,
        age_difference_years=0,
        date_age_months=0,
        same_submarket=True,
        same_property_type=True,
        quality_score=100,
    )
    # Sum of the default factor weights: 25+20+15+15+15+10+10.
    assert score == 110.0


def test_worse_comps_score_lower():
    near = rank_comp(0.5, 5, 2, 3, True, True, 80)
    far = rank_comp(4.0, 40, 20, 24, False, False, 40)
    assert near > far


def test_scores_never_negative_per_factor():
    score = rank_comp(1000, 1000, 1000, 1000, False, False, 0)
    assert score == 0.0


def test_quality_score_is_capped():
    capped = rank_comp(0, 0, 0, 0, True, True, 500)
    assert capped == rank_comp(0, 0, 0, 0, True, True, 100)


def test_custom_weights():
    weights = RankingWeights(distance=50, distance_penalty_per_mile=10)
    score_near = rank_comp(0, 0, 0, 0, False, False, 0, weights=weights)
    score_far = rank_comp(5, 0, 0, 0, False, False, 0, weights=weights)
    assert score_near - score_far == pytest.approx(50.0)


def test_haversine_known_distance():
    # Chicago Loop to O'Hare is roughly 15 miles.
    miles = haversine_miles(41.8781, -87.6298, 41.9742, -87.9073)
    assert 14 < miles < 17


def test_size_difference_percent_signed():
    assert size_difference_percent(100_000, 120_000) == pytest.approx(20.0)
    assert size_difference_percent(100_000, 80_000) == pytest.approx(-20.0)


def test_size_difference_rejects_zero_subject():
    with pytest.raises(ValueError):
        size_difference_percent(0, 50_000)
