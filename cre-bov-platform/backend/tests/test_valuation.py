import pytest

from app.services.valuation import (
    capitalization_value,
    income_capitalization_range,
    reconcile_value,
    sales_comparison_value,
)


class TestSalesComparison:
    def test_basic_range(self):
        result = sales_comparison_value([180.0, 200.0, 220.0], 100_000)
        assert result["low_value"] == pytest.approx(18_000_000)
        assert result["midpoint_value"] == pytest.approx(20_000_000)
        assert result["high_value"] == pytest.approx(22_000_000)
        assert result["value_per_sf"] == pytest.approx(200.0)
        assert result["comp_count"] == 3

    def test_single_comp_collapses_range(self):
        result = sales_comparison_value([150.0], 10_000)
        assert result["low_value"] == result["high_value"] == pytest.approx(1_500_000)

    def test_does_not_mutate_input(self):
        comps = [220.0, 180.0]
        sales_comparison_value(comps, 1_000)
        assert comps == [220.0, 180.0]

    def test_requires_comps(self):
        with pytest.raises(ValueError):
            sales_comparison_value([], 100_000)

    def test_rejects_nonpositive_area(self):
        with pytest.raises(ValueError):
            sales_comparison_value([200.0], 0)

    def test_rejects_nonpositive_psf(self):
        with pytest.raises(ValueError):
            sales_comparison_value([200.0, -5.0], 1_000)


class TestCapitalization:
    def test_basic(self):
        assert capitalization_value(680_000, 0.068) == pytest.approx(10_000_000)

    def test_rejects_zero_noi(self):
        with pytest.raises(ValueError):
            capitalization_value(0, 0.06)

    def test_rejects_zero_rate(self):
        with pytest.raises(ValueError):
            capitalization_value(500_000, 0)

    def test_range_band(self):
        result = income_capitalization_range(600_000, 0.06, subject_area_sf=50_000)
        assert result["midpoint_value"] == pytest.approx(10_000_000)
        # Higher cap rate -> lower value, and vice versa.
        assert result["low_value"] == pytest.approx(600_000 / 0.065)
        assert result["high_value"] == pytest.approx(600_000 / 0.055)
        assert result["low_value"] < result["midpoint_value"] < result["high_value"]
        assert result["value_per_sf"] == pytest.approx(200.0)


class TestReconciliation:
    def test_equal_weights_by_default(self):
        indications = {
            "sales_comparison": {"low_value": 9e6, "midpoint_value": 10e6, "high_value": 11e6},
            "income_capitalization": {"low_value": 11e6, "midpoint_value": 12e6, "high_value": 13e6},
        }
        result = reconcile_value(indications)
        assert result["midpoint_value"] == pytest.approx(11e6)
        assert result["methods"] == ["income_capitalization", "sales_comparison"]

    def test_weighted(self):
        indications = {
            "a": {"low_value": 100.0, "midpoint_value": 100.0, "high_value": 100.0},
            "b": {"low_value": 200.0, "midpoint_value": 200.0, "high_value": 200.0},
        }
        result = reconcile_value(indications, {"a": 3, "b": 1})
        assert result["midpoint_value"] == pytest.approx(125.0)

    def test_requires_indications(self):
        with pytest.raises(ValueError):
            reconcile_value({})
