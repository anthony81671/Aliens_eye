"""Comparable ranking with a configurable weight model.

Each factor contributes a sub-score in [0, its weight]; with the default
weights the maximum total is 110 (the sum of the factor weights). Scores are
only compared against each other, so the absolute scale does not matter.
Organizations can supply their own ``RankingWeights`` to tune the model
without code changes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RankingWeights:
    distance: float = 25.0
    size: float = 20.0
    building_age: float = 15.0
    recency: float = 15.0
    same_submarket: float = 15.0
    same_property_type: float = 10.0
    quality: float = 10.0

    # Decay parameters: how quickly each factor loses points.
    distance_penalty_per_mile: float = 5.0
    size_penalty_per_percent: float = 0.5
    age_penalty_per_year: float = 0.5
    recency_penalty_per_month: float = 0.5


DEFAULT_WEIGHTS = RankingWeights()


def rank_comp(
    distance_miles: float,
    size_difference_percent: float,
    age_difference_years: float,
    date_age_months: float,
    same_submarket: bool,
    same_property_type: bool,
    quality_score: float,
    weights: RankingWeights = DEFAULT_WEIGHTS,
) -> float:
    """Score one comp against the subject. Higher is a better comparable.

    ``quality_score`` is the record's data-quality score on a 0-100 scale.
    """
    score = 0.0
    score += max(0.0, weights.distance - abs(distance_miles) * weights.distance_penalty_per_mile)
    score += max(0.0, weights.size - abs(size_difference_percent) * weights.size_penalty_per_percent)
    score += max(0.0, weights.building_age - abs(age_difference_years) * weights.age_penalty_per_year)
    score += max(0.0, weights.recency - abs(date_age_months) * weights.recency_penalty_per_month)
    score += weights.same_submarket if same_submarket else 0.0
    score += weights.same_property_type if same_property_type else 0.0
    score += max(0.0, min(quality_score, 100.0)) * (weights.quality / 100.0)
    return round(score, 2)


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in miles (fallback when PostGIS isn't in the path)."""
    r = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def size_difference_percent(subject_sf: float, comp_sf: float) -> float:
    """Signed size difference of the comp relative to the subject, in percent."""
    if subject_sf <= 0:
        raise ValueError("Subject area must be greater than zero")
    return (comp_sf - subject_sf) / subject_sf * 100.0
