"""İP2 & İP3 carbon_model modülü iskelet birim testleri."""

from datetime import datetime, timezone
from pathlib import Path
import unittest

from carbon_model.dataset_builder import CarbonDatasetBuilder
from carbon_model.forecaster import (
    HeuristicFallbackForecaster,
    ProbabilisticCarbonForecaster,
    ProbabilisticForecastPoint,
)
from carbon_model.intensity import CarbonIntensityCalculator, HourlyCarbonRecord


class TestCarbonModelSkeleton(unittest.TestCase):
    """İP2 ve İP3 arayüz ve veri sözleşmelerini doğrular."""

    def test_probabilistic_forecast_point_exposes_worst_case(self) -> None:
        point = ProbabilisticForecastPoint(
            timestamp=datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
            mean_gco2_kwh=320.0,
            lower_bound_gco2_kwh=290.0,
            upper_bound_gco2_kwh=355.0,
            confidence_level=0.90,
        )
        self.assertEqual(point.worst_case_gco2_kwh, 355.0)
        self.assertLessEqual(point.lower_bound_gco2_kwh, point.mean_gco2_kwh)
        self.assertLessEqual(point.mean_gco2_kwh, point.upper_bound_gco2_kwh)

    def test_intensity_and_dataset_builder_contracts(self) -> None:
        calc = CarbonIntensityCalculator({"solar": 0.0, "natural_gas": 490.0})
        builder = CarbonDatasetBuilder()
        record = HourlyCarbonRecord(
            timestamp=datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
            carbon_intensity_gco2_kwh=300.0,
            total_generation_mwh=35000.0,
            renewable_share=0.45,
        )
        self.assertEqual(record.renewable_share, 0.45)
        with self.assertRaises(NotImplementedError):
            calc.calculate({"solar": 100.0})
        with self.assertRaises(NotImplementedError):
            builder.build_and_export([record], Path("dataset.csv"))

    def test_forecaster_and_fallback_contracts(self) -> None:
        ml_forecaster = ProbabilisticCarbonForecaster(confidence_level=0.90)
        fallback = HeuristicFallbackForecaster()
        with self.assertRaises(NotImplementedError):
            ml_forecaster.fit([])
        with self.assertRaises(NotImplementedError):
            ml_forecaster.predict([], horizon_hours=24)
        with self.assertRaises(NotImplementedError):
            fallback.predict([], horizon_hours=24)


if __name__ == "__main__":
    unittest.main()
