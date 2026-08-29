"""Valuation engine: sales comparison, income capitalization, reconciliation.

Pure functions with no database or framework dependencies so they can be
unit-tested and reused (API, batch jobs, report generation).
"""

from __future__ import annotations


def sales_comparison_value(adjusted_comps: list[float], subject_area_sf: float) -> dict:
    """Value the subject from adjusted comparable sale prices per square foot.

    ``adjusted_comps`` are $/SF figures after analyst adjustments. Returns the
    low / midpoint / high value range applied to the subject building area.
    """
    if not adjusted_comps:
        raise ValueError("At least one comparable is required")
    if subject_area_sf <= 0:
        raise ValueError("Subject area must be greater than zero")
    if any(psf <= 0 for psf in adjusted_comps):
        raise ValueError("Adjusted comp $/SF values must be greater than zero")

    ordered = sorted(adjusted_comps)
    low = ordered[0]
    high = ordered[-1]
    midpoint = sum(ordered) / len(ordered)

    return {
        "low_value": low * subject_area_sf,
        "midpoint_value": midpoint * subject_area_sf,
        "high_value": high * subject_area_sf,
        "value_per_sf": midpoint,
        "comp_count": len(ordered),
    }


def capitalization_value(stabilized_noi: float, capitalization_rate: float) -> float:
    """Direct capitalization: value = NOI / cap rate."""
    if stabilized_noi <= 0:
        raise ValueError("NOI must be greater than zero")
    if capitalization_rate <= 0:
        raise ValueError("Capitalization rate must be greater than zero")
    return stabilized_noi / capitalization_rate


def income_capitalization_range(
    stabilized_noi: float,
    capitalization_rate: float,
    subject_area_sf: float | None = None,
    rate_spread: float = 0.005,
) -> dict:
    """Cap-rate sensitivity band around the broker's selected rate.

    The low value uses the higher cap rate (rate + spread) and the high value
    the lower rate (rate - spread), which is how brokers present a range.
    """
    midpoint = capitalization_value(stabilized_noi, capitalization_rate)
    high_rate = capitalization_rate + rate_spread
    low_rate = max(capitalization_rate - rate_spread, 1e-9)

    result = {
        "low_value": stabilized_noi / high_rate,
        "midpoint_value": midpoint,
        "high_value": stabilized_noi / low_rate,
        "implied_cap_rate": capitalization_rate,
    }
    if subject_area_sf and subject_area_sf > 0:
        result["value_per_sf"] = midpoint / subject_area_sf
    return result


def reconcile_value(indications: dict[str, dict], weights: dict[str, float] | None = None) -> dict:
    """Blend method indications into a recommended value range.

    ``indications`` maps method name -> {low_value, midpoint_value, high_value}.
    ``weights`` maps method name -> relative weight; methods without a weight
    default to 1.0. Weights are normalized, so any positive scale works.
    """
    if not indications:
        raise ValueError("At least one value indication is required")

    weights = weights or {}
    total_weight = sum(weights.get(m, 1.0) for m in indications)
    if total_weight <= 0:
        raise ValueError("Total weight must be greater than zero")

    low = mid = high = 0.0
    for method, values in indications.items():
        w = weights.get(method, 1.0) / total_weight
        low += values["low_value"] * w
        mid += values["midpoint_value"] * w
        high += values["high_value"] * w

    return {
        "low_value": low,
        "midpoint_value": mid,
        "high_value": high,
        "methods": sorted(indications.keys()),
    }
