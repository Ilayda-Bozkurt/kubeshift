"""İP5 benchmark modülü iskelet birim testleri."""

import unittest

from benchmark.correlation import CorrelationResult, PriceCarbonCorrelationAnalyzer
from benchmark.simulator import BenchmarkReport, WorkloadBenchmarkSimulator
from scheduler.policy import CarbonAwarePolicy


class TestBenchmarkSkeleton(unittest.TestCase):
    """İP5 simülasyon ve Pearson korelasyon sözleşmelerini doğrular."""

    def test_report_and_correlation_dataclasses(self) -> None:
        report = BenchmarkReport(
            baseline_emissions_gco2=1000.0,
            kubeshift_emissions_gco2=720.0,
            savings_percent=28.0,
            deadline_violations=0,
        )
        corr = CorrelationResult(pearson_r=-0.25, p_value=0.01, sample_size=720)
        self.assertEqual(report.savings_percent, 28.0)
        self.assertEqual(report.deadline_violations, 0)
        self.assertEqual(corr.sample_size, 720)

    def test_simulator_and_analyzer_contracts(self) -> None:
        simulator = WorkloadBenchmarkSimulator(CarbonAwarePolicy())
        analyzer = PriceCarbonCorrelationAnalyzer()

        with self.assertRaises(NotImplementedError):
            simulator.run_comparison([], workload_energy_kwh=10.0)
        with self.assertRaises(NotImplementedError):
            analyzer.compute_pearson([2000.0], [350.0])


if __name__ == "__main__":
    unittest.main()
