"""İP4: Olasılıksal tahmin ve Risk 2 B Planı tabanlı en temiz pencere seçimi iskeleti."""

from dataclasses import dataclass
from datetime import datetime

from carbon_model.forecaster import ProbabilisticForecastPoint
from scheduler.annotations import WorkloadConstraints


@dataclass(frozen=True)
class SchedulingDecision:
    """Bir Pod için zamanlayıcı karar sonucu."""

    should_bind_now: bool
    recommended_start: datetime
    expected_carbon_gco2_kwh: float
    reason: str


class CarbonAwarePolicy:
    """Deadline kısıtını aşmadan en düşük karbonlu başlangıç penceresini seçen politika iskeleti."""

    def __init__(self, use_worst_case_risk: bool = True) -> None:
        self.use_worst_case_risk = use_worst_case_risk

    def decide(
        self,
        now: datetime,
        constraints: WorkloadConstraints,
        forecasts: list[ProbabilisticForecastPoint],
    ) -> SchedulingDecision:
        """Olasılıksal tahminlere göre işi hemen başlatma veya temiz saate erteleme kararı verir."""
        raise NotImplementedError(
            "İP4: Karbon-farkında zamanlama politikası henüz uygulanmadı."
        )
