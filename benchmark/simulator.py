"""İP5: Standart Kubernetes zamanlayıcısı vs KubeShift başa baş simülasyon iskeleti."""

from dataclasses import dataclass

from carbon_model.intensity import HourlyCarbonRecord
from scheduler.policy import CarbonAwarePolicy


@dataclass(frozen=True)
class BenchmarkReport:
    """Standart zamanlama ile KubeShift karbon emisyonu kıyaslama raporu."""

    baseline_emissions_gco2: float
    kubeshift_emissions_gco2: float
    savings_percent: float
    deadline_violations: int


class WorkloadBenchmarkSimulator:
    """Simülasyon ortamında iş yükü kaydırma karbon tasarrufunu hesaplayan iskelet."""

    def __init__(self, policy: CarbonAwarePolicy) -> None:
        self.policy = policy

    def run_comparison(
        self,
        carbon_series: list[HourlyCarbonRecord],
        workload_energy_kwh: float,
    ) -> BenchmarkReport:
        """Standart zamanlayıcı ve KubeShift'i aynı iş yükü üzerinde kıyaslar."""
        raise NotImplementedError(
            "İP5: Karbon tasarruf simülasyonu henüz uygulanmadı."
        )
